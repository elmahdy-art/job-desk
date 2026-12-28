"""Uses "Look for me" in a real browser, with a mouse and with keys, for free: on the Job board, and on Today for somebody who names the employers. The scheduler
of the computer is played, see fake_timers.py, so no task is ever put on it. It needs Python and Chrome or Edge.

    python tests/test_browser_byself.py
    python tests/test_browser_byself.py LookForMe      one group

Every test has a desk of its own, in a folder that is thrown away."""
import datetime
import json
import sys
import time
import unittest
from unittest import mock

import chrome
import test_page   # it says where the desk is, so it comes before everything that needs it
import fake_boards
import fake_sites as fake
import fake_timers
from desk import byself, day, profile, timers
from test_browser_board import LOOKED, OnBoard
from test_page import answers
from test_sites import person

PLAYED = fake_timers.played


class ByItself(OnBoard):
    """A desk on a computer with a played Windows."""

    def setUp(self):
        self.enterContext(fake_timers.on("windows", python=sys.executable))
        PLAYED.clear()
        self.addCleanup(PLAYED.clear)
        super().setUp()
        self.name = timers.name_of(self.home)

    def visit_today(self, me: dict | None = None, **more) -> chrome.Tab:
        """Today, for somebody who names the employers."""
        profile.save(me or profile.load(answers("grace", employers=fake_boards.ALL)), self.file)
        tab = self.browser.tab(**more)
        tab.go(self.desk.url + "#today")
        tab.until("document.querySelector('#list').children.length > 0 && document.querySelector('#state').textContent !== ''")
        return tab

    @staticmethod
    def at(part: str, what: str) -> str:
        """Something in the box of one page."""
        return f"[data-itself={part}] {what}"

    def often(self, part: str) -> str:
        return self.at(part, "label select")

    def pick(self, tab: chrome.Tab, part: str, often: str) -> None:
        tab.choose(self.often(part), often)

    def saved(self) -> dict:
        return json.loads(self.file.read_text(encoding="utf-8")).get("by_itself", {})

    def told(self, tab: chrome.Tab, part: str, words: str) -> None:
        """What the page says after a press."""
        tab.until(f"document.querySelector({json.dumps(self.at(part, '.done'))}).textContent.startsWith({json.dumps(words)})")

    @staticmethod
    def come_back(tab: chrome.Tab) -> None:
        time.sleep(0.35)   # nobody is quicker than that, and twice in a moment counts once
        tab.js("window.dispatchEvent(new Event('focus'))")


