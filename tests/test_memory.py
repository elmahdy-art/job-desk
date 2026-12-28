"""Checks every promise the memory makes, for free: the rules and what they really do, the plain pages, what is never written there, and
"What was wrong with it?" on Today. It needs Python and nothing else.

    python tests/test_memory.py
    python tests/test_memory.py Followed      one group

Every test has a folder of its own that is thrown away, so nobody's real memory is touched."""
import datetime
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import test_page
import demo_page
import fake_boards
from desk import boards, day, form, memory, pay, profile, rules, server, shape, tracker
from test_page import answers
from test_tracker import ARABIC, NASTY, on, said

PAGE = "https://boards.greenhouse.io/thornwick"
ALL_WRONG = tuple(form.WRONG)


def me(who: str = "grace", **changes) -> dict:
    """A sample person who also wants to see jobs that don't post their pay."""
    raw = answers(who, **{"employers": fake_boards.ALL} | changes)
    raw["pay"]["show_unposted"] = True
    return profile.load(raw)


def verdict(person: dict, title: str = "Staff Nurse", place: str = "Manchester, UK", pays: str = "", way: str = "", employer: str = "Thornwick Foods",
            board: str = "greenhouse/thornwick", number: int = 1, **more) -> dict:
    """What the desk makes of one posting, the way Today gets it."""
    spots = [{"words": one, "country": "", "way": way} for one in place.split("; ")]
    raw = {"id": str(number), "employer": employer, "title": title, "posted": "2026-12-20", "url": f"https://example.org/{number}", "location": place,
           "pay": pays, "stated": "", "employment_type": "Full-time", "text": "", "spots": spots, "ranges": 1} | more
    return shape.decide(person, raw) | {"board": board, "key": f"{board} {number}", "before": ""}


class Followed(unittest.TestCase):
    """The words of a rule and what the desk does are always the same."""

    def takes(self, words: str, v: dict, person: dict) -> bool:
        meaning = rules.understand(words, person)
        self.assertIsNotNone(meaning.takes, f"{words} {meaning.says}")
        return meaning.takes(v)

    def test_a_suggested_rule_holds_the_figures_of_the_job_and_takes_it_away(self):
        person = me("sam", place={"distance": "15 miles", "also": ["Canada"]})
        near = verdict(person, "Brand Designer", "Bethesda, MD, United States", "$88,000 to $104,000 a year")
        far = verdict(person, "Brand Designer", "Toronto, ON, Canada", "$88,000 to $104,000 a year")
        self.assertEqual((near["list"], far["list"]), ("main", "main"))
        miles = int(re.search(r"about (\d+) miles away", near["place"])[1])
        for wrong, v, words in (("title", near, 'Skip jobs with the words "Brand Designer" in the title.'),
                                ("far", near, f"Skip jobs more than {miles - 1} miles from Washington DC in a straight line, unless they are remote."),
                                ("far", far, "Skip jobs more than 15 miles from Washington DC in a straight line, unless they are remote."),
                                ("pay", near, "Skip jobs that pay $104,000 a year or less."),
                                ("employer", near, f"Don't show jobs from Thornwick Foods ({PAGE}).")):
            with self.subTest(words):
                self.assertEqual(rules.suggest(wrong, v, person), (words, ""))
                self.assertEqual(rules.understand(words, person).kind, wrong)
                self.assertTrue(self.takes(words, v, person), "a rule that does not even catch this job is not worth a yes")

    def test_whatever_is_suggested_is_followed_and_catches_its_own_job(self):
        """For every sample person, every job that fits, in every currency, and for titles and employers with odd names."""
        tried = 0
        for who in ("sam", "grace", "omar"):
            person = me(who, pay={"lowest": 0})
            title, city, country = person["work"]["titles"][0], person["place"]["city"], person["place"]["country"]
            money = person["pay"]["currency"]
            for n, odd in enumerate(NASTY):
                for per in pay.IN_A_YEAR:
                    v = verdict(person, f"{title} {odd}".strip(), f"{city}, {country}", f"{pay.money(1234.5, money)} {pay.a(per)}", employer=boards.line(odd) or "Someone",
                                number=n)
                    v["title"] = boards.line(v["title"])
                    for wrong in ALL_WRONG:
                        words, none = rules.suggest(wrong, v, person)
                        self.assertNotEqual(bool(words), bool(none), "a rule, or a reason why there is none")
                        if words:
                            tried += 1
                            self.assertTrue(self.takes(words, v, person), words)
                            self.assertEqual(rules.understand(words, person).kind, wrong)
        self.assertGreater(tried, 1000)

    def test_the_desk_goes_by_the_words_as_they_are_now(self):
        """Change a figure in a rule, and what the rule does changes with it."""
        person = me("grace", place={"distance": "40 miles"}, pay={"lowest": 0})
        leeds, staff = verdict(person, place="Leeds, UK", pays="\u00a320 an hour"), verdict(person)
        for words, v, want in (
                ("Skip jobs more than 30 miles from Manchester in a straight line, unless they are remote.", leeds, True),
                ("Skip jobs more than 39 miles from Manchester in a straight line, unless they are remote.", leeds, False),
                ("Skip jobs more than 39 km from Manchester in a straight line, unless they are remote.", leeds, True),
                ("Skip jobs more than 5 miles from Leeds in a straight line, unless they are remote.", leeds, False),
                ("Skip jobs more than 5 miles from Leeds in a straight line, unless they are remote.", staff, True),
                ("Skip jobs that pay \u00a320 an hour or less.", leeds, True), ("Skip jobs that pay \u00a319.99 an hour or less.", leeds, False),
                ("Skip jobs that pay \u00a341,600 a year or less.", leeds, True), ("Skip jobs that pay \u00a341,599 a year or less.", leeds, False),
                ('Skip jobs with the words "Staff" in the title.', staff, True), ('Skip jobs with the words "nurses staff" in the title.', staff, True),
                ('Skip jobs with the words "Staff Nurse Nights" in the title.', staff, False), ('skip jobs with the words \u201cStaff\u201d in the title', staff, True),
                (f"Don't show jobs from Somebody Else ({PAGE}).", staff, True), ("Don\u2019t show jobs from thornwick foods (jobs.lever.co/other).", staff, True),
                ("Don't show jobs from Somebody Else (https://jobs.lever.co/other).", staff, False)):
            with self.subTest(words):
                self.assertEqual(self.takes(words, v, person), want)

    def test_words_it_cant_follow_are_never_called_in_use(self):
        """Also when they are nearly one of its own sentences."""
        person = me("grace")
        for words in ("Skip agencies that hide the employer's name.", "Don't show jobs from agencies.", "Don't show jobs from Thornwick Foods.",
                      "Skip jobs with nights in the title.", 'Skip jobs with the words "Nurse" in the title when most of the day is something else.',
                      'Skip jobs with the words "..." in the title.', "Skip jobs more than ten miles from Manchester in a straight line, unless they are remote.",
                      "Skip jobs more than 10 miles from Manchester.", "Don't show jobs from Thornwick Foods (their page).", "Skip jobs that pay a lot or less.",
                      "Skip jobs that pay \u00a330,000 a year plus a bonus or less.", "Skip jobs that pay \u00a320,000 to \u00a330,000 a year or less.", "=1+1", NASTY[7]):
            with self.subTest(words):
                meaning = rules.understand(words, person)
                self.assertEqual((meaning.kind, meaning.takes), ("", None))
                self.assertRegex(meaning.says, "^In your own words")
                self.assertRegex(meaning.says, "your AI goes by it for each posting it reads. For a job nobody has read it does nothing|nobody can follow it")
                if "nobody can" not in meaning.says:   # somebody who picked nobody hears that it does nothing
                    self.assertEqual(rules.understand(words, person | {"reader": person["reader"] | {"model": "none"}}).says, rules.FOR_A_READER)
        for words, why in (("Skip jobs more than 10 miles from Nether Thistleby in a straight line, unless they are remote.", "does not know a town called Nether Thistleby"),
                           ("Skip jobs more than 10 miles from Newport in a straight line, unless they are remote.", "more than one Newport in the United Kingdom"),
                           ("Skip jobs that pay \u00a330,000 or less.", "does not say if that is for a year"), ("Skip jobs that pay 30,000 a year or less.", "which money"),
                           ("Skip jobs that pay $30,000 a year or less.", "which money"), ("Skip jobs that pay USD 30,000 a year or less.", "in GBP, .* does not compare that with USD")):
            with self.subTest(words):
                meaning = rules.understand(words, person)
                self.assertIsNone(meaning.takes)
                self.assertRegex(meaning.says, f"^Not in use, because .*{why}")

    def test_too_far_is_the_distance_of_the_rest_of_the_desk(self):
        person = me("grace", place={"distance": "10 miles", "also": ["Ireland"] if "Ireland" in shape.COUNTRIES else ["Germany"], "ways": ["remote", "hybrid", "on site"]})
        rule = "Skip jobs more than 2 miles from Manchester in a straight line, unless they are remote."
        for place, way, want in (("Stockport, UK", "", True), ("Manchester, UK", "", False), ("Berlin, Germany", "on site", True), ("Berlin, Germany", "remote", False),
                                 ("United Kingdom", "remote", False), ("Nether Thistleby, UK", "", False), ("Stockport, UK; Manchester, UK", "", False),
                                 ("Stockport, UK; Berlin, Germany", "", True), ("Leeds, UK; Stockport, UK", "", True)):
            with self.subTest(place=place, way=way):
                v = verdict(person, place=place, way=way)
                self.assertNotEqual(v["list"], "out")
                self.assertEqual(self.takes(rule, v, person), want)
        stays = rules.take_away([rules.Rule(rule, True, "", False, 2, 1, rules.understand(rule, person))], [verdict(person, place="Nether Thistleby, UK")])[0]
        self.assertRegex(" ".join(stays["check"]), "I don't know how far Nether Thistleby.* is from Manchester", "a town it doesn't know keeps its note")

    def test_pay_that_cant_be_compared_never_takes_a_job_away(self):
        """Another currency, no period, no top, no pay: the same as in the rest of the desk."""
        person = me("grace", pay={"lowest": 0})
        rule = "Skip jobs that pay \u00a340,000 a year or less."
        for pays, want in (("\u00a330,000 a year", True), ("\u00a340,000 a year", True), ("\u00a330,000 to \u00a341,000 a year", False), ("\u00a319 an hour", True),
                           ("Up to \u00a339,000 a year", True), ("From \u00a330,000 a year", False), ("\u00a330,000", False), ("$30,000 a year", False),
                           ("EUR 30,000 a year", False), ("", False)):
            with self.subTest(pays):
                self.assertEqual(self.takes(rule, verdict(person, pays=pays), person), want)
        dollars = me("grace", pay={"lowest": 0, "currency": "USD"})
        self.assertRegex(rules.understand(rule, dollars).says, "^Not in use, because your pay in Set up is in USD", "it follows the currency in Set up")

    def test_when_there_is_no_rule_worth_a_yes_it_says_why(self):
        person = me("grace", place={"distance": "10 miles", "ways": ["remote", "hybrid", "on site"]}, pay={"lowest": 0})
        for wrong, more, why in (("far", {"place": "United Kingdom", "way": "remote"}, "from home"), ("far", {"place": "Manchester, UK"}, "no shorter distance"),
                                 ("far", {"place": "Nether Thistleby, UK"}, "does not know for sure how far"), ("pay", {}, "does not post its pay"),
                                 ("pay", {"pays": "$50,000 a year"}, "which money"), ("pay", {"pays": "EUR 50,000 a year"}, "in EUR and yours is in GBP"),
                                 ("pay", {"pays": "\u00a350,000"}, "a year, a month, a day or an hour"), ("pay", {"pays": "From \u00a350,000 a year"}, "how high the pay goes"),
                                 ("title", {"title": "..."}, "no words"), ("employer", {"board": "lever/gone"}, "don't follow this employer")):
            with self.subTest(wrong, why=why):
                words, none = rules.suggest(wrong, verdict(person, **more), person)
                self.assertEqual(words, "")
                self.assertIn(why, none)
        for city, why in (("", "gave no city"), ("Newport", "which town you mean")):
            self.assertIn(why, rules.suggest("far", verdict(person), me("grace", place={"city": city}))[1])

    def test_a_rule_that_comes_with_the_desk_is_only_shown_when_the_desk_does_that(self):
        """An unfinished form is not an application. That a posting beats the listing is only true for a job somebody has read, so the page,
        where nobody reads, does not claim it."""
        self.assertEqual([words for words, _ in rules.BUILT_IN], ["An unfinished form is not an application."])
        home = Path(tempfile.mkdtemp(dir=test_page.THROWAWAY.name))
        one = tracker.Tracker(home)
        for choice in ("apply", "later"):
            one.add({"employer": "Thornwick Foods", "title": choice, "kind": "", "place": "", "pays": "", "url": "", "board": ""}, choice, profile.mark(profile.read(one.file)))
        states = {some["name"]: some["jobs"] for some in one.view()["states"]}
        self.assertEqual((len(states["Applied"]), [card["proof"] for name in tracker.NOT_YET for card in states[name]]), (0, ["", ""]))
        person = me("grace", place={"ways": ["remote", "hybrid", "on site"]})
        v = verdict(person, way="hybrid", text="This is a fully remote role in the United Kingdom.")
        self.assertTrue(v["place"].startswith("Hybrid"), "when this changes, the other rule can be shown on the page too")


