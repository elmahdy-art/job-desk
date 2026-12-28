"""Checks how the desk asks an AI, for free. Every AI in here is played, see fake_ais.py. No real one is ever started or asked, and that is a test too. "Try your AI"
in Set up has a file of its own, test_tryout.py.

    python tests/test_ai.py
    python tests/test_ai.py Ends      one group

It needs Python and nothing else. Every test has a desk of its own, in a folder that is thrown away."""
import contextlib
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

import test_page   # it says where the desk is, so it comes before everything that needs it
import fake_ais
import desk
from desk import ai, form, profile, programs, reader, tryout
from samples import fake_model
from test_page import ROOT, THROWAWAY, answers

PLANS, WEB = ("code", "codex"), ("claude", "other", "local")
EVERYBODY = (*PLANS, *WEB)
PROGRAM = {"code": "claude", "codex": "codex"}
TITLE = {"code": "Claude Code", "codex": "Codex", "claude": "Anthropic", "other": "ai.invented.example", "local": "The model on this computer"}
ME, ASK, JOB, KEY, BELONGS, _ = tryout.postings()[0]
QUESTION, FORM = reader.request(ASK, JOB), reader.form(ASK)
ON_WINDOWS = os.name == "nt"
# Everything a program of an AI may get of the desk's surroundings, written here by hand and not taken from the desk.
MAY_HAVE = set("""PATH PATHEXT SYSTEMROOT SYSTEMDRIVE WINDIR COMSPEC OS PROCESSOR_ARCHITECTURE NUMBER_OF_PROCESSORS USERPROFILE HOMEDRIVE HOMEPATH HOME USERNAME USER LOGNAME
    APPDATA LOCALAPPDATA PROGRAMDATA PROGRAMFILES PROGRAMFILES(X86) PROGRAMW6432 LANG LC_ALL LC_CTYPE TZ HTTP_PROXY HTTPS_PROXY NO_PROXY NODE_EXTRA_CA_CERTS SSL_CERT_FILE
    SSL_CERT_DIR TEMP TMP TMPDIR""".split())
OF_THEIR_OWN = {"code": {"CLAUDE_CONFIG_DIR", "CLAUDE_CODE_GIT_BASH_PATH", "DISABLE_AUTOUPDATER", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC", "CLAUDE_CODE_DISABLE_ARTIFACT",
                         "CLAUDE_CODE_DISABLE_AUTO_MEMORY", "CLAUDE_CODE_SKIP_PROMPT_HISTORY", "CLAUDE_CODE_MAX_RETRIES", "ANTHROPIC_CONFIG_DIR"},
                "codex": {"CODEX_HOME", "CODEX_CA_CERTIFICATE"}}

# Two desks of their own, in a program of their own: one that read keys out of a file when it started, and one that is ended in the middle of a question.
WITH_A_FILE = """
import importlib, json, os, sys
sys.path[:0] = sys.argv[2:4]
import fake_boards, fake_ais, desk
from desk import ai
os.environ["JOBDESK_ENV"] = sys.argv[1]
importlib.reload(desk)
with fake_ais.Played() as ais:
    for name, which in (("claude", "code"), ("codex", "codex")):
        ais.program(name)
        ai.signed_in(which), ai.ask(which, "fixed", "QUESTIONS\\nwork: x\\nTHE POSTING\\nposting: a", {})
    print(json.dumps([os.environ.get("ANTHROPIC_API_KEY"), os.environ.get("JOBDESK_AI_KEY"), desk.setting("JOBDESK_AI_KEY"), ais.started]))
"""
THAT_CRASHES = """
import sys, threading, time
sys.path[:0] = sys.argv[1:3]
import fake_boards, fake_ais
from desk import ai
ais = fake_ais.Played().__enter__()
ais.program(sys.argv[3], sys.argv[4] == "script", does="hang")
threading.Thread(target=ai.ask, args=({"claude": "code"}.get(sys.argv[3], sys.argv[3]), "fixed", "question", {}), daemon=True).start()
while not ais.children:
    time.sleep(0.05)
print(ais.started[0]["pid"], *ais.children, flush=True)
time.sleep(60)
"""


class Played(unittest.TestCase):
    """A computer on which every AI is played."""

    def setUp(self):
        self.home, self.room = (Path(tempfile.mkdtemp(dir=THROWAWAY.name)) for _ in range(2))
        self.enterContext(mock.patch.object(tempfile, "tempdir", str(self.room)))   # so that no other test at work puts something there
        self.ais = self.enterContext(fake_ais.Played())
        ai._PLAIN.clear()

    def there(self, which: str, script: bool = False, **does) -> None:
        self.ais.program(PROGRAM[which], script, **does) if which in PROGRAM else self.ais.web(which, **does)

    def say(self, which: str, question: str = QUESTION, fixed: str = reader.RULES, **more) -> ai.Said:
        return ai.ask(which, fixed, question, FORM, **more)

    def rooms(self) -> list[str]:
        return [one.name for one in self.room.glob(f"{programs.ROOM}*")]


