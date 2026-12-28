"""The terminal's interface: `dealdesk app`, live progress and the coloured summary.

It only shows things. Every decision comes from the pipeline, in the form the web page gets it.
"""

import getpass
import json
import os
import re
import tempfile
import threading
import time
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from rich.console import Console
from rich.padding import Padding
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
from rich.rule import Rule
from rich.table import Table
from rich.text import Text

from dealdesk.browser import BrowserError, _profile as checked_profile
from dealdesk.llm import BACKUP_MODEL, MODEL, GeminiClient, KeyRejected, MissingResponse, ReplayClient
from dealdesk.loading import mask
from dealdesk.models import Email, Profile
from dealdesk.pipeline import run
from dealdesk.web import _profile as shown_profile, page_json
from dealdesk.report import FORMATS, WIDTH, clean, visible
from dealdesk.rules import inr

# The web page's four sections: a symbol, a colour that reads on light and dark, and what to do.
LOOK = {
    "attention": ("!", "bold color(160)", "Reply to these first."),
    "check": ("?", "bold color(130)", "Check the sender before you answer."),
    "quick": ("»", "color(31)", "A short answer closes these."),
    "none": ("-", "dim", "Don't reply to these. Report the likely scams."),
}
KINDS = {
    "problem": ("✗ Problem", "bold color(160)"), "warning": ("! Warning", "color(130)"),
    "unknown": ("? Unclear", "color(130)"), "good": ("✓ Passed", "color(28)"), "fact": ("·", ""),
}
HEADING = "bold color(31)"
MAX_EMAILS, MAX_CHARS = 20, 5000  # The same limits as the web page.
REPLAY_SECONDS = 3.0


def console_for(**options) -> Console:
    """Nothing typed or received is ever read as markup."""
    console = Console(markup=False, emoji=False, highlight=False, **options)
    if console.width > 100:
        console.width = 100  # Long lines are hard to read.
    return console


def safe(text: object) -> str:
    """Email text with nothing invisible and no live links. Line breaks stay."""
    text = visible(text).replace("\r\n", "\n").replace("\r", "\n").replace("://", "[:]//")
    return re.sub(r"(www)\.", r"\1[.]", text, flags=re.IGNORECASE)


# Progress that follows the real work.

class _Watched(ThreadPoolExecutor):
    def __init__(self, workers: int, tick):
        super().__init__(workers)
        self.tick = tick

    def map(self, function, items):
        items, done, lock = list(items), [0], threading.Lock()
        self.tick(items, 0, None)

        def one(item):
            result = function(item)
            with lock:
                done[0] += 1
                self.tick(items, done[0], item)
            return result

        return super().map(one, items)

    def __exit__(self, kind, error, trace):
        # After Ctrl+C, don't wait for calls that may be retrying for minutes.
        self.shutdown(wait=kind is not KeyboardInterrupt, cancel_futures=kind is KeyboardInterrupt)
        return False


@contextmanager
def progress(console: Console, emails: int, hide, pace: float = 0):
    """Yields the `executor` for pipeline.run. `hide` masks the creator's details in a subject."""
    columns = (SpinnerColumn(), TextColumn("{task.description}", markup=False), BarColumn(bar_width=16),
               TimeElapsedColumn())
    with Progress(*columns, console=console, redirect_stdout=False, redirect_stderr=False) as bar:
        tasks: list = []

        def stage(workers: int):
            reading = not tasks
            task = bar.add_task("Reading emails" if reading else "Deciding and writing replies", total=None)
            tasks.append(task)

            def tick(items, done, item):
                if item is None:
                    bar.update(task, total=len(items))
                    return
                if reading:
                    subject = clean(hide(item.subject)) or "(no subject)"
                    text = f"Read {done} of {len(items)}: {subject[:32]}{'...' * (len(subject) > 32)}"
                else:
                    text = f"Decided {done} of {len(items)} deals"
                bar.update(task, completed=done, description=text)
                if pace:
                    time.sleep(pace / (2 * emails))

            return _Watched(workers, tick)

        yield stage


