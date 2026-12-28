"""Checks the three job sites that want a free key, Adzuna, USAJOBS and Reed, and above all that a key is never seen. It is free, goes nowhere online and
never opens your own .env: this computer plays the sites and the keys, see fake_sites.py. It needs Python and nothing else.

    python tests/test_keys.py
    python tests/test_keys.py Secret      one group
"""
import ast
import base64
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qsl, quote, urlsplit

import test_page
import demo_page
import fake_boards
import fake_sites as fake
import desk as desk_itself
from desk import boards, claude, guard, keys, packs, pay, profile, server, shape, sites
from test_page import ROOT, Served, answers
from test_sites import ASK, later, person

WITH_A_KEY = ("reed", "adzuna", "usajobs")
SECRET = {name: value for name, value in fake.KEYS.items() if name != "ADZUNA_APP_ID"}   # Adzuna writes that one into its links
MINE = ["himalayas", "jobicy", "adzuna", "usajobs"]   # what somebody like Sam can tick
US, UK = "United States", "United Kingdom"


def ways_to_write(value: str) -> set:
    """A key the way it can stand in a file, an address or a page."""
    return {value.casefold(), quote(value, safe="").casefold(), json.dumps(value)[1:-1].casefold(), base64.b64encode(f"{value}:".encode()).decode().casefold()}


def seen_in(words: str) -> list[str]:
    """The names of the keys that are in these words. Never the keys themselves, not even here."""
    return [name for name, value in SECRET.items() if any(way in words.casefold() for way in ways_to_write(value))]


class File(unittest.TestCase):
    """The five settings in .env."""

    def setUp(self):
        self.file = Path(tempfile.mkdtemp(dir=test_page.THROWAWAY.name)) / ".env"
        self.enterContext(mock.patch.object(desk_itself, "SETTINGS", self.file))
        self.enterContext(mock.patch.object(desk_itself, "GIVEN", {}))

    def test_a_key_counts_as_soon_as_it_is_there_and_as_soon_as_it_changes(self):
        self.assertEqual((keys.missing("reed"), keys.there("nhs"), keys.missing("adzuna")), (["REED_KEY"], True, ["ADZUNA_APP_ID", "ADZUNA_APP_KEY"]))
        for value in ("first", "second"):
            self.file.write_text(f"REED_KEY={value}\n", encoding="utf-8")
            self.assertEqual((keys.of("reed"), keys.there("reed"), keys.there("usajobs")), ({"REED_KEY": value}, True, False))
        self.file.unlink()
        self.assertEqual((keys.of("reed"), keys.there("reed")), ({}, False))

    def test_the_file_wins_over_the_environment(self):
        """The page tells people to change the file, so a change there has to count."""
        with mock.patch.object(desk_itself, "GIVEN", {"REED_KEY": "from outside"[:4], "USAJOBS_KEY": "outside"}):
            self.assertEqual(keys.of("reed"), {"REED_KEY": "from"})
            self.file.write_text("REED_KEY=file\nUSAJOBS_KEY=\nUSAJOBS_EMAIL=a@example.org\n", encoding="utf-8")
            self.assertEqual((keys.of("reed"), keys.of("usajobs")), ({"REED_KEY": "file"}, {"USAJOBS_KEY": "outside", "USAJOBS_EMAIL": "a@example.org"}))

    def test_a_file_that_any_program_wrote_can_be_read(self):
        words = "# my keys\r\n  REED_KEY = 'abc-1'\r\nADZUNA_APP_ID=\"12ab\"\r\nnothing\r\n#USAJOBS_KEY=no\r\n"
        for how in ("utf-8", "utf-8-sig", "utf-16"):
            self.file.write_bytes(words.encode(how))
            self.assertEqual((keys.of("reed"), keys.of("adzuna"), keys.of("usajobs")), ({"REED_KEY": "abc-1"}, {"ADZUNA_APP_ID": "12ab"}, {}), how)
        self.file.write_bytes(b"REED_KEY=abc\n\xff\xfe\x81")
        self.assertEqual(keys.of("reed"), {"REED_KEY": "abc"})
        self.file.unlink()
        self.file.mkdir()
        self.assertFalse(keys.there("reed"), "a folder with that name is no reason to stop")

    def test_what_cant_be_a_key_is_none(self):
        """It would break the question, and an error could say where."""
        for name, value in (("REED_KEY", "two words"), ("REED_KEY", "caf\u00e9"), ("REED_KEY", "a\tb"), ("USAJOBS_EMAIL", "no mail"), ("USAJOBS_EMAIL", "nomail"), ("REED_KEY", "x" * 301)):
            self.file.write_text(f"{name}={value}\n", encoding="utf-8")
            site = "reed" if name == "REED_KEY" else "usajobs"
            self.assertEqual((name in keys.missing(site), keys.begun(site)), (True, True), value)
        self.file.write_text("REED_KEY=\nADZUNA_APP_ID=''\n", encoding="utf-8")
        self.assertEqual((keys.begun("reed"), keys.begun("adzuna")), (False, False), "a line with nothing behind it is no key yet")

    def test_a_key_is_known_in_every_way_it_can_come_back(self):
        """As it is, the way an address or a page writes it, and the way it goes out to Reed."""
        key, mine = "k+1/&<z", {"REED_KEY": "k+1/&<z", "ADZUNA_APP_ID": "9f3a"}
        for way in (key, key.upper(), quote(key, safe=""), "k+1/&amp;&lt;z", base64.b64encode(f"{key}:".encode()).decode()):
            self.assertTrue(keys.repeats({"title": f"Staff Nurse {way}", "spots": [{"words": ""}]}, mine) and keys.repeats({"title": "", "spots": [{"words": way}]}, mine), way)
        self.assertFalse(keys.repeats({"title": "Staff Nurse k 1", "url": "https://www.adzuna.com/land/ad/1?utm_source=9f3a"}, mine))

    def test_no_program_that_the_desk_starts_gets_a_key(self):
        """They come out of the file or out of the environment, and are in the environment of nobody afterwards."""
        self.file.write_text("REED_KEY=fromfile\nJOBDESK_MODEL=a-model\n", encoding="utf-8")
        words = ("import json, os, subprocess, sys, desk; from desk import keys; child = subprocess.run([sys.executable, '-c', 'import json, os; print(json.dumps(dict(os.environ)))'],"
                 " capture_output=True, text=True).stdout; print(json.dumps([[name for name in desk.SITE_KEYS if name in os.environ or name in json.loads(child)],"
                 " os.environ['JOBDESK_MODEL'], keys.there('reed'), keys.there('adzuna'), desk.SETTINGS.unlink(), keys.there('reed')]))")
        given = {name: value for name, value in os.environ.items() if name != "JOBDESK_MODEL"} | {"JOBDESK_ENV": str(self.file), "ADZUNA_APP_ID": "outside", "ADZUNA_APP_KEY": "outside"}
        got = subprocess.run([sys.executable, "-B", "-c", words], cwd=ROOT, env=given, capture_output=True, text=True, timeout=60)
        self.assertEqual((got.stdout.strip(), got.stderr), ('[[], "a-model", true, true, null, false]', ""), "and one that is taken out of the file is gone")

    def test_the_example_names_all_of_them_and_where_each_comes_from(self):
        example = (ROOT / ".env.example").read_text(encoding="utf-8")
        for name in desk_itself.SITE_KEYS:
            self.assertRegex(example, rf"(?m)^{name}=$")
        for site in WITH_A_KEY:
            self.assertIn(sites.SITES[site].key, example)
        self.assertEqual({name for some in keys.NEEDED.values() for name in some}, set(desk_itself.SITE_KEYS))
        self.assertEqual({site for site, it in sites.SITES.items() if it.key}, set(keys.NEEDED))
        self.assertIn(".env", (ROOT / ".gitignore").read_text(encoding="utf-8").split(), "the page says that git ignores it")

    def test_a_file_with_a_hidden_ending_is_named_and_kept_as_close(self):
        """Notepad likes to write .env.txt. Nothing in it counts, and the keys in it are as secret as in the other one."""
        self.file.with_name(".env.txt").write_text("REED_KEY=abc\n", encoding="utf-8")
        self.assertFalse(keys.there("reed"))
        self.assertTrue(sites.how_to("reed")["lines"][0][0]["words"].startswith("There is a file called .env.txt in the desk's folder."))
        self.file.write_text("REED_KEY=abc\n", encoding="utf-8")
        self.assertNotIn(".env.txt", json.dumps(sites.how_to("reed")))
        for name in (".env", ".env.txt", ".ENV.TXT", ".env.bak", ".env.example"):
            self.assertEqual(guard.refuse("Read", {"file_path": str(ROOT / name)}), "" if name == ".env.example" else guard.NOT_THIS_FILE, name)
        self.assertEqual((ROOT / ".gitignore").read_text(encoding="utf-8").split()[:3], [".env", ".env.*", "!.env.example"])

    def test_no_test_and_no_demo_ever_opens_the_real_one(self):
        """The played services come before the desk in every file, and they put another file in its place. Tried once with bait in a copy of the folder."""
        ours = {file.stem for folder in ("tests", ".") for file in (ROOT / folder).glob("*.py")} | {"desk", "samples"}
        for file in (ROOT / "tests").glob("test_*.py"):
            first = [name for one in ast.parse(file.read_text(encoding="utf-8")).body if isinstance(one, (ast.Import, ast.ImportFrom))
                     for name in ([one.module] if isinstance(one, ast.ImportFrom) else [alias.name for alias in one.names]) if name.partition(".")[0] in ours - {"chrome", "break_it"}]
            self.assertIn(first[0], ("fake_boards", "test_page"), file.name)
        copy = Path(tempfile.mkdtemp(dir=test_page.THROWAWAY.name)) / "job-desk"
        shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns(".venv", ".git", ".env", "my_desk", "__pycache__", "docs"))
        (copy / ".env").write_text("REED_KEY=bait\nJOBDESK_BAIT=bait\n", encoding="utf-8")
        words = "import sys; sys.path[:0] = ['tests', '.']; import {}; import os, desk; from desk import keys; print(desk.ROOT.name, keys.there('reed'), os.getenv('JOBDESK_BAIT'))"
        for first, said in (("test_page", "job-desk False None"), ("fake_boards", "job-desk False None"), ("desk", "job-desk True bait"), ("desk, fake_boards", "job-desk False bait")):
            got = subprocess.run([sys.executable, "-B", "-c", words.format(first)], cwd=copy, env={name: value for name, value in os.environ.items() if name != "JOBDESK_ENV"},
                                 capture_output=True, text=True, timeout=60)
            self.assertEqual(got.stdout.strip(), said, f"{first}: {got.stderr[-400:]}")


