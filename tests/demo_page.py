"""The page on a desk that is thrown away at the end, to look at and try without touching your own answers.

    python tests/demo_page.py                    nothing saved yet
    python tests/demo_page.py grace              as if Grace had saved hers (sam and omar work too)
    python tests/demo_page.py grace --port 8791  on a port you pick

The three follow four invented employers, which are played by this computer. An address you paste yourself is a real one, and so
are the employers in the starter packs: the desk asks the real service for them. Each of the three has a few jobs in the tracker
and a filled memory, invented too.
"""
import argparse
import datetime
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


# Employer, title, pay, state, what is due and in how many days, where the proof is or why it is closed, how many days ago it
# was put there. None of these employers exists.
TRACKED = {
    "sam": [
        ("Lantern Lake Museum", "Publication Designer", "$80,000 to $95,000 a year", "Applying", "Pick two book samples", 2, "", 3),
        ("Harbor Policy Institute", "Senior Graphic Designer", "", "Applied", "Ask for news", 6, "confirmation email", 4),
        ("Copperfern Exhibits", "Senior Graphic Designer", "$88,000 to $99,000 a year", "Interview", "Send two times for the call", 1, "", 15),
        ("Thornwick Foods", "Label Designer", "$41 an hour", "Found", "Decide", -1, "", 4),
        ("Harrowmere Studio", "Book Cover Designer", "$75,000 a year", "Closed", "", 0, "They took somebody else", 40),
        ("Thornwick Foods", "Banner Designer", "", "Not for me", "", 0, "", 2)],
    "grace": [
        ("Irkdale Hospital", "Senior Staff Nurse", "\u00a338,000 to \u00a345,000 a year", "Applied", "Ask for news", 4, "", 6),
        ("Larkfield Surgery", "Practice Nurse", "\u00a335,500 a year", "Interview", "Bring the registration card", 2, "their job page says received", 12),
        ("Brackenwater Care", "Staff Nurse", "\u00a334,600 a year", "Closed", "", 0, "", 30)],
    "omar": [
        ("Delta Reed Foods", "Financial Analyst", "EGP 40,000 a month", "Applying", "Translate the CV into English", 3, "", 1),
        ("\u062f\u0627\u0631 \u0648\u0631\u0642\u0629 \u0627\u0644\u0628\u0631\u062f\u064a \u0627\u0644\u0632\u0631\u0642\u0627\u0621",   # the house of the blue papyrus leaf
         "\u0645\u062d\u0627\u0633\u0628 \u0623\u0648\u0644", "", "Applied", "Ask for news", 7, "", 3),   # senior accountant
        ("Nilebridge Trading", "Accountant", "EGP 30,000 a month", "Closed", "", 0, "", 21)],
}


# The rules each of them agreed to: the words, after which job and employer, how many days ago, and whether it is in use.
RULES = {
    "sam": [('Skip jobs with the words "Banner Designer" in the title.', "Banner Designer", "Thornwick Foods", 2, True),
            ("Skip jobs that pay $41 an hour or less.", "Label Designer", "Thornwick Foods", 4, False),
            ("Skip agencies that hide the employer's name.", "Book Cover Designer", "Harrowmere Studio", 40, True)],
    "grace": [("Skip jobs more than 7 miles from Manchester in a straight line, unless they are remote.", "Staff Nurse", "Brackenwater Care", 30, True),
              ("Show the ward type before the pay.", "Senior Staff Nurse", "Irkdale Hospital", 6, True)],
    "omar": [("For jobs abroad, show who pays for the visa.", "Accountant", "Nilebridge Trading", 21, True)],
}
# What each of them wrote on the page of an employer, and how many days ago.
NOTES = {
    "sam": [("Harbor Policy Institute", "Their report on river cities is the best sample to talk about", 3),
            ("Copperfern Exhibits", "The head of exhibits will be on the call", 1)],
    "grace": [("Larkfield Surgery", "They asked about vaccines and wound care", 5), ("Irkdale Hospital", "Second time applying here", 6)],
    "omar": [("Delta Reed Foods", "They want the CV in English and in Arabic", 1)],
}
# The days the desk read: how many days ago, postings, employers that answered, employers that did not, and how many reached them.
DAYS = {"sam": [(4, 31, 4, 0, 3), (3, 31, 4, 0, 3), (2, 22, 3, 1, 2), (1, 29, 4, 0, 3)], "grace": [(6, 27, 4, 0, 2), (1, 28, 4, 0, 2)],
        "omar": [(3, 29, 4, 0, 1), (1, 29, 4, 0, 1)]}


