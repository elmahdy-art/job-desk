"""Checks the scout, for free: "Find more employers for me" on the Job board, and the places to look yourself. Every AI is played, see fake_ais.py and played_scout.py, and so are the
job pages. No real one is ever started or asked, and no address that an AI names is ever opened. It needs Python and nothing else.

    python tests/test_scout.py
    python tests/test_scout.py Yes      one group

Every test has a desk of its own, in a folder that is thrown away."""
import datetime
import json
import re
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import test_page   # it says where the desk is, so it comes before everything that needs it
import fake_ais
import fake_boards
import fake_timers
import played_scout
from desk import ai, boards, day, form, links, profile, reader, rounds, scout, shape, sites
from test_page import Served, answers

PRIVATE = {"pay": {"lowest": 98765, "show_unposted": True}, "deal_breakers": {"degree": "rule out", "licence": "rule out", "permit": "rule out"}}


class Scouting(Served):
    """Grace in Manchester, whose field is searched, with an AI that can search the web."""

    def setUp(self):
        self.enterContext(fake_timers.on("windows", python=sys.executable))
        self.ais = self.enterContext(fake_ais.Played())
        ai._PLAIN.clear()
        super().setUp()
        played_scout.put(self.four.jobs)
        self.ais.everybody()

    def person(self, who: str = "grace", model: str = "code", **more) -> dict:
        return answers(who, **{"employers": [], "search": {"mind": "no", "sites": []}, "reader": {"model": model, "most_per_day": 20 if model in ("claude", "other") else 0}} | more)

    def box(self) -> dict:
        return self.ask("board")["scout"]

    def line(self) -> str:
        """What stands there in the place of the button, and nothing when the button is there."""
        return "".join(one["words"] for one in self.box()["line"])

    def say_yes(self, **more) -> None:
        ask = self.box()["ask"]
        self.ask("scout", **{"do": "start", "which": ask["which"], "mark": ask["mark"]} | more)

    def wait(self) -> dict:
        """The board when the search is over."""
        round_ = self.desk.scout.round
        if round_:
            round_.thread.join(60)
        return self.ask("board")

    def search(self, raw: dict | None = None, finds: str = "usual", **does) -> dict:
        """One search from the yes to the end, and the board after it."""
        if raw:
            self.save(raw)
        self.ais.does("claude", finds=finds, **does)
        self.ais.does("codex", finds=finds, **does)
        self.ais.how["claude"] = {"finds": finds, **does}
        self.say_yes()
        return self.wait()

    def went_out(self) -> list[str]:
        """The questions that any AI got."""
        return [one["came"] for one in self.ais.questions] + [one["body"]["messages"][0]["content"] for one in self.ais.asked]

    @staticmethod
    def rows(page: dict) -> list[dict]:
        found = page["scout"]["found"]
        return [*found["fit"], *(found["rest"]["rows"] if found["rest"] else [])]


# ---------------------------------------------------------------- the press and the yes
class Yes(Scouting):
    def test_the_button_is_there_before_the_first_look_and_nothing_goes_out(self):
        self.save(self.person("omar"))
        page = self.ask("board")
        self.assertEqual((page["scout"]["press"], page["scout"]["hint"]),
                         ("Find more employers for me", "Your own AI looks on the web, and the desk checks every name before you see it."))
        self.assertEqual((self.ais.started, self.ais.asked, self.four.asked, page["scout"]["found"]), ([], [], [], None))

    def test_the_box_says_who_gets_what_what_it_takes_and_who_pays(self):
        for model, who, pays, yes in (("code", "Claude, on your plan", "counts toward your Claude plan", "Ask Claude"), ("codex", "ChatGPT, on your plan", "counts toward your ChatGPT plan", "Ask Codex"),
                                      ("claude", "Anthropic, with your key", "You pay for that: at most $", "Ask Claude")):
            with self.subTest(model):
                self.save(self.person(model=model))
                ask = self.box()["ask"]
                said = " ".join(ask["lines"])
                for words in (f"This goes to {who}: ", "your field (Health care)", "your titles (Staff Nurse, Senior Staff Nurse and Practice Nurse)", "where you look (Manchester, United Kingdom)",
                              "It may search the web, and it has no other tool.", pays):
                    self.assertIn(words, said)
                self.assertRegex(said, r"One search takes about \d\d,000 tokens|One search takes about 1\d\d,000 tokens")
                self.assertEqual((ask["yes"], ask["no"], ask["which"]), (yes, "Not now", model))
        self.assertEqual((self.ais.started, self.ais.asked), ([], []), "looking at the box asks nobody")

    def test_somebody_who_works_from_home_reads_the_countries(self):
        self.save(self.person("omar", place={"ways": ["remote"]}))
        said = " ".join(self.box()["ask"]["lines"])
        self.assertIn("the countries for work from home (Egypt, Saudi Arabia and United Arab Emirates)", said)
        self.assertNotIn("Cairo", said)

    def test_an_ai_that_cant_search_and_nobody_get_one_line_and_no_button(self):
        for model in ("other", "local", "none"):
            with self.subTest(model):
                self.save(self.person(model=model))
                page = self.ask("board")
                self.assertEqual((page["scout"]["press"], page["scout"]["ask"]), ("", None))
                self.assertIn("pick Claude Code, Codex or Claude with an API key", page["scout"]["line"][0]["words"])
                self.assertEqual(page["scout"]["line"][1]["to"], "#setup")
                self.assertTrue(page["places"]["rows"], "and the places are there")
                self.ask("scout", do="start", which=model, mark="")
                self.assertIsNone(self.desk.scout.round)
        said = ai.ask("other", "a", "b", {}, search=True)
        self.assertEqual((said.over, said.used, self.ais.asked), (True, (0, 0), []), "and it is not asked when somebody tries")

    def test_what_is_missing_stands_there_and_not_the_button(self):
        self.ais.gone("claude")
        self.save(self.person())
        self.assertIn("did not find Claude Code", self.line())
        self.save(self.person(model="codex", work={"titles": []}))
        self.assertIn("Add a job title in Set up first", self.line())
        self.save(self.person(model="codex", place={"ways": []}))
        self.assertIn("way of working", self.line())
        self.assertEqual([self.box()[part] for part in ("press", "ask")], ["", None])

    def test_one_yes_is_one_search_and_only_for_what_stood_there(self):
        self.save(self.person())
        ask = self.box()["ask"]
        for wrong in ({"mark": ""}, {"mark": "0" * 12}, {"which": "codex"}, {"which": "none"}, {"which": ""}):
            self.ask("scout", **{"do": "start", "which": "code", "mark": ask["mark"]} | wrong)
        self.assertEqual((self.desk.scout.round, self.ais.started), (None, []))
        self.say_yes()
        self.wait()
        self.ask("scout", do="start", which="code", mark=ask["mark"])   # the same yes once more, from a page that was left open
        page = self.ask("board")
        self.assertEqual(len(self.ais.questions), 1)
        self.assertIn("Nothing was asked, because this has changed", page["scout"]["problem"])
        self.assertEqual(self.box()["problem"], "", "it is said once")

    def test_a_yes_does_not_hold_when_the_answers_have_changed(self):
        self.save(self.person())
        ask = self.box()["ask"]
        self.save(self.person(work={"titles": ["Midwife"]}))
        self.ask("scout", do="start", which=ask["which"], mark=ask["mark"])
        self.assertEqual((self.desk.scout.round, self.ais.started), (None, []))

    def test_two_presses_and_two_windows_make_one_search(self):
        self.save(self.person())
        self.ais.does("claude", waits=1.5)
        ask = self.box()["ask"]
        second = self.enterContext(self.another())
        for _ in range(3):
            self.ask("scout", do="start", which="code", mark=ask["mark"])
        second.scout.start("code", ask["mark"])   # it waits for its turn, and then the yes is an old one
        second.scout.round.thread.join(60)
        self.wait()
        self.assertEqual(len(self.ais.questions), 1)
        self.assertIn(second.scout.round.problem, (scout.SOMEBODY, scout.CHANGED))

    def another(self):
        """Another window of the desk, over the same folder."""
        from desk import server
        import contextlib

        @contextlib.contextmanager
        def one():
            yield server.Folder(self.home)
        return one()

    def test_a_look_never_searches(self):
        raw = self.person(reader={"model": "code", "without_asking": 500}, search={"mind": "both", "sites": ["nhs"]}, employers=fake_boards.ALL[1:2],
                          by_itself={"often": "every day", "at": "07:00", "day": "Monday", "read": 500, "by": "code"})
        self.save(raw)
        saved = json.loads(self.file.read_text(encoding="utf-8")) | {"by_itself": raw["by_itself"]}
        profile.save(profile.load(saved), self.file)
        self.ask("search")
        self.ask("read")
        self.desk.look_by_itself("07:00", lambda _: True, time.monotonic() + 60)
        self.assertIsNone(self.desk.scout.round)
        self.assertFalse([one for one in self.went_out() if played_scout.is_one(one)], "a number for postings is no yes to a search")

    def test_somebody_who_never_presses_it_has_no_new_file(self):
        self.save(self.person())
        self.ask("board")
        self.ask("scout", do="look")
        self.assertFalse((self.home / scout.FILE).exists())


