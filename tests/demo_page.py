"""The page on a desk that is thrown away at the end, to look at and try without touching your own answers.

    python tests/demo_page.py                    nothing saved yet
    python tests/demo_page.py grace              as if Grace had saved hers (sam and omar work too)
    python tests/demo_page.py sam --keys         as if Sam had a key for the job sites that want one. The keys are played too
    python tests/demo_page.py grace --by-itself  as if the desk had looked by itself this morning
    python tests/demo_page.py grace --port 8791  on a port you pick

The three follow four invented employers and have their field searched too. The employers and the job sites are played by this computer, and the Job board
is filled already. Nothing is asked of a real job site. An address you paste yourself is a real one, and so are the employers in the starter packs: the desk
asks the real service for them. Each of the three has a few jobs in the tracker and a filled memory, invented too.
Your own .env is never opened here, so no key of yours is used. "Look for me" works too, with a played scheduler: no task gets on your computer.
"Try your AI" in Set up works with every choice, and so does the reading of the postings on Today. All of these AIs are played: none is started or asked, nothing is used of a plan, and
nothing is paid. The employers that "Find more employers for me" on the Job board finds are played too. What it says there about how well an AI did is as invented as everything else.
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


def more_jobs(on_the_sites: dict) -> None:
    """What the played job sites have open besides the few jobs the tests need, so that the board looks like one of a real day."""
    from fake_sites import adzuna, arbeitnow, himalayas, jobicy, nhs, reed, usajobs

    pay = ("\u00a331500.00 to \u00a338200.00", "\u00a333000.00 to \u00a337000.00", "\u00a336200.00 to \u00a341800.00", "\u00a330100.00 to \u00a334700.00")
    on_the_sites["nhs"] += [
        nhs("Senior Staff Nurse, Theatres", days=4, closes=12, pay="\u00a339900.00 to \u00a346300.00"), nhs("Staff Nurse, Community Team", "Brackenwater Care", "Stockport, SK1 9ZZ", 5, 6, pay[1]),
        nhs("Practice Nurse", "Medlockside Practice", "Ashton-under-Lyne, OL6 9ZZ", 6, 5, pay[2]), nhs("Staff Nurse, Renal Unit", place="Oldham, OL1 9ZZ", days=7, closes=10, pay=pay[0]),
        nhs("Practice Nurse, Long Term Conditions", "Larkfield Surgery", "Sale, M33 9ZZ", 9, 4, pay[2]),
        nhs("Registered Nurse", "Brackenwater Care", days=3, closes=7, pay=pay[3]), nhs("Registered Nurse, Nights", "Fernacre Hospice", "Altrincham, WA14 9ZZ", 6, 5, pay[1]),
        nhs("Registered Nurse, Dialysis", place="Oldham, OL1 9ZZ", days=11, closes=2, pay=pay[0]), nhs("Band 5 Nurse, Surgical Assessment", days=2, closes=11, pay=pay[0]),
        nhs("Treatment Room Nurse", "Larkfield Surgery", "Salford, M5 9ZZ", 4, 8, pay[3]), nhs("Treatment Room Nurse", "Medlockside Practice", "Ashton-under-Lyne, OL6 9ZZ", 8, 3, pay[3]),
        nhs("Ward Clerk", days=3), nhs("Nurse Recruiter", "Pellbrook Care", days=5)]
    on_the_sites["arbeitnow-uk"] += [arbeitnow("Staff Nurse, Day Surgery", "Fernacre Hospice", "Bury", 12, text="We pay \u00a333,000 a year."),
                                     arbeitnow("Registered Nurse, Intermediate Care", "Pellbrook Care", "Salford", 7, text="We pay \u00a334,500 a year.")]
    on_the_sites["himalayas"] += [
        himalayas("Finance Analyst, Subscriptions", days=4, pay=(39000, 47000), money="USD"), himalayas("FP&A Analyst", "Oakstave Books", days=7, pay=(45000, 55000), money="USD"),
        himalayas("Senior Accountant, Group", "Copperline Travel", days=5), himalayas("Accounting Officer", "Saltmarsh Health", days=8),
        himalayas("Senior Graphic Designer", "Oakstave Books", ["United States"], 2, pay=(84000, 98000), money="USD"),
        himalayas("Visual Designer, Reports", "Oakstave Books", ["United States"], 3, pay=(79000, 91000), money="USD"),
        himalayas("Communication Designer", "Saltmarsh Health", ["United States"], 4, pay=(83000, 95000), money="USD"),
        himalayas("Brand Designer, Campaigns", "Copperline Travel", ["Canada", "United States"], 5), himalayas("Brand Designer", "Marram Logistics", ["Germany"], 3),
        himalayas("UX Designer", there=["United States"], days=2)]
    on_the_sites["jobicy"] += [jobicy("Visual Designer", "Copperline Travel", "Canada", 6), jobicy("Financial Analyst, Reporting", "Copperline Travel", "EMEA", 5)]
    # For somebody with a key: what the three other sites have around Washington, DC and around Manchester.
    dc, maryland, virginia, uk = ("US", "District of Columbia", "Washington"), ("US", "Maryland", "Montgomery County"), ("US", "Virginia"), ("UK", "North West England", "Greater Manchester")
    on_the_sites["adzuna-us"] += [
        adzuna("Senior Graphic Designer, Exhibitions", "Quarry Lane Theatre", dc, 2, (86000, 97500)), adzuna("Brand Designer", "Tidewater Press", (*virginia, "Alexandria"), 3, (90000, 104000)),
        adzuna("Graphic Designer", "Wrenfield College", (*virginia, "Falls Church"), 5, (81000, 88000)), adzuna("Graphic Designer, Part Time", "Larkspur Museum", dc, 6, (52000, 52000), time="part_time"),
        adzuna("Graphic Designer", "Copperline Travel", (*maryland, "Bethesda"), 8, (83250.5, 83250.5), True), adzuna("Graphic Designer", "Copperline Travel", dc, 9, (83000, 94000)),
        adzuna("Visual Designer, Reports", "Tidewater Press", dc, 4, (87000, 99000)), adzuna("Visual Designer", "Quarry Lane Theatre", (*maryland, "Bethesda"), 7),
        adzuna("Editorial Designer", "Tidewater Press", (*virginia, "Alexandria"), 6, (82000, 90000)), adzuna("Brand Designer, Contract", "Saltmarsh Health", dc, 3, (95, 95), kind="contract")]
    on_the_sites["usajobs"] += [
        usajobs("Senior Graphic Designer", "Paper Archive", days=5, closes=9, pay=("104604", "135987", "PA")), usajobs("Visual Designer (Maps)", "Bridge Survey", days=6, closes=4),
        usajobs("Publication Designer", "Bridge Survey", ["Alexandria, Virginia", "Baltimore, Maryland"], 7, 6), usajobs("Brand Designer", "Bureau of River Charts", days=8, closes=20, remote=True)]
    on_the_sites["reed"] += [reed("Practice Nurse", "Fernacre Hospice", "Salford", 3, pay=(35500, 39000)), reed("Registered Nurse", "Thornwick Foods", "Stockport", 5, pay=(33500, 36500)),
                             reed("Senior Staff Nurse, Nights", "Brackenwater Care", "Manchester", 6, pay=(38000, 44000))]
    on_the_sites["adzuna-gb"] += [adzuna("Registered Nurse", "Pellbrook Care", (*uk, "Salford"), 6, (33000, 36000), text="You visit people at home..."),
                                  adzuna("Senior Staff Nurse, Theatres", "Irkdale Hospital", (*uk, "Manchester"), 4, (39900, 46300), text="You work in our theatres...")]


# What stands in a few postings of the four employers, so that there is something to quote when a played AI reads them on Today.
TEXTS = {("lever", "pellbrook", "Staff Nurse"): "You look after adults on our acute ward. Every fourth week you work nights and weekends. ",
         ("lever", "pellbrook", "Practice Nurse"): "You see patients in our clinic in Salford, Monday to Friday. You drive to the ones who can't come, so you need your own car. ",
         ("greenhouse", "thornwick", "Senior Graphic Designer"): "You lay out our reports and keep the templates in order. The team spends two nights a week away from home at our farms. ",
         ("ashby", "harrowmere", "Publication Designer"): "You lay out our books and look after the templates. We work Monday to Friday. ",
         ("ashby", "harrowmere", "Brand Designer"): "You keep the brand and its templates in order for our shops in Toronto. ",
         ("workable", "quillmarsh", "Senior Accountant"): "You close the books at the month end and write the reports for our owners. We can't sponsor work permits. "}
_FIELD = {"lever": "descriptionPlain", "ashby": "descriptionPlain", "workable": "description", "greenhouse": "content"}


def more_to_quote(jobs: dict) -> None:
    for (service, employer, title), words in TEXTS.items():
        for job in jobs[service][employer]:
            if (job.get("text") or job.get("title")) == title:
                job[_FIELD[service]] = job[_FIELD[service]] + ("&lt;p&gt;" + words + "&lt;/p&gt;" if service == "greenhouse" else f"\n{words}")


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


def with_a_key(answers: dict) -> list[str]:
    """The sites that suit these answers at first, and the ones with a key too."""
    from desk import profile, sites

    me = profile.load(answers)
    return [site for site in sites.offered(me) if site in sites.ticked(me) or sites.SITES[site].key]


def look_once(home: Path) -> None:
    """The first look at the job sites, so that the board is filled when the page opens. It is quick, because everybody who is asked is played."""
    from desk import boards, server

    with mock.patch.object(boards, "PAUSE", 0):
        server.Folder(home).board(look=True)


def look_by_itself(home: Path, on_the_sites: dict) -> None:
    """The desk looked on the day before, somebody picked seven o'clock, and since then three jobs came in. The scheduler is played, see fake_timers.py."""
    from desk import boards, byself, day, server
    from fake_sites import nhs

    setting = {"often": "every day", "at": "07:00", "day": "Monday"}
    due = byself.last_due(setting, day.now())
    with mock.patch.object(boards, "PAUSE", 0):
        with mock.patch.object(day, "now", lambda: due - datetime.timedelta(hours=20)):
            desk = server.Folder(home)
            desk.board(look=True)
            desk.today(read=True)
            desk.switch(setting, [], "")
        with mock.patch.object(day, "now", lambda: due):
            for title, employer in (("Staff Nurse, Day Ward", "Heronsgate Hospital"), ("Practice Nurse", "Brackenwater Care"), ("Staff Nurse, Outpatients", "Fernacre Hospice")):
                on_the_sites["nhs"].append(nhs(title, employer, days=0, closes=14))
            byself.run(home)