class Kept(unittest.TestCase):
    """rules.md and pay_rules.md, also changed by hand."""

    def setUp(self):
        self.home = Path(tempfile.mkdtemp(dir=test_page.THROWAWAY.name))
        self.memory, self.me = memory.Memory(self.home), me("grace")
        self.rules, self.file, self.pay = self.memory.rules, self.home / "memory" / "rules.md", self.home / "pay_rules.md"

    def add(self, words: str, came: str = "You added it after Cook at Thornwick Foods, on 3 January 2027.") -> str:
        return self.rules.add(words, came, self.rules.mark, self.me)

    def all(self) -> list:
        return [(rule.words, rule.on) for rule in self.rules.all(self.me)]

    def write(self, words: str, file: Path | None = None) -> None:
        self.file.parent.mkdir(exist_ok=True)
        (file or self.file).write_bytes(words.encode())

    def refused(self, act, *words) -> str:
        before = {file: profile.read(file) for file in (self.file, self.pay)}
        with self.assertRaises(tracker.Refused) as no:
            act(*words)
        self.assertEqual({file: profile.read(file) for file in before}, before)
        self.assertRegex(str(no.exception), "^Nothing is saved")
        return str(no.exception)

    def test_it_is_plain_text_a_person_can_read(self):
        self.add('Skip jobs with the words "Cook" in the title.')
        self.add("Show the ward type first.")
        self.rules.switch(0, False, self.rules.mark, self.me)
        self.assertEqual(self.file.read_text(encoding="utf-8").split("\n"), [
            "# Rules. [x] counts and [ ] is paused.", "",
            '- [ ] Skip jobs with the words "Cook" in the title.', "      You added it after Cook at Thornwick Foods, on 3 January 2027.",
            "- [x] Show the ward type first.", "      You added it after Cook at Thornwick Foods, on 3 January 2027.", ""])

    def test_a_rule_about_pay_is_never_in_the_memory(self):
        """A reader may be given the memory one day. So a rule with an amount in it, in the desk's words or in the person's own, is kept apart."""
        for words in ("Skip jobs that pay \u00a330,000 a year or less.", "Nothing under 30k", "Skip anything below 28,000 unless it is a museum", "Not for 14.50 an hour"):
            self.add(words)
            self.assertFalse(self.file.exists(), words)
        public = ["Skip jobs posted before 2025", 'Skip jobs with the words "Cook 12000 meals" in the title.', "Don't show jobs from Number 1000 (jobs.lever.co/n1000)."]
        for words in public:
            self.add(words)
        self.assertEqual((len(self.pay.read_text(encoding="utf-8").split("- [x]")), [words for words, _ in self.all()][:3]), (5, public))
        self.assertRegex(rules.understand("Nothing under 30k", self.me).says, "nobody can follow it")
        self.write("- Skip jobs that pay \u00a330,000 a year or less.\n")
        self.assertRegex(self.memory._see_rules(self.me)["notes"][0], "is in rules.md, which Claude may read in Claude Code. Move it to pay_rules.md")

    def test_pay_in_words_is_about_pay_too(self):
        """A number can be written out, and the money can be a word. What only sounds like pay goes to a reader like any other rule."""
        for words in ("I need at least 20 pounds an hour.", "My minimum is 30 dollars an hour.", "Twenty an hour or more", "At least eighty thousand a year",
                      "Not for less than twenty-five euros", "No less than 20 quid", "The salary has to be better than mine now", "Nothing that pays badly",
                      "I have to earn more than now", "More than the minimum wage"):
            with self.subTest(words):
                self.add(words)
                self.assertFalse(self.file.exists())
                self.assertEqual(rules.understand(words, self.me).says, rules.NAMES_MONEY)
        for words in ("No lifting of more than 50 pounds", "No more than 3 days a week on site", "Only with paid parental leave", "No unpaid internships",
                      "No payment processors", "At most one week a month away", "No shifts of twelve hours a day", "Skip jobs with PHP", "They have to pay attention to safety"):
            with self.subTest(words):
                self.assertEqual(rules.understand(words, self.me).says, rules.ON_THE_PAGE)

    def test_a_rule_that_began_with_the_pay_stays_private_in_any_words(self):
        """The person pressed "Pay is too low" and wrote something of their own that names no money at all."""
        self.rules.add("More than my last job gave me", "", self.rules.mark, self.me, from_pay=True)
        self.assertFalse(self.file.exists())
        there = self.rules.all(self.me)[0]
        self.assertEqual((there.private, there.meaning.says, rules.for_a_reader([there])), (True, rules.NAMES_MONEY, []))
        self.rules.add('Skip jobs with the words "Cook" in the title.', "", self.rules.mark, self.me, from_pay=True)
        self.assertIn("Cook", self.file.read_text(encoding="utf-8"), "one of the desk's own sentences about something else is what it says")

    def test_a_rule_about_pay_in_the_wrong_file_is_not_shown_to_a_reader(self):
        """Somebody wrote it into rules.md by hand. The person is told, and what is printed for a reader leaves the words out."""
        self.write("- No agencies\n- I need at least 20 pounds an hour.\n- No clinics\n")
        self.assertIn("20 pounds", self.memory._see_rules(self.me)["notes"][0])
        seen = self.memory._see_rules(self.me, for_a_reader=True)
        self.assertNotIn("20 pounds", json.dumps(seen))
        self.assertRegex(seen["notes"][0], "^Rule 2 is about pay")
        self.assertEqual([(one["n"], one["words"]) for one in seen["kept"]], [(0, "No agencies"), (2, "No clinics")], "the others keep their numbers")
        self.assertEqual(self.memory.find("pounds", self.me, True, [], [], for_a_reader=True)["hits"], [])

    def test_whatever_the_words_are_they_come_back_the_same(self):
        for words in (*NASTY, "# no heading", "- [ ] no box", "[x] twice", "<img src=https://example.org/x.png>", "![x](https://example.org/x.png)", "a\u2028b", "\u202eback"):
            shown = boards.line(words)
            if re.search(r"\w", shown):
                self.file.unlink(missing_ok=True)
                self.pay.unlink(missing_ok=True)
                self.add(words, f"You added it after {shown}, on 3 January 2027.")
                rule, = self.rules.all(self.me)
                self.assertEqual((rule.words, rule.came, rule.on), (shown, f"You added it after {shown}, on 3 January 2027.", True))
                raw = (self.pay if rule.private else self.file).read_text(encoding="utf-8")
                self.assertNotRegex(raw, r"(?<!\\)<|\]\(", "a program that shows the page with pictures and links finds none in it")
            else:
                self.assertIn("no words yet", self.refused(self.add, words))

    def test_a_change_made_by_hand_counts(self):
        self.write("My rules\r\n\r\n# Below here\r\n* [X] Skip jobs with the words \"Cook\" in the title.\r\n\tAsk Noor about this one.\r\n\tShe knows.\r\n[ ] No trains\r\n"
                   "- Nothing on the coast\r\n---\r\n  - Also no boats\r\n")
        self.assertEqual(self.all(), [("My rules", True), ('Skip jobs with the words "Cook" in the title.', True), ("No trains", False), ("Nothing on the coast", True),
                                      ("Also no boats", True)])
        self.assertEqual([rule.came for rule in self.rules.all(self.me)], ["", "Ask Noor about this one. She knows.", "", "", ""])
        self.rules.switch(2, True, self.rules.mark, self.me)
        self.rules.drop(1, self.rules.mark, self.me)
        self.assertEqual(self.file.read_bytes().decode(), "My rules\r\n\r\n# Below here\r\n- [x] No trains\r\n- Nothing on the coast\r\n---\r\n  - Also no boats\r\n",
                         "everything else stays as it was written")
        seen = self.memory._see_rules(self.me)
        self.assertEqual({one["came"] for one in seen["kept"]}, {"You wrote it in the file yourself."})
        self.file.unlink()
        self.assertEqual(self.all(), [], "a deleted page is no error")

    def test_a_file_that_changed_underneath_is_not_written_over(self):
        self.add("No trains")
        old = self.rules.mark
        self.file.write_bytes(self.file.read_bytes() + b"- No boats\n")
        for act in (lambda: self.rules.add("No planes", "", old, self.me), lambda: self.rules.switch(0, False, old, self.me), lambda: self.rules.drop(0, old, self.me)):
            self.assertIn("changed by something else", self.refused(act))
        self.assertIn("no change to take back", self.refused(self.memory.undo), "taking back would lose the new line")
        self.pay.write_text("- No boats\n", encoding="utf-8")
        self.assertIn("changed by something else", self.refused(self.rules.drop, 0, f"{old.split()[0]} none", self.me), "both files count")

    def test_a_file_it_cant_read_is_said_and_left_alone(self):
        self.write("")
        self.file.write_bytes("- caf\u00e9\n".encode("cp1252"))
        seen = self.memory._see_rules(self.me)
        self.assertRegex(seen["notes"][0], "can't read rules.md because it is not saved as plain UTF-8 text.* None of your own rules counts")
        self.assertIn("UTF-8", self.refused(self.add, "No trains"))
        with mock.patch.object(profile.os, "replace", side_effect=PermissionError(13, "Permission denied")), mock.patch.object(profile.time, "sleep"):
            self.file.unlink()
            self.assertIn("can't be written (permission denied)", self.refused(self.add, "No trains"))

    def test_every_change_can_be_taken_back_one_by_one(self):
        steps = [self.snap()]
        for act in (lambda: self.add("No trains"), lambda: self.add("Skip jobs that pay \u00a320 an hour or less."), lambda: self.rules.switch(1, False, self.rules.mark, self.me),
                    lambda: self.rules.drop(0, self.rules.mark, self.me)):
            act()
            steps.append(self.snap())
        for before in reversed(steps[:-1]):
            self.assertTrue(self.memory.changes.last())
            self.assertRegex(self.memory.undo(), "^Taken back: ")
            self.assertEqual(self.snap(), before)
        self.assertEqual(self.memory.changes.last(), "")
        self.refused(self.memory.undo)

    def snap(self) -> list:
        return [profile.read(file) for file in (self.file, self.pay)]

    def test_the_same_rule_twice_is_there_once(self):
        self.add("No trains")
        self.assertIn("have this rule already.", self.refused(self.add, "no  TRAINS"))
        self.rules.switch(0, False, self.rules.mark, self.me)
        self.assertIn("and it is paused", self.refused(self.add, "No trains"))
        before = self.snap()
        self.assertEqual((self.rules.switch(0, False, self.rules.mark, self.me), self.snap()), ("", before), "paused twice is paused once")
        for n in (-1, 1, 99):
            self.assertIn("that rule is not there", self.refused(self.rules.drop, n, self.rules.mark, self.me))


