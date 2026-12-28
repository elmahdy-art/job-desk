"""Checks the starter packs, for free. The list itself is only read here, and no real employer is asked: the ones that get asked are invented.

    python tests/test_packs.py
    python tests/test_packs.py List      one group"""
import datetime
import json
import re
import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import fake_boards  # noqa: E402
import test_page  # noqa: E402
from desk import boards, claude, day, form, packs, profile, shape  # noqa: E402
from test_page import answers  # noqa: E402

FIELDS = [field for field in form.TITLES if field != "Something else"]


def person(field: str = "Design and creative", country: str = "United States", also: tuple = (), employers: tuple = ()) -> dict:
    return profile.load({"work": {"industry": field}, "place": {"country": country, "also": list(also)}, "employers": list(employers)})


class List(unittest.TestCase):
    """What is in packs.json."""

    def test_every_address_is_one_the_desk_can_ask(self):
        for name, address in packs.EMPLOYERS.items():
            with self.subTest(name):
                self.assertEqual(boards.find(address).address, address, "and it is written the way a person would paste it")
        ids = Counter(boards.find(address).id for address in packs.EMPLOYERS.values())
        self.assertEqual([one for one, times in ids.items() if times > 1], [], "nobody is in it under two names")

    def test_every_field_has_a_pack_in_every_country_also_an_empty_one(self):
        self.assertEqual(list(packs.PACKS), ["United States", "United Kingdom", "Egypt"])
        self.assertLessEqual(set(packs.PACKS), set(shape.COUNTRIES))
        for country, fields in packs.PACKS.items():
            self.assertEqual(list(fields), FIELDS, country)
            for field, names in fields.items():
                with self.subTest(country, field=field):
                    self.assertEqual(names, sorted(set(names), key=str.casefold), "each one once, and in no other order than the letters")
                    self.assertLessEqual(set(names), set(packs.EMPLOYERS))
        used = {name for fields in packs.PACKS.values() for names in fields.values() for name in names}
        self.assertEqual(used, set(packs.EMPLOYERS), "everybody in the file is in a pack")

    def test_the_list_stays_small(self):
        self.assertLessEqual(len(packs.EMPLOYERS), 60)
        self.assertLessEqual(max(len(names) for fields in packs.PACKS.values() for names in fields.values()), 8, "one press asks no more than this")

    def test_it_says_which_day_it_was_and_that_it_is_no_advice(self):
        when = json.loads((test_page.ROOT / "desk" / "packs.json").read_text(encoding="utf-8"))["day"]
        for words in (packs.ABOUT, packs.IN_A_CHAT):
            self.assertIn(f"on {day.on(datetime.date.fromisoformat(when))}, on its public job page", words)
            self.assertIn("It is no advice, and the desk has no tie to any of them.", words)

    def test_what_a_visitor_reads_has_no_dashes(self):
        said = [packs.__doc__, packs.ABOUT, packs.IN_A_CHAT, packs.NO_FIELD, packs._ALL["_note"], *packs.EMPLOYERS]
        said += [words for field in FIELDS for country in packs.PACKS for one in packs.offers(person(field, country))["offers"] for words in one.values()
                 if isinstance(words, str)]
        for words in said:
            self.assertNotRegex(words, r"[\u2010-\u2015]| - |\w--\w")


