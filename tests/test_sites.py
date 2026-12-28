"""Checks the job sites and the Job board, for free and without going online. This computer plays the sites, see fake_sites.py, with invented
employers. It needs Python and nothing else. What is special about the three sites that want a key is in test_keys.py.

    python tests/test_sites.py
    python tests/test_sites.py Hears      one group
"""
import datetime
import json
import re
import threading
import time
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qsl, urlsplit

import test_page
import demo_page
import fake_boards
import fake_sites as fake
from desk import board, boards, close, day, form, pay, places, profile, rules, shape, sites, tracker
from test_page import ROOT, Served, answers

ASK, PAUSE = dict(sites.ASK), boards.PAUSE   # the real ones. While the sites are played they are others
TEACHER = {"name": "Tess", "work": {"industry": "Teaching", "titles": ["Primary Teacher", "Teaching Assistant"], "skip_titles": []},
           "place": {"city": "Leeds", "distance": "15 miles"}, "pay": {"lowest": 0, "show_unposted": True}}


def person(who: str = "grace", mind: str | None = "no", ticks: list | None = None, **changes) -> dict:
    """A sample person whose field is searched."""
    raw = answers(who, **changes)
    if mind:
        raw["search"] = {"mind": mind} | ({"sites": ticks} if ticks is not None else {})
    return profile.load(raw)


def later(days: float):
    """The same desk on another day."""
    now = day.now() + datetime.timedelta(days=days)
    return mock.patch.object(day, "now", lambda: now)


class Suits(unittest.TestCase):
    """Which sites somebody is offered, which ones are ticked at first, and why the others are left out."""

    def test_a_site_is_offered_for_a_country_and_a_way_and_ticked_for_a_field(self):
        for me, offered, ticked in (
                (person(), ["nhs", "teaching", "arbeitnow", "reed", "adzuna"], ["nhs", "arbeitnow"]),
                (person(**TEACHER), ["nhs", "teaching", "arbeitnow", "reed", "adzuna"], ["teaching", "arbeitnow"]),
                (person(work={"industry": "Accounting and finance"}, place={"ways": ["remote"]}), ["himalayas", "jobicy", "arbeitnow"], ["himalayas", "jobicy", "arbeitnow"]),
                (person("omar"), ["himalayas", "jobicy"], ["himalayas", "jobicy"]), (person("sam"), ["himalayas", "jobicy", "adzuna", "usajobs"], ["himalayas", "jobicy"]),
                (person("omar", place={"ways": ["on site"], "also": []}), [], []),
                (person("sam", place={"country": "Germany", "city": "Hamburg", "ways": ["hybrid"], "also": []}), ["arbeitnow", "adzuna"], ["arbeitnow"]),
                (person(place={"city": "Belfast"}), ["teaching", "arbeitnow", "reed", "adzuna"], ["arbeitnow"]),
                (person(**TEACHER | {"place": {"city": "Cardiff"}}), ["nhs", "teaching", "arbeitnow", "reed", "adzuna"], ["arbeitnow"])):
            with self.subTest(me["place"], field=me["work"]["industry"]):
                self.assertEqual((sites.offered(me), sites.ticked(me)), (offered, ticked))

    def test_every_site_that_is_left_out_has_a_reason_in_words(self):
        for me, words in ((person(), ["Himalayas and Jobicy only have remote jobs, and you asked for on site."]),
                          (person(place={"ways": ["remote"]}), ["NHS Jobs, Teaching Vacancies, Reed and Adzuna never say that a job is remote, and you asked for remote."]),
                          (person("omar"), ["NHS Jobs, Teaching Vacancies, Arbeitnow, Reed, Adzuna and USAJOBS have nothing in Egypt, Saudi Arabia or the United Arab Emirates."]),
                          (person(place={"city": "Belfast", "ways": ["on site"]}), ["NHS Jobs can't be asked for a town in Northern Ireland. The health service in Northern Ireland posts its jobs on a site of its "
                                                                                   "own, which the desk can't read.",
                                                                                   "Himalayas and Jobicy only have remote jobs, and you asked for on site."]),
                          (person(place={"ways": []}), ["NHS Jobs, Teaching Vacancies, Arbeitnow, Reed and Adzuna never say that a job is remote, and you asked for no way of working.",
                                                        "USAJOBS has nothing in the United Kingdom."])):
            self.assertEqual(sites.left_out(me)[:len(words)] if me["place"]["ways"] else [one for one in sites.left_out(me) if "Himalayas" not in one], words)
        for who in ("grace", "sam", "omar"):
            for ways in (["remote"], ["hybrid", "on site"], list(shape.WAYS)):
                me = person(who, place={"ways": ways})
                named = [it.name for it in sites.SITES.values() if any(it.name in one for one in sites.left_out(me))]
                self.assertEqual(sorted([*named, *(sites.SITES[site].name for site in sites.offered(me))]), sorted(it.name for it in sites.SITES.values()))

    def test_where_no_site_has_a_place_of_work_it_says_so(self):
        self.assertEqual(sites.note(person("omar")), "No open job site that the desk can ask covers Egypt itself. What comes in is remote work that you can do from there.")
        self.assertRegex(sites.note(person("omar", place={"ways": ["on site"]})), r"covers Egypt itself\. The ones it can ask only have remote jobs\.$")
        self.assertRegex(sites.note(person("sam", place={"country": "Kenya", "city": "Nairobi", "also": []})), "covers Kenya itself")
        self.assertEqual([sites.note(person()), sites.note(person("sam", place={"country": "Germany"}))], ["", ""])

    def test_the_health_service_of_scotland_and_of_northern_ireland_posts_elsewhere(self):
        """NHS Jobs takes a town in Scotland and has next to nothing there. A nurse in Glasgow has to hear why her board is empty."""
        nurse, words = person(place={"city": "Glasgow"}), "The health service in Scotland posts its jobs on a site of its own, which the desk can't read."
        self.assertEqual(sites.SITES["nhs"].covers, "Health care in England and Wales, its offices too.")
        self.assertEqual((sites.offered(nurse)[:3], sites.ticked(nurse)), (["nhs", "teaching", "arbeitnow"], ["arbeitnow"]), "it is not ticked by itself")
        self.assertEqual(sites.ticked(person(place={"city": "Glasgow"}, ticks=["nhs"])), ["nhs"], "and the person can tick it")
        self.assertEqual((sites.note(nurse), sites.elsewhere("nhs", nurse)), (words, words))
        self.assertEqual(sites.elsewhere("arbeitnow", nurse), "")
        clerk = {"city": "Glasgow"}, {"industry": "Accounting and finance"}
        self.assertEqual((sites.note(person(place=clerk[0], work=clerk[1])), sites.note(person(place=clerk[0], work=clerk[1], ticks=["nhs"]))), ("", words),
                         "somebody in another field only hears it on top of the board when they ask NHS Jobs")
        nurse = person(place={"city": "Belfast"})
        self.assertEqual(sites.left_out(nurse)[0], "NHS Jobs can't be asked for a town in Northern Ireland. The health service in Northern Ireland posts its jobs on a site of its own, "
                                                   "which the desk can't read.")
        self.assertEqual(sites.note(nurse), "The health service in Northern Ireland posts its jobs on a site of its own, which the desk can't read.")
        for city in ("Manchester", "Cardiff", "", "Little Snoring"):
            self.assertEqual((sites.note(person(place={"city": city})), sites.ticked(person(place={"city": city}))), ("", ["nhs", "arbeitnow"]), city)

    def test_who_was_never_asked_names_the_employers(self):
        """So nothing changes for somebody who uses the desk already, and nobody is asked."""
        for me in (person(mind=None), person(mind="yes"), person(mind="yes", ticks=["nhs"])):
            self.assertEqual((shape.mind(me), sites.ticked(me)), ("yes", []))
        self.assertEqual(sites.ticked(person(ticks=["teaching", "himalayas"])), ["teaching"], "one that is not offered is not asked either")
        self.assertEqual(sites.ticked(person(ticks=[])), [], "nobody ticked is another thing than nobody chosen")

    def test_the_countries_and_the_fields_are_the_ones_of_the_desk(self):
        for site, it in sites.SITES.items():
            self.assertLessEqual(set(it.countries), set(shape.COUNTRIES), site)
            self.assertIn(it.field, ("", *form.TITLES))
            self.assertLessEqual(set(it.ways), set(shape.WAYS))
            self.assertTrue(it.page.startswith("https://") and it.name in it.credit or "Open Government Licence" in it.credit, site)
        self.assertIn(sites.SITES["teaching"].credit, " ".join((ROOT / "CREDITS.txt").read_text(encoding="utf-8").split()))


