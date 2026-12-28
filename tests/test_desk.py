"""Checks every promise the desk makes, for free. No real model is called: the fake one in samples/ answers from a
script and refuses any request that holds something private.

    python tests/test_desk.py
"""
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
# Nothing real can be reached from here: a key that is no key, and a folder that is thrown away at the end.
THROWAWAY = tempfile.TemporaryDirectory(prefix="jobdesk-test-", ignore_cleanup_errors=True)
os.environ.update(ANTHROPIC_API_KEY="not-a-real-key", JOBDESK_FOLDER=THROWAWAY.name)

import fake_boards  # noqa: E402, F401  (nothing in here can go online)
import today  # noqa: E402
from desk import graph, pay, profile, reader, server, shape  # noqa: E402
from samples import fake_model as fake  # noqa: E402

PEOPLE = ("sam", "grace", "omar")
JOBS = today.postings()
EXPECTED = json.loads((ROOT / "tests" / "expected_setup.json").read_text(encoding="utf-8"))


def answers(who: str, **changes) -> dict:
    """A sample person's own answers, with some of them changed: answers("sam", pay={"lowest": 1})."""
    raw = json.loads((ROOT / "samples" / who / "profile.json").read_text(encoding="utf-8"))
    for part, new in changes.items():
        raw[part] = {**raw[part], **new} if isinstance(new, dict) else new
    return raw


def run(raw: dict, which: str = "fake", agree=lambda question: "yes", tell=None) -> dict:
    """One morning for this person: every sample posting goes in, the verdicts come out."""
    me = profile.load(raw)
    fake.watch(me)
    who = reader.open_reader(which, me)
    if who:
        who.tell = tell
    return graph.run(me, JOBS, who, agree)


def lists(day: dict) -> dict:
    """{posting: "main"}, or "now: kind", or "out: travel"."""
    return {v["id"]: v["list"] + (f": {v['because']}" if v["because"] else "") for v in day["verdicts"]}


def verdict(day: dict, job_id: str) -> dict:
    return next(v for v in day["verdicts"] if v["id"] == job_id)


def saved(words: str) -> Path:
    """A profile.json with exactly these words in it."""
    path = Path(THROWAWAY.name) / "profile.json"
    path.write_text(words, encoding="utf-8")
    return path


def job(**changes) -> dict:
    """One plain posting for the small checks."""
    return {"id": "x", "employer": "Test Employer", "title": "Staff Nurse", "location": "Manchester, United Kingdom",
            "posted": "2026-12-20", "url": "", "pay": "£40,000 a year", "employment_type": "Full time", "text": "", **changes}


class Clean(unittest.TestCase):
    def setUp(self):
        fake.reset()


