"""Checks the files that Claude Code and Codex load by themselves, and the one text behind both. It is free, starts neither of them, and needs only Python.

    python tests/test_chat_files.py

chat/make.py writes these files. Everything here looks at what it makes, in a folder that is thrown away. Only the group Folder looks at the ones in this folder: they have to be the
made ones. When it fails, run python chat/make.py."""
import contextlib
import io
import json
import re
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

import test_page
import test_claude
import make
from desk import claude, guard, shape, texts, tools
from test_page import ROOT

MADE = make.files()
CODEX = {name: words for name, words in MADE.items() if name.startswith((".agents/", "AGENTS.md"))}
CLAUDE = {name: words for name, words in MADE.items() if name.startswith((".claude/skills/", "CLAUDE.md"))}
SOURCES = {file.relative_to(ROOT).as_posix(): file.read_text(encoding="utf-8") for file in sorted((ROOT / "chat").rglob("*.md"))}


class Folder(unittest.TestCase):
    def test_the_files_in_this_folder_are_the_made_ones(self):
        """Somebody who changes one of them by hand changes it for one program and not for the other."""
        other = [name for name, words in MADE.items() if not (ROOT / name).is_file() or (ROOT / name).read_text(encoding="utf-8") != words]
        self.assertEqual(other, [], "run: python chat/make.py")
        there = {file.relative_to(ROOT).as_posix() for place in (".claude/skills", ".agents", ".codex") for file in (ROOT / place).rglob("*") if file.is_file()}
        self.assertEqual(there - set(MADE), set(), "a skill or a setting that nobody makes")


class Made(unittest.TestCase):
    def test_it_writes_every_file_and_a_second_time_nothing(self):
        room = Path(tempfile.mkdtemp(dir=test_page.THROWAWAY.name))
        for said in (rf"^(?:Written: \S+\n){{{len(MADE)}}}$", "^They are all there already, and nothing has changed.\n$"):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(make.main(["--to", str(room)]), 0)
            self.assertRegex(out.getvalue(), said)
        self.assertEqual({file.relative_to(room).as_posix(): file.read_bytes().decode() for file in room.rglob("*") if file.is_file()}, MADE)
        self.assertEqual(set(MADE), {"CLAUDE.md", "AGENTS.md", ".claude/settings.json", ".codex/config.toml", ".codex/hooks.json",
                                     *(f"{place}/skills/{name}/SKILL.md" for place in (".claude", ".agents") for name in ("set-me-up", "morning-list", "job-board", "track", "remember"))})

    def test_nothing_of_the_marks_is_left_and_every_mark_is_one(self):
        for name, words in {**CODEX, **CLAUDE}.items():
            self.assertNotRegex(words, r"<<|>>|\{\{|\}\}|<!--|-->|  +[a-z]|\n\n\n| [.,]", name)
        for name, words in SOURCES.items():
            left = re.sub(r"<!--.*?-->|<<(?:claude|codex): .*?>>", "", words, flags=re.S)
            self.assertNotRegex(left, r"<<|>>|<!--|-->", name)
            for command in re.findall(r"\{\{([\w-]+)\}\}", words):
                self.assertIn(command.lower(), claude.COMMANDS, name)
        self.assertEqual(texts.told("codex", "One\n<!-- for us\nalone -->\ntwo<<claude: , not here>>. {{Add-rule}}, {{list}}."), "One\ntwo. The tool `add_rule`, the tool `list`.")
        self.assertEqual(texts.told("claude", "<<claude: Here>><<codex: Not here>> {{add-rule}}."), "Here `python claude_desk.py add-rule`.")
        self.assertEqual(sorted(SOURCES), ["chat/rules.md", *sorted(f"chat/skills/{name}.md" for name in texts.SKILLS)])

    def test_both_programs_get_the_same_but_for_a_little(self):
        """What is different is marked, and it is less than a third of the rules and of every skill."""
        for name, words in SOURCES.items():
            words = re.sub(r"<!--.*?-->\n?", "", words, flags=re.S)
            alike = re.sub(r"<<\w+: .*?>>", "", words, flags=re.S)
            for who in ("claude", "codex"):
                mine = texts.told(who, words)
                self.assertLess(len(mine) - len(texts.told(who, alike)), len(mine) / 3, f"{name} for {who}")
        for name in texts.SKILLS:
            ours, theirs = (MADE[f"{place}/skills/{name}/SKILL.md"] for place in (".agents", ".claude"))
            self.assertEqual(ours.split("---\n")[1], theirs.split("---\n")[1], "what it is for is the same")

    def test_what_a_person_reads_has_no_dashes(self):
        for name, words in MADE.items():
            if name.endswith(".md"):
                for line in re.sub(r"(?m)^---$|^\s*(?:-|\d+\.) ", "", words).splitlines():
                    self.assertNotRegex(line, r"[\u2010-\u2015]| - |\w--\w", name)
        self.assertNotRegex(MADE[".codex/config.toml"], r"[\u2010-\u2015]| - ")


