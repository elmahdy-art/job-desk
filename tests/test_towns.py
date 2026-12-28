"""Checks the list of towns: which one is meant, when the desk says it doesn't know, and that every distance is a straight line. It is
free and asks nobody. It needs Python and nothing else.

    python tests/test_towns.py
    python tests/test_towns.py Names      one group
"""
import os
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
THROWAWAY = tempfile.TemporaryDirectory(prefix="jobdesk-towns-", ignore_cleanup_errors=True)
os.environ["JOBDESK_FOLDER"] = THROWAWAY.name

import fake_boards  # noqa: E402, F401  (nothing in here can go online)
from desk import form, places, profile, shape, towns  # noqa: E402

US, UK = "United States", "United Kingdom"


def said(where: str) -> tuple:
    """What a listing says: the countries, and for every town its state, or its country when the list has no states there."""
    at = places.find_place(where, listing=True)
    return at.countries, [t.state or t.country for t in at.towns], at.shared


def person(city: str, country: str = US, **place) -> dict:
    return profile.load({"work": {"titles": ["Baker"]}, "place": {"country": country, "city": city, **place}, "kinds": {"goal": ["full time"]},
                         "reader": {"model": "none"}})


def job(where: str, country: str = "", text: str = "") -> dict:
    spots = [{"words": where, "country": country, "way": ""}]
    return {"id": "x", "employer": "Thornwick Foods", "title": "Baker", "location": where, "posted": "2026-12-20", "url": "", "pay": "",
            "employment_type": "Full time", "text": text} | ({"spots": spots} if country else {})


def decide(city: str, where: str, country: str = US, **more) -> dict:
    return shape.decide(person(city, country), job(where, **more))


