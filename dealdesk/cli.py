"""Commands: app (interactive), demo (no key needed), live, evaluate, and web (data for the page)."""

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from dealdesk import terminal
from dealdesk.evaluate import Label, baseline_category, check_labels, eval_report_md, score
from dealdesk.llm import BACKUP_MODEL, MODEL, GeminiClient, KeyRejected, MissingResponse, ReplayClient, cost_usd
from dealdesk.loading import load_inbox, load_profile, mask
from dealdesk.pipeline import Result, run
from dealdesk.report import drafts_md, results_json, summary_md
from dealdesk.web import page_json


def make_sdk(api_key: str | None = None) -> Any:
    from google import genai
    from google.genai import types

    # GeminiClient does its own retries, so it knows when to switch to the backup model.
    retries = types.HttpRetryOptions(attempts=1)
    return genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=60_000, retry_options=retries))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="dealdesk", description="Turn brand emails into clear, checked deals.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (("app", "an interactive session, like the web page"),
                       ("demo", "use saved Gemini responses; no key needed"),
                       ("live", "call Gemini and save to output/live; needs a key in .env"),
                       ("evaluate", "score saved responses against hand-written answers"),
                       ("web", "write the web page's data from saved responses")):
        command = commands.add_parser(name, help=text)
        command.add_argument("--inbox", default="data/inbox.json")
        command.add_argument("--profile", default="data/creator_profile.json")
        saved = "output/live" if name == "live" else "saved"
        command.add_argument("--saved", default=saved,
                             help="folder to save Gemini's answers in; use `--saved saved` to refresh the demo"
                             if name == "live" else "folder of saved Gemini responses to read")
        command.add_argument("--out", default="output")
        if name == "evaluate":
            command.add_argument("--labels", default="eval/expected.json")
        if name == "web":
            command.add_argument("--web-out", default="web/src/inbox.json")
    return parser


def _write(result: Result, summary: str, drafts: str, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "summary.md").write_text(summary, encoding="utf-8")
    (folder / "drafts.md").write_text(drafts, encoding="utf-8")
    (folder / "results.json").write_text(results_json(result), encoding="utf-8")


def _usage_line(result: Result) -> str:
    seconds = sorted(call.seconds for call in result.usage)
    if not seconds:
        return "No Gemini calls."
    backup = sum(call.model == BACKUP_MODEL for call in result.usage)
    note = f" {backup} used the backup model, {BACKUP_MODEL}." if backup else ""
    return (f"{len(seconds)} Gemini calls, about ${cost_usd(result.usage):.4f} in total. "
            f"Time per call: {seconds[len(seconds) // 2]:.1f}s typical, {seconds[-1]:.1f}s slowest.{note}")


def _report_unread(result: Result) -> int:
    """Say on stderr which part of a live run failed. Only a run with nothing read is an error."""
    unread = [email for email in result.emails if email.facts is None]
    if not unread:
        return 0
    if len(unread) == len(result.emails):
        print(f"No email could be read. {unread[0].problems[0]}", file=sys.stderr)
        return 1
    print(f"{len(unread)} of {len(result.emails)} emails couldn't be read.", file=sys.stderr)
    return 0


def _colour() -> bool:
    """Only for a person at a terminal. Piped text stays exactly as it was."""
    return sys.stdout.isatty() and not os.environ.get("NO_COLOR") and os.environ.get("TERM") != "dumb"


def _watched_run(inbox: list, profile: Any, client: GeminiClient, own_phone: str | None) -> Result:
    """A live run with a progress bar that follows the real work."""
    hide = lambda text: mask(text, profile.email, own_phone)
    try:
        with terminal.progress(terminal.console_for(stderr=True), len(inbox), hide) as executor:
            return run(inbox, profile, client, own_phone, "live", executor)
    except KeyboardInterrupt:
        terminal.interrupted()
        raise


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    load_dotenv(".env")
    if args.command == "app":
        try:
            app = terminal.App(args.inbox, args.profile, args.saved, args.out, make_sdk)
        except (OSError, ValueError) as error:
            print(f"Could not load the input files: {error}", file=sys.stderr)
            return 1
        return app.run()
    try:
        profile, inbox = load_profile(args.profile), load_inbox(args.inbox)
    except (OSError, ValueError) as error:
        print(f"Could not load the input files: {error}", file=sys.stderr)
        return 1

    labels = []
    if args.command == "evaluate":
        try:
            labels = [Label.model_validate(item) for item in json.loads(Path(args.labels).read_text(encoding="utf-8"))]
        except (OSError, ValueError) as error:
            print(f"Could not load the labels: {error}", file=sys.stderr)
            return 1
        problems = check_labels(labels, [email.id for email in inbox])
        if problems:
            print("Fix these labels before scoring:\n- " + "\n- ".join(problems), file=sys.stderr)
            return 1

    if args.command == "live":
        if not os.environ.get("GEMINI_API_KEY"):
            print("No Gemini key found. Copy .env.example to .env and add your key, "
                  "or run `dealdesk demo`, which needs no key.", file=sys.stderr)
            return 1
        print(f"Reading {len(inbox)} email{'s' * (len(inbox) != 1)} with Gemini. This can take a few minutes if your key has a "
              "low per-minute limit.", file=sys.stderr)
        client, mode = GeminiClient(MODEL, args.saved, make_sdk(), backup=BACKUP_MODEL), "live"
    else:
        client, mode = ReplayClient(MODEL, args.saved), "saved"

    try:
        own_phone = os.environ.get("OWN_PHONE") or None
        if args.command == "live" and sys.stderr.isatty():
            result = _watched_run(inbox, profile, client, own_phone)
        else:
            result = run(inbox, profile, client, own_phone, mode)
    except KeyRejected:
        print("Gemini rejected the key. Check GEMINI_API_KEY in .env.", file=sys.stderr)
        return 1
    except MissingResponse as error:
        print(f"There is no saved response for {error.label}. The inbox or the prompt has changed since the "
              "responses were saved. Run "
              "`dealdesk live --saved saved` with a Gemini key to create new ones.", file=sys.stderr)
        return 1

    if args.command == "evaluate":
        answers = {label.id: label.category for label in labels}
        baseline = sum(baseline_category(email) == answers[email.id] for email in inbox)
        report = eval_report_md(score(result, labels), baseline, result.mode)
        Path(args.out).mkdir(parents=True, exist_ok=True)
        (Path(args.out) / "evaluation.md").write_text(report, encoding="utf-8")
        print(report)
        return 0

    if args.command == "web":
        target = Path(args.web_out)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page_json(result, profile, inbox, own_phone), encoding="utf-8")
        print(f"Saved {args.web_out}")
        return 0

    summary = summary_md(result, profile)
    _write(result, summary, drafts_md(result, profile), Path(args.out))
    if args.command in ("demo", "live") and _colour():
        terminal.show_summary(summary, terminal.console_for())
        print()
    else:
        print(summary)
    print(f"{_usage_line(result)}\nSaved to {args.out}/: summary.md, drafts.md, results.json")
    if args.command == "live":
        print(f"Gemini's answers were saved in {args.saved.rstrip('/')}/")
        return _report_unread(result)
    return 0