# ---------------------------------------------------------------- while it searches
class Meanwhile(Scouting):
    def test_it_says_how_far_it_is_and_the_page_goes_on(self):
        self.save(self.person())
        self.ais.does("claude", waits=1.5)
        self.say_yes()
        said = self.ask("scout", do="look")["scout"]
        self.assertRegex(said["far"], r"^Claude Code is searching the web\. That can take some minutes, and it has been at it for \d+ seconds?\.$")
        self.assertEqual((said["runs"], said["stop"], said["share"], said["found"]), (True, "Stop", None, None))
        self.assertTrue(self.box()["runs"], "a page that is loaded again knows it too")
        self.assertIn("words", self.save(self.person()), "and everything else goes on")
        self.assertTrue(self.rows(self.wait()))

    def test_it_says_how_many_pages_are_asked(self):
        self.save(self.person())
        self.four.wait = 0.4
        self.say_yes()
        seen = set()
        while self.desk.scout.runs:
            if (one := self.ask("scout", do="look")["scout"]) and one["share"] is not None:
                seen.add(one["far"])
            time.sleep(0.1)
        self.assertTrue(any(re.fullmatch(r"Claude Code is done\. The desk asks the job pages now, and [1-9]\d* of 8 are done\.", one) for one in seen), seen)

    def test_stop_ends_the_program_and_keeps_what_was_there(self):
        self.search(self.person())
        before = (self.home / scout.FILE).read_bytes()
        self.ais.does("claude", does="hang")
        self.say_yes()
        while not self.ais.children:
            time.sleep(0.05)
        self.ask("scout", do="stop")
        page = self.wait()
        self.assertTrue(all(fake_ais.gone(one) for one in self.ais.children), "nothing it has started goes on")
        self.assertEqual(page["scout"]["problem"], "You stopped it. What it had used until then still counts.")
        self.assertEqual((self.home / scout.FILE).read_bytes(), before)
        self.assertTrue(self.rows(page), "what the search before it found is still there")

    def test_closing_the_desk_ends_it(self):
        self.save(self.person())
        self.ais.does("claude", does="hang")
        self.say_yes()
        while not self.ais.children:
            time.sleep(0.05)
        self.desk.scout.close()
        self.assertTrue(all(fake_ais.gone(one) for one in self.ais.children))
        self.assertIn("self.scout.close()", (test_page.ROOT / "desk" / "server.py").read_text(encoding="utf-8").partition("def server_close")[2][:400])

    def test_stop_while_the_pages_are_asked_keeps_the_ones_that_were(self):
        self.save(self.person())
        some = [{"name": name, "address": played_scout.ON["lever"] + name, "reason": ""} for name in ("harrowgill", "pellbrook", "papyrusleaf", "copperfern", "nobody", "somebody")]
        self.ais.does("claude", finds=json.dumps({"employers": some, "sites": []}))
        self.four.wait = 0.6
        self.say_yes()
        while not (self.desk.scout.round.pages[0] or not self.desk.scout.runs):
            time.sleep(0.02)
        self.ask("scout", do="stop")
        page = self.wait()
        found = self.desk.scout.known()
        self.assertGreater(found["unasked"], 0)
        self.assertEqual(len(found["pages"]) + found["missing"] + found["silent"] + found["unasked"], 6)
        self.assertRegex(" ".join(page["scout"]["found"]["lines"]), r"\d (?:was|were) not asked any more, because you stopped it")

    def test_answers_that_change_meanwhile_are_named(self):
        self.save(self.person())
        self.ais.does("claude", waits=1)
        self.say_yes()
        while not self.ais.questions:
            time.sleep(0.05)
        self.save(self.person(work={"titles": ["Midwife"]}))
        page = self.wait()
        self.assertIn("You have changed your answers in Set up since then, so this was for the old ones.", page["scout"]["found"]["lines"])
        self.save(self.person())
        self.assertNotIn("old ones", " ".join(self.box()["found"]["lines"]))

    def test_the_next_day_it_says_that_a_job_can_be_gone(self):
        page = self.search(self.person())
        self.assertNotIn("can be gone", json.dumps(page["scout"]))
        with mock.patch.object(day, "now", lambda: datetime.datetime.now().astimezone() + datetime.timedelta(days=1)):
            self.assertIn("The desk asked these job pages on that day and not since, so a job can be gone by now.", self.box()["found"]["lines"])

    def test_a_fault_of_the_desk_itself_is_named_and_ends_the_search(self):
        self.save(self.person())
        with mock.patch.object(scout.Scout, "_sorted", side_effect=RuntimeError("invented")), mock.patch.object(boards, "unthought") as told:
            page = self.search()
        self.assertEqual((page["scout"]["runs"], page["scout"]["found"], told.call_count), (False, None, 1))
        self.assertIn("Something went wrong in the desk.", page["scout"]["problem"])

    def test_a_reading_with_codex_and_a_search_wait_for_each_other(self):
        self.assertEqual(ai.KINDS["codex"].alone, "codex")
        self.save(self.person(model="codex"))
        self.ais.does("codex", waits=1)
        self.say_yes()
        while not self.ais.questions:
            time.sleep(0.05)
        said = ai.ask("codex", reader.RULES, "QUESTIONS\nTHE LISTING", {}, seconds=0.5)
        self.assertEqual((said.problem, len(self.ais.questions)), (ai.BUSY, 1))