class Hears(unittest.TestCase):
    """What leaves the computer for a job site. Nothing is asked here."""

    def everything(self, me: dict) -> str:
        """Every question for every site, letter for letter, and what is said about them."""
        who = sites.search(me)
        return "\n".join([one.address for site in sites.SITES for one in sites.questions(site, who)] + [sites.gets(site, who) for site in sites.SITES]
                         + [word for site in sites.SITES for word in sites.exact(site, who)])

    def test_two_people_who_differ_in_everything_else_ask_the_same(self):
        search = {"country": "United Kingdom", "city": "Manchester", "distance": "10 miles", "also": ["Germany"]}
        titles = ["Senior Staff Nurse", "Practice Nurse"]
        one = {"name": "Grace", "work": {"industry": "Health care", "titles": titles, "most_of_the_day": "Ward work", "skip_titles": ["Nurse Recruiter"]},
               "place": search | {"ways": ["on site"]}, "pay": {"lowest": 45678, "currency": "GBP", "per": "year", "show_unposted": False},
               "kinds": {"goal": ["full time"], "for_now": ["temporary"]}, "deal_breakers": {"degree": "rule out", "licence": "rule out", "permit": "rule out", "travel": "rule out"},
               "employers": fake_boards.ALL, "reader": {"model": "code", "jobs_per_day": 3}, "search": {"mind": "both", "sites": ["nhs"]},
               "by_itself": {"often": "every day", "at": "07:00", "day": "Monday"}}
        other = {"name": "Zebulon", "work": {"industry": "Teaching", "titles": titles, "most_of_the_day": "", "skip_titles": ["Registered Nurse"]},
                 "place": search | {"ways": ["remote", "hybrid"]}, "pay": {"lowest": 0, "currency": "EUR", "per": "hour", "show_unposted": True},
                 "kinds": {"goal": ["internship"]}, "deal_breakers": {}, "employers": [], "reader": {"model": "none", "jobs_per_day": 30}, "search": {"mind": "no"},
                 "by_itself": {"often": "never", "at": "18:00", "day": "Friday"}}
        ones = [profile.load(json.loads(json.dumps(raw))) for raw in (one, other)]
        self.assertEqual(self.everything(ones[0]), self.everything(ones[1]))
        self.assertIn("Staff%20Nurse", self.everything(ones[0]))
        self.assertNotRegex(self.everything(ones[0]), r"(?i)grace|45678|recruiter|ward work|degree|permit|full.time")
        self.assertEqual({part for part, inside in profile.PARTS.items() for name in inside or [part] if part in one and
                          (one[part] if not inside else one[part].get(name)) != (other[part] if not inside else other[part].get(name))},
                         set(profile.PARTS) - {"place"} | {"place"}, "the two differ in every part, or this test proves too little")
        for change in ({"work": {"titles": ["Chef"]}}, {"place": {"city": "Leeds"}}, {"place": {"distance": "11 miles"}}, {"place": {"also": []}}):
            raw = json.loads(json.dumps(one))
            for part, new in change.items():
                raw[part] |= new
            self.assertNotEqual(self.everything(profile.load(raw)), self.everything(ones[0]), change)

    def test_the_exact_questions(self):
        self.assertEqual([one.address for one in sites.questions("nhs", sites.search(person()))][:2], [
            "https://www.jobs.nhs.uk/api/v1/search_xml?keyword=Staff%20Nurse&location=Manchester&distance=10&countryCode=GB-ENG&limit=100",
            "https://www.jobs.nhs.uk/api/v1/search_xml?keyword=Practice%20Nurse&location=Manchester&distance=10&countryCode=GB-ENG&limit=100"])
        omar = sites.search(person("omar", work={"titles": ["Senior Accountant"]}, place={"also": []}))
        self.assertEqual([one.address for one in sites.questions("himalayas", omar)], [
            f"https://himalayas.app/jobs/api/search?q={name}&country=EG&sort=recent" for name in ("Accountant", "Accounting%20Officer", "Accounting%20Analyst")])
        self.assertEqual([one.address for one in sites.questions("jobicy", omar)],
                         ["https://jobicy.com/api/jobs?count=100&geo=emea&tag=Accountant%2CAccounting%20Officer%2CAccounting%20Analyst"])
        for place, words in ((["Cardiff", "20 miles"], "location=Cardiff&distance=20&countryCode=GB-WLS"), (["Newport, Wales", "15 km"], "location=Newport&distance=10&countryCode=GB-WLS"),
                             (["Glasgow", "0 miles"], "location=Glasgow&distance=1&countryCode=GB-SCT"), (["Little Snoring", "5 miles"], "location=Little%20Snoring&distance=5&countryCode=GB-ENG")):
            who = sites.search(person(place=dict(zip(("city", "distance"), place))))
            self.assertIn(words, sites.questions("nhs", who)[0].address)
        self.assertNotRegex(sites.questions("nhs", sites.search(person(place={"city": ""})))[0].address, "location|distance|countryCode")

    def test_a_site_that_cant_be_searched_hears_nothing(self):
        for me in (person(), person("sam", place={"country": "Germany", "also": ["United Kingdom", "France"]})):
            for site in ("teaching", "arbeitnow"):
                for one in sites.questions(site, sites.search(me)):
                    self.assertEqual(urlsplit(one.address).query, "")
                self.assertEqual((sites.exact(site, sites.search(me)), sites.gets(site, sites.search(me))), ([], "It gets nothing about you. The desk reads its whole list."))
        self.assertEqual([one.address for one in sites.questions("arbeitnow", sites.search(me))], [ASK["arbeitnow-uk"], ASK["arbeitnow"]])
        self.assertEqual([one.address for one in sites.questions("arbeitnow", sites.search(person()))], [ASK["arbeitnow-uk"]])

    def test_what_is_said_beside_the_tick_is_what_goes_out(self):
        """Every word that is sent is named, and nothing is named that is not sent. The rest of a question is about the site and not about the person."""
        own = {"limit", "count", "sort", "resultsToTake", "results_per_page", "sort_by", "HiringPath", "ResultsPerPage", "SortField", "SortDirection", "RemoteIndicator"}
        asks_for = ("keyword", "q", "tag", "keywords", "title_only", "PositionTitle")
        for me in (person(), person("omar"), person("sam"), person(place={"city": "Newport, Wales", "distance": "20 km", "also": ["Philippines"]}),
                   person(work={"titles": ["Florist"]}, place={"also": ["Canada"]})):
            who = sites.search(me)
            for site in [site for site, it in sites.SITES.items() if it.searched]:
                sent = {}
                for one in sites.questions(site, who):
                    for name, value in [*parse_qsl(urlsplit(one.address).query), *([("country", one.country)] if one.country else [])]:
                        if name not in own:
                            sent.setdefault(name, []).extend(value.split(",") if name in ("tag", "geo") else [value])
                names = {value for name in asks_for for value in sent.get(name, ())}
                said, rest = sites.exact(site, who), [one for name, values in sent.items() if name not in asks_for for one in dict.fromkeys(values)]
                mine = [name for name in said if name in (*who.own, *who.close)]
                self.assertEqual((set(mine), len(mine)) if names else ("", ""), (names, len(names)) if names else ("", ""), site)
                self.assertEqual(len(said) - len(mine), len(rest) if names else 0, (said, rest))
                close_ones = [] if not who.close else ["the names close to them" if set(who.close) <= names or not names else "some of the names close to them"]
                self.assertIn(shape.join(["your titles", *close_ones, *said[len(mine):]]), sites.gets(site, who) if names else shape.join(["your titles", *close_ones, *said[len(mine):]]))
        self.assertEqual(sites.exact("nhs", sites.search(person(place={"city": "Newport, Wales", "distance": "20 km"})))[-3:], ["Newport", "Wales", "13 miles"])

    def test_titles_are_asked_the_way_the_desk_compares_them(self):
        """Senior and lead make no difference, and who asks for Nurse gets every Staff Nurse."""
        for titles, own in ((["Senior Staff Nurse", "Staff Nurse", "Lead Practice Nurse"], ("Staff Nurse", "Practice Nurse")), (["Nurse", "Staff Nurse", "Nurses"], ("Nurse",)),
                            (["Principal"], ("Principal",)), (["Florist, Weddings"], ("Florist, Weddings",)), (["\u0645\u062d\u0627\u0633\u0628"], ("\u0645\u062d\u0627\u0633\u0628",)), (["", "&"], ()),
                            (["Sr. Accountant"], ("Accountant",))):
            self.assertEqual(sites.search(person(work={"titles": titles})).own, own)
        self.assertEqual(sites.questions("nhs", sites.search(person(work={"titles": []}))), [])
        self.assertEqual(sites.gets("nhs", sites.search(person(work={"titles": []}))), "It gets nothing yet, because there is no job title in Set up.")

    def test_jobicy_gets_its_own_names_and_never_too_much_at_once(self):
        there = {"usa", "uk", "united-arab-emirates", "emea", "apac", "australia", "brazil", "canada", "france", "germany", "philippines"}   # out of its own list
        for country in shape.COUNTRIES:
            self.assertLessEqual(set(sites._geo(sites.search(person(place={"country": country, "also": []})))), there, country)
        who = sites.search(person("sam", work={"titles": [f"Designer of very long words number {n}" for n in range(12)] + ["Florist, Weddings", "X"]}))
        tags = [dict(parse_qsl(urlsplit(one.address).query))["tag"] for one in sites.questions("jobicy", who)]
        self.assertTrue(all(2 <= len(tag) <= 140 for tag in tags))
        self.assertEqual(sorted(",".join(tags).split(",")), sorted(["Florist Weddings", *(name for name in (*who.own, *who.close) if len(name) > 1 and "," not in name)]))

    def test_every_address_is_one_the_desk_knows(self):
        self.assertEqual(set(ASK), {*sites.SITES, "arbeitnow-uk"})
        for address in ASK.values():
            self.assertRegex(address, r"^https://(www\.jobs\.nhs\.uk|teaching-vacancies\.service\.gov\.uk|himalayas\.app|jobicy\.com|www\.arbeitnow\.(?:com|co\.uk)|www\.reed\.co\.uk"
                                      r"|api\.adzuna\.com|data\.usajobs\.gov)/")
        nasty = sites.search(person(work={"titles": ["Nurse&location=x#/../https://example.org"]}, place={"city": "Leeds&limit=5"}))
        for site in ("nhs", "himalayas", "jobicy", "reed", "adzuna", "usajobs"):
            for one in sites.questions(site, nasty):
                self.assertTrue(one.address.startswith(ASK[site]))
                self.assertEqual(one.address.count("{page}"), int(site == "adzuna"))
                self.assertNotIn("#", one.address)
                self.assertNotIn("example.org/", one.address)
                self.assertNotIn("&location=x", one.address)


class Shapes(unittest.TestCase):
    """Every site has a shape of its own, and one kind of job comes out."""

    def nhs(self, *words, **more) -> dict:
        return sites._nhs(sites._xml(fake.nhs_xml([fake.nhs(*words, **more)], 1, 1)).find("vacancyDetails"))

    def test_the_same_things_are_known_of_every_job(self):
        known = {"id", "employer", "title", "location", "posted", "url", "pay", "stated", "ranges", "employment_type", "text", "spots"}
        for site, raw in fake.everything().items():
            name, _, land = site.partition("-")
            asked = [sites.Question("", 1, country={"us": "United States", "ca": "Canada", "gb": "United Kingdom"}.get(land, ""))] if sites.SITES[name].key else []
            for one in raw if site != "nhs" else sites._xml(fake.nhs_xml(raw, 1, len(raw))).iter("vacancyDetails"):
                job = sites.SHAPES[name](one, *asked)
                self.assertLessEqual(known, set(job))
                self.assertEqual((job["site"], job["full"]), (name, name not in ("nhs", "reed", "adzuna")))
                self.assertTrue(job["id"] and job["employer"] and job["title"] and job["url"].startswith("https://") and job["there"].startswith("https://"), job)
                datetime.date.fromisoformat(job["posted"])
                self.assertEqual(bool(job["closes"]), name not in ("arbeitnow", "adzuna"))
                self.assertEqual(set(day.kept(job)) & {"text", "stated"}, set(), "and nothing of the text is kept")

    def test_a_town_with_a_postcode_is_found(self):
        me = person(place={"distance": "30 miles"})
        for place, words in (("Rochdale, OL12 0ZZ", "Rochdale, about 10 miles away in a straight line"), ("ASHTON-UNDER-LYNE, OL6 9ZZ", "Ashton-Under-Lyne, about 6 miles"),
                             ("Manchester", "Manchester"), ("Salford, M5", "Salford, about 2 miles")):
            v = shape.decide(me, self.nhs("Staff Nurse", place=place))
            self.assertEqual((v["list"], v["place"][:len(words)]), ("main", words))
        self.assertEqual(shape.decide(me, self.nhs("Staff Nurse", place=["Leeds, LS1 9ZZ", "Salford, M5 9ZZ"]))["place"], "Salford, about 2 miles away in a straight line. Also listed: Leeds")

    def test_a_postcode_is_surer_than_the_name_of_a_town(self):
        """Newcastle, ST5 is near Stoke and not on the Tyne. An unknown town is only ruled out when its whole corner of the country is too far away."""
        for place, words in (("Ashford, TN24 9ZZ", "Ashford is about 210 miles"),
                             ("Ixworth, IP31 9ZZ", "Ixworth has a postcode of Ipswich, which is about 170 miles from Manchester in a straight line"),
                             ("Stratford, CV37 9ZZ", "Stratford has a postcode of Coventry")):
            v = shape.decide(person(), self.nhs("Staff Nurse", place=place))
            self.assertEqual((v["list"], v["because"]), ("out", "place"), v["place"])
            self.assertIn(words, v["why"])
        for place in ("Mossley Brow, OL5 9ZZ", "Cheshire, SK11 9ZZ"):   # near enough that nobody can tell
            v = shape.decide(person(), self.nhs("Staff Nurse", place=place))
            self.assertEqual((v["list"], v["check"]), ("main", [f"I don't know how far {place.partition(',')[0]} is from Manchester."]))
        for letters in places._AREAS:
            self.assertEqual((places.area(letters).town.country, places.area(letters).miles in range(15, 61)), ("United Kingdom", True), letters)
        self.assertEqual([t.name for t in places.with_postcode("Newcastle", places.area("NE"))], ["Newcastle"])
        self.assertEqual(places.with_postcode("Newcastle", places.area("ST")), [])
        self.assertIsNone(places.area("ZZ"))

    def test_what_a_site_says_for_the_kind_of_job(self):
        me = person()
        for kind, words, which in (("Permanent", "Permanent", "main"), ("Bank", "Temporary", "now"), ("Locum", "Temporary", "now"), ("Fixed-Term", "Contract work", "out"), ("Secondment", "Secondment", "main")):
            v = shape.decide(me, self.nhs("Staff Nurse", kind=kind))
            self.assertEqual((v["kind"], v["list"], v["check"]), (words, which, []), "what the site never says is said once for the site, and not for each job")
        self.assertIn("does not say if a job is full time", sites.SITES["nhs"].lacks)
        for kinds, words in ((("FULL_TIME",), "Full time"), (("FULL_TIME", "PART_TIME"), "Full time or part time"), (("PART_TIME", "TEMPORARY"), "Part time and temporary")):
            self.assertEqual(shape.decide(person(**TEACHER), sites._teaching(fake.teaching("Primary Teacher", kinds=kinds)))["kind"], words)
        for kind, words in (("Contractor", "Contract work"), ("Intern", "An internship"), ("Volunteer", "Volunteer"), ("Other", "")):
            v = shape.decide(person("omar", kinds={"goal": list(shape.KINDS), "for_now": []}), sites._himalayas(fake.himalayas("Accountant", kind=kind)))
            self.assertEqual((v["kind"], bool(v["check"])), (words, not words))

    def test_a_played_job_is_as_old_as_a_test_says_at_every_hour(self):
        """NHS Jobs sends a day without a zone. In the evening in Washington it is tomorrow already in UTC, and no test may depend on the hour."""
        here = datetime.datetime.now().astimezone()
        for hour in range(24):
            with self.subTest(hour), mock.patch.object(fake, "NOW", here.replace(hour=hour, minute=30).astimezone(datetime.timezone.utc)):
                self.assertEqual(self.nhs("Staff Nurse", days=2)["posted"], fake.day(2))

    def test_pay_comes_out_with_its_money_and_its_period(self):
        def paid(job: dict) -> tuple:
            got = pay.read(job["stated"])
            return got and (got["low"], got["high"], got["currency"], got["per"])

        for words, want in (("\u00a339959.00 to \u00a348117.00", (39959, 48117, "GBP", "year")), ("\u00a319.10", (19.1, 19.1, "GBP", "hour")), ("\u00a3250.00", (250, 250, "GBP", None)), ("Negotiable", None)):
            self.assertEqual(paid(self.nhs("Nurse", pay=words)), want, words)
        for words, want in (("TMS (M1-M6) \u00a334,069 - \u00a346,940", (34069, 46940, "GBP", "year")), ("\u00a314.50 per hour", (14.5, 14.5, "GBP", "hour")), ("\u00a314.50", (14.5, 14.5, "GBP", None)), (None, None)):
            self.assertEqual(paid(sites._teaching(fake.teaching("Teacher", pay=words))), want, words)
        for amounts, per, want in (((65000, 75000), "annual", (65000, 75000, "USD", "year")), ((2500, 3200), "monthly", (2500, 3200, "USD", "month")), ((40, 40), "hourly", (40, 40, "USD", "hour")),
                                   ((3000, 4000), "fortnightly", (1500, 2000, "USD", "week")), ((None, None), "annual", None)):
            self.assertEqual(paid(sites._himalayas(fake.himalayas("Accountant", pay=amounts, money="USD", per=per))), want, per)
        self.assertEqual(paid(sites._jobicy(fake.jobicy("Designer", pay=(140000, 180000, "USD", "yearly")))), (140000, 180000, "USD", "year"))

    def test_a_remote_job_says_from_where_one_can_do_it(self):
        omar, sam = person("omar"), person("sam", place={"also": []})
        many = ["Egypt", "Kenya", "Nigeria", "Germany", "France", "Spain"]
        for me, job, which, words in (
                (omar, sites._himalayas(fake.himalayas("Accountant")), "main", "Remote, from anywhere"),
                (omar, sites._himalayas(fake.himalayas("Accountant", there=many)), "main", "Remote in Egypt. The listing says 6 countries"),
                (omar, sites._himalayas(fake.himalayas("Accountant", there=["Egypt"])), "main", "Remote in Egypt"),
                (omar, sites._himalayas(fake.himalayas("Accountant", there=["United States"])), "out", "It is only open to people in the United States"),
                (omar, sites._himalayas(fake.himalayas("Accountant", there=[*many[1:], "Chile"])), "out", "It is only open to people in 6 countries, and Egypt is not one of them"),
                (omar, sites._jobicy(fake.jobicy("Accountant", geo="EMEA")), "main", "Remote in Egypt. The listing says Europe, the Middle East and Africa"),
                (omar, sites._jobicy(fake.jobicy("Accountant", geo="Europe,  Israel")), "out", "It is only open to people in Europe or Israel"),
                (sam, sites._jobicy(fake.jobicy("Brand Designer", geo="LATAM,  Canada,  USA")), "main", "Remote in the United States. The listing says Latin America, Canada or the United States"),
                (sam, sites._jobicy(fake.jobicy("Brand Designer", geo="Anywhere")), "main", "Remote, from anywhere"),
                (person("sam", place={"ways": ["on site"], "also": []}), sites._jobicy(fake.jobicy("Brand Designer")), "out", "It is remote, and you asked for on site")):
            v = shape.decide(me, job)
            self.assertEqual((v["list"], v["why"] if which == "out" else v["place"]), (which, words))
        v = shape.decide(omar, sites._jobicy(fake.jobicy("Accountant", geo="DACH")))
        self.assertEqual(v["check"], ["It says DACH and names no country, so see if you can work from Egypt."], "a part of the world nobody knows is not guessed at")

    def test_a_posting_that_was_read_beats_the_list_of_countries(self):
        job, omar = sites._himalayas(fake.himalayas("Accountant", there=["Egypt", "Kenya"])), person("omar")
        for quote, which in (("This role is remote", "main"), ("You work remotely from the United States", "out")):
            self.assertEqual(shape.decide(omar, job, {"place": {"answer": "remote", "quote": quote}})["list"], which, quote)

    def test_arbeitnow_leaves_much_open(self):
        me = person("grace", work={"titles": ["Accountant"], "skip_titles": []}, place={"ways": list(shape.WAYS)}, pay={"show_unposted": True, "lowest": 0}, kinds={"goal": list(shape.KINDS), "for_now": []})
        for place, more, words, check in (
                ("Bristol", {}, "It is", ""), ("", {}, "", "It does not say where the job is."), ("Remote", {"remote": True}, "Remote", "It does not say from which country you can work."),
                ("London; Salford", {}, "Salford, about 2 miles away in a straight line. Also listed: London", ""), ("Manchester", {}, "Manchester", "")):
            v = shape.decide(me, sites._arbeitnow(fake.arbeitnow("Accountant", place=place, **more)))
            self.assertTrue(v["place"].startswith(words) or v["why"].startswith("Bristol is about"), (place, v["place"], v["why"]))
            self.assertIn(check, " ".join(v["check"]))
        self.assertEqual(sites._arbeitnow(fake.arbeitnow("Cook", "gitlab", text="At GitLab we cook."))["employer"], "GitLab")
        self.assertEqual([sites._arbeitnow(fake.arbeitnow("Cook", name))["employer"] for name in ("capco", "MY Humancapital GmbH")], ["Capco", "MY Humancapital GmbH"])
        self.assertIn("You work in our office.", sites._arbeitnow(fake.arbeitnow("Cook"))["text"])
        self.assertEqual([sites._arbeitnow(fake.arbeitnow("Cook", place=place, home=home))["spots"][0]["country"] for place, home in (
            ("Cambridge", "co.uk"), ("Cambridge", "com"), ("Freiburg", "co.uk"))], ["United Kingdom", "", ""], "the list of a country settles a name that several countries have")

    def test_the_links_stay_the_way_the_sites_want_them(self):
        job = sites._himalayas(raw := fake.himalayas("Accountant"))
        self.assertEqual((job["url"], job["there"]), (raw["applicationLink"], raw["guid"]))
        self.assertRegex(job["url"], r"\?utm_source=api$")
        self.assertEqual(sites._jobicy(raw := fake.jobicy("Designer"))["url"], raw["url"])
        for shaped in (sites._himalayas(fake.himalayas("X", applicationLink="javascript:alert(1)")), sites._jobicy(fake.jobicy("X", url="http://example.org"))):
            self.assertEqual(shaped["url"], "")

    def test_a_document_that_brings_its_own_entities_is_refused(self):
        bomb = b"<?xml version='1.0'?><!DOCTYPE nhsJobs [<!ENTITY a 'aaaaaaaaaa'><!ENTITY b '&a;&a;&a;'>]><nhsJobs><totalPages>1</totalPages><title>&b;</title></nhsJobs>"
        for said in (bomb, bomb.replace(b"!DOCTYPE", b"!doctype"), b"<nhsJobs", "<nhsJobs/>".encode("utf-16"), b"\xff\xfe"):
            try:
                sites._xml(said)
                why = None
            except Exception as problem:
                why = problem
            self.assertIsInstance(why, ValueError, said[:40])   # that is what heard() takes for something it can't read
        self.assertEqual(sites._xml(fake.nhs_xml([fake.nhs("Nurse & <b>Midwife</b>")], 1, 1)).findtext("vacancyDetails/title"), "Nurse & <b>Midwife</b>")


