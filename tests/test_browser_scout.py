"""Lets an AI look for employers on the Job board, in a real browser, with a mouse and with keys, for free. Every AI is played, see fake_ais.py and played_scout.py, and so are the job
pages. No real one is ever started or asked. It needs Python and Chrome or Edge.

    python tests/test_browser_scout.py
    python tests/test_browser_scout.py OnTheBoard      one group

Every test has a desk of its own, in a folder that is thrown away."""
import json
import unittest

import chrome
import test_page   # noqa: F401  (it says where the desk is, so it comes before everything that needs it)
import fake_ais
import fake_boards
import played_scout
from desk import ai, profile
from test_browser import InBrowser, READY
from test_page import answers

THERE = "document.querySelector('#places h2').textContent !== ''"
OPEN = "document.querySelectorAll('#scout .asks').length === 1"
RUNS = "document.querySelectorAll('[data-key=\"scout stop\"]').length === 1"
FOUND = "document.querySelectorAll('#scout .hired li').length > 0"
PRESS, YES, NO, STOP = ("[data-key='scout " + what + "']" for what in ("open", "yes", "no", "stop"))
MOSSBANK = played_scout.ON["greenhouse"] + "mossbank"


class Scouting(InBrowser):
    def setUp(self):
        self.ais = self.enterContext(fake_ais.Played())
        ai._PLAIN.clear()
        super().setUp()
        played_scout.put(self.four.jobs)
        self.ais.everybody()

    def person(self, model: str = "code", **more) -> dict:
        return answers("grace", **{"employers": [], "search": {"mind": "no", "sites": []}, "reader": {"model": model}} | more)

    def board(self, raw: dict | None = None, found: bool = False, **more) -> chrome.Tab:
        """The Job board, before a search or after one."""
        profile.save(profile.load(raw or self.person()), self.file)
        if found:
            ask = self.ask("board")["scout"]["ask"]
            self.ask("scout", do="start", which=ask["which"], mark=ask["mark"])
            self.desk.scout.round.thread.join(60)
        tab = self.browser.tab(**more)
        tab.go(self.desk.url + "#board")
        tab.until(THERE)
        tab.js("document.fonts.ready.then(() => new Promise(done => setTimeout(done, 100)))")
        return tab

    def seen(self, tab: chrome.Tab, what: str = "#scout") -> str:
        return " ".join(tab.text(what).split())

    @staticmethod
    def follow(address: str = MOSSBANK) -> str:
        return f"[data-key='follow {address}']"

    @staticmethod
    def rest(tab: chrome.Tab, seconds: float = 0.6) -> None:
        tab.js(f"new Promise(done => setTimeout(done, {seconds * 1000}))")