class Offers(unittest.TestCase):
    """What Set up offers to whom."""

    def test_the_field_and_the_countries_pick_the_packs(self):
        got = packs.offers(person("Software and IT", "United Kingdom", ("Egypt",)))
        self.assertEqual([one["name"] for one in got["offers"]], ["Software and IT, United Kingdom", "Software and IT, Egypt"], "the own country comes first")
        for one, country in zip(got["offers"], ("United Kingdom", "Egypt")):
            names = packs.PACKS[country]["Software and IT"]
            self.assertEqual((one["press"], one["left"]), (f"Add these {len(names)}", len(names)))
            self.assertTrue(one["words"].startswith(f"{shape.join(names)}."), one["words"])
            self.assertEqual([board.address for board in packs.of(one["which"])], [packs.EMPLOYERS[name] for name in names])
        self.assertEqual((got["about"], got["none"]), (packs.ABOUT, ""))

    def test_a_short_or_an_empty_pack_says_why(self):
        for country, fields in packs.PACKS.items():
            for field, names in fields.items():
                with self.subTest(country, field=field):
                    one = packs.offers(person(field, country))["offers"][0]
                    self.assertEqual(packs.MOSTLY in one["words"], len(names) <= packs.SHORT)
                    self.assertEqual(one["words"].startswith("Nobody yet."), not names)
                    self.assertEqual(bool(one["press"]), bool(names), "there is no button for nobody")
        nobody = packs.offers(person("Health care", "United Kingdom"))
        self.assertEqual(nobody["about"], "", "nothing is said about employers that are not there")

    def test_a_country_or_a_field_without_a_pack_is_said(self):
        got = packs.offers(person("Teaching", "Germany", ("France",)))
        self.assertEqual((got["about"], got["offers"]), ("", []))
        self.assertIn("There is no starter pack for Germany or France, only for the United States, the United Kingdom and Egypt.", got["none"])
        for field in ("Something else", "Lighthouse keeping"):
            self.assertEqual(packs.offers(person(field)), {"about": packs.NO_FIELD, "offers": [], "none": ""})

    def test_who_is_followed_already_is_not_counted(self):
        names = packs.PACKS["United States"]["Hospitality"]
        some = [packs.EMPLOYERS[name] for name in names]
        other = some[0].replace("https://boards.greenhouse.io/", "https://job-boards.greenhouse.io/")
        self.assertNotEqual(other, some[0], "the same employer by another address")
        for employers, press in (((other,), f"Add the other {len(names) - 1}"), (tuple(some), "On your list")):
            self.assertEqual(packs.offers(person("Hospitality", employers=employers))["offers"][0]["press"], press)
        with fake_boards.played_packs():
            self.assertEqual(packs.offers(person("Health care", "United Kingdom"))["offers"][0]["press"], "Add this one")

    def test_an_employer_of_a_pack_has_its_name_when_nothing_else_gives_it(self):
        """Lever and Ashby give no name, and some postings never say it."""
        name, address = next((name, address) for name, address in packs.EMPLOYERS.items()
                             if boards.written(boards.find(address).name, []) != name and boards.find(address).service in ("lever", "ashby"))
        board = boards.find(address)
        self.assertEqual(boards.called(board, []), name)
        self.assertEqual(boards.called(board, [f"At {board.name.upper()} we care."]), board.name.upper(), "what the employer writes itself comes first")
        self.assertEqual(boards.called(boards.find("https://jobs.lever.co/pellbrook"), []), "Pellbrook")