class Offered(Served):
    """Who can tick them, what stands beside them, and what is said without a key."""

    def board(self, me: dict, look: bool = False) -> dict:
        profile.save(me, self.file)
        return self.ask("search" if look else "board")

    def row(self, page: dict, site: str) -> dict:
        return next(one for one in page["sites"] if one["id"] == site)

    def test_who_is_offered_which(self):
        for country in shape.COUNTRIES:
            for ways in (["remote"], ["hybrid"], ["on site"]):
                me = person("sam", place={"country": country, "city": "", "ways": ways, "also": []})
                office = ways != ["remote"]
                want = [site for site, suits in (("reed", country == UK and office), ("adzuna", country in ("Australia", "Brazil", "Canada", "France", "Germany", "India", UK, US) and office),
                                                 ("usajobs", country == US)) if suits]
                self.assertEqual([site for site in sites.offered(me) if site in WITH_A_KEY], want, (country, ways))

    def test_nobody_gets_a_tick_that_they_did_not_make(self):
        """Also when the key is there, because a tick sends the titles and the town, and at USAJOBS the mail address."""
        self.four.give(*WITH_A_KEY)
        for who in ("sam", "grace"):
            self.assertFalse(set(sites.ticked(person(who))) & set(WITH_A_KEY), who)
        self.board(person("sam"), look=True)
        self.assertEqual({site for site, _, _ in self.four.sites.asked}, {"himalayas", "jobicy"})
        got = self.ask("tick", site="adzuna", on=True)
        self.assertEqual((got["said"], profile.load(self.file)["search"]["sites"]), ("The next look asks Adzuna too.", ["himalayas", "jobicy", "adzuna"]))
        self.assertEqual(self.row(got["page"], "usajobs")["on"], False)

    def test_without_its_key_a_site_cant_be_ticked(self):
        page = self.board(person("sam"))
        for site in ("adzuna", "usajobs"):
            row = self.row(page, site)
            self.assertEqual((row["on"], row["can"], row["words"]), (False, False, "Needs a key"))
            got = self.ask("tick", site=site, on=True)
            self.assertEqual(got["refused"], f"Nothing is saved, because {sites.SITES[site].name} needs a key first, and there is none in .env.")
        self.assertNotIn("sites", profile.load(self.file)["search"])
        self.assertEqual((self.row(page, "jobicy")["can"], self.row(page, "jobicy")["key"]), (True, None))
        self.four.give("adzuna")
        row = self.row(self.ask("board"), "adzuna")
        self.assertEqual((row["on"], row["can"], row["words"], row["key"]), (False, True, "", None), "and it counts as soon as the page is loaded again")

    def test_the_row_says_how_to_get_one(self):
        page = self.board(person(place={"also": [US]}))
        for site, about in (("reed", "Its terms come with the key, and nobody has read them for this desk."), ("adzuna", "no payment details are needed"),
                            ("usajobs", "Its form asks for your name, your mail address, a phone number and a company or agency, and the key comes by mail.")):
            how, name = self.row(page, site)["key"], sites.SITES[site].name
            self.assertTrue(how, name)
            lines = ["".join(piece["words"] for piece in line) for line in how["lines"]]
            self.assertEqual(how["name"], "Get your free key")
            self.assertEqual(lines[0], f"{name} gives everybody a free key of their own. Sign up on its page for developers, put the key into the file .env in the desk's folder, load this page "
                                       "again and tick the box. The file .env.example shows how that looks.")
            self.assertIn(about, lines[1])
            self.assertEqual(lines[2], f"The key stays in that file. git ignores it, and the desk gives it to nobody but {name}.")
            self.assertEqual([piece["url"] for line in how["lines"] for piece in line if piece["url"]], [sites.SITES[site].key])
            self.assertTrue(sites.SITES[site].key.startswith("https://"))

    def test_half_a_key_says_what_is_missing(self):
        me = person("sam")
        for given, words in (({"ADZUNA_APP_ID": "ab12"}, "ADZUNA_APP_KEY is not in .env yet, or what is there can't be right."),
                             ({"USAJOBS_KEY": "k", "USAJOBS_EMAIL": "me at home"}, "USAJOBS_EMAIL is not in .env yet, or what is there can't be right.")):
            self.four.give(**given)
            site = "adzuna" if "ADZUNA_APP_ID" in given else "usajobs"
            row = self.row(self.board(me), site)
            self.assertEqual((row["key"]["lines"][0][0]["words"], row["can"]), (words, False))
            self.assertNotIn("me at home", json.dumps(self.ask("board")))

    def test_a_tick_whose_key_is_gone_stays_and_nobody_is_asked(self):
        me = person("sam", ticks=["himalayas", "adzuna"])
        self.four.give("adzuna")
        found = self.board(me, look=True)
        self.assertTrue(any("Adzuna" in piece["words"] for job in found["fits"]["jobs"] for piece in job["line"]))
        self.four.take()
        self.four.sites.asked.clear()
        page, row = self.ask("search"), None
        row = self.row(page, "adzuna")
        self.assertEqual({site for site, _, _ in self.four.sites.asked}, {"himalayas"})
        self.assertIn("You ticked Adzuna, and its key is not in .env any more, so nobody asks it. Put the key back there, or take the tick away on the Job board.", page["notes"])
        self.assertEqual((row["on"], row["can"], row["words"], bool(row["key"])), (True, True, "Needs a key", True), "the tick is there, and it can be taken away")
        self.assertFalse(any("Adzuna" in piece["words"] for job in page["fits"]["jobs"] for piece in job["line"]))
        self.assertIn(page["notes"][-1], self.ask("today")["notes"])
        self.assertEqual(profile.load(self.file)["search"]["sites"], ["himalayas", "adzuna"])
        self.save(answers("sam", name="Ada") | {"search": {"mind": "no"}})
        self.assertEqual(profile.load(self.file)["search"]["sites"], ["himalayas", "adzuna"], "a save in Set up keeps it too")
        self.four.give("adzuna")
        self.assertEqual(self.ask("search")["notes"][:1], [note for note in self.ask("board")["notes"] if note.startswith("The desk did not get to")])
        self.four.take()
        got = self.ask("tick", site="adzuna", on=False)
        self.assertEqual((got["said"], self.row(got["page"], "adzuna")["can"]), ("Adzuna is not asked any more.", False))

    def test_when_every_ticked_site_has_lost_its_key(self):
        page = self.board(person("sam", ticks=["adzuna", "usajobs"]))
        self.assertEqual((page["moment"], page["empty"]), ("nobody", "No job site that you ticked has its key, so there is nobody to ask."))
        self.assertIn("You ticked Adzuna and USAJOBS, and their keys are not in .env any more, so nobody asks them. Put the keys back there, or take the ticks away on the Job board.", page["notes"])
        self.assertEqual(self.ask("today")["empty"], "No job site that you ticked on the Job board has its key, so there is nobody to ask.")
        self.assertIn("No job site that you ticked on the Job board has its key, so Today stays empty.", self.save(answers("sam") | {"search": {"mind": "no"}})["words"])
        self.assertEqual(dict(self.ask("open")["lines"])["Whose jobs it reads"], "Nobody's yet. No job site that you ticked has its key, so Today stays empty.")

    def test_somebody_whose_country_only_they_cover_is_told_so(self):
        first = "Without a key the desk only finds remote jobs for you. "
        both = "Adzuna and USAJOBS have the jobs around Washington DC, and each of them gives you a free key."
        self.assertEqual(self.board(person("sam"))["notes"], [first + both])
        self.assertIn(first + both, self.ask("today")["notes"])
        for change, words in (({"city": "", "also": []}, first + both.replace("around Washington DC", "in the United States")),
                              ({"ways": ["on site"], "also": []}, "Without a key the desk finds no jobs for you. " + both),
                              ({"country": "Canada", "city": "Toronto, ON", "also": []}, first + "Adzuna has the jobs around Toronto, ON, and it gives you a free key."),
                              ({"ways": ["remote"]}, ""), ({"country": "Germany", "city": "Hamburg", "also": [US]}, "")):
            self.assertEqual(sites.note(person("sam", place=change)), words, change)
        self.four.give("usajobs")
        self.assertEqual(sites.note(person("sam")), "USAJOBS has the jobs around Washington DC, and your key for it is there. Tick it, and the next look asks for them.")
        self.assertEqual(self.board(person("sam", ticks=["himalayas", "usajobs"]))["notes"], [], "with a key and a tick there is nothing left to say")
        self.four.take()
        self.assertIn(first + both, self.board(person("sam", ticks=["himalayas", "usajobs"]))["notes"], "a tick without its key finds nothing either")

    def test_the_panel_in_set_up_says_it_too(self):
        lines = shape.summary(person("sam"))
        self.assertEqual(lines["Job sites that suit your answers"], "Himalayas, Jobicy, Adzuna and USAJOBS. You tick them on the Job board. Adzuna and USAJOBS need a free key first.")
        self.assertEqual(lines["Never goes to a job site"], "Your name, your pay, your private answers, your tracker and your memory.")
        self.four.give("usajobs")
        lines = shape.summary(person("sam", ticks=["usajobs"], reader={"model": "claude", "most_per_day": 0}))   # with that limit no real posting goes to an AI
        self.assertTrue(lines["Job sites that suit your answers"].endswith("Adzuna needs a free key first."))
        self.assertEqual(lines["Leaves your computer"], "USAJOBS gets your titles, some of the names close to them, Washington DC, District of Columbia and 15 miles. It also gets your mail address, because "
                                                        "it asks for one. When you press the button under \"Try your AI\", the 27 invented postings go to Anthropic, with your "
                                                        "key, and none of your answers do.")
        self.assertEqual(lines["Never goes to a job site"], "Your pay, your private answers, your tracker and your memory. Your name only when it is in your mail address, which USAJOBS gets.")

    def test_usajobs_says_who_most_of_its_jobs_are_for(self):
        """By its own guide the search for everybody is the one for citizens. The desk asks nobody about that."""
        self.assertIn("Most of them are only for citizens of the United States.", self.row(self.board(person("sam")), "usajobs")["about"])
        self.assertIn("Job desk has nothing to do with the US government.", sites.SITES["usajobs"].credit)
        self.assertNotRegex(json.dumps([sites.questions("usajobs", sites.search(person("sam"))), profile.PARTS]), "(?i)citizen")