# ---------------------------------------------------------------- no real one, ever
class Guard(Played):
    """Loading fake_boards.py is enough, and every test and the demo do that."""

    def test_no_test_can_start_or_ask_a_real_one(self):
        for real in (str(self.home / "claude.exe"), "nowhere/codex", sys.executable):   # none of these is a real AI, also not when this very rule is broken
            with self.assertRaisesRegex(AssertionError, "a test tried to start"):
                programs.run(lambda room: [real, "--version"])
        self.assertEqual((programs.find("claude"), programs.find("codex")), ("", ""), "whatever is on this computer")
        for address in (ai.ANTHROPIC, "http://localhost:1234/v1/chat/completions", "https://api.openai.com/v1/chat/completions"):
            with self.assertRaisesRegex(AssertionError, "a test tried to ask"):
                ai._send(urllib.request.build_opener(), urllib.request.Request(address, b"{}"))
        for port in (1234, 11434):
            for host in ("127.0.0.1", "localhost"):
                with self.assertRaisesRegex(AssertionError, "a test tried to reach the AI programs"):
                    urllib.request.urlopen(f"http://{host}:{port}/v1/models", timeout=5)

    def test_every_other_desk_that_a_test_starts_is_told_too(self):
        """The real way to start or ask one says no as long as JOBDESK_NO_AI is there, and whatever a test starts gets that name."""
        self.assertEqual(os.environ["JOBDESK_NO_AI"], "yes")
        with self.assertRaises(programs.CantStart):
            fake_ais.really_start([sys.executable, "-c", "pass"], self.home, dict(os.environ), {})
        with self.assertRaises(ai._Bad):
            fake_ais.really_send(urllib.request.build_opener(), urllib.request.Request(ai.ANTHROPIC, b"{}"))
        words = ("import sys, json, socket; from desk import ai, programs; programs.find = lambda name: sys.executable; socket.socket.connect = None; "
                 "print(json.dumps([[said.problem, said.over] for said in (ai.ask(which, 'a', 'b', {}) for which in ('code', 'codex', 'claude', 'local'))]))")
        said = subprocess.run([sys.executable, "-c", words], cwd=ROOT, capture_output=True, encoding="utf-8", timeout=60,
                              env={**os.environ, "ANTHROPIC_API_KEY": fake_ais.KEY, "PYTHONDONTWRITEBYTECODE": "1"})
        for problem, over in json.loads(said.stdout):
            self.assertIn("JOBDESK_NO_AI is set", problem)
            self.assertTrue(over)

    def test_every_test_file_and_the_demo_load_it(self):
        self.assertIn("import fake_ais", (ROOT / "tests" / "fake_boards.py").read_text(encoding="utf-8"))
        for file in (ROOT / "tests").glob("*.py"):
            words = file.read_text(encoding="utf-8")
            if file.name.startswith("test_") and re.search(r"^(?:from|import) desk\b", words, re.M):
                self.assertRegex(words, r"(?m)^ *(?:import|from) (?:fake_boards|test_page)\b", file.name)
        self.assertIn("import fake_boards", (ROOT / "tests" / "demo_page.py").read_text(encoding="utf-8"))

    def test_what_a_played_one_writes_down_is_whole_as_soon_as_it_is_there(self):
        """The tests look at it while the program still runs. On a busy computer they found half of it once, and five of them failed for that."""
        self.there("code")
        asking = threading.Thread(target=self.say, args=("code", QUESTION + "long " * 600_000), daemon=True)
        asking.start()
        halves = 0
        while asking.is_alive():
            try:
                self.assertLessEqual(len(self.ais.started), 1)
            except ValueError:   # half of one is no JSON
                halves += 1
        self.assertEqual((halves, len(self.ais.started)), (0, 1))

    def test_one_place_asks_an_ai_and_three_kinds_of_rounds_go_through_it(self):
        """Whoever wants to ask one goes through rounds.py, which has the money and Stop. "Try your AI" does that with the invented postings and nothing else, postings.py with the real ones, and scout.py with one question that may search the web."""
        asks, rounds_of = [], []
        for file in (ROOT / "desk").glob("*.py"):
            words = file.read_text(encoding="utf-8")
            asks += [file.name] * len(re.findall(r"\bai\.(?:ask|signed_in)\(", words))
            rounds_of += [file.name] * len(re.findall(r"\(rounds\.Rounds\)", words))
            if file.name not in ("ai.py", "rounds.py", "tryout.py", "postings.py", "byself.py", "scout.py"):
                self.assertNotRegex(words, r"(?m)\bai\.(?!py)\w|^ *(?:from|import)\b.*\bai\b", file.name)
            if file.name not in ("ai.py", "timers.py", "programs.py"):
                self.assertNotRegex(words, r"\bprograms\.(?!py)|(?m:^import subprocess)", file.name)
        self.assertEqual((asks, sorted(rounds_of)), (["rounds.py"] * 2, ["postings.py", "scout.py", "tryout.py"]))
        self.assertEqual([file.name for file in (ROOT / "desk").glob("*.py") if "search=True" in file.read_text(encoding="utf-8")], ["ai.py", "scout.py"], "and only the scout lets one search")
        self.assertNotRegex((ROOT / "desk" / "byself.py").read_text(encoding="utf-8"), r"\bai\.(?!KINDS|in_the_file|py)\w", "it only looks which AI it is and where its key stands")
        invented = {job["id"] for who in ("sam", "grace", "omar") for job in json.loads((ROOT / "samples" / who / "postings.json").read_text(encoding="utf-8"))}
        self.assertEqual({job["id"] for _, _, job, *_ in tryout.postings()}, invented)
        self.assertEqual((len(tryout.postings()), sum(len(ask) for _, ask, *_ in tryout.postings())), (27, 207))