# ---------------------------------------------------------------- what goes out
class GoesOut(Scouting):
    def test_only_the_field_the_titles_and_the_place(self):
        self.save(self.person("sam", employers=fake_boards.ALL, name="Zebulon", work={"most_of_the_day": "Zebra stripes", "skip_titles": ["Quagga"]}))
        (self.home / "tracker.csv").write_text("Employer,Title,State\nZebulon Mills,Miller,Applying\n", encoding="utf-8")
        self.search()
        came, = self.went_out()
        work = came[came.index("THE WORK\n"):came.index("\n\nEMPLOYERS")].splitlines()[1:]
        self.assertEqual(work, ["field: Design and creative", "job titles: Publication Designer; Brand Designer; Senior Graphic Designer", "place: Washington DC, United States",
                                "work from home: open to people in the United States or Canada"])
        self.assertNotRegex(came, r"(?i)zeb|quagga|thornwick|pellbrook|harrowmere|quillmarsh|15 miles|miller")
        self.assertEqual(came, scout.words(profile.load(self.person("sam"))), "all of it comes from what a reader may know")

    def test_two_people_who_only_differ_in_what_is_private_send_the_same(self):
        sent = []
        for more in ({}, PRIVATE):
            for model in ("code", "codex", "claude"):
                self.save(self.person("omar", model, **more))
                (self.home / "pay_rules.md").write_text("- Skip jobs that pay EGP 98,765 a month or less.\n" if more else "", encoding="utf-8")
                self.search()
            got = [[re.sub(r"jobdesk-ask-\w+|[\w.-]*played-\w+", "ROOM", word) for word in one["words"]] + [one["came"], one["beside"]] for one in self.ais.questions]
            sent.append((got, [one["body"] for one in self.ais.asked]))
            self.setUp()
        self.assertEqual(json.dumps(sent[0], sort_keys=True), json.dumps(sent[1], sort_keys=True))
        self.assertNotIn("98765", json.dumps(sent))

    def test_nothing_that_came_from_adzuna_goes_out_or_can_be_followed(self):
        self.four.give("adzuna")
        self.save(self.person("sam", search={"mind": "both", "sites": ["adzuna"]}))
        self.ask("search")
        names = {job["company"]["display_name"] for job in self.four.sites.jobs["adzuna-us"]} - {"Copperline Travel"}
        self.assertTrue(names)
        self.search()
        self.assertFalse([name for name in names if name in "".join(self.went_out())])
        self.assertIn("Nothing is saved", self.ask("follow", address="https://jobs.lever.co/tidewaterpress", on=True, saved="")["refused"])

    def test_one_that_came_with_npm_searches_too(self):
        self.ais.program("claude", script=True)
        self.assertTrue(self.rows(self.search(self.person())))
        self.assertIn("WebSearch", self.ais.questions[0]["words"])

    def test_claude_code_gets_its_search_and_no_other_tool(self):
        self.search(self.person())
        words = self.ais.questions[0]["words"]
        self.assertEqual([words[words.index(name) + 1] for name in ("--tools", "--allowedTools", "--disallowedTools")], ["WebSearch", "WebSearch", "mcp__*"])
        self.assertEqual(sum(word in ("--tools", "--allowedTools") for word in words), 2)
        for name in ("--safe-mode", "--strict-mcp-config", "--no-session-persistence"):
            self.assertIn(name, words)
        self.assertEqual(self.ais.questions[0]["around"]["CLAUDE_CODE_MAX_WEB_SEARCHES_PER_SESSION"], str(ai.SEARCHES))
        self.assertNotIn("Search the web", " ".join(words), "the question comes in by itself")

    def test_codex_searches_in_its_own_list_and_can_do_nothing_else(self):
        self.search(self.person(model="codex"))
        words = self.ais.questions[0]["words"]
        self.assertIn("web_search=cached", words)
        self.assertNotIn("web_search=disabled", words)
        for off in ("features.shell_tool=false", "features.view_image=false", "features.apps=false", "features.multi_agent=false"):
            self.assertIn(off, words)

    def test_claude_with_a_key_gets_one_tool_with_a_highest_number(self):
        self.search(self.person(model="claude"))
        body = self.ais.asked[0]["body"]
        self.assertEqual(body["tools"], [{"type": "web_search_20250305", "name": "web_search", "max_uses": ai.SEARCHES}])
        self.assertNotIn("format", body["output_config"])
        self.assertEqual(body["max_tokens"], ai.LONGEST_FOUND)

    def test_a_posting_still_comes_without_any_tool(self):
        for which in ("code", "codex", "claude"):
            ai.ask(which, reader.RULES, "QUESTIONS\nwork: x Answer yes, no or not stated.\nTHE LISTING, from the job service\n\n---- aaaaaaaaaaaa ----\nx\n---- aaaaaaaaaaaa ----", {})
        claude, codex = (one["words"] for one in self.ais.questions)
        self.assertEqual((claude[claude.index("--tools") + 1], "--allowedTools" in claude, "web_search=disabled" in codex, "tools" in self.ais.asked[0]["body"]), ("", False, True, False))


