"""Checks what the desk makes of real job pages, for free and without going online. A small server on this computer plays the four
services, in the exact shape of the real ones, with invented employers. It needs Python and nothing else.

    python tests/test_boards.py
    python tests/test_boards.py Trouble      one group
"""
import datetime
import json
import os
import re
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
THROWAWAY = tempfile.TemporaryDirectory(prefix="jobdesk-boards-", ignore_cleanup_errors=True)
os.environ["JOBDESK_FOLDER"] = THROWAWAY.name

import fake_boards as fake  # noqa: E402
from desk import boards, day, pay, places, profile, shape  # noqa: E402

PAUSE = boards.PAUSE   # the real one. While the services are played it is 0
GOOD = {"greenhouse": "thornwick", "lever": "pellbrook", "lever-eu": "pellbrook", "ashby": "harrowmere", "workable": "quillmarsh"}


def person(*titles: str, country: str = "United Kingdom", city: str = "Manchester", **more) -> dict:
    """Somebody who takes any kind of job, so only the title and the place decide."""
    raw = {"work": {"titles": list(titles) or ["Brand Designer"]}, "place": {"country": country, "city": city},
           "kinds": {"goal": list(shape.KINDS)}, "reader": {"model": "none", "jobs_per_day": 10}}
    for part, new in more.items():
        raw[part] = {**raw.get(part, {}), **new} if isinstance(new, dict) else new
    return profile.load(raw)


class Asked(unittest.TestCase):
    """The four services are played by this computer."""

    def setUp(self):
        self.four = self.enterContext(fake.Services())
        self.reading = day.Reading(Path(tempfile.mkdtemp(dir=THROWAWAY.name)))

    def have(self, service: str, *jobs: dict) -> list[dict]:
        """What the desk makes of these jobs of one employer."""
        self.four.jobs[service][GOOD[service]] = list(jobs)
        return boards.read(boards.find(fake.PAGES[service] + GOOD[service]))["jobs"]

    def decide(self, me: dict, service: str, one: dict) -> dict:
        return shape.decide(me, self.have(service, one)[0])

    def today(self, me: dict, ask: bool = True) -> dict:
        if ask:
            self.reading.ask([boards.find(address) for address in me["employers"]])
        return self.reading.today(me)


class Addresses(unittest.TestCase):
    """From what a person pastes to an employer, without asking anybody."""

    def test_every_way_an_address_can_look(self):
        for typed, service, name, address in (
                ("https://boards.greenhouse.io/thornwick/jobs/12?gh_jid=12", "greenhouse", "thornwick", "boards.greenhouse.io/thornwick"),
                ("https://job-boards.greenhouse.io/thornwick", "greenhouse", "thornwick", "job-boards.greenhouse.io/thornwick"),
                ("https://boards.greenhouse.io/embed/job_app?for=thornwick&token=12", "greenhouse", "thornwick",
                 "boards.greenhouse.io/thornwick"),
                ("jobs.lever.co/pellbrook", "lever", "pellbrook", "jobs.lever.co/pellbrook"),
                ("  http://JOBS.lever.co/pellbrook/00c1/apply#x ", "lever", "pellbrook", "jobs.lever.co/pellbrook"),
                ("https://jobs.eu.lever.co/pellbrook/00c1", "lever-eu", "pellbrook", "jobs.eu.lever.co/pellbrook"),
                ("<https://jobs.ashbyhq.com/harrow.mere_2/00c2/application>", "ashby", "harrow.mere_2", "jobs.ashbyhq.com/harrow.mere_2"),
                ("https://jobs.ashbyhq.com/Harrowmere%20Studio", "ashby", "Harrowmere Studio", "jobs.ashbyhq.com/Harrowmere%20Studio"),
                ("https://apply.workable.com/quillmarsh/j/0A1B2C3D4E/", "workable", "quillmarsh", "apply.workable.com/quillmarsh")):
            with self.subTest(typed):
                self.assertEqual(boards.find(typed), (service, name, "https://" + address))
                self.assertEqual(boards.find("https://" + address).address, "https://" + address, "it stays the same when it is read again")

    def test_an_address_that_is_no_use_is_explained_in_one_sentence(self):
        for typed, words in (
                ("Thornwick Foods", 'and I got "Thornwick Foods"'), ("", "address of a job page"), ("http://[", "address of a job page"),
                ("https://careers.example.org/jobs", "I can't read careers.example.org"),
                ("https://careers.example.org/jobs?gh_jid=12", "a job on Greenhouse and does not hold its name"),
                ("https://apply.workable.com/j/0A1B2C3D4E", "open it in your browser"),
                ("https://jobs.lever.co/", "names no employer"), ("https://jobs.eu.lever.co/", "names no employer"), ("https://boards.greenhouse.io/embed/job_board", "names no employer"),
                ("https://uk.linkedin.com/jobs/view/1", "never reads LinkedIn"), ("indeed.com/cmp/x", "never reads Indeed"),
                ("https://job-boards.eu.greenhouse.io/thornwick", "European pages of Greenhouse")):
            with self.subTest(typed), self.assertRaises(boards.BadAddress) as caught:
                boards.find(typed)
            said = str(caught.exception)
            self.assertIn(words, said)
            self.assertRegex(said, r"^[A-Z\"][^\n]*\.$")
            self.assertNotRegex(said[:-1], r"[.?!] ", "more than one sentence")

    def test_no_address_can_lead_the_desk_somewhere_else(self):
        """Whatever is pasted, the question goes to one of the four, for a name made of letters and digits."""
        for typed in ("https://jobs.lever.co/..%2f..%2fadmin", "https://jobs.lever.co/../../admin", "https://jobs.lever.co/%2e%2e",
                      "https://jobs.lever.co@example.org/x", "https://jobs.lever.co.example.org/x", "https://example.org/jobs.lever.co/x",
                      "https://jobs.lever.co/a%3Fb%3Dc", "https://jobs.lever.co/a%23b", "https://jobs.lever.co/a%00b", "file:///etc/passwd",
                      "https://jobs.lever.co/a%0d%0aHost:%20example.org", "javascript:alert(1)", "https://127.0.0.1:5627/x",
                      "https://jobs.lever.co/\u0430\u0440\u0440", "https://boards.greenhouse.io/embed/job_board?for=../x"):
            with self.subTest(typed), self.assertRaises(boards.BadAddress):
                boards.find(typed)
        for address in boards.ASK.values():
            self.assertRegex(address, r"^https://(boards-api\.greenhouse\.io|api\.(?:eu\.)?lever\.co|api\.ashbyhq\.com|apply\.workable\.com)/")

    def test_the_file_holds_every_employer_once(self):
        follow = ["jobs.lever.co/pellbrook/00c1", "https://boards.greenhouse.io/thornwick", "https://job-boards.greenhouse.io/Thornwick",
                  "", "https://jobs.lever.co/pellbrook"]
        self.assertEqual(profile.load({"employers": follow})["employers"],
                         ["https://jobs.lever.co/pellbrook", "https://boards.greenhouse.io/thornwick"])
        self.assertEqual(profile.load({"employers": "jobs.lever.co/pellbrook"})["employers"], ["https://jobs.lever.co/pellbrook"])
        self.assertEqual(profile.load({})["employers"], [])