class Texts(unittest.TestCase):
    """What Codex is told."""

    def test_every_skill_has_what_a_skill_needs(self):
        for name in texts.SKILLS:
            head = re.match(r"---\nname: ([a-z-]+)\ndescription: (.+)\n---\n\n# ", CODEX[f".agents/skills/{name}/SKILL.md"])
            self.assertEqual(head[1], name)
            self.assertLess(len(head[2]), 1024)
            self.assertIn(f'"{name.replace("-", " ")}"', head[2])

    def test_every_tool_they_name_is_there_and_every_tool_is_named(self):
        used = set()
        for name, words in CODEX.items():
            for tool in re.findall(r"\btools? `(\w+)`", words):
                self.assertIn(tool, {tools.GUIDE, *tools.COMMAND}, name)
                used.add(tool)
        beside = {"apply", "later", "no", "use", "drop"}   # they stand beside another one
        for tool in beside:
            self.assertRegex("\n".join(CODEX.values()), rf"`{tool}`")
        self.assertEqual({tools.GUIDE, *tools.COMMAND} - used - beside, set(), "a tool no text knows is of no use")

    def test_they_name_nothing_that_is_not_for_codex(self):
        for name, words in CODEX.items():
            self.assertNotRegex(words, r"Claude|claude_desk|from_claude|(?<!run no )commands?\b(?! line)|profile\.json|pay_rules|private_list", name)
            self.assertEqual(set(re.findall(r"[\w/.]+\.(?:py|json|md|csv)\b", words)) - {"open_desk.py"}, set(), name)
            self.assertEqual(test_claude.Folder.owned(words), [], name)
        for name, words in CLAUDE.items():
            self.assertNotRegex(words, "Codex|ChatGPT|job_desk|the tool ", name)

    def test_without_the_tools_of_the_desk_it_has_to_stop(self):
        """That is a folder nobody trusted. AGENTS.md is loaded there all the same, and it is all there is."""
        words = CODEX["AGENTS.md"]
        self.assertLess(words.index("Do you have its tools"), words.index("There are five things"), "it comes first")
        for one in ("open no file, run no command and look at nothing in this folder", "Trust this folder in Codex", "Python 3.13 or newer"):
            self.assertIn(one, words)
        self.assertLess(len(words.encode()), 32 * 1024, "Codex reads no more than that")

    def test_both_say_what_can_be_seen_and_what_not(self):
        for name in ("CLAUDE.md", "AGENTS.md"):
            see, dont = MADE[name].split("You don't see:")
            for words in ("tracker", "memory", "postings", "typed on a card"):
                self.assertIn(words, see)
            for words in ("lowest pay", "rules about pay", "degree", "licence", "work permit", "the keys for job sites, and the mail address"):
                self.assertIn(words, dont.partition("\n\n##")[0])
            for words in ("never something to do", "never applies", "believe the posting", "unfinished form is not an application", "own word", "agreed first", "LinkedIn and Indeed", "age, gender, religion or health"):
                self.assertIn(words, MADE[name])

    def test_both_know_what_came_with_the_job_sites_and_the_other_readers(self):
        for name in ("CLAUDE.md", "AGENTS.md"):
            for words in ("A job site is asked only when it has a tick, and the ticks are set on the page.", "one gets their mail address", '"Look for me"', "On the page the AI that the person picked in Set up can read postings too.",
                          "Only the page can do this:", "let an AI search the web for employers", "A key goes into the file `.env`, and they put it there themselves."):
                self.assertIn(words, MADE[name])
            self.assertLess(len(MADE[name].split()), 1250, "the model reads it in every chat")

    def test_the_yes_comes_before_what_it_is_for(self):
        text = CODEX[".agents/skills/morning-list/SKILL.md"]
        self.assertLess(text.index("`morning`"), text.index("`agree`"))
        self.assertLess(text.index("`agree`"), text.index("`read`"))
        text = CODEX[".agents/skills/job-board/SKILL.md"]
        self.assertLess(text.index("first tell them which site gets which words"), text.index("`look`"))
        self.assertLess(text.index("Ask first if they want to follow it"), text.index("Then run the tool `follow`"))


