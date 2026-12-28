"""Checks every promise the Set up page makes, for free. It needs Python and nothing else, just like the page.

    python tests/test_page.py
    python tests/test_page.py Guard      one group

Every test has a desk of its own, in a folder that is thrown away, so nobody's real answers are touched."""
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
THROWAWAY = tempfile.TemporaryDirectory(prefix="jobdesk-page-", ignore_cleanup_errors=True)
os.environ["JOBDESK_FOLDER"] = THROWAWAY.name

import fake_boards  # noqa: E402
import fake_ais  # noqa: E402
import fake_timers  # noqa: E402
import open_desk  # noqa: E402
from desk import board, boards, byself, day, folder, form, memory, packs, pages, pay, profile, rules, server, shape, sites, tracker, tryout  # noqa: E402

EXPECTED = json.loads((ROOT / "tests" / "expected_setup.json").read_text(encoding="utf-8"))
PEOPLE = {who: p["profile"] for who, p in EXPECTED["people"].items()}
SAVED = ["memory/about.md", "profile.json"]   # what a save in Set up writes


def answers(who: str = "grace", **changes) -> dict:
    """A sample person's answers, with some of them changed: answers("sam", pay={"lowest": 1})."""
    raw = json.loads(json.dumps(PEOPLE[who]))
    for part, new in changes.items():
        raw[part] = {**raw.get(part, {}), **new} if isinstance(new, dict) else new
    return raw


class Served(unittest.TestCase):
    """A running desk with an empty folder. The four job services are played by this computer."""

    def setUp(self):
        self.four = self.enterContext(fake_boards.Services())
        self.home = Path(tempfile.mkdtemp(dir=THROWAWAY.name))
        self.file = self.home / "profile.json"
        self.desk = self.start()

    def start(self, port: int = 0) -> server.Desk:
        desk = server.Desk(self.home, port)
        threading.Thread(target=desk.serve_forever, args=[0.02], daemon=True).start()
        self.addCleanup(self.stop, desk)
        return desk

    @staticmethod
    def stop(desk: server.Desk) -> None:
        desk.shutdown()
        desk.server_close()

    def send(self, where: str, body=None, *, data: bytes | None = None, **headers) -> tuple[int, str]:
        """One request the way the page sends it. A header named here takes the place of the right one, and None leaves
        it out. Without a body it is a GET."""
        right = {} if body is None and data is None else {"Origin": self.desk.url[:-1], "X_Desk_Key": self.desk.key}
        sent = {name.replace("_", "-"): value for name, value in (right | headers).items() if value is not None}
        data = json.dumps(body).encode() if data is None and body is not None else data
        try:
            with urllib.request.urlopen(urllib.request.Request(self.desk.url + where, data, sent), timeout=10) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as refused:
            with refused:
                return refused.code, refused.read().decode()

    def ask(self, where: str, **body) -> dict:
        code, words = self.send(where, body)
        self.assertEqual(code, 200, words)
        return json.loads(words)

    def save(self, raw: dict, mark: str | None = None) -> dict:
        return self.ask("save", answers=raw, mark=self.ask("open")["mark"] if mark is None else mark)

    def files(self) -> list:
        """Every file in the person's folder, also the ones further down."""
        return sorted(p.relative_to(self.home).as_posix() for p in self.home.rglob("*") if p.is_file())

    def everything(self) -> dict:
        return {name: (self.home / name).read_bytes() for name in self.files()}

    def nothing_written(self) -> None:
        self.assertEqual(self.files(), [])