# ---------------------------------------------------------------- one call for all of them
class Asks(Played):
    def test_every_ai_is_asked_in_one_way_and_answers_in_one_form(self):
        for which, script in (("code", False), ("code", True), ("codex", False), ("codex", True), ("claude", False), ("other", False), ("local", False)):
            with self.subTest(which, script=script):
                if script and not ON_WINDOWS:
                    self.skipTest("a .cmd is for Windows")
                self.there(which, script)
                said = self.say(which)
                self.assertEqual((said.problem, said.over), ("", False))
                self.assertEqual(reader.read_reply(said.text, ASK, JOB), KEY)
                self.assertGreater(said.seconds, 0)
                self.assertGreater(said.used[0], 100)
                self.assertEqual(said.used[1], 200)
                self.assertEqual(said.model, {"code": "claude-opus-5-6", "codex": "", "claude": "claude-opus-5-6", "other": "invented-large", "local": "local-model"}[which])

    def test_each_one_hears_the_fixed_text_the_question_and_the_form(self):
        for which in EVERYBODY:
            self.there(which)
            self.say(which)
        claude, codex = self.ais.questions
        self.assertEqual((claude["came"], claude["beside"]), (QUESTION, {"fixed.txt": reader.RULES}))
        self.assertEqual((codex["came"], codex["beside"]), (QUESTION, {"form.json": json.dumps(FORM), "fixed.txt": reader.RULES}), "the fixed text takes the place of its own long instructions")
        self.assertRegex(" ".join(codex["words"]), r"-c model_instructions_file=\S.*[\\/]fixed\.txt$")
        one, other, local = (asked["body"] for asked in self.ais.asked)
        self.assertEqual((one["system"], one["messages"], one["output_config"]["format"]["schema"]), (reader.RULES, [{"role": "user", "content": QUESTION}], FORM))
        for body in (other, local):
            self.assertEqual(body["messages"], [{"role": "system", "content": reader.RULES}, {"role": "user", "content": QUESTION}])
            self.assertEqual(body["response_format"]["json_schema"]["schema"], FORM)
        self.assertEqual([asked["path"] for asked in self.ais.asked], ["/claude/v1/messages", "/other/v1/chat/completions", "/local/v1/chat/completions"])

    def test_the_form_has_nothing_in_it_but_the_questions_and_their_answers(self):
        self.assertEqual(set(FORM["properties"]), set(ASK))
        self.assertEqual((FORM["required"], FORM["additionalProperties"]), (list(ASK), False))
        for name, one in FORM["properties"].items():
            self.assertEqual((one["required"], one["additionalProperties"]), (["answer", "quote"], False))
            self.assertEqual(one["properties"]["answer"].get("enum"), None if name == "kind" else [*ASK[name][1], "not stated"])

    def test_nobody_is_an_answer_too(self):
        said = self.say("none")
        self.assertEqual((said.text, said.over, said.used), ("", True, (0, 0)))
        self.assertIn("nobody was asked", said.problem)
        self.assertEqual((ai.lacks("none"), ai.price("none")), ("", (0.0, 0.0)))

    def test_no_question_knows_an_earlier_one(self):
        for which in EVERYBODY:
            self.there(which)
            for n in (1, 2):
                self.say(which, QUESTION.replace("QUESTIONS", f"QUESTIONS number {n}"))
        heard = [one["came"] for one in self.ais.questions] + [json.dumps(one["body"]) for one in self.ais.asked]
        self.assertEqual([("number 1" in one, "number 2" in one) for one in heard], [(True, False), (False, True)] * 5)

    def test_another_ai_can_speak_the_form_of_anthropic(self):
        self.there("other")
        with mock.patch.dict(os.environ, JOBDESK_AI_URL=fake_ais.OTHER + "/messages"):
            said = self.say("other")
        self.assertEqual((said.problem, said.model), ("", "invented-large"))
        self.assertEqual((self.ais.asked[0]["path"], self.ais.asked[0]["headers"].get("X-Api-Key")), ("/other/v1/messages", fake_ais.KEY))

    def test_the_settings_pick_the_model(self):
        for which in EVERYBODY:
            self.there(which)
        with mock.patch.dict(os.environ, JOBDESK_CLAUDE_MODEL="haiku", JOBDESK_CODEX_MODEL="invented-5", JOBDESK_MODEL="claude-haiku-5-5", JOBDESK_AI_MODEL="invented-small",
                             JOBDESK_LOCAL_MODEL="invented/tiny:4b"):
            self.assertEqual([self.say(which).model for which in EVERYBODY], ["claude-haiku-5-5", "invented-5", "claude-haiku-5-5", "invented-small", "invented/tiny:4b"])

    def test_a_setting_that_changes_in_the_file_counts_right_away(self):
        """Somebody puts their key into .env while the desk is open, and takes it out again."""
        file = self.home / "settings"
        with mock.patch.object(desk, "SETTINGS", file), mock.patch.dict(os.environ):
            self.assertIn("There is no key for Claude yet", ai.lacks("claude"))
            file.write_text(f"ANTHROPIC_API_KEY={fake_ais.KEY}\n", encoding="utf-8")
            self.assertEqual(ai.lacks("claude"), "")
            file.write_text("ANTHROPIC_API_KEY=\n", encoding="utf-8")
            self.assertIn("There is no key for Claude yet", ai.lacks("claude"))
            with mock.patch.dict(desk._FROM_THE_FILE, ANTHROPIC_API_KEY="an-old-one"), mock.patch.dict(os.environ, ANTHROPIC_API_KEY="an-old-one"):
                self.assertIn("There is no key for Claude yet", ai.lacks("claude"), "also one that was in the file when the desk was started")
            with mock.patch.dict(os.environ, ANTHROPIC_API_KEY="set-before"):
                self.assertEqual(ai.lacks("claude"), "", "one that never came from the file stays")