class Loop(test_page.Served):
    """Not for me, what was wrong with it, one rule, a yes, and the list after it."""

    def setUp(self):
        super().setUp()
        self.save(answers("sam", employers=fake_boards.ALL, reader={"jobs_per_day": 9}))
        self.page = self.ask("read")

    def jobs(self, page: dict | None = None) -> list[dict]:
        return [one for some in (page or self.page)["lists"] for one in some["jobs"]]

    def fits(self, page: dict | None = None) -> list:
        return [(one["title"], one["employer"]) for one in self.jobs(page) if "gone" not in one]

    def key(self, title: str, employer: str = "") -> str:
        return next(one["key"] for one in self.jobs() if one["title"] == title and employer in one.get("employer", ""))

    def press(self, where: str, job: str, **more) -> dict:
        got = self.ask(where, job=job, mark=self.page["mark"], ruled=self.page["ruled"], **more)
        self.page = got.get("page", self.page)
        return got

    def no(self, title: str, employer: str = "") -> str:
        job = self.key(title, employer)
        self.assertEqual(self.press("decide", job, choice="no")["refused"], "")
        return job

    def out(self, page: dict | None = None) -> dict:
        return {some["name"].partition(":")[0]: some["jobs"] for some in (page or self.page)["out"]}

    def test_a_no_asks_what_was_wrong_and_the_job_is_gone_already(self):
        self.assertEqual([said for _, said in self.page["wrong"]], ["Not really my work", "Too far", "Pay is too low", "Not this employer"])
        job = self.no("Brand Designer", "Harrowmere")
        gone = next(one for one in self.jobs() if one["key"] == job)
        self.assertEqual((gone["ask"], gone["rule"], gone["back"]), (True, None, True))
        self.press("decide", self.key("Senior Graphic Designer"), choice="later")
        self.assertEqual([one["ask"] for one in self.jobs() if "gone" in one], [False, True], "only a no is asked about")
        for wrong in form.WRONG:
            self.press("why", job, choice=wrong)
        self.assertFalse((self.home / "memory" / "rules.md").exists() or (self.home / "pay_rules.md").exists(), "nothing becomes a rule without a yes")

    def test_a_rule_counts_at_once_and_every_job_it_takes_is_listed_with_it(self):
        before = self.fits()
        job = self.no("Brand Designer", "Thornwick")
        got = self.press("why", job, choice="employer")
        self.assertEqual(got["words"], f"Don't show jobs from Thornwick Foods ({PAGE}).")
        self.assertRegex(got["says"], "^The desk follows this by itself. Of the jobs that fit now it takes away this one and 2 more. .*The employer stays in Set up")
        added = self.press("agree", job, words=got["words"])
        self.assertRegex(added["said"], "^Added to your rules: .* It counts from now on.$")
        self.assertEqual(self.fits(), [one for one in before if one[1] != "Thornwick Foods"])
        taken = self.out().get("Taken away by a rule of yours", [])
        self.assertEqual({one["title"] for one in taken}, {"Senior Graphic Designer", "Publication Designer"})
        self.assertEqual({one["why"] for one in taken}, {f"Your rule: {got['words']}"})
        self.assertEqual(self.page["out"][0]["name"], "Taken away by a rule of yours: 2", "the ones that came closest come first")
        gone = next((one for one in self.jobs() if one["key"] == job), {"rule": {"words": "the line is gone"}, "back": False})
        self.assertEqual((gone["rule"]["words"], gone["back"]), (got["words"], True), "the job itself keeps its line")
        self.assertIn(fake_boards.ALL[0], self.ask("open")["answers"]["employers"], "the employer stays in Set up")
        with on(1):
            page = self.ask("read")
            self.assertEqual(self.fits(page), [one for one in before if one[1] != "Thornwick Foods"], "and from the next reading on")
            self.assertEqual(len(self.out(page)["Taken away by a rule of yours"]), 2)

    def test_every_job_that_came_in_is_still_somewhere(self):
        job = self.no("Publication Designer", "Thornwick")
        self.press("agree", job, words='Skip jobs with the words "Designer" in the title.')
        self.assertEqual(self.fits(), [])
        self.assertEqual(self.page["done"] or self.page["empty"], "You have been through today's list.")
        with on(1):
            page = self.ask("today")
            out = sum(int(some["name"].rpartition(": ")[2]) for some in page["out"])
            self.assertEqual(out + 1, 29, "one was refused by hand, and nothing disappeared without a word")
            self.assertEqual(page["elsewhere"], "1 open job is left out here, because you said no to one.")
            self.assertEqual([v["title"] for v in page["revisit"]], ["Publication Designer"])
            self.assertEqual(page["revisit"][0]["state"], "Not for me")
            self.assertNotIn("notes", page["revisit"][0])
            self.assertEqual(page["empty"], "There is nothing new for you. You decided on some of the jobs that fit, and your rules take the others away. "
                                            "Below you see which.")
        (self.home / "tracker.csv").unlink()
        self.assertEqual(self.ask("today")["empty"], "None of the 29 open jobs fits your answers and your rules. Below you see why.")

    def test_the_rule_and_the_no_can_be_taken_back(self):
        before = self.page["lists"], self.page["out"], self.page["mark"] != ""
        job = self.no("Brand Designer", "Thornwick")
        self.press("agree", job, words=self.press("why", job, choice="employer")["words"])
        got = self.press("unrule", job)
        self.assertEqual((got["refused"], got["said"]), ("", f"Taken out of your rules: Don't show jobs from Thornwick Foods ({PAGE})."))
        gone = next(one for one in self.jobs() if one["key"] == job)
        self.assertEqual((gone["rule"], gone["ask"], len(self.fits())), (None, True, 4), "the job is still a no")
        self.assertIn("that rule is not there any more", self.press("unrule", job)["refused"])
        self.press("agree", job, words=self.press("why", job, choice="employer")["words"])
        got = self.press("decide", job, choice="back")
        self.assertRegex(got["said"], "is off the tracker.* The rule you added after it is gone too.$")
        self.assertEqual((self.page["lists"], self.page["out"]), before[:2], "and the job is on the list again")

    def test_a_paused_rule_stops_counting_at_once(self):
        job, before = self.no("Brand Designer", "Harrowmere"), self.fits()
        self.press("agree", job, words=self.press("why", job, choice="employer")["words"])
        self.assertLess(len(self.fits()), len(before))
        got = self.ask("switch", rule=0, on=False, ruled=self.page["ruled"])
        shown = got["page"]["rules"]["follows"][1]
        self.assertEqual((got["refused"], shown["on"], shown["state"].partition(".")[0]), ("", False, "Paused, so it does not count now"))
        self.assertEqual(self.fits(self.ask("today")), before)
        got = self.ask("switch", rule=0, on=True, ruled=got["page"]["mark"])
        self.assertLess(len(self.fits(self.ask("today"))), len(before))
        got = self.ask("drop", rule=0, ruled=got["page"]["mark"])
        self.assertEqual((self.fits(self.ask("today")), len(got["page"]["rules"]["follows"])), (before, 1))
        got = self.ask("restore")
        self.assertRegex(got["said"], "^Taken back: Taken out of your rules")
        self.assertLess(len(self.fits(self.ask("today"))), len(before))

    def test_words_of_the_persons_own_are_kept_and_change_nothing(self):
        self.save(answers("sam", employers=fake_boards.ALL, reader={"jobs_per_day": 9, "model": "none"}))
        job, before = self.no("Brand Designer", "Harrowmere"), self.fits()
        self.assertEqual(self.press("words", job, words="Skip agencies that hide the employer's name.")["says"], rules.FOR_A_READER)
        got = self.press("agree", job, words="Skip agencies that hide the employer's name.")
        self.assertEqual(got["said"], f"Added to your rules: Skip agencies that hide the employer's name. {rules.FOR_A_READER}")
        self.assertEqual(self.fits(), before)
        seen = self.ask("memory")["rules"]
        self.assertEqual([one["words"] for one in seen["follows"]], ["An unfinished form is not an application."])
        self.assertEqual([(one["words"], one["state"], one["came"]) for one in seen["kept"]], [
            ("Skip agencies that hide the employer's name.", rules.FOR_A_READER, f"You added it after Brand Designer at Harrowmere, on {said(0)}.")])
        self.assertNotRegex(json.dumps(seen["kept"]), "In use")

    def test_an_answer_about_pay_is_private_whatever_words_come_of_it(self):
        job = self.no("Brand Designer", "Harrowmere")
        self.press("why", job, choice="pay")
        self.assertEqual(self.press("words", job, words="More than my last job gave me", wrong="pay")["says"], rules.NAMES_MONEY)
        got = self.press("agree", job, words="More than my last job gave me", wrong="pay")
        self.assertEqual(got["said"], f"Added to your rules: More than my last job gave me. {rules.NAMES_MONEY}")
        self.assertFalse((self.home / "memory" / "rules.md").exists())
        self.assertIn("More than my last job gave me", (self.home / "pay_rules.md").read_text(encoding="utf-8"))

    def test_changed_words_that_it_can_follow_are_followed_and_counted(self):
        job = self.no("Brand Designer", "Harrowmere")
        self.assertRegex(self.press("words", job, words='Skip jobs with the words "Designer" in the title.')["says"], "takes away this one and 4 more")
        self.assertRegex(self.press("words", job, words='Skip jobs with the words "Senior" in the title.')["says"], "takes away 1, and it does not catch this one")
        self.assertRegex(self.press("words", job, words='Skip jobs with the words "Plumber" in the title.')["says"], "takes away none, and it does not catch this one")
        self.assertEqual(self.press("words", job, words="  ")["says"], "Write the rule first.")

    def test_a_yes_that_makes_no_sense_any_more_is_refused(self):
        job, applied = self.no("Brand Designer", "Harrowmere"), self.key("Publication Designer", "Harrowmere")
        self.press("decide", applied, choice="apply")
        for words, sent, why in (("", {}, "no words yet"), ("No trains", {"ruled": "old"}, "changed by something else"), ("No trains", {"job": "nobody 1"}, "not one you said no to"),
                                 ("No trains", {"job": self.key("Senior Graphic Designer")}, "not one you said no to"), ("No trains", {"job": applied}, "not one you said no to")):
            got = self.ask("agree", **{"job": job, "words": words, "ruled": self.page["ruled"]} | sent)
            self.assertIn(why, got["refused"])
        self.assertFalse((self.home / "memory" / "rules.md").exists())
        self.assertIn("not in the last reading", self.ask("why", job="nobody 1", choice="far")["says"])
        self.assertIn("not in the last reading", self.ask("why", job=job, choice="ugly")["says"])
        for where in ("switch", "drop"):
            for n in (0, "0", None, True, -1):
                self.assertIn("that rule is not there", self.ask(where, rule=n, on=True, ruled=self.page["ruled"])["refused"])

    def test_rules_it_cant_read_are_said_on_today(self):
        (self.home / "memory" / "rules.md").write_bytes("- caf\u00e9\n".encode("cp1252"))
        page = self.ask("today")
        self.assertRegex(" ".join(page["notes"]), "Your rules don't count now, so jobs they take away may be here again. I can't read rules.md")
        self.assertEqual((page["wrong"], len(self.fits(page))), ([], 5))

    def test_a_rule_that_a_change_in_set_up_stops_is_said_on_today(self):
        job, before = self.no("Senior Graphic Designer"), self.fits()
        self.press("agree", job, words="Skip jobs that pay $120,000 a year or less.")
        self.assertLess(len(self.fits()), len(before))
        self.save(answers("sam", employers=fake_boards.ALL, reader={"jobs_per_day": 9}, pay={"currency": "EUR"}))
        page = self.ask("today")
        self.assertEqual(self.fits(page), before)
        self.assertEqual(page["notes"], ["1 rule of yours can't be followed now, so jobs it takes away may be here again. Memory says why."])
        kept, = self.ask("memory")["rules"]["kept"]
        self.assertRegex(kept["state"], "^Not in use, because it does not say which money that is", "a dollar sign alone is only the own dollar of somebody who has one")
        self.ask("switch", rule=0, on=False, ruled=page["ruled"])
        self.assertEqual(self.ask("today")["notes"], [], "a paused one is no news")

    def test_a_no_after_a_rule_was_made_from_it_does_not_count_the_job_twice(self):
        job = self.no("Brand Designer", "Harrowmere")
        self.press("agree", job, words=self.press("why", job, choice="employer")["words"])
        self.assertEqual((self.page["elsewhere"], len([one for one in self.jobs() if "gone" in one])), ("", 1))