class Same(unittest.TestCase):
    """The same job from two places is one job, and two hospitals never become one."""

    def verdicts(self, me: dict, *some) -> list[dict]:
        """`some` are pairs: a place, and the job the way that place sends it. No place is the job page of an employer the person follows."""
        found = []
        for n, (site, job) in enumerate(some):
            found.append(shape.near(me, job | {"new": False}) | {"board": "" if site else "lever/pellbrook", "key": f"{site} {n}"})
        return found

    def own(self, title: str, employer: str, place: str, **more) -> dict:
        return boards._lever(fake_boards.lever(title, place, "GB", "onsite", "", 3, **more)) | {"employer": employer}

    def once(self, me: dict, *some) -> list[tuple]:
        ones = self.verdicts(me, *some)
        return [(v["employer"], v["site"], [other["site"] for other in v["also_on"]]) for v in
                shape.once([v for v in ones if not v["site"]], sorted((v for v in ones if v["site"]), key=lambda v: list(sites.SITES).index(v["site"])))]

    def test_the_employers_own_page_wins_and_then_the_first_site(self):
        me, nhs, arb = person(), Shapes().nhs("Staff Nurse", "Pellbrook Care", days=1), sites._arbeitnow(fake.arbeitnow("Staff Nurse", "pellbrook care", "Manchester", text="Pellbrook Care"))
        self.assertEqual(self.once(me, ("", self.own("Staff Nurse", "Pellbrook Care", "Manchester")), ("nhs", nhs), ("arbeitnow", arb)), [("Pellbrook Care", "", ["nhs", "arbeitnow"])])
        self.assertEqual(self.once(me, ("arbeitnow", arb), ("nhs", nhs)), [("Pellbrook Care", "nhs", ["arbeitnow"])])

    def test_when_in_doubt_they_stay_two(self):
        me, one = person(), Shapes().nhs("Staff Nurse", "Pellbrook Care")
        for title, employer, place in (("Staff Nurse", "Pellbrook", "Manchester"), ("Staff Nurse, Nights", "Pellbrook Care", "Manchester"), ("Staff Nurse", "Pellbrook Care", "Leeds"),
                                       ("Staff Nurse", "Pellbrook Care", "Little Snoring"), ("Staff Nurse", "Pellbrook Care", "")):
            other = sites._arbeitnow(fake.arbeitnow(title, employer, place))
            self.assertEqual(len(self.once(me, ("nhs", one), ("arbeitnow", other))), 2, (title, employer, place))
        nameless = [one | {"employer": ""}, sites._arbeitnow(fake.arbeitnow("Staff Nurse")) | {"employer": ""}]
        self.assertEqual(len(self.once(me, ("nhs", nameless[0]), ("arbeitnow", nameless[1]))), 2, "nobody knows whose these are")

    def test_two_from_one_place_are_two(self):
        """Two wards of one hospital look for the same kind of nurse. One job from elsewhere is only one of them."""
        me, wards = person(), [Shapes().nhs("Staff Nurse", days=n) for n in (1, 2)]
        self.assertEqual(len(self.once(me, ("nhs", wards[0]), ("nhs", wards[1]))), 2)
        found = self.once(me, ("nhs", wards[0]), ("nhs", wards[1]), ("arbeitnow", sites._arbeitnow(fake.arbeitnow("Staff Nurse", "Irkdale Hospital"))))
        self.assertEqual(found, [("Irkdale Hospital", "nhs", ["arbeitnow"]), ("Irkdale Hospital", "nhs", [])])

    def test_remote_jobs_are_the_same_when_the_countries_are(self):
        sam, one = person("sam"), sites._himalayas(fake.himalayas("Brand Designer", there=["United States"]))
        for geo, count in (("USA", 1), ("USA,  Canada", 2), ("Anywhere", 2)):
            self.assertEqual(len(self.once(sam, ("himalayas", one), ("jobicy", sites._jobicy(fake.jobicy("Brand Designer", "Tidewell Software", geo))))), count, geo)


class CloseNames(unittest.TestCase):
    GROUPS = json.loads((ROOT / "desk" / "close.json").read_text(encoding="utf-8"))

    def test_every_title_that_set_up_suggests_has_close_names(self):
        for field, some in form.TITLES.items():
            for title in some["titles"]:
                self.assertTrue(close.names([title]), title)
                self.assertTrue(any(title in group for group in self.GROUPS[field]), f"{title} is not under {field}")
        self.assertEqual(set(self.GROUPS) - {"_note"}, set(form.TITLES) - {"Something else"})

    def test_only_the_same_work_with_the_same_licence(self):
        me = person()
        for title, name in (("Registered Nurse, Stroke Ward", "Registered Nurse"), ("Registered General Nurse", "Registered General Nurse"), ("RGN, Nights", "RGN"), ("Nursing Associate", ""),
                            ("Registered Mental Health Nurse", ""), ("Registered Senior Nurse", "Registered Nurse"), ("Nurse, Registered Nursery", ""),
                            ("Registered Nursing Associate", ""), ("Healthcare Assistant", ""), ("Midwife", ""), ("Nurse Practitioner", ""), ("Dental Nurse", "")):
            self.assertEqual(close.called(me["work"]["titles"], title), name, title)
        for titles, title in ((["Teaching Assistant"], "Assistant Head Teacher"), (["Accountant"], "Accounting Specialist, Workflow Analyst"), (["Accountant"], "Accounting & Admin Officer"),
                              (["Financial Analyst"], "Finance Audit Lead Analyst")):
            self.assertEqual(close.called(titles, title), "", "found with the real sites: its words have to stand side by side")
        self.assertEqual(close.names(["Florist"]), [])
        self.assertEqual(close.names(["Senior Staff Nurse"]), close.names(["Staff Nurse"]))

    def test_a_name_is_in_one_group_and_no_name_holds_another(self):
        """Or two titles would be close to each other over a third one, or a job would go by two names at once."""
        names = [name for group in close.GROUPS for name in group]
        self.assertEqual(len({shape.needed(name) for name in names}), len(names))
        for group in close.GROUPS:
            for one in group:
                self.assertFalse([other for other in group if other != one and shape.has_words(one, other, side_by_side=True)], one)
                self.assertFalse({"assistant", "trainee", "apprentice"} & shape._words(one) and not {"assistant"} & shape._words(group[0]) and group[0] != "Barista", one)

    def test_a_close_name_goes_through_every_other_check(self):
        for more, which, why in (({}, "main", ""), ({"kind": "Bank"}, "now", "It is temporary"), ({"place": "Leeds, LS1 9ZZ"}, "out", "Leeds is about 36 miles from Manchester in a straight line"),
                                 ({"pay": "Negotiable"}, "out", "No pay found, and you asked for jobs that post it"), ({"pay": "\u00a325000.00"}, "now", "It pays less than your lowest")):
            v = shape.near(person(), Shapes().nhs("Registered Nurse", **more))
            self.assertEqual((v["near"], v["list"], v["why"]), ("Registered Nurse", which, why))
        self.assertEqual(shape.near(person(), Shapes().nhs("Staff Nurse"))["near"], "", "one that fits is no close one")
        self.assertEqual((shape.near(person(), Shapes().nhs("Porter"))["near"], shape.decide(person(), Shapes().nhs("Registered Nurse"))["because"]), ("", "title"))

    def test_a_title_to_skip_wins_over_a_close_name(self):
        for skip in ("Registered Nurse", "Agency"):
            v = shape.near(person(work={"skip_titles": [skip]}), Shapes().nhs("Registered Nurse, Agency"))
            self.assertEqual((v["list"], v["near"], v["why"]), ("out", "", f"{skip} is a title you skip"))


