"""Uses "Try your AI" in part 7 of Set up in a real browser, with a mouse and with keys, for free. Every AI is played, see fake_ais.py: no real one is ever started
or asked. It needs Python and Chrome or Edge.

    python tests/test_browser_try.py
    python tests/test_browser_try.py Trying      one group

Every test has a desk of its own, in a folder that is thrown away."""
import json
import re
import sys
import time
import unittest

import chrome
import test_page   # it says where the desk is, so it comes before everything that needs it
import fake_ais
from desk import ai, form, profile, tryout
from test_browser import InBrowser
from test_page import answers

READS = "document.querySelector('#try-press').dataset.do === 'stop'"
RESTS = "document.querySelector('#try-press').dataset.do === 'start'"


class Trying(InBrowser):
    def setUp(self):
        self.ais = self.enterContext(fake_ais.Played())
        ai._PLAIN.clear()
        super().setUp()

    def visit_try(self, model: str = "code", **more):
        return self.visit(answers("grace", reader={"model": model, "most_per_day": 5}), **more)

    def seen(self, tab: chrome.Tab, what: str) -> str:
        return " ".join(tab.text(what).split())

    def rows(self, tab: chrome.Tab) -> dict:
        return dict(tab.js("[...document.querySelectorAll('#try-result dl > div')].map(row => [row.querySelector('dt').textContent, row.querySelector('strong').textContent])"))

    def test_before_while_it_reads_and_after(self):
        self.ais.program("claude", waits=0.15)
        tab = self.visit_try()
        before = self.everything()
        said = self.seen(tab, "#try")
        for words in ("Try your AI", "reads 27 invented postings", "None of your answers go with them", "about 47,000 tokens", "counts toward your Claude plan"):
            self.assertIn(words, said)
        self.assertEqual((self.seen(tab, "#try-press"), self.ais.started), ("Try it", []))
        tab.click("#try-press")
        tab.until(READS)
        tab.until("/ [1-9]\\d* of 27 postings done/.test(document.querySelector('#try-far').textContent)")
        self.assertTrue(0 < tab.js("document.querySelector('#try-share').value") < 1)
        self.assertEqual((self.seen(tab, "#try-press"), tab.js("document.querySelector('#try-result').hidden")), ("Stop", True))
        self.assertIn("You can go on using the page.", self.seen(tab, "#try"))
        tab.until(RESTS, 60)
        self.assertEqual(self.rows(tab), {"Jobs that landed where they belong": "27 of 27", "Answers that were right": "207 of 207", "Quotes that are not in the posting": "0",
                                          "Time": self.rows(tab)["Time"], "Used": self.rows(tab)["Used"]})
        self.assertRegex(self.seen(tab, "#try-result"), r"^Claude Code with claude-opus-5-6, on \d+ \w+ \d{4}\.")
        self.assertRegex(self.rows(tab)["Used"], r"^About \d\d,000 tokens$")
        self.assertRegex(tab.js("document.querySelector('#try-says').textContent"), "27 of 27", "a screen reader hears how it went")
        self.assertEqual((self.seen(tab, "#try-press"), tab.js("document.querySelector('#try-share').hidden")), ("Try it again", True))
        self.assertEqual(tab.text("#state"), "These are your saved answers.", "there is nothing to save")
        self.assertEqual({name: words for name, words in self.everything().items() if name != tryout.FILE}, before)
        self.quiet(tab)

    def test_stop_and_a_page_that_is_loaded_again(self):
        self.ais.program("claude", waits=0.3)
        tab = self.visit_try()
        tab.click("#try-press")
        tab.until("/ [1-9]\\d* of 27 postings done/.test(document.querySelector('#try-far').textContent)")
        tab.go(self.desk.url)
        tab.until(READS)
        self.assertRegex(self.seen(tab, "#try-far"), r"^Claude Code is reading\. [1-9]\d* of 27 postings done\.$", "it went on without the page")
        tab.click("#try-press")
        tab.until(RESTS)
        self.assertEqual((self.seen(tab, "#try-far"), tab.js("document.querySelector('#try-amiss').hidden")), ("You stopped it.", True), "and that is no trouble")
        self.assertRegex(self.seen(tab, "#try-result"), r"It read only \d+ of the 27 postings\.$")
        asked = len(self.ais.questions)
        time.sleep(0.6)
        self.assertEqual(len(self.ais.questions), asked, "and nothing goes on behind it")
        self.quiet(tab)

    def test_a_program_that_is_missing_or_has_nobody_signed_in(self):
        tab = self.visit_try()
        self.assertRegex(self.seen(tab, "#try-amiss"), r"^The desk did not find Claude Code on this computer\. Get it from claude\.com/claude-code, open a terminal")
        self.assertTrue(tab.js("document.querySelector('#try-press').hidden"), "there is nothing to press")
        self.ais.program("claude", signed="nobody")
        tab.js("dispatchEvent(new Event('focus'))")   # somebody comes back to the page
        tab.until("!document.querySelector('#try-press').hidden")
        self.assertTrue(tab.js("document.querySelector('#try-amiss').hidden"))
        tab.click("#try-press")
        tab.until("document.querySelector('#try-amiss').textContent.includes('Nobody is signed in to Claude Code')")
        self.assertIn("type claude and sign in with your Claude account", self.seen(tab, "#try-amiss"))
        self.assertEqual((self.seen(tab, "#try-press"), self.ais.questions), ("Try it", []))
        self.assertEqual(tab.js("document.querySelectorAll('#try input, #try a, #try form').length"), 0, "the desk offers no login and asks for no key")
        self.ais.does("claude", signed="plan")
        tab.click("#try-press")
        tab.until("document.querySelector('#try-press').textContent === 'Try it again'", 60)
        self.assertTrue(tab.js("document.querySelector('#try-amiss').hidden"), "the old trouble is gone")

    def test_every_choice_says_who_pays_and_what_it_takes(self):
        self.ais.everybody()
        tab = self.visit_try()
        for model, words in (("codex", "counts toward your ChatGPT plan"), ("claude", "You pay for that: at most $2."), ("other", "You pay for that: at most $1."), ("local", "That costs nothing"),
                             ("code", "counts toward your Claude plan")):
            tab.choose("#model", model)
            tab.until(f"document.querySelector('#try-about').textContent.includes({json.dumps(words)})")
            self.assertEqual(self.seen(tab, "#takes"), form.WHAT_IT_TAKES[model])
            self.assertEqual(tab.js("document.querySelector('#most').offsetParent !== null"), model in ("claude", "other"), "the limit for a day is only for whoever pays by use")
        tab.choose("#model", "none")
        tab.until("document.querySelector('#try').hidden")
        self.assertEqual(self.seen(tab, "#takes"), form.WHAT_IT_TAKES["none"])
        self.assertIn("takes", tab.js("document.querySelector('#model').getAttribute('aria-describedby')").split())
        self.assertEqual((self.ais.started, self.ais.asked), ([], []), "looking at them asks nobody")
        self.save_and_wait(tab)
        self.assertEqual(self.file_now()["reader"]["model"], "none")

    def test_another_choice_while_it_reads_shows_the_one_that_reads(self):
        self.ais.everybody(waits=0.2)
        tab = self.visit_try()
        tab.click("#try-press")
        tab.until(READS)
        for model in ("claude", "none"):
            tab.choose("#model", model)
            time.sleep(0.7)
            self.assertRegex(self.seen(tab, "#try-far"), "^(?:Claude Code is reading|The desk is starting Claude Code)")
        tab.click("#try-press")
        tab.until("document.querySelector('#try').hidden")
        self.assertEqual(self.ais.asked, [])

    def test_the_limit_is_told_before_the_press_and_holds(self):
        self.ais.web("claude")
        tab = self.visit_try("claude")
        tab.write("#most", "0")
        tab.until("document.querySelector('#try-amiss').textContent.includes('With a limit of $0 a day it reads nothing')")
        self.assertTrue(tab.js("document.querySelector('#try-press').hidden"))
        tab.write("#most", "0.2")
        tab.until("document.querySelector('#try-about').textContent.includes('at most $0.20, because that is what is left of your limit today')")
        tab.click("#try-press")
        tab.until(f"document.querySelector('#try-amiss').textContent.includes('is used up for today')", 60)
        self.assertRegex(self.seen(tab, "#try-result"), r"It read only \d+ of the 27 postings\.$")
        self.assertRegex(self.rows(tab)["Used"], r"tokens, \$0\.\d\d$")
        tab.write("#most", "lots")
        tab.until("!document.getElementById('bad-reader.most_per_day').hidden")
        self.quiet(tab)

    def test_with_keys_only(self):
        """The button keeps the focus while everything around it changes, so whoever pressed it can stop it with the next press."""
        self.ais.program("claude", waits=0.2)
        tab = self.visit_try()
        tab.click("#jobs")
        tab.key("Tab")
        self.assertEqual(tab.focus(), "try-press")
        tab.key("Enter")
        tab.until(READS)
        time.sleep(0.8)
        self.assertEqual(tab.focus(), "try-press")
        tab.key("Space")
        tab.until(RESTS)
        self.assertEqual((tab.focus(), self.seen(tab, "#try-far")), ("try-press", "You stopped it."))

    def test_a_button_that_goes_away_gives_the_focus_to_its_title(self):
        self.ais.web("claude")
        tab = self.visit_try("claude")
        tab.write("#most", "0.2")
        tab.until("document.querySelector('#try-about').textContent.includes('$0.20')")
        tab.js("document.querySelector('#try-press').focus()")
        tab.key("Enter")
        tab.until("document.querySelector('#try-press').hidden", 60)
        self.assertEqual(tab.focus(), "try-name")

    def test_a_double_click_starts_it_and_does_not_stop_it(self):
        self.ais.program("claude", waits=0.2)
        tab = self.visit_try()
        tab.js("document.querySelector('#try-press').scrollIntoView({block: 'center'})")
        box = tab.box("#try-press")
        x, y = box["left"] + 20, box["top"] + 20
        for count in (1, 2):
            tab.ask("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", buttons=1, clickCount=count)
            tab.ask("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", buttons=0, clickCount=count)
            tab.until(READS)   # the button says Stop by the time of the second press
            box = tab.box("#try-press")
            x, y = box["left"] + 20, box["top"] + 20
        time.sleep(1)
        self.assertTrue(tab.js(READS))
        self.assertFalse(self.desk.trying.round.stop.pressed.is_set())

    def test_the_rest_of_the_page_goes_on_and_holds_still_under_the_mouse(self):
        self.ais.program("claude", waits=0.15)
        tab = self.visit_try()
        tab.click("#try-press")
        tab.until(READS)
        tab.write("#name", "Gracia")
        self.save_and_wait(tab)
        self.assertEqual(self.file_now()["name"], "Gracia")
        self.assertEqual(sorted(json.loads(self.file.read_text(encoding="utf-8"))["reader"]), sorted(profile.load({})["reader"]), "nothing of it gets among the answers")
        at = tab.box("#jobs")
        tab._mouse("mousePressed", at["left"] + 5, at["top"] + 5, True)
        far = self.seen(tab, "#try-far")
        time.sleep(1.5)
        self.assertEqual(self.seen(tab, "#try-far"), far, "nothing moves while a button of the mouse is down")
        tab._mouse("mouseReleased", at["left"] + 5, at["top"] + 5, False)
        tab.until(f"document.querySelector('#try-far').textContent !== {json.dumps(far)}")
        self.quiet(tab)

    def test_the_desk_is_closed_while_it_reads(self):
        self.ais.program("claude", waits=0.3)
        tab = self.visit_try()
        tab.click("#try-press")
        tab.until("/ [1-9]\\d* of 27 postings done/.test(document.querySelector('#try-far').textContent)")
        self.stop(self.desk)
        tab.until("!document.querySelector('#try-amiss').hidden && document.querySelector('#try-amiss').textContent.startsWith('The desk is not running.')")

    def test_nothing_sticks_out(self):
        """In a wide window, on a tablet and on a phone: before, while it reads and after, and with the longest words there are."""
        self.ais.everybody(does=["made up", "badly", "well"], model="an-invented-model-with-a-very-long-name-that-has-no-space-in-it/2026-12-27:120b", waits=0.1)
        for width in (1280, 820, 375):
            with self.subTest(width):
                (self.home / tryout.FILE).unlink(missing_ok=True)
                tab = self.visit_try("other", width=width)

                def fits() -> None:
                    self.assertEqual(tab.sideways(), 0)
                    wide = tab.js("""(() => { const box = document.querySelector('#try').getBoundingClientRect(); return [...document.querySelectorAll('#try *')]
                        .filter(e => e.offsetParent && e.id !== 'try-says' && e.getBoundingClientRect().right > box.right + .5).map(e => e.textContent); })()""")
                    self.assertEqual(wide, [])
                    self.assertGreaterEqual(tab.box("#try-press")["height"], 44)

                fits()
                tab.click("#try-press")
                tab.until(READS)
                fits()
                tab.until(RESTS, 60)
                self.assertRegex(self.seen(tab, "#try-result"), re.escape("an-invented-model"))
                fits()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    unittest.main()