class Shapes(Asked):
    """Four services, four shapes, and one kind of job comes out."""

    def test_the_same_things_are_known_of_every_job(self):
        self.four.jobs["lever-eu"]["pellbrook"] = self.four.jobs["lever"]["pellbrook"][:2]
        want = {"greenhouse": ("Thornwick Foods", 17), "lever-eu": ("Pellbrook", 2),"lever": ("Pellbrook", 5), "ashby": ("Harrowmere", 4),
                "workable": ("Quillmarsh Hotels", 3)}
        for service, (name, count) in want.items():
            with self.subTest(service):
                got = boards.read(boards.find(fake.PAGES[service] + GOOD[service]))
                self.assertEqual((got["name"], len(got["jobs"]), got["unread"]), (name, count, 0))
                sent = self.four.jobs[service][GOOD[service]]
                for job, raw in zip(got["jobs"], sent):
                    self.assertEqual((job["employer"], job["title"]), (name, (raw.get("title") or raw["text"]).strip()))
                    self.assertRegex(job["url"], "^https://")
                    self.assertTrue(job["location"])
                    datetime.date.fromisoformat(job["posted"])

    def test_lever_in_europe_is_asked_at_its_own_address(self):
        """An employer there is another one than the one with the same name on Lever's other pages."""
        self.four.jobs["lever-eu"]["pellbrook"] = [fake.lever("Pflegekraft", "Hamburg", "DE", "onsite", "Pellbrook Hamburg looks after people.")]
        ones = [boards.find(address) for address in ("https://jobs.eu.lever.co/pellbrook", "https://jobs.lever.co/pellbrook")]
        self.assertEqual([[job["title"] for job in boards.read(one)["jobs"]][:1] for one in ones], [["Pflegekraft"], ["Staff Nurse"]])
        self.assertEqual([(service, name) for service, name, _ in self.four.asked], [("lever-eu", "pellbrook"), ("lever", "pellbrook")])
        self.assertEqual(({one.title for one in ones}, len({one.id for one in ones})), ({"Lever"}, 2))
        self.assertRegex(boards.ASK["lever-eu"], r"^http://127")
        self.assertEqual(self.decide(person("Pflegekraft", country="Germany", city="Hamburg"), "lever-eu", self.four.jobs["lever-eu"]["pellbrook"][0])["list"], "main")

    def test_the_day_is_the_day_it_was_posted_and_not_the_day_it_was_changed(self):
        for service, one in (("greenhouse", fake.greenhouse("Cook", "Leeds", days=400)), ("lever", fake.lever("Cook", "Leeds", "GB", "", days=400)),
                             ("ashby", fake.ashby("Cook", [("Leeds", "UK")], None, days=400)),
                             ("workable", fake.workable("Cook", "Leeds", "", "United Kingdom", "GB", False, days=400))):
            self.assertEqual(self.have(service, one)[0]["posted"], fake.day(400).isoformat(), service)
        for silent in ({"first_published": None}, {"first_published": "soon"}):
            self.assertEqual(self.have("greenhouse", fake.greenhouse("Cook", "Leeds", **silent))[0]["posted"], "")

    def test_what_the_service_says_about_the_country_is_believed(self):
        """Lever gives two letters, Ashby and Workable a name, and the words beside it can be anything."""
        me = person("Staff Nurse")
        for service, one, why in (
                ("lever", fake.lever("Staff Nurse", "Manchester - New Hampshire", "US", "onsite"), "It is in the United States"),
                ("lever", fake.lever("Staff Nurse", "Georgia - Atlanta", "US", "onsite"), "It is in the United States"),
                ("lever", fake.lever("Staff Nurse", "San Juan", "PR", "onsite"), "It is in the United States"),
                ("ashby", fake.ashby("Staff Nurse", [("Manchester", "USA")], "OnSite"), "It is in the United States"),
                ("workable", fake.workable("Staff Nurse", "Manchester", "", "Jamaica", "JM", False), "It is in Jamaica")):
            with self.subTest(why, service=service):
                self.assertEqual(self.decide(me, service, one)["why"], why)
        self.assertEqual(self.decide(me, "lever", fake.lever("Staff Nurse", "Manchester", "GB", "onsite"))["list"], "main")

    def test_a_hybrid_or_on_site_job_is_never_called_remote(self):
        """Ashby says "isRemote": true for hybrid too, and a text can talk about remote work all it wants."""
        text = "This role is fully remote within the United Kingdom. Work remotely in the summer."
        for service, one, way in (("ashby", fake.ashby("Staff Nurse", [("Manchester", "United Kingdom")], "Hybrid", text), "Hybrid"),
                                  ("ashby", fake.ashby("Staff Nurse", [("Manchester", "United Kingdom")], "OnSite", text), "On site"),
                                  ("lever", fake.lever("Staff Nurse", "Manchester", "GB", "hybrid", text), "Hybrid"),
                                  ("lever", fake.lever("Staff Nurse", "Manchester", "GB", "onsite", text), "On site"),
                                  ("greenhouse", fake.greenhouse("Staff Nurse", "Manchester, UK (Hybrid)", text), "Hybrid"),
                                  ("greenhouse", fake.greenhouse("Staff Nurse", "Hybrid remote, Manchester", text), "Hybrid")):
            with self.subTest(way, service=service):
                self.assertRegex(self.decide(person("Staff Nurse"), service, one)["place"], f"^{way} in Manchester")
                self.assertIn(way.lower(), self.decide(person("Staff Nurse", place={"ways": ["remote"]}), service, one)["why"])
        self.assertTrue(fake.ashby("Staff Nurse", [("Manchester", "UK")], "Hybrid")["isRemote"], "or this test proves nothing")
        self.assertEqual(self.decide(person("Nurse"), "ashby", fake.ashby("Nurse", [("Leeds", "UK")], "Remote"))["place"],
                         "Remote in the United Kingdom. The listing says Leeds")

    def test_workable_says_only_whether_it_is_remote(self):
        me = person("Nurse")
        for remote, place in ((True, "Remote in the United Kingdom. The listing says Manchester, England, United Kingdom"),
                              (False, "Manchester, England, United Kingdom")):
            v = self.decide(me, "workable", fake.workable("Nurse", "Manchester", "England", "United Kingdom", "GB", remote))
            self.assertEqual((v["list"], v["place"]), ("main", place))

    def test_pay_that_the_service_gives_in_its_own_fields(self):
        ranges = [("US Tier 1", "$90,000", "$120,000 USD"), ("US Tier 2", "$80,000", "$105,000 USD")]
        hourly = {"metadata": [{"id": 1, "name": "Pay Rate Type [WD]", "value": "Hourly", "value_type": "single_select"}]}
        for service, one, want in (
                ("greenhouse", fake.greenhouse("Cook", "Leeds", pay=[("Annual Base Salary Range", "$88,000", "$104,000 USD")]),
                 (88000, 104000, "USD", "year")),
                ("greenhouse", fake.greenhouse("Cook", "Leeds", pay=[("Arizona Pay Range", "$18.50", "$21 USD")], **hourly), (18.5, 21, "USD", "hour")),
                ("greenhouse", fake.greenhouse("Cook", "Leeds", pay=[("Pay Range", "$71,000", "$90,000 USD")]), (71000, 90000, "USD", None)),
                ("greenhouse", fake.greenhouse("Cook", "Leeds", pay=[("Remote Sweden", "512 925 kr", "683 900 kr SEK")]), (512925, 683900, "SEK", None)),
                ("greenhouse", fake.greenhouse("Cook", "Leeds", pay=ranges), (80000, 120000, "USD", None)),
                ("lever", fake.lever("Cook", "Leeds", "GB", "onsite", salaryRange={
                    "currency": "GBP", "interval": "per-year-salary", "min": 31000, "max": 36000}), (31000, 36000, "GBP", "year")),
                ("ashby", fake.ashby("Cook", [("Leeds", "UK")], None, pay=(9000, 9500, "USD", "1 MONTH")), (9000, 9500, "USD", "month")),
                ("ashby", fake.ashby("Cook", [("Leeds", "UK")], None, pay=(None, 9500, "USD", "1 MONTH")), (9500, 9500, "USD", "month"))):
            with self.subTest(want, service=service):
                got = pay.read(shape.skim(self.have(service, one)[0])["pay"]["quote"])
                self.assertEqual((got["low"], got["high"], got["currency"], got["per"]), want)
        v = self.decide(person("Cook", city="Leeds"), "greenhouse", fake.greenhouse("Cook", "Leeds", pay=ranges))
        self.assertIn("It gives 2 ranges of pay, so see which one is yours.", v["check"])
        self.assertNotIn("pay", shape.skim(self.have("lever", fake.lever("Cook", "Leeds", "GB", "onsite"))[0]), "no salary, no dollar sign")

    def test_the_pay_from_its_own_field_beats_a_sentence_in_the_text(self):
        text = "Last year our best people earned a total compensation of $400,000 per year."
        one = fake.ashby("Cook", [("Leeds", "UK")], None, text, pay=(40000, 48000, "GBP", "1 YEAR"))
        self.assertEqual(self.decide(person("Cook", city="Leeds"), "ashby", one)["pay"], "\u00a340,000 to \u00a348,000 a year")

    def test_the_kind_of_job_from_every_service(self):
        length = {"metadata": [{"id": 1, "name": "Employment Length", "value": "Full-time", "value_type": "single_select"}]}
        for service, one, kind in (
                ("greenhouse", fake.greenhouse("Cook", "Leeds", **length), "Full time"),
                ("lever", fake.lever("Cook", "Leeds", "GB", "onsite", kind="Fixed-Term"), "Contract work"),
                ("ashby", fake.ashby("Cook", [("Leeds", "UK")], None, employmentType="Intern"), "An internship"),
                ("workable", fake.workable("Cook", "Leeds", "", "United Kingdom", "GB", False, employment_type="Part-time"), "Part time")):
            self.assertEqual(self.decide(person("Cook", city="Leeds"), service, one)["kind"], kind, service)

    def test_jobs_that_are_not_on_the_page_are_left_out(self):
        got = self.have("ashby", fake.ashby("Secret", [("Leeds", "UK")], None, isListed=False), fake.ashby("Cook", [("Leeds", "UK")], None))
        self.assertEqual([job["title"] for job in got], ["Cook"])

    def test_the_employer_is_called_what_the_postings_call_it(self):
        for name, text, want in (("pellbrookcare", "Join Pellbrook Care today. PellBrook Care cares. At Pellbrook Care we care.", "Pellbrook Care"),
                                 ("pell-brook", "We never say who we are.", "Pell Brook"), ("pellbrook", "we are pellbrook, at pellbrook.example", "Pellbrook"),
                                 ("oak.and.ember", "", "Oak And Ember")):
            self.assertEqual(boards.written(name, [text]), want)

    def test_one_odd_job_does_not_lose_the_others(self):
        good = fake.greenhouse("Cook", "Leeds")
        odd = [None, 7, {}, {"title": ""}, {**good, "title": None}, {**good, "content": 5}, {**good, "location": "Leeds"}]
        self.four.jobs["greenhouse"]["thornwick"] = [good, *odd, {**good, "title": "Baker", "metadata": None, "first_published": 5}]
        got = boards.read(boards.find(fake.ALL[0]))
        self.assertEqual(([job["title"] for job in got["jobs"]], got["unread"]), (["Cook", "Baker"], len(odd)))
        page = self.today(person("Cook", employers=fake.ALL[:1]))
        self.assertIn(f"{len(odd)} jobs of Thornwick Foods could not be read, so look at its own page too: {fake.ALL[0]}", page["notes"])

    def test_the_words_of_a_posting_are_only_words(self):
        nasty = "Cook <img src=x onerror=alert(1)>\u202e\x07 \n\t & Baker"
        job = self.have("greenhouse", fake.greenhouse(nasty, "Leeds\u2066", absolute_url="javascript:alert(1)"))[0]
        self.assertEqual((job["title"], job["location"], job["url"]), ("Cook <img src=x onerror=alert(1)> & Baker", "Leeds", ""))
        self.assertEqual(len(self.have("greenhouse", fake.greenhouse("Cook " * 900, "Leeds"))[0]["title"]), 300)

    def test_only_an_address_that_starts_with_https_is_a_link(self):
        for address in ("http://example.org/x", "javascript:alert(1)", "data:text/html,x", "//example.org/x", "https://", "https:x", " https://example.org",
                        "https://jobs.lever.co@example.org/x", "https://example.org/a b", "https://example.org/\n", "", None, 5, "HTTPS//x"):
            self.assertEqual(boards.link(address), "", address)
        self.assertEqual(boards.link("https://careers.example.org/jobs?gh_jid=1"), "https://careers.example.org/jobs?gh_jid=1")