class Page(Served):
    """Open, look, save, and what happens to the file."""

    def test_with_nothing_saved_it_shows_the_desks_own_defaults(self):
        got = self.ask("open")
        self.assertEqual((got["answers"], got["mark"], got["mind"]), (profile.load({}), "", "yes"))
        self.assertEqual(got["words"], "Nothing is saved yet.")
        self.nothing_written()

    def test_what_is_saved_is_there_when_it_is_opened_again(self):
        """Every setup the desk knows, and answers no list on the page has to offer."""
        odd = answers("sam", work={"industry": "Beekeeping", "titles": ["Florist, Weddings"]}, place={"distance": "15 km"},
                      pay={"per": "week", "lowest": 1234.5}, reader={"model": "code", "jobs_per_day": 7, "most_per_day": 0.25})
        for raw in [*PEOPLE.values(), odd]:
            self.assertTrue(self.save(raw)["words"].startswith(f"Saved in {self.file}."))
            got = self.ask("open")
            self.assertEqual(got["answers"], raw)
            self.assertEqual(profile.load(self.file), raw, "the rest of the desk reads the same answers")
            self.assertEqual((got["words"], got["file"]), ("These are your saved answers.", str(self.file)))
        self.assertEqual(self.files(), SAVED, "with no employer heard from, it writes the answers and the page about the person, and nothing else")

    def test_it_writes_the_files_it_names_and_no_other(self):
        """The answers, the last reading, the tracker, the memory, the reports and the rules about pay. Looking writes nothing."""
        def looking_writes_nothing():
            before = self.everything()
            for where in ("open", "today", "tracker", "memory"):
                self.ask(where)
            self.ask("find", words="nurse")
            self.assertEqual(self.everything(), before)

        looking_writes_nothing()
        self.save(answers("grace", employers=fake_boards.ALL))
        self.assertEqual(self.files(), SAVED)
        looking_writes_nothing()
        self.assertEqual(self.four.asked, [], "and it asks nobody")
        got, report = self.ask("read"), f"reports/{day.now():%Y-%m-%d}.md"
        self.assertEqual(self.files(), ["claude_reading.json", "last_reading.json", "memory/about.md", "memory/log.md", "profile.json", report])
        first, second = (one["key"] for one in got["lists"][0]["jobs"][:2])
        got = self.ask("decide", job=first, choice="later", mark=got["mark"])["page"]
        got = self.ask("decide", job=second, choice="no", mark=got["mark"])["page"]
        for words in ("Skip jobs that pay \u00a320 an hour or less.", "Show the ward type first."):
            looking_writes_nothing()
            before = self.files()
            self.assertEqual([self.ask(where, job=second, choice="title", words=words).get("refused", "") for where in ("why", "words")], ["", ""])
            self.assertEqual(self.files(), before, "a rule that is only suggested is written nowhere")
            got = self.ask("agree", job=second, words=words, ruled=got["ruled"])["page"]
        self.assertEqual(self.files(), ["claude_reading.json", "last_reading.json", "memory/about.md", "memory/employers/Pellbrook.md", "memory/log.md", "memory/rules.md",
                                        "pay_rules.md", "profile.json", report, "tracker.csv"])
        said = dict(self.ask("open")["lines"])["What it writes"]
        for name in ("profile.json", "last_reading.json", "claude_reading.json", "tracker.csv", "pay_rules.md", "memory", "reports"):
            self.assertIn(name, said, "the panel names every file and both folders")
        for name in ("profile.json", "last_reading.json", "claude_reading.json", "tracker.csv", "pay_rules.md", "about.md", "rules.md", "log.md", "employers", "reports"):
            self.assertIn(name, " ".join(server.__doc__.split()))

    def test_it_shows_and_writes_exactly_what_the_desk_says(self):
        for who, want in EXPECTED["people"].items():
            with self.subTest(who):
                got = self.ask("look", answers=want["profile"])
                self.assertEqual(got["lines"], [list(line) for line in want["panel"].items()])
                self.save(want["profile"])
                self.assertEqual(self.file.read_text(encoding="utf-8"), got["text"])

    def test_answers_come_in_the_way_they_were_typed(self):
        typed = answers("grace", pay={"lowest": " 34,000 "}, place={"distance": "10"},
                        reader={"jobs_per_day": "7", "most_per_day": ""})
        self.save(typed)
        me = profile.load(self.file)
        self.assertEqual((me["pay"]["lowest"], me["place"]["distance"], me["reader"]["jobs_per_day"]), (34000, "10 miles", 7))

    def test_a_bad_answer_is_named_and_nothing_is_saved(self):
        for where, value, words in (("pay.lowest", "a lot", "a lot"), ("pay.lowest", "45.000", "without the dot"),
                                    ("place.distance", "near", "miles or km"), ("reader.jobs_per_day", "2.5", "whole number"),
                                    ("reader.jobs_per_day", "0", "1 or more"), ("reader.most_per_day", "-1", "0 or more"),
                                    ("place.country", "Narnia", "Narnia"), ("place.also", ["Atlantis"], "Atlantis")):
            part, name = where.split(".")
            raw = answers("grace", **{part: {name: value}})
            for got in (self.ask("look", answers=raw), self.save(raw)):
                self.assertEqual(list(got.get("problems", {})), [where])
                self.assertIn(words, got["problems"][where])
                self.assertNotIn("lines", got)
        got = self.save(answers("grace", pay={"lowest": "a lot"}, place={"distance": "near"}))
        self.assertEqual(set(got["problems"]), {"pay.lowest", "place.distance"})
        self.nothing_written()

    def test_a_new_country_brings_its_own_money_period_and_distance(self):
        got = self.ask("look", answers=answers("sam", place={"country": "Egypt"}), moved=True)
        self.assertEqual(got["put"], {"pay.currency": "EGP", "pay.per": "month", "place.distance": "15 km"})
        self.assertIn("Full time, from EGP 80,000 a month. Pay in another", dict(got["lines"])["Your main list"])
        self.assertEqual(self.ask("look", answers=answers("sam", place={"country": "Egypt"}))["put"], {})

    def test_a_file_the_desk_cant_read_is_explained_and_left_as_it_is(self):
        for broken, words in ((b'{"name": "Ada",\n "work": {"titles": ["Chef" "Baker"]}}', "line 2"), (b"", "line 1"),
                              (b'["Chef"]', "curly brackets"), ('{"name": "Zoë"}'.encode("cp1252"), "UTF-8"),
                              (b'{"place": {"country": "Narnia"}, "pay": {"lowest": "a lot"}}', "Narnia"),
                              (b'{"work": {"titels": ["Chef"]}}', "titels")):
            with self.subTest(words):
                self.file.write_bytes(broken)
                got = self.ask("open")
                self.assertIn(words, " ".join(got["broken"]))
                self.assertNotIn("answers", got)
                for mark in ("", "of another day"):
                    refused = self.save(answers(), mark)
                    self.assertRegex(refused.get("refused", ""), r"^Nothing is saved")
                    self.assertNotIn("mark", refused, "there is no way to save over it from the page")
                self.assertEqual(self.file.read_bytes(), broken)
        self.assertEqual(len(self.ask("open")["broken"]), 1)
        self.file.write_bytes(b'{"place": {"country": "Narnia"}, "pay": {"lowest": "a lot"}}')
        self.assertEqual(len(self.ask("open")["broken"]), 2, "every answer that needs fixing is named")

    def test_a_file_that_changed_is_not_written_over_without_saying_so(self):
        self.save(answers("grace"))
        mark = self.ask("open")["mark"]
        theirs = profile.save(profile.load(answers("omar")), self.file)
        got = self.save(answers("sam"), mark)
        self.assertRegex(got["words"], "changed by something else")
        self.assertEqual(self.file.read_bytes(), theirs)
        self.assertIn("Saved in", self.save(answers("sam"), got["changed"])["words"], "a second press, after being told")
        self.assertEqual(profile.load(self.file), PEOPLE["sam"])

    def test_a_file_that_changed_twice_is_told_twice(self):
        got = self.save(answers("sam"), "of another day") if self.save(answers("grace")) else {}
        theirs = profile.save(profile.load(answers("omar")), self.file)
        self.assertIn("changed", self.save(answers("sam"), got["changed"]))
        self.assertEqual(self.file.read_bytes(), theirs)

    def test_a_file_that_appeared_since_is_noticed_and_one_that_is_gone_is_written_again(self):
        profile.save(profile.load(answers("omar")), self.file)
        self.assertIn("changed", self.save(answers("sam"), ""))
        self.assertEqual(profile.load(self.file), PEOPLE["omar"])
        mark = self.ask("open")["mark"]
        self.file.unlink()
        self.assertIn("Saved in", self.save(answers("sam"), mark)["words"])

    def test_two_pages_that_save_at_once_dont_write_over_each_other(self):
        self.save(answers("grace"))
        mark, got = self.ask("open")["mark"], []
        pages = [threading.Thread(target=lambda raw: got.append(self.save(raw, mark)), args=[answers(who)])
                 for who in ("sam", "omar") * 4]
        for page in pages:
            page.start()
        for page in pages:
            page.join()
        first = [g for g in got if "changed" not in g]
        self.assertTrue(first and all(g["answers"] == first[0]["answers"] for g in first), "one won, the others were told")
        self.assertEqual(profile.load(self.file), first[0]["answers"])

    def test_a_save_that_fails_is_explained_and_the_old_file_stays(self):
        self.save(answers("grace"))
        old = self.file.read_bytes()
        with mock.patch.object(profile.os, "replace", side_effect=PermissionError(13, "Permission denied")), \
                mock.patch.object(profile.time, "sleep"):
            got = self.save(answers("sam"))
        self.assertRegex(got["refused"], r"^Nothing is saved, because .* can't be written \(permission denied\)\.$")
        self.assertEqual(self.file.read_bytes(), old)

    def test_without_a_job_title_it_says_what_is_missing(self):
        self.assertIn("Add a job title", self.save(profile.load({}))["words"])
        self.assertNotIn("Add a job title", self.save(answers())["words"])
        self.assertIn("Add an employer", self.save(answers())["words"])
        self.assertNotIn("Add an employer", self.save(answers(employers=fake_boards.ALL))["words"])

    def test_the_file_is_named_the_short_way_in_the_desks_own_folder(self):
        with mock.patch.object(server, "ROOT", self.home.parent):
            self.assertEqual(self.desk.name, str(Path(self.home.name) / "profile.json"))
        self.assertEqual(self.desk.name, str(self.file))
        with mock.patch.dict(os.environ, JOBDESK_FOLDER=""):
            self.assertEqual(folder(), ROOT / "my_desk")

    def test_something_unexpected_is_said_and_saves_nothing(self):
        with mock.patch.object(server.shape, "summary", side_effect=ZeroDivisionError), mock.patch("sys.stderr"):
            code, words = self.send("look", {"answers": answers()})
        self.assertEqual(code, 500)
        self.assertRegex(words, r"^Something went wrong")
        for body in (b"", b"[]", b"not json", b'{"answers": 5}', b"\xff\xfe"):
            self.assertEqual(self.send("save", data=body)[0], 400, body)
        self.nothing_written()