# ---------------------------------------------------------------- what it gets, and what not
class Alone(Played):
    """What a program of an AI on a plan really got, as it wrote it down itself."""
    KEYS = {"ANTHROPIC_API_KEY": "one", "ANTHROPIC_AUTH_TOKEN": "two", "OPENAI_API_KEY": "three", "CODEX_API_KEY": "four", "CODEX_ACCESS_TOKEN": "five", "CLAUDE_CODE_OAUTH_TOKEN": "six",
            "ANTHROPIC_BASE_URL": "https://seven.example.org", "CLAUDE_CODE_USE_BEDROCK": "1", "AWS_SECRET_ACCESS_KEY": "nine", "JOBDESK_AI_KEY": "ten", "anthropic_api_key": "one",
            "MY_OWN_SECRET": "eleven", "CLAUDECODE": "1", "CLAUDE_CODE_ENTRYPOINT": "cli", "NODE_OPTIONS": "--require=twelve.js", "PYTHONPATH": "thirteen", "REED_KEY": "fourteen"}

    def all_ways(self):
        """Every program, started directly and through a .cmd."""
        for which in PLANS:
            for script in (False, True)[:1 + ON_WINDOWS]:
                with self.subTest(which, script=script):
                    self.there(which, script)
                    yield which

    def test_no_key_gets_in_whatever_it_is_called(self):
        with mock.patch.dict(os.environ, {name: f"secret {value}" for name, value in self.KEYS.items()}):
            for which in self.all_ways():
                self.assertEqual((ai.signed_in(which), self.say(which).problem), ("", ""))
                for one in self.ais.started[-2:]:
                    names = {name.upper() for name in one["around"]}
                    self.assertEqual(names - MAY_HAVE - OF_THEIR_OWN[which] - {"PROMPT"}, set(), "PROMPT is from cmd.exe")
                    self.assertNotIn("secret", json.dumps(one))

    def test_not_even_one_that_stands_in_the_file_with_the_settings(self):
        """The desk reads .env into its own surroundings when it starts. This looks at a desk of its own that did."""
        file = self.home / "settings"
        file.write_text("\n".join(f"{name}=secret {value}" for name, value in self.KEYS.items()), encoding="utf-8")
        ran = subprocess.run([sys.executable, "-c", WITH_A_FILE, str(file), str(ROOT), str(ROOT / "tests")], capture_output=True, encoding="utf-8", timeout=60,
                             env={name: value for name, value in os.environ.items() if name.upper() not in {one.upper() for one in self.KEYS}})
        self.assertEqual(ran.returncode, 0, ran.stderr)
        around, other, by_name, started = json.loads(ran.stdout)
        self.assertEqual((around, other, by_name), ("secret one", None, "secret ten"), "the desk has them, or this test proves too little")
        self.assertEqual(len(started), 4)
        self.assertNotIn("secret", json.dumps(started))

    def test_it_starts_in_an_empty_folder_that_is_gone_afterwards(self):
        for which in self.all_ways():
            self.say(which)
            one = self.ais.questions[-1]
            self.assertEqual(one["in_here"], [])
            self.assertEqual(list(one["beside"]), ["fixed.txt"] if which == "code" else ["fixed.txt", "form.json"])
            self.assertFalse(Path(one["here"]).parent.exists())
            for name in ("TEMP", "TMP", "TMPDIR"):
                self.assertEqual(Path(one["around"][name]), Path(one["here"]).parent / "temp", "what it puts away is gone with it")
        self.assertEqual(self.rooms(), [])

    def test_the_question_comes_in_by_itself_and_never_on_the_command_line(self):
        """Every other program of the person can read a command line."""
        for which in self.all_ways():
            for _, ask, job, *_ in tryout.postings()[:2]:
                ai.ask(which, reader.RULES, reader.request(ask, job), reader.form(ask))
            one, two = self.ais.questions[-2:]
            self.assertIn(tryout.postings()[0][2]["text"], one["came"])
            self.assertNotEqual(one["came"], two["came"])
            lines = [" ".join(it["words"]).replace(str(Path(it["here"]).parent), "ROOM") for it in (one, two)]
            self.assertEqual(*lines)
            for words in [*ASK, JOB["title"], JOB["employer"], "posting", "deal"]:
                self.assertNotIn(words, lines[0].replace("--system-prompt-file", ""))

    def test_claude_code_only_answers(self):
        self.there("code")
        self.say("code")
        words = self.ais.questions[0]["words"]
        for name, value in (("--tools", ""), ("--disallowedTools", "mcp__*"), ("--setting-sources", "project"), ("--output-format", "stream-json"), ("--effort", "low")):
            self.assertEqual(words[words.index(name) + 1], value)
        for name in ("-p", "--safe-mode", "--strict-mcp-config", "--no-session-persistence", "--disable-slash-commands", "--no-chrome"):
            self.assertIn(name, words)
        around = self.ais.questions[0]["around"]
        self.assertEqual((around["CLAUDE_CODE_DISABLE_AUTO_MEMORY"], around["CLAUDE_CODE_SKIP_PROMPT_HISTORY"]), ("1", "1"))
        self.assertNotRegex(" ".join(words), "dangerously|bypass|--allow|--continue|--resume|--mcp-config|--add-dir")

    def test_codex_only_answers(self):
        self.there("codex")
        self.say("codex")
        words = self.ais.questions[0]["words"]
        self.assertEqual((words[:2], words[words.index("--sandbox") + 1]), (["exec", "-"], "read-only"))
        for name in ("--ephemeral", "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check"):
            self.assertIn(name, words)
        for off in ("features.shell_tool=false", "web_search=disabled", "features.apps=false", "features.hooks=false", "features.memories=false", "project_doc_max_bytes=0",
                    "history.persistence=none"):
            self.assertIn(f"-c {off}", " ".join(words))
        self.assertNotRegex(" ".join(words), "dangerously|bypass|full-auto|danger-full-access|workspace-write|resume")

    def test_the_page_says_what_codex_reads_of_the_person_all_the_same(self):
        self.assertIn("AGENTS.md", form.WHAT_IT_TAKES["codex"])
        self.assertIn("AGENTS.md", (ROOT / "README.md").read_text(encoding="utf-8"))

    def test_an_answer_that_used_a_tool_does_not_count(self):
        for which in PLANS:
            self.there(which, does="tool")
            said = self.say(which)
            self.assertEqual((said.text, said.over), ("", True))
            self.assertIn("used a tool of its own", said.problem)

    def test_a_key_goes_only_to_its_own_address(self):
        for which in WEB:
            self.there(which)
            self.say(which)
        for asked, name in zip(self.ais.asked, ("X-Api-Key", "Authorization", None)):
            held = {one: value for one, value in asked["headers"].items() if fake_ais.KEY in value}
            self.assertEqual(list(held), [name] if name else [], asked["which"])
            self.assertNotIn(fake_ais.KEY, json.dumps(asked["body"]) + asked["path"])

    def test_two_people_who_only_differ_in_what_is_private_send_the_same(self):
        """Letter for letter, with every AI: what goes in, the command line, the surroundings, the files, and what goes over the web. And the two differ in every
        private thing there is: the lowest pay, the rules about pay and the three private answers."""
        breakers = {"travel": "rule out", "shifts": "tell me"}
        two = ((answers("grace", pay={"lowest": 45678}, deal_breakers=breakers | {"degree": "rule out", "licence": "rule out", "permit": "rule out"}),
                "- [x] Skip jobs that pay \u00a344,000 a year or less.\n- [x] Nothing below 45678\n"),
               (answers("grace", name="Zebulon", pay={"lowest": 0}, deal_breakers=breakers), ""))
        for which in EVERYBODY:
            heard = []
            for raw, about_pay in two:
                home = Path(tempfile.mkdtemp(dir=THROWAWAY.name))
                me = profile.load(raw | {"reader": {"model": which, "most_per_day": 5}})
                profile.save(me, home / "profile.json")
                (home / "pay_rules.md").write_text(about_pay, encoding="utf-8")
                fake_model.watch(me)
                self.addCleanup(fake_model.reset)
                with fake_ais.Played() as self.ais, mock.patch.dict(os.environ, JOBDESK_FOLDER=str(home)):
                    self.there(which)
                    trying = tryout.Tryout(home)
                    trying.start(me["reader"])
                    trying.round.thread.join(60)
                    self.assertEqual(trying.known()[which]["postings"], 27)
                    self.assertEqual(self.ais.leaks(), [])
                    heard.append(sorted(json.dumps(one, sort_keys=True) for one in self.same(self.ais.started) + self.same(self.ais.asked)))
            self.assertEqual(len(heard[0]), 28 if which in PLANS else 27)
            self.assertEqual(*heard, which)
            self.assertNotRegex("".join(heard[0]), r"45.?678|44,000 a year or less|Zebulon|Grace")

    @staticmethod
    def same(some: list[dict]) -> list[dict]:
        """Without what is another one every time: the number of the program, the name of its folder, the played address and the moment."""
        plain = []
        for one in some:
            words = json.dumps({name: value for name, value in one.items() if name not in ("pid", "at")})
            words = re.sub(rf"{programs.ROOM}\w+", "ROOM", words)
            plain.append(json.loads(re.sub(r"127\.0\.0\.1:\d+|jobdesk-played-\w+", "PLAYED", words)))
        return plain