class Names(unittest.TestCase):
    """Which town is meant."""

    def test_a_town_alone_tells_its_country_when_that_is_safe(self):
        for where, country in (("London", UK), ("Dublin", "Ireland"), ("Paris", "France"), ("Toronto", "Canada"), ("Cairo", "Egypt"),
                               ("Leeds", UK), ("New York", US), ("Greater London", UK), ("London Office", UK), ("Cardiff, London", UK)):
            with self.subTest(where):
                self.assertEqual((said(where)[0], said(where)[2]), ([country], ""))
        v = decide("Washington DC", "London")
        self.assertEqual((v["list"], v["why"]), ("out", "It is in the United Kingdom"))
        self.assertEqual(decide("London", "London", UK)["check"], [])

    def test_a_name_several_countries_share_is_not_guessed(self):
        for name in ("Cambridge", "Alexandria", "Springfield", "Victoria", "Boston", "Birmingham", "Perth", "Barcelona", "Hyderabad"):
            with self.subTest(name):
                self.assertEqual(said(name), ([], [], name))
                v = decide("London", name, UK)
                self.assertEqual((v["list"], v["unsure"]), ("main", True))
                self.assertEqual(v["check"], [f"I don't know how far {name} is from London, because there is more than one {name}."])

    def test_a_small_town_alone_names_no_country(self):
        """A town this small can have a twin that is too small for the list, and the note does not claim there is one."""
        for name in ("Lake Zurich", "Bjuv", "Ashton-under-Lyne"):
            self.assertEqual(said(name), ([], [], ""), name)
        self.assertEqual(decide("London", "Lake Zurich", UK)["check"], ["I don't know how far Lake Zurich is from London."])
        self.assertEqual(said("Lake Zurich, London"), ([], [], ""))
        self.assertEqual(decide("Washington DC", "Lake Zurich, London")["list"], "main")

    def test_the_own_town_is_not_guessed_either(self):
        v = decide("Manchester", "Manchester", UK)
        self.assertEqual((v["list"], v["check"]), ("main", ["There is more than one Manchester, and it does not say which one this is."]))
        self.assertEqual(decide("Manchester", "Manchester, UK", UK)["check"], [])

    def test_the_country_or_the_state_settles_a_shared_name(self):
        for where, country, place in (
                ("Cambridge, UK", UK, "ENG"), ("Cambridge, England", UK, "ENG"), ("Cambridge, MA", US, "MA"), ("Cambridge, Ontario", "Canada", "ON"),
                ("Alexandria, Egypt", "Egypt", "Egypt"), ("Alexandria, VA", US, "VA"), ("Virginia - Alexandria", US, "VA"),
                ("Springfield, IL", US, "IL"), ("Springfield, Missouri, United States", US, "MO"), ("Victoria, BC", "Canada", "BC"),
                ("Victoria, TX", US, "TX"), ("Melbourne, Victoria", "Australia", "VIC"), ("Melbourne, FL", US, "FL"), ("London, ON", "Canada", "ON"),
                ("London, Ontario, Canada", "Canada", "ON"), ("Newport, Wales", UK, "WLS"), ("Paris, TX", US, "TX")):
            with self.subTest(where):
                self.assertEqual(said(where), ([country], [place], ""))

    def test_what_the_service_says_settles_a_shared_name(self):
        for country, words in ((UK, "It is in the United Kingdom"), ("New Zealand", "It is in New Zealand")):
            self.assertEqual(
                             shape.decide(person("Washington DC"), job("Cambridge", country))["why"], words)
        v = shape.decide(person("London", UK), job("Cambridge", UK))
        self.assertEqual(v["why"], "Cambridge is about 49 miles from London in a straight line")
        self.assertRegex(shape.decide(person("Washington DC"), job("Springfield, VA", US))["place"], r"^Springfield, VA, about \d+ miles away in a straight line$")

    def test_a_small_town_with_a_famous_name_is_not_the_famous_one(self):
        """London, KY and Paris, KY are too small for the list."""
        for where in ("London, KY", "Paris, KY, United States"):
            with self.subTest(where):
                self.assertEqual(said(where), ([US], [], ""))
                v = decide("Washington DC", where)
                self.assertEqual((v["list"], v["check"]), ("main", [f"I don't know how far {where} is from Washington DC."]))

    def test_two_of_one_name_in_one_country_are_told_apart(self):
        self.assertEqual((said("Aurora, IL, United States"), said("Aurora, Colorado, United States")), (([US], ["IL"], ""), ([US], ["CO"], "")))
        self.assertEqual(said("Springfield, United States"), ([US], [], "Springfield"))
        self.assertIn("because there is more than one Springfield", decide("Washington DC", "Springfield, United States")["check"][0])
        self.assertEqual(said("Austin, United States"), ([US], ["TX"], ""), "the other one is much smaller")

    def test_one_shared_name_makes_the_whole_place_unsure(self):
        """Boston can be the big one in the United States, so somebody there keeps this job, and somebody in London does too."""
        self.assertEqual(said("Boston, London")[0], [])
        self.assertEqual(decide("Washington DC", "Boston, London")["list"], "main")
        self.assertEqual((decide("London", "Boston, London", UK)["list"], decide("London", "Boston, London", UK)["check"]), ("main", []))
        self.assertEqual(said("Cambridge, London")[0], [UK], "the biggest Cambridge is there too")

    def test_accents_and_the_usual_english_names_both_work(self):
        for ones, country in ((("Zurich", "Z\u00fcrich", "Zuerich", "ZURICH"), "Switzerland"), (("Munich", "M\u00fcnchen", "Muenchen", "Munchen"), "Germany"),
                              (("Cologne", "K\u00f6ln", "Koeln", "Koln"), "Germany"), (("Krakow", "Krak\u00f3w", "Cracow"), "Poland"),
                              (("Copenhagen", "K\u00f8benhavn"), "Denmark"), (("Montreal", "Montr\u00e9al"), "Canada"), (("Bangalore", "Bengaluru"), "India"),
                              (("St. Louis", "Saint Louis", "St Louis"), US)):
            with self.subTest(ones[0]):
                found = [places.find_place(f"{one}, {country}", listing=True) for one in ones]
                self.assertEqual([at.countries for at in found], [[country]] * len(ones))
                self.assertEqual(len({t.at for at in found for t in at.towns}), 1, "it is one town")
                self.assertTrue(all(at.towns for at in found))

    def test_a_town_with_a_country_or_a_state_in_its_name(self):
        for where, country, place in (("Kansas City, MO", US, "MO"), ("Panama City, FL", US, "FL"), ("Lebanon, PA", US, "PA"), ("Jersey City", US, "NJ"),
                                      ("Lake Zurich, Illinois", US, "IL"), ("Mexico City", "Mexico", "Mexico"), ("New York, NY", US, "NY")):
            with self.subTest(where):
                self.assertEqual(said(where), ([country], [place], ""))
        self.assertEqual(said("Lebanon"), (["Lebanon"], [], ""))
        self.assertEqual(said("Washington, United States"), ([US], [], "Washington"), "it can be the state")

    def test_words_that_are_also_a_town_name_no_country(self):
        for where in ("Home based - EMEA", "Home Based - APAC", "Home Based - Americas", "Remote, North America", "Home based - Worldwide", "Mobile", "Hub",
                      "International", "Remote", "Head Office"):
            self.assertEqual(said(where)[:2], ([], []), where)
        self.assertEqual(said("Mobile, AL"), ([US], ["AL"], ""))

    def test_a_sentence_about_a_state_names_no_other_country(self):
        for text in ("This job is remote within New South Wales.", "This job is remote in New Mexico."):
            self.assertEqual(places.find_place(text, near=None).countries, [], text)
        self.assertEqual(places.find_place("This job is remote within Wales.", near=None).countries, [UK])

    def test_a_visit_to_a_town_does_not_move_a_remote_job(self):
        text = "This job is fully remote, and twice a year you visit us in Dublin."
        self.assertEqual(shape.decide(person("London", UK), job("Remote", text=text))["list"], "main")
        self.assertEqual(shape.decide(person("London", UK), job("Leeds, UK", text=text))["list"], "main")


