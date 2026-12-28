"""The interactive terminal app, driven by scripted keys."""

import io
import json
from pathlib import Path

import pytest
from rich.console import Console

from dealdesk import cli, terminal
from dealdesk.models import EmailFacts
from tests.test_llm import Failure, FakeSDK

SPAM = EmailFacts(suggested_category="spam", reason="Bulk mail")
KEY = "secret-test-key-123"


@pytest.fixture(autouse=True)
def no_env_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("OWN_PHONE", "")


def session(tmp_path, keys, sdk=None, secret=KEY):
    """Run the app on the given answers, then end of input. Returns (app, what was shown, keys given to Gemini)."""
    screen, given, left = io.StringIO(), [], list(keys)

    def ask(prompt):
        screen.write(prompt)
        if not left:
            raise EOFError
        answer = left.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return answer

    def make_sdk(key):
        given.append(key)
        return sdk or FakeSDK(output=SPAM.model_dump_json())

    app = terminal.App("data/inbox.json", "data/creator_profile.json", "saved", tmp_path, make_sdk,
                       console=Console(file=screen, width=80), ask=ask, secret=lambda prompt: secret)
    assert app.run() == 0
    return app, screen.getvalue(), given


def test_replay_of_the_sample_needs_no_key(tmp_path):
    app, shown, given = session(tmp_path, ["", "", "1", "b", "q"])
    assert "Replay of saved Gemini answers" in shown and not given
    for heading in ("Needs attention (", "Check before replying (", "Quick replies (", "No action needed ("):
        assert heading in shown
    assert "DRAFT, NOT SENT" in shown and "«" in shown
    assert app.data and not (tmp_path / "app").exists()


def test_an_edit_drops_results_and_needs_a_live_run(tmp_path):
    app, shown, given = session(tmp_path, ["", "", "b", "e", "m", "1", "b"])
    assert app.data is None and not app.pristine
    assert (tmp_path / "app" / "inbox.json").exists()
    assert not given

    app, shown, given = session(tmp_path, ["", "", "q"])  # The edit is still there next time.
    assert given == [KEY] and app.data["emails_read"] == 16
    assert "Replay" not in shown and KEY not in shown
    for path in tmp_path.rglob("*"):
        assert path.is_dir() or KEY not in path.read_text(encoding="utf-8")
    assert list((tmp_path / "live").iterdir())

    app, shown, _ = session(tmp_path, ["", "r", "y", "q"])
    assert app.pristine and not list((tmp_path / "app").iterdir())


def test_edited_details_are_checked_and_kept_out_of_data(tmp_path):
    before = Path("data/creator_profile.json").read_bytes()
    app, shown, _ = session(tmp_path, ["", "d", "5", "-4", "5", "45000", "b", "q"])
    assert "whole number of rupees" in shown
    assert app.details["base_rates_inr"]["instagram_reel"] == 45000 and not app.pristine
    assert Path("data/creator_profile.json").read_bytes() == before


def test_a_rejected_key_is_not_shown(tmp_path):
    sdk = FakeSDK(error=Failure(400, f"API key not valid: {KEY}"))
    app, shown, _ = session(tmp_path, ["", "l", "q"], sdk=sdk)
    assert "didn't accept" in shown and KEY not in shown and app.data is None


def test_hostile_email_text_stays_plain(tmp_path):
    subject = "[red]Win[/red] \x1b[31mnow"
    body = "[link=http://evil.example]click[/link] www.evil.example \x1b]8;;http://x.example\x07"
    keys = ["", "e", "a", "a@b.example", subject, body, ".", "", "1", "b", "b", "", "1", "b", "q"]
    reader = EmailFacts(suggested_category="spam", reason="Bulk mail")
    app, shown, _ = session(tmp_path, keys, sdk=FakeSDK(output=reader.model_dump_json()))
    assert "[red]Win[/red]" in shown and "[link=" in shown
    assert "\x1b" not in shown and "\x07" not in shown
    assert "http://" not in shown and "www.evil" not in shown


@pytest.mark.parametrize("stop", [KeyboardInterrupt(), EOFError()])
@pytest.mark.parametrize("before", [[], [""], ["", ""], ["", "e", "a"], ["", "d"]])
def test_ctrl_c_and_end_of_input_exit_cleanly(tmp_path, before, stop):
    _, shown, _ = session(tmp_path, [*before, stop])
    assert "Goodbye" in shown


def test_piped_demo_is_the_summary_as_before(tmp_path, capsys):
    assert cli.main(["demo", "--out", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert out.startswith((tmp_path / "summary.md").read_text() + "\n") and "\x1b" not in out


def test_demo_in_a_terminal_has_headings_and_the_same_words(tmp_path):
    cli.main(["demo", "--out", str(tmp_path)])
    screen = io.StringIO()
    terminal.show_summary((tmp_path / "summary.md").read_text(), Console(file=screen, width=80))
    shown = screen.getvalue()
    assert "Needs attention (" in shown and "```" not in shown and "AuralBuds" in shown
    assert max(map(len, shown.splitlines())) <= 80


def test_clearing_the_inbox_leaves_only_the_visitors_email(tmp_path):
    mine = ["a", "Meera <meera@brand.example>", "Hello", "One reel please.", ".", ""]
    app, shown, _ = session(tmp_path, ["", "e", "c", "y", *mine, "b", "q"])
    assert [e["from"] for e in app.emails] == ["Meera <meera@brand.example>"]
    assert "In the inbox (0)" in shown and "1-1 " not in shown


def test_clearing_the_inbox_asks_first(tmp_path):
    app, _, _ = session(tmp_path, ["", "e", "c", "n", "b", "q"])
    assert app.pristine


def test_one_email_is_not_called_emails(tmp_path):
    mine = ["a", "Meera <meera@brand.example>", "Hello", "One reel please.", ".", ""]
    _, shown, _ = session(tmp_path, ["", "e", "c", "y", *mine, "b", "", "b", "q"])
    assert "Assessing 1 email live" in shown and "1 email read" in shown and "1 emails" not in shown