# ---------------------------------------------------------------- what can go wrong
class Troubles(Played):
    """Each one is told in one plain sentence of the desk, and what the other side said is never in it."""
    PROGRAMS = {   # (what it says, does the next question end the same way)
        "signed out": ("Nobody is signed in to {}", True), "expired": ("Nobody is signed in to {}", True), "limit": ("You have reached the limit of your plan in {}", True),
        "week": ("You have reached the limit of your plan in {}", True), "wants money": ("{} wants money on top of your plan", True), "old": ("{} did not understand the desk", True),
        "busy": ("{} could not answer just now, because too many people ask it", False), "model": ("{} does not know this model, or your plan does not have it", True),
        "odd": ("{} stopped, and the desk does not know why", False), "nothing": ("{} stopped, and the desk does not know why", False), "empty": ("{} sent an empty answer", False),
        "floods": ("{} stopped, and the desk does not know why", False), "deaf": ("{} stopped, and the desk does not know why", False)}
    SERVERS = {    # and how often it was asked
        401: ("{} did not take your key", True, 1), 402: ("Your account at {} has no credit left", True, 1), 403: ("{} does not let this key use this model", True, 1),
        404: ("{} does not know this model, or there is nothing at this address", True, 1), 413: ("This posting is longer than {} takes", False, 1),
        429: ("{} was asked too often", True, 3), 500: (r"{} could not answer just now \(it said 500\)", False, 3), 529: (r"{} could not answer just now \(it said 529\)", False, 3),
        400: (r"{} did not take the question \(it said 400\)", False, 2),
        "drops": ("The line to {} broke off", False, 1), "garbled": ("{} sent something the desk can't read", False, 1), "empty": ("{} sent an empty answer", False, 1),
        "refuses": ("{} did not want to answer this one", False, 1), "half": ("The answer of {} was longer than the desk allows", False, 1),
        "elsewhere": ("{} pointed to another address", True, 1)}

    def plain(self, said: ai.Said, words: str, over: bool) -> None:
        self.assertRegex(said.problem, words)
        self.assertEqual((said.text, said.over), ("", over))
        self.assertNotRegex(said.problem, r"secret|somewhere|\\|/usage|API Error|invented words|sk-|http|\{|Traceback|\n")
        self.assertRegex(said.problem, r"\.$")

    def test_a_program_that_can_not_go_on(self):
        for which in PLANS:
            for does, (words, over) in self.PROGRAMS.items():
                with self.subTest(which, does=does):
                    self.there(which, does=does)
                    self.plain(self.say(which), words.format(TITLE[which]), over)

    def test_the_hour_at_which_the_plan_opens_again(self):
        for does, words in (("limit", "It opens again at 3:45pm."), ("week", "It opens again at Mon 12:00am.")):
            self.there("code", does=does)
            self.assertTrue(self.say("code").problem.endswith(words))
        self.there("codex", does="limit")
        self.assertTrue(self.say("codex").problem.endswith("the limit of your plan in Codex."))

    def test_a_program_that_a_key_pays_for_is_not_asked_again(self):
        """Its plan has no part in it then, so every question would cost money. It says so itself, before the first question and with every answer."""
        for which, signed in (("code", "key"), ("code", "helper"), ("code", "cloud"), ("codex", "key")):
            self.there(which, signed=signed)
            self.assertIn("is signed in with a key, so every question would be paid for one by one", ai.signed_in(which))
        for source in ("ANTHROPIC_API_KEY", "apiKeyHelper", "/login managed key"):
            self.there("code", pays=source)
            said = self.say("code")
            self.assertEqual((said.text, said.over), ("", True))
            self.assertIn("signed in with a key", said.problem)
        self.there("code", does="no credit", pays="none")
        self.assertIn("signed in with a key", self.say("code").problem)
        self.there("code", does="well", pays="oauth")
        self.assertEqual(self.say("code").problem, "")

    def test_it_stops_before_paid_use_after_the_plan(self):
        self.there("code", does="almost used up")
        said = self.say("code")
        self.assertTrue(said.text and said.over, "this answer counts, and it is the last one")
        self.assertIn("The desk stopped before it costs you anything.", said.problem)

    def test_nobody_is_signed_in_or_it_is_not_there(self):
        for which in PLANS:
            self.assertIn({"code": "The desk did not find Claude Code on this computer. Get", "codex": "The desk did not find Codex on this computer, not as the command codex and not "
                           "inside the ChatGPT app either. Get"}[which], ai.lacks(which), "somebody with the app has to hear that the desk has looked there")
            self.assertEqual(ai.lacks(which), ai.signed_in(which))
            self.assertEqual((self.say(which).problem, self.say(which).over), (ai.lacks(which), True))
            self.there(which, signed="nobody")
            self.assertEqual(ai.lacks(which), "", "looking starts nothing, so it can't know that yet")
            self.assertRegex(ai.signed_in(which), rf"^Nobody is signed in to {TITLE[which]} on this computer. Open .*type {PROGRAM[which]}\b.* and sign in with your")
            self.ais.does(PROGRAM[which], signed="plan")
            self.assertEqual(ai.signed_in(which), "")
        self.assertEqual([one["words"] for one in self.ais.started], [["auth", "status"]] * 2 + [["login", "status"]] * 2, "and that asks no model anything")

    def test_an_ai_over_the_web_that_can_not_go_on(self):
        for which in WEB:
            for does, (words, over, times) in self.SERVERS.items():
                with self.subTest(which, does=does):
                    ai._PLAIN.clear()
                    self.ais.asked.clear()
                    self.there(which, does=does, wait="0")
                    self.plain(self.say(which), words.format(re.escape(TITLE[which])), over)
                    self.assertEqual(len(self.ais.asked), times)
                    self.assertEqual({one["which"] for one in self.ais.asked}, {which}, "it follows nobody to another address")

    def test_an_account_without_credit_is_not_asked_again(self):
        for kind in ("billing_error", "insufficient_quota"):
            for does in (400, 403, 429):
                self.ais.asked.clear()
                self.there("other", does=does, kind=kind, wait="0")
                self.plain(self.say("other"), "Your account at ai.invented.example has no credit left", True)
                self.assertEqual(len(self.ais.asked), 1)

    def test_one_that_is_only_busy_is_asked_again(self):
        self.there("claude", does=[529, 429, "well"], wait="0")
        said = self.say("claude")
        self.assertEqual((said.problem, len(self.ais.asked)), ("", 3))
        self.there("claude", does=[529] * 9 + ["well"], wait="0")
        self.assertIn("could not answer just now", self.say("claude").problem)
        self.ais.asked.clear()
        self.there("claude", does=[429, "well"], wait="3600")
        self.assertIn("asked too often", self.say("claude", seconds=5).problem, "an hour is longer than there is")
        self.assertEqual(len(self.ais.asked), 1)

    def test_one_that_knows_no_fixed_form_is_asked_without_it(self):
        """Once it has said so, it is asked in words right away. The fixed text asks for the same form."""
        for which in WEB:
            self.ais.asked.clear()
            self.there(which, does="plain")
            self.assertEqual([self.say(which).problem for _ in range(2)], ["", ""])
            self.assertEqual(["output_config" in one["body"] or "response_format" in one["body"] for one in self.ais.asked], [True, False, False])

    def test_nobody_answers_at_the_address(self):
        self.there("local")
        self.ais.closed("local")
        said = self.say("local")
        self.assertRegex(said.problem, "^No model answers on this computer. Open LM Studio, load a model and start its server, or start Ollama.")
        self.there("claude")
        self.ais.closed("claude")
        self.assertEqual((self.say("claude").problem, self.say("claude").used), ("This computer could not reach Anthropic.", (0, 0)))

    def test_settings_that_can_not_be_right(self):
        self.there("other")
        for name, value, words in (("JOBDESK_AI_URL", "http://ai.invented.example/v1", "has to start with https://"), ("JOBDESK_AI_URL", "https://me:secret@ai.invented.example", "has to start with https://"),
                                   ("JOBDESK_AI_URL", "", "does not know yet which AI"), ("JOBDESK_AI_URL", "https://[", "has to start with https://"),
                                   ("JOBDESK_AI_KEY", "", "There is no key for ai.invented.example yet"), ("JOBDESK_AI_KEY", "a key", "can't be a key"),
                                   ("JOBDESK_AI_MODEL", "", "which model to ask for"), ("JOBDESK_AI_MODEL", "a & b", "is not the name of a model")):
            with self.subTest(name, value=value), mock.patch.dict(os.environ, {name: value}):
                self.assertIn(words, ai.lacks("other"))
                self.assertTrue(self.say("other").over)
        self.there("local")
        for name, value, words in (("JOBDESK_LOCAL_URL", "http://192.168.1.20:1234/v1", "not an address on this computer"),
                                   ("JOBDESK_LOCAL_URL", "http://localhost.example.org/v1", "not an address on this computer"),
                                   ("JOBDESK_LOCAL_MODEL", "invented:120b-cloud", "does not run on this computer but at Ollama"), ("JOBDESK_LOCAL_MODEL", "a\tb", "is not the name of a model")):
            with self.subTest(name, value=value), mock.patch.dict(os.environ, {name: value}):
                self.assertIn(words, ai.lacks("local"))
                self.assertEqual((self.say("local").over, self.say("local").used), (True, (0, 0)))
        self.assertEqual(self.ais.asked, [], "nothing was sent")
        self.there("code")
        with mock.patch.dict(os.environ, JOBDESK_CLAUDE_MODEL="--mcp-config evil.json"):
            self.assertIn("JOBDESK_CLAUDE_MODEL in .env is not the name of a model", self.say("code").problem)
        self.assertEqual(self.ais.started, [])

    def test_only_words_in_the_form_count_as_an_answer(self):
        """What is around them does no harm, and what is no answer rules nothing out."""
        for which in EVERYBODY:
            self.there(which, does="wrapped")
            self.assertEqual(reader.read_reply(self.say(which).text, ASK, JOB), KEY)
            self.there(which, does="made up")
            made_up = reader.read_reply(self.say(which).text, ASK, JOB)
            self.assertLessEqual({one["answer"] for one in made_up.values()}, {"unsure", "not stated"})
            self.assertEqual(tryout.lands(ME, JOB, made_up)[:3], "mai")
            self.there(which, does="badly")
            with self.assertRaises(ValueError):
                reader.read_reply(self.say(which).text, ASK, JOB)
        self.there("local", does="thinks")
        self.assertEqual(reader.read_reply(self.say("local").text, ASK, JOB), KEY, "a model that thinks out loud first")


