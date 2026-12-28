import json
from pathlib import Path

import pytest

from dealdesk import cli
from dealdesk.models import EmailFacts
from tests.test_llm import Failure, FakeSDK, FlakySDK

INBOX = [{"id": "mail_7", "from": "a@b.example", "subject": "Win big", "body": "Hello",
          "received_at": "2026-11-10T09:00:00+05:30"}]
SPAM = EmailFacts(suggested_category="spam", reason="Bulk mail")


@pytest.fixture
def args(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("OWN_PHONE", "")
    (tmp_path / "inbox.json").write_text(json.dumps(INBOX))
    return ["--inbox", str(tmp_path / "inbox.json"), "--saved", str(tmp_path / "saved"), "--out", str(tmp_path / "out")]


def test_live_then_demo_without_key(args, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(cli, "make_sdk", lambda: FakeSDK(output=SPAM.model_dump_json()))
    assert cli.main(["live", *args]) == 0
    monkeypatch.setenv("GEMINI_API_KEY", "")
    assert cli.main(["demo", *args]) == 0
    assert "saved Gemini responses" in capsys.readouterr().out
    assert {p.name for p in (tmp_path / "out").iterdir()} == {"summary.md", "drafts.md", "results.json"}


def test_demo_missing_response_message(args, capsys):
    assert cli.main(["demo", *args]) == 1
    error = capsys.readouterr().err
    assert "mail_7" in error and "dealdesk live" in error


def test_live_without_key_message(args, capsys):
    assert cli.main(["live", *args]) == 1
    assert ".env" in capsys.readouterr().err


def test_missing_file_message(args, capsys):
    assert cli.main(["demo", *args, "--inbox", "nowhere.json"]) == 1
    assert "nowhere.json" in capsys.readouterr().err


def use_sdk(monkeypatch, sdk):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(cli, "make_sdk", lambda: sdk)
    return sdk


def three_emails(tmp_path):
    (tmp_path / "inbox.json").write_text(json.dumps([{**INBOX[0], "id": f"mail_{n}"} for n in (1, 2, 3)]))


def test_live_keeps_the_committed_answers_unless_asked(args, tmp_path, monkeypatch, capsys):
    profile = str(Path("data/creator_profile.json").resolve())
    monkeypatch.chdir(tmp_path)
    plain = [*args[:2], *args[4:], "--profile", profile]  # Without --saved.
    use_sdk(monkeypatch, FakeSDK(output=SPAM.model_dump_json()))
    assert cli.main(["live", *plain]) == 0
    assert list((tmp_path / "output" / "live").iterdir()) and not (tmp_path / "saved").exists()
    assert "Gemini's answers were saved in output/live/" in capsys.readouterr().out
    assert cli.main(["demo", *plain]) == 1  # demo still reads saved/
    assert "dealdesk live --saved saved" in capsys.readouterr().err
    assert cli.main(["live", *plain, "--saved", "saved"]) == 0
    assert cli.main(["demo", *plain]) == 0


def test_live_stops_at_a_rejected_key(args, tmp_path, monkeypatch, capsys):
    three_emails(tmp_path)
    sdk = use_sdk(monkeypatch, FakeSDK(error=Failure(400, "API key not valid: test-key")))
    assert cli.main(["live", *args]) == 1
    output = capsys.readouterr()
    assert "Gemini rejected the key" in output.err and "GEMINI_API_KEY in .env" in output.err
    assert "test-key" not in output.err + output.out and not output.out
    assert len(sdk.requests) == 1
    assert not (tmp_path / "out").exists() and not (tmp_path / "saved").exists()


def test_live_fails_when_no_email_could_be_read(args, tmp_path, monkeypatch, capsys):
    use_sdk(monkeypatch, FakeSDK(error=RuntimeError("secret detail")))
    assert cli.main(["live", *args]) == 1
    error = capsys.readouterr().err
    assert "request failed (RuntimeError)" in error and "secret detail" not in error
    assert (tmp_path / "out" / "summary.md").exists()


def test_live_says_how_many_emails_could_not_be_read(args, tmp_path, monkeypatch, capsys):
    three_emails(tmp_path)
    sdk = FlakySDK(Failure(404))
    sdk.output = SPAM.model_dump_json()
    use_sdk(monkeypatch, sdk)
    assert cli.main(["live", *args]) == 0
    assert "1 of 3 emails couldn't be read." in capsys.readouterr().err