# What the played AIs do with the 27 postings, one after the other: most of it right, one with quotes that are nowhere, and one without an answer.
READS = {"does": ["well"] * 4 + ["made up"] + ["well"] * 7 + ["badly", "well"], "waits": 0.5, "model": "a played model", "again": 27}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("who", nargs="?", choices=("sam", "grace", "omar"), help="whose answers are there already")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--keys", action="store_true", help="with a played key for each job site that wants one, and a tick at the ones that suit")
    ap.add_argument("--by-itself", action="store_true", help="as if the desk had looked by itself this morning")
    args = ap.parse_args()
    with tempfile.TemporaryDirectory(prefix="jobdesk-demo-", ignore_cleanup_errors=True) as home:
        os.environ["JOBDESK_FOLDER"] = home
        import fake_boards
        import fake_ais
        import played_scout
        import open_desk

        fake_boards.go_online()

        if args.who:
            answers = json.loads((ROOT / "samples" / args.who / "profile.json").read_text(encoding="utf-8"))
            answers |= {"employers": fake_boards.ALL, "search": {"mind": "both"}}
            if args.keys:
                answers["search"]["sites"] = with_a_key(answers)
            Path(home, "profile.json").write_text(json.dumps(answers), encoding="utf-8")
            fill(args.who, Path(home))
        with fake_boards.Services(also_real=True) as played, fake_ais.Played() as ais:
            ais.everybody(**READS)
            played_scout.put(played.jobs)
            more_jobs(played.sites.jobs)
            more_to_quote(played.jobs)
            for job in played.sites.jobs["himalayas"]:   # the played ones all keep books, and a designer does not
                if "Designer" in job["title"]:
                    job |= {name: words.replace("You keep the books of a small company", "You look after the brand and lay out our reports") for name, words in job.items() if isinstance(words, str)}
            if args.keys:
                played.give("reed", "adzuna", "usajobs")
            if args.who and args.by_itself:
                look_by_itself(Path(home), played.sites.jobs)
            elif args.who:
                look_once(Path(home))
            with mock.patch.object(open_desk.server.Desk, "demo", True):
                return open_desk.main(["--no-browser", "--port", str(args.port)])


if __name__ == "__main__":
    sys.exit(main())