class LookForMe(ByItself):
    """The control itself."""

    def test_it_stands_under_look_now_and_is_off(self):
        tab = self.open_board(person())
        self.assertEqual((tab.value(self.often("board")), tab.text(self.at("board", "label span"))), ("never", "Look for me"))
        self.assertEqual(tab.js("[...document.querySelectorAll('[data-itself=board] label option')].map(e => e.textContent)"), ["Never", "Every day", "On weekdays", "Once a week"])
        self.assertIn("The desk looks only when you press the button.", tab.text("[data-itself=board]"))
        self.assertEqual(tab.js("['input', 'select[data-f$=day]', '.amiss'].map(e => document.querySelector(`[data-itself=board] ${e}`).checkVisibility())"), [False] * 3)
        self.assertGreaterEqual(self.top(tab, "[data-itself=board]"), tab.box("#board-go")["bottom"])
        self.assertLess(self.top(tab, "[data-itself=board]"), self.top(tab, "#openings"))
        self.to(tab, "today")
        self.assertFalse(tab.js("document.querySelector('[data-itself=today]').checkVisibility()"), "it is one setting, and it is on the Job board")
        self.assertEqual(PLAYED.asked, [])
        self.quiet(tab)

    def test_it_asks_before_sites_that_nobody_said_yes_to(self):
        tab = self.open_board(person(), look=False)
        self.pick(tab, "board", "weekdays")
        tab.until("document.querySelector('[data-key=yes]')?.checkVisibility()")
        self.assertIn("NHS Jobs and Arbeitnow are ticked because they suit your answers", tab.text(self.at("board", ".amiss")))
        self.assertEqual((tab.value(self.often("board")), self.saved(), PLAYED.tasks), ("weekdays", {}, {}))
        tab.click("[data-key=no]")
        self.assertFalse(tab.js("document.querySelector('[data-itself=board] .amiss').checkVisibility()"))
        self.pick(tab, "board", "weekdays")   # somebody who changes their mind right away
        tab.until("document.querySelector('[data-key=yes]')?.checkVisibility()")
        tab.click("[data-key=no]")
        tab.until("document.querySelector('[data-itself=board] label select').value === 'never'")
        self.assertFalse(tab.js("document.querySelector('[data-itself=board] .amiss').checkVisibility()"))
        self.assertEqual((self.saved(), self.four.sites.asked), ({}, []))
        self.pick(tab, "board", "every day")
        tab.until("document.querySelector('[data-key=yes]')?.checkVisibility()")
        tab.click("[data-key=yes]")
        self.told(tab, "board", "The desk looks by itself every day at 07:00 from now on.")
        self.assertEqual((self.saved()["often"], list(PLAYED.tasks)), ("every day", [self.name]))
        self.assertIn("The next look is", tab.text("[data-itself=board]"))
        self.assertFalse(tab.js("document.querySelector('[data-itself=board] .amiss').checkVisibility()"))
        self.assertEqual(self.four.sites.asked, [], "and nobody was asked for that")
        self.quiet(tab)

    def test_the_day_shows_up_with_once_a_week_and_never_takes_everything_away(self):
        tab = self.open_board(person())
        tab.click("#look-now")
        tab.until(LOOKED)
        self.pick(tab, "board", "once a week")
        self.told(tab, "board", "The desk looks by itself every Monday at 07:00 from now on.")
        self.assertEqual(tab.js("['input', 'select[data-f$=day]'].map(e => document.querySelector(`[data-itself=board] ${e}`).checkVisibility())"), [True] * 2)
        tab.choose("[data-itself=board] select[data-f$=day]", "Friday")
        self.told(tab, "board", "The desk looks by itself every Friday at 07:00 from now on.")
        self.assertEqual(self.saved(), {"often": "once a week", "at": "07:00", "day": "Friday"})
        self.assertIn("<Friday />", PLAYED.tasks[self.name])
        self.assertEqual(tab.js("[document.querySelector('[data-itself=board] select[data-f$=day]').ariaLabel, document.querySelector('[data-itself=board] input').ariaLabel]"),
                         ["On which day", "At what time"])
        self.pick(tab, "board", "never")
        self.told(tab, "board", "The desk does not look by itself any more. Its task is gone from Windows.")
        self.assertEqual(PLAYED.tasks, {})
        self.assertEqual(tab.js("['input', 'select[data-f$=day]'].map(e => document.querySelector(`[data-itself=board] ${e}`).checkVisibility())"), [False] * 2)

    def test_a_time_that_is_typed_is_saved_once_and_not_at_every_key(self):
        tab = self.visit_today()
        self.pick(tab, "today", "every day")
        self.told(tab, "today", "The desk looks by itself every day at 07:00")
        before = len([words for words in PLAYED.asked if "/Create" in words])
        tab.js("document.querySelector('[data-itself=today] input').focus()")
        for time_now in ("08:00", "08:03", "08:30"):   # what a field for a time has while somebody types 08:30
            tab.js(f"(e => {{ e.value = '{time_now}'; e.dispatchEvent(new Event('input', {{bubbles: true}})); }})(document.querySelector('[data-itself=today] input'))")
        self.come_back(tab)
        self.assertEqual(tab.value("[data-itself=today] input"), "08:30", "coming back takes nothing away that is typed")
        self.told(tab, "today", "The desk looks by itself every day at 08:30 from now on.")
        self.assertEqual((self.saved()["at"], len([words for words in PLAYED.asked if "/Create" in words]) - before), ("08:30", 1))
        tab.js("(e => { e.value = '09:15'; e.dispatchEvent(new Event('input', {bubbles: true})); e.blur(); })(document.querySelector('[data-itself=today] input'))")
        self.told(tab, "today", "The desk looks by itself every day at 09:15 from now on.")   # whoever leaves the field is done
        tab.js("(e => { e.focus(); e.value = ''; e.dispatchEvent(new Event('input', {bubbles: true})); e.blur(); })(document.querySelector('[data-itself=today] input'))")
        self.assertEqual((tab.value("[data-itself=today] input"), self.saved()["at"]), ("09:15", "09:15"), "no time is no answer")

    def test_somebody_who_names_the_employers_has_it_on_today(self):
        tab = self.visit_today()
        self.assertGreaterEqual(self.top(tab, "[data-itself=today]"), tab.box("#read")["bottom"])
        self.pick(tab, "today", "every day")
        self.told(tab, "today", "The desk looks by itself every day at 07:00 from now on.")
        self.assertIn("It asks the employers you follow, sorts, and stops.", tab.text("[data-itself=today]"))
        self.to(tab, "board")
        self.assertFalse(tab.js("document.querySelector('[data-itself=board]').checkVisibility()"))
        self.to(tab, "setup")
        self.says(tab, "When it looks by itself", "Every day at 07:00.")
        tab.write("#name", "Gwen")
        self.save_and_wait(tab)
        self.assertEqual((self.saved()["often"], self.file_now()["name"]), ("every day", "Gwen"), "and Set up says nothing about a file that something else changed")
        self.quiet(tab)

    def test_when_windows_says_no_it_goes_back_and_says_why(self):
        tab = self.visit_today()
        PLAYED.refuses["/Create"] = 0x80070005
        self.pick(tab, "today", "every day")
        tab.until("Boolean(document.querySelector('[data-itself=today] > .bad'))")
        self.assertEqual(tab.text("[data-itself=today] > .bad"), "Nothing is saved, because Windows did not take the task: it said 0x80070005.")
        self.assertEqual((tab.value(self.often("today")), tab.js("document.querySelector('[data-itself=today] > .bad').getAttribute('role')")), ("never", "alert"))
        PLAYED.refuses.clear()
        self.pick(tab, "today", "every day")
        self.told(tab, "today", "The desk looks by itself")
        self.assertFalse(tab.js("Boolean(document.querySelector('[data-itself=today] > .bad'))"))

    def test_when_the_desk_is_closed_it_goes_back_and_says_so(self):
        tab = self.visit_today()
        self.stop(self.desk)
        self.pick(tab, "today", "every day")
        tab.until("document.querySelector('[data-itself=today] > .bad')?.textContent.startsWith('Nothing is saved. The desk is not running.')")
        self.assertEqual(tab.value(self.often("today")), "never")
        self.desk.serve_forever = lambda *_: None
        self.desk.shutdown = lambda: None

    def test_the_last_of_several_quick_answers_counts(self):
        tab = self.visit_today()
        for often in ("every day", "once a week", "never", "weekdays"):
            self.pick(tab, "today", often)
        self.told(tab, "today", "The desk looks by itself on weekdays at 07:00 from now on.")
        self.assertEqual((tab.value(self.often("today")), self.saved()["often"], list(PLAYED.tasks)), ("weekdays", "weekdays", [self.name]))

    def test_with_the_keyboard_alone(self):
        tab = self.open_board(person(), look=False)
        tab.js("document.querySelector('#look-now').focus()")
        tab.key("Tab")
        self.assertTrue(tab.js("document.activeElement === document.querySelector('[data-itself=board] label select')"))
        tab.key("ArrowDown")
        tab.until("document.querySelector('[data-key=yes]')?.checkVisibility()")
        self.assertEqual(tab.value(self.often("board")), "every day")
        for _ in range(8):
            tab.key("Tab")
            if tab.js("document.activeElement.dataset.key") == "yes":
                break
        tab.key("Enter")
        self.told(tab, "board", "The desk looks by itself every day at 07:00")
        self.assertTrue(tab.js("document.activeElement === document.querySelector('[data-itself=board] label select')"), "the button is gone, and the keyboard is still there")

    def test_on_linux_it_says_that_it_comes_later(self):
        with fake_timers.on(""):
            tab = self.visit_today()
            self.assertTrue(tab.js("document.querySelector('[data-itself=today] label select').disabled"))
            self.assertIn(byself.NOT_HERE, tab.text("[data-itself=today]"))
            self.quiet(tab)

    def test_on_every_width_nothing_sticks_out(self):
        self.four.give("reed", REED_KEY="a-wrong-one")
        me = person(mind="both", employers=fake_boards.ALL[:2], ticks=["nhs", "reed"])
        profile.save(profile.load(json.loads(json.dumps(me)) | {"by_itself": {"often": "once a week", "at": "07:00", "day": "Wednesday"}}), self.file)
        byself.run(self.home)
        for width in (320, 375, 820, 1280):
            for part in ("board", "today"):
                tab = self.browser.tab(width, 900)
                tab.go(f"{self.desk.url}#{part}")
                tab.until(f"document.querySelector('[data-itself={part}] .amiss').checkVisibility()")
                self.assertEqual(tab.sideways(), 0, (width, part))
                self.assertIn("Reed did not take your key.", tab.text(f"[data-itself={part}]"))
                box = tab.box(f"[data-itself={part}]")
                self.assertTrue(tab.js(f"[...document.querySelectorAll('[data-itself={part}] *')].filter(e => e.checkVisibility()).every(e => e.getBoundingClientRect().right <= {box['right'] + 1})"), width)
        self.quiet(tab)