class Rows(unittest.TestCase):
    """A posting for several offices names them in one row. On 27 December 2026 a real one, based in one of three cities, counted for the first of them only, so
    somebody who lives in the third would have lost it."""

    def test_every_town_of_a_row_counts(self):
        for text, names in (("This job is based in our Boston, Denver, or New York City office.", ["Boston", "Denver", "New York City"]),
                            ("Based in Boston or New York.", ["Boston", "New York"]),
                            ("You work in Boston/Denver & Austin.", ["Boston", "Denver", "Austin"]),
                            ("You work in our Boston office, our Denver office or in Washington.", ["Boston", "Denver", "Washington"]),
                            ("You work in Austin & Denver.", ["Austin", "Denver"])):
            self.assertEqual([t.name for t in places.find_place(text, near=(US,)).towns], names, text)
        for text in ("You work in Giza, 6th of October City or Alexandria.", "You work in 6th of October City, Giza or Alexandria."):
            self.assertEqual({t.name for t in places.find_place(text, near=("Egypt",)).towns}, {"Giza", "6th of October City", "Alexandria"}, text)
        at = places.find_place("You work in London, Paris or Berlin.", near=())
        self.assertEqual((at.countries, [t.name for t in at.towns]), ([UK, "France", "Germany"], ["London", "Paris", "Berlin"]))

    def test_the_state_after_a_town_is_no_town_of_the_row(self):
        for text, names in (("Based in Buffalo, New York or Boston.", ["Buffalo", "Boston"]), ("You work in Boston, MA, Denver, Colorado, or Austin, TX.", ["Boston", "Denver", "Austin"]),
                            ("You work in Fort Wayne, IN or Boston, MA.", ["Fort Wayne", "Boston"]),
                            ("Based in Seattle, Washington, United States or in Boston.", ["Seattle", "Boston"])):
            self.assertEqual([t.name for t in places.find_place(text, near=(US,)).towns], names, text)

    def test_a_row_ends_where_something_else_begins(self):
        for text in ("You work in Leeds, with clients from London, York and Hull.", "You work in Leeds with people in our team from London or York.",
                     "You work in Leeds. London and York come later.", "You work in Leeds, Nether Thistleby. London, York and Hull come later."):
            self.assertEqual([t.name for t in places.find_place(text, near=(UK,)).towns], ["Leeds"], text)
        self.assertEqual([t.name for t in places.find_place("You work in Croydon. London and York come later.", near=(UK,)).towns], ["Croydon"], "Croydon, London is one of its names")

    def test_a_town_the_desk_does_not_know_does_not_end_the_row(self):
        self.assertEqual([t.name for t in places.find_place("You work in Leeds, Nether Thistleby or York.", near=(UK,)).towns], ["Leeds", "York"])
        self.assertEqual([t.name for t in places.find_place("You work in Boston, St. Louis or Austin.", near=(US,)).towns], ["Boston", "St. Louis", "Austin"])

    def test_the_nearest_one_of_a_row_is_measured(self):
        text = "This job is hybrid. It is based in our Boston, Denver, or New York City office."
        said_so = {"place": {"answer": "hybrid", "quote": "It is based in our Boston, Denver, or New York City office."}}
        for where in ("New York, United States", "United States", "Boston, MA", "Boston, MA; New York, NY"):
            v = shape.decide(person("New York, NY"), job(where, text=text), said_so)
            self.assertEqual((v["list"], v["because"]), ("main", ""), f"{where}: {v['why']}")
        self.assertRegex(shape.decide(person("Miami, FL"), job("United States", text=text), said_so)["why"], "^Boston, Denver or New York City is about [0-9,]+ miles from Miami, FL in a straight line")

    def test_the_town_of_the_listing_stays_when_the_posting_names_it_too(self):
        text = "It is based in Chicago, with a second office close to the river of Washington. It is hybrid."
        said_so = {"place": {"answer": "hybrid", "quote": "It is based in Chicago, with a second office close to the river of Washington."}}
        self.assertEqual(shape.decide(person("Washington DC"), job("Washington, DC", text=text), said_so)["list"], "main")
        self.assertEqual(shape.decide(person("Washington DC"), job("Seattle, WA", text=text), said_so)["list"], "out", "a town that only the listing names")