# ---------------------------------------------------------------- what counts of an answer
class Answers(Scouting):
    def test_another_tool_makes_the_answer_worth_nothing(self):
        for model in ("code", "codex", "claude"):
            for does in ("opens a page", *(("tool",) if model != "claude" else ())):
                with self.subTest(model, does=does):
                    page = self.search(self.person(model=model), does=does)
                    self.assertIn("used a tool of its own", page["scout"]["problem"])
                    self.assertIsNone(page["scout"]["found"])
        self.assertEqual(self.four.asked, [], "and no page of it is asked")

    def test_a_search_that_never_happened_is_named(self):
        for model in ("code", "codex", "claude"):
            for does in ({"searches": 0}, *(({"searches": 2, "fails": True},) if model != "codex" else ())):
                with self.subTest(model, **does):
                    page = self.search(self.person(model=model), **{"searches": 3, "fails": False} | does)
                    self.assertRegex(" ".join(page["scout"]["found"]["lines"]), "did not search the web for this. So the names came out of its memory")
                    page = self.search(searches=2, fails=False)
                    self.assertNotIn("memory", " ".join(page["scout"]["found"]["lines"]))
                    self.assertIn("searched 2 times", page["scout"]["found"]["used"])

    def test_the_tokens_of_every_model_that_had_a_part_in_it_count(self):
        self.search(self.person())
        self.assertGreater(self.desk.scout.known()["tokens"], 41_500, "the small model that did the searching used 31,500, and what was kept ready counts too")

    def test_a_reply_in_another_form_shows_nothing_and_asks_nobody(self):
        for finds in ('{"places": []}', '{"employers": "all of them"}', "{ no", '{"employers": [{"name": "Pell'):
            with self.subTest(finds):
                page = self.search(self.person(), finds=finds)
                self.assertIn("did not answer in the form that was asked for", page["scout"]["problem"])
                self.assertEqual((page["scout"]["found"], self.four.asked), (None, []))

    def test_odd_pieces_in_an_answer_do_no_harm(self):
        odd = {"employers": [None, 7, "x", {}, {"name": 5, "address": None, "reason": []}, {"address": played_scout.ON["lever"] + "harrowgill"}], "sites": None}
        page = self.search(self.person(), finds=json.dumps(odd))
        self.assertEqual([row["name"] for row in self.rows(page)], ["Harrowgill"])

    def test_more_than_was_asked_for_is_cut(self):
        self.search(self.person(), finds="many")
        found = self.desk.scout.known()
        self.assertEqual((found["named"], len(self.four.asked), len(found["sites"])), (20, 20, 8))
        big = json.dumps({"employers": [{"name": "x", "address": played_scout.ON["lever"] + "harrowgill", "reason": "y" * 10_000}], "sites": []})
        page = self.search(finds=big)
        self.assertLess(len(self.rows(page)[0]["reason"]), 120)

    def test_what_goes_wrong_is_said_in_the_words_of_the_desk(self):
        for does, words in (("limit", "limit of your plan"), ("old", "older version"), ("nothing", "stopped"), ("empty", "empty answer")):
            with self.subTest(does):
                page = self.search(self.person(), does=does)
                self.assertIn(words, page["scout"]["problem"])
                self.assertIsNone(page["scout"]["found"])
        self.ais.does("claude", does="well", signed="nobody")
        self.say_yes()
        self.assertIn("Nobody is signed in to Claude Code", self.wait()["scout"]["problem"])

    def test_it_has_more_time_than_one_posting(self):
        self.assertGreaterEqual(ai.FOR_A_SEARCH, 600)
        with mock.patch.object(ai, "FOR_A_SEARCH", 1):
            page = self.search(self.person(), does="hang alone")
        self.assertIn("did not answer within 1 second", page["scout"]["problem"])


# ---------------------------------------------------------------- the money
class Money(Scouting):
    def spent(self) -> float:
        return reader.spent_today(self.home)

    def test_the_highest_cost_is_set_aside_and_the_real_one_is_written_down(self):
        self.save(self.person(model="claude"))
        me, seen = profile.load(self.person(model="claude")), []
        most = rounds.highest(ai.price("claude"), scout.Scout.question(me))
        self.assertIn(f"at most {rounds.dollars(most)}", " ".join(self.box()["ask"]["lines"]))
        real = ai.ask

        def ask(*some, **more):
            seen.append(self.spent())
            return real(*some, **more)

        with mock.patch.object(ai, "ask", ask):
            page = self.search()
        used = self.ais.asked[0]["body"]
        came = len(json.dumps(used)) // 4 + 20_000
        cost = (came * 4 + 4_000 * 4 * 1.25 + 8_000 * 4 + 200 * 20) / 1e6 + 3 * 0.01
        self.assertAlmostEqual(seen[0], most, 4)
        self.assertAlmostEqual(self.spent(), cost, 4)
        self.assertIn(f"and that cost {rounds.dollars(cost)}.", page["scout"]["found"]["used"])

    def test_the_limit_of_the_day_holds(self):
        most = rounds.highest(ai.price("claude"), scout.Scout.question(profile.load(self.person(model="claude"))))
        self.save(self.person(reader={"model": "claude", "most_per_day": round(most - 0.02, 2)}))
        self.assertRegex(self.line(), r"One search can cost up to \$\d+\.\d\d, and your limit is \$\d+\.\d\d a day\. Raise the limit in Set up\.")
        self.save(self.person(reader={"model": "claude", "most_per_day": 0}))
        self.assertIn("With a limit of $0 a day nobody is asked.", self.line())
        self.save(self.person(reader={"model": "claude", "most_per_day": round(most + 0.02, 2)}))
        ask = self.box()["ask"]
        reader.add_spending(0.05, self.home)   # somebody else has used some of it in the meantime
        self.ask("scout", do="start", which="claude", mark=ask["mark"])
        self.assertEqual((self.ais.asked, self.spent()), ([], 0.05))

    def test_a_long_question_to_haiku_costs_five_times_as_much(self):
        with mock.patch.dict("os.environ", {"JOBDESK_MODEL": "claude-haiku-5-5"}):
            most = ai.highest_search(ai.price("claude"), "a", "b")
            tokens = ai.FOUND * sum(range(ai.SEARCHES + 1))
            self.assertGreaterEqual(most, tokens * 0.5 / 1e6 + ai.SEARCHES * ai.A_SEARCH)
        self.assertAlmostEqual(ai._extra("claude-haiku-5-5", {"input_tokens": 200_000, "output_tokens": 0}, 2), 200_000 * 0.4 / 1e6 + 0.02)
        self.assertAlmostEqual(ai._extra("claude-haiku-5-5", {"input_tokens": 100_000, "output_tokens": 0}, 0), 0)

    def test_a_plan_costs_no_dollars(self):
        page = self.search(self.person())
        self.assertNotIn("$", json.dumps(page["scout"]))
        self.assertEqual(self.spent(), 0)