def remember(who: str, home: Path) -> None:
    """The memory that goes with the tracker, written by the desk itself on the days that are over."""
    from desk import day, memory, profile, rules

    mind, me, real = memory.Memory(home), profile.load(ROOT / "samples" / who / "profile.json"), day.now()

    def on(days: int):
        return mock.patch.object(day, "now", lambda: real - datetime.timedelta(days))

    for employer, title, _, state, _, _, _, ago in TRACKED[who]:
        row = {"employer": employer, "title": title, "state": state}
        with on(ago):
            mind.told(None, row | {"state": state if state in ("Found", "Not for me") else "Applying"})
            if state not in ("Found", "Not for me", "Applying"):
                mind.told(row | {"state": "Applying"}, row | {"state": "Applied"})
        if state in ("Interview", "Closed"):
            with on(ago // 2):
                mind.told(row | {"state": "Applied"}, row)
    for employer, words, ago in NOTES[who]:
        with on(ago):
            mind.note(next(page.file.name for page in mind._employers()[0] if page.name == employer), words)
    for words, title, employer, ago, in_use in RULES[who]:
        came = rules.came_after({"title": title, "employer": employer}, day.now().date() - datetime.timedelta(ago))
        mind.rules.add(words, came, mind.rules.mark, me)
        if not in_use:
            mind.rules.switch(next(n for n, rule in enumerate(mind.rules.all(me)) if rule.words == words), False, mind.rules.mark, me)
    for ago, jobs, answered, silent, reached in DAYS[who]:
        mind._log({"jobs": jobs, "answered": answered, "silent": silent, "reached": reached}, day.now() - datetime.timedelta(ago))


def fill(who: str, home: Path) -> None:
    """A tracker and a memory that look as if this person had used the desk for some weeks."""
    from desk import day, profile, tracker

    table, today = tracker.Table(None), day.now().date()
    for employer, title, pay, state, what, days, words, ago in TRACKED[who]:
        added = today - datetime.timedelta(ago)
        table.rows.append([])
        table.put(-1, employer=employer, title=title, state=state, pay=pay or tracker.NO_PAY, kind="Full time", next=what,
                  due=day.on(today + datetime.timedelta(days)) if what else "", added=day.on(added),
                  link=f"https://example.org/{len(table.rows)}")
        if state in ("Applied", "Interview"):
            table.put(-1, proof=tracker.YOUR_WORD, said=day.on(added), where=words)
        elif state == "Closed":
            table.put(-1, why=words or tracker.YOU_CLOSED)
    profile.put(table.written(), Path(home) / tracker.FILE)
    remember(who, Path(home))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("who", nargs="?", choices=("sam", "grace", "omar"), help="whose answers are there already")
    ap.add_argument("--port", type=int, default=0)
    args = ap.parse_args()
    with tempfile.TemporaryDirectory(prefix="jobdesk-demo-", ignore_cleanup_errors=True) as home:
        os.environ["JOBDESK_FOLDER"] = home
        import fake_boards
        import open_desk

        fake_boards.go_online()

        if args.who:
            answers = json.loads((ROOT / "samples" / args.who / "profile.json").read_text(encoding="utf-8"))
            Path(home, "profile.json").write_text(json.dumps(answers | {"employers": fake_boards.ALL}), encoding="utf-8")
            fill(args.who, Path(home))
        with fake_boards.Services(also_real=True):
            return open_desk.main(["--no-browser", "--port", str(args.port)])


if __name__ == "__main__":
    sys.exit(main())