class Trouble(Asked):
    """One employer that does not answer stops nobody, and the page says which one and why."""

    def why(self, address: str) -> boards.NoAnswer:
        with self.assertRaises(boards.NoAnswer) as caught:
            boards.read(boards.find(address))
        return caught.exception

    def test_every_way_it_can_go_wrong_has_plain_words(self):
        for name, words in (("silent", "this computer could not reach Lever"), ("broken", "Lever could not answer (it said 503)"),
                            ("locked", "Lever refused to answer (it said 403)"),
                            ("paused", "Lever was asked too often and wants a pause, so try again later"),
                            ("garbled", "Lever sent something the desk can't read"), ("elsewhere", "Lever could not answer (it said 302)")):
            with self.subTest(name):
                problem = self.why("https://jobs.lever.co/" + name)
                self.assertEqual((str(problem), problem.wrong), (words, False))
        self.assertNotIn("thornwick", [name for _, name, _ in self.four.asked], "it does not follow a service somewhere else")

    def test_an_employer_without_jobs_is_not_a_wrong_address(self):
        for service in boards.ASK:
            self.four.jobs[service]["emptyhall"] = []
            self.assertEqual(boards.read(boards.find(fake.PAGES[service] + "emptyhall"))["jobs"], [])
            problem = self.why(fake.PAGES[service] + "nobody")
            self.assertEqual((str(problem), problem.wrong), (f'{boards.TITLES[service]} has no job page under the name "nobody"', True))

    def test_a_service_that_never_ends_is_cut_off(self):
        with mock.patch.object(boards, "LONGEST", 0.5):
            start = time.monotonic()
            self.assertEqual(str(self.why("https://jobs.lever.co/slow")), "Lever took too long")
            self.assertLess(time.monotonic() - start, 3)
        with mock.patch.object(boards, "LARGEST", 3_000_000):
            self.assertEqual(str(self.why("https://jobs.lever.co/endless")), "it sent more than the desk can take")

    def test_a_computer_that_is_not_online_is_said(self):
        for problem, words in ((OSError(11001, "getaddrinfo failed"), "this computer could not reach Lever"),
                               (boards.ssl.SSLCertVerificationError(1, "no issuer"), "Install Certificates")):
            with mock.patch.object(boards._ASKER, "open", side_effect=urllib.error.URLError(problem)):
                self.assertIn(words, str(self.why(fake.ALL[1])))

    def test_one_that_fails_does_not_stop_the_others(self):
        self.four.jobs["greenhouse"]["emptyhall"] = []
        bad = [f"https://jobs.lever.co/{name}" for name in ("silent", "broken", "garbled", "nobody")]
        page = self.today(person("Senior Accountant", country="Egypt", city="Cairo",
                                 employers=[*bad, "https://boards.greenhouse.io/emptyhall", *fake.ALL]))
        self.assertEqual([job["employer"] for job in page["lists"][0]["jobs"]], ["Quillmarsh Hotels"])
        self.assertEqual([one["words"] for one in page["employers"]], [
            "Did not answer", "Did not answer", "Did not answer", "Lever does not know this name", "No open jobs now", "17 open jobs", "5 open jobs",
            "4 open jobs", "3 open jobs"])
        self.assertEqual(page["notes"], [
            "Silent did not answer, because this computer could not reach Lever. None of its jobs are here.",
            "Broken did not answer, because Lever could not answer (it said 503). None of its jobs are here.",
            "Garbled did not answer, because Lever sent something the desk can't read. None of its jobs are here.",
            'Lever has no job page under the name "nobody". Its address in Set up is wrong, or the employer has moved: https://jobs.lever.co/nobody'])

    def test_a_surprise_in_the_desk_itself_stops_only_that_employer(self):
        with mock.patch.dict(boards.SHAPES, lever=lambda j: 1 / 0), mock.patch("sys.stderr"):
            page = self.today(person("Accountant", country="Egypt", employers=fake.ALL))
        self.assertIn("Pellbrook did not answer", page["notes"][0])
        self.assertEqual(page["employers"][3]["words"], "3 open jobs")

    def test_the_services_are_asked_side_by_side(self):
        self.four.wait = 0.4
        start = time.monotonic()
        self.today(person(employers=fake.ALL))
        self.assertLess(time.monotonic() - start, 1.4, "one after the other takes 1.6 seconds")

    def test_one_service_is_never_asked_twice_in_a_second(self):
        """The real pause, also between two parts of the desk that ask at the same moment. The other services don't wait for it."""
        self.assertEqual(PAUSE, 1, "Lever asks every program for this")
        self.four.jobs["lever"] |= {"alder": [], "birch": []}
        others = [threading.Thread(target=boards.read, args=[boards.find("https://jobs.lever.co/" + name)]) for name in ("alder", "birch")]
        with mock.patch.object(boards, "PAUSE", PAUSE), fake.watched() as seen:
            for other in others:
                other.start()
            self.reading.ask([boards.find(address) for address in fake.ALL])
            for other in others:
                other.join()
        lever = sorted(start for service, start, _ in seen if service == "lever")
        self.assertEqual(len(lever), 3)
        for one, after in zip(lever, lever[1:]):
            self.assertGreaterEqual(after - one, 0.99)   # the clock of this test starts a hair later than the one of the desk
        self.assertLess(max(start for service, start, _ in seen if service != "lever") - lever[0], 0.9)

    def test_the_next_question_waits_for_the_answer_before_it(self):
        self.four.wait = 0.2
        self.four.jobs["ashby"] |= {"alder": [], "birch": []}
        asking = [threading.Thread(target=boards.read, args=[boards.find("https://jobs.ashbyhq.com/" + name)]) for name in ("alder", "birch", "harrowmere")]
        with fake.watched() as seen:
            for one in asking:
                one.start()
            for one in asking:
                one.join()
        self.assertEqual(len(seen), 3)
        seen.sort(key=lambda one: one[1])
        for (_, _, ended), (_, start, _) in zip(seen, seen[1:]):
            self.assertGreaterEqual(start, ended)

    def test_two_readings_at_once_are_counted_together(self):
        self.four.wait = 0.2
        ones = [[boards.find(f"https://jobs.{service}/{name}") for name in ("nobody", "broken")] for service in ("lever.co", "ashbyhq.com")]
        readings, heard = [threading.Thread(target=self.reading.ask, args=[some]) for some in ones], []
        for reading in readings:
            reading.start()
            time.sleep(0.05)
        while any(reading.is_alive() for reading in readings):
            heard.append(self.reading.how_far())
            time.sleep(0.01)
        self.assertTrue({"0 of 4 are done.", "2 of 4 are done."} & set(heard), heard[:3])
        self.assertEqual((self.reading.how_far(), self.reading.rounds), ("", {}))

    def test_it_can_say_how_far_it_is(self):
        self.assertEqual(self.reading.how_far(), "")
        self.four.wait = 0.2
        some = [boards.find(address) for address in (*fake.ALL, "https://jobs.lever.co/broken", "https://jobs.lever.co/nobody")]
        asking, heard = threading.Thread(target=self.reading.ask, args=[some]), []
        asking.start()
        while asking.is_alive():
            heard.append(self.reading.how_far())
            time.sleep(0.01)
        asking.join()
        self.assertEqual([one for one in dict.fromkeys(heard) if one][0], "0 of 6 are done.")
        self.assertIn("5 of 6 are done.", heard, "also the ones that did not answer count")
        self.assertEqual(self.reading.how_far(), "")
        self.assertEqual(len(self.four.asked), 6)

    def test_the_question_holds_nothing_about_the_person_or_the_desk(self):
        self.today(person("Staff Nurse", city="Salford", name="Zebulon", pay={"lowest": 34567}, employers=fake.ALL))
        self.assertEqual(sorted((service, name) for service, name, _ in self.four.asked), sorted(one for one in GOOD.items() if one[0] != "lever-eu"), "each is asked once")
        for _, _, headers in self.four.asked:
            self.assertEqual(set(headers), {"Accept-Encoding", "Host", "User-Agent", "Accept", "Connection"})
            self.assertEqual(headers["User-Agent"], "job-page-reader/1.0")
            self.assertNotRegex(json.dumps(headers), "(?i)zebulon|salford|nurse|34567|desk")

    def test_a_program_that_does_not_say_what_it_is_gets_nothing(self):
        """Found with the real ones: Ashby and Workable refuse the name Python gives itself."""
        with mock.patch.object(boards, "HEADERS", {}):
            self.assertIn("refused to answer", str(self.why(fake.ALL[2])))
        self.assertEqual(len(boards.read(boards.find(fake.ALL[2]))["jobs"]), 4)

    def test_no_test_can_go_online(self):
        with self.assertRaises(AssertionError):
            fake.socket.create_connection(("api.lever.co", 443), timeout=1)