# ---------------------------------------------------------------- the desk checks
class Checks(Scouting):
    def test_only_employers_that_answered_are_shown_and_the_rest_is_counted(self):
        page = self.search(self.person(employers=[fake_boards.PAGES["lever"] + "pellbrook"]))
        found = page["scout"]["found"]
        self.assertTrue(found, "what was written down can't be read again")
        self.assertEqual({row["name"] for row in self.rows(page)}, {"Mossbank Hospital Group", "Harrowgill", "Irwellside Clinics", "Fernacre", "Quillmarsh Hotels"})
        self.assertRegex(found["lines"][0], r"^Claude Code named 10 employers on .+\. The desk can read the job pages of 7 of them and asked each once\. 2 have a job that fits you now\.$")
        self.assertEqual(found["lines"][1], "Left out: 2 addresses do not exist, 2 you follow or search already and 1 has an address the desk shows to nobody.")
        for name in ("Closed Long Ago", "Nobody At All", "closedlongago", "nobody-at-all", "Free Money"):
            self.assertNotIn(name, json.dumps(page), "a name that nobody could check is on the page")

    def test_the_desk_asks_the_four_services_once_each_and_nobody_else(self):
        with fake_boards.watched() as seen:
            self.search(self.person())
        asked = [(service, name.casefold()) for service, name, _ in self.four.asked]
        self.assertEqual(len(asked), len(set(asked)))
        self.assertEqual(len(asked), 8)
        self.assertEqual((len(seen), self.four.sites.asked), (8, []))
        source = (test_page.ROOT / "desk" / "scout.py").read_text(encoding="utf-8") + (test_page.ROOT / "desk" / "links.py").read_text(encoding="utf-8")
        self.assertNotRegex(source, r"urlopen|urllib\.request|http\.client|socket|_ask\(address", "the desk opens no address that an AI came up with")

    def test_the_pause_between_two_questions_holds(self):
        many = json.dumps({"employers": [{"name": "x", "address": f"{played_scout.ON['lever']}number-{n}", "reason": ""} for n in range(4)], "sites": []})
        with mock.patch.object(boards, "PAUSE", 0.4), fake_boards.watched() as seen:
            self.search(self.person(), finds=many)
        starts = sorted(one[1] for one in seen)
        self.assertEqual(len(starts), 4)
        self.assertTrue(all(b - a >= 0.38 for a, b in zip(starts, starts[1:])), starts)

    def test_a_page_that_does_not_answer_now_is_left_out(self):
        some = json.dumps({"employers": [{"name": name, "address": played_scout.ON["lever"] + name, "reason": ""} for name in ("broken", "garbled", "paused", "harrowgill")], "sites": []})
        page = self.search(self.person(), finds=some)
        self.assertEqual([row["name"] for row in self.rows(page)], ["Harrowgill"])
        self.assertIn("Left out: 3 did not answer.", page["scout"]["found"]["lines"])

    def test_what_fits_goes_by_the_same_rules_as_today(self):
        def fits() -> dict:
            return {row["name"]: row["count"] for row in self.rows(self.ask("board"))}

        self.search(self.person())
        self.assertEqual(fits(), {"Mossbank Hospital Group": 3, "Harrowgill": 1, "Irwellside Clinics": 0, "Fernacre": 0, "Pellbrook": 2, "Quillmarsh Hotels": 0})
        self.save(self.person(pay={"lowest": 45_000}))
        as_followed = self.on_today(self.person(pay={"lowest": 45_000}))
        self.assertEqual({name: count for name, count in fits().items() if count}, as_followed)
        self.save(self.person())
        (self.home / "memory").mkdir(exist_ok=True)
        (self.home / "memory" / "rules.md").write_text('- Don\'t show jobs from the employer "Mossbank Hospital Group".\n', encoding="utf-8")
        self.assertEqual(fits()["Mossbank Hospital Group"], 0, "a rule of the person counts")
        (self.home / "memory" / "rules.md").unlink()
        (self.home / "tracker.csv").write_text("Employer,Title,State\nHarrowgill,Practice Nurse,Not for me\n", encoding="utf-8")
        self.assertEqual(fits()["Harrowgill"], 0, "and so does what they decided on already")

    def on_today(self, raw: dict) -> dict:
        """What Today would have if this person followed all of them, asked for real once more, in a folder of its own."""
        import tempfile
        from desk import server
        home = Path(tempfile.mkdtemp(dir=test_page.THROWAWAY.name))
        profile.save(profile.load(raw | {"employers": list(self.desk.scout.known()["pages"]), "search": {"mind": "yes"}, "reader": {"model": "none", "jobs_per_day": 500}}), home / "profile.json")
        other, count = server.Folder(home), {}
        for group in other.today(read=True)["lists"]:
            for job in group["jobs"]:
                count[job["employer"]] = count.get(job["employer"], 0) + 1
        return count

    def test_the_ones_that_fit_come_first_and_the_others_are_folded_away(self):
        found = self.search(self.person())["scout"]["found"]
        self.assertEqual([(row["name"], row["words"]) for row in found["fit"]], [("Mossbank Hospital Group", "3 jobs fit, out of 4"), ("Pellbrook", "2 jobs fit, out of 5"),
                                                                                   ("Harrowgill", "1 job fits, out of 2")])
        self.assertEqual((found["rest"]["name"], [row["words"] for row in found["rest"]["rows"]]), ("3 employers with nothing that fits today", ["1 open job", "No open jobs now", "3 open jobs"]))

    def test_nothing_of_it_gets_on_today_or_into_a_report(self):
        self.save(self.person(employers=[fake_boards.PAGES["workable"] + "quillmarsh"], search={"mind": "both", "sites": []}))
        self.ask("read")
        before = {file: (self.home / file).read_bytes() for file in ("last_reading.json", "memory/log.md")}
        self.search()
        self.assertEqual({file: (self.home / file).read_bytes() for file in before}, before)
        today = json.dumps(self.ask("read"))
        everything = today + "".join(file.read_text(encoding="utf-8") for file in self.home.rglob("*.md")) + (self.home / "last_reading.json").read_text(encoding="utf-8")
        for name in ("Mossbank", "Harrowgill", "Fernacre", "Heronsgate"):
            self.assertNotIn(name, everything)

    def test_nothing_readable_is_said_plainly(self):
        page = self.search(self.person(), finds="nothing")
        self.assertRegex(page["scout"]["found"]["lines"][0], r"^Claude Code found no employer on ")
        self.assertIsNone(page["places"]["named"])
        page = self.search(finds="only links")
        self.assertRegex(page["scout"]["found"]["lines"][0], r"^Claude Code named 1 employer on .+\. The desk can read the job page of none of them, so they are only links further down\.$")
        self.assertEqual([row["name"] for row in page["places"]["named"]["rows"]], ["Ward Round Jobs", "Tes", "Heronsgate Hospital"])