class Employers(Served):
    """The new question in Set up, and Today, the way the page asks for them."""

    def test_an_employer_is_found_by_the_address_of_its_job_page(self):
        for address, name, words in (("https://boards.greenhouse.io/thornwick/jobs/12", "Thornwick Foods", "17 open jobs"),
                                     ("jobs.lever.co/pellbrook", "Pellbrook", "5 open jobs"),
                                     ("https://jobs.ashbyhq.com/harrowmere?utm_source=x", "Harrowmere", "4 open jobs"),
                                     (" https://apply.workable.com/quillmarsh/ ", "Quillmarsh Hotels", "3 open jobs")):
            got = self.ask("employer", address=address)
            self.assertEqual((got["name"], got["words"]), (name, words))
            self.assertIn(got["address"], fake_boards.ALL)
        self.assertEqual(len(self.four.asked), 4, "each was asked once")
        self.nothing_written()

    def test_an_address_that_is_no_use_gets_a_sentence_and_an_empty_one_does_not(self):
        self.four.jobs["ashby"]["emptyhall"] = []
        self.assertEqual(self.ask("employer", address="https://jobs.ashbyhq.com/emptyhall")["words"], "No open jobs now")
        self.assertEqual(self.ask("employer", address="https://jobs.ashbyhq.com/nobody-here").get("problem"),
                         'Ashby has no job page under the name "nobody-here", so check the address.')
        self.assertIn("example.org", self.ask("employer", address="https://example.org/jobs")["problem"])
        self.assertIn("LinkedIn", self.ask("employer", address="https://www.linkedin.com/company/x")["problem"])
        self.assertEqual([name for _, name, _ in self.four.asked], ["emptyhall", "nobody-here"], "the others were not asked at all")
        got = self.ask("employer", address="https://jobs.lever.co/broken")   # a bad moment is no reason to refuse it
        self.assertEqual((got["words"], got["address"]), ("Did not answer", "https://jobs.lever.co/broken"))

    def test_the_employers_come_back_with_their_names(self):
        for address in fake_boards.ALL:
            self.ask("employer", address=address)
        self.save(answers("omar", employers=fake_boards.ALL))
        self.assertEqual(self.files(), ["last_reading.json", *SAVED])
        self.assertEqual(json.loads(self.file.read_text(encoding="utf-8"))["employers"], fake_boards.ALL)
        self.desk, asked = self.start(), len(self.four.asked)   # the desk is closed and opened again
        got = self.ask("open")
        self.assertEqual([one["words"] for one in got["employers"]], ["17 open jobs", "5 open jobs", "4 open jobs", "3 open jobs"])
        self.assertEqual([one["name"] for one in got["employers"]], ["Thornwick Foods", "Pellbrook", "Harrowmere", "Quillmarsh Hotels"])
        self.assertEqual(self.ask("today")["lists"][0]["jobs"][0]["title"], "Senior Accountant")
        self.assertEqual(len(self.four.asked), asked, "nobody is asked again for that")

    def test_an_employer_that_was_only_tried_is_not_written_down(self):
        self.ask("employer", address=fake_boards.ALL[0])
        self.save(answers("omar", employers=fake_boards.ALL[3:]))
        self.assertEqual(self.files(), SAVED)
        self.ask("read")
        self.assertNotIn("thornwick", b"".join(self.everything().values()).decode("utf-8").lower())

    def test_an_employer_taken_out_of_set_up_is_gone_from_today_and_from_the_file(self):
        self.save(answers("omar", employers=fake_boards.ALL))
        self.ask("read")
        self.save(answers("omar", employers=fake_boards.ALL[:3]))
        self.assertNotIn("quillmarsh", (self.home / "last_reading.json").read_text(encoding="utf-8").lower())
        self.assertNotIn("Quillmarsh", json.dumps(self.ask("today")))

    def test_a_file_from_before_this_question_still_opens(self):
        old = {part: said for part, said in answers("grace").items() if part != "employers"}
        self.file.write_text(json.dumps(old), encoding="utf-8")
        got = self.ask("open")
        self.assertEqual((got["words"], got["answers"]["employers"]), ("These are your saved answers.", []))
        self.assertIn("Saved in", self.save(got["answers"], got["mark"])["words"])

    def test_one_press_asks_every_employer_once(self):
        self.save(answers("omar", employers=fake_boards.ALL))
        got = self.ask("read")
        self.assertEqual(sorted(name for _, name, _ in self.four.asked), sorted(fake_boards.NAMES))
        self.assertRegex(got["state"], r"^Read on \d+ [A-Z][a-z]+ \d{4} at \d\d:\d\d\. 29 open jobs at 4 employers\.$")
        self.assertEqual([job["title"] for job in got["lists"][0]["jobs"]], ["Senior Accountant"])

    def test_two_presses_at_once_ask_once(self):
        self.save(answers("omar", employers=fake_boards.ALL))
        self.four.wait, got = 0.3, []
        presses = [threading.Thread(target=lambda: got.append(self.ask("read"))) for _ in range(3)]
        for press in presses:
            press.start()
        for press in presses:
            press.join()
        self.assertEqual((len(self.four.asked), got[0], got[1]), (4, got[1], got[2]))

    def test_today_goes_by_the_answers_as_they_are_saved_now(self):
        """Without asking anybody again."""
        self.save(answers("omar", employers=fake_boards.ALL))
        self.ask("read")
        self.save(answers("grace", employers=fake_boards.ALL))
        got = self.ask("today")
        self.assertEqual([job["title"] for job in got["lists"][0]["jobs"]], ["Staff Nurse", "Practice Nurse"])
        self.assertEqual(len(self.four.asked), 4)

    def test_answers_the_desk_cant_read_are_explained_on_today_too(self):
        self.file.write_bytes(b'{"place": {"country": "Narnia"}}')
        for where in ("today", "read"):
            got = self.ask(where)
            self.assertIn("Narnia", got["broken"][0])
        self.assertEqual((self.four.asked, self.files()), ([], ["profile.json"]))

    def test_a_reading_that_cant_be_kept_is_shown_and_said(self):
        self.save(answers("omar", employers=fake_boards.ALL))
        with mock.patch.object(profile.os, "replace", side_effect=PermissionError(13, "Permission denied")), \
                mock.patch.object(profile.time, "sleep"):
            got = self.ask("read")
        self.assertEqual(len(got["lists"][0]["jobs"]), 1)
        self.assertEqual(got["notes"], ["This list can't be kept in last_reading.json (permission denied), so it is gone when you close "
                                        "the desk.", "The page about you can't be written (permission denied).",
                                        "The log of today can't be written (permission denied).", "The report of today can't be written (permission denied)."])
        self.assertEqual(self.files(), SAVED, "no half a file is left behind")
        self.assertEqual(self.ask("today")["lists"], got["lists"])

    def test_a_last_reading_that_is_damaged_is_only_read_again(self):
        self.save(answers("omar", employers=fake_boards.ALL))
        for damaged in (b"", b"{}", b"[1]", b'{"shape": 0, "employers": {}}', b"\xff\xfe", b"[" * 100_000):
            (self.home / "last_reading.json").write_bytes(damaged)
            self.assertRegex(self.ask("today")["empty"], "^Nothing is read yet")
        self.assertEqual(self.ask("read")["empty"], "")