class Press(test_page.Served):
    """The button, over the same server as the page. The packs are played, like the employers in them."""

    US = "United States: Design and creative"

    def setUp(self):
        super().setUp()
        self.enterContext(fake_boards.played_packs())

    def test_nobody_is_added_or_asked_before_a_press(self):
        got = self.ask("open")
        self.assertEqual((got["answers"]["employers"], got["packs"]), ([], packs.offers(profile.load({}))))
        seen = self.ask("look", answers=answers("sam"))
        self.assertEqual(seen["packs"]["offers"][0]["press"], "Add these 4")
        saved = self.save(answers("sam"))
        self.assertEqual((saved["answers"]["employers"], saved["packs"]), ([], seen["packs"]))
        self.assertEqual(self.four.asked, [])

    def test_one_press_asks_each_of_them_once_and_saves_nothing(self):
        got = self.ask("pack", pack=self.US, have=[])
        self.assertEqual([one["address"] for one in got["employers"]], [packs.EMPLOYERS[name] for name in sorted(packs.EMPLOYERS)])
        self.assertEqual([one["name"] for one in got["employers"]], ["Harrowmere", "Pellbrook", "Quillmarsh Hotels", "Thornwick Foods"])
        self.assertTrue(all(re.fullmatch(r"\d+ open jobs", one["words"]) for one in got["employers"]))
        self.assertEqual(got["said"], "4 employers added. Take out the ones you don't want.")
        self.assertEqual(sorted((service, name) for service, name, _ in self.four.asked),
                         [("ashby", "harrowmere"), ("greenhouse", "thornwick"), ("lever", "pellbrook"), ("workable", "quillmarsh")])
        self.nothing_written()

    def test_who_is_on_the_list_already_is_not_asked_again(self):
        got = self.ask("pack", pack=self.US, have=["greenhouse/thornwick", "lever/pellbrook"])
        self.assertEqual([one["name"] for one in got["employers"]], ["Harrowmere", "Quillmarsh Hotels"])
        self.assertEqual(sorted(name for _, name, _ in self.four.asked), ["harrowmere", "quillmarsh"])
        everybody = [boards.find(address).id for address in fake_boards.ALL]
        self.assertEqual(self.ask("pack", pack=self.US, have=everybody), {"employers": [], "said": "Nobody was added."})
        self.assertEqual(len(self.four.asked), 2)

    def test_one_that_has_moved_since_is_left_out_and_named(self):
        """A pack gets older. An employer that is silent for a moment is still added, one that its service does not know is not."""
        del self.four.jobs["lever"]["pellbrook"]
        with test_page.mock.patch.dict(packs.EMPLOYERS, {"Quillmarsh Hotels": "https://apply.workable.com/broken"}):
            got = self.ask("pack", pack=self.US, have=[])
        self.assertEqual([one["words"] for one in got["employers"]], ["4 open jobs", "Did not answer", "17 open jobs"])
        self.assertEqual(got["said"], "3 employers added. Take out the ones you don't want. "
                                      'Left out: Lever has no job page under the name "pellbrook".')

    def test_the_pause_is_kept_wherever_the_desk_asks(self):
        """On Today, after a press on a pack, and for the morning list in Claude Code. The pause is a short one here."""
        self.four.jobs["lever"]["alder"] = []
        both = ["https://jobs.lever.co/pellbrook", "https://jobs.lever.co/alder"]
        self.save(answers("sam", employers=both))
        lever = {"Pellbrook Care": both[0], "Harrowmere Studio": both[1]}
        with test_page.mock.patch.dict(packs.EMPLOYERS, lever), test_page.mock.patch.object(boards, "PAUSE", 0.3):
            for what, act in {"Today": lambda: self.ask("read"), "a pack": lambda: self.ask("pack", pack=self.US, have=[]),
                              "Claude Code": lambda: claude.run(self.home, ["morning"])}.items():
                with self.subTest(what), fake_boards.watched() as seen:
                    act()
                    starts = sorted(start for service, start, _ in seen if service == "lever")
                    self.assertEqual(len(starts), 2)
                    self.assertGreaterEqual(starts[1] - starts[0], 0.29)   # the clock of this test starts a hair later than the one of the desk

    def test_a_pack_that_is_not_there_is_said(self):
        for which in ("", "United States", "United States: Lighthouse keeping", "Atlantis: Teaching"):
            self.assertIn("does not know this starter pack", self.ask("pack", pack=which, have=[])["problem"])
        self.assertEqual(self.ask("pack", pack="United States: Teaching", have="?")["employers"], [], "an empty one adds nobody")
        self.assertEqual(self.four.asked, [])


class InAChat(unittest.TestCase):
    """The same packs in Claude Code, where the desk prints them and the person says who they want."""

    def test_set_up_prints_the_pack_with_its_addresses(self):
        home = Path(test_page.tempfile.mkdtemp(dir=test_page.THROWAWAY.name))
        self.assertIn(packs.NO_FIELD, claude.run(home, ["setup"])[1])
        profile.save(person("Health care", "United States", ("United Kingdom", "Kenya")), home / "profile.json")
        said = claude.run(home, ["setup"])[1]
        for name in packs.PACKS["United States"]["Health care"]:
            self.assertIn(f"{name} {packs.EMPLOYERS[name]}", said)
        self.assertIn(packs.IN_A_CHAT, said)
        self.assertNotIn(packs.ABOUT, said, "there is nothing to press in a chat")
        self.assertIn(f"Starter pack, Health care, United Kingdom: Nobody yet. {packs.MOSTLY}", said)
        self.assertIn("There is no starter pack for Kenya", said)


if __name__ == "__main__":
    unittest.main()