# ---------------------------------------------------------------- the file
class Kept(Scouting):
    def test_a_new_start_shows_it_again_with_the_day_and_the_ai(self):
        self.search(self.person())
        before = self.ask("board")
        self.start_again()
        after = self.ask("board")
        self.assertEqual(json.dumps(after["scout"]["found"]), json.dumps(before["scout"]["found"]))
        self.assertEqual(after["places"], before["places"])
        self.assertIn(day.on(day.now().date()), after["scout"]["found"]["lines"][0])
        self.assertEqual(len(self.ais.questions), 1, "and nobody is asked for that")

    def start_again(self) -> None:
        self.desk = Served.start(self)

    def test_it_says_nothing_about_the_person(self):
        texts = []
        for raw in (self.person(name="Zebulon"), self.person(name="Zebulon", **PRIVATE)):
            self.save(raw)
            (self.home / scout.FILE).unlink(missing_ok=True)
            with mock.patch.object(day, "now", lambda: datetime.datetime(2026, 12, 27, 9, tzinfo=datetime.timezone.utc)):
                self.search(raw)
            there = json.loads((self.home / scout.FILE).read_text(encoding="utf-8"))
            self.assertNotRegex(json.dumps({part: one for part, one in there.items() if part not in ("pages", "reasons", "links", "sites")}), r"(?i)nurse|manchester|zebulon|health|98765")
            texts.append(json.dumps(there | {"seconds": 0}))
        self.assertEqual(texts[0], texts[1], "two people who only differ in what is private have the same file")

    def test_a_new_search_takes_its_place(self):
        self.search(self.person())
        page = self.search(finds="only links")
        self.assertEqual(self.rows(page), [])

    def test_a_file_that_somebody_changed_brings_nothing_bad_on_the_page(self):
        self.search(self.person())
        file = self.home / scout.FILE
        good = json.loads(file.read_text(encoding="utf-8"))
        for bad in ("", "{", "[]", "7", json.dumps(good | {"shape": 99}), json.dumps(good | {"which": "none"}), json.dumps(good | {"named": "x"}), json.dumps(good | {"pages": {"https://evil.example/": {"name": "x", "jobs": []}}}),
                    json.dumps(good | {"links": [{"name": 5}]}), json.dumps(good | {"when": "yesterday"})):
            file.write_text(bad, encoding="utf-8")
            self.assertIsNone(self.box()["found"], bad[:40])
        address = next(address for address, one in good["pages"].items() if one["jobs"])
        for part, bad in (("title", 5), ("url", None), ("spots", [None]), ("spots", 7), ("spots", []), ("spots", ""), ("seen", {"pay": 5}), ("seen", {"place": {"answer": 5, "quote": ""}}), ("ranges", "x"), ("mark", [])):
            there = json.loads(json.dumps(good))
            there["pages"][address]["jobs"][0][part] = bad
            file.write_text(json.dumps(there), encoding="utf-8")
            self.assertIsNone(self.box()["found"], f"a job with {bad!r} as its {part}")
        for part, bad in (("name", None), ("name", 5), ("when", 5), ("unread", "x")):
            there = json.loads(json.dumps(good))
            there["pages"][address][part] = bad
            file.write_text(json.dumps(there), encoding="utf-8")
            self.assertIsNone(self.box()["found"], f"a page with {bad!r} as its {part}")
        file.write_text(json.dumps(good | {"links": [{"name": "Bad", "address": "https://user@evil.example/", "reason": "x"}, {"name": "Good", "address": "https://good.example/", "reason": "call 0161 496 0000"}],
                                           "sites": [], "reasons": {address: "write to me@evil.example" for address in good["pages"]}}), encoding="utf-8")
        page = self.ask("board")
        self.assertEqual(page["places"]["named"]["rows"], [{"name": "Good", "url": "https://good.example/", "host": "good.example", "reason": ""}])
        self.assertNotIn("evil", json.dumps(page))

    def test_when_it_cant_be_written_the_page_says_so_and_shows_it(self):
        self.save(self.person())
        with mock.patch.object(profile, "put", side_effect=OSError):
            page = self.search()
            self.assertIn(scout.NOT_KEPT, page["scout"]["found"]["lines"])
            self.assertTrue(self.rows(page))