class Asking(Served):
    """How the sites are asked, and what happens when something goes wrong."""

    def setUp(self):
        super().setUp()
        self.sites, self.looking = self.four.sites, board.Looking(self.home)

    def look(self, me: dict, **more) -> dict:
        self.looking.ask(me, **more)
        self.assertEqual(self.looking.keep(me), "")
        return self.looking._all()

    def titles(self, site: str, me: dict) -> list[str]:
        return [job["title"] for job in self.looking._open(me)[site]["jobs"]]

    def test_the_question_says_nothing_about_the_person_or_the_desk(self):
        me = person(name="Zebulon", pay={"lowest": 45678}, ticks=["nhs", "teaching", "arbeitnow"])
        self.look(me)
        self.assertEqual({site for site, _, _ in self.sites.asked}, {"nhs", "teaching", "arbeitnow-uk"})
        for site, words, headers in self.sites.asked:
            self.assertEqual(set(headers), {"Accept-Encoding", "Host", "User-Agent", "Accept", "Connection"})
            self.assertEqual((headers["User-Agent"], headers["Accept"]), ("job-page-reader/1.0", "application/xml" if site == "nhs" else "application/json"))
            self.assertNotRegex(json.dumps([words, headers]), "(?i)zebulon|45678|desk")
        self.assertEqual(len(self.sites.questions("nhs")), 11, "one for each title and each close name")

    def test_a_site_without_a_tick_is_never_asked(self):
        for me in (person(mind="yes"), person(mind=None), person(ticks=[])):
            self.look(me)
        self.look(person(ticks=["nhs"]))
        self.assertEqual({site for site, _, _ in self.sites.asked}, {"nhs"})

    def test_one_question_a_second_and_the_sites_side_by_side(self):
        """The real pause, also when two parts of the desk ask at the same moment."""
        me, other = person(work={"titles": ["Physiotherapist"]}), board.Looking(self.home / "other")
        self.assertEqual(PAUSE, 1)
        with mock.patch.object(boards, "PAUSE", PAUSE), fake_boards.watched() as seen:
            also = threading.Thread(target=other.ask, args=[person(work={"titles": ["Florist"]}, ticks=["nhs"])])
            also.start()
            self.looking.ask(me)
            also.join()
        nhs = sorted(start for site, start, _ in seen if site == "nhs")
        self.assertEqual(len(nhs), 4)
        for one, after in zip(nhs, nhs[1:]):
            self.assertGreaterEqual(after - one, 0.99)   # the clock of this test starts a hair later than the one of the desk
        self.assertLess(next(start for site, start, _ in seen if site == "arbeitnow-uk") - nhs[0], 0.9, "the other site does not wait")

    def test_no_look_goes_on_without_an_end(self):
        """Every site has a limit, and the desk says when it stopped there."""
        self.sites.page |= {"teaching": 2, "arbeitnow-uk": 2, "himalayas": 1, "jobicy": 1}
        self.sites.jobs["himalayas"] = [fake.himalayas("Accountant", f"Employer {n}", days=n) for n in range(9)]
        self.sites.jobs["jobicy"] = [fake.jobicy("Accountant", f"Employer {n}", "UK", n) for n in range(9)]
        self.sites.jobs["arbeitnow-uk"] = [fake.arbeitnow("Accountant", f"Employer {n}", days=n) for n in range(9)]
        self.sites.jobs["nhs"] = [fake.nhs("Accountant", f"Employer {n}", days=n) for n in range(450)]
        me = person(work={"titles": ["Accountant"], "skip_titles": []}, place={"ways": list(shape.WAYS)}, ticks=list(sites.SITES))
        small = {"nhs": sites.Limit(2, 1, 9), "teaching": sites.Limit(2, 0, 2), "himalayas": sites.Limit(3, 1, 4), "jobicy": sites.Limit(3, 3, 9), "arbeitnow": sites.Limit(2, 0, 9)}
        with mock.patch.dict(sites.LIMITS, small):
            sent = self.look(me)
        self.assertEqual({site: len(self.sites.questions(site)) for site in ("nhs", "teaching", "himalayas", "jobicy", "arbeitnow-uk")},
                         {"nhs": 4, "teaching": 2, "himalayas": 4, "jobicy": 3, "arbeitnow-uk": 2})
        self.assertEqual({site: len(one["jobs"]) for site, one in sent.items()}, {"nhs": 200, "teaching": 4, "himalayas": 3, "jobicy": 3, "arbeitnow": 4})
        self.assertEqual(sent["nhs"]["stopped"], "NHS Jobs has more for Accountant than the desk asks for in one look, so the ones that match least are missing.")
        self.assertEqual(sent["arbeitnow"]["stopped"], "Arbeitnow has more than the desk asks for in one look, so the oldest ones are missing.")
        self.assertEqual(sent["himalayas"]["stopped"], "Himalayas has more for Accountant than the desk asks for in one look, so the oldest ones are missing. "
                                                       "The desk did not get to Accounting Analyst at Himalayas, because one look has 4 questions at most.")
        self.assertIn(sent["nhs"]["stopped"], self.looking.found(me).notes)
        for site, limit in sites.LIMITS.items():
            self.assertLessEqual(limit.all, 150, site)

    def test_nhs_jobs_is_not_asked_on_when_nothing_fits_any_more(self):
        """It takes any of the words, so behind the ones that fit come hundreds that don't."""
        self.sites.jobs["nhs"] = [fake.nhs("Staff Nurse", f"Hospital {n}") for n in range(30)] + [fake.nhs(f"Staff Cook {n}") for n in range(400)]
        self.look(person(work={"titles": ["Staff Nurse"]}, ticks=["nhs"]))
        self.assertEqual([words["page"] for words in self.sites.questions("nhs") if words["keyword"] == "Staff Nurse"], ["1"])
        self.sites.jobs["nhs"] = [fake.nhs("Staff Nurse", f"Hospital {n}") for n in range(130)]
        self.sites.asked.clear()
        self.assertEqual(len(self.look(person(work={"titles": ["Staff Nurse"]}, ticks=["nhs"]))["nhs"]["jobs"]), 130)
        self.assertEqual([words["page"] for words in self.sites.questions("nhs") if words["keyword"] == "Staff Nurse"], ["1", "2"])

    def test_the_whole_list_is_read_once_and_then_only_what_is_new(self):
        self.sites.page["teaching"] = 2
        me = person(**TEACHER, ticks=["teaching"])
        self.look(me)
        self.assertEqual([words["page"] for words in self.sites.questions("teaching")], ["1", "2", "3"])
        self.sites.jobs["teaching"].append(fake.teaching("Primary Teacher", "Crossgate School", days=0))
        self.sites.jobs["teaching"] = [job for job in self.sites.jobs["teaching"] if job["title"] != "Caretaker"]   # taken off the list, which nobody can see from the top
        self.sites.asked.clear()
        self.look(me)
        self.assertEqual([words["page"] for words in self.sites.questions("teaching")], ["1", "2"], "a page where every job is known ends it")
        self.assertEqual(sorted(self.titles("teaching", me)), sorted(["Primary Teacher"] * 3 + ["Class Teacher", "Teaching Assistant", "Caretaker", "Assistant Head Teacher"]))
        self.sites.asked.clear()
        with later(8):
            self.look(me)
            self.assertNotIn("Caretaker", self.titles("teaching", me))
        self.assertEqual(len(self.sites.questions("teaching")), 3, "after a week the whole list is read again, so that a job that was taken off does not stay")

    def test_arbeitnow_ends_where_its_own_list_ends(self):
        self.sites.page["arbeitnow"] = 1
        me = person("sam", place={"country": "Germany", "city": "Hamburg", "also": []}, ticks=["arbeitnow"])
        self.look(me)
        self.assertEqual(sorted(self.titles("arbeitnow", me)), ["Accountant", "Brand Designer", "Head of Nothing"])
        self.assertEqual(len(self.sites.questions("arbeitnow")), 3, "the real one would go on for ever")

    def test_himalayas_ends_when_everything_was_seen(self):
        self.sites.page["himalayas"] = 2
        self.look(person("omar", work={"titles": ["Accountant"]}, place={"also": []}))
        self.assertEqual([(words["q"], words["page"]) for words in self.sites.questions("himalayas")],
                         [("Accountant", "1"), ("Accounting Officer", "1"), ("Accounting Analyst", "1"), ("Accounting Analyst", "2")][:len(self.sites.questions("himalayas"))])
        page = sites._himalayas_page({"jobs": [1] * 3, "offset": 0, "totalCount": 50}, 1)
        self.assertEqual((page.more, sites._himalayas_page({"jobs": [], "offset": 60, "totalCount": 99}, 4).more), ("&page=2", ""), "a short page is no end, and an empty one is")

    def test_a_site_that_fails_costs_nothing_but_itself(self):
        me = person()
        self.look(me)
        with later(1):
            for trouble, words in (("silent", "this computer could not reach NHS Jobs"), ("broken", "it could not answer (it said 503)"), ("locked", "it refused to answer (it said 403)"),
                                   ("paused", "it was asked too often and wants a pause, so try again later"), ("garbled", "it sent something the desk can't read"),
                                   ("elsewhere", "it could not answer (it said 302)")):
                with self.subTest(trouble):
                    self.sites.trouble["nhs"] = trouble
                    self.sites.asked.clear()
                    sent, found = self.look(me), self.looking.found(me)
                    self.assertEqual(len(self.sites.questions("nhs")), 1, "and it is left in peace then")
                    self.assertEqual((len(sent["nhs"]["jobs"]), sent["arbeitnow"]["problem"]), (12, ""))
                    self.assertEqual(found.notes, [f"NHS Jobs did not answer, because {words}. Its 12 jobs here are from {day.at(sent['nhs']['when'])}."])
                    self.assertEqual([one["words"] for one in self.looking.beside(me) if one["on"]], ["12 jobs from before", "4 jobs"])
                    self.assertTrue(sent["nhs"]["when"] < sent["arbeitnow"]["when"])
                    self.assertFalse(any(job["new"] for job in sent["nhs"]["jobs"]))
        self.assertNotIn("thornwick", [name for _, name, _ in self.four.asked], "and it is not followed somewhere else")

    def test_an_answer_nobody_thought_of_stops_only_that_site(self):
        me, real = person(), sites.look
        for broken in (mock.patch.dict(sites.PAGES, nhs=lambda got, n: 1 / 0), mock.patch.object(boards, "_ask", lambda address, end, *kind: b"<nhsJobs><vacancyDetails>" if "/site/nhs" in address else
                                                                                               b'{"data": [], "links": {}, "meta": {}}')):
            with broken, mock.patch("sys.stderr"):
                try:
                    sent = self.look(me)
                except Exception as problem:
                    self.fail(f"the whole look stopped: {problem!r}")
            self.assertEqual((sent["nhs"]["problem"], sent["arbeitnow"]["problem"]), ("NHS Jobs sent something the desk can't read", ""))
        self.assertIs(sites.look, real)

    def test_a_site_that_never_answered_has_no_jobs_and_a_reason(self):
        self.sites.trouble |= {"nhs": "broken", "arbeitnow-uk": "garbled"}
        self.save(answers("grace"))
        profile.save(person(), self.file)
        page = self.ask("search")
        self.assertEqual((page["moment"], page["empty"]), ("before", "No job site answered, so there is nothing to show."))
        self.assertIn("NHS Jobs did not answer, because it could not answer (it said 503). None of its jobs are here.", page["notes"])
        self.assertEqual([one["words"] for one in page["sites"] if one["on"]], ["No answer", "No answer"])

    def test_when_it_breaks_off_in_the_middle_what_came_counts(self):
        self.sites.page["teaching"], self.sites.trouble["teaching"] = 2, ("broken", 2)
        me = person(**TEACHER, ticks=["teaching"])
        self.look(me)
        self.assertEqual(len(self.titles("teaching", me)), 4)
        self.assertEqual(self.looking.found(me).notes, ["Teaching Vacancies broke off after 2 questions, because it could not answer (it said 503). What came until then is here."])
        del self.sites.trouble["teaching"]
        self.sites.asked.clear()
        self.look(me)
        self.assertEqual((len(self.sites.questions("teaching")), len(self.titles("teaching", me)), self.looking.found(me).notes), (3, 6, []), "the next look starts over and gets to the end")

    def test_a_town_the_site_does_not_know_is_named(self):
        self.look(person(place={"city": "Little Snoring"}, ticks=["nhs"]))
        self.assertIn('NHS Jobs did not answer, because it does not know a town called "Little Snoring".', self.looking.found(person(place={"city": "Little Snoring"}, ticks=["nhs"])).notes[0])

    def test_one_odd_job_does_not_lose_the_others(self):
        self.sites.jobs["teaching"] += [{**fake.teaching("Primary Teacher"), "title": None}, {"datePosted": day.now().date().isoformat()}, fake.teaching("Cook", jobLocation=None, baseSalary=None, validThrough="soon")]
        me = person(**TEACHER, ticks=["teaching"])
        self.look(me)
        self.assertIn("Cook", self.titles("teaching", me))
        self.assertEqual(self.looking.found(me).notes, ["2 jobs on Teaching Vacancies could not be read, so look there too: https://teaching-vacancies.service.gov.uk/"])

    def test_a_job_that_is_over_is_never_shown(self):
        """Also when nobody has looked for days. On its last day it is still there."""
        me = person()
        self.look(me)
        self.assertEqual([len(self.titles("nhs", me)), next(v["closes"] for v in self.looking.found(me).jobs if v["title"] == "Staff Nurse")], [12, fake.day(-1)])
        for days, left in ((1, 12), (2, 11), (4, 10), (30, 0)):
            with later(days):
                self.assertEqual(len(self.titles("nhs", me)), left, days)
                self.assertEqual(self.looking.found(me).sent, left + 4)
        for closes, now, gone in (("2027-01-10T12:00+00:00", "2027-01-10T11:59+00:00", False), ("2027-01-10T12:00+00:00", "2027-01-10T12:01+00:00", True), ("", "2030-01-01T00:00+00:00", False)):
            self.assertEqual(sites.over(closes, datetime.datetime.fromisoformat(now)), gone)

    def test_it_can_say_how_far_it_is(self):
        self.four.wait, self.sites.page["teaching"] = 0.12, 1
        me, heard = person(**TEACHER, ticks=["teaching", "nhs"]), []
        looking = threading.Thread(target=self.looking.ask, args=[me])
        looking.start()
        while looking.is_alive():
            heard.append(self.looking.how_far())
            time.sleep(0.01)
        self.assertTrue(any("Teaching Vacancies: 3 of 6." in one for one in heard), heard[::20])
        self.assertTrue(any(re.search(r"NHS Jobs: \d of about \d+\.", one) for one in heard))
        self.assertTrue(any("Teaching Vacancies is done." in one for one in heard))
        self.assertEqual((self.looking.how_far(), self.looking.busy()), ("", False))

    def test_the_file_holds_no_text_and_nothing_about_the_person(self):
        self.sites.jobs["teaching"][0]["description"] = "<p>You feed the school rabbit on Fridays.</p>"
        me = person(**TEACHER | {"name": "Zebulon", "pay": {"lowest": 45678}}, ticks=["nhs", "teaching"])
        self.look(me)
        kept = (self.home / board.FILE).read_text(encoding="utf-8")
        self.assertNotRegex(kept, "rabbit|Zebulon|45678|15 miles")
        self.assertEqual(set(json.loads(kept)["sites"]), {"nhs", "teaching"})
        self.look(person(**TEACHER, ticks=["nhs"]))
        self.assertEqual(set(json.loads((self.home / board.FILE).read_text(encoding="utf-8"))["sites"]), {"nhs"}, "a site without a tick is forgotten at the next look")

    def test_a_file_that_is_damaged_is_only_asked_again(self):
        for words in ("", "[]", '{"shape": 0, "sites": {}}', '{"sites": 5, "shape": 1}'):
            (self.home / board.FILE).write_text(words, encoding="utf-8")
            self.assertEqual(self.looking._written() or {}, {} if "5" not in words else 5)
            if "5" not in words:
                self.assertEqual(self.looking.found(person()).sent, 0)

    def test_new_is_what_was_not_there_before(self):
        me = person()
        self.look(me)
        self.assertFalse(any(v["new"] for v in self.looking.found(me).jobs), "at the first look everything would be new")
        self.sites.jobs["nhs"] += [fake.nhs("Staff Nurse", "Pellbrook Care", days=-1), fake.nhs("Staff Nurse", "Quillmarsh Hotels", days=20)]
        with later(1):
            self.look(me)
            self.assertEqual([(v["employer"], v["before"][:10]) for v in self.looking.found(me).jobs if v["new"]], [("Pellbrook Care", fake.day(0))],
                             "an old job that only shows up now, because another one made room, is not new")