class TheyHear(unittest.TestCase):
    """What each of them is asked. Nothing is asked here."""

    def test_the_exact_questions(self):
        sam, grace = sites.search(person("sam", work={"titles": ["Senior Graphic Designer"]})), sites.search(person(work={"titles": ["Staff Nurse"]}))
        self.assertEqual([one.address for one in sites.questions("adzuna", sam)][:2] + [sites.questions("adzuna", grace)[0].address], [
            "https://api.adzuna.com/v1/api/jobs/us/search/{page}?title_only=Graphic%20Designer&where=Washington%20DC&distance=25&results_per_page=50&sort_by=date",
            "https://api.adzuna.com/v1/api/jobs/ca/search/{page}?title_only=Graphic%20Designer&results_per_page=50&sort_by=date",
            "https://api.adzuna.com/v1/api/jobs/gb/search/{page}?title_only=Staff%20Nurse&where=Manchester&distance=17&results_per_page=50&sort_by=date"])
        everybody = "HiringPath=public&ResultsPerPage=500&SortField=openingdate&SortDirection=desc"
        asked = [one.address for one in sites.questions("usajobs", sam)]
        self.assertEqual((asked[0], asked[-1], len(asked)), (
            f"https://data.usajobs.gov/api/search?PositionTitle=Graphic%20Designer&LocationName=Washington%20DC%2C%20District%20of%20Columbia&Radius=15&{everybody}",
            f"https://data.usajobs.gov/api/search?RemoteIndicator=True&{everybody}", 5))
        self.assertEqual(sites.questions("reed", grace)[0].address, "https://www.reed.co.uk/api/1.0/search?keywords=Staff%20Nurse&locationName=Manchester&distanceFromLocation=10&resultsToTake=100")
        for country, letters in (("Australia", "au"), ("Germany", "de"), ("France", "fr"), ("India", "in"), ("Brazil", "br")):
            who = sites.search(person("sam", place={"country": country, "city": "", "also": []}))
            self.assertTrue(sites.questions("adzuna", who)[0].address.startswith(f"{ASK['adzuna']}{letters}/search/"))
        self.assertEqual(sites.questions("adzuna", sites.search(person("omar"))), [], "nobody is asked for a country it does not have")

    def test_the_town_is_written_the_way_usajobs_writes_it(self):
        for city, words in (("Atlanta", "Atlanta, Georgia"), ("Washington DC", "Washington DC, District of Columbia"), ("Washington, DC", "Washington DC, District of Columbia"),
                            ("Springfield, IL", "Springfield, Illinois"), ("Portland, Maine", "Portland, Maine"), ("St. Louis, MO", "St. Louis, Missouri"), ("Springfield", "Springfield"),
                            ("Little Snoring", "Little Snoring"), ("Little Snoring, TX", "Little Snoring, Texas")):
            who = sites.search(person("sam", place={"city": city}))
            self.assertEqual((sites.exact("usajobs", who)[-2:], dict(parse_qsl(urlsplit(sites.questions("usajobs", who)[0].address).query))["LocationName"]), ([words, "15 miles"], words))
        who = sites.search(person("sam", place={"city": ""}))
        self.assertFalse(any("LocationName" in one.address or one.remote for one in sites.questions("usajobs", who)), "without a town it sends the work from home by itself")

    def test_never_more_than_ten_and_the_most_important_ones_first(self):
        me = person("sam")
        who = sites.search(me)
        asked = [(dict(parse_qsl(urlsplit(one.address).query))["title_only"], one.country) for one in sites.questions("adzuna", who)]
        self.assertEqual(asked, [(name, country) for country in (US, "Canada") for name in ("Publication Designer", "Brand Designer", "Graphic Designer")]
                         + [(name, US) for name in ("Editorial Designer", "Branding Designer", "Visual Designer", "Layout Artist")], "the titles, then one close name for each of them, and at home first")
        for site in WITH_A_KEY:
            for some in (me, person(), person(place={"also": [US, "Canada", "France"]})):
                self.assertLessEqual(len(sites.questions(site, sites.search(some))), 10)
                self.assertEqual(sites.LIMITS[site].all, 10)
        names = {name for one in sites.questions("usajobs", who) for name in one.names}
        self.assertEqual((len(sites.questions("usajobs", who)), "remote work" in names), (10, True), "a place is kept for the work from home")

    def test_the_words_before_the_look_leave_out_what_is_never_asked(self):
        who = sites.search(person("sam"))
        for site, never in (("adzuna", {"Identity Designer", "Communication Designer", "Desktop Publisher", "Graphic Artist"}), ("usajobs", {"Desktop Publisher", "Graphic Artist"})):
            self.assertEqual({*who.own, *who.close} - set(sites.exact(site, who)), never)
            self.assertIn("your titles, some of the names close to them", sites.gets(site, who))
        many = sites.search(person("sam", work={"titles": [f"Florist {word}" for word in "one two three four five six seven eight nine ten eleven twelve".split()]}, place={"also": []}))
        self.assertIn("It gets some of your titles, Washington DC, 25 km", sites.gets("adzuna", many))
        self.assertEqual(len(sites.exact("adzuna", many)), 10 + 3)
        far = sites.search(person("sam", work={"titles": ["Graphic Designer", "Editor", "Florist", "Printer", "Curator"]}, place={"also": ["Canada", "France", "Germany"]}))
        self.assertEqual(sites.exact("adzuna", far)[5:], ["Washington DC", "25 km", "the United States", "Canada"], "ten questions are over before France and Germany")
        self.assertIn("Washington DC, 25 km, the United States and Canada.", sites.gets("adzuna", far))

    def test_two_people_who_differ_in_what_is_private_get_the_same_words(self):
        """Letter for letter, in the questions and in every sentence about them."""
        private = {"pay": {"lowest": 91234, "show_unposted": False}, "deal_breakers": {"degree": "rule out", "licence": "rule out", "permit": "rule out"}}
        for who, also in (("grace", [US]), ("grace", [])):
            one, other = (person(who, place={"also": also, "ways": list(shape.WAYS)}, ticks=[*WITH_A_KEY], **change) for change in (private, {"pay": {"lowest": 0, "show_unposted": True}, "deal_breakers": {}}))
            said = [json.dumps([[sites.questions(site, sites.search(me)), sites.gets(site, sites.search(me)), sites.exact(site, sites.search(me)), sites.how_to(site)] for site in WITH_A_KEY]
                               + [sites.note(me), sites.stays(me), sites.stays_here(me), sites.panel(me, "", ""), sites.left_out(me)]) for me in (one, other)]
            self.assertEqual(said[0], said[1])
            self.assertNotIn("91234", said[0])

    def test_the_addresses_are_their_own_and_safe(self):
        self.assertEqual({site: urlsplit(ASK[site])[:2] for site in WITH_A_KEY},
                         {"reed": ("https", "www.reed.co.uk"), "adzuna": ("https", "api.adzuna.com"), "usajobs": ("https", "data.usajobs.gov")})
        self.assertEqual({country: urlsplit(home)[:3] for country, home in sites.ADZUNA.items()}, {
            US: ("https", "www.adzuna.com", "/"), UK: ("https", "www.adzuna.co.uk", "/"), "Canada": ("https", "www.adzuna.ca", "/"), "Australia": ("https", "www.adzuna.com.au", "/"),
            "Germany": ("https", "www.adzuna.de", "/"), "France": ("https", "www.adzuna.fr", "/"), "India": ("https", "www.adzuna.in", "/"), "Brazil": ("https", "www.adzuna.com.br", "/")})