# ---------------------------------------------------------------- following one
class Follow(Scouting):
    ADDRESS = played_scout.ON["greenhouse"] + "mossbank"

    def follow(self, address: str = "", on: bool = True, **more) -> dict:
        return self.ask("follow", **{"address": address or self.ADDRESS, "on": on, "saved": profile.mark(self.file.read_bytes())} | more)

    def saved(self) -> dict:
        return json.loads(self.file.read_text(encoding="utf-8"))

    def test_nobody_is_followed_without_a_press(self):
        self.search(self.person())
        self.assertEqual((self.saved()["employers"], self.saved()["search"]["mind"]), ([], "no"))

    def test_a_press_follows_and_its_jobs_can_be_on_today(self):
        self.search(self.person(search={"mind": "both", "sites": []}))
        asked = len(self.four.asked)
        got = self.follow()
        self.assertEqual((got["refused"], got["said"][:71]), ("", "You follow Mossbank Hospital Group. Its jobs can get on Today."))
        self.assertEqual((self.saved()["employers"], got["employer"]["name"], got["employer"]["words"], got["saved"]),
                         ([self.ADDRESS], "Mossbank Hospital Group", "4 open jobs", profile.mark(self.file.read_bytes())))
        row = next(one for one in self.rows(got["page"]) if one["address"] == self.ADDRESS)
        self.assertEqual((row["press"], row["state"]), ("Take it back", "You follow it."))
        self.assertIn("Senior Staff Nurse", json.dumps(self.ask("today")["lists"]), "what its page said a moment ago is there right away")
        self.assertEqual(len(self.four.asked), asked, "and it is not asked twice for that")
        self.assertIn("Mossbank Hospital Group", (self.home / "memory" / "about.md").read_text(encoding="utf-8"))

    def test_it_can_be_taken_back_there(self):
        self.search(self.person(search={"mind": "both", "sites": []}, employers=[fake_boards.PAGES["lever"] + "pellbrook"]))
        before = self.saved()
        self.follow()
        got = self.follow(on=False)
        self.assertEqual((got["refused"], got["said"]), ("", "You don't follow Mossbank Hospital Group any more."))
        self.assertEqual(self.saved(), before)
        self.assertNotIn("Mossbank", json.dumps(self.ask("today")) + (self.home / "last_reading.json").read_text(encoding="utf-8"))

    def test_somebody_who_had_nobody_in_mind_has_both_from_then_on(self):
        self.search(self.person())
        got = self.follow()
        self.assertIn("Set up says now that you want both", got["said"])
        self.assertEqual((self.saved()["search"]["mind"], got["mind"]), ("both", "both"))
        got = self.follow(on=False)
        self.assertIn("Set up says again that you have nobody in mind.", got["said"])
        self.assertEqual((self.saved()["search"]["mind"], self.saved()["employers"]), ("no", []))

    def test_only_an_employer_on_the_list_that_answered_can_be_followed(self):
        self.search(self.person())
        for address in ("https://jobs.lever.co/evil", "https://evil.example/", "", played_scout.ON["greenhouse"] + "closedlongago", played_scout.LINKS["Manchester"][1]):
            got = self.follow(address)
            self.assertIn("Nothing is saved", got["refused"] if address else self.ask("follow", address="", on=True, saved="")["refused"])
        self.follow()
        self.assertIn("already", self.follow()["refused"])
        harrowgill = played_scout.ON["lever"] + "harrowgill"
        self.assertIn("not added here", self.follow(harrowgill, on=False)["refused"])
        self.assertEqual(self.saved()["employers"], [self.ADDRESS])
        self.save(self.person(employers=[self.ADDRESS, harrowgill], search={"mind": "both"}))
        self.assertIn("not added here", self.follow(harrowgill, on=False)["refused"], "one from Set up is taken out there")
        self.assertEqual(self.saved()["employers"], [self.ADDRESS, harrowgill])

    def test_somebody_elses_change_is_not_written_over(self):
        self.search(self.person(search={"mind": "both", "sites": []}))
        self.save(self.person(search={"mind": "both", "sites": []}, pay={"lowest": 31_234}))
        got = self.follow(saved="an old one")
        self.assertEqual((self.saved()["pay"]["lowest"], got["saved"]), (31_234, "an old one"), "and the next save in Set up hears of it")

    def test_when_it_cant_be_saved_nothing_is_followed(self):
        self.search(self.person())
        with mock.patch.object(profile, "save", side_effect=OSError):
            got = self.follow()
        self.assertIn("Nothing is saved", got["refused"])
        self.assertEqual((self.desk.followed, got["employer"], self.saved()["employers"]), ({}, None, []))


# ---------------------------------------------------------------- a stranger's link
class Links(unittest.TestCase):
    def test_every_trick_is_refused(self):
        for address in [*played_scout.NASTY, None, 7, ["https://good.example/"], "https://good.example/\n", "https://good.example/%", "x" * 5000]:
            if address in ("https://good.example/%", "https://jobs.lever.co/"):
                continue
            with self.subTest(str(address)[:60].encode("ascii", "replace")):
                self.assertIsNone(links.stranger(address))
                self.assertIsNone(links.page(address))
        self.assertIsNone(links.page("https://jobs.lever.co/"))
        self.assertTrue(links.on_a_service("jobs.lever.co"))

    def test_a_good_one_stays_and_what_is_behind_it_goes(self):
        for address, url, host in (("https://www.Good.example/Jobs/", "https://www.good.example/Jobs/", "www.good.example"), ("https://good.example", "https://good.example/", "good.example"),
                                   ("https://jobs.good.co.uk/a-b_c/(x)?ref=ai&u=1#top", "https://jobs.good.co.uk/a-b_c/(x)", "jobs.good.co.uk")):
            self.assertEqual(links.stranger(address), (url, host))
        self.assertEqual(links.page("https://boards.greenhouse.io/embed/job_board?for=mossbank").address, "https://boards.greenhouse.io/mossbank")

    def test_words_that_lead_somewhere_else_are_left_out(self):
        for words in ("apply at https://evil.example", "write to me@evil.example", "call +44 161 496 0000", "see www.evil.example", "go to evil.com now"):
            self.assertEqual(links.plain(words), "", words)
        self.assertEqual(links.plain("Runs\u202e three\n hospitals\x00, 24 wards"), "Runs three hospitals , 24 wards")
        self.assertEqual(links.plain("<b>Big</b> employer"), "<b>Big</b> employer", "the page shows it as text")
        self.assertLessEqual(len(links.plain("word " * 5000)), links.A_REASON)

    def test_a_name_is_short_text_and_never_another_address(self):
        link = links.stranger("https://www.reed.example/")
        for words, name in (("Reed.example", "Reed.example"), ("", "reed.example"), ("...", "reed.example"), ("Bank of evil.com", "reed.example"), ("Two\nlines", "Two lines"), ("x" * 500, None)):
            said = links.called(words, link)
            self.assertLessEqual(len(said), links.A_NAME)
            if name:
                self.assertEqual(said, name)