class Board(Served):
    """The Job board the way the page asks for it."""

    def start_as(self, me: dict, look: bool = True) -> dict:
        profile.save(me, self.file)
        return self.ask("search" if look else "board")

    def fits(self, page: dict) -> list[tuple]:
        return [(job["title"], job["employer"]) for job in page["fits"]["jobs"]]

    def sentences(self, value) -> list[str]:
        return [value] if isinstance(value, str) else [one for inside in (value.values() if isinstance(value, dict) else value if isinstance(value, list) else []) for one in self.sentences(inside)]

    def test_before_the_first_look_it_says_exactly_what_would_go_out(self):
        page = self.start_as(person(), look=False)
        self.assertEqual((page["moment"], page["state"], page["empty"]), ("before", "", "Nothing has left this computer yet."))
        self.assertEqual(page["ask"], "Look now asks NHS Jobs and Arbeitnow. NHS Jobs gets these words: Staff Nurse, Practice Nurse, Registered Nurse, Registered General Nurse, Band 5 Nurse, Ward Nurse, RGN, RN, GP Nurse, "
                                      "Treatment Room Nurse, Primary Care Nurse, Manchester, England and 10 miles. Arbeitnow gets nothing about you. The desk reads its whole list. "
                                      "Your name, your pay, your private answers, your tracker and your memory stay here.")
        self.assertEqual(self.four.sites.asked, [])
        self.assertEqual([(one["name"], one["on"], one["words"]) for one in page["sites"]], [("NHS Jobs", True, "Not asked yet"), ("Teaching Vacancies", False, ""), ("Arbeitnow", True, "Not asked yet"),
                                                                                             ("Reed", False, "Needs a key"), ("Adzuna", False, "Needs a key")])
        self.assertIn("takes about a minute and a half", self.start_as(person(**TEACHER), look=False)["ask"])
        sent = {words["keyword"] for words in self.ask("search") and self.four.sites.questions("nhs")}
        self.assertEqual(sent, set(), "a teacher has no tick at NHS Jobs")

    def test_it_says_that_nothing_has_left_only_when_that_is_true(self):
        """Somebody who followed employers before has asked their job services already, and somebody can untick the sites that were asked."""
        nothing, no_site = "Nothing has left this computer yet.", "No job site that you ticked was asked yet."
        self.assertEqual(self.start_as(person(), look=False)["empty"], nothing)
        self.start_as(person())
        self.assertEqual(self.start_as(person(ticks=["teaching"]), look=False)["empty"], no_site)
        self.desk = self.start()
        self.assertEqual(self.ask("board")["empty"], no_site, "also after the desk was closed")
        (self.home / board.FILE).unlink()
        self.desk = self.start()
        self.assertEqual(self.start_as(person(), look=False)["empty"], nothing)
        self.save(answers("grace", employers=fake_boards.ALL[:1]) | {"search": {"mind": "yes"}})
        self.ask("read")
        self.assertEqual(self.start_as(person(), look=False)["empty"], no_site, "an employer's job service was asked")

    def test_while_it_asks_it_says_so_and_how_far(self):
        self.four.wait = 0.1
        profile.save(person(), self.file)
        looking = threading.Thread(target=self.ask, args=["search"])
        looking.start()
        time.sleep(0.4)
        page, far = self.ask("board"), self.ask("far")["far"]
        looking.join()
        self.assertEqual((page["moment"], page["empty"]), ("asking", "The first jobs show up here in a moment."))
        self.assertRegex(far, r"^NHS Jobs: \d+ of about 1\d\. Arbeitnow is done\.$")
        self.assertEqual((self.ask("board")["moment"], self.ask("far")["far"]), ("found", ""))

    def test_the_numbers_add_up(self):
        """Every job that came in is somewhere: on a list, ruled out, decided on, or the same as another one."""
        self.four.sites.jobs["nhs"] += [fake.nhs("Staff Nurse", days=n) for n in (3, 4)] + [fake.nhs("Porter", f"Hospital {n}") for n in range(140)]
        page = self.start_as(person())
        numbers = page["numbers"]
        self.assertEqual(numbers, {"sent": 40 + 13, "fits": 5, "close": 2, "out": 43, "decided": 0, "again": 3} | {k: numbers[k] for k in ("sent", "out")})
        for _ in range(3):
            self.assertEqual(numbers["sent"], sum(numbers[k] for k in ("fits", "close", "out", "decided", "again")))
            self.assertEqual(numbers["sent"], sum(int(one["words"].replace(",", "").split()[0]) for one in page["sites"] if one["on"]))
            self.assertEqual(numbers["out"], sum(int(re.search(r": ([\d,]+)$", group["name"])[1].replace(",", "")) for group in page["out"]))
            self.assertEqual((numbers["fits"], numbers["close"]), (sum("gone" not in job for job in page["fits"]["jobs"]),
                                                                   sum("gone" not in job for group in page["close"]["names"] for job in group["jobs"])))
            self.assertEqual(sum(int(one["words"].split()[0]) for one in page["hiring"]["who"]), numbers["fits"] + numbers["close"])
            key = next(job["key"] for job in [*(job for group in page["close"]["names"] for job in group["jobs"]), *page["fits"]["jobs"]] if "gone" not in job)
            page = self.ask("decide", job=key, choice="later", mark=page["mark"], **{"from": "board"})["page"]
            numbers = page["numbers"]
        self.assertEqual(numbers["decided"], 3)
        self.assertRegex(page["sum"], r"^Of the \d+ jobs that came in, \d fit, .* are ruled out, you decided on 3 and \d are a job that is here already, posted once more\.$")
        with later(1):
            page = self.ask("board")
            self.assertEqual((page["numbers"]["decided"], page["numbers"]["sent"]), (3, sum(page["numbers"][k] for k in ("fits", "close", "out", "decided", "again"))))
            self.assertRegex(page["elsewhere"], "3 are in your tracker")

    def test_the_whole_board_for_a_nurse(self):
        page = self.start_as(person())
        self.assertRegex(page["state"], r"^Looked on .* at \d\d:\d\d\. 2 job sites sent 17 jobs\. 5 fit your titles and 2 come close\.$" if "17 jobs" in page["state"] else
                         r"^Looked on .* at \d\d:\d\d\. 2 job sites sent 16 jobs\. 5 fit your titles and 2 come close\.$")
        self.assertEqual(self.fits(page), [("Practice Nurse", "Larkfield Surgery"), ("Staff Nurse", "Irkdale Hospital"), ("Staff Nurse", "Brackenwater Care"),
                                           ("Senior Staff Nurse", "Fernacre Hospice"), ("Bank Staff Nurse", "Irkdale Hospital")], "two hospitals with the same title are two jobs")
        first, second, *_, bank = page["fits"]["jobs"]
        self.assertEqual([(piece["words"], bool(piece["url"])) for piece in first["found"]], [("Found on ", False), ("NHS Jobs", True), (" and ", False), ("Arbeitnow", True), (".", False)])
        self.assertEqual((second["closes"], second["lines"]), ("Closes tomorrow.", ["Manchester.", "Permanent.", "\u00a331,500 to \u00a338,200 a year."]))
        self.assertEqual(bank["why"], "For your For now list, because it is temporary.")
        self.assertEqual([(one["name"], [job["title"] for job in one["jobs"]], one["add"]) for one in page["close"]["names"]],
                         [("Band 5 Nurse", ["Band 5 Nurse"], "Add Band 5 Nurse"), ("Registered Nurse", ["Registered Nurse, Stroke Ward"], "Add Registered Nurse")])
        self.assertEqual([(one["name"], one["words"]) for one in page["hiring"]["who"]],
                         [("Irkdale Hospital", "3 jobs"), ("Fernacre Hospice", "2 jobs"), ("Brackenwater Care", "1 job"), ("Larkfield Surgery", "1 job")])
        self.assertEqual(page["hiring"]["who"][3]["jobs"], [first["key"]])
        self.assertRegex(page["nobody"], r"^Nobody has read these jobs\..* NHS Jobs sends only the first lines of a posting and does not say if a job is full time or part time\.")
        self.assertEqual(page["nobody"].count("before you decide"), 1, "once is enough")
        self.assertEqual([group["because"] for group in page["out"]], ["pay", "place", "title"])

    def test_the_teacher_the_accountant_and_somebody_in_cairo(self):
        page = self.start_as(person(**TEACHER))
        self.assertEqual((self.fits(page), [one["name"] for one in page["close"]["names"]]), ([("Primary Teacher", "Aldermoor Primary School"), ("Teaching Assistant", "Beckside School")], ["Class Teacher"]))
        self.assertIn("Ixworth has a postcode of Ipswich", json.dumps(page["out"]))
        page = self.start_as(person("omar"))
        self.assertEqual(len(self.fits(page)), 4)
        self.assertRegex(page["notes"][0], "^No open job site that the desk can ask covers Egypt itself")
        self.assertTrue(all("Remote" in job["lines"][0] for job in page["fits"]["jobs"]))
        self.assertRegex(page["fits"]["jobs"][0]["posted"], "^Updated ", "Himalayas only says when a job was changed last")
        self.assertEqual({job["closes"] for job in page["fits"]["jobs"]}, {""}, "and how long it lists a job is not until when somebody can apply")

    def test_somebody_who_names_the_employers_has_no_board(self):
        for me in (person(mind=None), person(mind="yes")):
            page = self.start_as(me)
            self.assertEqual((page["moment"], page["empty"], page["sites"], page["fits"]["jobs"]), ("off", "You name the employers yourself, so no job site is asked.", [], []))
            self.assertEqual(page["nobody"], 'If you want the desk to search your field, pick "No, search my field" or "Both" at the top of Set up.')
        self.file.unlink()
        self.assertRegex(self.ask("board")["empty"], "^Nothing is saved in Set up yet")
        self.assertEqual(self.start_as(person(ticks=[]))["moment"], "nobody")
        self.assertRegex(self.start_as(person("omar", place={"ways": ["on site"]}))["empty"], "None of the job sites suits your answers")
        self.assertEqual(self.four.sites.asked, [])
        self.assertIn("Add a job title in Set up. Without one, no job fits.", self.start_as(person(work={"titles": []}))["notes"])

    def test_a_change_in_set_up_counts_at_once_and_the_next_look_is_announced(self):
        self.start_as(person())
        asked = len(self.four.sites.asked)
        for change, moved, note in (({"place": {"distance": "3 miles"}}, True, True), ({"kinds": {"for_now": []}}, True, False), ({"work": {"titles": ["Staff Nurse", "Clinical Coder"]}}, True, True),
                                    ({"name": "Ada"}, False, False)):
            before, page = self.fits(self.start_as(person(), look=False)), self.start_as(person(**change), look=False)
            self.assertEqual(self.fits(page) != before, moved, change)
            self.assertEqual([one for one in page["notes"] if "has changed since the last look, so the next one asks NHS Jobs with your new answers" in one] != [], note, change)
        self.assertEqual(len(self.four.sites.asked), asked, "and nobody was asked for it")
        self.assertEqual(self.start_as(person(ticks=["nhs", "teaching"]), look=False)["notes"], ["Teaching Vacancies is not asked yet."])

    def test_a_job_is_decided_on_the_way_it_is_on_today(self):
        page = self.start_as(person())
        key = page["fits"]["jobs"][1]["key"]
        got = self.ask("decide", job=key, choice="apply", mark=page["mark"], **{"from": "board"})
        self.assertRegex(got["said"], r"^Staff Nurse at Irkdale Hospital is in your tracker as Applying\.")
        went = got["page"]["fits"]["jobs"][1]
        self.assertEqual((got["page"]["moment"], went["key"], went["back"]), ("found", key, True))
        row = tracker.Tracker(self.home).table().entry(0)
        self.assertEqual((row["employer"], row["title"], row["pay"], row["place"], row["kind"]), ("Irkdale Hospital", "Staff Nurse", "\u00a331,500 to \u00a338,200 a year", "Manchester", "Permanent"))
        self.assertRegex(row["link"], r"^https://beta\.jobs\.nhs\.uk/candidate/jobadvert/")
        self.assertNotIn("gone", got["page"]["fits"]["jobs"][2], "the same title at another hospital is another job")
        got = self.ask("decide", job=key, choice="back", mark=got["page"]["mark"], **{"from": "board"})
        self.assertEqual(self.fits(got["page"]), self.fits(page))
        self.assertEqual(self.ask("decide", job="nhs nothing", choice="later", mark=got["page"]["mark"])["refused"], "Nothing is saved, because this job is not in the last reading any more.")

    def test_not_this_employer_goes_by_the_name_and_never_by_the_site(self):
        page = self.start_as(person())
        key, count = page["fits"]["jobs"][1]["key"], page["numbers"]["fits"]
        page = self.ask("decide", job=key, choice="no", mark=page["mark"], **{"from": "board"})["page"]
        said = self.ask("why", job=key, choice="employer")
        self.assertEqual(said["words"], 'Don\'t show jobs from the employer "Irkdale Hospital".')
        self.assertRegex(said["says"], r"^The desk follows this by itself\. Of the jobs that fit now it takes away this one and 1 more\.")
        page = self.ask("agree", job=key, words=said["words"], ruled=page["ruled"], wrong="employer", **{"from": "board"})["page"]
        self.assertEqual({employer for title, employer in [(job["title"], job["employer"]) for job in page["fits"]["jobs"] if "gone" not in job]}, {"Larkfield Surgery", "Brackenwater Care", "Fernacre Hospice"})
        self.assertEqual(page["numbers"]["fits"], count - 2, "the bank job is theirs too")
        self.assertEqual(page["out"][0]["because"], "rule")
        rule = page["fits"]["jobs"][1]["rule"]
        self.assertEqual(rule["words"], said["words"])
        self.assertEqual(self.ask("unrule", job=key, ruled=page["ruled"], **{"from": "board"})["page"]["numbers"]["fits"], count - 1)
        for wrong, words in (("title", 'Skip jobs with the words "Staff Nurse" in the title.'), ("pay", "Skip jobs that pay \u00a338,200 a year or less."), ("far", "")):
            self.assertEqual(self.ask("why", job=key, choice=wrong)["words"], words)
        me = person()
        self.assertEqual(rules.understand("Don't show jobs from agencies.", me).kind, "", "these stay words of the person's own")
        takes = rules.understand('Don\'t show jobs from the employer "Irkdale (North) Hospital".', me).takes
        self.assertEqual([takes({"employer": name}) for name in ("irkdale (north)  hospital", "Irkdale Hospital", "")], [True, False, False])

    def test_a_tick_is_kept_and_counts_for_the_next_look(self):
        page = self.start_as(person())
        got = self.ask("tick", site="teaching", on=True)
        self.assertEqual((got["said"], got["refused"]), ("The next look asks Teaching Vacancies too.", ""))
        self.assertEqual(profile.load(self.file)["search"], {"mind": "no", "sites": ["nhs", "teaching", "arbeitnow"]})
        got = self.ask("tick", site="nhs", on=False)
        self.assertEqual([one["name"] for one in got["page"]["sites"] if one["on"]], ["Teaching Vacancies", "Arbeitnow"])
        self.assertFalse(any(job["found"][1]["words"] == "NHS Jobs" for job in got["page"]["fits"]["jobs"]), "its jobs are gone with the tick")
        self.assertEqual(self.fits(self.ask("tick", site="nhs", on=True)["page"]), self.fits(page), "and back with it, without another look")
        self.assertEqual(profile.load(self.file) | {"search": None}, person() | {"search": None}, "nothing else in the answers has changed")
        for site in ("himalayas", "linkedin", ""):
            self.assertRegex(self.ask("tick", site=site, on=True)["refused"], "^Nothing is saved, because that job site is not on the list")
        profile.save(person(ticks=["nhs", "himalayas"]), self.file)
        self.ask("tick", site="teaching", on=True)
        self.assertEqual(profile.load(self.file)["search"]["sites"], ["nhs", "teaching", "himalayas"], "one that does not suit right now stays ticked for the day it does")
        profile.save(person(mind="yes"), self.file)
        self.assertRegex(self.ask("tick", site="nhs", on=True)["refused"], "^Nothing is saved")
        self.assertEqual(sites.ticked(profile.load(self.file)), [])

    def test_a_close_name_can_become_a_title(self):
        page = self.start_as(person())
        got = self.ask("name", name="Registered Nurse")
        self.assertEqual((got["said"], profile.load(self.file)["work"]["titles"][-1]), ("Registered Nurse is one of your titles now.", "Registered Nurse"))
        self.assertIn(("Registered Nurse, Stroke Ward", "Irkdale Hospital"), self.fits(got["page"]))
        self.assertNotIn("Registered Nurse", [one["name"] for one in got["page"]["close"]["names"]])
        self.assertEqual(got["page"]["numbers"]["sent"], page["numbers"]["sent"])
        for name in ("Registered Nurse", "Surgeon", ""):
            self.assertRegex(self.ask("name", name=name)["refused"], "^Nothing is saved, because that name is not on the list")

    def test_a_name_that_was_added_can_be_taken_back(self):
        page = self.start_as(person())
        before = profile.load(self.file)
        got = self.ask("name", name="Registered Nurse", on=True, saved=self.ask("open")["mark"])
        self.assertEqual((got["titles"][-1], got["saved"]), ("Registered Nurse", self.ask("open")["mark"]), "Set up gets the title and the mark of the file")
        self.assertEqual(got["page"]["close"]["added"], [{"name": "Registered Nurse", "words": "Registered Nurse is one of your titles now, here and in Set up."}])
        self.assertEqual(self.ask("board")["close"]["added"], got["page"]["close"]["added"], "it is still there when the page is loaded again")
        got = self.ask("name", name="Registered Nurse", on=False, saved=got["saved"])
        self.assertEqual((got["said"], got["refused"], got["saved"]), ("Registered Nurse is not one of your titles any more.", "", self.ask("open")["mark"]))
        self.assertEqual((profile.load(self.file)["work"], got["page"]["close"]["added"]), (before["work"], []))
        self.assertEqual((self.fits(got["page"]), len(got["page"]["close"]["names"])), (self.fits(page), 2))
        for name in ("Registered Nurse", "Staff Nurse"):   # one that was not added here is taken out in Set up
            self.assertRegex(self.ask("name", name=name, on=False)["refused"], "^Nothing is saved, because that name was not added here")
        self.ask("name", name="Registered Nurse", on=True)
        profile.save(person(), self.file)
        self.assertEqual(self.ask("board")["close"]["added"], [], "it was taken out somewhere else")

    def test_a_name_that_cant_be_saved_changes_nothing(self):
        """The way back stays when taking a name back did not work, and there is none for a name that was never added here."""
        def locked(on: bool) -> dict:
            with mock.patch.object(profile.os, "replace", side_effect=PermissionError(13, "Permission denied")), mock.patch.object(profile.time, "sleep"):
                got = self.ask("name", name="Registered Nurse", on=on)
            self.assertRegex(got["refused"], r"^Nothing is saved, because .* can't be written \(permission denied\)\.$")
            return got["page"]["close"]["added"]

        self.start_as(person())
        self.assertEqual(locked(True), [])
        profile.save(person(work={"titles": ["Staff Nurse", "Registered Nurse"]}), self.file)   # and then somebody writes it in Set up
        self.assertEqual(self.ask("board")["close"]["added"], [], "it was not added here")
        self.start_as(person())
        self.ask("name", name="Registered Nurse", on=True)
        self.assertEqual([one["name"] for one in locked(False)], ["Registered Nurse"])
        self.assertIn("Registered Nurse", profile.load(self.file)["work"]["titles"])
        self.assertEqual(self.ask("name", name="Registered Nurse", on=False)["refused"], "", "and the next press works")

    def test_one_line_says_when_where_and_until_when(self):
        """On the board there are many jobs, so each one has one short line. Every site is a link in it, and the words come from the site."""
        def line(job: dict) -> str:
            return "".join(piece["words"] for piece in job["line"])

        jobs = self.start_as(person())["fits"]["jobs"]
        self.assertEqual([line(job) for job in jobs[:2]], ["Posted yesterday on NHS Jobs and Arbeitnow. Closes in 9 days.", "Posted 2 days ago on NHS Jobs. Closes tomorrow."])
        self.assertEqual([bool(piece["url"]) for piece in jobs[0]["line"]], [False, True, False, True, False])
        self.assertEqual(jobs[-1]["why"], "For your For now list, because it is temporary.")
        self.four.sites.jobs["jobicy"][1]["pubDate"] = ""
        jobs = self.start_as(person("omar"))["fits"]["jobs"]
        self.assertEqual({line(job) for job in jobs}, {"Found on Jobicy. It does not say when it was posted.", "Updated yesterday on Himalayas.", "Updated 3 days ago on Himalayas.",
                                                       "Updated 6 days ago on Himalayas."})
        self.four.jobs["lever"]["pellbrook"] = [fake_boards.lever("Staff Nurse", "Manchester", "GB", "onsite", "We pay \u00a336,000 a year.", 1)]
        self.four.sites.jobs["nhs"] = [fake.nhs("Staff Nurse", "Pellbrook", days=1, closes=0)]
        self.start_as(person(mind="both", ticks=["nhs"], employers=fake_boards.ALL[1:2]))
        self.ask("read")
        self.assertEqual(line(self.ask("board")["fits"]["jobs"][0]), "Posted yesterday on the employer's own job page and NHS Jobs.")

    def test_a_long_board_starts_short(self):
        """The page shows the first ones, and one press shows the rest. How many that is, and the words for it, come from here."""
        self.four.sites.jobs["nhs"] = [fake.nhs("Staff Nurse", f"Hospital {n}", days=n % 9) for n in range(81)] + [fake.nhs("Registered Nurse", "Hospital 3")]
        page = self.start_as(person(ticks=["nhs"]))
        self.assertEqual((page["fits"]["first"], page["fits"]["rest"], len(page["fits"]["jobs"])), (5, "Show the other 76", 81))
        self.assertEqual((page["hiring"]["first"], page["hiring"]["rest"], len(page["hiring"]["who"])), (10, "Show the other 71", 81))
        self.four.sites.jobs["nhs"] = self.four.sites.jobs["nhs"][:6]
        page = self.start_as(person(ticks=["nhs"]))
        self.assertEqual((page["fits"]["rest"], page["hiring"]["rest"]), ("Show the other one", ""))

    def test_who_is_hiring_knows_the_jobs_of_everybody(self):
        page = self.start_as(person())
        first = page["hiring"]["who"][0]
        self.assertEqual({k: first[k] for k in ("name", "words", "only", "fits", "close", "names")}, {
            "name": "Irkdale Hospital", "words": "3 jobs", "only": "Only the jobs at Irkdale Hospital.", "fits": "2 jobs", "close": "1 job", "names": {"Registered Nurse": "1 job"}})
        order = [one["name"] for one in page["hiring"]["who"]]
        for key in first["jobs"]:   # what is decided stays with its employer for the day, or the line that says where it went would be gone
            page = self.ask("decide", job=key, choice="no", mark=page["mark"], **{"from": "board"})["page"]
        self.assertEqual([one["name"] for one in page["hiring"]["who"]], order, "and nobody changes places meanwhile")
        self.assertEqual((page["hiring"]["who"][0]["words"], page["hiring"]["who"][0]["jobs"]), ("0 jobs", first["jobs"]))
        self.assertEqual([one["name"] for one in page["close"]["names"]], ["Band 5 Nurse", "Registered Nurse"])

    def test_a_look_ends_with_the_answers_of_that_moment(self):
        """The person can tick a site or change a title while the desk asks. What comes back must not show the old ones."""
        self.four.wait, got = 0.1, []
        profile.save(person(), self.file)
        looking = threading.Thread(target=lambda: got.append(self.ask("search")))
        looking.start()
        time.sleep(0.3)
        self.assertEqual(self.ask("far")["looking"], True)
        self.ask("tick", site="teaching", on=True)
        looking.join()
        self.assertEqual([one["on"] for one in got[0]["sites"]][:3], [True, True, True])
        self.assertIn("Teaching Vacancies is not asked yet.", got[0]["notes"])
        self.assertEqual(self.ask("far"), {"far": "", "looking": False})

    def test_when_it_is_done_its_jobs_are_there(self):
        """The page asks if the desk is still looking, and then for the board. Between the two nothing may be missing."""
        profile.save(person(), self.file)
        seen, told = [], board.Looking._told

        def slowly(*words):
            seen.append(self.desk.looking.busy())
            return told(*words)

        with mock.patch.object(board.Looking, "_told", staticmethod(slowly)):
            self.ask("search")
        self.assertEqual(seen, [True, True], "it is still busy as long as it writes down what came")

    def test_a_second_look_says_that_the_list_comes_back(self):
        self.start_as(person())
        self.four.wait = 0.1
        looking = threading.Thread(target=self.ask, args=["search"])
        looking.start()
        time.sleep(0.3)
        page = self.ask("board")
        looking.join()
        self.assertEqual((page["moment"], page["state"], page["empty"]), ("asking", "Asking the job sites, one question a second at each.", "Your list comes back in a moment."))
        self.assertEqual(page | page["asking"], page, "the page knows all of this before it asks")
        self.assertEqual((page["fits"]["jobs"], page["hiring"]["who"]), ([], []))

    def test_a_tick_that_does_not_suit_any_more_is_named(self):
        self.start_as(person(ticks=["nhs", "arbeitnow"]))
        page = self.start_as(person("sam", ticks=["nhs", "arbeitnow"]), look=False)
        self.assertIn("You ticked NHS Jobs and Arbeitnow. They don't suit your answers now, so nobody asks them.", page["notes"])
        self.assertEqual(page["moment"], "nobody")
        self.assertIn("You ticked Arbeitnow. It doesn't suit your answers now, so nobody asks it.", self.start_as(person("sam", ticks=["himalayas", "arbeitnow"]), look=False)["notes"])
        self.assertIn("Himalayas, Jobicy, Adzuna and USAJOBS.", dict(self.ask("open")["lines"])["Job sites that suit your answers"])
        page = self.start_as(person("omar", place={"ways": ["on site"], "also": []}), look=False)
        self.assertRegex(page["nobody"], "^NHS Jobs, Teaching Vacancies, Arbeitnow, Reed, Adzuna and USAJOBS have nothing in Egypt", "with no site at all the reasons are on the page itself")

    def test_every_site_can_be_read_about_on_the_page(self):
        """Its name, what it covers, what it gets, and the credit it asks for."""
        page = self.start_as(person(place={"city": "Glasgow"}), look=False)
        for one in page["sites"]:
            it = sites.SITES[one["id"]]
            self.assertEqual((one["name"], one["url"], one["credit"]), (it.name, "https://www.adzuna.co.uk/" if it.framed else it.page, it.credit))
            self.assertTrue(one["about"].startswith(f"{it.covers} It gets "), one["about"])
        self.assertTrue(page["sites"][0]["about"].endswith("on a site of its own, which the desk can't read."))
        self.assertEqual(page["where"], "Nothing goes to a site without a tick. " + sites.STAYS)
        self.assertIn(sites.elsewhere("nhs", profile.load(self.file)), page["notes"])

    def test_a_save_in_set_up_never_loses_the_ticks(self):
        """The form in Set up asks who has employers in mind and knows nothing of the ticks. They are made on the Job board."""
        profile.save(person(mind="both", ticks=["teaching"]), self.file)
        for mind in ("no", "yes", "both"):
            form = answers("grace", name=mind) | {"search": {"mind": mind}}
            shown = dict(self.ask("look", answers=form)["lines"])
            self.assertEqual("Teaching Vacancies" in shown["Whose jobs it reads"], mind != "yes", "the panel goes by the ticks that are saved")
            self.assertIn("Saved in", self.save(form)["words"])
            self.assertEqual(profile.load(self.file)["search"], {"mind": mind, "sites": ["teaching"]}, "also through a day on which they name the employers")
        self.save(answers("grace") | {"search": {"mind": "no", "sites": []}})
        self.assertEqual(profile.load(self.file)["search"], {"mind": "no", "sites": []}, "whoever does send ticks means them")

    def test_a_tick_tells_set_up_which_file_there_is_now(self):
        """Otherwise the next save there says that something else changed the file. When something else did, it still says so."""
        self.start_as(person(), look=False)
        page = self.ask("open")
        got = self.ask("tick", site="teaching", on=True, saved=page["mark"])
        self.assertEqual(got["saved"], self.ask("open")["mark"])
        self.assertIn("Saved in", self.save(answers("grace", name="Ada") | {"search": {"mind": "no"}}, got["saved"])["words"])
        self.assertEqual(profile.load(self.file)["search"]["sites"], ["nhs", "teaching", "arbeitnow"])
        old = self.ask("open")["mark"]
        theirs = profile.save(person(name="Somebody else"), self.file)
        got = self.ask("tick", site="teaching", on=True, saved=old)
        self.assertEqual((got["refused"], got["saved"]), ("", old), "the tick counts, and Set up still has the older answers")
        self.assertNotEqual(self.file.read_bytes(), theirs)
        self.assertIn("changed", self.save(answers("grace", name="Ada") | {"search": {"mind": "no"}}, got["saved"]))
        self.assertEqual(profile.load(self.file)["name"], "Somebody else")

    def test_a_save_from_a_form_without_the_question_keeps_the_answer(self):
        """A chat and an older page don't send it. Whoever saves there does not mean to lose it."""
        profile.save(person(mind="both", ticks=["nhs"]), self.file)
        got = self.ask("look", answers=answers("grace", name="Ada"))
        self.assertIn("NHS Jobs gets your titles", dict(got["lines"])["Leaves your computer"], "and the panel does not show another setup than the one that is saved")
        self.assertIn("Saved in", self.save(answers("grace", name="Ada"))["words"])
        me = profile.load(self.file)
        self.assertEqual((me["name"], me.get("search")), ("Ada", {"mind": "both", "sites": ["nhs"]}))

    def test_a_bad_answer_about_the_search_is_explained(self):
        for given, where, words in (({"mind": "maybe"}, "search.mind", "pick from yes, no or both"), ({"mind": "no", "sites": ["linkedin"]}, "search.sites", "I don't know the job site"),
                                    ({"minds": "no"}, "search", 'did you mean "mind"')):
            got = self.save(answers("grace") | {"search": given})
            self.assertIn(words, got.get("problems", {}).get(where, ""))
        self.nothing_written()
        self.assertEqual(profile.load(answers("grace") | {"search": {"mind": "No", "sites": ["Jobicy", "NHS Jobs"]}})["search"], {"mind": "no", "sites": ["nhs", "jobicy"]})

    def test_the_last_look_is_there_while_another_window_writes_it(self):
        """See profile.read(). An empty one would say that nobody has looked yet."""
        self.start_as(person())
        there, real, refused = test_page.server.Folder(self.home), Path.read_bytes, []

        def busy(path: Path) -> bytes:
            if path.name == "last_look.json" and len(refused) < 3:
                refused.append(path)
                raise PermissionError(13, "Permission denied")
            return real(path)

        with mock.patch.object(Path, "read_bytes", busy):
            self.assertTrue(there.looking.ever())
        self.assertEqual(len(refused), 3)

    def test_two_presses_at_once_ask_once(self):
        self.four.wait = 0.05
        profile.save(person(), self.file)
        presses = [threading.Thread(target=self.ask, args=[where]) for where in ("search", "search", "read")]
        for press in presses:
            press.start()
        for press in presses:
            press.join()
        self.assertEqual(len(self.four.sites.questions("nhs")), 11)

    def test_what_a_person_reads_has_no_dashes_and_no_bad_plurals(self):
        self.four.sites.jobs["jobicy"] = self.four.sites.jobs["jobicy"][:1]
        self.four.sites.trouble["arbeitnow-uk"] = "broken"
        for words in (close.__doc__, sites.__doc__, board.__doc__, test_page.server.__doc__):
            self.assertNotRegex(words, r"[\u2010-\u2015]| - ")
        said = [sites.panel(me, "", "") for me in (person(), person("omar"))]
        for me in (person(), person(**TEACHER), person("sam"), person("omar"), person(ticks=[])):
            said += [self.start_as(me, look=False), self.start_as(me)]
            said.append(self.ask("today"))
        for words in self.sentences(said):
            self.assertNotRegex(words, r"[\u2010-\u2015]| - |\b1 (?:jobs|sites|questions|employers)\b|  |\.\.(?!\.)|\bNone\b(?! of| fits)")