def interrupted() -> None:
    """Ctrl+C during a run. Calls still in flight would keep Python open, so leave at once."""
    print("\nStopped.", flush=True)
    os._exit(0)


# The one-page summary, coloured.

def show_summary(summary: str, console: Console) -> None:
    """The same words as the saved summary, with headings and colour."""
    sections = {"Needs attention": "attention", "Check before replying": "check",
                "Quick replies": "quick", "No action needed": "none"}
    blank = True

    def gap() -> None:
        nonlocal blank
        if not blank:
            console.print()
        blank = True

    for block in re.split(r"(?m)^(?=## )", summary):
        style = ""
        for line in _unwrapped(block):
            if not line:
                gap()
                continue
            if line.startswith("## "):
                name = line[3:]
                symbol, style, _ = LOOK.get(sections.get(name), ("■", HEADING, ""))
                count = f" ({block.count('```text')})" if name in sections else ""
                gap()
                console.print(Rule(Text(f"{symbol} {name}{count}", style=style), align="left", style=style))
                blank = False
                continue
            look = ""
            if line.startswith("# "):
                line, look = line[2:], "bold"
            elif line.startswith("**"):
                line, look = line.strip("*"), LOOK["attention"][1]
            elif line.startswith("_"):
                line, look = line.strip("_"), "dim"
            elif line.lstrip().startswith("✗"):
                look = KINDS["problem"][1]
            elif line.lstrip().startswith(("! ", "? ")):
                look = KINDS["warning"][1]
            elif line.startswith("DO "):
                look = "bold"
            elif style and not line.startswith((" ", "FROM", "TRUST", "MATCH", '"')):
                look = "bold"
            # Wrapped lines hang under the words, not under the label or the mark.
            start = re.match(r" *(?:(?:FROM|TRUST|MATCH|DO) +|[✗!?] |\d\. )?", line).end()
            row = Table.grid()
            row.add_column(width=start, no_wrap=True)
            row.add_column()
            row.add_row(Text(line[:start], style=look), Text(line[start:], style=look))
            console.print(row if start else Text(line, style=look))
            blank = False


def _unwrapped(block: str) -> list[str]:
    """The summary's lines, with those it wrapped for a wider page joined again."""
    lines, previous, in_card = [], "", False
    for line in block.splitlines():
        if line.startswith("```"):
            in_card = line == "```text"
            previous = ""
            if in_card:
                lines.append("")
            continue
        indent = len(line) - len(line.lstrip())
        if in_card and previous and indent in (2, 7, 9) and len(previous) + 1 + len(line.split()[0]) > WIDTH:
            lines[-1] += " " + line.lstrip()
        else:
            lines.append(line)
        previous = line
    return lines


# The interactive app.

class Quit(Exception):
    pass


def _hidden(prompt: str) -> str:
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)  # Never fall back to showing the key.
        return getpass.getpass(prompt)


def span(count: int) -> str:
    """The numbers to choose from: "1", or "1-15"."""
    return "1" if count == 1 else f"1-{count}"