class Guard(Served):
    """Only this computer, and in the browser only the page itself."""

    def setUp(self):
        self.enterContext(fake_timers.on("windows", python=sys.executable))
        self.enterContext(mock.patch.object(server.Desk, "ask_the_computer", lambda desk: None))   # what a desk asks when it opens is no answer to a request
        self.ais = self.enterContext(fake_ais.Played())
        self.ais.program("claude")
        super().setUp()
        self.save(answers("grace", name="Zebulon", employers=fake_boards.ALL[:1], reader={"model": "code"}))
        self.ask("read")
        self.job = next(f"greenhouse/thornwick {one['id']}" for one in self.four.jobs["greenhouse"]["thornwick"])
        raw = json.loads(self.file.read_text(encoding="utf-8")) | {"search": {"mind": "both", "sites": ["nhs"]}}
        profile.save(profile.load(raw), self.file)
        self.ask("search")
        self.ask("when", often="every day", at="07:00", day="Monday", saved="", **{"from": "board"})
        (self.home / "tracker.csv").write_text("Employer,Title,State\nZebulon Mills,Miller,Applying\nThornwick Foods,Senior Graphic Designer,Not for me\n",
                                               encoding="utf-8")
        (self.home / "memory" / "rules.md").write_text("- Nothing from Zebulon Mills\n", encoding="utf-8")
        (self.home / "pay_rules.md").write_text("- Skip jobs that pay \u00a3123 an hour or less.\n", encoding="utf-8")
        (self.home / "memory" / "employers").mkdir()
        (self.home / "memory" / "employers" / "Zebulon Mills.md").write_text("# Zebulon Mills\n\n- They write by hand\n", encoding="utf-8")
        there = {"name": "Zebulon Mills", "jobs": [], "unread": 0, "before": "", "when": "2026-12-27T09:00:00+00:00", "problem": "", "wrong": False}
        (self.home / "found_employers.json").write_text(json.dumps(dict.fromkeys(("named", "missing", "silent", "already", "unused", "unasked", "searched", "tokens", "seconds"), 1) | {
            "shape": 1, "when": there["when"], "which": "code", "model": "", "asked": "", "told": True, "dollars": None, "pages": {"https://jobs.lever.co/zebulon": there}, "reasons": {}, "links": [],
            "sites": []}), encoding="utf-8")
        scout = self.ask("board")["scout"]
        self.assertEqual(len(scout["found"]["rest"]["rows"]), 1)
        self.yes = scout["ask"]["mark"]
        self.before, self.asked = self.everything(), len(self.four.asked) + len(self.four.sites.asked)
        self.started = len(fake_timers.played.asked)
        self.to_read = (self.ask("today")["reading"] or {}).get("count", 0)

    def tearDown(self):
        self.assertEqual(len(self.before), 13, "every file the desk writes is looked at")
        self.assertEqual(self.started, len(fake_timers.played.asked), "a refused request made the desk start a program")
        self.assertEqual((self.desk.trying.round, self.desk.postings.round, self.desk.scout.round, self.ais.started), (None, None, None, []), "a refused request let an AI read")
        self.assertEqual(self.everything(), self.before, "a refused request changed something in the person's folder")
        self.assertEqual(len(self.four.asked) + len(self.four.sites.asked), self.asked, "a refused request made the desk ask an employer or a job site")

    def refused(self, **headers) -> None:
        """Nothing can be read or saved with these headers, and nobody is asked."""
        for where in ("open", "look", "save", "employer", "pack", "far", "today", "read", "tracker", "decide", "change", "off", "undo", "why", "words", "agree",
                      "unrule", "memory", "switch", "drop", "note", "restore", "find", "board", "search", "tick", "name", "when", "task", "try", "reading", "scout", "follow"):
            sent = {"do": "start", "many": self.to_read, "which": "code", "reader": {"model": "code"}, "often": "never", "at": "05:55", "day": "Friday", "right": True, "answers": answers("omar"), "mark": server.mark(self.before["profile.json" if where == "save" else "tracker.csv"]),
                    "address": fake_boards.ALL[1], "pack": "United States: Design and creative", "have": [], "row": 0, "state": "Offer", "job": self.job, "choice": "title" if where == "why" else "apply",
                    "site": "teaching", "name": "Registered Nurse", "from": "board",
                    "ruled": self.desk.memory.rules.mark, "rule": 0, "on": False, "page": "Zebulon Mills.md", "words": "Zebulon"}
            sent |= {"scout": {"mark": self.yes}, "follow": {"address": "https://jobs.lever.co/zebulon", "on": True}}.get(where, {})
            code, words = self.send(where, sent, **headers)
            self.assertEqual(code, 403, (where, headers))
            self.assertNotRegex(words, "Zebulon|Thornwick|123")

    def test_another_website_is_refused(self):
        port = self.desk.server_port
        for origin in ("http://example.com", "https://example.com", f"http://127.0.0.1:{port + 1}", f"http://localhost:{port}",
                       f"https://127.0.0.1:{port}", "http://127.0.0.1", "null", "", None):
            self.refused(Origin=origin)

    def test_another_name_for_this_computer_is_refused(self):
        """A website can point its own name at this computer. Then the browser takes both for one site."""
        port = self.desk.server_port
        for host in (f"example.com:{port}", "example.com", f"127.0.0.1:{port + 1}", "127.0.0.1", f"127.0.0.1.example.com:{port}",
                     f"0.0.0.0:{port}", f"[::1]:{port}"):
            self.refused(Host=host, Origin=f"http://{host}")
            code, words = self.send("", Host=host)
            self.assertEqual((code, self.desk.key in words), (403, False), host)

    def test_a_request_without_the_right_key_is_refused(self):
        for key in (None, "", "guess", self.desk.key[:-1], self.desk.key + "x", "\u00e9"):
            self.refused(X_Desk_Key=key)
        self.assertNotEqual(self.start().key, self.desk.key, "the key is new at every start")
        self.assertGreaterEqual(len(self.desk.key), 32)

    def test_localhost_works_too(self):
        here = f"localhost:{self.desk.server_port}"
        self.assertEqual(self.send("open", {}, Host=here, Origin=f"http://{here}")[0], 200)
        self.assertEqual(self.send("", Host=here)[0], 200)

    def test_only_this_computer_can_reach_it(self):
        self.assertEqual(self.desk.server_address[0], "127.0.0.1")
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            try:
                s.connect(("192.0.2.1", 9))   # sends nothing, and tells this computer's address on the network
                address = s.getsockname()[0]
            except OSError:
                address = ""
        if address and not address.startswith("127."):
            with self.assertRaises(OSError):
                socket.create_connection((address, self.desk.server_port), timeout=0.8).close()

    def test_no_second_program_can_listen_on_its_port(self):
        """On Windows a program can ask to share a port, and would then get some of the answers."""
        with self.assertRaises(OSError):
            server.Desk(self.home, self.desk.server_port)
        with socket.socket() as other, self.assertRaises(OSError):
            other.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            other.bind(("127.0.0.1", self.desk.server_port))
            other.listen()

    def test_it_hands_out_its_own_page_and_nothing_else(self):
        for where in ("", "page.css", "page.js", "fonts/Jost-Regular.ttf", "fonts/Jost-Bold.ttf"):
            code = 0
            with urllib.request.urlopen(self.desk.url + where, timeout=10) as r:
                code, words = r.status, r.read()
                for name, value in server.HEADERS.items():
                    self.assertEqual(r.headers[name], value)
            self.assertEqual((code, b"Zebulon" in words), (200, False), where)
        for where in ("desk/profile.py", "fonts/../../desk/profile.py", "open", "look", "save", "employer", "today", "read",
                      "tracker", "decide", "change", "off", "undo", "tracker.csv", "my_desk/tracker.csv", "why", "words", "agree", "unrule", "memory",
                      "switch", "drop", "note", "restore", "find", "board", "search", "tick", "name", "when", "task", "look_for_me.json", "look_for_me.py", "last_look.json", "my_desk/last_look.json", "memory/", "memory/about.md", "memory/rules.md", "memory/log.md", "pay_rules.md",
                      "memory/employers/Zebulon%20Mills.md", "reports", f"reports/{day.now():%Y-%m-%d}.md", "my_desk/memory/about.md",
                      "profile.json", "last_reading.json", "my_desk/last_reading.json", "fonts/",
                      "my_desk/profile.json", "../my_desk/profile.json", "..%2f.env", "page.js/", ".env"):
            self.assertIn(self.send(where)[0], (400, 404), where)
        self.assertEqual(self.send("elsewhere", {})[0], 404)

    def test_other_sites_cant_show_it_inside_their_own(self):
        policy = server.HEADERS["Content-Security-Policy"]
        for words in ("default-src 'none'", "frame-ancestors 'none'", "form-action 'none'", "connect-src 'self'"):
            self.assertIn(words, policy)
        self.assertEqual(server.HEADERS["X-Frame-Options"], "DENY")
        self.assertEqual(server.HEADERS["Cross-Origin-Resource-Policy"], "same-origin")
        self.assertNotRegex(policy, r"unsafe|https?:|\*")
        self.assertFalse([name for name in server.HEADERS if name.lower().startswith("access-control")])

    def test_too_much_at_once_is_refused(self):
        for more in (1, 5_000_000):
            self.assertEqual(self.send("save", data=b"x" * (server.LONGEST + more))[0], 413)