class TheirShapes(unittest.TestCase):
    """One job from each of them. Their answers are made from their documents."""

    @staticmethod
    def adzuna(*words, country: str = US, **more) -> dict:
        return sites._adzuna(fake.adzuna(*words, **more), sites.Question("", 1, country=country))

    @staticmethod
    def usajobs(*words, asked_remote: bool = False, **more) -> dict:
        return sites._usajobs(fake.usajobs(*words, **more), sites.Question("", 1, remote=asked_remote))

    @staticmethod
    def reed(*words, **more) -> dict:
        return sites._reed(fake.reed(*words, **more), sites.Question("", 1))

    def test_a_job_from_adzuna(self):
        raw = fake.adzuna(" Senior <strong>Graphic</strong> Designer ", days=3, pay=(88000, 99000))
        job = sites._adzuna(raw, sites.Question("", 1, country=US))
        self.assertEqual((job["title"], job["employer"], job["url"], job["there"]), ("Senior Graphic Designer", "Larkspur Museum", raw["redirect_url"], "https://www.adzuna.com/"),
                         "the title leads to the address the way it came, and the name to the site of that country")
        self.assertEqual((job["full"], job["closes"], job["posted"]), (False, "", fake.day(3)))
        v = shape.decide(person("sam"), job)
        self.assertEqual((v["list"], v["place"], v["kind"], v["pay"], v["check"]), ("main", "Washington, District of Columbia", "Full time", "$88,000 to $99,000 a year", []))
        for time, kind, words in ((None, "permanent", "Permanent"), ("part_time", "contract", "Part time and contract work"), (None, "contract", "Contract work"), (None, None, "")):
            v = shape.decide(person("sam"), self.adzuna("Brand Designer", time=time, kind=kind))
            self.assertEqual((v["kind"], bool(v["check"])), (words, not words))
        nobody = self.adzuna("Brand Designer", employer="")
        self.assertEqual(nobody["employer"], "")
        for odd in ({"redirect_url": "http://www.adzuna.com/x"}, {"redirect_url": None}, {"redirect_url": "javascript:alert(1)"}):
            self.assertEqual(self.adzuna("Brand Designer", **odd)["url"], "")
        self.assertEqual(self.adzuna("Nurse", country="Brazil")["there"], "https://www.adzuna.com.br/")

    def test_a_guess_at_the_pay_is_no_pay(self):
        me = person("sam", pay={"show_unposted": False})
        for flag, posted in (("0", True), (0, True), ("1", False), (1, False), (True, False), (None, False)):
            job = self.adzuna("Brand Designer", pay=(90000, 95000), salary_is_predicted=flag)
            v = shape.decide(me, job)
            self.assertEqual((v["because"], v["pays"]), ("", "$90,000 to $95,000 a year") if posted else ("pay", ""), flag)
        self.assertEqual(shape.decide(person("sam"), self.adzuna("Brand Designer", pay=(90000, 95000), guess=True))["pay"], "No pay found")
        said = self.adzuna("Brand Designer", pay=(90000, 95000), guess=True, text="We pay $83,000 a year and...")
        self.assertEqual(shape.decide(me, said)["pays"], "$83,000 a year", "what the posting itself says still counts")

    def test_pay_without_a_period(self):
        def paid(job: dict) -> tuple | None:
            got = pay.read(job["stated"])
            return got and (got["low"], got["high"], got["currency"], got["per"])

        for country, amounts, want in ((US, (50000, 60000), (50000, 60000, "USD", "year")), ("Germany", (52000, 52000), (52000, 52000, "EUR", "year")), (US, (21.5, 25), (21.5, 25, "USD", "hour")),
                                       (US, (900, 1200), (900, 1200, "USD", None)), ("India", (400000, 600000), (400000, 600000, "INR", None)), ("Brazil", (12000, 12000), (12000, 12000, "BRL", None))):
            self.assertEqual(paid(self.adzuna("Designer", pay=amounts, country=country)), want, "where nobody says it and it could be two things, the desk says that it does not know")
        for amounts, want in (((33000, 37000), (33000, 37000, "GBP", "year")), ((12.5, 14), (12.5, 14, "GBP", "hour")), ((350, 400), (350, 400, "GBP", None)), ((None, None), None)):
            self.assertEqual(paid(self.reed("Nurse", pay=amounts)), want)
        for given, want in ((("92108", "119746", "PA"), (92108, 119746, "USD", "year")), (("41.50", "52.10", "PH"), (41.5, 52.1, "USD", "hour")), (("3000", "4000", "BW"), (1500, 2000, "USD", "week")),
                            (("0", "0", "WC"), None), (("50000", "60000", "SY"), (50000, 60000, "USD", None)), (("a lot", None, "PA"), None), (None, None)):
            self.assertEqual(paid(self.usajobs("Clerk", pay=given)), want, given)

    def test_an_announcement_from_usajobs(self):
        job = self.usajobs("GRAPHIC DESIGNER", days=3, closes=5)
        self.assertEqual((job["employer"], job["posted"], job["closes"], job["full"]), ("Bureau of River Charts", fake.day(3), fake.day(-5), True))
        self.assertRegex(job["url"], r"^https://www\.usajobs\.gov/job/\d+$")
        self.assertIn("You check the drawings of others.", job["text"])
        v = shape.decide(person("sam"), job)
        self.assertEqual((v["list"], v["place"], v["kind"], v["check"]), ("main", "Washington, District of Columbia", "Full time", []))
        for kind, schedule, words in (("Term", "Full-time", "Full time and contract work"), ("Temporary", "Part-time", "Part time and temporary"), ("Internships", "Full-time", "Full time and an internship"),
                                      ("Permanent", "Multiple Schedules", "Multiple Schedules, Permanent")):
            self.assertEqual(shape.decide(person("sam", kinds={"goal": list(shape.KINDS), "for_now": []}), self.usajobs("Graphic Designer", kind=kind, schedule=schedule))["kind"], words)
        bare = fake.usajobs("Graphic Designer")
        del bare["MatchedObjectDescriptor"]["UserArea"]
        self.assertFalse(sites._usajobs(bare, sites.Question("", 1))["full"], "without the duties it is no whole posting, so nobody reads it")

    def test_work_from_home_is_said_by_the_job_itself(self):
        def place(job: dict) -> str:
            return shape.decide(person("sam", place={"also": []}), job)["place"]

        self.assertEqual(place(self.usajobs("Graphic Designer", remote=True)), "Remote in the United States")
        self.assertEqual(place(self.usajobs("Graphic Designer", asked_remote=True)), "Washington, District of Columbia", "when a site does not listen to the question, not every job is remote")
        silent = fake.usajobs("Graphic Designer")
        del silent["MatchedObjectDescriptor"]["UserArea"]["Details"]["RemoteIndicator"]
        self.assertEqual([place(sites._usajobs(silent, sites.Question("", 1, remote=remote))) for remote in (True, False)], ["Remote in the United States", "Washington, District of Columbia"])
        only = person("sam", place={"ways": ["on site"], "also": []})
        self.assertEqual(shape.decide(only, self.usajobs("Graphic Designer", remote=True))["why"], "It is remote, and you asked for on site")

    def test_a_job_from_reed(self):
        job = self.reed("Staff Nurse", days=2, closes=20)
        self.assertEqual((job["posted"], job["closes"], job["full"]), (fake.day(2), fake.day(-20), False))
        self.assertRegex(job["url"], r"^https://www\.reed\.co\.uk/jobs/staff-nurse/\d+$")
        v = shape.decide(person(pay={"show_unposted": True}), job)
        self.assertEqual((v["list"], v["kind"], v["check"]), ("main", "", []), "it never says the kind, so that is said once for the site and not for each job")
        self.assertIn("does not say what kind of job it is", sites.SITES["reed"].lacks)
        self.assertEqual(shape.decide(person(pay={"show_unposted": True}), self.reed("Staff Nurse", text="A part time role in..."))["kind"], "Part time")
        for odd in ("31.12.2026", "", None, "45/45/2026"):
            self.assertEqual((self.reed("Nurse", date=odd)["posted"], self.reed("Nurse", expirationDate=odd)["closes"]), ("", ""), odd)

    def test_the_map_is_surer_than_the_name_of_a_town(self):
        """Newcastle in Staffordshire is not the one on the Tyne, and a town the desk does not know has a place now."""
        sam, grace = person("sam", place={"also": []}), person(place={"distance": "40 miles"}, pay={"show_unposted": True})
        here = self.adzuna("Staff Nurse", area=("UK", "West Midlands", "Staffordshire", "Newcastle"), at=(53.01, -2.23), country=UK)
        self.assertEqual(shape.decide(grace, here)["place"], "Newcastle, Staffordshire, about 33 miles away in a straight line")
        far = self.adzuna("Brand Designer", area=("US", "Virginia", "Alder County", "Alderwick"), at=(37.2, -80.4))
        self.assertRegex(shape.decide(sam, far)["why"], r"^Alderwick is about 2\d0 miles from Washington DC in a straight line$")
        near = self.usajobs("Brand Designer", place="Fort Alder, Virginia")
        self.assertRegex(shape.decide(sam, near)["place"], r"^Fort Alder, Virginia, about 1\d miles away in a straight line$")
        known = self.adzuna("Brand Designer", area=("US", "Maryland", "Montgomery County", "Bethesda"), at=(38.99, -77.12))
        self.assertEqual(shape._places(shape.decide(sam, known)), shape._places(shape.decide(sam, self.usajobs("Brand Designer", place="Bethesda, Maryland"))), "so the same job on two sites is still one")
        for area, at in ((("US", "Maryland"), (39.0, -76.7)), (("US",), (39.8, -98.6)), (("US", "Maryland", "Bethesda"), None)):   # the middle of a state is no place of work
            self.assertNotIn("at", self.adzuna("Designer", area=area, at=at, **({} if at else {"latitude": None}))["spots"][0])
        v = shape.decide(sam, self.adzuna("Brand Designer", area=("US", "Maryland"), at=(39.0, -76.7)))
        self.assertEqual((v["list"], len(v["check"])), ("main", 1), "so it stays with a note")