class Answers(Clean):
    """profile.json: defaults for what was skipped, one plain sentence for what can't be used."""

    def test_skipped_answers_get_defaults(self):
        self.assertEqual(profile.load({}), EXPECTED["people"]["new"]["profile"])

    def test_the_file_has_the_shape_the_page_saves(self):
        for who in PEOPLE:
            self.assertEqual(profile.load(ROOT / "samples" / who / "profile.json"), EXPECTED["people"][who]["profile"])

    def test_defaults_follow_the_country(self):
        for country, want in EXPECTED["countries"].items():
            me = profile.load({"place": {"country": country}})
            self.assertEqual((me["pay"]["currency"], me["pay"]["per"], me["place"]["distance"]),
                             (want["currency"], want["per"], f"20 {want['unit']}"))

    def test_small_differences_are_fine(self):
        me = profile.load({"place": {"country": "UK", "ways": ["On-site"], "distance": 12}, "pay": {"lowest": "30,000"},
                           "kinds": {"goal": ["Full-time"]}, "deal_breakers": {"travel": "Rule it out", "drive": "Fine"}})
        self.assertEqual((me["place"]["country"], me["place"]["ways"], me["place"]["distance"]),
                         ("United Kingdom", ["on site"], "12 miles"))
        self.assertEqual((me["pay"]["lowest"], me["kinds"]["goal"], me["deal_breakers"]),
                         (30000, ["full time"], {"travel": "rule out"}))
        self.assertEqual(profile.load({"place": {"distance": "2000000 km"}})["place"]["distance"], "2000000 km")

    def test_a_bad_answer_is_explained_in_one_plain_sentence(self):
        bad = {
            "Narnia": ("place.country", {"place": {"country": "Narnia"}}),
            "Egpyt": ("place.country", {"place": {"country": "Egpyt"}}),
            "near": ("place.distance", {"place": {"distance": "near"}}),
            "from the moon": ("place.ways", {"place": {"ways": ["from the moon"]}}),
            "Atlantis": ("place.also", {"place": {"also": ["Atlantis"]}}),
            "a lot": ("pay.lowest", {"pay": {"lowest": "a lot"}}),
            "-5": ("pay.lowest", {"pay": {"lowest": -5}}),
            "-6": ("pay.lowest", {"pay": {"lowest": "-6"}}),
            "45.000": ("pay.lowest", {"pay": {"lowest": "45.000"}}),
            "true": ("pay.lowest", {"pay": {"lowest": True}}),
            "1000": ("pay.lowest", {"pay": {"lowest": 10 ** 400}}),
            "shells": ("pay.currency", {"pay": {"currency": "shells"}}),
            "fortnight": ("pay.per", {"pay": {"per": "fortnight"}}),
            "perhaps": ("pay.show_unposted", {"pay": {"show_unposted": "perhaps"}}),
            "gig": ("kinds.goal", {"kinds": {"goal": ["gig"]}}),
            "contract": ("kinds.goal", {"kinds": {"goal": ["contract"], "for_now": ["contract"]}}),
            "travel answer \"maybe\"": ("deal_breakers.travel", {"deal_breakers": {"travel": "maybe"}}),
            "wekends": ("deal_breakers", {"deal_breakers": {"wekends": "rule out"}}),
            "titels": ("work", {"work": {"titels": ["Chef"]}}),
            "7": ("work.titles", {"work": {"titles": 7}}),
            "8": ("name", {"name": 8}),
            "robot": ("reader.model", {"reader": {"model": "robot"}}),
            "lots": ("reader.most_per_day", {"reader": {"most_per_day": "lots"}}),
            "0": ("reader.jobs_per_day", {"reader": {"jobs_per_day": 0}}),
            "2.5": ("reader.jobs_per_day", {"reader": {"jobs_per_day": 2.5}}),
            "work": ("work", {"work": "Chef"}),
            "careers.example.org": ("employers", {"employers": ["https://careers.example.org/jobs"]}),
            "9": ("employers", {"employers": 9}),
            "hobbies": ("", {"hobbies": "chess"}),
        }
        for named, (where, raw) in bad.items():
            with self.subTest(named), self.assertRaises(profile.BadAnswer) as caught:
                profile.load(raw)
            said = str(caught.exception)
            self.assertIn(named, said)
            self.assertEqual(profile.check(raw)[1], {where: said}, "it has to name the answer, so the page can place it")
            self.assertLess(len(said), 330)
            self.assertRegex(said, r"^[A-Z\"][^\n]*[.?]$")
            self.assertNotRegex(said[:-1], r"[.?!] ", "more than one sentence")
            self.assertNotRegex(said, r"None|dict|list object|Error|\bstr\b|\bint\b")
        self.assertIn("Egypt", self.sentence({"place": {"country": "Egpyt"}}))

    def test_every_bad_answer_is_named_and_not_only_the_first(self):
        raw = answers("grace", place={"country": "Narnia", "distance": "near"}, pay={"lowest": "a lot"},
                      reader={"jobs_per_day": 0})
        self.assertEqual(set(profile.check(raw)[1]), {"place.country", "place.distance", "pay.lowest", "reader.jobs_per_day"})
        self.assertEqual(profile.check(answers("grace"))[1], {})

    def test_the_order_answers_were_picked_in_changes_nothing(self):
        """The form has one order of its own, so a file written by hand must not look changed when it is only opened."""
        one = {"place": {"ways": ["remote", "on site"], "also": ["Egypt", "Kenya"]}, "kinds": {"goal": ["full time", "contract"]}}
        other = {"place": {"ways": ["on site", "remote"], "also": ["Kenya", "Egypt"]},
                 "kinds": {"goal": ["contract", "full time"]}}
        self.assertEqual(profile.load(one), profile.load(other))

    def test_an_answer_that_can_mean_two_things_is_not_guessed(self):
        """45.000 is forty five thousand in Germany and forty five in the United States."""
        self.assertEqual(self.sentence({"pay": {"lowest": "45.500"}}),
                         'I can\'t tell if "45.500" means 45.5 or 45,500, so write it without the dot.')
        for typed, meant in (("45,000", 45000), (" 45000 ", 45000), ("0.125", 0.125), ("12.50", 12.5), ("1,234,567", 1234567),
                             ("  ", 0), (45.0, 45)):
            self.assertEqual(profile.load({"pay": {"lowest": typed}})["pay"]["lowest"], meant)
        self.assertEqual(profile.load({"place": {"country": "France", "distance": "1,500"}})["place"]["distance"], "1500 km")
        self.assertIn('like "15 km"', self.sentence({"place": {"country": "France", "distance": "near"}}))

    def test_a_bad_answer_is_quoted_the_way_it_was_typed(self):
        self.assertIn('and I got "about 5" or <6>".', self.sentence({"pay": {"lowest": 'about 5" or <6>'}}))
        self.assertLess(len(self.sentence({"pay": {"lowest": "very " * 400}})), 160)

    def test_a_new_country_brings_its_own_money_period_and_distance(self):
        for country, want in EXPECTED["countries"].items():
            raw = answers("sam", place={"country": country, "distance": "15 miles"})
            self.assertEqual(profile.moved(raw), {"pay.currency": want["currency"], "pay.per": want["per"],
                                                  "place.distance": f"15 {want['unit']}"})
        self.assertEqual(profile.moved(answers("sam", place={"country": "Egypt", "distance": "near"}))["place.distance"], "near")

    def test_saving_and_loading_gives_the_same_answers(self):
        """The three samples, every other setup, and answers no list on the page has to offer."""
        path = Path(THROWAWAY.name) / "round" / "profile.json"
        odd = answers("sam", name='Zoë "Z" <b>&amp;',
                      work={"industry": "Beekeeping", "titles": ["Florist, Weddings", "مصمم"],
                            "most_of_the_day": "Bees,\nand honey \U0001f41d \ud83d"},
                      place={"distance": "15 km"}, pay={"per": "week", "lowest": 1234.5},
                      reader={"model": "code", "jobs_per_day": 7, "most_per_day": 0.25})
        for raw in [odd, {}, *(p["profile"] for p in EXPECTED["people"].values())]:
            me = profile.load(raw)
            words = profile.save(me, path)
            self.assertEqual((profile.load(path), path.read_bytes()), (me, words))
            self.assertEqual([p.name for p in path.parent.iterdir()], ["profile.json"])
        self.assertEqual(profile.load(odd)["reader"]["jobs_per_day"], 7)

    def test_a_save_that_fails_leaves_the_old_file_whole(self):
        path = Path(THROWAWAY.name) / "whole" / "profile.json"
        old = profile.save(profile.load(answers("grace")), path)
        with mock.patch.object(profile.os, "replace", side_effect=PermissionError(13, "Permission denied")), \
                mock.patch.object(profile.time, "sleep"), self.assertRaises(OSError):
            profile.save(profile.load(answers("omar")), path)
        self.assertEqual((profile.read(path), [p.name for p in path.parent.iterdir()]), (old, ["profile.json"]))

    def sentence(self, raw) -> str:
        with self.assertRaises(profile.BadAnswer) as caught:
            profile.load(raw)
        return str(caught.exception)

    def test_a_missing_or_broken_file_is_explained_too(self):
        self.assertRegex(self.sentence(Path("nowhere") / "profile.json"), r"^There is no profile at nowhere.profile\.json yet\.$")
        self.assertIn("line 2", self.sentence(saved('{"name": "Ada",\n "work": {"titles": ["Chef" "Baker"]}}')))
        self.assertIn("curly brackets", self.sentence(saved('["Chef"]')))
        self.assertIn("line 1", self.sentence(saved("")))
        path = saved("")
        path.write_bytes('{"name": "Zoë"}'.encode("cp1252"))
        self.assertEqual(self.sentence(path), "I can't read profile.json because it is not saved as plain UTF-8 text.")
        path.write_bytes(b"[" * 200_000)
        self.assertRegex(self.sentence(path), r"^I can't read profile\.json because .*\.$")
        for encoding in ("utf-8", "utf-8-sig", "utf-16"):   # the ways a text editor on Windows can save it
            path.write_bytes('{"name": "Zoë"}'.encode(encoding))
            self.assertEqual(profile.load(path)["name"], "Zoë")
        self.assertRegex(self.sentence(Path(THROWAWAY.name)), r"^I can't open .* \([a-z ]+\)\.$")


