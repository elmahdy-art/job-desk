"""Holds the README and the pages behind it against the folder: every number, every link, every picture, and the sentences that say what the desk does. Each test
names the page a sentence stands on. It is free and needs only Python.

    python tests/test_readme.py"""
import re
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

import break_it  # noqa: E402
import fake_boards  # noqa: E402, F401  (nothing in here can go online or opens the real .env)
import demo_page  # noqa: E402
import fake_timers  # noqa: E402
from desk import ai, board, boards, byself, claude, day, form, guard, handed, keys, links, packs, reader, scout, server, shape, sites, texts, timers, tools, toread, towns, tracker, tryout  # noqa: E402

README = "README.md"
SENT = "docs/what-leaves-your-computer.md"        # what leaves the computer, the files, the programs, the scheduler
READING = "docs/letting-an-ai-read.md"            # the choices, who pays, how well real ones did, the search for employers
CHAT = "docs/in-claude-code-or-codex.md"
TRIED = "docs/tested-and-not-tested.md"           # what was measured, what was not, and the known limits
SOURCES = "docs/where-the-jobs-come-from.md"      # the employers, the job sites, the keys, the starter packs
POSTINGS = "docs/real-postings.md"
TEXTS = {name: (ROOT / name).read_text(encoding="utf-8") for name in (README, *sorted(f"docs/{file.name}" for file in (ROOT / "docs").glob("*.md")))}
PLAIN = {name: " ".join(words.split()) for name, words in TEXTS.items()}
CREDITS = (ROOT / "CREDITS.txt").read_text(encoding="utf-8")
MOST_WORDS, MOST_IN_A_PART = 1300, 90
IN_ORDER = ["Try it as an invented person", "Start it for yourself", "What it does", "An AI can read for you", "What leaves your computer", "In Claude Code or Codex", "What was tested and what was not",
            "The rules it keeps", "My role", "Credits and license"]
PICTURE = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")
# What a computer writes about its owner: a folder with a name in it, and an address for mail.
OF_SOMEBODY = re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+\w|(?<![\w.])/(?:home|Users)/\w+/|\b[\w.+-]+@[\w-]+\.(?:com|org|net|art|io)\b")


def number(name: str) -> int:
    """The number in one row of the table with what was measured."""
    return int(re.search(rf"^\| {re.escape(name)}[^|]*\| ([\d,]+)", TEXTS[TRIED], re.M)[1].replace(",", ""))


def said(page: str, words: str) -> int:
    """The number that stands in front of these words."""
    return int(re.search(rf"([\d,]+) {words}", PLAIN[page])[1].replace(",", ""))


def count(words: str) -> int:
    """How many words somebody reads, without the tables. The words for somebody who can't see a picture count, and the address behind a link does not."""
    words = re.sub(r"^\|.*$|^```$", " ", words, flags=re.M)
    return len(re.findall(r"[^\s\[\]!*#|]*\w[^\s\[\]|]*", re.sub(r"\]\([^)]*\)", "] ", words)))