class Letters(unittest.TestCase):
    """The letters after a town can mean two places, and the town decides which one."""

    def test_ca_is_california_or_canada(self):
        for where, country, place in (("San Francisco, CA", US, "CA"), ("Toronto, CA", "Canada", "ON"), ("Vancouver, CA", "Canada", "BC"),
                                      ("London, CA", "Canada", "ON"), ("Ontario, CA, United States", US, "CA")):
            self.assertEqual(said(where), ([country], [place], ""), where)
        self.assertEqual(said("Nether Thistleby, CA"), ([US, "Canada"], [], ""))
        self.assertEqual((set(said("Richmond, CA")[0]), said("Richmond, CA")[1:]), ({US, "Canada"}, ([], "Richmond")), "both have one")
        self.assertEqual((set(said("Ontario, CA")[0]), said("Ontario, CA")[1:]), ({US, "Canada"}, ([], "Ontario")), "a town in one, a part of the other")

    def test_ga_is_the_state_or_the_country(self):
        for where, country, place in (("Atlanta, GA", US, "GA"), ("Atlanta, Georgia", US, "GA"), ("Tbilisi, GA", "Georgia", "Georgia"),
                                      ("Tbilisi, Georgia", "Georgia", "Georgia"), ("Dublin, GA", US, "GA")):
            self.assertEqual(said(where), ([country], [place], ""), where)
        self.assertEqual(said("Remote, Georgia")[0], [US, "Georgia"])
        self.assertEqual(said("Nether Thistleby, GA")[0], [US])

    def test_letters_without_a_comma_and_two_places_in_one_line(self):
        for where, place in (("Austin TX", "TX"), ("Brisbane QLD", "QLD"), ("St. Louis MO 63101", "MO"), ("Washington DC", "DC")):
            self.assertEqual(said(where)[1:], ([place], ""), where)
        self.assertEqual(said("Head Office HR")[:2], ([], []))
        self.assertEqual((set(said("Boston, MA / London, UK")[0]), said("Boston, MA / London, UK")[1]), ({US, UK}, ["MA", "ENG"]))
        self.assertEqual([decide(city, "Boston, MA / London, UK", country)["list"] for city, country in (("Boston, MA", US), ("London", UK))], ["main"] * 2)

    def test_wa_is_a_state_in_two_countries(self):
        self.assertEqual((said("Seattle, WA"), said("Perth, WA")), (([US], ["WA"], ""), (["Australia"], ["WA"], "")))
        self.assertEqual(said("Vancouver, WA"), ([US], ["WA"], ""))
        self.assertEqual(said("Nether Thistleby, WA"), ([US, "Australia"], [], ""))

    def test_the_letters_of_a_state_are_also_those_of_a_country(self):
        for where, country in (("Berlin, DE", "Germany"), ("Dover, DE", US), ("Hyderabad, IN", "India"), ("Columbus, IN", US), ("Tel Aviv, IL", "Israel"),
                               ("Chicago, IL", US), ("Bogota, CO", "Colombia"), ("Denver, CO", US), ("Sydney, NSW", "Australia"), ("San Juan, PR", US)):
            self.assertEqual((said(where)[0], len(said(where)[1])), ([country], 1), where)