# ---------------------------------------------------------------- it ends
class Ends(Played):
    def in_time(self, seconds: float):
        """Whatever happens in here is over within these seconds."""
        @contextlib.contextmanager
        def clock():
            begun = time.monotonic()
            yield
            self.assertLess(time.monotonic() - begun, seconds)
        return clock()

    def nothing_runs(self) -> None:
        for pid in [one["pid"] for one in self.ais.started] + self.ais.children:
            self.assertTrue(fake_ais.gone(pid), f"{pid} still runs")

    def until(self, true, seconds: float = 20) -> None:
        end = time.monotonic() + seconds
        while not true():
            self.assertLess(time.monotonic(), end, "it never came to that")
            time.sleep(0.02)

    def test_one_that_hangs_is_ended_with_everything_it_has_started(self):
        for which in PLANS:
            for script in (False, True)[:1 + ON_WINDOWS]:
                with self.subTest(which, script=script), self.in_time(20):
                    self.there(which, script, does="hang")
                    before = len(self.ais.children)
                    said = self.say(which, seconds=3)
                    self.assertIn(f"{TITLE[which]} did not answer within 3 seconds, so the desk ended it.", said.problem)
                    self.assertEqual((said.text, said.used, len(self.ais.children)), ("", None, before + 1))
                    self.nothing_runs()

    def test_what_it_leaves_behind_after_a_good_answer_ends_too(self):
        for which in PLANS:
            self.there(which, does="leaves one")
            self.assertEqual(self.say(which).problem, "")
        self.assertEqual(len(self.ais.children), 2)
        self.nothing_runs()

    def test_stop_is_heard_at_once(self):
        for which in EVERYBODY:
            with self.subTest(which), self.in_time(15):
                self.there(which, does="hang" if which in PLANS else "silent")
                stop, said = ai.Stop(), []
                asking = threading.Thread(target=lambda: said.append(self.say(which, stop=stop)), daemon=True)
                begun = len(self.ais.children), len(self.ais.asked)
                asking.start()
                self.until(lambda: (len(self.ais.children), len(self.ais.asked)) != begun)
                pressed = time.monotonic()
                stop()
                asking.join(10)
                self.assertLess(time.monotonic() - pressed, 8)
                self.assertEqual((said[0].text, said[0].problem), ("", "You stopped it."))
                self.assertEqual(self.say(which, stop=stop).text, "", "and nothing starts after it")
        self.nothing_runs()

    def test_a_safe_line_is_heard_the_same_way(self):
        """Every AI over the web is asked over TLS, and the played ones are not. So here is one that is. The two know each other by a word and not by a certificate,
        which only works up to TLS 1.2."""
        def met(kind, tell) -> ssl.SSLContext:
            one = ssl.SSLContext(kind)
            one.check_hostname, one.verify_mode, one.maximum_version = False, ssl.CERT_NONE, ssl.TLSVersion.TLSv1_2
            one.set_ciphers("PSK")
            getattr(one, tell)((lambda hint: ("desk", b"invented")) if kind == ssl.PROTOCOL_TLS_CLIENT else (lambda name: b"invented"))
            return one

        said, silent = [], threading.Event()

        def answer(line) -> None:
            with contextlib.suppress(OSError), met(ssl.PROTOCOL_TLS_SERVER, "set_psk_server_callback").wrap_socket(line, server_side=True) as safe:
                heard = b""
                while not heard.endswith(b"}") and (piece := safe.recv(100_000)):   # a line that is closed with something unread in it breaks off for the other side
                    heard += piece
                said.append(heard)
                if silent.is_set():
                    time.sleep(8)
                time.sleep(0.6)   # longer than the desk listens without looking up
                safe.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 12\r\nConnection: close\r\n\r\n{"a": "yes"')
                time.sleep(0.6)
                safe.sendall(b"}")

        with socket.create_server(("127.0.0.1", 0)) as there:
            def wait_for_three() -> None:
                with contextlib.suppress(OSError):
                    for _ in range(3):
                        threading.Thread(target=answer, args=(there.accept()[0],), daemon=True).start()

            threading.Thread(target=wait_for_three, daemon=True).start()
            address = f"https://127.0.0.1:{there.getsockname()[1]}/v1"
            with mock.patch.object(ssl, "create_default_context", lambda: met(ssl.PROTOCOL_TLS_CLIENT, "set_psk_client_callback")), \
                    mock.patch.object(ai, "_send", lambda asker, question: asker.open(question, timeout=5)):
                self.assertEqual(ai._over_the_web("It", address, {}, lambda formed: {"model": "m"}, {}, 20, ai.Stop()), {"a": "yes"})
                self.assertTrue(said[0].startswith(b"POST /v1"))
                silent.set()
                with self.in_time(4), self.assertRaisesRegex(ai._Bad, "It did not answer within 1 second"):
                    ai._over_the_web("It", address, {}, lambda formed: {"model": "m"}, {}, 1, ai.Stop())
                stop = ai.Stop()
                threading.Timer(1, stop).start()
                with self.in_time(4), self.assertRaisesRegex(ai._Bad, "You stopped it"):
                    ai._over_the_web("It", address, {}, lambda formed: {"model": "m"}, {}, 60, stop)

    def test_a_server_that_never_answers_or_is_slow(self):
        for which in WEB:
            with self.subTest(which), self.in_time(8):
                self.there(which, does="silent")
                self.assertIn(f"{TITLE[which]} did not answer within 1 second", self.say(which, seconds=1).problem)
        self.there("claude", does="slowly", waits=1)
        self.assertEqual(self.say("claude", seconds=20).problem, "")

    @unittest.skipUnless(ON_WINDOWS, "only Windows takes two seconds to find out that nobody is at an address of its own")
    def test_a_model_on_this_computer_is_found_at_once(self):
        """The name localhost stands for two addresses. LM Studio and Ollama listen at the second one, and every question lost two seconds at the first. One that only
        listens at the first is found too."""
        self.there("local")
        other = type("Other", (fake_ais.ThreadingHTTPServer,), {"address_family": socket.AF_INET6})(("::1", 0), fake_ais._Server)
        other.daemon_threads, other.ais = True, self.ais
        self.addCleanup(other.server_close)
        self.addCleanup(other.shutdown)
        threading.Thread(target=other.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        with mock.patch.object(ai, "_send", lambda asker, question: asker.open(question, timeout=5)):
            for port in (self.ais.server.server_address[1], other.server_address[1]):
                with self.subTest(port), mock.patch.dict(os.environ, JOBDESK_LOCAL_URL=f"http://localhost:{port}/local/v1"), self.in_time(3):
                    self.assertEqual([self.say("local").problem for _ in range(3)], [""] * 3)
        self.assertEqual(len(self.ais.asked), 6)

    def test_when_the_desk_crashes_nothing_goes_on(self):
        """The same as when the window is closed, or when somebody ends it in the Task Manager: the desk has no time to do anything any more."""
        ways = [("claude", "direct"), ("codex", "direct"), ("claude", "script")][:2 + ON_WINDOWS]
        room = {"TEMP": str(self.home), "TMP": str(self.home), "TMPDIR": str(self.home)}
        desks = [subprocess.Popen([sys.executable, "-c", THAT_CRASHES, str(ROOT), str(ROOT / "tests"), *way], stdout=subprocess.PIPE, encoding="utf-8", env={**os.environ, **room}) for way in ways]
        for one in desks:
            self.addCleanup(one.kill)   # or they would go on when this fails
        for one in desks:
            with one:
                pids = [int(pid) for pid in one.stdout.readline().split()]
                self.assertEqual(len(pids), 2)
                self.assertFalse(any(fake_ais.gone(pid, 0) for pid in pids), "they run, or this proves nothing")
                one.kill()
                for pid in pids:
                    self.assertTrue(fake_ais.gone(pid), f"{pid} still runs")

    def test_what_a_crash_left_is_gone_after_a_day(self):
        old, new = (Path(tempfile.mkdtemp(prefix=programs.ROOM)) for _ in range(2))
        self.addCleanup(lambda: new.exists() and new.rmdir())
        os.utime(old, (time.time() - 100_000,) * 2)
        self.there("code")
        self.say("code")
        self.assertEqual((old.exists(), new.exists()), (False, True))

    def test_no_window_flashes_up(self):
        seen, start = [], programs._start
        self.there("code")
        with mock.patch.object(programs, "_start", lambda command, here, around, ways: seen.append(ways) or start(command, here, around, ways)):
            self.say("code")
        self.assertEqual(len(seen), 1)
        if ON_WINDOWS:
            self.assertTrue(seen[0]["creationflags"] & subprocess.CREATE_NO_WINDOW)

    def test_one_that_never_stops_talking_does_not_fill_the_computer(self):
        self.there("code", does="floods")
        with mock.patch.object(programs, "LARGEST", 100_000), self.in_time(15):
            self.assertIn("does not know why", self.say("code").problem)
        self.nothing_runs()

    def test_codex_and_a_model_on_this_computer_answer_one_question_at_a_time(self):
        """Also when two desks ask. Codex writes its sign-in anew while it works, and two at once could sign the person out."""
        self.there("local", waits=0.2)
        self.there("claude", waits=0.2)
        for which, most in (("local", 1), ("claude", 3)):
            self.ais.most = 0
            some = [threading.Thread(target=self.say, args=(which,)) for _ in range(3)]
            for one in some:
                one.start()
            for one in some:
                one.join(30)
            self.assertEqual(self.ais.most, most, which)
        self.there("codex", does="hang alone")
        stop, waiting = ai.Stop(), ai.Stop()
        first = threading.Thread(target=self.say, args=("codex",), kwargs={"stop": stop}, daemon=True)
        first.start()
        self.until(lambda: self.ais.questions)
        self.assertIn("Another window of the desk is asking it right now", self.say("codex", seconds=1).problem)
        threading.Timer(0.5, waiting).start()
        self.assertEqual(self.say("codex", stop=waiting).problem, "You stopped it.", "whoever waits hears it too")
        stop()
        first.join(10)
        self.assertEqual(len(self.ais.questions), 1)


# ---------------------------------------------------------------- where the program is, and how Windows starts it
class Found(Played):
    def folder(self, *files: str) -> Path:
        there = Path(tempfile.mkdtemp(dir=self.home))
        for name in files:
            (there / name).write_text("@echo off\r\n", encoding="utf-8")
            (there / name).chmod(0o755)
        return there

    def find(self, *path, name: str = "claude", home: Path | None = None) -> str:
        with mock.patch.dict(os.environ, PATH=os.pathsep.join(map(str, path))), mock.patch.object(Path, "home", lambda: home or self.home):
            return fake_ais.really_find(name)

    def test_it_is_found_on_the_path_and_where_such_programs_put_themselves(self):
        name = "claude.exe" if ON_WINDOWS else "claude"
        there, own = self.folder(name), self.home / ".local" / "bin"
        self.assertEqual(self.find(), "")
        self.assertEqual(Path(self.find(there)), there / name)
        own.mkdir(parents=True)
        (own / name).write_text("", encoding="utf-8")
        (own / name).chmod(0o755)
        self.assertEqual(Path(self.find()), own / name)
        self.assertEqual(Path(self.find(there)), there / name)
        self.assertEqual(self.find(there, name="codex"), "")

    def test_codex_is_found_inside_the_chatgpt_app(self):
        """The app from the Microsoft Store brings the program along, gives it no command, and its folder has another name after every update. The list of the apps is played here."""
        def app(name: str, inside: bool = True) -> tuple[str, str]:
            folder = Path(tempfile.mkdtemp(dir=self.home)) / name
            (folder / "app" / "resources").mkdir(parents=True)
            if inside:
                (folder / "app" / "resources" / "codex.exe").write_text("", encoding="utf-8")
            return name, str(folder)

        def inside(one: tuple[str, str]) -> str:
            return str(Path(one[1], "app", "resources", "codex.exe"))

        old, new, gone = (app(f"OpenAI.Codex_{number}_x64__2p2nqsd0c76g0", there) for number, there in (("26.99.1.0", True), ("26.1218.6710.0", True), ("27.1.0.0", False)))
        others = [app(name) for name in ("OpenAI.Codex_99.0.0.0_x64__somebodyelse", "Another.Codex_99.0.0.0_x64__2p2nqsd0c76g0", "OpenAI.ChatGPT_99.0.0.0_x64__2p2nqsd0c76g0")]
        nowhere = ("OpenAI.Codex_98.0.0.0_x64__2p2nqsd0c76g0", "app")   # a folder that is no whole path would be looked for beside the desk
        self.addCleanup(fake_ais.apps.clear)
        self.assertEqual(self.find(name="codex"), "")
        fake_ais.apps[:] = [*others, gone, nowhere]
        self.assertEqual(self.find(name="codex"), "", "an app of somebody else, and one that is not there any more")
        fake_ais.apps[:] = [new, *others, old, gone, nowhere]
        self.assertEqual(self.find(name="codex"), inside(new), "the newest one by its number, and 1218 is newer than 99")
        self.assertEqual(self.find(name="claude"), "", "nobody else comes that way")
        command = self.folder("codex.exe" if ON_WINDOWS else "codex")
        self.assertEqual(Path(self.find(command, name="codex")).parent, command, "a command of the person comes before the app")

    def test_the_real_list_of_apps_is_never_looked_at_here(self):
        self.assertEqual(programs._apps(), [])
        self.assertIn("programs._apps", (ROOT / "tests" / "fake_ais.py").read_text(encoding="utf-8"))

    def test_one_in_the_folder_the_desk_was_started_in_is_not_taken(self):
        """Anybody could have put it there, and Windows would take it first."""
        here = self.folder("claude.exe" if ON_WINDOWS else "claude")
        before = os.getcwd()
        self.addCleanup(os.chdir, before)
        os.chdir(here)
        self.assertEqual((self.find(), self.find("."), self.find("", ".")), ("", "", ""))

    @unittest.skipUnless(ON_WINDOWS, "a .cmd is for Windows")
    def test_one_that_came_with_npm_is_the_cmd_and_not_a_script_beside_it(self):
        """Windows also calls a file a program that only another program can start, such as codex.js."""
        there = self.folder("codex", "codex.cmd", "codex.ps1")
        self.assertEqual(Path(self.find(there, name="codex")).name.lower(), "codex.cmd")
        with mock.patch.dict(os.environ, PATHEXT=".COM;.EXE;.BAT;.CMD;.VBS;.JS"):
            self.assertEqual([self.find(self.folder(only), name="codex") for only in ("codex", "codex.js", "codex.vbs")], ["", "", ""])
            self.assertEqual(Path(self.find(self.folder("codex.js"), there, name="codex")).name.lower(), "codex.cmd", "it looks on")

    @unittest.skipUnless(ON_WINDOWS, "a .cmd is for Windows")
    def test_every_word_gets_through_a_cmd_as_it_is(self):
        """Also from a folder with an odd name. A sign that Windows would change is refused before anything starts."""
        odd = self.home / "a & b (c) ^ d"
        odd.mkdir()
        (odd / "say.py").write_text("import json, sys\nprint(json.dumps(sys.argv[1:]))", encoding="utf-8")
        (odd / "say.cmd").write_text(f'@"{sys.executable}" -I "%~dp0say.py" %*\r\n', encoding="utf-8", newline="")
        words = ["", "two words", "a&b", "a|b", "<x>", "^", "!x!", "mcp__*", "(x)", "a=b,c;d", "\u00e9"]
        ran = subprocess.run(programs._command([str(odd / "say.cmd"), *words]), capture_output=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
        self.assertEqual(ran.stdout.decode().strip(), json.dumps(words))
        for word in ('a"b', "%PATH%", "a\nb", "a\\"):
            with self.assertRaises(programs.CantStart):
                programs._command([str(odd / "say.cmd"), word])
            self.assertEqual(programs._command(["say.exe", word]), ["say.exe", word], "there it stays a list, and no shell is in between")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    unittest.main()