class OnTheBoard(Scouting):
    def test_from_the_press_to_the_names(self):
        self.ais.does("claude", waits=1.2)
        tab = self.board()
        self.assertIn("Your own AI looks on the web, and the desk checks every name before you see it.", self.seen(tab))
        tab.click(PRESS)
        tab.until(OPEN)
        self.assertIn("This goes to Claude, on your plan: your field (Health care)", self.seen(tab))
        self.assertEqual(self.ais.started, [], "opening the box asks nobody")
        tab.click(NO)
        tab.until(f"!({OPEN})")
        self.assertEqual((self.ais.started, tab.js("document.activeElement.dataset.key")), ([], "scout open"))
        self.rest(tab)
        tab.click(PRESS)
        tab.until(OPEN)
        self.rest(tab)
        tab.click(YES)
        tab.until(RUNS)
        self.assertIn("Claude Code is searching the web.", self.seen(tab))
        self.assertFalse(tab.js(OPEN), "one yes is one search")
        tab.until(FOUND, 30)
        said = self.seen(tab)
        for words in ("Claude Code named 10 employers", "Mossbank Hospital Group", "3 jobs fit, out of 4", '"Runs three hospitals around Manchester"', "3 employers with nothing that fits today"):
            self.assertIn(words, said)
        self.assertNotIn("Closed Long Ago", said)
        tab.until("document.querySelector('#scout-says').textContent.startsWith('Claude Code named 10 employers')")   # for a screen reader
        self.assertEqual(len(self.ais.questions), 1)
        self.quiet(tab)

    def test_the_rest_of_a_double_click_and_a_second_enter_are_no_yes(self):
        tab = self.board()
        tab.click(PRESS, times=2)
        tab.until(OPEN)
        self.rest(tab)
        self.assertEqual((self.ais.started, tab.js(OPEN)), ([], True))
        tab.click(NO)
        self.rest(tab)
        tab.key("Enter", times=3)   # the button has the keyboard, and what comes after it are the words
        self.rest(tab)
        self.assertEqual((self.ais.started, tab.js(OPEN)), ([], True))
        self.assertEqual(tab.js("document.activeElement.className"), "asks")
        tab.key("Tab")
        tab.key("Enter")
        tab.until(FOUND, 30)
        self.assertEqual(len(self.ais.questions), 1, "with the keyboard it is one more press")

    def test_a_page_that_is_loaded_again_and_stop(self):
        self.ais.does("claude", does="hang alone")
        tab = self.board()
        tab.click(PRESS)
        tab.until(OPEN)
        self.rest(tab)
        tab.click(YES)
        tab.until(RUNS)
        tab.go(self.desk.url + "#board")
        tab.until(RUNS)
        tab.until("/for [2-9]\\d* seconds/.test(document.querySelector('#scout .far').textContent)")
        tab.click(".top a[href='#today']")   # the page goes on
        tab.until("document.title.startsWith('Today')")
        tab.click(".top a[href='#board']")
        tab.until(RUNS)
        tab.click(STOP)
        tab.until("document.querySelector('#scout').textContent.includes('You stopped it.')")
        self.assertTrue(tab.js(f"Boolean(document.querySelector(\"{PRESS}\"))"), "and it can be pressed again")
        self.quiet(tab)

    def test_a_yes_that_nobody_hears_is_said(self):
        tab = self.board()
        tab.click(PRESS)
        tab.until(OPEN)
        self.rest(tab)
        self.desk.shutdown()
        self.desk.socket.close()
        tab.click(YES)
        tab.until("document.querySelector('#scout .bad')?.textContent.includes('The desk is not running.') === true")
        self.assertEqual(self.ais.started, [])

    def test_how_many_pages_are_asked_is_a_bar_too(self):
        self.four.wait = 0.8
        tab = self.board()
        tab.click(PRESS)
        tab.until(OPEN)
        self.rest(tab)
        tab.click(YES)
        tab.until("(e => e && e.value > 0 && e.value < 1)(document.querySelector('#scout progress'))", 30)
        self.assertRegex(self.seen(tab), r"The desk asks the job pages now, and \d of 8 are done\.")
        self.four.wait = 0
        tab.until(FOUND, 30)

    def test_somebody_whose_ai_cant_search_sees_a_way_and_the_places(self):
        for model in ("none", "local"):
            tab = self.board(self.person(model))
            self.assertFalse(tab.js(f"Boolean(document.querySelector(\"{PRESS}\"))"))
            self.assertIn("pick Claude Code, Codex or Claude with an API key", self.seen(tab))
            self.assertIn("HealthJobsUK", self.seen(tab, "#places"))
            tab.click("#scout a")
            tab.until("document.title.startsWith('Set up')")

    def test_a_country_without_a_list_says_so(self):
        tab = self.board(self.person(place={"country": "Germany", "city": "Berlin", "distance": "20 km"}))
        self.assertIn("The desk has no list for Germany yet.", self.seen(tab, "#places"))
        self.assertEqual(tab.js("document.querySelectorAll('#places li').length"), 0)