class Home(unittest.TestCase):
    """The town somebody types in Set up is looked up in the same list."""

    def far(self, city: str, country: str = US) -> str:
        return shape.summary(person(city, country))["How far"]

    def test_a_town_on_the_list_is_measured_and_the_page_says_how(self):
        for city, country, near, away in (("M\u00fcnchen", "Germany", "Augsburg, Germany", "Berlin, Germany"),
                                          ("Cologne", "Germany", "Bonn, Germany", "Hamburg"), ("Alexandria, VA", US, "Washington, DC", "Alexandria, LA"),
                                          ("nyc", US, "Newark, NJ", "Boston, MA"), ("6th of October", "Egypt", "Giza, Egypt", "Alexandria, Egypt"),
                                          ("Mansoura", "Egypt", "Talkha, Egypt", "Cairo, Egypt")):
            with self.subTest(city):
                me = person(city, country, distance="60 km")
                self.assertRegex(self.far(city, country), r"^It knows [\d,]+ towns in .* and measures in a straight line, from the middle of one town")
                close, far = (shape.decide(me, job(where)) for where in (near, away))
                self.assertRegex(f"{close['list']}: {close['place']}", r"^main: .*, about \d+ km away in a straight line$")
                self.assertRegex(f"{far['because']}: {far['why']}", rf"^place: .* is about [\d,]+ km from {re.escape(city)} in a straight line$")

    def test_the_number_of_towns_is_the_number_in_the_list(self):
        rows = [line.split("|") for line in towns.FILE.read_text(encoding="utf-8").splitlines() if not line.startswith("#")]
        for country, code in ((US, "US"), (UK, "GB"), ("Kenya", "KE")):
            self.assertIn(f"It knows {sum(row[2] == code for row in rows):,} towns in ", self.far("Nairobi" if code == "KE" else "Leeds" if code == "GB" else "Denver", country))

    def test_a_town_that_is_not_on_the_list_is_said(self):
        self.assertEqual(self.far("Nether Thistleby", UK), "It can't tell how far other towns are from Nether Thistleby yet, so your 20 miles is not used. A job "
                         "anywhere else in the United Kingdom stays on your list, with a note.")
        self.assertEqual(decide("Nether Thistleby", "Leeds, UK", UK)["check"], ["I don't know how far Leeds, UK is from Nether Thistleby."])

    def test_a_town_with_a_shared_name_asks_for_the_state(self):
        self.assertEqual(self.far("Springfield"), "There is more than one Springfield in the United States, so your 20 miles is not used. Add the state, as in "
                         "Springfield, IL. A job anywhere else in the United States stays on your list, with a note.")
        self.assertIn("measures in a straight line", self.far("Springfield, IL"))
        self.assertIn("There is more than one Washington", self.far("Washington"))
        self.assertIn("Add the part of the country, as in Newport, Wales.", self.far("Newport", UK))
        for country, example in ((US, "Springfield, IL"), ("Canada", "Windsor, ON"), ("Australia", "Newcastle, NSW"), (UK, "Newport, Wales")):
            self.assertIn(example, shape.ADD_THE_STATE[country])
            self.assertIn("measures in a straight line", self.far(example, country), "the example has to work")

    def test_the_fields_say_what_the_desk_does(self):
        self.assertEqual(form.HINTS["place.distance"], "In a straight line, not by road.")
        self.assertIn("as in Springfield, IL", form.HINTS["place.city"])

    def test_no_distance_without_the_words_straight_line(self):
        for city, where in (("Leeds", "Bradford, UK"), ("Leeds", "Cardiff, UK")):
            v = decide(city, where, UK)
            self.assertRegex(v["place"] + v["why"], r"about \d+ miles .*in a straight line$")


