"""Commands: demo (no key needed) and live."""

import argparse
import os
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from dealdesk.llm import MODEL, GeminiClient, MissingResponse, ReplayClient, cost_usd
from dealdesk.loading import load_inbox, load_profile
from dealdesk.pipeline import Result, run
from dealdesk.report import drafts_md, results_json, summary_md


def make_sdk() -> Any:
    from google import genai
    from google.genai import types

    return genai.Client(http_options=types.HttpOptions(timeout=60_000))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="dealdesk", description="Turn brand emails into clear, checked deals.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (("demo", "use saved Gemini responses; no key needed"), ("live", "call Gemini; needs a key in .env")):
        command = commands.add_parser(name, help=text)
        command.add_argument("--inbox", default="data/inbox.json")
        command.add_argument("--profile", default="data/creator_profile.json")
        command.add_argument("--saved", default="saved", help="folder for Gemini's saved responses")
        command.add_argument("--out", default="output")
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
    return (f"{len(seconds)} Gemini calls, about ${cost_usd(result.usage):.4f} in total. "
            f"Time per call: {seconds[len(seconds) // 2]:.1f}s typical, {seconds[-1]:.1f}s slowest.")


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    load_dotenv(".env")
    try:
        profile, inbox = load_profile(args.profile), load_inbox(args.inbox)
    except (OSError, ValueError) as error:
        print(f"Could not load the input files: {error}", file=sys.stderr)
        return 1

    if args.command == "live":
        if not os.environ.get("GEMINI_API_KEY"):
            print("No Gemini key found. Copy .env.example to .env and add your key, "
                  "or run `dealdesk demo`, which needs no key.", file=sys.stderr)
            return 1
        client, mode = GeminiClient(MODEL, args.saved, make_sdk()), "live"
    else:
        client, mode = ReplayClient(MODEL, args.saved), "saved"

    try:
        result = run(inbox, profile, client, os.environ.get("OWN_PHONE") or None, mode)
    except MissingResponse as error:
        print(f"There is no saved response for {error.label}. The inbox or the prompt has changed since the "
              "responses were saved. Run `dealdesk live` with a Gemini key to create new ones.", file=sys.stderr)
        return 1

    summary = summary_md(result, profile)
    _write(result, summary, drafts_md(result, profile), Path(args.out))
    print(summary)
    print(f"{_usage_line(result)}\nSaved to {args.out}/: summary.md, drafts.md, results.json")
    return 0
