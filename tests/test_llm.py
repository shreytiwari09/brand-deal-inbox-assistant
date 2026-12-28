import json
from types import SimpleNamespace

import pytest

from dealdesk.llm import GeminiClient, MissingResponse, ModelError, ReplayClient, strict_schema
from dealdesk.models import EmailFacts

ANSWER = EmailFacts(suggested_category="spam", reason="bulk mail")


class FakeSDK:
    """Copies the shape of the google-genai client's interactions API."""

    def __init__(self, status="completed", output=None, error=None):
        self.requests = []
        self.status, self.error = status, error
        self.output = ANSWER.model_dump_json() if output is None else output
        self.interactions = SimpleNamespace(create=self._create)

    def _create(self, **request):
        self.requests.append(request)
        if self.error:
            raise self.error
        usage = SimpleNamespace(total_input_tokens=100, total_output_tokens=20, total_thought_tokens=None)
        return SimpleNamespace(status=self.status, output_text=self.output, usage=usage)


def live(tmp_path, sdk):
    return GeminiClient("model-x", tmp_path, sdk=sdk)


def test_replay_returns_saved_answer(tmp_path):
    live(tmp_path, FakeSDK()).ask("sys", "payload", EmailFacts, "email_01")
    replay = ReplayClient("model-x", tmp_path)
    assert replay.ask("sys", "payload", EmailFacts, "email_01") == ANSWER
    assert replay.usage[0].input_tokens == 100


@pytest.mark.parametrize("model,system,payload", [
    ("model-y", "sys", "payload"), ("model-x", "new", "payload"), ("model-x", "sys", "changed"),
])
def test_replay_never_uses_an_outdated_answer(tmp_path, model, system, payload):
    live(tmp_path, FakeSDK()).ask("sys", "payload", EmailFacts, "email_01")
    with pytest.raises(MissingResponse):
        ReplayClient(model, tmp_path).ask(system, payload, EmailFacts, "email_01")


def test_replay_missing_names_label(tmp_path):
    with pytest.raises(MissingResponse) as error:
        ReplayClient("model-x", tmp_path).ask("sys", "payload", EmailFacts, "email_07")
    assert error.value.label == "email_07"


@pytest.mark.parametrize("sdk", [
    FakeSDK(status="incomplete"), FakeSDK(output="{not json"), FakeSDK(output='{"a": 1}'),
    FakeSDK(error=RuntimeError("secret detail")),
])
def test_failures_replay_as_the_same_failure(tmp_path, sdk):
    with pytest.raises(ModelError) as first:
        live(tmp_path, sdk).ask("sys", "payload", EmailFacts, "email_01")
    assert "secret detail" not in str(first.value)
    with pytest.raises(ModelError) as replayed:
        ReplayClient("model-x", tmp_path).ask("sys", "payload", EmailFacts, "email_01")
    assert str(replayed.value) == str(first.value)


def test_request_follows_privacy_settings(tmp_path):
    sdk = FakeSDK()
    live(tmp_path, sdk).ask("sys", "payload", EmailFacts, "email_01")
    request = sdk.requests[0]
    assert request["store"] is False
    assert "tools" not in request
    assert "temperature" not in request["generation_config"]


def test_saved_file_does_not_contain_the_request(tmp_path):
    live(tmp_path, FakeSDK()).ask("sys", "the email text", EmailFacts, "email_01")
    assert "the email text" not in next(tmp_path.iterdir()).read_text()


def test_schema_is_flat_and_hides_python_only_fields():
    text = json.dumps(strict_schema(EmailFacts))
    assert "$ref" not in text and "$defs" not in text
    assert "check_this" not in text and '"default"' not in text
    assert set(strict_schema(EmailFacts)["required"]) == set(EmailFacts.model_fields)