class Sorting(Asked):
    """What the real postings of December 2026 got wrong, each with an invented twin."""

    def place(self, me: dict, where: str, text: str = "") -> dict:
        return self.decide(me, "greenhouse", fake.greenhouse("Brand Designer", where, text))

    def test_a_job_in_a_country_nobody_asked_for_is_not_on_the_list(self):
        for where, named in (("Remote, Poland", "Poland"), ("Warszawa, Masovian Voivodeship, Poland", "Poland"),
                             ("Remote Ireland; Remote, Netherlands", "Ireland or the Netherlands"), ("Sydney, New South Wales", "Australia"),
                             ("Albuquerque, New Mexico", "the United States"), ("Seoul, Korea, Republic of", "South Korea"),
                             ("Tokyo, JP", "Japan"), ("Boston, New England", "the United States"),
                             ("Atlanta, Georgia, United States", "the United States"), ("Remote, Georgia", "the United States or Georgia"),
                             ("Home Based - Shenzhen, China", "China"), ("Remote US", "the United States"),
                             ("Port Moresby, Papua New Guinea", "Papua New Guinea")):
            with self.subTest(where):
                v = self.place(person(), where)
                self.assertEqual((v["list"], v["why"]), ("out", f"It is in {named}"))
        for where in ("Belfast, Northern Ireland", "Cardiff, Wales", "Remote, UK", "Remote (UK)", "Leeds or Remote, Ireland", "Poland; Salford, UK",
                      "Bratislava, Slovakia; Remote"):
            self.assertNotEqual(self.place(person(place={"distance": "200 miles"}), where)["list"], "out", where)

    def test_every_country_has_a_name_the_desk_knows(self):
        for code, name in places._WORLD["names"].items():
            self.assertEqual((places.country(code), places.country(name)), (name, name))
            found = places.find_place(f"Remote, {name}", listing=True)[0]
            self.assertIn(name, found)
            self.assertTrue(len(found) == 1 or name == "Georgia", (name, found))
        self.assertLessEqual(set(shape.COUNTRIES), set(places._WORLD["names"].values()))

    def test_what_nobody_says_stays_on_the_list_with_a_note(self):
        for where, note in (("Remote", "It does not say from which country you can work."),
                            ("Home based - EMEA", "It says EMEA and names no country, so see if you can work from the United Kingdom."),
                            ("Home based - Worldwide", "It says Worldwide and names no country"), ("United Kingdom", "It names no town, only the United Kingdom"),
                            ("", "It does not say where the job is."), ("Nether Thistleby, UK", "I don't know how far Nether Thistleby, UK is"),
                            ("Nether Thistleby", "I don't know how far Nether Thistleby is")):
            with self.subTest(where):
                v = self.place(person(), where)
                self.assertEqual((v["list"], v["unsure"]), ("main", True))
                self.assertIn(note, " ".join(v["check"]))

    def test_of_several_places_the_best_one_counts(self):
        where = "New York, NY \u2022 Washington, DC \u2022 United States"
        for me, place in ((person(country="United States", city="Washington DC"), "Washington, DC. Also listed: New York, NY and remote in the United States"),
                          (person(country="United States", city="Chicago"),
                           "Remote in the United States. Also listed: New York, NY and Washington, DC"),
                          (person(country="United States", city="Chicago", place={"ways": ["remote"]}),
                           "Remote in the United States. Also listed: New York, NY and Washington, DC")):
            v = self.place(me, where, fake.HYBRID)
            self.assertEqual((v["list"], v["place"], v["check"]), ("main", place, []))
        v = self.place(person(country="United States", city="Chicago", place={"ways": ["on site"]}), where, fake.HYBRID)
        self.assertRegex(v["why"], r"^New York is about \d+ miles from Chicago in a straight line$")
        v = self.decide(person("Publication Designer", country="United States", city="Washington DC"), "ashby",
                        fake.everything()["ashby"]["harrowmere"][0])
        self.assertEqual(v["place"], "Hybrid in Washington, D.C. Also listed: New York, NY")
        v = self.place(person(), "; ".join(f"Town {n}, UK" for n in range(1, 8)))
        self.assertEqual(v["place"], "Town 1, UK. Also listed: Town 2, UK, Town 3, UK, Town 4, UK and 3 more")

    def test_a_sentence_about_somebody_else_says_nothing_about_this_job(self):
        me = person(kinds={"goal": ["full time"], "for_now": []}, place={"ways": ["remote", "hybrid", "on site"]})
        for text in (fake.HOME, "Our fully remote team is spread across the world.", "You thrive in a fully remote environment.",
                     "An internship or a first job in design is enough experience.", "All part-time employees get the same benefits.",
                     "You must have the right to work part-time in Australia.", "We help with temporary housing.", "Set-up: temporary work from home.",
                     "2 years as a freelance designer.", "This is not a fully remote role.", "Work remotely in the office two days a week."):
            with self.subTest(text):
                v = self.place(me, "Manchester, UK", text)
                self.assertEqual((v["list"], v["place"], v["kind"]), ("main", "Manchester, UK", ""))
                self.assertIn("It does not say what kind of job it is.", v["check"])

    def test_a_sentence_about_this_job_is_believed(self):
        for text, place, kind in (("This is a full-time hybrid role.", "Hybrid in Manchester, UK", "Full time"),
                                  ("This position is fully remote within the UK.", "Remote in the United Kingdom. The listing says Manchester, UK", ""),
                                  ("It is a 12 month fixed term contract.", "Manchester, UK", "Contract work"),
                                  ("This is a paid internship.", "Manchester, UK", "An internship"), ("Part time, with benefits.", "Manchester, UK", "Part time")):
            v = self.place(person(), "Manchester, UK", text)
            self.assertEqual((v["place"], v["kind"]), (place, kind), text)

    def test_money_for_something_else_is_not_pay(self):
        me = person(pay={"show_unposted": False})
        for text in ("You'll get a laptop, a \u20ac250 home office setup budget and a pension at a good rate.", "We pay a bonus of \u00a35,000 when you start.",
                     "Good pay, and \u00a350 a month travel allowance.", "Fair pay and a \u00a31,000 yearly learning stipend.",
                     "The rate of growth after we raised a $20 million fund is high.", "We pay up to $200 per month wellness benefit."):
            with self.subTest(text):
                v = self.place(me, "Manchester, UK", text)
                self.assertEqual((v["list"], v["because"], v["pay"]), ("out", "pay", "No pay found"))
        for text, pay_said in (("Salary: \u00a340,000 a year plus a \u00a32,000 bonus.", "\u00a340,000 a year"),
                               ("The monthly rate is \u00a33,000 + a housing stipend.", "\u00a33,000 a month"),
                               ("Base salary \u00a350,000 - \u00a360,000 + bonus", "\u00a350,000 to \u00a360,000"),
                               ("Pay: \u00a312.60 per hour, and a \u00a3250 welcome bonus", "\u00a312.60 an hour")):
            self.assertEqual(self.place(me, "Manchester, UK", text)["pay"], pay_said, text)

    def twins(self) -> list:
        """The same job posted for five towns, and others that only look like it."""
        towns = ("Manchester, UK", "Leeds, UK", "Nether Thistleby, UK", "Dublin, Ireland", "Salford, UK")
        return [*[fake.greenhouse("Brand Designer" + " " * n, town, "This is a full time role.", n + 1) for n, town in enumerate(towns)],
                fake.greenhouse("Brand Designer", "Manchester, UK", "This is a part time role.", 9),
                fake.greenhouse("Brand Designer, Night", "Manchester, UK", "This is a full time role.", 9)]

    def test_one_job_posted_in_several_towns_takes_one_place(self):
        self.four.jobs["greenhouse"]["thornwick"] = self.twins()
        page = self.today(person(place={"distance": "10 miles"}, employers=fake.ALL[:1]))
        jobs = page["lists"][0]["jobs"]
        self.assertEqual([(job["title"], job["lines"][1], len(job["also"])) for job in jobs],
                         [("Brand Designer", "Full time.", 2), ("Brand Designer", "Part time.", 0), ("Brand Designer, Night", "Full time.", 0)])
        self.assertEqual([other["words"] for other in jobs[0]["also"]], ["Salford, UK, about 2 miles away in a straight line", "Nether Thistleby, UK"])
        links = {jobs[0]["url"], *(other["url"] for other in jobs[0]["also"])}
        self.assertEqual(len(links), 3, "each has its own link")
        self.assertEqual({row["why"] for group in page["out"] for row in group["jobs"]}, {"It is in Ireland.", "Leeds is about 36 miles from Manchester in a straight line."})

    def test_the_daily_number_counts_a_job_in_five_towns_once(self):
        self.four.jobs["greenhouse"]["thornwick"] = self.twins()
        page = self.today(person(reader={"jobs_per_day": 2}, place={"distance": "10 miles"}, employers=fake.ALL[:1]))
        self.assertEqual((len(page["lists"][0]["jobs"]), page["over"]["name"], len(page["over"]["jobs"])),
                         (2, "1 more fits, over the 2 a day you asked for", 1))

    def test_the_sure_ones_come_first_and_then_the_newest(self):
        self.four.jobs["greenhouse"]["thornwick"] = [
            fake.greenhouse(f"Brand Designer {n}", where, days=days) for n, (where, days) in enumerate((
                ("Nether Thistleby, UK", 0), ("Manchester, UK", 30), ("Remote", 1), ("Salford, UK", 2), ("Remote UK", 500)))]
        page = self.today(person(employers=fake.ALL[:1]))
        self.assertEqual([job["title"][-1] for job in page["lists"][0]["jobs"]], ["3", "1", "4", "0", "2"])