class Readme(unittest.TestCase):
    def on(self, page: str, *words: str) -> None:
        """These sentences stand on this page, and on this one."""
        for some in words:
            with self.subTest(page=page, words=some):
                self.assertTrue(some in PLAIN[page], f"not on {page}: {some}")

    def test_the_numbers_in_the_table_are_the_ones_in_the_folder(self):
        tests = sum(len(re.findall(r"^    def test_", file.read_text(encoding="utf-8"), re.M)) for file in (ROOT / "tests").glob("test_*.py"))
        rules = {(what, test) for some in (*break_it.PARTS.values(), break_it.IN_THE_FOLDER, break_it.BROWSER) for what, test, *_ in some}
        self.assertEqual((number("Tests"), number("Rules broken on purpose")), (tests, len(rules)))
        self.assertEqual((said(README, "tests pass"), said(README, "rules were broken on purpose")), (tests, len(rules)))
        self.assertEqual(number("Towns it knows"), len(towns._LINES))
        self.assertEqual(said(SOURCES, "of them in all"), len(packs.EMPLOYERS))
        self.assertEqual(said(SOURCES, r"are in \[desk/look_yourself\.json\]"), sum(map(len, links.COUNTRIES.values())))

    def test_what_came_out_with_real_postings_is_in_the_file_it_names(self):
        self.assertEqual((number("Real postings"), said(README, r"real postings\]")), (2772, 2772))
        for words in ("2,772", "297", "1,687", "947", "307"):
            self.assertIn(words, TEXTS[TRIED])
            self.assertRegex(TEXTS[POSTINGS], rf"(?<![\d,]){words}(?![\d,])")
        self.assertRegex(TEXTS[POSTINGS], r"Really in another country \| 1 \| 4 \| 0 \|")

    def test_every_file_and_every_picture_it_names_is_there(self):
        for page, text in TEXTS.items():
            for name in re.findall(r"`([\w./]+\.(?:py|txt))`", text) + re.findall(r"^python (\S+\.py)", text, re.M):
                self.assertTrue((ROOT / name).exists() or (ROOT / "tests" / name).exists(), f"{page} names {name}")
        shown = PICTURE.findall(TEXTS[README])
        self.assertEqual(sorted(name for _, name in shown), sorted(f"docs/{file.name}" for file in (ROOT / "docs").iterdir() if file.suffix != ".md"))
        for words, name in shown:
            self.assertGreater(len(words), 40, "somebody who can't see a picture reads what is on it")
            self.assertEqual(struct.unpack(">I", (ROOT / name).read_bytes()[16:20])[0], 1280, f"{name} is as wide as the others")

    def test_every_link_in_the_folder_leads_somewhere(self):
        for page, text in TEXTS.items():
            for link in re.findall(r"\]\(([^)]+)\)", text):
                if "://" not in link:
                    there = ((ROOT / page).parent / link).resolve()
                    self.assertTrue(there.exists() and there.is_relative_to(ROOT), f"{page} leads to {link}")
                else:
                    self.assertRegex(link, r"^https://[\w.-]+/")

    def test_every_page_can_be_found_and_says_what_it_answers(self):
        """What does not stand in the README is one press away, and a page can be read without it."""
        for page, text in TEXTS.items():
            if page != README:
                self.assertIn(f"]({page})", TEXTS[README], "a page that nobody finds")
                title, nothing, first = text.split("\n")[:3]
                self.assertTrue(title.startswith("# ") and not nothing and len(first) > 60 and first[0].isupper(), page)

    def test_it_is_short_and_in_order(self):
        self.assertLessEqual(count(TEXTS[README]), MOST_WORDS, "something has to go to a page in docs")
        self.assertEqual(re.findall(r"^## (.+)", TEXTS[README], re.M), IN_ORDER)
        parts = re.split(r"^### ", TEXTS[README].partition("## What it does")[2].partition("\n## ")[0], flags=re.M)[1:]
        self.assertEqual([part.split("\n")[0] for part in parts], ["Set up", "Today", "Job board", "Tracker", "Memory"])
        for part in parts:
            self.assertEqual(len(PICTURE.findall(part)), 1, part[:20])
            self.assertLessEqual(count(PICTURE.sub("", part)), MOST_IN_A_PART, part[:20])

    def test_a_command_can_be_typed_the_way_it_stands_there(self):
        """today.py needs to know for whom. Without that it only says how it is used."""
        given = [rest for text in TEXTS.values() for rest in re.findall(r"python today\.py([^`\n]*)", text)]
        self.assertTrue(given)
        for rest in given:
            who = rest.split()[:1]
            self.assertTrue(who == ["my_desk/profile.json"] or (ROOT / "samples" / "".join(who) / "profile.json").is_file() and who, f"python today.py{rest}")
        code = Path(demo_page.__file__).read_text(encoding="utf-8")
        for who, *more in (rest.split() for text in TEXTS.values() for rest in re.findall(r"python tests/demo_page\.py([^`\n]*)", text)):
            self.assertTrue(who in demo_page.TRACKED and all(f'add_argument("{one}"' in code for one in more), (who, more))

    def test_somebody_who_only_looks_finds_the_demo_first(self):
        text = TEXTS[README]
        self.assertEqual(PICTURE.findall(text)[0][1], "docs/saying-no.png")
        self.on(README, "Mohamed Elmahdy", "Claude Code", "Codex", "MIT License", "https://elmahdy.art", "three other jobs")
        self.assertIn("MIT License", (ROOT / "LICENSE").read_text(encoding="utf-8"))
        self.assertTrue((ROOT / "examples" / "grace.html").is_file())
        self.assertLess(text.index("](docs/decision.md)"), text.index("](examples/grace.html)"))
        self.on(README, "download the project ZIP", "The replay works offline without Python.")
        demo = text.index("python tests/demo_page.py grace")
        self.assertLess(demo, text.index("python open_desk.py"))
        self.assertLess(demo, 1000, "before a visitor has to scroll")
        self.assertEqual((len(PICTURE.findall(text[:demo])), "\n## " in text[:demo]), (1, False), "one picture, and then the line that starts it")

    def test_what_nobody_should_have_to_look_for_is_in_the_readme(self):
        self.on(README, "it never applies for a job or sends anything to an employer", "It never applies for a job and never writes to an employer.", "Every person, employer and job in these pictures is invented.",
                "These never go to a job site or to such an AI: your lowest pay, your rules about pay, and your private answers about a degree, a licence and a work permit.",
                "Most job sites get your titles, and your town or countries. USAJOBS also wants your mail address.",
                "An AI that reads gets one posting at a time, the questions about it, and your own words for the work and your rules. One that looks for employers gets your field, your titles, and your town or countries.",
                "An AI can misread a posting all the same, so read it yourself before you apply.", "The desk keeps your pay and your private answers from it, but there are ways around that",
                "Nobody has tried it on a Mac or Linux, in Firefox or Safari, or with a real screen reader. The sites that want a key, an AI you pay by use and a model on your own computer were only played by a script. "
                "Real AIs have read ten real postings, and no person has checked what they said.")

    def test_what_it_says_about_the_starter_packs_is_true(self):
        nobody = {country: [field for field, names in fields.items() if not names] for country, fields in packs.PACKS.items()}
        self.assertEqual(nobody, {"United States": [], "United Kingdom": ["Health care", "Teaching"], "Egypt": ["Health care", "Teaching", "Hospitality"]})
        self.on(SOURCES, "There is nobody for Health care or Teaching in the United Kingdom and in Egypt, and nobody for Hospitality in Egypt.", f"on {packs.day.on(packs.ASKED_ON)}")

    def test_what_it_says_about_the_desk_is_what_the_desk_does(self):
        for page in (README, SENT):
            self.on(page, f"http://127.0.0.1:{server.PORT}/")
        self.on(SENT, f"`{boards.HEADERS['User-Agent']}`", "waits at least a second before the next one")
        self.assertEqual((boards.PAUSE, boards.LONGEST), (1, 20))
        self.on(TRIED, f"it can take {boards.LONGEST} seconds for each of its employers")
        self.on(README, *boards.TITLES.values(), *boards.NEVER.values(), *form.DECISIONS.values(), *server.tracker.STATES)
        self.on(CHAT, re.search(r"Claude Code\n?\s?(\d+\.\d+\.\d+) or newer", guard.__doc__)[1])
        for page in (README, SENT, CHAT):
            self.on(page, "a degree, a licence and a work permit")
        self.assertEqual(list(shape.PRIVATE), ["degree", "licence", "permit"])
        self.assertIn("morning", claude.COMMANDS)
        self.assertIn("my_desk/", (ROOT / ".gitignore").read_text(encoding="utf-8").split())

    def test_it_names_every_file_the_desk_writes(self):
        table = {row.split("`")[1] for row in TEXTS[SENT].splitlines() if row.startswith("| `")}
        self.assertEqual(table, {"profile.json", "memory", "reports", "pay_rules.md", day.FILE, board.FILE, byself.FILE, tracker.FILE, tryout.FILE, handed.FILE, scout.FILE, reader.spending_file(ROOT).name})
        self.on(SENT, f"`{claude.FROM_CLAUDE}`", "`private_list.md`")

    def test_it_says_what_every_job_site_gets(self):
        """The table has a row for each of them. The mail address and the key are only in the ones that get them."""
        rows = {name.strip(): line for line in TEXTS[SENT].splitlines() if line.startswith("| ") for name in line.split("|")[1].replace(", with your key", "").split(",")}
        for site, it in sites.SITES.items():
            self.assertTrue(it.page in TEXTS[SOURCES] and it.page in CREDITS and it.name in CREDITS, site)
            self.assertEqual(("with your key" in rows[it.name], "your mail address" in rows[it.name], "nothing about you" in rows[it.name]), (site in keys.NEEDED, bool(it.also), not it.searched), site)
        self.assertEqual({limit.all for site, limit in sites.LIMITS.items() if site in keys.NEEDED}, {10})
        self.on(SENT, "Each one gets at most ten questions in a look")
        self.on(SOURCES, f"in {len(sites.ADZUNA)} countries")
        self.on(TRIED, f"What Adzuna sent is shown for {'a week' if sites.SITES['adzuna'].fresh == 7 else '?'}.")

    def test_it_says_what_every_job_site_has(self):
        """In the words of the page itself, and in which countries Adzuna can be asked."""
        for site, it in sites.SITES.items():
            row = next(line for line in TEXTS[SOURCES].splitlines() if line.startswith(f"| [{it.name}]({it.page}) |"))
            _, _, has, key, _ = (cell.strip() for cell in row.split("|"))
            self.assertTrue(it.covers.startswith(f"{has}."), (site, has))
            self.assertEqual(key, "free" if site in keys.NEEDED else "none", site)
        listed = re.search(r"countries of Adzuna are (.+?)\.", PLAIN[SOURCES])[1]
        self.assertEqual({name.removeprefix("the ") for name in re.split(r", | and ", listed)}, set(sites.ADZUNA))

    def test_what_it_says_about_trying_an_ai_is_true(self):
        """The only numbers about a real AI in there are the ones of the rounds on 27 December 2026."""
        self.on(READING, "**On 27 December 2026 real ones read the 27.**", "26 of the 27 jobs", "206 of 207 right answers", "Haiku 5.5 25 and 200", "between 200 and 204 right answers",
                "Codex had one round, with 23 jobs and 196 answers", "The other three kinds were only tried with played ones.", "or on Windows the ChatGPT app that has it inside",
                "Claude Code on your Claude plan", "Codex on your ChatGPT plan", "Claude with a key", "another AI with a key", "a model on your own computer", "or nobody")
        self.on(SENT, "None of your answers go with them.", "it starts `claude` or `codex`", "gets no key and none of your files from the desk", "Codex always reads your own file `AGENTS.md` too", f"`{tryout.FILE}`")
        self.on(TRIED, "An AI with a key, and a model on your computer. They were only played by a script", "Codex with a real posting, and with the four questions as they are now.",
                "If it doesn't know the price, it doesn't start.", f"An answer can be {reader.LONGEST_REPLY:,} tokens long", f"A model on your own computer gets {ai.LONGEST_LOCAL:,}.")
        self.assertEqual((len(tryout.postings()), len(ai.KINDS), len(form.READERS)), (27, 5, 6))
        for name in ("JOBDESK_AI_URL", "JOBDESK_AI_KEY", "JOBDESK_AI_MODEL", "JOBDESK_AI_PRICE", "JOBDESK_CLAUDE_MODEL", "JOBDESK_CODEX_MODEL", "JOBDESK_LOCAL_URL", "JOBDESK_LOCAL_MODEL", "JOBDESK_MODEL"):
            self.assertRegex((ROOT / ".env.example").read_text(encoding="utf-8"), rf"(?m)^{name}=")

    def test_what_it_says_about_reading_real_postings_is_true(self):
        """After which yes, what goes along, and what does not."""
        self.on(READING, "It reads after you press the button with that number on it. Your yes is for that number, for that AI and for that day.", "Then the reading starts as soon as you have pressed a button that asks for open jobs.",
                "nothing is read twice", "NHS Jobs, Adzuna and Reed send only the first lines of a posting. No AI gets those")
        self.on(SENT, "That number stands under \"Look for me\", starts at 0, and has nothing to do with the one in Set up.",
                "It doesn't get your name, your town, your lowest pay, your rules about pay, or what you answered about a degree, a licence and a work permit.", "The three private questions are asked for everybody",
                f"`{handed.FILE}` | if you picked an AI, the postings it can read")
        self.on(TRIED, "An AI can misread a posting.", "in four of the ten. With clearer words it did so in one of the ten.", f"An AI reads at most {toread.LONGEST:,} letters of a posting.")
        self.assertEqual({it.name for site, it in sites.SITES.items() if site in ("nhs", "adzuna", "reed")}, {"NHS Jobs", "Adzuna", "Reed"})

    def test_what_it_says_about_the_two_chats_is_true(self):
        """What to ask for, what needs a yes, how many tools there are, and what nobody has tried."""
        for name in texts.SKILLS:
            self.on(CHAT, f'"{name.replace("-", " ")}"')
            self.on(README, f'"{name.replace("-", " ")}"')
        numbers = {4: "Four", 5: "five"}
        self.on(CHAT, f"{numbers[len(claude.ONLY_WITH_A_YES)]} things need your own yes each time")
        self.assertEqual(claude.ONLY_WITH_A_YES, ("agree", "applied", "add-rule", "look"), "the README names them: a number of postings, that you applied, a new rule, and a look at the job sites")
        self.on(CHAT, f"ask for one of {numbers[len(texts.SKILLS)]} things", f"It gets {len(tools.every_tool())} tools of the desk from `desk_tools.py`")
        self.on(TRIED, "\"Set me up\" in a real chat from start to end", "The window of the ChatGPT app with the desk in it.", "Codex with a server that somebody really uses.")
        self.on(README, "Both were tried in short real chats with an invented person.")
        for words in ("**It was tried in eight short real chats on 27 December 2026,** in the program of Codex 0.180", "Nobody has tried it in the window of the ChatGPT app.", "**It was tried in sixteen short real chats, with an invented person.**",
                      "Type `/hooks`, look at the guard and allow it.",
                      "behind `command` in `.codex/config.toml`, and at the beginning of the command in `.codex/hooks.json`", "**A folder you did not trust has none of this.**", "The guard refuses them then, so allow it.",
                      "Whether they ask you before the four things is up to them, and the desk can't know.", "without the folders `.claude` and `.codex`",
                      'if you said "No, search my field" and then follow an employer, it becomes "Both", as on the page.', "only the ones that answered when the desk asked their job page",
                      "The reasons and the other links that the AI wrote stay on the page",
                      "Codex has a tool that changes files, and there is no switch for it.", "The guard refuses it both times."):
            self.on(CHAT, words)

    def test_what_it_says_about_looking_by_itself_is_true(self):
        self.on(SENT, '"Job desk, look for me" with six letters or digits', "`schtasks` on Windows or `launchctl` on a Mac", "**Nobody has tried this on a real Mac yet.**", "about ten minutes after it is on again",
                "On Linux the page says that this comes later.", "An AI reads then only if you say how many postings it may read each time.")
        self.on(TRIED, "it stays one day longer")
        for often, *_ in form.OFTEN.values():
            self.assertIn(often.lower(), PLAIN[SENT].lower())
        with fake_timers.on("windows"):
            self.assertRegex(timers.name_of(ROOT), r"^Job desk, look for me \([0-9a-f]{6}\)$")
        self.assertEqual((board.LATE, sites.SITES["adzuna"].fresh, "about ten minutes" in byself.LATER["windows"][0]), (1, 7, True))

    def test_it_is_written_plainly(self):
        for page, words in (*TEXTS.items(), ("CREDITS.txt", CREDITS)):
            prose = re.sub(r"^\|[-|]+\|$|`[^`]*`|\]\([^)]*\)", " ", words, flags=re.M)
            self.assertNotRegex(prose, r"[\u2010-\u2015]| - |--", page)
            self.assertNotRegex(prose.lower(), "excited|passionate|aligns perfectly|proven track record|fast.paced|hit the ground|genuine|seamless|effortless|powerful", page)

    def test_nothing_in_the_folder_names_somebodys_computer_or_mail(self):
        for file in ROOT.rglob("*"):
            inside = file.relative_to(ROOT).parts
            if file.suffix in (".py", ".md", ".txt", ".json", ".js", ".css", ".html", ".example") and not {".venv", ".git", "my_desk", "__pycache__"} & set(inside):
                found = [one for one in OF_SOMEBODY.findall(file.read_text(encoding="utf-8")) if not one.endswith("@example.org")]
                self.assertEqual(found, [], "/".join(inside))


if __name__ == "__main__":
    unittest.main()
