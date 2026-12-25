"""Holds the README against the folder: every number, every file it names, and every sentence about the starter packs. It is free and needs only Python.

    python tests/test_readme.py"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

import break_it  # noqa: E402
from desk import boards, claude, form, guard, packs, server, shape, towns  # noqa: E402

README = (ROOT / "README.md").read_text(encoding="utf-8")
PLAIN = " ".join(README.split())
NUMBERS = (ROOT / "docs" / "real-postings.md").read_text(encoding="utf-8")
# What a computer writes about its owner: a folder with a name in it, and an address for mail.
OF_SOMEBODY = re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+\w|(?<![\w.])/(?:home|Users)/\w+/|\b[\w.+-]+@[\w-]+\.(?:com|org|net|art|io)\b")


def number(name: str) -> int:
    """The number in one row of the table."""
    return int(re.search(rf"^\| {re.escape(name)}[^|]*\| ([\d,]+)", README, re.M)[1].replace(",", ""))


class Readme(unittest.TestCase):
    def test_the_numbers_in_the_table_are_the_ones_in_the_folder(self):
        tests = sum(len(re.findall(r"^    def test_", file.read_text(encoding="utf-8"), re.M)) for file in (ROOT / "tests").glob("test_*.py"))
        rules = {(what, test) for some in (*break_it.PARTS.values(), break_it.IN_THE_FOLDER, break_it.BROWSER) for what, test, *_ in some}
        self.assertEqual((number("Tests"), number("Rules broken on purpose")), (tests, len(rules)))
        self.assertEqual(number("Towns it knows"), len(towns._LINES))
        self.assertIn(f"{len(packs.EMPLOYERS)} of them in all", README)

    def test_what_came_out_with_real_postings_is_in_the_file_it_names(self):
        self.assertEqual(number("Real postings"), 2772)
        for words in ("2,772", "297", "1,687", "947", "307"):
            self.assertIn(words, README)
            self.assertRegex(NUMBERS, rf"(?<![\d,]){words}(?![\d,])")
        self.assertRegex(NUMBERS, r"Really in another country \| 1 \| 4 \| 0 \|")

    def test_every_file_and_every_picture_it_names_is_there(self):
        named = [one for one in re.findall(r"\]\(([^)]+)\)", README) if "://" not in one]
        named += re.findall(r"`([\w./]+\.(?:py|txt))`", README) + re.findall(r"^python (\S+\.py)", README, re.M)
        for name in named:
            self.assertTrue((ROOT / name).exists() or (ROOT / "tests" / name).exists(), name)
        shown = re.findall(r"!\[([^\]]+)\]\((docs/[^)]+\.png)\)", README)
        self.assertEqual(sorted(name for _, name in shown), sorted(f"docs/{file.name}" for file in (ROOT / "docs").glob("*.png")))
        self.assertTrue(all(len(words) > 40 for words, _ in shown), "somebody who can't see a picture reads what is on it")

    def test_a_command_can_be_typed_the_way_it_stands_there(self):
        """today.py needs to know for whom. Without that it only says how it is used."""
        given = re.findall(r"python today\.py([^`\n]*)", README)
        self.assertTrue(given)
        for rest in given:
            who = rest.split()[:1]
            self.assertTrue(who == ["my_desk/profile.json"] or (ROOT / "samples" / "".join(who) / "profile.json").is_file() and who, f"python today.py{rest}")

    def test_somebody_who_only_looks_finds_the_demo_first(self):
        self.assertLess(README.index("python tests/demo_page.py grace"), README.index("python open_desk.py"))
        self.assertLess(README.index("python tests/demo_page.py grace"), 2200, "before a visitor has to scroll")

    def test_what_it_says_about_the_starter_packs_is_true(self):
        nobody = {country: [field for field, names in fields.items() if not names] for country, fields in packs.PACKS.items()}
        self.assertEqual(nobody, {"United States": [], "United Kingdom": ["Health care", "Teaching"], "Egypt": ["Health care", "Teaching", "Hospitality"]})
        self.assertIn("There is nobody for Health care or Teaching in the United Kingdom and in Egypt, and nobody for Hospitality in Egypt.", PLAIN)
        self.assertIn(f"on {packs.day.on(packs.ASKED_ON)}", PLAIN)

    def test_what_it_says_about_the_desk_is_what_the_desk_does(self):
        self.assertIn(f"http://127.0.0.1:{server.PORT}/", README)
        self.assertIn(f"`{boards.HEADERS['User-Agent']}`", README)
        self.assertEqual((boards.PAUSE, boards.LONGEST), (1, 20))
        self.assertIn("waits at least a second before the next one", PLAIN)
        self.assertIn(f"it can take {boards.LONGEST} seconds for each of its employers", PLAIN)
        for title in (*boards.TITLES.values(), *boards.NEVER.values(), *form.DECISIONS.values(), *server.tracker.STATES):
            self.assertIn(title, README)
        self.assertIn(re.search(r"Claude Code\n?\s?(\d+\.\d+\.\d+) or newer", guard.__doc__)[1], README)
        self.assertIn("a degree, a licence and a work permit", README)
        self.assertEqual(list(shape.PRIVATE), ["degree", "licence", "permit"])
        self.assertIn("morning", claude.COMMANDS)
        self.assertIn("my_desk/", (ROOT / ".gitignore").read_text(encoding="utf-8").split())

    def test_it_is_written_plainly(self):
        for words in (README, NUMBERS):
            prose = re.sub(r"^\|[-|]+\|$|`[^`]*`|\]\([^)]*\)", " ", words, flags=re.M)
            self.assertNotRegex(prose, r"[\u2010-\u2015]| - |--")
            self.assertNotRegex(prose.lower(), "excited|passionate|aligns perfectly|proven track record|fast.paced|hit the ground|genuine|seamless|effortless|powerful")

    def test_nothing_in_the_folder_names_somebodys_computer_or_mail(self):
        for file in ROOT.rglob("*"):
            inside = file.relative_to(ROOT).parts
            if file.suffix in (".py", ".md", ".txt", ".json", ".js", ".css", ".html", ".example") and not {".venv", ".git", "my_desk", "__pycache__"} & set(inside):
                found = [one for one in OF_SOMEBODY.findall(file.read_text(encoding="utf-8")) if not one.endswith("@example.org")]
                self.assertEqual(found, [], "/".join(inside))


if __name__ == "__main__":
    unittest.main()