class Words(Asked):
    """The page called Today, in words."""

    def test_an_empty_list_says_why(self):
        accountant = {"country": "Egypt", "city": "Cairo"}
        self.assertRegex(self.today(person())["empty"], "^You follow no employers yet")
        self.assertRegex(self.reading.today(person(), saved=False)["empty"], "^Nothing is saved in Set up yet")
        me = person("Accountant", employers=fake.ALL, **accountant)
        self.assertEqual(self.today(me, ask=False)["empty"],
                         "Nothing is read yet. Press the button, and the desk asks your 4 employers for their open jobs.")
        self.assertEqual(self.reading.today(me)["notes"], [], "said once, and not once for every employer")
        nobody = person(employers=["https://jobs.lever.co/broken", "https://jobs.lever.co/silent"])
        self.assertEqual(self.today(nobody)["empty"], "None of your employers answered, so there is nothing to show.")
        self.four.jobs["lever"]["emptyhall"] = []
        self.assertEqual(self.today(person(employers=["https://jobs.lever.co/emptyhall"]))["empty"], "Your employers have no open jobs now.")
        self.assertEqual(self.today(person(employers=["https://jobs.lever.co/emptyhall", "https://jobs.lever.co/broken"]))["empty"],
                         "The employers that answered have no open jobs now.")
        self.assertRegex(self.today(person(employers=fake.ALL) | {"work": profile.load({})["work"]})["empty"], "^Add a job title in Set up")
        page = self.today(person("Astronaut", employers=fake.ALL))
        self.assertEqual(page["empty"], "None of the 29 open jobs fits your answers. Below you see why.")
        self.assertEqual([group["name"] for group in page["out"]], ["Not one of your titles: 29"])
        self.assertEqual(self.today(me)["empty"], "")

    def test_an_employer_that_was_added_since_is_pointed_out(self):
        self.today(person("Nurse", employers=fake.ALL[1:2]))
        page = self.today(person("Nurse", employers=fake.ALL[:2]), ask=False)
        self.assertEqual(page["notes"], ["Thornwick is not read yet, so press the button."])
        self.assertEqual([one["words"] for one in page["employers"]], ["Not read yet", "5 open jobs"])

    def test_nothing_is_lost_without_a_word(self):
        """Every job that came in is on the list, over the number a day, or ruled out with a reason."""
        for me in (person("Designer", country="United States", city="Washington DC", reader={"jobs_per_day": 2}, employers=fake.ALL),
                   person("Nurse", "Cook", employers=fake.ALL, pay={"lowest": 38000, "show_unposted": False}, kinds={"goal": ["full time"]})):
            page = self.today(me)
            jobs = [job for one in [*page["lists"], page["over"] or {"jobs": []}] for job in one["jobs"]]
            kept = sum(1 + len(job["also"]) for job in jobs)
            out = sum(int(group["name"].rpartition(": ")[2]) for group in page["out"])
            self.assertEqual(kept + out, 29)
            self.assertTrue(all(row["why"] or group["name"].startswith("Not one") for group in page["out"] for row in group["jobs"]))

    def test_it_says_that_nobody_has_read_them(self):
        for model, words in (("none", "before you decide."), ("claude", "You picked Claude with an API key in Set up, and it reads after you say yes to a number."),
                             ("local", "You picked a model on your own computer in Set up, and it reads after you say yes to a number."), ("codex", "You picked Codex in Set up, and it reads after you say yes to a number."),
                             ("code", "You picked Claude Code in Set up, and it reads after you say yes to a number.")):
            page = self.today(person("Nurse", reader={"model": model, "most_per_day": 5}, deal_breakers={"travel": "rule out"}, employers=fake.ALL[1:2]))
            self.assertRegex(page["nobody"], "^Nobody has read these jobs. The desk only looked at the title, the place, the kind of job and the pay")
            self.assertTrue(page["nobody"].endswith(words), page["nobody"])
            self.assertEqual(page["check"], ["Does it need regular nights away from home? If yes, skip it."])

    def test_a_job_on_the_list_has_what_a_person_wants_to_know(self):
        page = self.today(person("Staff Nurse", employers=fake.ALL, pay={"lowest": 34000}, reader={"jobs_per_day": 1}))
        job, posted = page["lists"][0]["jobs"][0], fake.day(1)
        self.assertEqual(job["lines"], ["On site in Manchester.", "Full time.", "\u00a336,000 to \u00a341,000 a year."])
        self.assertEqual((job["employer"], job["url"]), ("Pellbrook", self.four.jobs["lever"]["pellbrook"][0]["hostedUrl"]))
        self.assertEqual(job["posted"], f"Posted {posted.day} {day.MONTHS[posted.month - 1]} {posted.year}, yesterday.")
        low = self.today(person("Staff Nurse", employers=fake.ALL, pay={"lowest": 90000}), ask=False)["lists"][1]["jobs"][0]
        self.assertEqual((low["title"], low["why"]), ("Staff Nurse", "Here because it pays less than your lowest."))

    def test_how_old_a_posting_is_in_words(self):
        now = datetime.date(2026, 12, 23)
        for days, words in ((-3, "today"), (0, "today"), (1, "yesterday"), (2, "2 days ago"), (13, "13 days ago"), (14, "2 weeks ago"), (59, "8 weeks ago"),
                            (60, "2 months ago"), (364, "12 months ago"), (365, "more than a year ago"), (729, "more than a year ago"),
                            (730, "more than 2 years ago"), (3000, "more than 8 years ago")):
            self.assertEqual(day.ago(now - datetime.timedelta(days=days), now), words, days)
        old = person("Bookbinder", country="United States", city="New York", employers=fake.ALL[2:3])
        self.assertIn("more than 2 years ago", self.today(old)["lists"][0]["jobs"][0]["posted"], "nothing is hidden because of its age")

    def test_an_employer_that_answered_before_keeps_its_jobs_and_the_page_says_from_when(self):
        me = person("Nurse", employers=fake.ALL[1:2])
        first = self.today(me)
        with mock.patch.dict(boards.ASK, lever=boards.ASK["lever"].replace("{}", "broken")):
            page = self.today(me)
        self.assertEqual(page["lists"], first["lists"])
        self.assertRegex(page["notes"][0], r"^Pellbrook did not answer, because Lever could not answer \(it said 503\)\. Its 5 jobs here are from \d+ \w+ "
                                           r"\d{4} at \d\d:\d\d\.$")
        self.assertEqual(page["employers"][0]["words"], "Did not answer, 5 jobs from before")
        del self.four.jobs["lever"]["pellbrook"]   # and now the service says there is no such employer any more
        page = self.today(me)
        self.assertEqual((page["lists"], page["employers"][0]["words"]), ([], "Lever does not know this name"))

    def test_the_file_holds_no_text_of_a_posting(self):
        self.four.jobs["greenhouse"]["thornwick"] = [fake.greenhouse("Cook", "Leeds, UK", "Our secret sauce has eleven herbs. The salary is \u00a330,000 a year.")]
        following = [boards.find(address) for address in fake.ALL]
        self.reading.ask(following)
        self.assertEqual(self.reading.keep(following), "")
        words = self.reading.file.read_text(encoding="utf-8")
        self.assertIn("Cook", words)
        self.assertNotIn("eleven herbs", words)

    def test_a_job_without_a_safe_address_is_still_on_the_list(self):
        self.four.jobs["greenhouse"]["thornwick"] = [fake.greenhouse("Cook", "Manchester, UK", absolute_url="http://example.org/1")]
        job = self.today(person("Cook", employers=fake.ALL[:1]))["lists"][0]["jobs"][0]
        self.assertEqual((job["url"], job["check"][-1]), ("", "Its address does not start with https, so there is no link."))

    def test_what_a_person_reads_has_no_dashes_and_no_bad_plurals(self):
        said = [boards.__doc__, day.__doc__]
        for me in (person("Designer", country="United States", city="Washington DC", employers=[*fake.ALL, "https://jobs.lever.co/broken"], reader={"jobs_per_day": 1}),
                   person("Staff Nurse", employers=fake.ALL), person("Astronaut", employers=fake.ALL), person()):
            said.append(json.dumps(self.today(me), ensure_ascii=False))
        for words in said:
            self.assertNotRegex(re.sub(r"https://\S+", "", words), r"[\u2010-\u2015]| - |\b1 (?:open )?(?:jobs|employers)\b|\.\.")


if __name__ == "__main__":
    unittest.main(verbosity=2)