class Setup(Clean):
    """The plain words about a setup are the lines the page shows, letter for letter. today.py has its own, because it only reads its invented postings and can't ask every AI."""

    def test_same_lines_as_the_page(self):
        for who, want in EXPECTED["people"].items():
            for where, samples in (("panel", False), ("samples", True)):
                with self.subTest(who, where=where):
                    self.assertEqual(list(shape.summary(profile.load(want["profile"]), samples).items()), list(want[where].items()))

    def test_money_is_written_the_way_the_country_does(self):
        for country, want in EXPECTED["countries"].items():
            me = profile.load({"place": {"country": country}, "pay": {"lowest": 12345}})
            self.assertEqual(shape.summary(me)["Your main list"], f"Full time, from {want['money']}")

    def test_one_and_an_hour_are_written_right(self):
        lines = shape.summary(profile.load({"pay": {"lowest": 20, "per": "hour"}, "reader": {"jobs_per_day": 1}}))
        self.assertEqual(lines["Your main list"], "Full time, from $20 an hour")
        self.assertEqual(lines["Each morning you see"], "Up to 1 job, with or without posted pay.")

    def line(self, label: str, /, **raw):
        """One line of the panel for these answers, or None when the panel does not have it."""
        return shape.summary(profile.load(raw)).get(label)

    def sample_line(self, label: str, /, **raw):
        """The same for the invented postings, which a model can read."""
        return shape.summary(profile.load(raw), samples=True).get(label)

    def test_money_is_written_the_way_people_write_it(self):
        for limit, said in ((0.5, "$0.50"), (1, "$1"), (2.25, "$2.25"), (0.004, "$0.004")):
            self.assertEqual(self.sample_line("Who reads the postings", reader={"most_per_day": limit}),
                             f"Claude, up to {said} a day. It has to quote the posting for every answer.")

    def test_it_says_which_dollar(self):
        words = "Full time, from CAD 90,000 a year. Pay in another currency is shown and not compared."
        self.assertEqual(self.line("Your main list", pay={"lowest": 90000, "currency": "CAD"}), words)
        self.assertEqual(self.line("Your main list", place={"country": "Egypt"}, pay={"lowest": 900, "currency": "USD"}),
                         "Full time, from USD 900 a month. Pay in another currency is shown and not compared.")

    def test_what_it_says_about_distance_really_happens(self):
        """Every kind of town: on the list, not on it, with a name that several towns have, and none given."""
        for country, city, elsewhere, listed in (
                ("United States", "Washington DC", "Nether Thistleby, VA", True), ("Canada", "Toronto", "Nether Thistleby, ON", True),
                ("France", "Vaubrillac", "Marseille, France", False), ("United States", "Springfield", "Denver, CO", False),
                ("Germany", "", "Bremen, Germany", False)):
            with self.subTest(city):
                raw = {"work": {"titles": ["Staff Nurse"]}, "place": {"country": country, "city": city, "ways": ["on site"]}}
                me, far = profile.load(raw), self.line("How far", **raw)
                v = shape.decide(me, job(location=elsewhere))
                self.assertEqual((v["list"], len(v["check"])), ("main", 1), "it stays on the list, with a note")
                self.assertIn("stays on your list, with a note" if city else "You gave no city", far)
                self.assertEqual(me["place"]["distance"] in self.line("Where", **raw), listed)
                self.assertEqual("is not used" in far, bool(city) and not listed)
        self.assertIsNone(self.line("How far", place={"ways": ["remote"]}))

    def test_with_nobody_reading_it_promises_no_answers(self):
        for change in ({"model": "none"}, {"model": "code"}, {"model": "claude", "most_per_day": 0}):
            with self.subTest(change):
                raw = answers("grace", reader=change, deal_breakers={"travel": "rule out", "shifts": "tell me"})
                lines = shape.summary(profile.load(raw), samples=True)
                self.assertNotIn("What it asks about every job", lines)
                self.assertNotRegex(" ".join(lines["What you check yourself"]), "ruled out|tells you")
                self.assertRegex(lines["Leaves your computer"], r"^Nothing( yet)?\.$")
                self.assertNotIn("Never leaves your computer", lines)
                self.assertRegex(lines["Who reads the postings"],
                                 r"^You do\b.* The desk filters by title, place, kind of job and pay\.$")

    def test_the_panel_says_who_reads_the_real_jobs_and_after_what(self):
        """The panel is about the jobs on Today. It promises a reader only when there is one, and always the yes before it."""
        names = {"code": "Claude Code, on your Claude plan", "codex": "Codex, on your ChatGPT plan", "claude": "Claude with an API key, up to $5 a day", "other": "Another AI with your key, up to $5 a day",
                 "local": "A model on your own computer, for free"}
        for model in profile.READERS:
            for limit in (5, 0):
                with self.subTest(model, limit=limit):
                    raw = answers("grace", reader={"model": model, "most_per_day": limit}, deal_breakers={"travel": "rule out"})
                    lines = shape.summary(profile.load(raw))
                    self.assertNotIn("What it asks about every job", lines)
                    if model == "none" or (model in profile.PAID and not limit):
                        self.assertEqual(lines.get("What you check yourself", ["", ""])[1], "Does it need regular nights away from home? If yes, skip it.")
                        self.assertRegex(lines["Who reads the postings"], r"^You do\b")
                        self.assertNotRegex(json.dumps(lines), "ruled out|quote|gets each posting|tells you|need no question")
                        continue
                    self.assertEqual(lines["What it asks about every posting it reads"][1], "Does it need regular nights away from home? If yes, it is ruled out.")
                    self.assertTrue(lines["Who reads the postings"].startswith(f"{names[model]}. It reads the ones on Today after you say yes to a number. It has to quote"), lines["Who reads the postings"])
                    self.assertIn("gets each posting it reads for you, the questions about it, your own words for the work and your rules in your own words, and nothing else about you.",
                                  lines["Leaves your computer"])
                    self.assertRegex(lines["Leaves your computer"], "(?:Not|never gets) your lowest pay.* a degree, a licence or a work permit")
        raw = answers("grace", reader={"model": "codex", "without_asking": 5})
        self.assertIn("after you say yes to a number. Up to 5 a day need no question.", shape.summary(profile.load(raw))["Who reads the postings"])

    def test_it_says_which_services_see_what(self):
        """Only the services of the employers somebody follows, and each by name."""
        self.assertEqual(self.line("Leaves your computer", reader={"model": "none"}), "Nothing.")
        for follow, seen, unseen in ((["jobs.lever.co/pellbrook"], "Lever sees", "Greenhouse|Ashby|Workable"),
                                     (fake_boards.ALL, "Ashby, Greenhouse, Lever and Workable each see", "Nothing")):
            words = self.line("Leaves your computer", **answers("grace", employers=follow, reader={"model": "none"}))
            self.assertIn(seen, words)
            self.assertNotRegex(words, unseen)
            self.assertIn("Your answers, your tracker and your memory stay here.", words)
        tried = 'Nothing. When you press the button under "Try your AI", the 27 invented postings go to {}, and none of your answers do.'
        for model, whom in (("claude", "Anthropic, with your key"), ("codex", "ChatGPT, on your plan"), ("other", "the address you put into .env, with your key")):
            words, limit = self.line("Leaves your computer", reader={"model": model}), {} if model == "codex" else {"most_per_day": 0}
            words, search, more = words.partition(' When you press "Find more employers for me" on the Job board and say yes, your field, your titles and where you look go to ')
            self.assertEqual((bool(search), more.partition(", for a search")[0]), (model != "other", whom if model != "other" else ""), "and only an AI that can search gets those")
            self.assertTrue(words.endswith(tried.format(whom).removeprefix("Nothing. ")))
            self.assertRegex(words, "^(?:Anthropic|Codex|The address you put into .env) gets each posting it reads for you")
            if limit:
                self.assertEqual(self.line("Leaves your computer", reader={"model": model} | limit), tried.format(whom), "with a limit of $0 no real posting goes anywhere")
        self.assertRegex(self.line("Leaves your computer", reader={"model": "local"}), "^The model on this computer gets each posting it reads for you")
        self.assertIn("The 4 employers you follow", self.line("Whose jobs it reads", employers=fake_boards.ALL))
        self.assertIn("Today stays empty", self.line("Whose jobs it reads"))

    def test_with_a_limit_of_0_nothing_is_sent(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_BASE_URL": fake.serve()}):
            day = run(answers("grace", reader={"model": "claude", "most_per_day": 0}), "real")
        self.assertEqual((fake.LOG, sum(v["read"] for v in day["verdicts"])), ([], 0))

    def test_the_words_for_the_day_can_rule_a_job_out_and_the_panel_says_so(self):
        raw = answers("grace", deal_breakers=None)
        question = "Is this what fills most of the day: Adult ward or clinic work with patients?"
        self.assertIn("this: Adult ward or clinic work with patients. Is the main work in this posting of that kind, or close to it?", shape.questions(profile.load(raw))["work"][0])
        self.assertIn(question + " If no, it is ruled out.", self.sample_line("What it asks about every job", **raw) or [])
        self.assertIn(question + " If no, it is ruled out.", self.line("What it asks about every posting it reads", **raw) or [])
        self.assertIn(question + " If no, skip it.", self.line("What you check yourself", **answers("grace", deal_breakers=None, reader={"model": "none"})) or [])
        said = {"work": {"answer": "no", "quote": "running the front desk"}}
        self.assertEqual(shape.decide(profile.load(raw), job(), said)["because"], "work")
        typed = profile.load({**raw, "work": {**raw["work"], "most_of_the_day": " Ward work,\n clinics... "}})
        self.assertEqual(shape.work_question(typed), "Is this what fills most of the day: Ward work, clinics?")
        self.assertIn("most of the work is this: Ward work, clinics. Is the main work", shape.questions(typed)["work"][0])
        self.assertNotIn("work", shape.questions(profile.load({"work": {"most_of_the_day": " ... "}})))

    def test_it_says_what_is_sent_to_claude(self):
        """The panel names the same things a request holds, and only for the reader that is not on this computer."""
        sent = "Each posting it reads, a few questions about it and your own words for the work."
        self.assertEqual(self.sample_line("Leaves your computer", **answers("sam")), sent)
        run(answers("sam"))
        self.assertTrue(all("Long reports, templates and brand systems" in one["text"] for one in fake.LOG))
        self.assertNotIn("your own words", self.sample_line("Leaves your computer", **answers("sam", work={"most_of_the_day": ""})))
        self.assertEqual(self.sample_line("Leaves your computer", **answers("grace")), "Nothing.")


class Pay(Clean):
    """Read and compared by code. What can't be told is said, never guessed."""

    def test_reads_pay_as_people_write_it(self):
        for text, country, want in [
            ("Salary range: $82,000 to $96,000 a year", "United States", (82000, 96000, "USD", "year")),
            ("The rate is $45 an hour, 40 hours a week", "United States", (45, 45, "USD", "hour")),
            ("$85K-$95K per year", "United States", (85000, 95000, "USD", "year")),
            ("80 to 90k USD annually", "", (80000, 90000, "USD", "year")),
            ("Annual salary: £36,500", "United Kingdom", (36500, 36500, "GBP", "year")),
            ("£21.50/hour", "United Kingdom", (21.5, 21.5, "GBP", "hour")),
            ("EGP 38,000 to 45,000 a month", "Egypt", (38000, 45000, "EGP", "month")),
            ("AED 9,500 to 11,000 monthly", "United Arab Emirates", (9500, 11000, "AED", "month")),
            ("a day rate of EGP 2,100", "Egypt", (2100, 2100, "EGP", "day")),
            ("EGP 2,100 a day", "Egypt", (2100, 2100, "EGP", "day")),
            ("52.000 € im Jahr", "Germany", (52000, 52000, "EUR", None)),
            ("between €48.000 and €52.500 per annum", "Germany", (48000, 52500, "EUR", "year")),
            ("₹12,00,000 per annum", "India", (1200000, 1200000, "INR", "year")),
            ("R$ 5.500,00 a month", "Brazil", (5500, 5500, "BRL", "month")),
            ("$95,000 a year", "Canada", (95000, 95000, "CAD", "year")),
            ("$95,000 a year", "", (95000, 95000, None, "year")),
            ("US$95,000 a year", "", (95000, 95000, "USD", "year")),
            ("38,000 a month", "Egypt", (38000, 38000, None, "month")),
            ("S$5,000 a month", "United States", (5000, 5000, None, "month")),
            # the ways job sites write it
            ("$82,000.00/yr - $96,000.00/yr", "United States", (82000, 96000, "USD", "year")),
            ("$45/hr - $55/hr", "United States", (45, 55, "USD", "hour")),
            ("$120,000\u2014$150,000 CAD per year", "United States", (120000, 150000, "CAD", "year")),
            ("CAD $95,000 to $110,000 a year", "", (95000, 110000, "CAD", "year")),
            ("AED 9,500 \u2013 11,000 / month", "United Arab Emirates", (9500, 11000, "AED", "month")),
            ("$1,200 welcome bonus. Pay: $45 an hour", "United States", (45, 45, "USD", "hour")),
            ("A $20 million company. Pay: $45 an hour", "United States", (45, 45, "USD", "hour")),
            ("$3,000 bi-weekly", "United States", (3000, 3000, "USD", None)),
            ("$3,000 every two weeks", "United States", (3000, 3000, "USD", None)),
            ("£31,049 - £37,796 per annum plus 12.07% holiday pay", "United Kingdom", (31049, 37796, "GBP", "year")),
        ]:
            with self.subTest(text):
                got = pay.read(text, country)
                self.assertEqual((got["low"], got["high"], got["currency"], got["per"]), want)

    def test_finds_no_pay_where_there_is_none(self):
        for text in ("Pay is competitive and depends on experience", "Full time, 37.5 hours a week", "", "Grade 6"):
            with self.subTest(text):
                self.assertIsNone(pay.read(text, "United Kingdom"))

    def test_compared_in_the_persons_own_money_however_it_is_posted(self):
        mine = {"lowest": 41600, "currency": "GBP", "per": "year"}
        for enough, less in [("£41,600 a year", "£41,599 a year"), ("£3,467 a month", "£3,466 a month"),
                             ("£160 a day", "£159 a day"), ("£20 an hour", "£19.99 an hour"),
                             ("£800 a week", "£799 a week")]:
            with self.subTest(enough):
                self.assertEqual(pay.compare(mine, pay.read(enough, "United Kingdom"))[0], "enough")
                self.assertEqual(pay.compare(mine, pay.read(less, "United Kingdom"))[0], "less")
        by_the_hour = {"lowest": 20, "currency": "GBP", "per": "hour"}
        self.assertEqual(pay.compare(by_the_hour, pay.read("£41,600 a year", ""))[0], "enough")
        self.assertEqual(pay.compare(by_the_hour, pay.read("£41,599 a year", ""))[0], "less")

    def test_a_range_counts_when_its_top_reaches_the_lowest_pay(self):
        mine = {"lowest": 40000, "currency": "GBP", "per": "year"}
        self.assertEqual(pay.compare(mine, pay.read("£36,000 to £40,000 a year", ""))[0], "enough")
        self.assertEqual(pay.compare(mine, pay.read("£36,000 to £39,999 a year", ""))[0], "less")

    def test_what_cant_be_compared_is_said(self):
        mine = {"lowest": 40000, "currency": "GBP", "per": "year"}
        for text, country, words in [("", "", "No pay found"), ("$95,000 a year", "", "which dollar"),
                                     ("$95,000 a year", "Canada", "CAD"), ("38,000 a month", "", "which money"),
                                     ("£41,000", "", "per year")]:
            with self.subTest(text):
                result, said = pay.compare(mine, pay.read(text, country))
                self.assertIsNone(result)
                self.assertIn(words, said)

    def test_a_budget_is_not_pay(self):
        said = shape.skim(job(pay="", text="You will run a print budget of £300,000 a year. Full time."))
        self.assertNotIn("pay", said)

    def test_an_open_range_is_not_treated_as_its_top(self):
        mine = {"lowest": 60000, "currency": "USD", "per": "year"}
        for text, want, words in [
            ("From $50,000 a year", None, "how high"),
            ("$50,000+ a year", None, "how high"),
            ("From $60,000 a year", "enough", "From $60,000"),
            ("Up to $30 an hour", "enough", "Up to $30"),
            ("Up to $28 an hour", "less", "Up to $28"),
            ("From $50,000 to $61,000 a year", "enough", "$50,000 to $61,000"),
        ]:
            with self.subTest(text):
                result, said = pay.compare(mine, pay.read(text, "United States"))
                self.assertEqual(result, want)
                self.assertIn(words, said)

    def test_a_full_line_in_the_posting_beats_the_listing_and_half_a_line_does_not(self):
        me = profile.load(answers("grace"))
        full = shape.decide(me, job(pay="£40,000 a year", text="The salary is £31,000 a year. Full time."))
        half = shape.decide(me, job(pay="£40,000 a year", text="Pay can include a £500 welcome sum. Full time."))
        self.assertEqual((full["because"], half["because"]), ("pay", ""))
        self.assertIn("£40,000", half["pay"])

    def test_pay_the_desk_cant_read_is_shown_as_it_was_written(self):
        me = profile.load(answers("grace"))
        text = "You start on thirty six thousand pounds a year. Full time."
        said = {"pay": {"answer": "yes", "quote": "thirty six thousand pounds a year"}}
        v = shape.decide(me, job(pay="", text=text), said)
        self.assertEqual(v["list"], "main")
        self.assertIn("thirty six thousand pounds a year", v["pay"])

    def test_part_time_pay_gets_a_note(self):
        v = verdict(run(answers("grace")), "larkfield-77")
        self.assertTrue(any("full hours" in c for c in v["check"]), v["check"])


class Lists(Clean):
    """Same postings in, a different list out for each person."""

    def check_key(self, who: str, which: str, column: str):
        key = json.loads((ROOT / "samples" / who / "answer_key.json").read_text(encoding="utf-8"))
        want = {j["id"]: key.get(j["id"], {column: "out: title"})[column] for j in JOBS}
        self.assertEqual(lists(run(answers(who), which)), want)

    def test_sam_gets_the_list_in_the_answer_key(self):
        self.check_key("sam", "fake", "read")

    def test_grace_gets_the_list_in_the_answer_key(self):
        self.check_key("grace", "fake", "read")

    def test_omar_gets_the_list_in_the_answer_key(self):
        self.check_key("omar", "nobody", "nobody")

    def test_the_other_reader_gives_the_other_column(self):
        self.check_key("sam", "nobody", "nobody")
        self.check_key("grace", "nobody", "nobody")
        self.check_key("omar", "fake", "read")

    def test_same_postings_in_three_different_lists_out(self):
        kept = [{v["id"] for v in run(answers(who))["verdicts"] if v["list"] != "out"} for who in PEOPLE]
        self.assertTrue(all(kept))
        self.assertEqual(len(set.union(*kept)), sum(map(len, kept)), "two people got the same job")

    def test_one_posting_goes_to_different_lists_for_two_people(self):
        wren = {"name": "Wren", "work": {"titles": ["Graphic Designer", "Brand Designer"]},
                 "place": {"country": "United States", "city": "Chicago"}, "kinds": {"goal": ["contract", "full time"]}}
        sam, wren = lists(run(answers("sam"))), lists(run(wren))
        self.assertEqual((sam["northgate-c7"], wren["northgate-c7"]), ("now: kind", "main"))
        self.assertEqual((sam["lanternlake-12"], wren["lanternlake-12"]), ("out: place", "main"))

    def test_rule_it_out_then_tell_me_then_fine(self):
        question = shape.BREAKERS["travel"][0]
        seen = {}
        for setting in ("rule out", "tell me", "fine"):
            fake.reset()
            day = run(answers("sam", deal_breakers={"travel": setting}))
            v = verdict(day, "copperfern-204")
            asked = any(question in sent["text"] for sent in fake.LOG)
            told = any("two weeks of every month" in words for _, words in v["facts"])
            seen[setting] = (v["list"], v["because"], told, asked)
        self.assertEqual(seen, {"rule out": ("out", "travel", True, True), "tell me": ("main", "", True, True),
                                "fine": ("main", "", False, False)})

    def test_another_title_in_the_same_town_gives_another_list(self):
        kept = [{v["id"] for v in run(answers("grace", work=w), "nobody")["verdicts"] if v["list"] != "out"} for w in (
            {"titles": ["Practice Nurse"]}, {"titles": ["Nurse Recruiter"], "skip_titles": []})]
        self.assertEqual(kept, [{"larkfield-77", "tibbfield-16"}, {"hollinbrook-2"}])

    def test_a_sign_can_be_a_part_of_a_word_in_a_title(self):
        """C, C++ and C# are three languages. A sign that only stands beside a word changes nothing."""
        fits = lambda want, title, skip=(): shape.title_problem(profile.load({"work": {"titles": [want], "skip_titles": list(skip)}}), title) is None  # noqa: E731
        for want, title, right in (("C++ Developer", "C# Developer", False), ("C# Developer", "C++ Developer", False), ("C Developer", "C++ Developer", False),
                                   ("C++ Developer", "C Developer", False), ("C++ Developer", "Senior C++ Developers", True), ("c# developer", "Developer (C#)", True),
                                   ("C++ Engineer", "Engineer, C/C++", True), ("C# Engineer", "C++/C# Engineer", True), ("Designer", "Designer + Illustrator", True),
                                   ("Designer", "Designer #2", True), ("Net Developer", ".NET Developer", True)):
            with self.subTest(want=want, title=title):
                self.assertEqual(fits(want, title), right)
        self.assertEqual([fits("Developer", title, ["C#"]) for title in ("C# Developer", "C++ Developer")], [False, True])
        self.assertEqual([shape.has_words(title, "C++") for title in ("C++ Developer", "C# Developer")], [True, False], "a rule about titles goes by the same words")

    def test_a_title_to_skip_wins_over_a_title_wanted(self):
        self.assertEqual(lists(run(answers("sam"), "nobody"))["quillwave-31"], "out: title")
        self.assertEqual(lists(run(answers("sam", work={"skip_titles": []}), "nobody"))["quillwave-31"], "main")

    def test_the_same_kind_of_job_on_three_lists(self):
        got = [lists(run(answers("sam", kinds=k)))["northgate-c7"] for k in (
            {"goal": ["full time", "contract"], "for_now": []}, {"goal": ["full time"], "for_now": ["contract"]},
            {"goal": ["full time"], "for_now": []})]
        self.assertEqual(got, ["main", "now: kind", "out: kind"])

    def test_the_lowest_pay_moves_a_job(self):
        got = [lists(run(answers("sam", pay={"lowest": n})))["thistlegate-7"] for n in (0, 66000, 66001)]
        self.assertEqual(got, ["main", "main", "now: pay"])

    def test_only_jobs_that_post_their_pay(self):
        got = [lists(run(answers("grace", pay={"show_unposted": x})))["irkdale-9"] for x in (False, True)]
        self.assertEqual(got, ["out: pay", "main"])

    def test_distance_ways_and_other_countries(self):
        near = lambda **place: lists(run(answers("omar", place=place), "nobody"))  # noqa: E731
        self.assertEqual(near(distance="250 km")["corniche-27"], "main")
        self.assertEqual(near(also=[])["gulfline-260"], "out: place")
        self.assertEqual(near(ways=["remote"], also=[])["nilebridge-14"], "out: place")
        self.assertEqual(near(ways=["on site"])["papyrus-61"], "out: place")

    def test_only_the_ways_of_working_that_were_picked(self):
        hybrid, on_site, silent = (job(location=f"Manchester, United Kingdom{way}") for way in (" (hybrid)", " (on site)", ""))
        got = {}
        for ways in (["on site"], ["hybrid"], ["remote"], []):
            me = profile.load(answers("grace", place={"ways": ways}))
            got[", ".join(ways)] = [shape.decide(me, j)["list"] for j in (hybrid, on_site, silent)]
        self.assertEqual(got, {"on site": ["out", "main", "main"], "hybrid": ["main", "out", "main"],
                               "remote": ["out", "out", "out"], "": ["out", "out", "out"]})
        me = profile.load(answers("grace", place={"ways": ["hybrid"]}))
        self.assertIn("It does not say if it is hybrid or on site.", shape.decide(me, silent)["check"])

    def test_a_town_with_the_same_name_is_not_the_same_town(self):
        me = profile.load(answers("grace"))
        self.assertEqual(shape.decide(me, job(location="Manchester, NH"))["why"], "It is in the United States", "and not only too far")
        self.assertEqual(shape.decide(me, job(location="Manchester"))["list"], "main")

    def test_a_town_is_known_by_its_longer_names_too(self):
        me = profile.load(answers("sam"))
        for place in ("Washington, DC", "Washington DC-Baltimore Area", "Washington, D.C.",
                      "Washington, District of Columbia, United States"):
            v = shape.decide(me, job(title="Brand Designer", location=place, pay="$90,000 a year"))
            self.assertEqual((v["list"], v["check"]), ("main", []), place)

    def test_two_letters_that_can_mean_two_places(self):
        there = job(title="Brand Designer", location="Nether Thistleby, CA", pay="$90,000 a year")   # California or Canada
        v = shape.decide(profile.load(answers("sam")), there)
        self.assertEqual(v["list"], "main")
        self.assertTrue(any("how far" in c for c in v["check"]), v["check"])
        me = profile.load(answers("omar", work={"titles": ["Brand Designer"]}))
        self.assertEqual(shape.decide(me, there)["because"], "place")

    def test_a_dollar_in_toronto_is_not_a_us_dollar(self):
        there = job(title="Brand Designer", location="Toronto, ON", pay="$70,000 a year")
        v = shape.decide(profile.load(answers("sam")), there)
        self.assertEqual(v["list"], "main")
        self.assertIn("CAD 70,000", v["pay"])
        self.assertIn("not compared", v["pay"])

    def test_no_to_remote_is_not_remote(self):
        for text in ("This is not a fully remote role.", "We can't offer fully remote work.", "This job is never fully remote."):
            with self.subTest(text):
                there = job(title="Brand Designer", location="Chicago, IL", text=text)
                self.assertEqual(shape.decide(profile.load(answers("sam")), there)["because"], "place")

    def test_a_listing_that_says_no_to_remote_is_not_remote(self):
        """And the words of the listing stay to be seen."""
        at_home, there = (profile.load(answers("sam", place={"ways": ways})) for ways in (["remote"], ["hybrid", "on site"]))
        for place in ("Washington, DC (not remote)", "Washington, DC (remote not available)", "Washington, DC, no remote", "Washington, DC (non-remote)",
                      "Washington, DC (remote work is not possible)", "Washington, DC - not a remote role", "Remote in Germany or Washington, DC (not remote)"):
            with self.subTest(place):
                posting = job(title="Brand Designer", location=place, pay="$90,000 a year")
                v = shape.decide(at_home, posting)
                self.assertEqual((v["list"], v["because"]), ("out", "place"))
                v = shape.decide(there, posting)
                self.assertEqual(v["list"], "main")
                self.assertIn(place.rpartition(" or ")[2], v["place"])
        self.assertEqual(shape.decide(at_home, job(title="Brand Designer", location="Washington, DC (not remote)"))["why"], "It says it is not remote, and you asked for remote")
        for place in ("Remote, United States", "Remote (US), not available in New York", "Remote, no on site days, United States", "Remote - United States only"):
            with self.subTest(place):
                self.assertEqual(shape.decide(at_home, job(title="Brand Designer", location=place, pay="$90,000 a year"))["list"], "main")

    def test_a_kind_the_posting_says_no_to_is_not_its_kind(self):
        me = profile.load(answers("sam", place={"ways": ["on site"]}, kinds={"goal": ["full time"], "for_now": []}))
        kind = lambda text: shape.decide(me, job(title="Brand Designer", location="Washington, DC", pay="$90,000 a year", employment_type="", text=text))  # noqa: E731
        for text in ("No part-time work is available.", "Part-time work is not available.", "This is not a part-time position.", "This is not a full-time position."):
            with self.subTest(text):
                v = kind(text)
                self.assertEqual((v["list"], v["kind"]), ("main", ""))
                self.assertIn("It does not say what kind of job it is.", v["check"])
        self.assertEqual([(kind(text)["list"], kind(text)["kind"]) for text in ("This is a part-time role.", "This is a full-time role, not a part-time role.")],
                         [("out", "Part time"), ("main", "Full time")])

    def test_full_time_or_part_time_is_a_choice(self):
        """One job can't be both, so the one that suits the person counts, and they are told to say which."""
        both = job(title="Brand Designer", location="Washington, DC", pay="$90,000 a year", employment_type="", text="We offer full time or part time work.")
        got = {}
        for name, goal, for_now in (("full", ["full time"], []), ("part", ["part time"], []), ("for now", ["contract"], ["part time"]), ("both", ["full time", "part time"], []),
                                    ("neither", ["contract"], [])):
            v = shape.decide(profile.load(answers("sam", place={"ways": ["on site"]}, kinds={"goal": goal, "for_now": for_now})), both)
            got[name] = v["list"], "It can be full time or part time, so say which one you want." in v["check"]
            self.assertEqual(v["kind"], "Full time or part time")
        self.assertEqual(got, {"full": ("main", True), "part": ("main", True), "for now": ("now", True), "both": ("main", False), "neither": ("out", False)})
        contract = both | {"employment_type": "Full time, Contract"}
        self.assertEqual(shape.decide(profile.load(answers("sam", place={"ways": ["on site"]}, kinds={"goal": ["full time"], "for_now": []})), contract)["list"], "out",
                         "a contract at full time hours is both")

    def test_the_word_contract_in_a_title_is_not_always_contract_work(self):
        me = profile.load({"work": {"titles": ["Contract Manager", "Graphic Designer"]}})
        kind = lambda title, **more: shape.decide(me, job(title=title, location="New York, NY", **more))["kind"]  # noqa: E731
        self.assertEqual(kind("Contract Manager"), "Full time")
        self.assertEqual(kind("Contract Manager", text="You check every contract, and agree contract terms."), "Full time")
        self.assertEqual(shape.skim(job(title="Graphic Designer (contract)", employment_type=""))["kind"]["answer"], "contract")
        self.assertEqual(shape.skim(job(employment_type="", text="A six month contract."))["kind"]["answer"], "contract")

    def test_a_title_without_letters_matches_nothing(self):
        got = lists(run(answers("sam", work={"skip_titles": ["???"], "titles": ["Brand Designer", "!"]}), "nobody"))
        self.assertEqual((got["harbor-5112"], got["ledgerline-9f2c"]), ("out: title", "main"))

    def test_the_reason_names_the_deal_breaker(self):
        v = verdict(run(answers("sam")), "copperfern-204")
        self.assertRegex(v["why"], r'^Nights away: yes, ".*two weeks of every month"$')

    def test_an_unknown_town_is_said_and_not_guessed(self):
        me = profile.load(answers("grace"))
        v = shape.decide(me, job(location="Nether Thistleby, United Kingdom"))
        self.assertEqual(v["list"], "main")
        self.assertTrue(any("how far" in c for c in v["check"]), v["check"])

    def test_a_kind_the_posting_does_not_name_is_said(self):
        v = shape.decide(profile.load(answers("grace")), job(employment_type=""))
        self.assertEqual(v["list"], "main")
        self.assertTrue(any("kind of job" in c for c in v["check"]), v["check"])

    def test_no_more_jobs_a_day_than_asked_and_the_goal_list_first(self):
        day = run(answers("sam"))
        self.assertEqual([v["id"] for v in day["shown"]], ["ledgerline-9f2c", "harbor-5112", "northgate-c7"])
        self.assertEqual([v["id"] for v in day["over"]], ["thistlegate-7"])


class Privacy(Clean):
    """The fake model sees every request, headers included, and refuses any that holds something private."""

    PRIVATE = {"degree": "rule out", "licence": "tell me", "permit": "rule out"}

    def test_the_lowest_pay_and_private_answers_are_never_sent(self):
        people = [answers(who) for who in PEOPLE] + [answers("grace", deal_breakers=self.PRIVATE)]
        for raw in people:
            with self.subTest(raw["name"]):
                fake.reset()
                run(raw)
                self.assertGreaterEqual(len(fake.LOG), 6)
                self.assertEqual([sent["leak"] for sent in fake.LOG if sent["leak"]], [])

    def test_the_private_questions_were_really_asked(self):
        run(answers("grace", deal_breakers=self.PRIVATE))
        for key in self.PRIVATE:
            self.assertTrue(all(shape.BREAKERS[key][0] in sent["text"] for sent in fake.LOG), key)

    def test_name_and_town_stay_on_this_computer(self):
        run(answers("sam", name="Zebulon", place={"city": "Quibbletown"}))
        self.assertGreaterEqual(len(fake.LOG), 6)
        self.assertFalse([s for s in fake.LOG if re.search("zebulon|quibbletown", s["text"], re.I)])

    def test_nothing_is_copied_to_a_website_or_sent_through_a_proxy(self):
        code = """if True:
            import os, today
            from desk import graph, profile, reader
            from langsmith.utils import tracing_is_enabled
            from samples import fake_model
            os.environ["JOBDESK_LOCAL_URL"] = fake_model.serve() + "/v1"
            me = profile.load("samples/grace/profile.json")
            who = reader.open_reader("real", me)
            who.tell = None
            day = graph.run(me, today.postings(), who, None)
            print(tracing_is_enabled(), sum(v["read"] for v in day["verdicts"]))"""
        traps = {"LANGSMITH_TRACING": "true", "LANGCHAIN_TRACING_V2": "true", "LANGSMITH_API_KEY": "not-a-real-key",
                 "HTTP_PROXY": "http://127.0.0.1:9", "HTTPS_PROXY": "http://127.0.0.1:9", "NO_PROXY": ""}
        got = subprocess.run([sys.executable, "-c", code], capture_output=True, encoding="utf-8", cwd=ROOT,
                             env=os.environ | traps)
        self.assertEqual(got.stdout.strip(), "False 6", got.stderr[-600:])

    def test_the_check_itself_catches_a_leak(self):
        me = profile.load(answers("grace", deal_breakers=self.PRIVATE))
        fake.watch(me)
        url = fake.serve()
        for leak in ("at least £34,000", "34000", "34k", "£2,833 a month", "£16.35 an hour", "a degree I don't have",
                     "they need a work permit", "rule it out", "Grace", "deal breakers"):
            with self.subTest(leak), self.assertRaises(urllib.error.HTTPError) as refused:
                urllib.request.urlopen(urllib.request.Request(url + "/v1/messages", json.dumps(
                    {"model": "x", "messages": [{"role": "user", "content": f"Is this a fit? {leak}"}]}).encode(),
                    {"content-type": "application/json"}))
            self.assertEqual(refused.exception.code, 400)
            self.assertTrue(fake.LOG[-1]["leak"])

    def test_a_number_the_posting_says_itself_is_no_leak_and_can_hide_none(self):
        raw = answers("grace", pay={"lowest": 40000})   # one of the postings goes up to exactly that
        day = run(raw)
        self.assertEqual((sum(v["read"] for v in day["verdicts"]), day["notes"]), (6, []))
        sent = next(s["text"] for s in fake.LOG if "£40,000" in s["text"])
        self.assertIsNone(fake.leak_in(fake.added(sent)))
        self.assertIsNotNone(fake.leak_in(fake.added(sent + " and at least £40,000")))

    def test_fine_is_never_asked(self):
        for who in PEOPLE:
            fake.reset()
            raw = answers(who)
            run(raw)
            for key, (question, *_) in shape.BREAKERS.items():
                asked = {question in sent["text"] for sent in fake.LOG}
                self.assertEqual(asked, {key in raw["deal_breakers"]}, f"{who}: {key}")

    def test_nobody_sends_nothing(self):
        for who in PEOPLE:
            run(answers(who), "nobody")
        self.assertEqual(fake.LOG, [])


class Readers(Clean):
    """The model answers and quotes. Code checks the quote and makes the decision."""

    def test_every_scripted_quote_is_in_its_posting(self):
        for j in JOBS:
            for key, (answer, quote) in fake.SCRIPT[j["id"]].items():
                self.assertTrue(reader.quote_is_real(quote, reader.shown(j)), f"{j['id']}, {key}: {quote}")

    def test_a_made_up_quote_rules_nothing_out(self):
        lie = {**fake.SCRIPT["harbor-5112"], "travel": ["yes", "you will live out of a suitcase"]}
        with mock.patch.dict(fake.SCRIPT, {"harbor-5112": lie}):
            v = verdict(run(answers("sam")), "harbor-5112")
        self.assertEqual(v["list"], "main")
        self.assertTrue(any("not in the posting" in words for _, words in v["facts"]), v["facts"])

    def test_the_posting_beats_the_listing(self):
        for which in ("fake", "nobody"):
            v = verdict(run(answers("sam"), which), "ledgerline-9f2c")
            self.assertEqual((v["list"], v["place"]), ("main", "Remote in the United States. The listing says New York, NY"))

    def test_a_reply_that_cant_be_used_loses_no_posting(self):
        for reply in ("this is not an answer", '{"work": {"answer": "yes", "quo'):
            with self.subTest(reply), mock.patch.dict(fake.SCRIPT, {"harbor-5112": reply}):
                day = run(answers("sam"))
                v = verdict(day, "harbor-5112")
                self.assertEqual((v["list"], v["read"]), ("main", False))
                self.assertRegex(day["notes"][-1], r"^1 posting could not be read.* The first problem: the reply [a-z ]+$")

    def test_two_answers_to_a_question_with_one_rule_nothing_out(self):
        both = {**fake.SCRIPT["ashdown-301"], "place": ["on site, hybrid", "on a 28 bed medical ward"],
                "drive": ["yes and no", "Full time"]}
        with mock.patch.dict(fake.SCRIPT, {"ashdown-301": both}):
            self.assertEqual(verdict(run(answers("grace")), "ashdown-301")["list"], "main")

    def test_a_posting_that_names_the_persons_town_is_read_whatever_its_listing_says(self):
        me = profile.load(answers("grace"))
        self.assertFalse(shape.worth_reading(me, job(location="Leeds, UK", text="The ward is in Leeds.")))
        moved = job(location="Leeds, UK", text="Our office is in Leeds. The ward is in Manchester.")
        self.assertTrue(shape.worth_reading(me, moved))
        v = shape.decide(me, moved, {"place": {"answer": "on site", "quote": "The ward is in Manchester"}})
        self.assertEqual(v["list"], "main")
        self.assertIn("The listing says Leeds, UK", v["place"])

    def test_a_key_that_does_not_work_is_said(self):
        with mock.patch.object(fake, "leak_in", lambda text: "refused on purpose"):
            day = run(answers("sam"))
        self.assertEqual(sum(v["read"] for v in day["verdicts"]), 0)
        said = " ".join(day["notes"])
        self.assertRegex(said, r"^7 postings could not be read.* The first problem: private: refused on purpose$")
        self.assertNotRegex(said, r"[{}]| - ")

    def test_only_a_no_about_work_permits_rules_a_job_out(self):
        for setting, noted in (("tell me", False), ("rule out", True)):   # this posting says nothing about permits
            v = verdict(run(answers("grace", deal_breakers={"permit": setting})), "larkfield-77")
            self.assertEqual((v["list"], any("work permits" in c for c in v["check"])), ("main", noted), setting)
        me = profile.load(answers("grace", deal_breakers={"permit": "rule out"}))
        said = {"permit": {"answer": "no", "quote": "We can't sponsor work permits"}}
        self.assertEqual(shape.decide(me, job(text="We can't sponsor work permits."), said)["because"], "permit")

    def test_a_model_on_this_computer_reads_for_grace(self):
        told = []
        with mock.patch.dict(os.environ, {"JOBDESK_LOCAL_URL": fake.serve() + "/v1"}):
            day = run(answers("grace"), "real", tell=told.append)
        self.assertEqual({s["path"] for s in fake.LOG}, {"/v1/chat/completions"})
        self.assertEqual((len(told), "  read: Ashdown General Hospital" in told), (6, True))   # a slow model shows life
        self.assertEqual([s["leak"] for s in fake.LOG if s["leak"]], [])
        self.assertEqual(lists(day), lists(run(answers("grace"))))

    def test_a_local_model_somewhere_else_is_refused(self):
        for url in ("http://models.example.org/v1", "http://192.168.1.20:1234/v1", "http://localhost.example.org/v1"):
            with self.subTest(url), mock.patch.dict(os.environ, {"JOBDESK_LOCAL_URL": url}):
                with self.assertRaises(reader.NoReader):
                    reader.open_reader("real", profile.load(answers("grace")))

    def test_a_reader_that_isnt_ready_is_explained_in_one_sentence(self):
        for raw, words in ((answers("sam"), "ANTHROPIC_API_KEY"), (answers("sam", reader={"model": "code"}), "Claude Code"),
                           (answers("sam", reader={"model": "codex"}), "can't ask Codex"), (answers("sam", reader={"model": "other"}), "can't ask another AI")):
            with mock.patch.dict(os.environ, ANTHROPIC_API_KEY=""), self.assertRaises(reader.NoReader) as caught:
                reader.open_reader("real", profile.load(raw))
            self.assertRegex(str(caught.exception), rf"^[^\n]*{words}[^\n]*\.$")

    def paid(self, raw, agree):
        with mock.patch.dict(os.environ, {"ANTHROPIC_BASE_URL": fake.serve()}):
            return run(raw, "real", agree)

    def test_the_cost_is_agreed_before_anything_is_sent(self):
        asked = []
        day = self.paid(answers("sam"), lambda question: asked.append((question, len(fake.LOG))) or "no")
        self.assertEqual(len(asked), 1)
        self.assertRegex(asked[0][0], r"7 postings .*\$0\.\d\d.*\$1 a day")
        self.paid(answers("sam", reader={"most_per_day": 0.5}), lambda question: asked.append((question, 0)) or "no")
        self.assertIn("Your limit is $0.50 a day", asked[1][0])
        self.assertEqual((asked[0][1], len(fake.LOG)), (0, 0))
        self.assertEqual(lists(day), lists(run(answers("sam"), "nobody")))

    def test_a_yes_reads_and_the_daily_limit_holds(self):
        reader.spending_file().unlink(missing_ok=True)
        day = self.paid(answers("sam"), lambda question: "yes")
        self.assertEqual(len(fake.LOG), 7)
        self.assertEqual(lists(day), lists(run(answers("sam"))))
        spent = reader.spent_today()
        self.assertGreater(spent, 0)
        fake.reset()
        questions = []
        for _ in range(60):   # morning after morning on one day: the limit is for the day, not for each run
            before = len(fake.LOG)
            self.paid(answers("sam", reader={"most_per_day": 0.2}), lambda question: questions.append(question) or "yes")
            if len(fake.LOG) == before:
                break
        self.assertEqual(len(fake.LOG), before, "it never stopped")
        self.assertLessEqual(reader.spent_today(), 0.2)
        reader.spending_file().unlink()

    def test_the_cost_is_written_down_before_the_reading_starts(self):
        seen, real = [], reader.Reader.read

        def read(*one):
            seen.append(reader.spent_today())
            return real(*one)

        with mock.patch.object(reader.Reader, "read", read):
            self.paid(answers("sam"), lambda question: "yes")
        self.assertGreater(min(seen), 0.5)              # the most it could cost, in case it stops halfway
        self.assertLess(reader.spent_today(), 0.1)      # what it did cost
        reader.spending_file().unlink()


class Command(Clean):
    """python today.py, as a person would use it."""

    def say(self, *words) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = today.main(list(words))
        return code, out.getvalue()

    def test_without_its_packages_it_says_what_it_needs(self):
        """The page needs nothing installed, and somebody who has only that can still try this command."""
        got = subprocess.run([sys.executable, "-S", str(ROOT / "today.py"), "sam"], capture_output=True, text=True, timeout=60)
        self.assertEqual((got.returncode, got.stdout), (1, ""))
        self.assertRegex(got.stderr, r"^This command needs .*requirements\.txt.*\.\n$")

    def test_prints_the_list_for_every_person_and_free_reader(self):
        for who in PEOPLE:
            for which in ("nobody", "fake"):
                code, text = self.say(who, "--reader", which)
                self.assertEqual(code, 0)
                for v in run(answers(who), which)["shown"]:
                    self.assertIn(v["employer"], text)

    def test_an_empty_profile_works_with_every_reader(self):
        for which in ("nobody", "fake"):
            code, text = self.say(str(saved("{}")), "--reader", which)
            self.assertEqual(code, 0)
            self.assertIn("Add a job title to start.", text)
        self.assertEqual(fake.LOG, [])

    def test_one_answer_is_enough_to_get_a_list(self):
        for which in ("nobody", "fake"):
            day = run({"work": {"titles": ["Staff Nurse"]}, "place": {"country": "United Kingdom"}}, which)
            self.assertEqual(len(day["shown"]), 5)
            self.assertTrue(all(any("no city" in c for c in v["check"]) for v in day["shown"]))

    def test_a_bad_profile_is_one_sentence_and_no_list(self):
        code, text = self.say(str(saved('{"place": {"country": "Narnia"}}')))
        self.assertEqual((code, text.count("\n")), (2, 1))
        self.assertIn("Narnia", text)

    def test_the_questions_left_to_the_person_are_pointed_out(self):
        for raw, wanted in ((answers("omar"), True), (answers("omar", deal_breakers=None), True),
                            (answers("omar", deal_breakers=None, work={"most_of_the_day": ""}), False)):
            text = self.say(str(saved(json.dumps(raw))), "--reader", "nobody")[1]
            self.assertEqual("The questions above are yours to check." in text, wanted)

    def test_what_a_person_reads_has_no_dashes(self):
        for who in PEOPLE:
            for which in ("nobody", "fake"):
                text = self.say(who, "--reader", which)[1]
                self.assertNotRegex(text, r"[\u2010-\u2015]| - ")
                self.assertNotRegex(text, r"\b1 (?:postings|jobs|more are|were|are)\b")

    def test_with_nobody_there_to_say_yes_nothing_is_spent(self):
        with mock.patch("builtins.input", side_effect=EOFError), mock.patch.dict(os.environ, ANTHROPIC_BASE_URL=fake.serve()):
            code, text = self.say("sam", "--reader", "real")
        self.assertEqual((code, fake.LOG), (0, []))
        self.assertIn("You said no to the cost, so nothing was sent.", text)

    def test_it_reads_the_file_the_page_saved(self):
        desk = server.Desk(Path(THROWAWAY.name) / "page")
        self.addCleanup(desk.server_close)
        saved_there = desk.save(answers("omar", place={"city": "Giza"}, pay={"lowest": "36,000"}), "")
        code, text = self.say(str(desk.file), "--reader", "nobody")
        self.assertEqual(code, 0)
        self.assertIn("in Giza or up to 20 km away", text)
        for name, said in saved_there["lines"]:
            if name in ("Whose jobs it reads", "What it writes"):   # today.py has invented postings, asks no employer and writes nothing
                continue
            for line in [said] if isinstance(said, str) else said:
                self.assertIn(line, text, name)

    def test_it_runs_from_a_terminal(self):
        got = subprocess.run([sys.executable, str(ROOT / "today.py"), "omar", "--reader", "nobody"], capture_output=True,
                             encoding="utf-8", cwd=tempfile.gettempdir())
        self.assertEqual((got.returncode, got.stderr), (0, ""))
        self.assertIn("Nilebridge Trading", got.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