class ComesBack(ByItself):
    """The desk looked while nobody was there, and somebody comes back to the page."""

    def test_what_it_found_shows_up_and_what_was_typed_stays(self):
        profile.save(person(ticks=["nhs", "arbeitnow"]), self.file)
        tab = self.open_board(None)
        self.pick(tab, "board", "every day")
        self.told(tab, "board", "The desk looks by itself")
        self.to(tab, "setup")
        if not tab.js("document.querySelector('#city').checkVisibility()"):
            tab.click("#steps button:nth-child(2)")
        tab.write("#city", "Salf")
        self.to(tab, "board")
        self.four.sites.jobs["nhs"].append(fake.nhs("Staff Nurse", "Heronsgate Hospital", days=0))
        byself.run(self.home)
        self.assertNotIn("Heronsgate Hospital at", " ".join(self.jobs(tab)))
        self.come_back(tab)
        tab.until("document.querySelector('#openings').textContent.includes('Heronsgate Hospital') && document.querySelector('[data-itself=board] .how').textContent !== ''")
        self.assertRegex(tab.text("[data-itself=board]"), r"Looked by itself today at \d\d:\d\d, 1 new\.")
        self.to(tab, "today")
        tab.until("document.querySelector('[data-itself=today]').checkVisibility()")
        self.assertRegex(tab.text("[data-itself=today]"), r"Looked by itself today at \d\d:\d\d, 1 new\. Change when it looks, on the Job board")
        tab.click("[data-itself=today] a")
        tab.until("document.title === 'Job board, Job desk'")
        self.to(tab, "setup")
        self.assertEqual(tab.value("#city"), "Salf")
        self.quiet(tab)

    def test_a_rule_somebody_is_typing_is_not_taken_away(self):
        tab = self.visit_today()
        tab.click("#read")
        tab.until("Boolean(document.querySelector('#list [data-choice=no]'))")
        tab.click("#list [data-choice=no]")
        tab.until("Boolean(document.querySelector('#list [data-wrong=title]'))")
        tab.click("#list [data-wrong=title]")
        tab.until("document.querySelector('#rule')?.checkVisibility()")
        tab.write("#rule", "Skip jobs with a night shift")
        self.four.jobs["lever"]["pellbrook"] = []   # the job that is asked about is gone
        with mock.patch.object(day, "now", lambda now=day.now() + datetime.timedelta(minutes=5): now):
            self.desk.today(read=True)
        self.come_back(tab)
        time.sleep(0.5)
        self.assertEqual(tab.value("#rule"), "Skip jobs with a night shift")

    def test_a_task_that_is_gone_is_said_and_one_press_sets_it_right(self):
        tab = self.visit_today()
        self.pick(tab, "today", "every day")
        self.told(tab, "today", "The desk looks by itself")
        PLAYED.tasks.clear()
        self.come_back(tab)
        tab.until("document.querySelector('[data-key=right]')?.checkVisibility()")
        self.assertIn("Windows has no task for it any more, so the desk does not look by itself.", tab.text("[data-itself=today]"))
        self.assertEqual(tab.text("[data-itself=today] .done"), "", "what was said before is not true any more")
        tab.click("[data-key=right]")
        self.told(tab, "today", "It is set right.")
        self.assertFalse(tab.js("document.querySelector('[data-itself=today] .amiss').checkVisibility()"))
        self.assertEqual(list(PLAYED.tasks), [self.name])
        self.quiet(tab)

    def test_the_page_is_there_before_the_computer_has_answered(self):
        profile.save(profile.load(answers("grace", employers=fake_boards.ALL) | {"by_itself": {"often": "every day"}}), self.file)
        real = timers.there

        def slow(name):
            time.sleep(1.5)
            return real(name)

        with mock.patch.object(timers, "there", slow):
            start = time.monotonic()
            tab = self.visit_today(profile.load(self.file))
            self.assertFalse(tab.js("document.querySelector('[data-itself=today] .amiss').checkVisibility()"))
            tab.until("document.querySelector('[data-itself=today] .amiss').checkVisibility()")
            self.assertGreater(time.monotonic() - start, 1.5)

    def test_a_question_that_is_open_waits(self):
        tab = self.open_board(person(), look=False)
        self.pick(tab, "board", "every day")
        tab.until("document.querySelector('[data-key=yes]')?.checkVisibility()")
        self.come_back(tab)
        time.sleep(0.4)
        self.assertTrue(tab.js("document.querySelector('[data-key=yes]').checkVisibility()"))
        self.assertEqual(tab.value(self.often("board")), "every day")


if __name__ == "__main__":
    unittest.main()