class App:
    def __init__(self, inbox, profile, saved, out, make_sdk, console=None, ask=input, secret=_hidden):
        self.saved, self.folder, self.live = saved, Path(out) / "app", Path(out) / "live"
        self.make_sdk, self.ask, self.secret = make_sdk, ask, secret
        self.console = console or console_for()
        self.sample_emails = json.loads(Path(inbox).read_text(encoding="utf-8"))
        self.sample_details = json.loads(Path(profile).read_text(encoding="utf-8"))
        ready = Path("eval/holdout_emails.json")
        self.ready = json.loads(ready.read_text(encoding="utf-8")) if ready.exists() else []
        self.own_phone = os.environ.get("OWN_PHONE") or None
        self.emails = self._load("inbox.json", self.sample_emails, lambda items: [Email.model_validate(i) for i in items])
        self.details = self._load("profile.json", self.sample_details, Profile.model_validate)
        self.data: dict | None = None  # The last assessment, as the web page gets it.
        self.source = self.typed_key = ""
        self.env_rejected = self.running = False

    def _load(self, name, sample, check):
        try:
            value = json.loads((self.folder / name).read_text(encoding="utf-8"))
            check(value)
            return value
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError):
            self.say(f"Your saved edits in {name} couldn't be read, so the sample is used.")
        return json.loads(json.dumps(sample))

    @property
    def pristine(self) -> bool:
        return self.emails == self.sample_emails and self.details == self.sample_details

    def changed(self) -> None:
        """Keep edits in output/app, and drop results that no longer match them."""
        for name, value, sample in (("inbox.json", self.emails, self.sample_emails),
                                    ("profile.json", self.details, self.sample_details)):
            path = self.folder / name
            if value == sample:
                path.unlink(missing_ok=True)
            else:
                self.folder.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
        if self.data:
            self.say("The earlier results are out of date, so they were cleared.", "bold")
        self.data = None

    # Showing things.

    def say(self, text: object = "", style: str = "", indent: int = 0) -> None:
        self.console.print(Padding(Text(str(text), style=style), (0, 0, 0, indent)))

    def title(self, text: str, style: str = HEADING) -> None:
        self.say()
        self.console.print(Rule(Text(text, style=style), align="left", style=style))

    def rows(self, pairs, width: int = 10) -> None:
        table = Table.grid(padding=(0, 1))
        table.add_column(min_width=width, no_wrap=True)
        table.add_column()
        for label, text in pairs:
            style = label[1] if isinstance(label, tuple) else "bold"
            label = label[0] if isinstance(label, tuple) else label
            table.add_row(Text(label, style=style), text if isinstance(text, Text) else Text(str(text)))
        self.console.print(Padding(table, (0, 0, 0, 2)))

    def read(self, prompt: str = "> ") -> str:
        return self.ask(prompt).strip()

    def choose(self, options: list[tuple[str, str]], numbers: int = 0, enter: str = "b") -> str:
        """Show the menu and wait for one of its choices. `enter` is what Enter means here."""
        options = [*options, ("q", "Quit")]
        self.say()
        self.rows([(key, label + ("  (or press Enter)" if key == enter else "")) for key, label in options], 3)
        allowed = {key for key, _ in options} | {str(n) for n in range(1, numbers + 1)}
        while True:
            answer = self.read().lower() or enter
            if answer == "q":
                raise Quit
            if answer in allowed:
                return answer
            self.say("That isn't one of the choices.")

    # Screens.

    def run(self) -> int:
        try:
            self.creators()
        except (Quit, EOFError):
            self.say("\nGoodbye.")
        except KeyboardInterrupt:
            if self.running:
                interrupted()
            self.say("\nGoodbye.")
        return 0

    def creators(self) -> None:
        while True:
            self.title("Brand deal inbox assistant")
            self.say("Whose inbox do you want to open?")
            audience = shown_profile(Profile.model_validate(self.details))["audience"]
            who = " · ".join(f"{a['platform']} {a['size']}" for a in audience)
            self.rows([("1", safe(f"{self.details['name']}, {self.details['niche']}. {who}"))], 3)
            self.choose([("1", "Open this inbox")], enter="1")
            self.overview()

    def overview(self) -> None:
        while True:
            self._overview()
            count = len(self.emails)
            options = []
            if self.data:
                options.append(("s", "See the deals"))
            elif self.pristine:
                options.append(("a", "Assess my emails (replays saved answers, no key needed)"))
            options.append(("l", "Assess live with Gemini (needs your key)"))
            options += [("e", f"Emails: read, add or remove ({count})"), ("d", "Edit rates, rules and details")]
            if not self.pristine:
                options.append(("r", "Reset to the sample emails and details"))
            options.append(("b", "Back"))
            choice = self.choose(options, enter=options[0][0])
            if choice == "b":
                return
            if choice == "s":
                self.deals()
            elif choice == "a":
                self.assess(live=False)
            elif choice == "l":
                self.assess(live=True)
            elif choice == "e":
                self.inbox()
            elif choice == "d":
                self.edit()
            elif self.read("Put back the sample emails and details? y or n: ").lower() == "y":
                self.emails = json.loads(json.dumps(self.sample_emails))
                self.details = json.loads(json.dumps(self.sample_details))
                self.changed()

    def _overview(self) -> None:
        profile = shown_profile(Profile.model_validate(self.details))
        first = safe(profile["name"].split()[0])
        self.title(f"{first}'s overview")
        if self.data:
            counts = [sum(d["section"] == key for d in self.data["deals"]) for key in LOOK]
            for (key, (symbol, style, todo)), section, count in zip(LOOK.items(), self.data["sections"], counts):
                self.say(f"{symbol} {count}  {section['title']}. {todo}", style, 2)
            scams = self.data["scam_emails"]
            self.say(f"{self.data['emails_read']} email{'s' * (self.data['emails_read'] != 1)} read, as of {self.data['today']}. {scams} likely "
                     f"scam{'s' * (scams != 1)}{'. Do not click, sign in or pay.' if scams else '.'}", "bold", 2)
            self.say(self.source, "dim", 2)
        else:
            count = len(self.emails)
            self.say(f"{count} email{'s are' if count != 1 else ' is'} waiting.", "bold", 2)
            if not self.pristine:
                self.say("You've changed the inbox or details, so assessing needs a live run.", "", 2)
        self.say("\nUsual rates", "bold")
        self.rows([(safe(r["name"]), r["price"]) for r in profile["rates"]], 22)
        self.say("Content rules", "bold")
        self.rows([("·", safe(rule)) for rule in profile["rules"]] or [("·", "None.")], 1)
        self.say("Exclusive right now", "bold")
        self.rows([("·", safe(f"{x['brand']}, {x['category']}, until {x['until']}. {x['terms']}"))
                   for x in profile["exclusivity"]] or [("·", "None.")], 1)
        self.say("Use of your content", "bold")
        self.say(safe(profile["usage"]), indent=2)

    # Assessing.

    def _key(self) -> str:
        key = "" if self.env_rejected else os.environ.get("GEMINI_API_KEY", "").strip()
        if key or self.typed_key:
            return key or self.typed_key
        self.say("Paste your Gemini API key. It stays hidden, is never saved, and goes only to Google.")
        self.say("Google may use free-tier content to improve its products, so don't use private emails.")
        try:
            key = self.secret("Key (Enter to cancel): ").strip()
        except getpass.GetPassWarning:
            self.say("This terminal can't hide typing. Put GEMINI_API_KEY in .env instead.")
            return ""
        if key and not re.fullmatch(r"[\x21-\x7e]+", key):
            self.say("That doesn't look like a Gemini API key. Paste the key on its own.")
            return ""
        self.typed_key = key
        return key

    def assess(self, live: bool) -> None:
        if not self.emails:
            self.say("There are no emails. Add one, or reset to the samples.")
            return
        key = self._key() if live else ""
        if live and not key:
            return
        inbox = sorted((Email.model_validate(item) for item in self.emails), key=lambda e: e.received_at)
        profile = Profile.model_validate(self.details)

        def hide(text):
            return mask(text, profile.email, self.own_phone)

        self.data = None
        if live:
            self.title(f"Assessing {len(inbox)} email{'s' * (len(inbox) != 1)} live with Gemini")
            self.say("This can take a few minutes if your key has a low per-minute limit. Ctrl+C stops.", "dim")
        else:
            self.title("Replay of saved Gemini answers (not a live run)")
        pace = REPLAY_SECONDS if not live and self.console.is_terminal else 0
        try:
            client = (GeminiClient(MODEL, self.live, self.make_sdk(key), backup=BACKUP_MODEL) if live
                      else ReplayClient(MODEL, self.saved))
            self.running = True
            with progress(self.console, len(inbox), hide, pace) as executor:
                result = run(inbox, profile, client, self.own_phone, "live" if live else "saved", executor)
        except KeyRejected:
            self.running, self.typed_key, self.env_rejected = False, "", True
            self.say("Gemini didn't accept that API key. Check it and try again.", "bold")
            return
        except MissingResponse:
            self.running = False
            self.say("The saved answers don't match these emails. Assess live instead.", "bold")
            return
        except Exception as error:  # The message could hold the key, so only its type is shown.
            self.running = False
            self.say(f"Something went wrong while assessing the emails ({type(error).__name__}).", "bold")
            return
        self.running = False
        unread = sum(email.facts is None for email in result.emails)
        if unread == len(result.emails):
            self.say("Gemini couldn't read any of your emails. Please try again in a few minutes.", "bold")
            return
        if unread:
            self.say(f"{unread} of {len(result.emails)} emails couldn't be read.", "bold")
        self.data = json.loads(page_json(result, profile, inbox, self.own_phone))
        self.source = (f"Live results from your Gemini key. Answers saved in {self.live}/" if live
                       else "Replay of saved Gemini answers, not a live run.")
        self.deals()

    # Results.

    def deals(self) -> None:
        while True:
            self.title(f"{safe(self.data['creator'])}'s deals, as of {self.data['today']}")
            self.say(self.source, "dim")
            deals = self.data["deals"]  # Already in the sections' order.
            for section in self.data["sections"]:
                symbol, style, todo = LOOK[section["id"]]
                own = [(n, deal) for n, deal in enumerate(deals, 1) if deal["section"] == section["id"]]
                self.say()
                self.say(f"{symbol} {section['title']} ({len(own)})", style)
                if own:
                    self.say(todo, "dim", 2)
                for number, deal in own:
                    head = " · ".join(filter(None, [deal["title"], deal["work"], deal["pay"],
                                                    deal["due"] and f"next date {deal['due']}"]))
                    then = deal["action"] + (f". {deal['why']}" if deal["why"] else "")
                    self.rows([(f"{number:>2}", Text(safe(head), "bold").append("\n" + safe(then), "not bold"))], 2)
            choice = self.choose([(span(len(deals)), "Open a deal"), ("b", "Back to the overview")], len(deals))
            if choice == "b":
                return
            if choice.isdigit():
                self.deal(deals[int(choice) - 1])

    def deal(self, deal: dict) -> None:
        symbol, style, _ = LOOK[deal["section"]]
        section = next(s["title"] for s in self.data["sections"] if s["id"] == deal["section"])
        self.title(safe(deal["title"]), style)
        self.say(f"{symbol} {section} · {deal['category']}", style)
        decision = deal["action"] + (" (your call)" if deal["your_call"] else "")
        facts = [("Decision", Text(decision, "bold")), ("Reason", safe(deal["why"] or "Nothing stands out.")),
                 ("Trust", deal["trust_text"]), ("Pay change", deal["pay_change"])]
        self.rows([(label, text if isinstance(text, Text) else safe(text)) for label, text in facts if text])

        numbers: dict[str, int] = {}
        for finding in deal["findings"]:
            if finding["quoted"]:
                numbers[finding["id"]] = len(numbers) + 1
        groups = [("Terms", ["fact"]), ("Problems and warnings", ["problem", "warning", "unknown"]),
                  (f"{deal['passed']} of 5 checks passed" if deal["passed"] is not None else "Checks", ["good"])]
        for name, kinds in groups:
            found = [f for f in deal["findings"] if f["kind"] in kinds]
            if found or (name.endswith("passed") and deal["passed"] is not None):
                self.say(f"\n{name}", "bold")
                self.rows([(KINDS[f["kind"]], safe(f["text"]) + (f" [{numbers[f['id']]}]" if f["id"] in numbers else ""))
                           for f in found], 1 if kinds == ["fact"] else 9)

        for email in deal["emails"]:
            self.say(f"\nEmail from {safe(email['from'])}, {email['date']}", "bold")
            if numbers:
                self.say("«Marked words» are the proof. Each number matches a line above.", "dim", 2)
            subject = Text("Subject: ").append_text(self._marked(email["subject"], numbers))
            self.console.print(Padding(subject, (0, 0, 0, 2)))
            self.say()
            self.console.print(Padding(self._marked(email["body"], numbers), (0, 0, 0, 2)))
        if deal["draft"]:
            self.say("\nDRAFT, NOT SENT", "bold")
            self.say(safe(deal["draft"]), indent=2)
        self.choose([("b", "Back to the deals")])

    def _marked(self, parts: list[dict], numbers: dict[str, int]) -> Text:
        """The email with quoted words marked. Links are broken even where a mark splits them."""
        full = visible("".join(part["text"] for part in parts))
        text, at, before = Text(), 0, []
        for part in [*parts, {"text": "", "findings": []}]:
            marks = sorted(numbers[id] for id in part["findings"] if id in numbers)
            if marks != before:
                if before:
                    text.append(f"»[{','.join(map(str, before))}]")
                if marks:
                    text.append("«")
                before = marks
            for i in range(at, at + len(part["text"])):
                char = full[i]
                if full.startswith("://", i):
                    char = "[:]"
                elif char == "." and full[max(i - 3, 0):i].lower() == "www":
                    char = "[.]"
                text.append(char, "bold underline" if marks else "")
            at += len(part["text"])
        return text

    # The inbox.

    def inbox(self) -> None:
        while True:
            self.title(f"In the inbox ({len(self.emails)})")
            newest = sorted(self.emails, key=lambda e: Email.model_validate(e).received_at, reverse=True)
            for number, email in enumerate(newest, 1):
                when = Email.model_validate(email).received_at
                line = Text(clean(email["subject"] or "(no subject)"), "bold")
                line.append(f"\n{clean(email['from'])}, {when.day} {when:%b}", "not bold dim")
                self.rows([(f"{number:>2}", line)], 2)
            if not newest:
                self.say("No emails. Add one, or go back and reset to the samples.")
            options = [(span(len(newest)), "Read an email, or remove it")] if newest else []
            options += [("a", "Add your own email"), ("m", "Add a ready-made test email")]
            if newest:
                options.append(("c", "Remove all the emails, to test only your own"))
            options.append(("b", "Back to the overview"))
            choice = self.choose(options, len(newest))
            if choice == "b":
                return
            if choice == "a":
                self.add()
            elif choice == "m":
                self.add_ready()
            elif choice == "c":
                if self.read("Remove all the emails? You can reset to the samples later. y or n: ").lower() == "y":
                    self.emails = []
                    self.changed()
            elif choice.isdigit():
                self.email(newest[int(choice) - 1])

    def email(self, email: dict) -> None:
        self.title(clean(email["subject"] or "(no subject)"))
        self.say(f"From {clean(email['from'])}", "dim")
        self.say()
        self.say(safe(email["body"]), indent=2)
        if self.choose([("x", "Remove this email"), ("b", "Back to the inbox")]) == "x":
            self.emails.remove(email)
            self.say("Email removed.")
            self.changed()

    def _full(self) -> bool:
        if len(self.emails) >= MAX_EMAILS:
            self.say(f"The inbox holds {MAX_EMAILS} emails at most. Remove one to add another.")
            return True
        return False

    def _new(self, email: dict) -> None:
        taken, number = {e["id"] for e in self.emails}, 1
        while f"V-{number}" in taken:
            number += 1
        self.emails.append({**email, "id": f"V-{number}"})
        self.say("Email added.")
        self.changed()

    def add(self) -> None:
        if self._full():
            return
        self.title("Add an email")
        sender = self.read("From, like name@brand.com (Enter to cancel): ")
        if sender.lower() in ("", "b"):
            return
        if sender.lower() == "q":
            raise Quit
        if not re.search(r"\S+@\S+\.\S+", sender):
            self.say("Add who it is from, like name@brand.com.")
            return
        subject = self.read("Subject: ")
        self.say("Message. End with a line that has only a full stop.")
        lines = []
        while (line := self.ask("| ")).strip() != ".":
            lines.append(line)
        body = "\n".join(lines).strip()
        today = self.details["today"]
        day = self.read(f"Date it arrived, YYYY-MM-DD (Enter for {today}): ") or today
        try:
            day = date.fromisoformat(day).isoformat()
        except ValueError:
            self.say("That date isn't valid, so nothing was added.")
            return
        if not body or len(body) > MAX_CHARS or len(subject) > 200:
            self.say(f"Nothing was added. Write a message under {MAX_CHARS} characters "
                     "and a subject under 200.")
            return
        self._new({"from": sender, "subject": subject, "body": body, "received_at": f"{day}T12:00:00+05:30"})

    def add_ready(self) -> None:
        have = {(e["subject"], e["body"]) for e in self.emails}
        left = [e for e in self.ready if (e["subject"], e["body"]) not in have]
        if not left:
            self.say("There are no ready-made emails left to add.")
            return
        if self._full():
            return
        self.title("Ready-made test emails")
        for number, email in enumerate(left, 1):
            self.rows([(f"{number:>2}", clean(email["subject"]))], 2)
        choice = self.choose([(f"1-{len(left)}", "Add it to the inbox"), ("b", "Back to the inbox")], len(left))
        if choice.isdigit():
            self._new(left[int(choice) - 1])

    # Details.

    def edit(self) -> None:
        while True:
            d = self.details
            rates, rules, deals = d["base_rates_inr"], d["content_rules"], d["current_exclusivity"]
            fields = [(label, d[key], ("set", key)) for label, key in
                      (("Name", "name"), ("Niche", "niche"), ("Own email (hidden from the AI)", "email"),
                       ("Today's date", "today"))]
            fields += [(f"Rate for {FORMATS[key][0] if key in FORMATS else key.replace('_', ' ')}", inr(rate), ("rate", key))
                       for key, rate in rates.items()]
            fields += [("Content rule", rule, ("rule", i)) for i, rule in enumerate(rules)]
            fields.append(("Add a content rule", "", ("rule", len(rules))))
            fields += [("Exclusive deal", f"{x['brand']}, {x['category']}, until {x['until']}", ("deal", i))
                       for i, x in enumerate(deals)]
            fields.append(("Add an exclusive deal", "", ("deal", len(deals))))
            fields.append(("Content-use policy", d["usage_rights_policy"], ("set", "usage_rights_policy")))
            self.title("Edit details")
            for number, (label, value, _) in enumerate(fields, 1):
                self.rows([(f"{number:>2}", safe(f"{label}: {value}" if value != "" else label))], 2)
            choice = self.choose([(f"1-{len(fields)}", "Change one"), ("b", "Back to the overview")], len(fields))
            if choice == "b":
                return
            if choice.isdigit():
                self._change(*fields[int(choice) - 1][2])

    def _change(self, kind: str, at) -> None:
        new = json.loads(json.dumps(self.details))
        if kind == "set":
            if not (value := self.read("New value (Enter to keep): ")):
                return
            new[at] = value
        elif kind == "rate":
            if not (value := self.read("New rate in rupees (Enter to keep): ")):
                return
            value = value.replace(",", "")
            if not (value.isascii() and value.isdigit() and int(value) > 0):
                self.say("Each rate must be a whole number of rupees above 0.", "bold")
                return
            new["base_rates_inr"][at] = int(value)
        elif kind == "rule":
            rules = new["content_rules"]
            if not (value := self.read("The rule (Enter to keep, - to remove): ")):
                return
            rules[at:at + 1] = [] if value == "-" else [value]
        else:
            deals = new["current_exclusivity"]
            old = deals[at] if at < len(deals) else {"brand": "", "category": "", "until": "", "terms": ""}
            brand = self.read("Brand (Enter to keep, - to remove): ")
            if brand == "-":
                del deals[at:at + 1]
            else:
                item = {"brand": brand or old["brand"]}
                for key, label in (("category", "Category"), ("until", "Until, YYYY-MM-DD"), ("terms", "Terms")):
                    item[key] = self.read(f"{label} (Enter to keep): ") or old[key]
                if not all(item[key] for key in ("brand", "category", "until")):
                    self.say("Each exclusive deal needs a brand, a category and an end date.", "bold")
                    return
                deals[at:at + 1] = [item]
        if not re.search(r"\d+ months?", new["usage_rights_policy"]):
            self.say('Say in the content-use policy how many months are included, like "3 months".', "bold")
            return
        try:
            with tempfile.TemporaryDirectory() as folder:
                checked_profile(json.dumps(new), Path(folder) / "profile.json")
        except BrowserError as error:
            self.say(safe(error), "bold")
            return
        if new != self.details:
            self.details = new
            self.say("Saved.")
            self.changed()