class Remembered(test_page.Served):
    """The pages in memory and reports."""

    PRIVATE = {"degree": "rule out", "licence": "tell me", "permit": "rule out"}

    def text(self, name: str) -> str:
        return (self.home / name).read_text(encoding="utf-8")

    def report(self, when: int = 0) -> str:
        return f"reports/{day.now() + datetime.timedelta(when):%Y-%m-%d}.md"

    def test_the_lowest_pay_and_the_private_answers_are_never_in_the_memory_or_in_a_report(self):
        """Two people who only differ in those get the same pages, letter for letter."""
        found = []
        for lowest, breakers in ((45678, self.PRIVATE | {"travel": "rule out"}), (0, {"travel": "rule out"})):
            for name in self.files():
                (self.home / name).unlink()
            self.desk = self.start()
            with mock.patch.object(day, "now", lambda: datetime.datetime(2027, 1, 24, 9, 30).astimezone()):
                self.save(answers("grace", name="Zebulon", pay={"lowest": lowest, "show_unposted": True}, reader={"jobs_per_day": 9}, employers=fake_boards.ALL, deal_breakers=None) | {"deal_breakers": breakers})
                page = self.ask("read")
                self.assertEqual(any(one["why"] or "lowest" in " ".join(one["lines"]) for some in page["lists"] for one in some["jobs"]), bool(lowest))
                job = next(one["key"] for some in page["lists"] for one in some["jobs"] if one["title"] == "Staff Nurse")
                got = self.ask("decide", job=job, choice="apply", mark=page["mark"])["page"]
                self.ask("change", row=0, mark=got["mark"], state="Closed", words="I have no degree and want 45678", next=None, due=None)
                self.ask("read")
            found.append({name: words for name, words in self.everything().items() if name.startswith(("memory", "reports"))})
        self.assertEqual(len(found[0]), 4)
        self.assertEqual(found[0].keys(), found[1].keys())
        for name in found[0]:
            self.assertEqual(found[0][name].decode(), found[1][name].decode(), name)
            self.assertNotRegex(found[0][name].decode(), r"(?i)45.?678|degree|licen[cs]e|permit|lowest|compared|pays less")
        self.assertIn("Zebulon", found[0]["memory/about.md"].decode())

    def test_which_jobs_got_a_place_does_not_tell_what_a_person_thinks_of_a_pay(self):
        """With fewer places than jobs, a job that pays too little loses its place on Today. The report and the log are the same for everybody."""
        found = []
        for lowest, rule in ((0, ""), (110000, ""), (0, "- [x] Skip jobs that pay $104,000 a year or less.\n")):
            for name in self.files():
                (self.home / name).unlink()
            self.desk = self.start()
            with mock.patch.object(day, "now", lambda: datetime.datetime(2027, 1, 24, 9, 30).astimezone()):
                self.save(answers("sam", pay={"lowest": lowest}, reader={"jobs_per_day": 2}, employers=fake_boards.ALL))
                if rule:
                    (self.home / "pay_rules.md").write_text(rule, encoding="utf-8")
                page = self.ask("read")
            first = page["lists"][0]["jobs"][0]["title"]
            self.assertEqual(first == "Senior Graphic Designer", not lowest and not rule, "on Today it does count")
            found.append({name: words.decode() for name, words in self.everything().items() if name.startswith(("memory", "reports"))})
        self.assertEqual(found[0], found[1])
        self.assertEqual(found[0], found[2])
        self.assertIn(memory.NOT_BY_PAY, " ".join(found[0].values()))

    def test_a_note_about_work_permits_stays_out_of_a_report(self):
        """It is only there once somebody reads, and a report must not tell who asked. The question itself is there for everybody."""
        person, silent = me("grace", deal_breakers={"permit": "rule out"}), {"permit": {"answer": "not stated", "quote": ""}}
        raw = {"id": "1", "employer": "X", "title": "Staff Nurse", "posted": "2026-12-20", "url": "", "location": "Manchester, UK", "pay": "", "stated": "",
                                  "employment_type": "Full-time", "text": ""}
        self.assertIn(shape.ASK_ABOUT_PERMITS, shape.decide(person, raw, silent)["check"])
        v = shape.decide(shape.for_a_reader(person), raw, silent) | {"went": None, "key": "1", "before": ""}
        page = {"state": "", "nobody": "", "notes": [], "empty": "", "out": []}
        self.assertNotIn(shape.ASK_ABOUT_PERMITS, "\n".join(memory.report({"today": day.now().date(), "shown": [v], "over": []}, page)))

    def test_about_you_follows_set_up_until_somebody_changes_it(self):
        self.save(answers("grace", employers=fake_boards.ALL))
        self.assertIn("It looks for: Staff Nurse, Senior Staff Nurse and Practice Nurse\n", self.text("memory/about.md"))
        self.save(answers("grace", employers=fake_boards.ALL, place={"city": "Leeds"}))
        self.assertIn("in Leeds", self.text("memory/about.md"))
        file = self.home / "memory" / "about.md"
        file.write_text(self.text("memory/about.md") + "\nI speak some Dutch\n", encoding="utf-8")
        self.save(answers("grace", employers=fake_boards.ALL, place={"city": "Salford"}))
        self.assertRegex(self.text("memory/about.md"), r"(?s)in Salford.*\(mark \w+\).*I speak some Dutch")
        seen = self.ask("memory")["about"]
        self.assertEqual((seen["yours"], seen["notes"], seen["title"]), (["I speak some Dutch"], [], "About Grace"))
        self.assertNotIn("mark", " ".join(seen["lines"]))
        theirs = self.text("memory/about.md").replace("in Salford", "by the sea")
        file.write_text(theirs, encoding="utf-8")
        self.save(answers("grace", employers=fake_boards.ALL, place={"city": "Leeds"}))
        self.ask("read")
        self.assertEqual(self.text("memory/about.md"), theirs, "the desk never writes over what somebody changed")
        seen = self.ask("memory")["about"]
        self.assertIn("by the sea", " ".join(seen["lines"]))
        self.assertRegex(seen["notes"][0], "^You changed this page")
        file.unlink()
        self.assertRegex(self.ask("memory")["about"]["notes"][0], "^There is no file for this page now")
        self.save(answers("grace", employers=fake_boards.ALL, place={"city": "Leeds"}))
        self.assertIn("in Leeds", self.text("memory/about.md"), "after the file was deleted it starts over")

    def test_an_editor_may_end_the_lines_its_own_way(self):
        self.save(answers("grace"))
        file = self.home / "memory" / "about.md"
        file.write_bytes(b"\xef\xbb\xbf" + file.read_bytes().replace(b"\n", b"\r\n"))
        self.assertEqual(self.ask("memory")["about"]["notes"], [], "that is no change")
        self.save(answers("grace", place={"city": "Leeds"}))
        self.assertIn(b"in Leeds", file.read_bytes())

    def test_the_log_has_one_line_for_each_day_and_only_true_numbers(self):
        self.save(answers("sam", employers=[*fake_boards.ALL, "https://jobs.lever.co/broken"]))
        page = self.ask("read")
        reached = sum(len(some["jobs"]) for some in page["lists"])
        self.assertEqual(reached, 3)
        line = f"- {said(0)}: read 29 postings at 4 employers. 3 reached you. 1 employer did not answer. Free."
        self.assertEqual(self.text("memory/log.md"), f"# Log\n\n{line}\n")
        self.four.jobs["greenhouse"]["thornwick"] = self.four.jobs["greenhouse"]["thornwick"][:1]
        self.save(answers("sam", employers=fake_boards.ALL))
        self.ask("read")
        line = f"- {said(0)}: read 13 postings at 4 employers. 3 reached you. Free."
        self.assertEqual(self.text("memory/log.md"), f"# Log\n\n{line}\n", "the second reading of a day takes the place of the first")
        with on(1):
            self.ask("read")
        with on(2), mock.patch.dict(boards.ASK, {service: address.replace("{}", "broken") for service, address in boards.ASK.items()}):
            self.ask("read")
        lines = self.ask("memory")["log"]["lines"]
        self.assertEqual(lines, [f"{said(2)}: asked 4 employers, and none answered. 3 reached you. Free.",
                                 f"{said(1)}: read 13 postings at 4 employers. 3 reached you. Free.", line[2:]])
        self.assertNotRegex(" ".join(lines), "(?i)model|claude")
        self.ask("today")
        self.assertEqual(self.ask("memory")["log"]["lines"], lines, "looking at Today is no reading")

    def test_a_line_of_the_log_that_somebody_changed_stays(self):
        self.save(answers("sam", employers=fake_boards.ALL))
        self.ask("read")
        file = self.home / "memory" / "log.md"
        file.write_text(self.text("memory/log.md").replace("Free.", "Free. I was ill."), encoding="utf-8")
        self.ask("read")
        self.assertEqual([line.endswith("I was ill.") for line in self.ask("memory")["log"]["lines"]], [False, True])
        file.unlink()
        self.assertRegex(self.ask("memory")["log"]["empty"], "^Nothing is here yet")
        self.ask("read")
        self.assertEqual(len(self.ask("memory")["log"]["lines"]), 1)

    def test_with_nobody_to_ask_there_is_no_line_and_no_report(self):
        self.save(answers("sam"))
        self.ask("read")
        self.assertEqual(self.files(), test_page.SAVED)

    def test_a_reading_leaves_the_list_of_the_day(self):
        self.four.jobs["greenhouse"]["thornwick"][0]["content"] += "A secret of the text of the posting"
        self.save(answers("sam", employers=fake_boards.ALL, reader={"jobs_per_day": 4}))
        page, text = self.ask("read"), self.text(self.report())
        self.assertRegex(text, rf"^# Jobs on {said(0)}\n\nRead on .* 29 open jobs at 4 employers\.\n")
        for job in [one for some in page["lists"] for one in some["jobs"]] + page["over"]["jobs"]:
            self.assertIn(f"{job['title']}, {job['employer']}", text)
            self.assertIn(job["url"], text)
        first = page["lists"][0]["jobs"][1]
        for words in (first["posted"], first["lines"][0], *first["check"], *(other["url"] for other in first["also"]), "- Not one of your titles: 18"):
            self.assertIn(words, text)
        self.assertNotIn("A secret", text, "not the texts of the postings")
        self.ask("decide", job=page["lists"][0]["jobs"][0]["key"], choice="later", mark=page["mark"])
        self.ask("read")
        self.assertIn("It is in your tracker as Found.", self.text(self.report()))
        self.assertEqual(len([name for name in self.files() if name.startswith("reports")]), 1, "one for each day")
        with on(1):
            self.ask("read")
        self.assertEqual(len([name for name in self.files() if name.startswith("reports")]), 2)

    def test_a_report_somebody_wrote_in_is_not_lost(self):
        self.save(answers("sam", employers=fake_boards.ALL))
        self.ask("read")
        file = self.home / self.report()
        file.write_text(file.read_text(encoding="utf-8") + "Call Noor about the first one\n", encoding="utf-8")
        self.ask("read")
        self.assertIn("Call Noor about the first one", file.read_text(encoding="utf-8"), "below the desk's lines it stays when the page is written again")
        theirs = file.read_text(encoding="utf-8").replace("1. ", "1. Good one: ", 1)
        file.write_text(theirs, encoding="utf-8")
        for _ in range(2):
            self.ask("read")
        reports = [name for name in self.files() if name.startswith("reports")]
        self.assertEqual((file.read_text(encoding="utf-8"), len(reports) in (2, 3)), (theirs, True))
        self.assertRegex(reports[0], r"^reports/\d{4}-\d\d-\d\d at \d\d\.\d\d\.md$")

    def test_nothing_in_a_posting_can_act_in_a_page(self):
        """Some programs show such a page with pictures and links."""
        bad = "Cook <img src=https://example.org/x.png> ![x](https://example.org/x.png) # - [x]"
        self.four.jobs["greenhouse"]["thornwick"] = [fake_boards.greenhouse(bad, "Manchester, UK", "This is a full time role.", 1, employer=f"../../{bad}"),
                                                     fake_boards.greenhouse("Cook\n# Rules\n- [x] mine", "Manchester, UK", "This is a full time role.", 1, employer="CON")]
        self.save(answers("grace", work={"titles": ["Cook"]}, pay={"show_unposted": True, "lowest": 0}, employers=fake_boards.ALL[:1]))
        page = self.ask("read")
        jobs = page["lists"][0]["jobs"]
        self.assertEqual(len(jobs), 2)
        got = self.ask("decide", job=jobs[0]["key"], choice="apply", mark=page["mark"])["page"]
        words = self.ask("why", job=jobs[1]["key"], choice="title")["words"]
        got = self.ask("decide", job=jobs[1]["key"], choice="no", mark=got["mark"])["page"]
        self.assertEqual(self.ask("agree", job=jobs[1]["key"], words=words, ruled=got["ruled"])["refused"], "")
        self.ask("read")
        written = {name: raw.decode() for name, raw in self.everything().items() if name.endswith(".md")}
        self.assertEqual(len(written), 5)
        for name, text in written.items():
            self.assertNotRegex(text, r"(?<!\\)<|\]\(", name)
            self.assertEqual(len(re.findall("^#", text, re.M)), 2 if name.startswith("reports") else 1, "no heading but the desk's own")
        self.assertEqual(self.ask("memory")["employers"]["list"][0]["name"], jobs[0].get("employer"), "and on the page it is still the same name")

    # ------------------------------------------------------------ employers
    def decide(self, title: str, choice: str) -> dict:
        page = self.ask("today")
        job = next(one["key"] for some in [*page["lists"], page["over"] or {"jobs": []}] for one in some["jobs"] if one["title"] == title)
        return self.ask("decide", job=job, choice=choice, mark=page["mark"], ruled=page["ruled"])

    def employers(self) -> dict:
        return {one["name"]: one["lines"] for one in self.ask("memory")["employers"]["list"]}

    def test_the_page_of_an_employer_starts_when_the_person_deals_with_them(self):
        self.save(answers("sam", employers=fake_boards.ALL))
        self.ask("read")
        self.assertRegex(self.ask("memory")["employers"]["empty"], "^One page for each employer appears here once you deal with them")
        self.decide("Brand Designer", "no")
        self.assertEqual(self.employers(), {}, "a no is nothing to remember about them")
        got = self.decide("Senior Graphic Designer", "apply")
        went_in = f"{said(0)}: Senior Graphic Designer went into your tracker as Applying."
        self.assertEqual(self.employers(), {"Thornwick Foods": [went_in]})
        mark, row = got["page"]["mark"], 1
        with on(3):
            mark = self.ask("change", row=row, mark=mark, state="Applied", words="my private words", next=None, due=None)["page"]["mark"]
            mark = self.ask("change", row=row, mark=mark, state="Applied", words="my private words", next="Call Noor", due="")["page"]["mark"]
        with on(9):
            self.ask("change", row=row, mark=mark, state="Closed", words="They took somebody else", next=None, due=None)
        self.assertEqual(self.employers()["Thornwick Foods"], [went_in, f"{said(3)}: Senior Graphic Designer moved to Applied.", f"{said(9)}: Senior Graphic Designer is closed."])

    def test_a_press_by_mistake_leaves_nothing_on_the_page_of_an_employer(self):
        self.save(answers("sam", employers=fake_boards.ALL))
        self.ask("read")
        self.decide("Senior Graphic Designer", "apply")
        self.decide("Senior Graphic Designer", "back")
        self.assertEqual((self.employers(), [name for name in self.files() if "employers" in name]), ({}, []))
        mark = self.decide("Senior Graphic Designer", "later")["page"]["mark"]
        mark = self.ask("change", row=0, mark=mark, state="Interview", words="", next=None, due=None)["page"]["mark"]
        one = self.ask("memory")["employers"]["list"][0]
        self.ask("note", page=one["page"], words="Ask for Noor")
        lines = self.employers()["Thornwick Foods"]
        mark = self.ask("undo", mark=mark)["page"]["mark"]
        self.assertEqual(self.employers()["Thornwick Foods"], [lines[0], lines[2]], "the move is taken out, and the note stays")
        mark = self.ask("undo", mark=mark)["page"]["mark"]
        self.assertEqual(self.employers()["Thornwick Foods"], [f"{said(0)}, your note: Ask for Noor"])

    def test_a_job_that_goes_back_to_today_later_is_remembered(self):
        self.save(answers("sam", employers=fake_boards.ALL))
        self.ask("read")
        mark = self.decide("Senior Graphic Designer", "later")["page"]["mark"]
        with on(2):
            mark = self.ask("change", row=0, mark=mark, state="Applying", words="", next=None, due=None)["page"]["mark"]
            mark = self.ask("off", row=0, mark=mark)["page"]["mark"]
            self.assertEqual(self.employers()["Thornwick Foods"][-1], f"{said(2)}: Senior Graphic Designer is out of your tracker again.")
            self.ask("undo", mark=mark)
            self.assertEqual(self.employers()["Thornwick Foods"][-1], f"{said(2)}: Senior Graphic Designer moved to Applying.")

    def test_a_person_can_add_a_line_and_take_it_back(self):
        self.save(answers("sam", employers=fake_boards.ALL))
        self.ask("read")
        self.decide("Senior Graphic Designer", "apply")
        got = self.ask("note", page="Thornwick Foods.md", words=" They asked\nfor <two> samples ")
        self.assertEqual(got["page"]["employers"]["list"][0]["lines"][1], f"{said(0)}, your note: They asked for <two> samples")
        self.assertEqual(got["page"]["undo"], "Added to the page of Thornwick Foods: They asked for <two> samples")
        self.assertEqual(len(self.ask("restore")["page"]["employers"]["list"][0]["lines"]), 1)
        self.assertIn("no change to take back", self.ask("restore")["refused"])
        before = self.everything()
        for page, words, why in (("Thornwick Foods.md", "  ", "is empty"), ("Nobody.md", "x", "not there any more"), ("../rules.md", "x", "not there"), ("..\\about.md", "x", "not there"),
                                 (str(self.file), "x", "not there"), ("", "x", "not there")):
            self.assertIn(why, self.ask("note", page=page, words=words)["refused"])
        self.assertEqual(self.everything(), before)

    def test_a_page_changed_renamed_or_deleted_by_hand_is_no_problem(self):
        self.save(answers("sam", employers=fake_boards.ALL))
        self.ask("read")
        mark = self.decide("Senior Graphic Designer", "apply")["page"]["mark"]
        folder = self.home / "memory" / "employers"
        (folder / "Thornwick Foods.md").rename(folder / "the food people.md")
        with (folder / "the food people.md").open("a", encoding="utf-8") as file:
            file.write("\nTheir lift is broken\n")
        (folder / "Kitefield.md").write_text("They print on cloth\n* And on paper\n", encoding="utf-8")
        (folder / "broken.md").write_bytes(b"\xff\xfe")
        mark = self.ask("change", row=0, mark=mark, state="Applied", words="", next=None, due=None)["page"]["mark"]
        seen = self.ask("memory")["employers"]
        self.assertEqual({one["name"]: one["lines"] for one in seen["list"]}, {
            "Kitefield": ["They print on cloth", "And on paper"],
            "Thornwick Foods": [f"{said(0)}: Senior Graphic Designer went into your tracker as Applying.", "Their lift is broken", f"{said(0)}: Senior Graphic Designer moved to Applied."]})
        self.assertRegex(seen["notes"][0], "^broken.md is not shown, and it stays as it is")
        (folder / "the food people.md").unlink()
        self.ask("change", row=0, mark=mark, state="Interview", words="", next=None, due=None)
        self.assertEqual(self.employers()["Thornwick Foods"], [f"{said(0)}: Senior Graphic Designer moved to Interview."])

    def test_every_employer_gets_a_page_of_its_own_whatever_its_name_is(self):
        mind, names = memory.Memory(self.home), ["CON", "con page", "a/b", "a:b", "A B", "../../x", "x", ".", "...", ARABIC, "Smith & Sons (UK), Ltd.", "x" * 300, "-", "caf\u00e9", "nul",
                                                  "#1 Cars", "# x", "a \\< b", "a <b> [c](d)"]
        for name in names:
            self.assertEqual(mind.told(None, {"employer": name, "title": "Cook", "state": "Found"})[1], "")
            mind.told({"employer": name, "title": "Cook", "state": "Found"}, {"employer": name, "title": "Cook", "state": "Applied"})
        self.assertEqual({page.name: len(page.lines) for page in mind._employers()[0]}, {name: 4 for name in names})
        self.assertEqual({file.parent for file in self.home.rglob("*") if file.is_file()}, {self.home / "memory" / "employers"})
        for file in (self.home / "memory" / "employers").iterdir():
            self.assertNotRegex(file.name, r'(?i)[<>:"/\\|?*]|^(con|nul)\.|^[ .-]')
        self.assertEqual(mind.told(None, {"employer": "", "title": "Cook", "state": "Found"}), (None, ""))

    def test_a_page_that_cant_be_written_does_not_stop_the_tracker(self):
        self.save(answers("sam", employers=fake_boards.ALL))
        self.ask("read")
        (self.home / "memory" / "employers").write_text("a file where the folder should be", encoding="utf-8")
        got = self.decide("Senior Graphic Designer", "apply")
        self.assertEqual(got["refused"], "")
        self.assertRegex(got["said"], "is in your tracker as Applying.* The page of Thornwick Foods in your memory can't be written")
        self.assertRegex(self.ask("undo", mark=got["page"]["mark"])["said"], "^Taken back")

    # ------------------------------------------------------------ ask your notes
    def test_ask_your_notes_finds_words_in_every_part(self):
        self.save(answers("sam", employers=fake_boards.ALL))
        self.ask("read")
        got = self.decide("Senior Graphic Designer", "apply")["page"]
        got = self.ask("decide", job=next(one["key"] for some in got["lists"] for one in some["jobs"] if one["title"] == "Brand Designer"), choice="no", mark=got["mark"])["page"]
        self.ask("agree", job=next(one["key"] for some in got["lists"] for one in some["jobs"] if one["title"] == "Brand Designer"), words="Skip jobs that pay $1 an hour or less.",
                 ruled=got["ruled"])
        for asked, where in (("canada", ["About you"]), ("UNFINISHED form", ["Rules"]), ("hour skip", ["Rules"]), ("went into", ["Employers"]), ("29 postings", ["Log"]),
                             ("send the application", ["Tracker"]), ("thornwick", ["About you", "Rules", "Employers", "Tracker", "Tracker"]), ("zeppelin", [])):
            got = self.ask("find", words=asked)
            self.assertEqual([one["where"] for one in got["hits"]], where, asked)
            self.assertEqual(got["said"], f"Found in {day.many(len(where), 'place')}." if where else "Nothing in your notes about that yet.")
            for one in got["hits"]:
                self.assertEqual({piece.casefold() for piece in one["pieces"][1::2]} - set(asked.casefold().split()), set(), "only what was asked for is marked")
        self.assertEqual(len(self.four.asked), 4, "it asks nobody")

    def test_odd_questions_do_no_harm(self):
        self.save(answers("sam", employers=fake_boards.ALL))
        before = self.everything()
        for asked in ("", " ", "a", "(", ".*", "\\", "[a-", "a" * 5000, "(a+)+$" * 40, "\x00\x00", *NASTY):
            got = self.ask("find", words=asked)
            self.assertLessEqual(len(got["hits"]), 100)
            for one in got["hits"]:
                self.assertEqual(len(one["pieces"]) % 2, 1)
        self.assertEqual(self.ask("find", words=None)["hits"], self.ask("find")["hits"])
        self.assertEqual(self.ask("find", words=".*")["said"], "Nothing in your notes about that yet.", "it compares letters")
        self.assertEqual(self.everything(), before)
        (self.home / "memory" / "log.md").write_text("- kite\n" * 250, encoding="utf-8")
        got = self.ask("find", words="kite")
        self.assertEqual((got["said"], len(got["hits"])), ("Found in 250 places. Here are the first 100.", 100))
        (self.home / "tracker.csv").write_bytes(b"\xff\xfe")
        self.assertEqual(len(self.ask("find", words="kite")["hits"]), 100, "a tracker it can't read does not stop it")

    def test_answers_the_desk_cant_read_are_said_here_too(self):
        self.file.write_bytes(b'{"place": {"country": "Narnia"}}')
        self.assertIn("Narnia", self.ask("memory")["broken"][0])
        for where in ("switch", "drop", "note", "restore", "find"):
            self.assertIn("Narnia", json.dumps(self.ask(where, words="kite", rule=0)))
        self.assertEqual(self.files(), ["profile.json"])

    def test_before_anything_is_saved_every_page_says_so(self):
        seen = self.ask("memory")
        self.assertEqual([[page, name] for page, name, _ in seen["pages"]], [["about", "About you"], ["rules", "Rules"], ["employers", "Employers"], ["log", "Log"]])
        self.assertRegex(seen["about"]["empty"], "^Nothing is saved in Set up yet")
        self.assertRegex(seen["rules"]["empty"], '^You have no rules of your own yet. Press "Not for me"')
        self.assertTrue(seen["employers"]["empty"] and seen["log"]["empty"])
        self.nothing_written()

    def test_the_invented_memory_of_the_demo_is_filled_and_can_be_read(self):
        for who in demo_page.RULES:
            home = Path(tempfile.mkdtemp(dir=test_page.THROWAWAY.name))
            profile.save(profile.load(answers(who)), home / "profile.json")
            demo_page.fill(who, home)
            seen = server.Desk(home).notes()
            for page in ("rules", "employers", "log"):
                self.assertEqual((seen[page]["notes"], seen[page]["empty"]), ([], ""), (who, page))
            self.assertGreaterEqual(min(len(seen["employers"]["list"]), len(seen["log"]["lines"])), 2)

    def test_what_a_person_reads_has_no_dashes(self):
        self.save(answers("sam", employers=fake_boards.ALL))
        page, words = self.ask("read"), []
        for wrong, one in zip(ALL_WRONG, page["lists"][0]["jobs"] + page["over"]["jobs"]):
            got = self.ask("decide", job=one["key"], choice="no", mark=page["mark"])
            page, asked = got["page"], self.ask("why", job=one["key"], choice=wrong)
            words += [got, asked, self.ask("agree", job=one["key"], words=asked["words"] or "No trains", ruled=page["ruled"])]
            page = words[-1]["page"]
        words += [self.ask("memory"), self.ask("drop", rule=0, ruled=page["ruled"]), self.ask("restore"), self.ask("find", words="jobs"),
                  *(raw.decode() for name, raw in self.everything().items() if name.endswith(".md"))]
        for one in words:
            shown = json.dumps(one, ensure_ascii=False) if not isinstance(one, str) else re.sub(r"(?m)^- ", "", one)
            shown = re.sub(r'https?://[^\s"]+|"(?:key|mark|ruled|file|page|hint)": "[^"]*"', "", shown)
            self.assertNotRegex(shown, r"[\u2010-\u2015]| - |\.\.|\b1 (?:open jobs|days|places|postings)\b")


if __name__ == "__main__":
    unittest.main(verbosity=2)