class TheyAreAsked(Served):
    """The questions that really go out, and what happens when something goes wrong."""

    def look(self, me: dict, *some: str) -> dict:
        self.four.give(*(some or WITH_A_KEY))
        profile.save(me, self.file)
        return self.ask("search")

    def found_on(self, page: dict, name: str) -> list[str]:
        return [job["title"] for some in (page["fits"], *page["close"]["names"]) for job in some["jobs"] if any(piece["words"] == name for piece in job.get("line", ()))]

    def test_each_key_goes_to_its_own_site_and_nowhere_else(self):
        self.look(person(place={"ways": list(shape.WAYS), "also": [US]}, ticks=list(sites.SITES)))
        usual = {"Accept-Encoding", "Host", "User-Agent", "Accept", "Connection"}
        seen = {}
        for site, words, headers in self.four.sites.asked:
            seen.setdefault(site, set()).update(seen_in(json.dumps([words, headers])))
            self.assertEqual(set(headers) - usual, {"reed": {"Authorization"}, "usajobs": {"Authorization-Key"}}.get(site, set()), site)
            self.assertEqual(headers["User-Agent"], fake.KEYS["USAJOBS_EMAIL"] if site == "usajobs" else "job-page-reader/1.0")
            self.assertEqual("app_key" in words or "app_id" in words, site == "adzuna")
        self.assertEqual({site: some for site, some in seen.items() if some}, {"reed": {"REED_KEY"}, "adzuna": {"ADZUNA_APP_KEY"}, "usajobs": {"USAJOBS_KEY", "USAJOBS_EMAIL"}})
        self.assertGreaterEqual(set(seen), {"nhs", "himalayas", "jobicy", "arbeitnow-uk", *WITH_A_KEY})

    def test_what_went_out_is_what_stood_there_before(self):
        me = person("sam", name="Zebulon", pay={"lowest": 45678}, ticks=MINE)
        self.four.give(*WITH_A_KEY)
        profile.save(me, self.file)
        before = self.ask("board")["ask"]
        self.assertIn("USAJOBS gets these words: Publication Designer, Brand Designer, Graphic Designer,", before)
        self.assertIn("Washington DC, District of Columbia and 15 miles. It also gets your key and your mail address, because it asks for one.", before)
        self.assertIn("Washington DC, 25 km, the United States and Canada. It also gets your key.", before)
        self.assertTrue(before.endswith("Your pay, your private answers, your tracker and your memory stay here. So does your name, unless it is in your mail address."))
        self.ask("search")
        for site, words, headers in self.four.sites.asked:
            self.assertNotRegex(json.dumps([words, headers]), "(?i)zebulon|45678|jobdesk|job desk")
            for name in ("title_only", "PositionTitle", "where", "LocationName"):
                self.assertIn(words.get(name, ""), before)
        for site in ("adzuna", "usajobs"):
            self.assertEqual(len(self.four.sites.questions(site)), 10)

    def test_the_whole_board_around_washington(self):
        page = self.look(person("sam", place={"also": []}, ticks=MINE))
        self.assertEqual((page["moment"], page["numbers"]["fits"]), ("found", 8))
        self.assertEqual(self.found_on(page, "Adzuna"), ["Senior Graphic Designer", "GRAPHIC DESIGNER", "Brand Designer", "Publication Designer", "Visual Designer"])
        self.assertEqual(self.found_on(page, "USAJOBS"), ["GRAPHIC DESIGNER", "Brand Designer", "Publication Designer", "Visual Designer"])
        self.assertNotIn("Without a key", json.dumps(page["notes"]))
        self.assertIn("Some of its pay is a guess of its own, and that is left out here.", page["nobody"])
        page = self.look(person(ticks=["nhs", "reed", "adzuna"]))
        self.assertEqual(sorted(self.found_on(page, "Reed")), ["Practice Nurse", "Staff Nurse"])
        self.assertIn("Reed sends only the first lines of a posting and does not say what kind of job it is.", page["nobody"])

    def test_a_look_that_leaves_something_out_says_so(self):
        page = self.look(person("sam", ticks=["adzuna", "usajobs"]))
        self.assertEqual(page["notes"], ["The desk did not get to Desktop Publisher and Graphic Artist at USAJOBS, because one look has 10 questions at most.",
                                         "The desk did not get to Identity Designer, Communication Designer, Desktop Publisher, Graphic Artist and 8 names in Canada at Adzuna, because one look has 10 "
                                         "questions at most."])
        page = self.look(person("sam", work={"titles": ["Brand Designer"]}, ticks=["adzuna", "usajobs"]))
        self.assertEqual(page["notes"], [], "with fewer names there is nothing to say")

    def test_a_second_page_comes_after_every_name_had_its_first(self):
        self.enterContext(mock.patch.dict(sites.PAGE, adzuna=2, reed=1, usajobs=1))
        self.four.sites.jobs["adzuna-us"] = [fake.adzuna("Brand Designer", f"Employer {n}", days=n) for n in range(9)]
        page = self.look(person("sam", work={"titles": ["Brand Designer"]}, place={"also": []}, ticks=["adzuna"]))
        self.assertEqual([(words["title_only"], words["page"]) for words in self.four.sites.questions("adzuna")],
                         [("Brand Designer", "1"), ("Branding Designer", "1"), ("Identity Designer", "1"), ("Brand Designer", "2")])
        self.assertEqual(page["notes"], ["Adzuna has more for Brand Designer than the desk asks for in one look, so the oldest ones are missing."])
        self.look(person(work={"titles": ["Staff Nurse"]}, ticks=["reed"]))
        asked = [words.get("resultsToSkip", "0") for words in self.four.sites.questions("reed")]
        self.assertEqual(asked, [*["0"] * 7, "1"], "seven names, and then the title once more")
        self.look(person("sam", work={"titles": ["Brand Designer"]}, place={"also": []}, ticks=["usajobs"]))
        self.assertEqual([(words.get("PositionTitle"), words["Page"]) for words in self.four.sites.questions("usajobs")],
                         [("Brand Designer", "1"), ("Branding Designer", "1"), ("Identity Designer", "1"), (None, "1")])

    def test_a_site_ends_where_its_jobs_end(self):
        for count, jobs, n, more in ((120, 50, 1, True), (120, 50, 2, True), (120, 20, 3, False), (50, 50, 1, False), (None, 50, 1, True), (None, 49, 1, False), (99, 0, 2, False), (100, 20, 1, True)):
            self.assertEqual(bool(sites._adzuna_page({"results": [1] * jobs} | ({"count": count} if count is not None else {}), n).more), more, (count, jobs, n))
        found = {"SearchResult": {"SearchResultItems": [1] * 500, "SearchResultCountAll": 501}}
        self.assertEqual((sites._usajobs_page(found, 1).more, sites._usajobs_page(found, 2).more), ("&Page=2", ""))
        self.assertEqual((sites._reed_page({"results": [1] * 100}, 2).more, sites._reed_page({"results": [1] * 100, "totalResults": 200}, 2).more), ("&resultsToSkip=200", ""))

    def test_a_key_that_is_not_taken_has_a_sentence_of_its_own(self):
        me = person("sam", ticks=["himalayas", "adzuna", "usajobs"])
        self.look(me)
        self.four.give(ADZUNA_APP_ID="9f3a7c21", ADZUNA_APP_KEY="wrong0one", USAJOBS_KEY="wrong0two", USAJOBS_EMAIL="wrong@example.org")
        self.four.sites.asked.clear()
        page = self.ask("search")
        self.assertEqual((len(self.four.sites.questions("adzuna")), len(self.four.sites.questions("usajobs"))), (1, 1), "and it is left in peace then")
        for name in ("Adzuna", "USAJOBS"):
            note = [note for note in page["notes"] if note.startswith(name)]
            self.assertRegex("".join(note), rf"^{name} did not take your key\. See if what is in \.env is the one from {name}, put the right one there and look again\. Its \d+ jobs here are from .* at \d\d:\d\d\.$")
        self.assertTrue(all(row["key"] and row["can"] and "from before" in row["words"] for row in page["sites"] if row["id"] in ("adzuna", "usajobs")), "the way to a new one stands there again")
        self.assertNotRegex(json.dumps(page), "wrong0|wrong@")
        for code in (401, 403, 410):
            with mock.patch.object(self.four.sites, "_reed", lambda words, headers: (code, b"no")):
                page = self.look(person(ticks=["reed"]))
            self.assertIn("Reed did not take your key.", page["notes"][-1], code)
            self.assertTrue(page["notes"][-1].endswith("None of its jobs are here."))
        self.assertEqual(self.look(person(ticks=["reed"]))["sites"][3]["key"], None, "and it is gone once the key is right")

    def test_a_site_that_was_asked_too_often_is_left_in_peace(self):
        me = person("sam", ticks=["adzuna"])
        for code, words in ((429, b"slow down"), (403, b"Usage limit exceeded"), (401, b'{"display":"You have exceeded your daily quota"}')):
            self.four.sites.asked.clear()
            with mock.patch.object(self.four.sites, "_adzuna", lambda *_: (code, words)):
                page = self.look(me)
            self.assertIn("Adzuna did not answer, because it was asked too often and wants a pause, so try again later. None of its jobs are here.", page["notes"], code)
            self.assertEqual(len(self.four.sites.questions("adzuna")), 1)

    def test_when_the_key_goes_away_in_the_middle(self):
        """The person can take it out while the desk is asking somebody else."""
        me = person("sam", ticks=["adzuna"])
        self.assertEqual(sites.look("adzuna", sites.search(me)), sites.Look([], 0, "Adzuna needs a key, and there is none in .env now", "", False, 0, True))
        self.assertEqual(self.four.sites.asked, [])

    def test_the_list_of_adzuna_is_never_older_than_a_week(self):
        me = person("sam", place={"also": []}, ticks=["himalayas", "adzuna"])
        count = len(self.found_on(self.look(me), "Adzuna"))
        self.assertEqual(count, 5)
        for days, there in ((6.9, 5), (7.1, 0)):
            with later(days):
                page, today = self.ask("board"), self.ask("today")
                self.assertEqual(len(self.found_on(page, "Adzuna")), there, days)
                self.assertEqual("Adzuna" in json.dumps([job for some in today["lists"] for job in some["jobs"]]), bool(there))
                words = f"{count} jobs of Adzuna are not shown any more. The desk got them more than a week ago, and Adzuna wants its list to be fresh. The next look brings a new one."
                self.assertEqual((words in page["notes"], words in today["notes"]), (not there, not there))
                self.assertEqual(next(row["words"] for row in page["sites"] if row["id"] == "adzuna"), "5 jobs" if there else "Too old to show")
                self.assertTrue(self.found_on(page, "Himalayas"), "the others stay")
        self.assertIsNone(self.desk.looking.job(me, "adzuna 1"))

    def test_a_look_that_breaks_off_makes_no_old_job_young(self):
        self.four.sites.jobs["adzuna-us"] = [fake.adzuna("Brand Designer", "Quarry Lane Theatre"), fake.adzuna("Graphic Designer", "Tidewater Press")]
        me = person("sam", place={"also": []}, ticks=["adzuna"])
        self.assertEqual(self.found_on(self.look(me), "Adzuna"), ["Brand Designer", "Graphic Designer"])
        self.four.sites.trouble["adzuna"] = ("broken", 12)   # after ten questions of the first look and two of this one, before it gets to the graphic designer
        with later(5):
            self.assertEqual(self.found_on(self.ask("search"), "Adzuna"), ["Brand Designer", "Graphic Designer"])
        with later(8):
            page = self.ask("board")
            self.assertEqual(self.found_on(page, "Adzuna"), ["Brand Designer"], "the other one is eight days old")
            self.assertIn("1 job of Adzuna is not shown any more. The desk got it more than a week ago, and Adzuna wants its list to be fresh. The next look brings a new one.", page["notes"])

    def test_the_same_job_on_two_sites_is_one_and_adzuna_never_wins(self):
        """It only leads to jobs that are posted elsewhere, and its name stands there all the same."""
        page = self.look(person("sam", ticks=["adzuna", "usajobs"]))
        job = next(job for job in page["fits"]["jobs"] if job["employer"] == "Bureau of River Charts" and "graphic" in job["title"].lower())
        self.assertTrue(job["url"].startswith("https://www.usajobs.gov/"))
        self.assertEqual([(piece["words"], piece.get("framed", False)) for piece in job["line"][1:4]], [("USAJOBS", False), (" and ", False), ("Adzuna", True)])
        self.assertEqual(sites.same_first(sites.SITES)[-1], "adzuna")
        self.four.sites.jobs["adzuna-gb"] = [fake.adzuna("Staff Nurse", "Pellbrook", ("UK", "North West England", "Greater Manchester", "Manchester"))]
        self.four.jobs["lever"]["pellbrook"] = [fake_boards.lever("Staff Nurse", "Manchester", "GB", "onsite", "We pay \u00a336,000 a year.", 1)]
        self.four.give("adzuna")
        profile.save(person(mind="both", employers=fake_boards.ALL[1:2], ticks=["adzuna"]), self.file)
        today = self.ask("read")
        self.assertEqual(["".join(piece["words"] for piece in job["found"]) for some in today["lists"] for job in some["jobs"]], ["Found on the employer's own job page, and on Adzuna."])

    def test_a_decision_holds_although_the_address_is_another_one_each_time(self):
        """Behind the question mark of its links Adzuna writes something new at every look, and some of its jobs name no employer."""
        self.four.sites.jobs["adzuna-us"] = [fake.adzuna("Brand Designer", ""), fake.adzuna("Graphic Designer", "Tidewater Press")]
        me = person("sam", place={"also": []}, ticks=["adzuna"])
        page = self.look(me)
        first = page["fits"]["jobs"]
        for job in first:
            page = self.ask("decide", job=job["key"], choice="no", mark=page["mark"], **{"from": "board"})["page"]
        page = self.ask("search")
        self.assertTrue(all("gone" in job for job in page["fits"]["jobs"]))
        with later(1):
            page = self.ask("search")
            self.assertEqual((page["fits"]["jobs"], page["numbers"]["decided"]), ([], 2))
        self.assertNotEqual(self.four.sites._adzuna({"country": "us", "page": "1", "title_only": "", "results_per_page": "50", "app_id": fake.KEYS["ADZUNA_APP_ID"], "app_key": fake.KEYS["ADZUNA_APP_KEY"]},
                                                    {})["results"][0]["redirect_url"], first[0]["url"], "or this test proves nothing")

    def test_nobody_is_followed_because_of_adzuna(self):
        page = self.look(person("sam", place={"also": []}, ticks=["adzuna", "usajobs"]))
        follow = {one["name"]: one["follow"] for one in page["hiring"]["who"]}
        self.assertEqual({name for name, may in follow.items() if not may}, {"Larkspur Museum", "Quarry Lane Theatre", "Wrenfield College"})
        self.assertTrue(follow["Bureau of River Charts"], "this one has announcements of its own on USAJOBS")
        self.assertEqual({job["employer"]: job["follow"] for job in page["fits"]["jobs"]} | follow, follow)
        known = json.dumps([packs.offers(profile.load(self.file)), self.ask("open")["employers"], packs.told(profile.load(self.file))])
        self.assertFalse([name for name, may in follow.items() if not may and name in known])


