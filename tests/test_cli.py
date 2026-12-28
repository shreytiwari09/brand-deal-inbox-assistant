import json

import pytest

from dealdesk import cli
from dealdesk.models import EmailFacts
from tests.test_llm import FakeSDK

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