class OnThePage(Scouting):
    def test_no_nasty_link_gets_on_the_page(self):
        half = len(played_scout.NASTY) // 2
        for some in (played_scout.NASTY[:half], played_scout.NASTY[half:]):
            for part in ("employers", "sites"):
                size = 20 if part == "employers" else 8
                for n in range(0, len(some), size):
                    finds = json.dumps({"employers": [], "sites": []} | {part: [{"name": "Nice Employer", "address": one, "reason": "fine"} for one in some[n:n + size]]})
                    page = self.search(self.person(), finds=finds)
                    self.assertIsNone(page["places"]["named"], some[n:n + size])
                    self.assertEqual(self.rows(page), [])
        self.assertEqual(self.four.asked, [])

    def test_what_nobody_checked_is_a_link_with_its_host_and_says_so(self):
        named = self.search(self.person("omar"))["places"]["named"]
        self.assertEqual(named["name"], "Named by Claude Code")
        self.assertIn("Nobody has checked these, and the desk has not opened them.", named["hint"])
        self.assertEqual(named["rows"][0], {"name": "Mahrousa Jobs", "url": "https://jobs.mahrousa.example/accounting", "host": "jobs.mahrousa.example", "reason": '"Accounting jobs in Cairo, in Arabic"'})
        self.assertIn("Saltmarsh Holding", [row["name"] for row in named["rows"]], "an employer whose page the desk can't read")

    def test_what_is_known_already_is_left_out(self):
        page = self.search(self.person(search={"mind": "no", "sites": ["nhs"]}, employers=[fake_boards.PAGES["lever"] + "pellbrook"]))
        self.assertNotIn("Pellbrook Care", [row["name"] for row in self.rows(page)])
        self.assertNotIn("www.jobs.nhs.uk", json.dumps(page["places"]), "the desk searches that one itself")
        self.save(self.person("sam"))
        rows = self.search()["places"]
        self.assertNotIn("himalayas", json.dumps(rows))
        school = self.search(self.person(work={"industry": "Teaching"}))["places"]
        self.assertEqual(json.dumps(school).count("www.tes.com"), 1, "one that is on the desk's own list is not there twice")

    def test_an_employer_among_the_sites_is_asked_like_the_others(self):
        finds = json.dumps({"employers": [], "sites": [{"name": "Health jobs", "address": played_scout.ON["lever"] + "harrowgill", "reason": ""}]})
        page = self.search(self.person(), finds=finds)
        self.assertRegex(page["scout"]["found"]["lines"][0], r"^Claude Code named 1 employer on .+\. The desk can read the job page of one of them and asked it once\. One has a job that fits you now\.$")
        self.assertIsNone(page["places"]["named"])

    def test_a_european_page_is_a_link(self):
        finds = json.dumps({"employers": [{"name": "Far", "address": "https://job-boards.eu.greenhouse.io/far", "reason": ""}], "sites": []})
        page = self.search(self.person(), finds=finds)
        self.assertEqual((self.four.asked, [row["host"] for row in page["places"]["named"]["rows"]]), ([], ["job-boards.eu.greenhouse.io"]))


# ---------------------------------------------------------------- the list that somebody has opened
class Places(Scouting):
    ALL = [(country, one) for country, some in links.COUNTRIES.items() for one in some]

    def test_the_list_holds_what_it_promises(self):
        fields = {field for field in form.TITLES if field != "Something else"}
        self.assertEqual(set(links.COUNTRIES), {"United States", "United Kingdom", "Egypt"})
        mine = {links.bare(links.urlsplit(it.page).hostname) for it in sites.SITES.values()} | {links.bare(links.urlsplit(one).hostname) for one in sites.ADZUNA.values()}
        for country, one in self.ALL:
            with self.subTest(f"{country}: {one['name']}"):
                self.assertEqual(set(one), {"name", "url", "what", "fields", "opened"})
                self.assertEqual(links.stranger(one["url"]).url, one["url"], "a plain address, with nothing behind it")
                self.assertTrue(3 <= len(one["what"].split()) <= 8, one["what"])
                self.assertLessEqual(set(one["fields"]), fields)
                self.assertNotRegex(one["what"] + one["name"], "[\u2010-\u2015]")
                self.assertLessEqual(datetime.date.fromisoformat(one["opened"]), datetime.date.today() + datetime.timedelta(days=1))
                self.assertNotIn(links.bare(links.stranger(one["url"]).host), mine, "the desk searches that one itself")
        for country, some in links.COUNTRIES.items():
            self.assertTrue(2 <= sum(not one["fields"] for one in some) <= 3, country)
            self.assertTrue(all(sum(field in one["fields"] for one in some) <= 3 for field in fields), country)
            self.assertEqual(len({one["url"] for one in some}), len(some))

    def test_everybody_sees_them_and_the_day_somebody_opened_them(self):
        for model in form.READERS:
            for mind in ("yes", "no"):
                self.save(self.person("omar", model, search={"mind": mind}))
                there = self.ask("board")["places"]
                self.assertEqual(there["name"], "Places to look yourself")
                self.assertEqual([row["name"] for row in there["rows"][:2]], ["UNjobs", "Edarabia"], "the ones for this field come first")
                self.assertIn("Tanqeeb", [row["name"] for row in there["rows"]])
                self.assertRegex(there["hint"], r"Somebody opened them on 27 December 2026\. It is no advice")

    def test_another_country_has_no_list_yet(self):
        self.save(self.person(place={"country": "Germany", "city": "Berlin", "distance": "20 km"}))
        there = self.ask("board")["places"]
        self.assertEqual((there["rows"], there["hint"], there["none"]), ([], "", "The desk has no list for Germany yet. An AI that can search the web can look for some."))

    def test_nothing_is_there_before_set_up(self):
        page = self.ask("board")
        self.assertEqual((page["scout"], page["places"]), (None, None))


# ---------------------------------------------------------------- what the desk says about itself
class SaysItself(Scouting):
    def test_the_panel_names_the_search_and_its_file(self):
        for model in ai.SEARCHERS:
            lines = shape.summary(profile.load(self.person(model=model)))
            self.assertIn("Find more employers for me", lines["Leaves your computer"])
            self.assertIn(scout.FILE, lines["What it writes"])
            self.assertIn("a search on the web", lines["Leaves your computer"])
        for raw in (*(self.person(model=model) for model in ("other", "local", "none")), self.person(reader={"model": "claude", "most_per_day": 0})):   # with $0 a day nobody can search
            lines = shape.summary(profile.load(raw))
            self.assertNotIn("Find more employers", json.dumps(lines))
            self.assertNotIn(scout.FILE, lines["What it writes"])

    def test_the_words_have_no_dash_and_no_bad_word(self):
        self.search(self.person())
        page = self.ask("board")
        words = json.dumps([page["scout"], page["places"]], ensure_ascii=False) + scout.FIXED + scout.words(profile.load(self.person()))
        self.assertNotRegex(words, r"[\u2010-\u2015]| - |(?i:excited|passionate|seamless|powerful|effortless|genuinely)")

    def test_the_question_says_what_there_is_to_do(self):
        came = scout.words(profile.load(self.person()))
        for words in ("Search the web now", "EMPLOYERS, up to 20", "JOB SITES, up to 8", "one search for each of the four services", f"Use at most {ai.SEARCHES} searches"):
            self.assertIn(words, came)
        for host in boards.PAGES:
            self.assertIn(f"https://{host}/name", came)

    def test_nobody_starts_a_real_one_here(self):
        self.assertTrue(threading.current_thread())
        self.assertEqual(ai.programs.find.__module__, "fake_ais")


if __name__ == "__main__":
    unittest.main()