class Named(Served):
    """Adzuna wants its name at every job of it, as a link to its own site for that country. How big it is, a browser says, see test_browser_board.py."""

    def setUp(self):
        super().setUp()
        self.four.give("adzuna", "usajobs")
        self.four.sites.jobs["adzuna-us"] = [fake.adzuna("Brand Designer", "Quarry Lane Theatre", days=1), fake.adzuna("Brand Designer", "Quarry Lane Theatre", ("US", "Maryland", "Montgomery County", "Bethesda"), 2),
                                             fake.adzuna("Graphic Designer", "Bureau of River Charts"), fake.adzuna("Graphic Designer", "Tidewater Press", ("US", "Maryland", "Montgomery County", "Bethesda"), 3),
                                             fake.adzuna("Brand Designer, Intern", "Saltmarsh Health", days=4, text="This is an internship.", time=None, kind=None)]
        profile.save(person("sam", place={"also": []}, reader={"jobs_per_day": 2}, ticks=["adzuna", "usajobs"]), self.file)
        self.name = {"words": "Adzuna", "url": "https://www.adzuna.com/", "framed": True}

    def test_at_every_job_on_the_board_and_on_today(self):
        page, today = self.ask("search"), self.ask("today")
        mine = [job for job in page["fits"]["jobs"] if self.name in job["line"]]
        self.assertEqual(sorted((job["title"], job["employer"]) for job in mine), [("Brand Designer", "Quarry Lane Theatre"), ("GRAPHIC DESIGNER", "Bureau of River Charts"), ("Graphic Designer", "Tidewater Press")])
        self.assertEqual([other["names"] for job in mine for other in job["also"] if "names" in other], [[self.name]], "also at the same job in another town")
        self.assertEqual([row.get("names") for group in page["out"] for row in group["jobs"] if "Intern" in row["title"]], [[self.name]], "and at one that is ruled out")
        shown = [job for some in today["lists"] for job in some["jobs"]]
        self.assertTrue(shown and all(self.name in job["found"] for job in shown if "Adzuna" in json.dumps(job["found"])))
        everything = json.dumps([page, today])
        self.assertEqual(everything.count('"words": "Adzuna"'), everything.count(json.dumps(self.name)[1:-1]), "wherever the name is, it is a link in a frame")

    def test_in_the_tracker_too(self):
        page = self.ask("search")
        for job in [job for job in page["fits"]["jobs"] if self.name in job["line"]]:
            page = self.ask("decide", job=job["key"], choice="later", mark=page["mark"], **{"from": "board"})["page"]
        cards = [card for state in self.ask("tracker")["states"] for card in state["jobs"]]
        self.assertEqual({card["employer"]: card["site"] for card in cards}, {"Quarry Lane Theatre": self.name, "Tidewater Press": self.name, "Bureau of River Charts": None},
                         "the last one leads to its announcement on USAJOBS")
        for link, home in (("https://www.adzuna.co.uk/jobs/land/ad/1", "https://www.adzuna.co.uk/"), ("https://api.adzuna.com.au/x", "https://www.adzuna.com.au/"), ("https://notadzuna.com/", None),
                           ("https://adzuna.com.example.org/", None), ("", None), ("https://[", None)):
            self.assertEqual((sites.framed(link) or {}).get("url"), home, link)

    def test_in_a_report_and_in_a_chat_with_its_address(self):
        chat = claude.Chat(self.home)
        said = chat.morning() + chat.show()
        report = next((self.home / "reports").glob("*.md")).read_text(encoding="utf-8")
        for words in (said, report):
            self.assertIn("Found on Adzuna (https://www.adzuna.com/).", words)
            self.assertRegex(words, r"Tidewater Press.*On Adzuna, https://www\.adzuna\.com/")
        self.assertIn("from Adzuna, which sends only the first lines of a posting. So nobody can read it here, and the person opens it.", said)

    def test_its_postings_are_never_handed_over(self):
        """It sends the first lines only, and an answer out of those would be a guess. An announcement of USAJOBS comes whole."""
        profile.save(person("sam", place={"also": []}, reader={"jobs_per_day": 20, "model": "code"}, ticks=["adzuna", "usajobs"]), self.file)
        chat = claude.Chat(self.home)
        chat.morning()
        handed = chat.desk.handed.jobs(profile.load(self.file))
        self.assertTrue(handed)
        self.assertEqual({key.partition(" ")[0] for key in handed}, {"usajobs"})