class Following(Scouting):
    def test_a_press_follows_and_set_up_knows_it(self):
        tab = self.board(found=True)
        tab.click(self.follow(), times=2)   # and the second half of it takes nothing back
        tab.until("document.querySelector('#scout').textContent.includes('You follow it.')")
        self.rest(tab, 0.8)
        self.assertEqual(self.file_now()["employers"], [MOSSBANK])
        self.assertIn("You follow Mossbank Hospital Group.", tab.text("#scout-says"))
        self.assertEqual(tab.js("document.activeElement.textContent"), "Take it back")
        tab.click(".top a[href='#setup']")
        tab.until("document.title.startsWith('Set up')")
        self.assertEqual(tab.js("[...document.querySelectorAll('#follows li strong')].map(e => e.textContent)"), ["Mossbank Hospital Group"])
        self.assertTrue(tab.checked("search.mind", "both"))
        self.assertNotIn("changes that are not saved", tab.text("#state"))
        self.save_and_wait(tab)
        self.assertEqual((self.file_now()["employers"], self.file_now()["search"]["mind"]), ([MOSSBANK], "both"))
        tab.click(".top a[href='#board']")
        self.rest(tab)
        tab.click(self.follow())
        tab.until("!document.querySelector('#scout').textContent.includes('You follow it.')")
        self.assertEqual((self.file_now()["employers"], self.file_now()["search"]["mind"]), ([], "no"))
        tab.click(".top a[href='#setup']")
        self.assertEqual(tab.js("document.querySelectorAll('#follows li').length"), 0)
        self.assertTrue(tab.checked("search.mind", "no"))
        self.quiet(tab)

    def test_what_is_typed_in_set_up_meanwhile_stays(self):
        profile.save(profile.load(self.person()), self.file)
        tab = self.browser.tab()
        tab.go(self.desk.url)
        tab.until(READY)
        tab.write("#name", "Somebody Else")
        ask = self.ask("board")["scout"]["ask"]
        self.ask("scout", do="start", which=ask["which"], mark=ask["mark"])
        self.desk.scout.round.thread.join(60)
        tab.click(".top a[href='#board']")
        tab.until(FOUND)
        tab.click(self.follow())
        tab.until("document.querySelector('#scout').textContent.includes('You follow it.')")
        tab.click(".top a[href='#setup']")
        self.assertEqual((tab.value("#name"), tab.js("document.querySelectorAll('#follows li').length")), ("Somebody Else", 1))
        self.assertIn("not saved", tab.text("#state"))

    def test_the_folded_ones_stay_open_and_can_be_followed_too(self):
        tab = self.board(found=True)
        self.assertFalse(tab.js("document.querySelector('#scout details').open"))
        tab.click("#scout summary")
        fernacre = self.follow(played_scout.ON["ashby"] + "fernacre")
        tab.click(fernacre)
        tab.until("document.querySelector('#scout details').textContent.includes('You follow it.')")
        self.assertTrue(tab.js("document.querySelector('#scout details').open"))
        self.assertEqual(self.file_now()["employers"], [played_scout.ON["ashby"] + "fernacre"])

    def test_a_reason_why_not_stands_beside_the_button(self):
        tab = self.board(found=True)
        profile.save(profile.load(self.person(employers=[MOSSBANK])), self.file)   # somebody else was quicker
        tab.click(self.follow())
        tab.until("document.querySelector('#scout li .bad')?.textContent.includes('already') === true")


class Strangers(Scouting):
    MEAN = {"employers": [{"name": "<img src=x onerror=alert(1)>", "address": "https://www.mean.example/<b>", "reason": "x"}, {"name": "<b>Bold</b> Clinic\n\u202etxet", "address": "https://www.bold.example/a?x=1#y",
                                                                                                                                 "reason": "<script>alert(1)</script> " + "very " * 2000}],
            "sites": [{"name": "Trusted Bank", "address": "https://user@evil.example/", "reason": "fine"}, {"name": "www.trusted.example", "address": "https://other.example/", "reason": "fine"}]}

    def test_whatever_an_ai_writes_is_text_and_its_host_stands_beside_it(self):
        self.ais.does("claude", finds=json.dumps(self.MEAN))
        tab = self.board(found=True)
        self.assertEqual(tab.js("document.querySelectorAll('#hiring img, #hiring script, #places b, #scout b').length"), 0)
        links = tab.js("[...document.querySelectorAll('#places h3 ~ ul a')].map(e => [e.textContent, e.getAttribute('href'), e.rel, e.target, e.parentElement.querySelector('.host').textContent])")
        self.assertEqual(links, [["other.example", "https://other.example/", "noopener noreferrer", "_blank", "other.example"],
                                 ["<b>Bold</b> Clinic txet", "https://www.bold.example/a", "noopener noreferrer", "_blank", "www.bold.example"]])
        self.assertIn("Nobody has checked these", self.seen(tab, "#places"))
        self.assertLess(tab.js("Math.max(...[...document.querySelectorAll('#places li')].map(e => e.textContent.length))"), 260)
        self.assertNotIn("evil", self.seen(tab, "#hiring"))
        self.quiet(tab)

    def test_it_fits_on_every_screen_in_light_and_dark(self):
        some = json.loads(played_scout.answer("Manchester"))
        some["sites"].append({"name": "W" * 300, "address": "https://" + "long-name-" * 6 + "x.example/" + "a" * 100, "reason": "w" * 400})
        self.ais.does("claude", finds=json.dumps(some))
        for width in (1280, 820, 375, 320):
            tab = self.board(found=width == 1280, width=width)
            self.assertEqual(tab.sideways(), 0, width)
            if width < 400:
                tab.js("document.querySelector('#scout summary').click()")
                small = tab.js("[...document.querySelectorAll('#scout button')].filter(e => e.getBoundingClientRect().height < 44).length")
                self.assertEqual(small, 0, "a finger needs some room")
            names = tab.js("[...document.querySelectorAll('#hiring button, #hiring a')].map(e => e.ariaLabel || e.textContent)")
            self.assertTrue(all(name.strip() for name in names))
            follows = [name for name in names if name.startswith("Follow")]
            self.assertEqual(len(follows), len(set(follows)), "every button says whom it follows")


if __name__ == "__main__":
    unittest.main()