class Rules(unittest.TestCase):
    """The page has no rules, lists, defaults or checks of its own."""

    FILES = {name: (ROOT / "page" / name).read_text(encoding="utf-8") for name in ("index.html", "page.css", "page.js")
             if (ROOT / "page" / name).exists()}

    def test_everything_the_form_offers_is_something_the_desk_takes(self):
        offered = form.choices()
        for where, options in offered["lists"].items():
            part, name = where.split(".")
            for value, words in options:
                with self.subTest(where, value=value):
                    raw = {part: {name: [value] if where in ("place.ways", "place.also") else value}}
                    self.assertEqual(profile.check(raw)[1], {})
                    self.assertTrue(words)
        for value in (v for v, _ in offered["lists"]["work.industry"]):
            self.assertIn(value, offered["titles"])
        self.assertIn(profile.load({})["work"]["industry"], offered["titles"])
        kinds, breakers = offered["grids"]["kinds"], offered["grids"]["deal_breakers"]
        self.assertEqual([row[0] for row in kinds["rows"]], list(shape.KINDS))
        self.assertEqual([row[0] for row in breakers["rows"]], list(shape.BREAKERS))
        self.assertEqual({row[0] for row in breakers["rows"] if row[2]}, set(shape.PRIVATE))
        for (key, _, _), (value, _) in ((r, c) for r in breakers["rows"] for c in breakers["columns"]):
            self.assertEqual(profile.check({"deal_breakers": {key: value}})[1], {})
        for (kind, _, _), (value, _) in ((r, c) for r in kinds["rows"] for c in kinds["columns"][:2]):
            self.assertEqual(profile.check({"kinds": {"goal": [], value: [kind]}})[1], {})

    def test_everything_the_desk_takes_from_a_list_is_offered(self):
        lists = {where: [value for value, _ in options] for where, options in form.choices()["lists"].items()}
        self.assertEqual(lists["place.country"], sorted(shape.COUNTRIES))
        self.assertEqual(lists["place.also"], sorted(shape.COUNTRIES))
        self.assertEqual(lists["pay.currency"], sorted({c[0] for c in shape.COUNTRIES.values()}))
        self.assertEqual(lists["pay.per"], list(pay.IN_A_YEAR))
        self.assertEqual(lists["place.ways"], list(shape.WAYS))
        self.assertEqual(sorted(lists["reader.model"]), sorted(profile.READERS))
        self.assertEqual(sorted(form.choices()["takes"]), sorted(profile.READERS), "each says who pays and what is needed first")

    def test_the_page_holds_none_of_it(self):
        """What is written in the page itself can't follow the desk when a rule changes, so none of it is there."""
        offered, start = form.choices(), profile.load({})
        words = [w for options in offered["lists"].values() for pair in options for w in pair]
        rows = [row for grid in offered["grids"].values() for row in grid["rows"] + grid["columns"]]
        words += [w for row in rows for w in row if isinstance(w, str)]
        words += [*offered["hints"].values(), start["place"]["distance"], start["pay"]["currency"]]
        words += [w for options in offered["picks"].values() for one in options for w in one] + [w for some in offered["folded"].values() for w in some.values()]
        words += [board.ASKING, board.ALL, "Show the other", "Nothing goes to a job site", sites.STAYS, "Only the jobs at", day.LEAD, "Who is hiring", "Ruled out by"]
        words += [*tracker.STATES, tracker.NO, *(what for what, _ in tracker.DUE.values()), tracker.YOU_CLOSED, *form.DECISIONS.values(),
                  *form.ASKS.values(), *form.SAYS.values(), *form.WRONG.values(), rules.FOR_A_READER, rules.NAMES_MONEY,
                  *(words for one in rules.BUILT_IN for words in one), "Skip jobs", "Don't show jobs", "About you", "Comes with the desk"]
        words += [*(it.name for it in sites.SITES.values()), *(it.covers for it in sites.SITES.values()), "The desk reads its whole list", "Fits your titles", "Close to your titles"]
        words += [*boards.TITLES.values(), *boards.PAGES, *day.RULED_OUT.values(), *filter(None, day.READERS.values())]
        words += [t for lists in offered["titles"].values() for some in lists.values() for t in some]
        words += [*(said for said, *_ in form.OFTEN.values() if said != "Never"), "Look for me</", byself.NOT_HERE, *byself.WHO.values(), "by itself today", "Set it right", *profile.WEEK]
        words += [*form.WHAT_IT_TAKES.values(), tryout.TITLE, "Try it", "invented postings", tryout.YOU, tryout.LIMIT, "landed where they belong", "Codex", "token"]
        words += [*(words for one in offered["hints_with_an_ai"].values() for words in one.values()), rules.ON_THE_PAGE, "reads for you", "postings to read", "What the posting says", "Nobody has read", "may read each time"]
        words += [packs.ABOUT, packs.NO_FIELD, packs.MOSTLY, "On your list", "starter pack for", *packs.EMPLOYERS]
        common = {"no", "No", "none", "year", "month", "week", "day", "hour", "code", "local", "claude", "other", "goal", "for_now",
                  "fine", "yes", "both"}
        self.assertEqual(len(self.FILES), 3)
        self.assertIn(f">{board.PRESS}</button>", self.FILES["index.html"], "what the desk says about this button names it the way it is written there")
        for name, text in self.FILES.items():
            self.assertEqual([w for w in dict.fromkeys(words) if w not in common and w in text], [], name)

    def test_every_hint_and_every_answer_has_its_place_on_the_page(self):
        html = self.FILES["index.html"]
        self.assertEqual(sorted(re.findall(r'data-hint="([^"]+)"', html)), sorted(form.choices()["hints"]))
        there = set(re.findall(r'data-f="([^"]+)"', html)) | set(re.findall(r'data-grid="([^"]+)"', html))
        grids = set(form.choices()["grids"])
        wanted = {f"{part}.{name}" for part, names in profile.PARTS.items() for name in names if part not in grids} - {"by_itself.by"}   # which AI that number was for. The desk writes it down by itself
        self.assertEqual(there, wanted | {"name", "employers"} | grids)

    def test_the_colours_can_be_read_in_light_and_in_dark(self):
        """Words need 4.5 to 1 against what is behind them, and the edge of a field 3 to 1."""
        def light(colour: str) -> float:
            red, green, blue = ((c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
                                for c in (int(colour[n:n + 2], 16) / 255 for n in (1, 3, 5)))
            return 0.2126 * red + 0.7152 * green + 0.0722 * blue

        blocks = re.findall(r":root \{(.*?)\}", self.FILES["page.css"], re.S)
        schemes = [dict(re.findall(r"--(\w+): (#[0-9a-f]{6});", block)) for block in blocks]
        self.assertEqual([len(colours) for colours in schemes], [9, 9])
        for colours in schemes:
            for front, behind, least in (("ink", "paper", 4.5), ("ink", "sheet", 4.5), ("ink", "wash", 4.5),
                                         ("mute", "paper", 4.5), ("mute", "sheet", 4.5), ("mute", "wash", 4.5),
                                         ("hot", "paper", 4.5), ("hot", "sheet", 4.5), ("ok", "paper", 4.5), ("ok", "sheet", 4.5),
                                         ("paper", "hot", 4.5), ("edge", "sheet", 3), ("edge", "paper", 3)):
                a, b = sorted((light(colours[front]), light(colours[behind])), reverse=True)
                self.assertGreaterEqual((a + 0.05) / (b + 0.05), least, (front, behind, colours[front], colours[behind]))

    def test_the_hints_say_what_the_desk_does(self):
        hints = form.choices()["hints"]
        me = profile.load({"work": {"titles": ["Senior Accountant"], "skip_titles": ["Sales Accountant"]}})
        self.assertRegex(hints["work.titles"], "every word .* Senior, junior and lead make no difference")
        for title, problem in (("Junior Accountant", False), ("Accountant, Lead", False), ("Chef", True),
                               ("Accountant for Sales", True)):
            self.assertEqual(bool(shape.title_problem(me, title)), problem, title)
        self.assertRegex(hints["pay.lowest"], "never sends it to a model")
        self.assertRegex(hints["work.most_of_the_day"], "^On this page you check it yourself\\. .*it gets these words")
        with_one = form.choices()["hints_with_an_ai"]["work.most_of_the_day"]
        self.assertEqual(set(with_one), set(profile.READERS) - {"none"}, "for somebody who picked nobody the hint stays the way it was")
        self.assertRegex(with_one["codex"], "^Your AI gets these words with every posting it reads")
        for title in boards.TITLES.values():
            self.assertIn(title, hints["employers"])
        self.assertIn("which job sites are ticked at first", hints["work.industry"])
        for field, ticked in (("Teaching", ["teaching", "arbeitnow"]), ("Health care", ["nhs", "arbeitnow"])):
            self.assertEqual(sites.ticked(profile.load(answers("grace", work={"industry": field}) | {"search": {"mind": "no"}})), ticked)

    def test_what_a_visitor_reads_has_no_dashes(self):
        said = [*form.choices()["hints"].values(), *form.ASKS.values(), *form.SAYS.values(), *form.WRONG.values(), server.__doc__, open_desk.__doc__,
                tracker.__doc__, memory.__doc__.replace("2027-01-24", ""), pages.__doc__, rules.__doc__, rules.FOR_A_READER, rules.NAMES_MONEY,
                *rules.HEAD.values(), *(words for one in rules.BUILT_IN for words in one),
                *(str(line) for p in EXPECTED["people"].values() for line in p["panel"].values())]
        html = re.sub(r"<[^>]+>", " ", self.FILES["index.html"])
        spoken = re.findall(r"'([^'\n]*[a-z] [a-z][^'\n]*)'|`([^`\n]*[a-z] [a-z][^`\n]*)`", self.FILES["page.js"])
        for words in [*said, html, *(a or b for a, b in spoken)]:
            self.assertNotRegex(words, r"[\u2010-\u2015]| - |\w--\w")


class Command(unittest.TestCase):
    """python open_desk.py, as a person would use it."""

    def test_one_command_opens_the_page_with_nothing_installed(self):
        """The real command, in a Python that can't see any installed package."""
        bare = getattr(sys, "_base_executable", None) or sys.executable
        home = Path(tempfile.mkdtemp(dir=THROWAWAY.name))
        run = subprocess.Popen([bare, "-E", "-s", "-S", "open_desk.py", "--port", "0", "--no-browser"], cwd=ROOT,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8",
                               env=os.environ | {"JOBDESK_FOLDER": str(home)})
        try:
            first = run.stdout.readline()
            address = re.search(r"http://127\.0\.0\.1:\d+/", first)
            self.assertTrue(address, first)
            with urllib.request.urlopen(address[0], timeout=10) as r:
                page = r.read().decode()
            self.assertIn("Shape my desk", page)
        finally:
            run.terminate()
            rest = run.communicate(timeout=10)[0]
        self.assertIn(str(home / "profile.json"), rest)
        self.assertEqual(list(home.iterdir()), [])

    def test_one_press_reads_real_jobs_with_nothing_installed(self):
        """The same Python that can't see any installed package, all the way to a list. Only the addresses are not the real
        ones."""
        home = Path(tempfile.mkdtemp(dir=THROWAWAY.name))
        profile.save(profile.load(answers("omar", employers=fake_boards.ALL)), home / "profile.json")
        with fake_boards.Services() as four:
            code = (f"import open_desk; from desk import boards; boards.ASK.update({four.ask()!r}); "
                    "open_desk.main(['--port', '0', '--no-browser'])")
            run = subprocess.Popen([getattr(sys, "_base_executable", None) or sys.executable, "-E", "-s", "-S", "-c", code], cwd=ROOT,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8",
                                   env=os.environ | {"JOBDESK_FOLDER": str(home)})
            try:
                address = re.search(r"http://127\.0\.0\.1:\d+", run.stdout.readline())[0]
                with urllib.request.urlopen(address, timeout=10) as r:
                    key = re.search(r'name="desk-key" content="([^"]+)"', r.read().decode())[1]
                press = urllib.request.Request(address + "/read", b"{}", {"Origin": address, "X-Desk-Key": key})
                with urllib.request.urlopen(press, timeout=30) as r:
                    got = json.loads(r.read())
            finally:
                run.terminate()
                run.communicate(timeout=10)
        self.assertEqual([job["employer"] for job in got["lists"][0]["jobs"]], ["Quillmarsh Hotels"])

    def say(self, *words) -> tuple[int, str, list]:
        """What the command prints, and the addresses it opens. The desk itself is stopped at once."""
        said, opened = [], []
        with mock.patch.object(server.Desk, "serve_forever", side_effect=KeyboardInterrupt), \
                mock.patch("builtins.print", lambda *a, **k: said.append(" ".join(map(str, a)))), \
                mock.patch.object(open_desk.webbrowser, "open", opened.append):
            code = open_desk.main(list(words))
            for thread in threading.enumerate():
                if thread is not threading.current_thread() and not thread.daemon:
                    thread.join(2)
        return code, "\n".join(said), opened

    def test_it_opens_the_browser_and_closes_politely(self):
        code, words, opened = self.say("--port", "0")
        self.assertEqual((code, len(opened)), (0, 1))
        self.assertIn(opened[0], words)
        self.assertIn("Ctrl", words)
        self.assertRegex(words, r"The desk is closed\.$")
        self.assertEqual(self.say("--port", "0", "--no-browser")[2], [])

    def test_a_port_that_is_taken_is_no_problem_unless_it_was_asked_for(self):
        with socket.socket() as taken:
            taken.bind(("127.0.0.1", 0))
            taken.listen()
            port = taken.getsockname()[1]
            with mock.patch.object(server, "PORT", port):
                code, words, opened = self.say()
                self.assertEqual((code, len(opened)), (0, 1))
                self.assertNotIn(f":{port}/", opened[0])
            code, words, opened = self.say("--port", str(port))
            self.assertEqual((code, opened), (2, []))
            self.assertRegex(words, rf"^Port {port} is already in use, .*\.$")


if __name__ == "__main__":
    unittest.main(verbosity=2)