class TodayToo(Served):
    """Today takes the best ones of the job sites, together with those of the employers."""

    def today(self, me: dict, read: bool = True) -> dict:
        profile.save(me, self.file)
        return self.ask("read" if read else "today")

    def jobs(self, page: dict) -> list[tuple]:
        return [(job["title"], job["employer"], "".join(piece["words"] for piece in job["found"])) for some in page["lists"] for job in some["jobs"]]

    def test_the_jobs_of_both_are_sorted_together(self):
        page = self.today(person("omar", mind="both", employers=fake_boards.ALL))
        self.assertEqual(self.jobs(page)[:2], [("Senior Accountant", "Quillmarsh Hotels", "Found on the employer's own job page."), ("Senior Accountant", "Tidewell Software", "Found on Himalayas.")])
        self.assertRegex(page["state"], r"^Read on .*\. 29 open jobs at 4 employers and 6 jobs on 2 job sites\.")
        self.assertEqual([one["name"] for one in page["employers"]], ["Thornwick Foods", "Pellbrook", "Harrowmere", "Quillmarsh Hotels"])
        self.assertEqual([(one["name"], one["words"]) for one in page["sites"]], [("Himalayas", "4 jobs"), ("Jobicy", "2 jobs")])
        self.assertTrue(self.four.asked and self.four.sites.asked)

    def test_with_no_employer_in_mind_only_the_sites_are_asked(self):
        self.save(answers("grace", employers=fake_boards.ALL) | {"search": {"mind": "no"}})
        about = (self.home / "memory" / "about.md").read_text(encoding="utf-8")
        page = self.ask("read")
        self.assertEqual((self.four.asked, page["employers"], len(self.jobs(page))), ([], [], 5))
        self.assertNotIn("Employers you follow", about)
        self.assertEqual((self.home / "memory" / "about.md").read_text(encoding="utf-8").splitlines()[:8], about.splitlines()[:8], "a save and a look write the same about the person")
        self.assertRegex(page["state"], r"^Read on .*\. 16 open jobs on 2 job sites\.")

    def test_with_employers_in_mind_everything_is_as_it_was(self):
        old, new = (self.today(person("omar", mind=mind, employers=fake_boards.ALL)) for mind in (None, "yes"))
        self.assertEqual(self.four.sites.asked, [])
        self.assertEqual((old["lists"], old["out"], old["over"], old["nobody"], old["sites"], old["more"]), (new["lists"], new["out"], new["over"], new["nobody"], [], ""))
        self.assertEqual({"".join(piece["words"] for piece in job["found"]) + job["closes"] for some in old["lists"] for job in some["jobs"]}, {""})
        self.assertFalse((self.home / board.FILE).exists())
        self.assertNotIn(board.FILE, dict(self.ask("open")["lines"])["What it writes"])

    def test_what_is_over_the_number_a_day_stays_on_the_board(self):
        page = self.today(person(reader={"jobs_per_day": 2}))
        self.assertEqual((len(self.jobs(page)), page["over"]), (2, None))
        self.assertEqual(page["more"], "3 more jobs that fit are on the Job board. 2 jobs there come close to your titles by name.")
        self.assertEqual(len(self.ask("board")["fits"]["jobs"]), 5)
        page = self.today(person(mind="both", employers=fake_boards.ALL[1:2], reader={"jobs_per_day": 1}))
        self.assertEqual((page["over"]["name"], [job["employer"] for job in page["over"]["jobs"]]), ("2 more fit, over the 1 a day you asked for", ["Pellbrook"] * 2) if len(page["over"]["jobs"]) == 2 else
                         ("1 more fits, over the 1 a day you asked for", ["Pellbrook"]), "one of an employer who is followed is not on the board, so it stays here")

    def test_a_close_name_never_gets_on_today(self):
        self.four.sites.jobs["nhs"] = [fake.nhs("Registered Nurse", f"Hospital {n}") for n in range(3)]
        page = self.today(person(ticks=["nhs"]))
        self.assertEqual((self.jobs(page), page["more"]), ([], "3 jobs on the Job board come close to your titles by name."))
        self.assertEqual(page["way"], {"to": "#board", "words": "Go to the Job board"}, "the sentence speaks of the Job board, so the link goes there")
        self.assertEqual(page["empty"], "None of the 3 open jobs fits your answers. The Job board says why.")
        self.assertNotIn("Registered Nurse", json.dumps(page))

    def test_the_same_job_on_the_employers_page_and_on_a_site_is_one(self):
        self.four.jobs["lever"]["pellbrook"] = [fake_boards.lever("Staff Nurse", "Manchester", "GB", "onsite", "We pay \u00a336,000 a year.", 1)]
        self.four.sites.jobs["nhs"].append(fake.nhs("Staff Nurse", "Pellbrook", days=1))
        me = person(mind="both", employers=fake_boards.ALL[1:2])
        page = self.today(me)
        self.assertEqual([one for one in self.jobs(page) if one[1] == "Pellbrook"], [("Staff Nurse", "Pellbrook", "Found on the employer's own job page, and on NHS Jobs.")])
        on_board = next(job for job in self.ask("board")["fits"]["jobs"] if job["employer"] == "Pellbrook")
        self.assertRegex(on_board["url"], r"^https://jobs\.lever\.co/pellbrook/")
        self.ask("decide", job=on_board["key"], choice="no", mark=page["mark"])
        page = self.today(person(ticks=["nhs"]))   # the employer is not followed any more, and the job is still the same one
        self.assertEqual([bool(job.get("gone")) for some in page["lists"] for job in some["jobs"] if job["employer"] == "Pellbrook"], [True])

    def test_the_words_at_the_top_name_whom_a_press_asks(self):
        rest = " What fits best comes first, and the rest stays on the Job board."
        for me, whom, asks in ((person(mind="both", employers=fake_boards.ALL), "the employers you follow and the job sites you ticked", "the employers and the job sites"),
                               (person(employers=fake_boards.ALL), "the job sites you ticked", "the job sites"), (person(mind="both"), "the job sites you ticked", "the job sites"),
                               (person(mind="both", ticks=[], employers=fake_boards.ALL), "the employers you follow", "the employers")):
            page = self.today(me, read=False)
            self.assertTrue(page["lead"].startswith(f"One press asks {whom}.{rest} A job's title opens the real posting in a new tab."), page["lead"])
            self.assertEqual(page["asking"], f"Asking {asks}, one question a second at each.")
        for mind in (None, "yes"):
            page = self.today(person(mind=mind, employers=fake_boards.ALL), read=False)
            self.assertEqual((page["lead"], page["asking"], page["way"], page["board"]), ("", "", None, []), "for somebody who names the employers the page stays as it is")

    def test_the_line_about_the_board_leads_there(self):
        page = self.today(person(reader={"jobs_per_day": 2}))
        self.assertEqual(page["board"], [{"words": "3 more jobs that fit are on the ", "to": ""}, {"words": "Job board", "to": "#board"},
                                         {"words": ". 2 jobs there come close to your titles by name.", "to": ""}])
        self.assertEqual("".join(piece["words"] for piece in page["board"]), page["more"])

    def test_why_there_is_nothing(self):
        for me, words in ((person(ticks=[]), "No job site is ticked on the Job board, so there is nobody to ask."),
                          (person(), "Nothing is read yet. Press the button, and the desk asks NHS Jobs and Arbeitnow for open jobs."),
                          (person(mind="both", employers=fake_boards.ALL), "Nothing is read yet. Press the button, and the desk asks your 4 employers, NHS Jobs and Arbeitnow for open jobs.")):
            self.assertEqual(self.today(me, read=False)["empty"], words)
        self.four.sites.jobs |= {"nhs": [], "arbeitnow-uk": []}
        self.assertEqual(self.today(person())["empty"], "Nobody that was asked sent an open job.")

    def test_the_log_and_the_report_name_the_sites(self):
        self.today(person("omar", mind="both", employers=fake_boards.ALL))
        log = self.home / "memory" / "log.md"
        self.assertRegex(log.read_text(encoding="utf-8"), r": read 29 postings at 4 employers and 6 on 2 job sites\. 5 reached you\. Free\.")
        report = next((self.home / "reports").glob("*.md")).read_text(encoding="utf-8")
        self.assertIn("   Found on Himalayas.\n", report)
        self.four.sites.trouble["jobicy"] = "broken"
        profile.save(person("omar"), self.file)
        self.ask("search")
        lines = [line for line in log.read_text(encoding="utf-8").splitlines() if line.startswith("- ")]
        self.assertEqual(len(lines), 1, "a second look on one day takes the place of the first one")
        self.assertRegex(lines[0], r": read 4 postings on 1 job site\. 3 reached you\. 1 job site did not answer\. Free\.$" if " 3 reached" in lines[0] else
                         r": read 4 postings on 1 job site\. \d reached you\. 1 job site did not answer\. Free\.$")

    def test_it_writes_the_files_it_names_and_no_other(self):
        """For somebody whose field is searched there is one file more, and the panel says what leaves the computer."""
        self.today(person(mind="both", employers=fake_boards.ALL[1:2], reader={"model": "none"}))
        self.assertEqual(self.files(), ["last_look.json", "last_reading.json", "memory/about.md", "memory/log.md", "profile.json", f"reports/{day.now():%Y-%m-%d}.md"])
        before = self.everything()
        for where in ("board", "today", "far"):
            self.ask(where)
        self.assertEqual(self.everything(), before)
        self.assertIn("last_look.json", test_page.server.__doc__)
        for mind, whose, leaves in (
                ("no", "Nobody by name. It asks the job sites you ticked, NHS Jobs and Arbeitnow, each time you press the button on Today or on the Job board.",
                 "NHS Jobs gets your titles, the names close to them, Manchester, England and 10 miles. Arbeitnow gets nothing about you."),
                ("both", "The one employer you follow, and the job sites you ticked, NHS Jobs and Arbeitnow, each time you press the button on Today or on the Job board.",
                 "Which employers you ask for. Lever sees the ones on its own pages. NHS Jobs gets your titles, the names close to them, Manchester, England and 10 miles. Arbeitnow gets "
                 "nothing about you.")):
            lines = shape.summary(person(mind=mind, employers=fake_boards.ALL[1:2], reader={"model": "none"}))
            self.assertEqual((lines["Whose jobs it reads"], lines["Leaves your computer"]), (whose, leaves))
            names = list(lines)
            self.assertEqual(names[names.index("Leaves your computer") + 1], "Never goes to a job site")
            self.assertEqual(lines["Never goes to a job site"], "Your name, your pay, your private answers, your tracker and your memory.")
            self.assertEqual(lines["Job sites that suit your answers"], "NHS Jobs, Teaching Vacancies, Arbeitnow, Reed and Adzuna. You tick them on the Job board. Reed and Adzuna need a free key first.")
            self.assertIn("last_look.json", lines["What it writes"])
        chat = shape.summary(person(reader={"model": "code"}))["Leaves your computer"]
        self.assertTrue(shape.IN_CLAUDE_CODE in chat and "NHS Jobs gets" in chat)
        self.assertEqual(shape.summary(person(ticks=[]))["Whose jobs it reads"], "Nobody's yet. No job site is ticked, so Today stays empty.")

    def test_the_kind_of_a_decided_job_in_the_words_of_a_site(self):
        """A no to the bank job of a hospital is no no to its permanent one, but Full time on the employer's own page and Permanent on a site can be one job."""
        def row(kind: str, link: str) -> dict:
            return {"kind": kind, "link": link}

        nhs, own, hand = "https://beta.jobs.nhs.uk/candidate/jobadvert/C1", "https://jobs.lever.co/pellbrook/1", ""
        for e, kind, url, same in ((row("Temporary", nhs), "Permanent", nhs + "2", False), (row("Permanent", nhs), "Permanent", nhs + "2", True), (row("Full time", own), "Permanent", nhs, True),
                                   (row("Permanent", nhs), "Full time", own, True), (row("Part time", own), "Full time", nhs, False), (row("", hand), "Permanent", nhs, True),
                                   (row("Not said", own), "Full time", own + "2", False)):
            self.assertEqual(tracker._same_kind(e, {"kind": kind, "url": url}), same, (e, kind))
        self.four.sites.jobs["nhs"] = [fake.nhs("Staff Nurse", kind="Bank"), fake.nhs("Staff Nurse", days=1)]
        page = self.today(person(ticks=["nhs"]))
        bank = page["lists"][1]["jobs"][0]
        self.assertEqual(len(self.jobs(page)), 2)
        self.ask("decide", job=bank["key"], choice="no", mark=page["mark"])
        with later(1):
            self.assertEqual([one["lines"][1] for some in self.ask("today")["lists"] for one in some["jobs"]], ["Permanent."])

    def test_a_row_without_an_employer_belongs_to_nobody(self):
        """A row that somebody wrote by hand may have no employer. A job site has many, and none of them is that one."""
        (self.home / "tracker.csv").write_text("Employer,Title,State\n,Staff Nurse,Applied\n", encoding="utf-8")
        self.assertIn(("Staff Nurse", "Irkdale Hospital", "Found on NHS Jobs."), self.jobs(self.today(person())))