class Secret(Served):
    """A key is never seen: not on the page, not in a sentence, not in an error, not in the window, not in a file, and not in what Claude Code gets."""

    def everywhere(self, me: dict) -> dict:
        """Everything the desk says and writes after a look, by where it is."""
        profile.save(me, self.file)
        window = io.StringIO()
        with contextlib.redirect_stderr(window), contextlib.redirect_stdout(window):
            found = {where: json.dumps(self.ask(where), ensure_ascii=False) for where in ("open", "board", "search", "read", "today", "board", "tracker", "memory", "far")}
            chat = claude.Chat(self.home)
            for name in ("setup", "morning", "show", "tracker", "memory"):
                found[f"chat {name}"] = getattr(chat, name)()
            page = self.ask("board")
            key = next((job["key"] for job in page["fits"]["jobs"] if job["key"].startswith("adzuna")), page["fits"]["jobs"][0]["key"] if page["fits"]["jobs"] else "")
            found["decide"] = json.dumps(self.ask("decide", job=key, choice="apply", mark=page.get("mark", "")))
            found["save"] = json.dumps(self.save(answers("sam", name="Ada") | {"search": {"mind": "no"}}))
        found["window"] = window.getvalue()
        return found | {f"file {name}": words.decode("utf-8", "replace") for name, words in self.everything().items()}

    def nowhere(self, found: dict) -> None:
        self.assertEqual({where: some for where, words in found.items() if (some := seen_in(words))}, {})

    def test_nowhere_after_a_look(self):
        self.four.give(*WITH_A_KEY)
        found = self.everywhere(person("sam", ticks=MINE))
        self.assertIn("adzuna.com/land/ad/", found["file last_look.json"] + found["search"])
        self.nowhere(found)
        name = fake.KEYS["ADZUNA_APP_ID"]
        for where, words in found.items():   # the id is in the links, because Adzuna writes it there, and nowhere else
            self.assertEqual(re.sub(rf"https://www\.adzuna\.com/land/ad/\d+\?[^\s\"]*?utm_source={name}", "", words).count(name), 0, where)

    def test_nowhere_when_it_is_wrong(self):
        self.four.give(*WITH_A_KEY)
        with mock.patch.dict(fake.KEYS, {name: "another" for name in fake.KEYS}):
            found = self.everywhere(person("sam", ticks=["himalayas", "adzuna", "usajobs"]))
        self.assertIn("did not take your key", found["search"])
        self.nowhere(found)

    def test_nowhere_when_a_site_points_somewhere_else(self):
        """The desk follows no site to another address, so the key does not get there either."""
        self.four.give(*WITH_A_KEY)
        self.four.sites.trouble |= {"adzuna": "elsewhere", "usajobs": "elsewhere"}
        found = self.everywhere(person("sam", ticks=["himalayas", "adzuna", "usajobs"]))
        self.assertIn("it could not answer (it said 302)", found["search"])
        self.nowhere(found)
        self.assertEqual(self.four.asked, [])

    def test_nowhere_when_an_answer_repeats_it(self):
        """No real site does that. A job with a key in it is not taken, wherever in it the key is."""
        self.four.give(*WITH_A_KEY)
        key, mail, secret = fake.KEYS["ADZUNA_APP_KEY"], fake.KEYS["USAJOBS_EMAIL"], fake.KEYS["USAJOBS_KEY"]
        self.four.sites.jobs["adzuna-us"] = [
            fake.adzuna("Brand Designer", "Quarry Lane Theatre"), fake.adzuna(f"Brand Designer {key}"), fake.adzuna("Brand Designer", key.upper()), fake.adzuna("Brand Designer", text=f"See {key}"),
            fake.adzuna("Brand Designer", redirect_url=f"https://www.adzuna.com/x?app_key={key}"), fake.adzuna("Brand Designer", area=("US", "Maryland", key))]
        self.four.sites.jobs["usajobs"] = [fake.usajobs("Brand Designer", text=f"Write to {mail}"), fake.usajobs("Brand Designer", "Paper Archive", PositionURI=f"https://www.usajobs.gov/{quote(secret, safe='')}"),
                                           fake.usajobs("Graphic Designer")]
        found = self.everywhere(person("sam", place={"also": []}, ticks=["adzuna", "usajobs"]))
        self.nowhere(found)
        self.assertRegex(found["search"], r"\d jobs on Adzuna could not be read")
        self.assertEqual({(job["title"], job["employer"]) for job in json.loads(found["search"])["fits"]["jobs"]}, {("Brand Designer", "Quarry Lane Theatre"), ("Graphic Designer", "Bureau of River Charts")})

    def test_nowhere_when_something_goes_wrong_that_nobody_thought_of(self):
        """The window says what kind of problem it was and where, and not its words, because the address can be in them."""
        self.four.give(*WITH_A_KEY)
        real = boards._ask

        def broken(address, *more):
            if "/usajobs" in address or "/adzuna" in address:
                raise ZeroDivisionError(f"{address} {more}")
            return real(address, *more)

        with mock.patch.object(boards, "_ask", broken):
            found = self.everywhere(person("sam", ticks=["himalayas", "adzuna", "usajobs"]))
        self.assertRegex(found["window"], r"boards\.py.*\n(?:.*\n)*ZeroDivisionError\n")
        self.nowhere(found)
        with mock.patch.dict(sites.SHAPES, adzuna=lambda one, asked: {}[1 / 0]), mock.patch.object(server.Folder, "jobs", side_effect=RuntimeError(json.dumps(fake.KEYS))):
            window = io.StringIO()
            with contextlib.redirect_stderr(window):
                self.ask("search")
                code, words = self.send("tracker", {})
        self.assertEqual((code, seen_in(words + window.getvalue())), (500, []))
        self.assertIn("RuntimeError", window.getvalue())

    def test_every_error_of_the_network_is_a_plain_sentence(self):
        import http.client

        me, who = person("sam", ticks=["adzuna"]), sites.search(person("sam"))
        self.four.give("adzuna")
        for problem in (http.client.InvalidURL(f"no {fake.KEYS['ADZUNA_APP_KEY']}"), OSError(fake.KEYS["ADZUNA_APP_KEY"]), ValueError(fake.KEYS["ADZUNA_APP_KEY"]), TimeoutError(fake.KEYS["ADZUNA_APP_KEY"])):
            with mock.patch.object(boards._ASKER, "open", side_effect=problem):
                said = sites.look("adzuna", who)
            self.assertTrue(said.problem and not seen_in(said.problem), type(problem))
        self.assertTrue(me)