class TheList(unittest.TestCase):
    """The file itself."""

    def test_every_line_can_be_read(self):
        self.assertGreater(len(towns._LINES), 30_000)
        for n in range(len(towns._LINES)):
            t = towns._town(n)
            if not (t.name and t.people > 0 and -90 <= t.at[0] <= 90 and -180 <= t.at[1] <= 180 and re.fullmatch("[A-Z]{0,3}", t.state)):
                self.fail(towns._LINES[n])

    def test_every_country_somebody_can_pick_has_towns(self):
        for country in shape.COUNTRIES:
            self.assertGreater(towns.how_many(country), 30, country)

    def test_the_credit_the_licence_asks_for_is_there(self):
        first, credits = towns.FILE.read_text(encoding="utf-8").splitlines()[0], (ROOT / "CREDITS.txt").read_text(encoding="utf-8")
        for words in (first, credits):
            self.assertIn("GeoNames", words)
            self.assertIn("https://www.geonames.org/", words)
            self.assertIn("https://creativecommons.org/licenses/by/4.0/", words)
        self.assertIn("changed", credits)

    def test_known_distances_are_right(self):
        for one, other, km in (("London, UK", "Paris, France", 344), ("New York, NY", "Los Angeles, CA", 3936), ("Cairo, Egypt", "Alexandria, Egypt", 180),
                               ("Sydney, NSW", "Perth, WA", 3291)):
            a, b = (places.find_place(name, listing=True).towns[0] for name in (one, other))
            self.assertAlmostEqual(towns.distance(a, b, "km") / km, 1, delta=0.02, msg=one)
            self.assertAlmostEqual(towns.distance(a, b, "km") / towns.distance(a, b, "miles"), 1.609, delta=0.01)

    def test_nobody_is_asked(self):
        with mock.patch("socket.socket", side_effect=AssertionError("it went online")), mock.patch("socket.create_connection", side_effect=AssertionError):
            places.find_place.cache_clear()
            towns.called.cache_clear()
            self.assertEqual(said("Leeds, UK")[1], ["ENG"])

    def test_it_is_quick(self):
        """Thousands of postings name a few hundred places, and even a new place each time has to be quick."""
        me, jobs = person("London", UK), [job(f"Office {n}, London, UK") for n in range(2000)]
        start = time.perf_counter()
        for one in jobs:
            shape.decide(me, one)
        self.assertLess(time.perf_counter() - start, 2)


if __name__ == "__main__":
    unittest.main()