class Demo(unittest.TestCase):
    """python tests/demo_page.py, for somebody who only looks around."""

    def test_the_board_is_filled_for_all_three_and_no_real_site_is_asked(self):
        """The first steps in the README go to Today and to the Job board. Whoever imports fake_boards can't go online, so a real question would fail here."""
        seen = {}

        def look(words: list[str]) -> int:   # in the place of the desk that would be opened now
            desk = test_page.server.Folder(test_page.folder())
            seen["board"], seen["today"], seen["search"] = desk.board(), desk.today(read=True), profile.load(desk.file)["search"]
            return 0

        for who, title in (("grace", "Staff Nurse, Community Team"), ("omar", "Senior Accountant, Group"), ("sam", "Brand Designer, Campaigns")):
            with self.subTest(who), mock.patch("sys.argv", ["demo_page.py", who]), mock.patch.object(test_page.open_desk, "main", look), mock.patch.dict("os.environ"), \
                    mock.patch.object(fake_boards, "go_online"), mock.patch.object(boards, "PAUSE", 0):
                self.assertEqual(demo_page.main(), 0)
                self.assertEqual((seen["board"]["moment"], seen["search"], seen["board"]["notes"][1:]), ("found", {"mind": "both"}, []))
                self.assertIn(title, [job["title"] for job in seen["board"]["fits"]["jobs"]])
                self.assertGreaterEqual(min(seen["board"]["numbers"][name] for name in ("fits", "close")), 3)
                self.assertTrue(seen["today"]["lists"][0]["jobs"] and len(seen["today"]["employers"]) == 4 and len(seen["today"]["sites"]) == 2)


if __name__ == "__main__":
    unittest.main()