class DemoWithKeys(unittest.TestCase):
    """python tests/demo_page.py sam, with and without --keys."""

    def seen(self, *words: str) -> dict:
        got = {}

        def look(_) -> int:   # in the place of the desk that would be opened now
            folder = server.Folder(test_page.folder())
            got["board"], got["today"], got["search"] = folder.board(), folder.today(), profile.load(folder.file)["search"]
            return 0

        with mock.patch("sys.argv", ["demo_page.py", *words]), mock.patch.object(test_page.open_desk, "main", look), mock.patch.dict("os.environ"), mock.patch.object(fake_boards, "go_online"):
            self.assertEqual(demo_page.main(), 0)
        return got

    def test_sam_without_keys_and_with_them(self):
        without, with_them = self.seen("sam"), self.seen("sam", "--keys")
        rows = {row["name"]: row["words"] for row in without["board"]["sites"]}
        self.assertEqual((rows["Adzuna"], rows["USAJOBS"], without["search"]), ("Needs a key", "Needs a key", {"mind": "both"}))
        self.assertRegex(without["board"]["notes"][0], "^Without a key the desk only finds remote jobs for you")
        self.assertEqual(with_them["search"]["sites"], MINE)
        near = [job for job in with_them["board"]["fits"]["jobs"] if re.search("Washington|away in a straight line", " ".join(job.get("lines", [])))]
        self.assertGreater(len(near), 8, "a filled board around Washington, DC")
        self.assertFalse([note for note in with_them["board"]["notes"] if "Without a key" in note or "did not answer" in note or "did not take" in note])

    def test_grace_has_the_other_one(self):
        rows = {row["name"]: row["words"] for row in self.seen("grace")["board"]["sites"]}
        self.assertEqual((rows["Reed"], rows["Adzuna"]), ("Needs a key", "Needs a key"))
        rows = {row["name"]: row["words"] for row in self.seen("grace", "--keys")["board"]["sites"]}
        self.assertRegex(rows["Reed"] + rows["Adzuna"], r"^\d jobs\d jobs$")


if __name__ == "__main__":
    unittest.main()