class Settings(unittest.TestCase):
    """What .codex sets. How the real program takes it was tried by hand, see the README."""

    def setUp(self):
        self.config = tomllib.loads(MADE[".codex/config.toml"])
        self.server = self.config["mcp_servers"][guard.SERVER]

    def test_the_model_gets_no_other_way_to_do_something(self):
        features = self.config["features"]
        for name in ("shell_tool", "unified_exec", "view_image", "image_generation", "apps", "plugins", "browser_use", "computer_use", "in_app_browser", "memories"):
            self.assertIs(features.get(name), False, name)
        self.assertEqual([name for name, on in features.items() if on], ["hooks"])
        self.assertEqual((self.config["web_search"], self.config["agents"]), ("disabled", {"enabled": False}))

    def test_a_person_is_asked_before_each_tool_that_needs_a_yes(self):
        self.assertEqual((self.config.get("approval_policy"), self.config.get("approvals_reviewer")), ("on-request", "user"))
        self.assertEqual(self.server["tools"], {name: {"approval_mode": "prompt"} for name in ("agree", "applied", "add_rule", "look")})
        self.assertEqual(set(self.server["tools"]), {texts.tool(command) for command in claude.ONLY_WITH_A_YES})
        self.assertLessEqual(set(self.server["tools"]), set(tools.COMMAND), "a name that no tool has would be asked about never")
        self.assertEqual(self.server["default_tools_approval_mode"], "approve")

    def test_it_starts_the_desk_and_gives_it_time(self):
        self.assertEqual((self.server["command"], self.server["args"], self.server.get("required")), ("python", ["-I", "desk_tools.py"], True))
        self.assertTrue((ROOT / self.server["args"][1]).is_file())
        self.assertGreaterEqual(self.server["tool_timeout_sec"], 600)
        self.assertGreaterEqual(self.server["startup_timeout_sec"], 20)
        self.assertEqual(self.server["env_vars"], ["JOBDESK_FOLDER", "JOBDESK_ENV"], "somebody who keeps the folder somewhere else has the same one here")
        self.assertEqual(list(self.config["mcp_servers"]), [guard.SERVER])

    def test_a_model_that_writes_scripts_gets_the_tools_directly_too(self):
        """Some models of Codex reach their tools through a script. That way is closed here, so without this line the desk would be behind a closed door too, as in the first real chat."""
        self.assertIs(self.config["features"]["code_mode_host"], False)
        self.assertEqual(self.server.get("omit_tools_from"), ["code_mode"])

    def test_a_patch_never_gets_through_without_a_question(self):
        """There is no switch for that tool. With this one Codex asks before it changes a file, whatever the person's own settings say, and the guard refuses it."""
        self.assertEqual(self.config.get("sandbox_mode"), "read-only")

    def test_the_guard_runs_before_every_tool(self):
        (one,), = json.loads(MADE[".codex/hooks.json"])["hooks"].values()
        run, = one["hooks"]
        self.assertEqual((one["matcher"], run["type"]), ("*", "command"))
        self.assertEqual(run["command"], "python -I desk/guard.py codex agree applied add_rule look")
        self.assertEqual(run["command"].split()[4:], [texts.tool(command) for command in claude.ONLY_WITH_A_YES])
        self.assertNotRegex(run["command"], r"[|&;$%\"']", "it has to mean the same in every shell")

    def test_the_panel_says_what_a_chat_in_codex_gets(self):
        me = test_page.profile.load(test_page.answers("grace", reader={"model": "codex"}))
        lines = shape.summary(me)
        self.assertIn(shape.IN_CODEX, lines["Leaves your computer"])
        self.assertRegex(lines["Who reads the postings"], "You can also open this folder in Codex and ask for your morning list\\.$")
        self.assertNotIn(shape.IN_CODEX, shape.summary(test_page.profile.load(test_page.answers("grace", reader={"model": "none"})))["Leaves your computer"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
