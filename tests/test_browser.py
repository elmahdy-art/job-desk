"""Uses the Set up page in a real browser, with a mouse and with keys, for free. It needs Python and Chrome or Edge.

    python tests/test_browser.py
    python tests/test_browser.py Typing      one group

Every test has a desk of its own, in a folder that is thrown away."""
import csv
import json
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import chrome
import test_page
import demo_page
import fake_boards
from desk import day, profile, server, shape, tracker
from test_page import EXPECTED, PEOPLE, answers

READY = "document.querySelector('#state').textContent || !document.querySelector('#broken').hidden"
SAVED = "document.querySelector('#state').textContent.startsWith('Saved in')"
BUTTON = ".btn[type=submit]"


@unittest.skipUnless(chrome.find(), "this one needs Chrome or Edge")
class InBrowser(test_page.Served):
    """One browser for the group, and a new tab for every test."""

    @classmethod
    def setUpClass(cls):
        cls.browser = chrome.Browser()
        cls.addClassCleanup(cls.browser.close)

    def visit(self, raw: dict | None = None, width: int = 1280, height: int = 900, guided: bool = False) -> chrome.Tab:
        """The page, as if this person had saved these answers before."""
        if raw is not None:
            profile.save(profile.load(raw), self.file)
        tab = self.browser.tab(width, height)
        tab.go(self.desk.url)
        tab.until(READY)
        # Legacy full form checks exercise all fields. The guided flow has its own tests.
        if not guided and tab.js("document.querySelector('#all-steps')?.checkVisibility()"):
            tab.click("#all-steps")
            tab.js("document.querySelector('.top a').focus(); window.scrollTo(0,0)")
        return tab

    def panel(self, tab: chrome.Tab) -> dict:
        """The panel as it is on the screen."""
        return dict(tab.js("""[...document.querySelectorAll('#lines dt')].map(dt => {
            const dd = dt.nextElementSibling, li = [...dd.querySelectorAll('li')];
            return [dt.textContent, li.length ? li.map(one => one.textContent) : dd.textContent]; })"""))

    def says(self, tab: chrome.Tab, name: str, words: str) -> None:
        tab.until(f"""[...document.querySelectorAll('#lines dt')].find(dt => dt.textContent === {json.dumps(name)})
            ?.nextElementSibling.textContent.includes({json.dumps(words)})""")

    def bad(self, tab: chrome.Tab, where: str) -> str:
        """The sentence beside this field, when it can be seen."""
        return tab.js(f"(e => e.hidden ? '' : e.innerText)(document.getElementById({json.dumps('bad-' + where)}))")

    def file_now(self) -> dict:
        return profile.load(self.file)

    @staticmethod
    def with_mind(raw: dict, mind: str = "yes") -> dict:
        """These answers after a save on the page, which asks if somebody has employers in mind."""
        return raw | {"search": {"mind": mind}}

    def save_and_wait(self, tab: chrome.Tab) -> None:
        tab.click(BUTTON)
        tab.until(SAVED)

    def quiet(self, tab: chrome.Tab) -> None:
        """No script fell over, nothing was blocked, and nothing was asked of any other computer."""
        self.assertEqual([one["exceptionDetails"] for one in tab.heard("Runtime.exceptionThrown")], [])
        self.assertEqual([one["entry"]["text"] for one in tab.heard("Log.entryAdded") if one["entry"]["level"] == "error"], [])
        asked = {one["request"]["url"] for one in tab.heard("Network.requestWillBeSent")}
        self.assertEqual([url for url in asked if not url.startswith((self.desk.url, "data:"))], [])


@unittest.skipUnless(chrome.find(), "this one needs Chrome or Edge")
class Driver(unittest.TestCase):
    """The browser these tests start is really thrown away, also when it is not ready in time."""

    def test_it_leaves_nothing_behind(self):
        started, real = [], chrome.subprocess.Popen

        def start(*words, **more):
            started.append(real(*words, **more))
            return started[-1]

        with mock.patch.object(chrome.subprocess, "Popen", start):
            chrome.Browser().close()
            with self.assertRaises(RuntimeError):
                chrome.Browser(seconds=0)
        self.assertEqual(len(started), 2)
        for run in started:
            home = next(word for word in run.args if word.startswith("--user-data-dir=")).partition("=")[2]
            self.addCleanup(run.kill)
            self.assertIsNotNone(run.poll(), "it is still running")
            self.assertFalse(Path(home).exists(), home)

    def test_it_waits_while_the_browser_is_still_writing_its_address(self):
        """On a busy Windows computer the file is there for a moment before it can be read."""
        real, refused = Path.read_text, []

        def read(file, *words, **more):
            if file.name == "DevToolsActivePort" and len(refused) < 3:
                refused.append(file)
                raise PermissionError(13, "Permission denied")
            return real(file, *words, **more)

        with mock.patch.object(Path, "read_text", read):
            chrome.Browser().close()
        self.assertEqual(len(refused), 3)


class Answering(InBrowser):
    """Fill it in, see what changes, save, close, open again."""

    def test_answer_save_close_and_open_again(self):
        tab = self.visit()
        self.assertEqual(self.panel(tab), EXPECTED["people"]["new"]["panel"])
        self.assertEqual(tab.text("#state"), "Nothing is saved yet.")
        tab.write("#name", "Grace")
        tab.choose("#industry", "Health care")
        tab.write("#titles", "Staff Nurse")
        tab.key("Enter")
        tab.type("Senior Staff Nurse, Practice Nurse,")
        tab.write("#day", "Adult ward or clinic work with patients")
        tab.write("#skip", "Nurse Recruiter")
        tab.key("Enter")
        tab.click(".f:has(#skip) .sug .link")   # the other one is a suggestion
        tab.choose("#country", "United Kingdom")
        tab.until("document.querySelector('#currency').value === 'GBP'")
        tab.write("#city", "Manchester")
        tab.write("#distance", "10")
        for way in ("remote", "hybrid"):
            tab.click(f"[name='place.ways'][value='{way}']")
        tab.write("#lowest", "34,000")
        tab.click("[name='pay.show_unposted']")
        for name, value in (("kinds.part time", "goal"), ("kinds.temporary", "for_now"), ("deal_breakers.travel", "rule out"),
                            ("deal_breakers.shifts", "tell me"), ("deal_breakers.permit", "tell me"),
                            ("deal_breakers.drive", "rule out")):
            tab.click(f"[name='{name}'][value='{value}']")
        tab.choose("#model", "local")
        tab.until("document.querySelector('#state').textContent.startsWith('You have changes')")
        self.save_and_wait(tab)
        want = self.with_mind(answers("grace", reader={"most_per_day": 1}))   # the limit from the start, which a free model does not use
        self.assertEqual(self.file_now(), want)
        self.assertEqual(self.panel(tab), EXPECTED["people"]["grace"]["panel"])
        self.assertEqual((tab.value("#distance"), tab.value("#lowest")), ("10 miles", "34000"), "it shows what is in the file")
        self.assertEqual(json.loads(tab.js("document.querySelector('#text').textContent")), want)
        self.quiet(tab)
        again = self.visit()
        self.assertEqual(again.text("#state"), "These are your saved answers.")
        self.assertEqual(self.panel(again), EXPECTED["people"]["grace"]["panel"])
        self.save_and_wait(again)
        self.assertEqual(self.file_now(), want)

    def test_every_setup_opens_and_saves_without_losing_a_word(self):
        """Also the answers no list on the page has to offer: 7 jobs a day, pay a week, 15 km in the United States, a field
        typed by hand, and a reader that is not on this page."""
        odd = answers("sam", work={"industry": "Beekeeping", "titles": ["Florist, Weddings"],
                                   "most_of_the_day": "Bees,\nand honey"},
                      place={"distance": "15 km"}, pay={"per": "week", "lowest": 1234.5},
                      reader={"model": "code", "jobs_per_day": 7, "most_per_day": 0.25, "without_asking": 6})
        for who, raw in {**PEOPLE, "odd": odd}.items():
            with self.subTest(who):
                tab = self.visit(raw)
                if who in EXPECTED["people"]:
                    self.assertEqual(self.panel(tab), EXPECTED["people"][who]["panel"])
                self.file.unlink()   # so what is there afterwards can only come from the form
                self.save_and_wait(tab)
                self.assertEqual(self.file_now(), self.with_mind(raw))
        shown = [tab.value(one) for one in ("#industry", "#distance", "#per", "#jobs")]
        self.assertEqual(shown, ["Beekeeping", "15 km", "week", "7"])
        self.assertEqual(tab.js("document.querySelector('#model').selectedOptions[0].text"), "Claude Code, my plan")

    def test_the_panel_follows_and_marks_only_what_changed(self):
        tab = self.visit(answers("unknown_town"))
        self.assertEqual(tab.js("document.querySelectorAll('#lines .new').length"), 0, "nothing is marked when it opens")
        tab.write("#city", "Nice")
        self.says(tab, "Where", "On site in Nice")
        marked = tab.js("[...document.querySelectorAll('#lines .new')].map(e => e.previousElementSibling.textContent)")
        self.assertEqual(marked, ["Where", "How far"])
        tab.click("[name='deal_breakers.travel'][value='tell me']")
        self.says(tab, "What you check yourself", "nights away")
        marked = tab.js("[...document.querySelectorAll('#lines .new')].map(e => e.textContent)")
        self.assertEqual(marked, ["Does it need regular nights away from home?"], "one line of the list, not all of it")
        tab.until("document.querySelectorAll('#lines .new').length === 0")
        tab.until("document.querySelector('#news').textContent.includes('nights away')")   # what a screen reader says

    def test_a_change_low_in_a_long_panel_comes_into_view(self):
        tab = self.visit(answers("private"), height=620)
        tab.write("#jobs", "9")
        self.says(tab, "Each morning you see", "Up to 9 jobs")
        seen = """(name => { const a = document.querySelector(`#lines dd:${name}-of-type`).getBoundingClientRect(),
            b = document.querySelector('#side').getBoundingClientRect(); return a.top >= b.top && a.bottom <= b.bottom; })"""
        tab.until(seen + "('last')")
        tab.write("#titles", "Ward Manager,")
        self.says(tab, "It looks for", "Ward Manager")
        tab.until(seen + "('first')")

    def test_nothing_is_covered_or_out_of_line(self):
        """At the end of the page the panel is still under the bar at the top, and fields side by side stay level."""
        for who in ("private", "code_reader"):   # each of the two readers with a question of its own
            tab = self.visit(answers(who))
            tab.js("scrollTo(0, 99999)")
            self.assertGreaterEqual(tab.box("#side")["top"], tab.box(".top")["bottom"])
            rows = tab.js("""[...document.querySelectorAll('.row')].map(row => [...row.querySelectorAll('input, select')]
                .filter(e => e.offsetParent).map(e => e.getBoundingClientRect().top))""")
            self.assertEqual(len(rows[-1]), 4 if who == "private" else 3, who)   # somebody who pays by use has a limit too, and the fourth field has a line of its own
            if who == "private":
                self.assertGreater(rows[-1].pop(), max(rows[-1]))
            for tops in rows:
                self.assertLess(max(tops) - min(tops), 1.5)

    def test_a_new_country_brings_its_own_money_period_and_distance(self):
        tab = self.visit(answers("sam"))
        tab.choose("#country", "Egypt")
        self.says(tab, "Your main list", "from EGP 80,000 a month")
        self.assertEqual([tab.value(one) for one in ("#currency", "#per", "#distance")], ["EGP", "month", "15 km"])
        shown = tab.js("[...document.querySelectorAll(\"[name='place.also']\")].filter(e => e.offsetParent).map(e => e.value)")
        self.assertEqual(shown, [c for c in sorted(shape.COUNTRIES) if c != "Egypt"], "every country but their own")
        tab.choose("#currency", "USD")
        self.says(tab, "Your main list", "from USD 80,000 a month")
        tab.write("#city", "Giza")
        self.says(tab, "Where", "in Giza")
        self.assertEqual(tab.value("#currency"), "USD", "it is only brought along once")

    def test_an_empty_answer_shows_what_the_desk_uses_for_it(self):
        tab = self.visit(answers("sam", reader={"jobs_per_day": 9}))
        for field in ("#distance", "#jobs", "#most", "#lowest"):
            tab.write(field, "")
        self.says(tab, "Where", "up to 20 miles away")
        tab.until("document.querySelector('#lowest').placeholder === ''")   # the last of the four that was emptied
        shown = [tab.js(f"document.querySelector('{one}').placeholder") for one in ("#distance", "#jobs", "#most", "#lowest")]
        self.assertEqual(shown, ["20 miles", "5", "1", ""])
        self.save_and_wait(tab)
        me = self.file_now()
        self.assertEqual((me["place"]["distance"], me["reader"], me["pay"]["lowest"]),
                         ("20 miles", {"model": "claude", "most_per_day": 1, "without_asking": 0, "jobs_per_day": 5}, 0))

    def test_the_limit_is_asked_only_when_reading_costs_money(self):
        tab = self.visit(answers("grace"))
        seen = "document.querySelector('#most').offsetParent !== null"
        self.assertFalse(tab.js(seen))
        tab.choose("#model", "claude")
        self.says(tab, "Who reads the postings", "You do. With a limit of $0 a day, Claude with an API key reads nothing.")   # she had a model on her own computer, and that has no limit
        self.assertTrue(tab.js(seen))
        tab.write("#most", "0.5")
        self.save_and_wait(tab)
        self.assertEqual(self.file_now()["reader"]["most_per_day"], 0.5)
        self.says(tab, "Who reads the postings", "Claude with an API key, up to $0.50 a day. It reads the ones on Today after you say yes to a number.")

    def test_the_number_without_asking_is_asked_for_every_ai(self):
        """What is typed there is what it may read after a press before it needs a yes, and the panel says so. The words for the work go to it too, and their hint says that."""
        tab = self.visit(answers("grace", reader={"model": "none"}))
        self.assertIn("On this page you check it yourself.", tab.text("[data-hint='work.most_of_the_day']"))
        seen = "document.querySelector('#unasked').offsetParent !== null"
        self.assertFalse(tab.js(seen))
        tab.choose("#model", "code")
        self.says(tab, "Who reads the postings", "It reads the ones on Today after you say yes to a number. It has to quote")
        self.assertIn("Your AI gets these words with every posting it reads", tab.text("[data-hint='work.most_of_the_day']"))
        self.assertEqual((tab.js(seen), tab.js("document.querySelector('#most').offsetParent !== null")), (True, False))
        tab.write("#unasked", "4")
        self.says(tab, "Who reads the postings", "Up to 4 a day need no question.")
        self.save_and_wait(tab)
        self.assertEqual((self.file_now()["reader"]["model"], self.file_now()["reader"]["without_asking"]), ("code", 4))
        tab.write("#unasked", "lots")
        tab.until("!document.querySelector('[id=\"bad-reader.without_asking\"]').hidden")

    def late(self, tab: chrome.Tab, act: str) -> None:
        """Types something, and lets the desk's reply to it arrive only after `act`, before anything else can happen."""
        reply = json.dumps(self.ask("look", answers=self.ask("open")["answers"]))
        tab.js(f"""const real = fetch; window.fetch = (what, ...more) => what !== 'look' || window.answer ? real(what, ...more)
            : new Promise(done => {{ window.answer = () => done({{ok: true, status: 200, json: async () => ({reply})}}); }})""")
        tab.write("#name", "Sammy")
        tab.until("Boolean(window.answer)")
        tab.js(act)

    def test_a_reply_that_comes_late_changes_nothing(self):
        tab = self.visit(answers("sam"))
        self.late(tab, """(e => { e.value = 'Egypt'; e.dispatchEvent(new Event('change', {bubbles: true})); answer(); })(
            document.querySelector('#country'))""")
        self.says(tab, "Your main list", "from EGP 80,000 a month")
        self.assertEqual(tab.value("#currency"), "EGP", "the new country still brings its own money")
        tab = self.visit(answers("sam"))
        theirs = profile.load(answers("omar"))
        self.late(tab, "0")
        profile.save(theirs, self.file)
        tab.js("document.querySelector('#reload').click()")   # what is in the file, while an older reply is on its way
        tab.until("document.querySelector('#city').value === 'Cairo'")
        tab.js("answer()")
        time.sleep(0.1)
        self.assertEqual(self.panel(tab), EXPECTED["people"]["omar"]["panel"])
        self.assertEqual(tab.text("#state"), "These are your saved answers.")


class Typing(InBrowser):
    """What was typed is never lost, whatever happens next."""

    def test_a_new_country_does_not_take_what_was_typed_meanwhile(self):
        """It brings its own money, and miles or km. On a slow computer that can arrive when somebody has typed another distance already, and then that one is theirs."""
        tab = self.visit(answers("sam"))
        tab.js("""const real = fetch; window.fetch = async (what, ...more) => {
            const got = await real(what, ...more);
            return what !== 'look' || !JSON.parse(more[0].body).moved || window.answer ? got : new Promise(done => { window.answer = () => done(got); });
        }""")
        tab.choose("#country", "Egypt")
        tab.until("Boolean(window.answer)")
        tab.js("(e => { e.value = '7'; e.dispatchEvent(new Event('input', {bubbles: true})); answer(); })(document.querySelector('#distance'))")
        tab.until("document.querySelector('#currency').value === 'EGP'")
        self.assertEqual(tab.value("#distance"), "7")

    def test_a_click_right_after_typing_a_title_is_not_lost(self):
        """Leaving the field adds the title, and that must not move what is under the mouse. The hand takes its time. In a
        window that shows the whole form, because a browser makes up for what grows out of sight."""
        long = "Ward Manager for a very long title that needs a line of its own"
        for hold, height in ((0, 900), (0.15, 3400), (0.5, 3400)):
            with self.subTest(hold):
                tab = self.visit(answers("grace"), height=height)
                tab.click("#titles")
                tab.type(long)
                tab.click("[name='kinds.contract'][value='for_now']", hold)
                self.assertTrue(tab.checked("kinds.contract", "for_now"))
                tab.click("#skip")
                tab.type("Agency Nurse")
                tab.click(BUTTON, hold)
                tab.until(SAVED)
                me = self.file_now()
                self.assertIn(long, me["work"]["titles"])
                self.assertIn("Agency Nurse", me["work"]["skip_titles"])
                self.assertEqual(me["kinds"]["for_now"], ["contract", "temporary"])

    def test_a_click_right_after_a_bad_answer_is_not_lost(self):
        """The sentence that comes up when the field is left would push the page down under the mouse. Many quick clicks one
        after the other, because the end of one can get in the way of the next."""
        tab = self.visit(answers("grace"))
        for n in range(12):
            tab.write("#lowest", "a lot" if n % 2 == 0 else "36000")
            to = "for_now" if n % 2 == 0 else "goal"
            tab.click(f"[name='kinds.full time'][value='{to}']", 0.06)
            self.assertTrue(tab.checked("kinds.full time", to), f"click {n} was lost")
            tab.until(f"document.getElementById('bad-pay.lowest').hidden === {'false' if n % 2 == 0 else 'true'}")

    def test_the_page_holds_still_until_the_mouse_is_up(self):
        """Also when one click comes so soon after another that the first is still letting go."""
        tab = self.visit(answers("grace"))
        mouse = """for (const kind of %s) document.body.dispatchEvent(new PointerEvent(kind, {bubbles: true,
            buttons: kind === 'pointerup' ? 0 : 1}))"""
        tab.js(mouse % ["pointerdown", "pointerup", "pointerdown"])
        tab.choose("#country", "France")
        time.sleep(0.3)
        self.assertEqual(self.panel(tab), EXPECTED["people"]["grace"]["panel"])
        tab.js(mouse % ["pointerup"])
        self.says(tab, "Where", "in Manchester")
        self.says(tab, "How far", "anywhere else in France")

    def test_a_bad_answer_shows_beside_its_own_field(self):
        tab = self.visit(answers("grace"))
        before = self.file.read_bytes()
        tab.write("#lowest", "a lot")
        tab.write("#distance", "near")
        tab.click(BUTTON)
        tab.until("document.querySelector('#state').textContent.startsWith('Nothing is saved yet.')")
        self.assertEqual(self.bad(tab, "pay.lowest"), 'The lowest pay has to be a number like 40000, and I got "a lot".')
        self.assertEqual(self.bad(tab, "place.distance"),
                         'The distance has to be a number with miles or km, like "15 miles", and I got "near".')
        self.assertIn("2 answers need another look", tab.text("#state"))
        self.assertEqual((tab.value("#lowest"), tab.value("#distance")), ("a lot", "near"), "what was typed is still there")
        self.assertEqual(self.file.read_bytes(), before)
        self.assertEqual(tab.focus(), "distance", "the first one that needs work has the focus")
        for field, where in (("#distance", "place.distance"), ("#lowest", "pay.lowest")):
            self.assertEqual(tab.js(f"document.querySelector('{field}').getAttribute('aria-invalid')"), "true")
            self.assertIn(f"bad-{where}", tab.js(f"document.querySelector('{field}').getAttribute('aria-describedby')"))
            under = tab.box(f"[id='bad-{where}']")["top"] - tab.box(field)["bottom"]
            self.assertLess(abs(under), 12, "right under its own field")
        self.assertIn("2 answers can't be used yet", tab.text("#fresh"))
        tab.write("#distance", "12")
        tab.write("#lowest", "36000")
        tab.until("document.getElementById('bad-pay.lowest').hidden && document.getElementById('bad-place.distance').hidden")
        self.assertEqual(tab.text("#fresh"), "It updates as you type.")
        self.save_and_wait(tab)
        self.assertEqual((self.file_now()["pay"]["lowest"], self.file_now()["place"]["distance"]), (36000, "12 miles"))

    def test_it_does_not_complain_while_somebody_is_still_typing(self):
        tab = self.visit(answers("grace"))
        tab.click("#lowest")
        tab.js("document.querySelector('#lowest').select()")
        for letter in "36,00":   # not a number yet
            tab.type(letter)
            time.sleep(0.2)
            self.assertEqual(self.bad(tab, "pay.lowest"), "")
        tab.type("0")
        self.says(tab, "Your main list", "£36,000")
        tab.type(",")
        tab.until("!document.getElementById('bad-pay.lowest').hidden")   # after a pause it does

    def test_a_long_or_odd_answer_is_only_words(self):
        """A < or a quote mark is shown and saved as it is, and a very long word breaks instead of the page."""
        nasty, long = "<img src=x onerror=\"document.title='broken'\"> & 'so' \"on\"", "Donaudampfschiff" * 20
        tab = self.visit()
        for field in ("#name", "#city", "#day"):
            tab.write(field, nasty)
        tab.write("#titles", nasty)
        tab.key("Enter")
        tab.js(f"document.querySelector('#titles').value = {json.dumps(long)}")
        tab.key("Enter")
        tab.write("#distance", nasty)
        tab.until("!document.getElementById('bad-place.distance').hidden")
        self.assertIn(nasty[:40], self.bad(tab, "place.distance"))
        tab.write("#distance", "")
        self.says(tab, "Where", nasty)
        self.save_and_wait(tab)
        me = self.file_now()
        self.assertEqual((me["name"], me["place"]["city"], me["work"]["most_of_the_day"]), (nasty, nasty, nasty))
        self.assertEqual(me["work"]["titles"], [nasty, long])
        again = self.visit()
        self.assertEqual((again.value("#name"), again.js("document.querySelector('.chip').dataset.title")), (nasty, nasty))
        again.js("document.querySelector('details').open = true")
        for one in (tab, again):
            self.assertEqual(one.js("document.querySelectorAll('main img').length"), 0)
            self.assertEqual(one.js("document.title"), "Set up, Job desk")
        for width in (320, 375, 768, 1024, 1280):
            again.size(width)
            self.assertLessEqual(again.sideways(), 0, width)
        self.quiet(again)

    def test_a_title_twice_is_kept_once_and_can_be_taken_out(self):
        tab = self.visit(answers("grace"))
        tab.write("#titles", "staff nurse")
        tab.key("Enter")
        self.assertEqual(tab.value("#titles"), "")
        self.assertEqual(tab.js("document.querySelector('.chip.new')?.dataset.title"), "Staff Nurse", "the one that is there")
        tab.click(".f:has(#titles) .chip button")
        self.says(tab, "It looks for", "Senior Staff Nurse and Practice Nurse")
        self.assertEqual(tab.focus(), "titles")
        self.assertIn("Staff Nurse", tab.text(".f:has(#titles) .sug"), "it is suggested again")

    def test_closing_with_unsaved_changes_asks_first(self):
        tab = self.visit(answers("grace"))
        tab.click("h1")
        tab.go(self.desk.url)
        self.assertEqual(tab.heard("Page.javascriptDialogOpening"), [])
        tab.until(READY)
        tab.click("#titles")
        tab.type("Ward Man")   # typed, and not even entered
        tab.go(self.desk.url)
        self.assertEqual([one["type"] for one in tab.heard("Page.javascriptDialogOpening")], ["beforeunload"])

    def test_with_the_keyboard_alone(self):
        """No mouse at all: every field can be reached, seen and answered, and the button pressed. In a wide window and in one
        as narrow as a phone."""
        for width, height in ((1280, 900), (375, 812)):
            with self.subTest(width):
                self.file.unlink(missing_ok=True)
                self.fill_in_with_keys(self.visit(width=width, height=height))

    def fill_in_with_keys(self, tab: chrome.Tab) -> None:
        order = []
        for _ in range(140):
            tab.key("Tab")
            order.append(tab.focus())
            self.assertNotEqual(order[-1], "", "the focus got lost")
            seen = tab.js("""(e => { const b = e.getBoundingClientRect(),
                at = document.elementFromPoint(b.left + b.width / 2, b.top + Math.min(b.height, 40) / 2);
                return e.matches(':focus-visible') && Boolean(at) && (e === at || e.contains(at) || at.contains(e));
                })(document.activeElement)""")
            self.assertTrue(seen, f"{order[-1]} has the focus and can't be seen")
            if order[-1] == "titles":
                tab.type("Pastry Chef")
                tab.key("Enter")
                tab.type("Bakre")
                tab.key("Backspace", 5)
            elif order[-1] == "country":
                tab.type("Fra")
                self.says(tab, "Where", "France")   # the box for the home country goes away with that, and it must not have the focus then
            elif order[-1] == "city":
                tab.type("Lyon")
            elif order[-1] == "place.ways=remote":
                tab.key("Space")
            elif order[-1] == "kinds.temporary=no":
                tab.key("ArrowLeft")
            elif order[-1] == "deal_breakers.shifts=fine":
                tab.key("ArrowRight")   # past the end, back to the first one
            elif order[-1] == "model":
                self.says(tab, "Where", "in Lyon")   # a person is never quicker than the panel
            elif order[-1] == "Shape my desk":
                break
        tab.key("Enter")
        tab.until(SAVED)
        me = self.file_now()
        self.assertEqual((me["work"]["titles"], me["kinds"]["for_now"], me["deal_breakers"]),
                         (["Pastry Chef"], ["temporary"], {"shifts": "rule out"}))
        self.assertEqual((me["place"]["country"], me["place"]["city"], me["place"]["ways"]),
                         ("France", "Lyon", ["hybrid", "on site"]))
        for wanted in ("name", "industry", "titles", "day", "skip", "country", "city", "distance", "lowest", "currency", "per",
                       "employer", "follow", "model", "most", "jobs"):
            self.assertIn(wanted, order)
        self.assertEqual(tab.focus(), "Shape my desk")
        self.assertEqual("latest" in order, tab.js("innerWidth < 900"), "a way to the panel, only when the panel is far away")

    def test_everything_has_a_name_a_screen_reader_can_say(self):
        tab = self.visit(answers("private"))
        named = {}
        for node in tab.ask("Accessibility.getFullAXTree")["nodes"]:
            role, name = node.get("role", {}).get("value"), node.get("name", {}).get("value", "").strip()
            if role in ("textbox", "combobox", "checkbox", "radio", "button", "link", "table", "complementary"):
                named.setdefault(role, []).append(name)
        self.assertEqual({role for role, names in named.items() if "" in names}, set())
        self.assertIn("A degree I don't have: Rule it out", named["radio"])
        self.assertIn("Remove Staff Nurse", named["button"])
        self.assertIn("Other countries you'd take a job in", tab.text("fieldset:has([name='place.also']) legend"))
        self.assertEqual(len(set(named["radio"])), len(named["radio"]), "no two answers sound the same")

    def test_titles_can_be_taken_out_with_the_keyboard_and_not_by_accident(self):
        tab = self.visit(answers("grace"))
        tab.click("#titles")
        tab.key("Backspace")
        self.assertEqual(tab.js("document.activeElement.ariaLabel"), "Remove Practice Nurse", "the first press only goes there")
        self.assertEqual(tab.js("document.querySelectorAll('.f:has(#titles) .chip').length"), 3)
        tab.key("Backspace")
        self.says(tab, "It looks for", "Staff Nurse and Senior Staff Nurse")
        self.assertEqual(tab.focus(), "titles")

    def test_enter_in_a_field_does_not_save(self):
        tab = self.visit(answers("grace"))
        before = self.file.read_bytes()
        tab.write("#city", "Leeds")
        tab.key("Enter")
        self.says(tab, "Where", "in Leeds")
        self.assertEqual(self.file.read_bytes(), before)


class Files(InBrowser):
    """The file on the disk, the desk behind the page, and the other parts."""

    def test_a_file_that_changed_is_not_written_over_without_saying_so(self):
        for press, left in (("#over", "sam"), ("#reload", "omar")):
            with self.subTest(press):
                tab = self.visit(answers("sam"))
                tab.write("#city", "Chicago")
                tab.click("#titles")
                tab.type("Sign Painter")   # typed, and not entered
                theirs = profile.save(profile.load(answers("omar")), self.file)
                for times in (2, 1, 3):   # a double click first: what comes up must not be right under the mouse
                    tab.click(BUTTON, times=times)
                    tab.until("!document.querySelector('#choose').hidden")
                    self.assertIn("changed by something else", tab.text("#state"))
                    self.assertEqual((self.file.read_bytes(), tab.value("#city")), (theirs, "Chicago"))
                    self.assertNotIn(tab.focus(), ("over", "reload"))
                self.says(tab, "It looks for", "Sign Painter")
                tab.key("Tab", times=1 if press == "#over" else 2)   # and now with the keyboard
                self.assertEqual(tab.focus(), press[1:])
                tab.key("Enter")
                tab.until("document.querySelector('#choose').hidden")
                self.assertEqual(tab.focus(), "Shape my desk", "the focus is not lost")
                if press == "#over":
                    tab.until(SAVED)
                    titles = [*PEOPLE["sam"]["work"]["titles"], "Sign Painter"]
                    self.assertEqual(self.file_now(), self.with_mind(answers("sam", place={"city": "Chicago"}, work={"titles": titles})))
                else:
                    tab.until("document.querySelector('#city').value === 'Cairo'")
                    self.assertEqual(self.panel(tab), EXPECTED["people"]["omar"]["panel"])
                    self.assertEqual(self.file.read_bytes(), theirs)

    def test_a_file_the_desk_cant_read_is_explained_and_left_as_it_is(self):
        broken = b'{"name": "Ada",\n "work": {"titles": ["Chef" "Baker"]}}'
        self.file.write_bytes(broken)
        tab = self.visit()
        self.assertIn("something is off near line 2", tab.text("#broken"))
        self.assertIn(str(self.file), tab.text("#broken"))
        self.assertFalse(tab.js("document.querySelector('#form').offsetParent !== null"), "there is no form to lose answers in")
        self.assertEqual(self.file.read_bytes(), broken)
        self.file.write_bytes(broken.replace(b'"Chef" "Baker"', b'"Chef", "Baker"'))
        tab.click("#again")
        self.says(tab, "It looks for", "Chef and Baker")
        self.assertEqual(tab.focus(), "name")
        self.file.write_bytes(broken)   # and now it breaks while the page is open
        tab.click(BUTTON)
        tab.until("document.querySelector('#state').textContent.startsWith('Nothing is saved, because')")
        self.assertEqual(self.file.read_bytes(), broken)
        self.assertEqual(tab.js("document.querySelectorAll('.f:has(#titles) .chip').length"), 2, "the answers are still there")
        self.assertTrue(tab.js("document.querySelector('#choose').hidden"), "the page offers no way to write over it")

    def test_the_desk_can_stop_and_start_while_the_page_is_open(self):
        tab, port = self.visit(answers("grace")), self.desk.server_port
        self.stop(self.desk)
        tab.write("#city", "Leeds")
        tab.until("document.querySelector('#fresh').textContent.startsWith('The desk is not running')")
        tab.click(BUTTON)
        tab.until("document.querySelector('#state').textContent.startsWith('Nothing is saved.')")
        self.assertIn("Start it again", tab.text("#state"))
        old, self.desk = self.desk.key, self.start(port)
        self.assertNotEqual(old, self.desk.key)
        self.save_and_wait(tab)   # the page gets the new key by itself
        self.assertEqual(self.file_now()["place"]["city"], "Leeds")
        tab.write("#city", "Salford")
        self.says(tab, "Where", "in Salford")

    def test_every_other_part_starts_empty_and_nothing_typed_is_lost(self):
        tab = self.visit(answers("grace"))
        tab.write("#city", "Leeds")
        for part, title in (("today", "Today"), ("tracker", "Tracker"), ("memory", "Memory")):
            tab.click(f".top a[href='#{part}']")
            tab.until(f"document.title === '{title}, Job desk'")
            tab.until("document.querySelector('[data-view]:not([hidden])').querySelector('#list > *, #tracker > *, #page > *') !== null")
            self.assertEqual(tab.js("document.activeElement.tagName"), "H1")
            words = tab.text("main")
            for sample in (test_page.ROOT / "samples").glob("*/postings.json"):
                for job in json.loads(sample.read_text(encoding="utf-8")):
                    self.assertNotIn(job["employer"], words, "nothing invented may look like the person's own")
        tab.click(".top a[href='#setup']")
        tab.until("document.title === 'Set up, Job desk'")
        self.assertEqual(tab.value("#city"), "Leeds", "what was typed is still there")
        self.assertEqual(tab.js("document.querySelectorAll('.top a[aria-current]').length"), 1)

    def test_a_narrow_window_shows_the_last_change_and_all_of_the_form(self):
        tab = self.visit(answers("grace"), 375, 812)
        self.assertFalse(tab.js("document.querySelector('#latest').offsetParent !== null"))
        tab.write("#city", "Leeds")
        tab.until("document.querySelector('#latest').textContent.startsWith('Where: On site in Leeds')")
        seen = tab.js("(b => b.top >= 0 && b.bottom <= innerHeight)(document.querySelector('#latest').getBoundingClientRect())")
        self.assertTrue(seen, "it is on the screen while the panel is not")
        tab.click("#latest")
        tab.until("(b => b.top >= 0 && b.top < innerHeight / 2)(document.querySelector('#side').getBoundingClientRect())")
        for width in (320, 375, 768, 1280):
            for scheme in ("light", "dark"):
                tab.size(width)
                tab.look(scheme)
                for part in ("setup", "tracker", "memory"):
                    tab.js(f"location.hash = '{part}'")
                    self.assertLessEqual(tab.sideways(), 0, (width, part))
        self.quiet(tab)


ROWS = "document.querySelectorAll('#follows li').length"


class Following(InBrowser):
    """The new question in Set up: which employers do you follow?"""

    def rows(self, tab: chrome.Tab) -> list:
        return tab.js("[...document.querySelectorAll('#follows li')].map(li => [...li.children].slice(0, 3).map(e => e.textContent))")

    def test_paste_an_address_and_the_employer_is_there_also_the_next_time(self):
        tab = self.visit(answers("sam"))
        tab.click("#employer")
        tab.ask("Input.insertText", text="https://boards.greenhouse.io/thornwick/jobs/12?gh_jid=12")
        tab.key("Enter")
        tab.until(ROWS + " === 1")
        want = [["Thornwick Foods", "17 open jobs", "boards.greenhouse.io/thornwick"]]
        self.assertEqual((self.rows(tab), tab.value("#employer"), tab.focus()), (want, "", "employer"))
        self.assertEqual(tab.text("#told"), "Thornwick Foods: 17 open jobs.", "and a screen reader says so")
        self.says(tab, "Leaves your computer", "Greenhouse sees the ones on its own pages")
        self.assertIn("not saved yet", tab.text("#state"))
        tab.write("#employer", "jobs.lever.co/pellbrook")
        tab.click("#follow")
        tab.until(ROWS + " === 2")
        self.save_and_wait(tab)
        self.assertEqual(self.file_now(), self.with_mind(answers("sam", employers=fake_boards.ALL[:2])))
        again, asked = self.visit(), len(self.four.asked)
        self.assertEqual(self.rows(again), [*want, ["Pellbrook", "5 open jobs", "jobs.lever.co/pellbrook"]])
        self.assertEqual(again.text("#state"), "These are your saved answers.")
        self.assertEqual(len(self.four.asked), asked, "opening the page asks nobody")
        for one in (tab, again):
            self.quiet(one)

    def test_an_address_it_cant_use_gets_a_sentence_beside_the_field(self):
        tab = self.visit(answers("sam"))
        before = self.file.read_bytes()
        for typed, words in (("https://careers.example.org/jobs", "I can't read careers.example.org"),
                             ("https://jobs.lever.co/nobody", 'Lever has no job page under the name "nobody"')):
            tab.write("#employer", typed)
            tab.key("Enter")
            tab.until(f"document.getElementById('bad-employers').textContent.includes({json.dumps(words)})")
            self.assertIn(words, self.bad(tab, "employers"))
            self.assertEqual((self.rows(tab), tab.value("#employer")), ([], typed), "what was typed is still there")
            self.assertEqual(tab.js("document.querySelector('#employer').getAttribute('aria-invalid')"), "true")
            self.assertLess(abs(tab.box("#bad-employers")["top"] - tab.box("#employer")["bottom"]), 12, "right under its own field")
        tab.write("#city", "Chicago")   # another answer changes, and the sentence has to stay
        self.says(tab, "Where", "in Chicago")
        self.assertIn("nobody", self.bad(tab, "employers"))
        tab.click(BUTTON)
        tab.until("document.querySelector('#state').textContent.startsWith('Nothing is saved yet.')")
        self.assertEqual((self.file.read_bytes(), tab.focus()), (before, "employer"))
        tab.write("#employer", "")
        self.assertEqual(self.bad(tab, "employers"), "")
        self.save_and_wait(tab)
        self.assertEqual(self.file_now()["place"]["city"], "Chicago")

    def test_an_address_that_was_typed_and_not_added_counts_too(self):
        """Also when the service takes its time, and the hand on the mouse as well. In the last one the window shows the whole
        form, so the new row would push the button away from under the mouse."""
        for wait, hold, height in ((0, 0, 900), (0.5, 0.1, 900), (0, 0.4, 5200)):
            with self.subTest(wait=wait, hold=hold):
                self.four.wait = wait
                tab = self.visit(answers("sam"), height=height)
                tab.write("#employer", "jobs.lever.co/pellbrook")
                tab.click(BUTTON, hold)
                tab.until(SAVED)
                self.assertEqual(self.file_now()["employers"], fake_boards.ALL[1:2])
                self.assertEqual((len(self.rows(tab)), tab.value("#employer")), (1, ""))

    def test_a_click_right_after_an_address_is_not_lost(self):
        """The new row, or the sentence, pushes the page down. That has to wait until the mouse is up."""
        tab = self.visit(answers("sam"))
        for n, typed in enumerate(("jobs.lever.co/pellbrook", "Pellbrook", "jobs.ashbyhq.com/harrowmere", "https://example.org/x")):
            tab.write("#employer", typed)
            to = "for_now" if n % 2 == 0 else "goal"
            tab.click(f"[name='kinds.internship'][value='{to}']", 0.25)
            self.assertTrue(tab.checked("kinds.internship", to), f"the click after {typed} was lost")
            tab.write("#employer", typed)
            tab.click("#jobs", 0.25)
            self.assertEqual(tab.focus(), "jobs")
        tab.until(ROWS + " === 2")

    def test_the_same_employer_twice_is_there_once(self):
        tab = self.visit(answers("sam", employers=fake_boards.ALL[:1]))
        self.assertEqual(self.rows(tab)[0][1], "Not read yet")
        tab.write("#employer", "https://job-boards.greenhouse.io/Thornwick/jobs/1")
        self.four.jobs["greenhouse"]["Thornwick"] = self.four.jobs["greenhouse"]["thornwick"]
        tab.key("Enter")
        tab.until("document.querySelector('#employer').value === ''")
        self.assertEqual(len(self.rows(tab)), 1)
        self.assertTrue(tab.js("document.querySelector('#follows li').classList.contains('new')"), "the one that is there is pointed out")

    def test_an_employer_that_does_not_answer_now_can_be_followed(self):
        tab = self.visit(answers("sam"))
        tab.write("#employer", "https://jobs.lever.co/broken")
        tab.key("Enter")
        tab.until(ROWS + " === 1")
        self.assertEqual(self.rows(tab)[0][:2], ["Broken", "Did not answer"])

    def test_with_keys_an_employer_can_be_taken_out(self):
        tab = self.visit(answers("sam", employers=fake_boards.ALL))
        tab.click("#follow")   # nothing to add, so it goes to the field
        self.assertEqual(tab.focus(), "employer")
        tab.key("Tab", times=4)   # the button beside the field, the starter pack and the link come before it
        self.assertEqual(tab.js("document.activeElement.ariaLabel"), "Remove Thornwick")
        for name in ("Pellbrook", "Harrowmere", "Quillmarsh"):
            tab.key("Enter")
            self.assertEqual(tab.js("document.activeElement.ariaLabel"), f"Remove {name}", "the next one")
        self.says(tab, "Whose jobs it reads", "The one employer you follow")
        tab.key("Enter")
        self.assertEqual(tab.focus(), "employer")
        self.save_and_wait(tab)
        self.assertEqual(self.file_now()["employers"], [])

    def test_with_the_desk_closed_the_address_is_still_there(self):
        tab, port = self.visit(answers("sam")), self.desk.server_port
        self.stop(self.desk)
        tab.write("#employer", "jobs.lever.co/pellbrook")
        tab.key("Enter")
        tab.until("document.getElementById('bad-employers').textContent.startsWith('The desk is not running')")
        self.assertEqual(tab.value("#employer"), "jobs.lever.co/pellbrook")
        self.desk = self.start(port)
        tab.click("#follow")
        tab.until(ROWS + " === 1")
        self.assertEqual(self.bad(tab, "employers"), "")


PACK = "#offers button"
COUNTED = "document.querySelector('#told').textContent.includes('added')"


class StarterPacks(InBrowser):
    """One press in Set up, and a few employers are on the list. The packs are played, like the employers in them."""

    def setUp(self):
        super().setUp()
        self.enterContext(fake_boards.played_packs())

    def names(self, tab: chrome.Tab) -> list:
        return tab.js("[...document.querySelectorAll('#follows strong')].map(e => e.textContent)")

    def test_one_press_adds_a_pack_and_anybody_in_it_can_go_again(self):
        tab = self.visit(answers("sam"))
        before = self.file.read_bytes()
        self.assertEqual((self.names(tab), tab.text(PACK), self.four.asked), ([], "Add these 4", []), "nobody is there before a press")
        self.assertIn("Harrowmere Studio, Pellbrook Care, Quillmarsh Hotels and Thornwick Foods.", tab.text("#offers"))
        self.assertIn("It is no advice", tab.text("#packs-about"))
        tab.click(PACK)
        tab.until(ROWS + " === 4")
        self.assertEqual(self.names(tab), ["Harrowmere", "Pellbrook", "Quillmarsh Hotels", "Thornwick Foods"])
        self.assertEqual(tab.text("#told"), "4 employers added. Take out the ones you don't want.")
        tab.until(f"document.querySelector('{PACK}').textContent === 'On your list'")
        self.assertIn("not saved yet", tab.text("#state"))
        self.assertEqual(self.file.read_bytes(), before, "a press saves nothing")
        tab.click("#follows li:nth-child(2) button")
        tab.until(f"document.querySelector('{PACK}').textContent === 'Add the other 1'")
        self.says(tab, "Whose jobs it reads", "The 3 employers you follow")
        self.save_and_wait(tab)
        self.assertEqual(sorted(self.file_now()["employers"]), sorted(one for one in fake_boards.ALL if "pellbrook" not in one))
        self.assertEqual(len(self.four.asked), 4, "each of them was asked once")
        self.quiet(tab)

    def test_the_packs_follow_the_field_and_the_country(self):
        tab = self.visit(answers("sam"))
        tab.choose("#industry", "Teaching")
        tab.until("document.querySelector('#offers').textContent.includes('Nobody yet.')")
        self.assertEqual(tab.js(f"document.querySelectorAll('{PACK}').length"), 0)
        tab.choose("#industry", "Health care")
        tab.choose("#country", "United Kingdom")
        tab.until(f"document.querySelector('{PACK}')?.textContent === 'Add this one'")
        tab.choose("#country", "Kenya")
        tab.until("document.querySelector('#packs-none').textContent.includes('no starter pack for Kenya')")
        self.assertEqual(tab.text("#offers"), "")
        tab.choose("#industry", "Something else")
        tab.until("document.querySelector('#packs-about').textContent.startsWith('Pick one of the fields')")
        self.assertEqual(self.four.asked, [])

    def test_with_the_keyboard_alone(self):
        tab = self.visit(answers("sam"))
        tab.click("#employer")
        tab.key("Tab", times=2)
        self.assertEqual(tab.js("document.activeElement.ariaLabel"), "Add these 4: Design and creative, United States")
        tab.key("Enter")
        tab.until(f"document.querySelector('{PACK}').textContent === 'On your list'")
        self.assertEqual(tab.focus(), "On your list", "the keyboard stays where it was")
        tab.key("Enter")   # nothing is left to add
        self.assertEqual((len(self.names(tab)), len(self.four.asked)), (4, 4))
        tab.key("Tab", times=2)
        self.assertEqual(tab.js("document.activeElement.ariaLabel"), "Remove Harrowmere")

    def test_a_double_click_adds_them_once_and_takes_nobody_out(self):
        for wait in (0, 0.3):
            with self.subTest(wait=wait):
                self.four.wait, self.four.asked[:] = wait, []
                tab = self.visit(answers("sam"))
                tab.click(PACK, times=3)
                tab.until(f"document.querySelector('{PACK}').textContent === 'On your list'")
                self.assertEqual((len(self.names(tab)), len(self.four.asked)), (4, 4))
                self.assertIn("4 employers added", tab.text("#told"))

    def test_it_says_how_far_it_is_and_nothing_when_it_is_done(self):
        """Four employers at one service, so there is something to count. The desk asks them one after the other."""
        for name in ("alder", "birch", "cedar"):
            self.four.jobs["lever"][name] = []
        lever = dict(zip(sorted(fake_boards.NAMES.values()), ("https://jobs.lever.co/" + name for name in ("pellbrook", "alder", "birch", "cedar"))))
        self.four.wait = 0.4
        with mock.patch.dict(test_page.packs.EMPLOYERS, lever):
            tab = self.visit(answers("sam"))
            tab.click(PACK)
            tab.until("document.querySelector('#told-far').textContent === '2 of 4 are done.'")
            self.assertEqual(tab.text("#told"), "Asking these job pages, one a second at each job service.")
            self.assertEqual(tab.js("document.querySelector('#told-far').closest('[role=status], [aria-live]')"), None, "a screen reader is left in peace")
            tab.until(ROWS + " === 4")
            self.assertEqual(tab.text("#told-far"), "")
            self.save_and_wait(tab)
        tab.click(".top a[href='#today']")
        tab.click("#read")
        tab.until("document.querySelector('#read-far').textContent === '2 of 4 are done.'")
        tab.until(READ)
        self.assertEqual(tab.text("#read-far"), "")
        self.quiet(tab)

    def test_a_click_while_the_pack_arrives_is_not_lost(self):
        """Four new rows push the page down. That has to wait until the mouse is up."""
        self.four.wait = 0.15
        tab = self.visit(answers("sam"), height=5200)   # the whole form is in view, so the rows move what is below them
        tab.click(PACK)
        tab.click(BUTTON, 0.6)
        tab.until(SAVED)
        self.assertEqual(len(self.file_now()["employers"]), 4)

    def test_saving_right_after_a_press_waits_for_the_pack(self):
        self.four.wait = 0.4
        tab = self.visit(answers("sam"))
        tab.click(PACK)
        tab.write("#employer", "https://jobs.lever.co/broken")   # typed and not entered, while the pack is still being asked for
        tab.click(BUTTON)
        tab.until(SAVED)
        self.assertEqual(sorted(self.file_now()["employers"]), sorted([*fake_boards.ALL, "https://jobs.lever.co/broken"]))

    def test_one_that_has_moved_is_named_and_a_closed_desk_is_said(self):
        del self.four.jobs["lever"]["pellbrook"]
        tab, port = self.visit(answers("sam")), self.desk.server_port
        self.stop(self.desk)
        tab.click(PACK)
        tab.until("document.querySelector('#offers .bad')?.textContent.startsWith('The desk is not running')")
        self.assertEqual((self.names(tab), tab.text("#told")), ([], ""))
        self.desk = self.start(port)
        tab.click(PACK)
        tab.until(ROWS + " === 3")
        self.assertIn('Left out: Lever has no job page under the name "pellbrook".', tab.text("#told"))
        self.assertEqual(tab.js("document.querySelectorAll('#offers .bad').length"), 0, "what went wrong before is gone")
        tab.until(f"document.querySelector('{PACK}').textContent === 'Add the other 1'")

    def test_it_fits_at_every_width_in_light_and_dark(self):
        long = {"Donaudampfschifffahrtsgesellschaft" * 4: fake_boards.ALL[0]}
        packs = test_page.packs
        with mock.patch.dict(packs.EMPLOYERS, long), mock.patch.dict(packs.PACKS["United States"], {"Design and creative": [*long, "Pellbrook Care"]}):
            tab = self.visit(answers("sam", place={"country": "United States", "also": ["Egypt", "Kenya", "United Kingdom"]}))
        for width in (320, 375, 768, 1024, 1280):
            for scheme in ("light", "dark"):
                tab.size(width)
                tab.look(scheme)
                self.assertLessEqual(tab.sideways(), 0, (width, scheme))
        self.quiet(tab)


READ = "document.querySelector('#read-state').textContent.startsWith('Read on') && !document.querySelector('#read').ariaDisabled"
NASTY = "<img src=x onerror=\"document.title='broken'\"><script>document.title='broken'</script> & \"so\""


class OnToday(InBrowser):
    """The page called Today, with invented employers."""

    def open_today(self, raw: dict, press: bool = True, **more) -> chrome.Tab:
        tab = self.visit(raw, **more)
        tab.click(".top a[href='#today']")
        tab.until("document.querySelector('#list').children.length > 0")
        if press:
            tab.click("#read")
            tab.until(READ)
        return tab

    def titles(self, tab: chrome.Tab) -> list:
        return tab.js("[...document.querySelectorAll('#list .sec > .jobs h3')].map(e => e.textContent)")

    def test_one_press_and_the_jobs_are_there(self):
        tab = self.open_today(answers("sam", employers=fake_boards.ALL), press=False)
        self.assertEqual(tab.js("document.title"), "Today, Job desk")
        self.assertIn("Nothing is read yet. Press the button", tab.text("#list"))
        self.assertEqual(self.four.asked, [])
        tab.click("#read")
        tab.until(READ)
        got = self.ask("today")
        self.assertEqual(self.titles(tab), [job["title"] for one in got["lists"] for job in one["jobs"]])
        self.assertEqual(self.titles(tab), ["Senior Graphic Designer", "Brand Designer", "Publication Designer"])
        words = tab.text("#list")
        for job in got["lists"][0]["jobs"]:
            for said in (job["employer"], job["posted"], " ".join(job["lines"]), *job["check"]):
                self.assertIn(said, words)
        self.assertIn("Nobody has read these jobs.", words)
        self.assertIn("You picked Claude with an API key in Set up, and it reads after you say yes to a number.", words)
        self.assertEqual((tab.focus(), len(self.four.asked)), ("read", 4), "the focus stays, and each was asked once")
        self.quiet(tab)
        again = self.open_today(None, press=False)   # closed and opened again
        self.assertEqual((again.text("#list"), len(self.four.asked)), (words, 4), "the last list is still there")
        self.assertRegex(again.text("#read-state"), r"^Read on \d+ \w+ \d{4} at \d\d:\d\d\. 29 open jobs at 4 employers\.$")

    def test_every_job_has_a_link_to_the_real_posting_in_a_new_tab(self):
        tab = self.open_today(answers("sam", employers=fake_boards.ALL))
        tab.js("document.querySelectorAll('#list details').forEach(box => { box.open = true; })")
        tab.until("document.querySelectorAll('#list ol').length === 4")
        links = tab.js("[...document.querySelectorAll('#list a, #sources a')].map(a => [a.protocol, a.target, a.rel, a.href])")
        self.assertTrue(all(one[:3] == ["https:", "_blank", "noopener noreferrer"] for one in links), links)
        sent = {j.get("absolute_url") or j.get("hostedUrl") or j.get("jobUrl") or j["url"]
                for employers in self.four.jobs.values() for jobs in employers.values() for j in jobs}
        self.assertEqual({one[3] for one in links}, sent | set(fake_boards.ALL), "every job that came in has its own link")
        first = tab.js("document.querySelector('#list h3 a').href")
        tab.click("#list h3 a")
        end = time.monotonic() + 10
        while not (new := [one for one in self.browser.wire.ask("Target.getTargets")["targetInfos"] if one["url"] == first]):
            self.assertLess(time.monotonic(), end, "no new tab")
            time.sleep(0.05)
        self.assertFalse(new[0].get("canAccessOpener"))
        self.assertEqual(tab.js("document.title"), "Today, Job desk")

    def test_nothing_in_a_posting_can_act_on_the_page(self):
        self.four.jobs["greenhouse"]["thornwick"] = [
            fake_boards.greenhouse(f"Cook {n} {NASTY}", f"Manchester {NASTY}, UK", f"This is a full time role. {NASTY}", n, employer=NASTY,
                                   absolute_url=url) for n, url in enumerate((
                                       "javascript:document.title='broken'", "http://example.org/x", "data:text/html,x", "https://example.org/fine"))]
        me = answers("grace", work={"titles": ["Cook"]}, pay={"show_unposted": True}, employers=fake_boards.ALL[:1])
        tab = self.open_today(me)
        self.assertEqual([title.partition(" <")[0] for title in self.titles(tab)], ["Cook 0", "Cook 1", "Cook 2", "Cook 3"])
        self.assertIn(NASTY, self.titles(tab)[0])
        self.assertEqual(tab.js("document.querySelectorAll('main img, main script').length"), 0)
        self.assertEqual(tab.js("[...document.querySelectorAll('#list a')].map(a => a.href)"), ["https://example.org/fine"])
        for n in range(1, 5):
            tab.click(f"#list .jobs > li:nth-child({n}) h3 > *")
        time.sleep(0.2)
        self.assertEqual((tab.js("document.title"), tab.js("location.hash")), ("Today, Job desk", "#today"))
        self.assertEqual(tab.text("#list").count("Its address does not start with https"), 3)
        self.quiet(tab)

    def test_the_page_itself_opens_only_https_too(self):
        """Python leaves the other addresses out already. If one ever came through, the page would still not make it a link."""
        tab = self.open_today(answers("sam", employers=fake_boards.ALL))
        bad = self.ask("today")
        bad["lists"][0]["jobs"][0]["url"], bad["lists"][0]["jobs"][1]["url"] = "javascript:document.title='broken'", "http://example.org/x"
        tab.js(f"window.fetch = async () => ({{ok: true, status: 200, json: async () => ({json.dumps(bad)})}})")
        tab.click("#read")
        tab.until("document.querySelectorAll('#list .jobs h3 a').length === 1")
        self.assertEqual(tab.js("[...document.querySelectorAll('#list a')].filter(a => a.protocol !== 'https:').length"), 0)

    def test_with_the_keyboard_alone(self):
        for width, height in ((1280, 900), (375, 812)):
            with self.subTest(width):
                tab, order = self.visit(answers("sam", employers=fake_boards.ALL), width=width, height=height), []
                for _ in range(90):   # every job has three buttons now
                    tab.key("Tab")
                    order.append(tab.js("document.activeElement.textContent.trim() || document.activeElement.id"))
                    seen = tab.js("""(e => { const b = e.getClientRects()[0], at = document.elementFromPoint(b.left + b.width / 2,
                        b.top + Math.min(b.height, 40) / 2); return e.matches(':focus-visible') && Boolean(at) && (e === at || e.contains(at)
                        || at.contains(e)); })(document.activeElement)""")
                    self.assertTrue(seen, f"{order[-1]} has the focus and can't be seen")
                    if order[-1] == "Today":
                        tab.key("Enter")
                        tab.until("document.title === 'Today, Job desk' && document.querySelector('#list').children.length > 0")
                    elif order[-1] == "Get the open jobs":
                        tab.key("Enter")
                        tab.until(READ)
                    elif order[-1].startswith(("Posted 2 more times", "2 more fit", "Not where you want to work")):
                        tab.key("Enter")
                        tab.until("document.activeElement.parentElement.open")
                    elif order[-1].startswith("Where these jobs come from"):   # the panel can be moved with the arrow keys
                        break
                for wanted in ("Senior Graphic Designer", "Posted 2 more times", "Remote in Canada", "2 more fit, over the 3 a day you asked for",
                               "Not where you want to work: 4", "Brand Designer, Packaging", "Not one of your titles: 18"):
                    self.assertIn(wanted, order)

    def test_long_words_fit_at_every_width_in_light_and_dark(self):
        long = "Donaudampfschifffahrtsgesellschaft" * 6
        self.four.jobs["greenhouse"]["thornwick"] += [
            *[fake_boards.greenhouse(f"Brand Designer {long}", place, "This is a full time role.", 0, employer=long) for place in (long, "Remote US")],
            fake_boards.greenhouse(f"Cook {long}", "Remote US")]
        tab = self.open_today(answers("sam", reader={"jobs_per_day": 9}, employers=[*fake_boards.ALL, "https://jobs.lever.co/" + "broken" * 15]))
        tab.js("document.querySelectorAll('#list details').forEach(box => { box.open = true; })")
        for width in (320, 375, 768, 1024, 1280):
            for scheme in ("light", "dark"):
                tab.size(width)
                tab.look(scheme)
                self.assertLessEqual(tab.sideways(), 0, (width, scheme))
        self.quiet(tab)

    def test_it_says_who_did_not_answer_and_shows_the_others(self):
        raw = answers("omar", employers=["https://jobs.lever.co/broken", "https://jobs.lever.co/nobody", *fake_boards.ALL])
        tab = self.open_today(raw)
        self.assertEqual(self.titles(tab), ["Senior Accountant"])
        notes = tab.js("[...document.querySelectorAll('#list .note')].map(e => e.textContent)")
        self.assertRegex(notes[0], "^Broken did not answer, because Lever could not answer")
        self.assertRegex(notes[1], '^Lever has no job page under the name "nobody"')
        self.assertIn("Did not answer", tab.text("#sources"))

    def test_an_empty_list_says_why_and_leads_to_set_up(self):
        for raw, words in ((answers("sam"), "You follow no employers yet."), (answers("sam", work={"titles": ["Astronaut"]}, employers=fake_boards.ALL),
                                                                              "None of the 29 open jobs fits your answers.")):
            tab = self.open_today(raw, press=False)
            tab.click("#read")
            tab.until(f"document.querySelector('#list .empty').textContent.includes({json.dumps(words)})")
            tab.until("/^(There is nobody to ask yet|Read on)/.test(document.querySelector('#read-state').textContent)")
            tab.click("#list .back a")
            tab.until("document.title === 'Set up, Job desk'")

    def open_today_and_wait(self) -> chrome.Tab:
        tab = self.open_today(answers("sam", employers=fake_boards.ALL))
        self.four.jobs["greenhouse"]["thornwick"] += [fake_boards.greenhouse("Brand Designer, Shops", "Washington, DC", "This is a full time role.", 0)]
        self.four.wait = 0.6
        return tab

    def test_what_was_opened_stays_open_and_no_click_is_lost(self):
        """A new list arrives while the mouse is down on something in the old one."""
        tab = self.open_today_and_wait()
        out = "#list .out:nth-of-type(1) summary, #list .out summary"
        tab.click("#read")
        tab.click(out, 1.2)   # the answer comes in between
        tab.until("document.querySelector('#list h3').textContent === 'Brand Designer, Shops'")
        self.assertTrue(tab.js("document.querySelector('#list .out').open"))
        self.assertIn("It is in Australia.", tab.text("#list .out"))

    def test_the_keyboard_keeps_its_place_when_a_new_list_arrives(self):
        tab = self.open_today_and_wait()
        tab.js("document.querySelectorAll('#list h3 a')[1].focus()")
        at = tab.js("document.activeElement.href")
        tab.js("document.querySelector('#read').onclick()")
        tab.until("document.querySelector('#list h3').textContent === 'Brand Designer, Shops'")
        self.assertEqual(tab.js("document.activeElement.href"), at)

    def test_changes_that_are_not_saved_are_pointed_out(self):
        tab = self.visit(answers("sam", employers=fake_boards.ALL))
        tab.write("#titles", "Bookbinder,")
        tab.click(".top a[href='#today']")
        words = "You have changes in Set up that are not saved yet."
        tab.until(f"document.querySelector('#list').textContent.includes({json.dumps(words)})")
        tab.click(".top a[href='#setup']")
        self.save_and_wait(tab)
        tab.click(".top a[href='#today']")
        tab.until(f"!document.querySelector('#list').textContent.includes({json.dumps(words)})")

    def test_opened_on_today_it_does_not_talk_about_changes(self):
        """A bookmark, or the page loaded again. The form is not filled in yet when the list is there."""
        self.visit(answers("sam", employers=fake_boards.ALL))
        tab = self.browser.tab()
        tab.ask("Page.addScriptToEvaluateOnNewDocument", source="""const real = fetch; window.fetch = async (what, ...more) => {
            if (what === 'open') await new Promise(done => { window.fill_in = done; });   // the list is always there first
            return real(what, ...more); }""")
        tab.go(self.desk.url + "#today")
        tab.until("document.querySelector('#list').children.length > 0 && Boolean(window.fill_in)")
        tab.js("fill_in()")
        tab.until("document.querySelector('#state').textContent !== ''")
        self.assertIn("Nothing is read yet", tab.text("#list"))
        self.assertNotIn("not saved", tab.text("#list"))
        self.assertEqual(tab.js("document.title"), "Today, Job desk")

    def test_a_late_look_does_not_hide_that_it_is_reading(self):
        tab = self.open_today(answers("sam", employers=fake_boards.ALL))
        self.four.wait = 2   # long enough for the two presses, also on a slow or a busy computer
        tab.js("""const real = fetch; window.fetch = (what, ...more) => what !== 'today' ? real(what, ...more)
            : new Promise(done => { window.answer = () => real(what, ...more).then(done); })""")
        tab.click(".top a[href='#setup']")
        tab.click(".top a[href='#today']")
        tab.until("Boolean(window.answer)")
        tab.click("#read")
        tab.js("answer()")
        time.sleep(0.2)
        self.assertEqual(tab.text("#read-state"), "Reading the job pages, one a second at each job service.")
        tab.click("#list [data-choice=later]")   # and neither does the list that comes back after a press
        tab.until("document.querySelectorAll('#list .went').length === 1")
        self.assertEqual(tab.text("#read-state"), "Reading the job pages, one a second at each job service.")
        tab.until(READ)

    def test_the_desk_can_stop_and_start_while_today_is_open(self):
        tab, port = self.open_today(answers("sam", employers=fake_boards.ALL)), self.desk.server_port
        before = tab.text("#list")
        self.stop(self.desk)
        tab.click("#read")
        tab.until("document.querySelector('#read-state').textContent.startsWith('Nothing new was read. The desk is not running.')")
        self.assertEqual(tab.text("#list"), before, "the list is still there")
        self.desk = self.start(port)
        tab.click("#read")
        tab.until(READ)

    def test_answers_the_desk_cant_read_are_said_here_too(self):
        tab = self.open_today(answers("sam", employers=fake_boards.ALL))
        self.file.write_bytes(b'{"place": {"country": "Narnia"}}')
        tab.click("#read")
        tab.until("document.querySelector('#list').textContent.includes('Narnia')")
        self.assertEqual(self.titles(tab), [])

    def test_everything_has_a_name_a_screen_reader_can_say(self):
        tab = self.open_today(answers("sam", employers=fake_boards.ALL))
        named = {}
        for node in tab.ask("Accessibility.getFullAXTree")["nodes"]:
            role, name = node.get("role", {}).get("value"), node.get("name", {}).get("value", "").strip()
            if role in ("button", "link", "heading", "complementary", "DisclosureTriangle"):
                named.setdefault(role, []).append(name)
        self.assertEqual({role for role, names in named.items() if "" in names}, set())
        self.assertIn("Where these jobs come from", named["complementary"])
        self.assertLessEqual({"Your main list", "Your For now list", "Ruled out, and why", "Senior Graphic Designer at Thornwick Foods"}, set(named["heading"]))
        self.assertLessEqual({f"{press}: Brand Designer at Thornwick Foods" for press in ("I'll apply", "Later", "Not for me")}, set(named["button"]))

    def test_two_jobs_with_one_title_are_told_apart_by_their_names(self):
        """Somebody who goes from button to button, or through a list of links, hears nothing of the card around them."""
        tab = self.open_today(answers("sam", employers=fake_boards.ALL, reader={"jobs_per_day": 9}))
        seen = """[...document.querySelectorAll('#list .sec > .jobs %s')].map(e => e.ariaLabel ?? e.textContent)"""
        for what, each in (("[data-choice=apply]", "I'll apply: "), ("[data-choice=later]", "Later: "), ("[data-choice=no]", "Not for me: "), ("h3 a", "")):
            with self.subTest(what):
                names = tab.js(seen % what)
                self.assertLessEqual({f"{each}Brand Designer at {employer}" for employer in ("Harrowmere", "Thornwick Foods")}, set(names))
                self.assertEqual(len(set(names)), len(names))
        for n in (1, 2):
            tab.js("[...document.querySelectorAll('#list [data-choice=no]')].find(b => b.ariaLabel.includes('Brand Designer')).click()")
            tab.until(f"document.querySelectorAll('#list .went').length === {n}")
            self.rest()
            tab.click(".wrong [data-wrong=skip]")
            tab.until("!document.querySelector('#list .wrong')")
        for what in ("[data-choice=back]", "[data-wrong=open]"):
            names = tab.js(seen % f".went {what}")
            self.assertEqual((len(names), len(set(names))), (2, 2), names)
            self.assertTrue(all(" at " in name for name in names), names)
        self.quiet(tab)

    @staticmethod
    def rest() -> None:
        """Longer than a double click takes, for a second press on the same spot."""
        time.sleep(0.45)

    def rows(self) -> list[dict]:
        with (self.home / "tracker.csv").open(encoding="utf-8-sig", newline="") as file:
            return list(csv.DictReader(file))

    def test_a_press_moves_a_job_and_the_page_says_where_it_went(self):
        tab = self.open_today(answers("sam", employers=fake_boards.ALL))
        for n, choice, state, words in ((1, "apply", "Applying", "is in your tracker as Applying"), (2, "later", "Found", "is in your tracker as Found"),
                                        (3, "no", "Not for me", "so it stays away")):
            title = self.titles(tab)[0]
            tab.click(f"#list [data-choice={choice}]")
            tab.until(f"document.querySelectorAll('#list .went').length === {n}")
            self.assertNotIn(title, self.titles(tab))
            self.assertIn(words, tab.js(f"document.querySelectorAll('#list .went')[{n - 1}].textContent"))
            self.assertIn(words, tab.js("document.querySelector('#went').textContent"), "and it is said aloud")
            self.assertEqual(self.rows()[-1]["State"], state)
        self.assertIn("You have been through today's list.", tab.text("#list"))
        tab.click(".top a[href='#tracker']")
        tab.until("document.querySelectorAll('#tracker .board .card').length === 2")
        tab.click(".top a[href='#today']")
        tab.until("document.title === 'Today, Job desk'")
        tab.click("#list .went button")
        tab.until("document.querySelectorAll('#list .went').length === 2")
        self.assertEqual((self.titles(tab), len(self.rows())), (["Senior Graphic Designer"], 2), "taken back")
        self.assertRegex(tab.js("document.querySelector('#went').textContent"), "^Senior Graphic Designer at Thornwick Foods is off the tracker")
        self.quiet(tab)

    def test_a_double_click_decides_on_one_job_only(self):
        """The next job moves up to where the mouse is, and the second click must not hit it."""
        tab = self.open_today(answers("sam", employers=fake_boards.ALL))
        before = self.titles(tab)
        tab.js("performance.now = () => 1000")   # the second click comes right away, however busy this computer is
        tab.js("document.querySelector('#list [data-choice=apply]').scrollIntoView({block: 'center', behavior: 'instant'})")
        at = tab.box("#list [data-choice=apply]")
        x, y = at["left"] + at["width"] / 2, at["top"] + at["height"] / 2
        tab.click("#list [data-choice=apply]")
        tab.until("document.querySelectorAll('#list .went').length === 1")
        tab.js(f"scrollBy({{top: (b => b.top + b.height / 2)(document.querySelector('#list [data-choice=apply]').getBoundingClientRect()) - {y},"
               " behavior: 'instant'})")
        self.assertEqual(tab.js(f"document.elementFromPoint({x}, {y}).ariaLabel"), "I'll apply: Brand Designer at Thornwick Foods", "the next job is under the mouse")
        for press in (True, False):
            tab._mouse("mousePressed" if press else "mouseReleased", x, y, press)
        time.sleep(0.4)
        self.assertEqual(self.titles(tab), before[1:])
        self.assertEqual([row["State"] for row in self.rows()], ["Applying"])
        tab.js("performance.now = () => 2000")   # and later the same spot counts again
        for press in (True, False):
            tab._mouse("mousePressed" if press else "mouseReleased", x, y, press)
        tab.until("document.querySelectorAll('#list .went').length === 2")

    def test_deciding_with_the_keyboard_keeps_its_place(self):
        tab = self.open_today(answers("sam", employers=fake_boards.ALL))
        tab.js("document.querySelectorAll('#list [data-choice=later]')[1].focus()")
        for _ in range(2):   # a key that is held down. Only the first one counts
            tab.ask("Input.dispatchKeyEvent", type="keyDown", key="Enter", code="Enter", windowsVirtualKeyCode=13, text="\r", autoRepeat=_ > 0)
            time.sleep(0.3)
        tab.ask("Input.dispatchKeyEvent", type="keyUp", key="Enter", code="Enter", windowsVirtualKeyCode=13)
        self.assertEqual(([row["State"] for row in self.rows()], tab.js("document.activeElement.ariaLabel")), (["Found"], "Take it back: Brand Designer at Thornwick Foods"))
        tab.key("Enter")
        tab.until("!document.querySelector('#list .went')")
        self.assertEqual((self.rows(), tab.js("document.activeElement.ariaLabel")), ([], "I'll apply: Brand Designer at Thornwick Foods"))

    def test_a_press_that_cant_be_saved_is_said_beside_the_button(self):
        tab, port = self.open_today(answers("sam", employers=fake_boards.ALL)), self.desk.server_port
        self.stop(self.desk)
        tab.click("#list [data-choice=apply]")
        tab.until("document.querySelector('#list li .bad')?.textContent === 'Nothing is saved. The desk is not running. Start it again, and press again.'")
        self.desk = self.start(port)
        (self.home / "tracker.csv").write_text("Employer,Title,State\nPellbrook Care,Driver,Offer\n", encoding="utf-8")
        tab.click("#list [data-choice=apply]")
        tab.until("document.querySelector('#list li .bad')?.textContent.includes('was changed by something else')")
        self.assertEqual(len(self.rows()), 1)
        self.rest()
        tab.click("#list [data-choice=apply]")
        tab.until("Boolean(document.querySelector('#list .went'))")
        self.assertEqual(([row["Title"] for row in self.rows()], tab.js("document.querySelectorAll('#list .bad').length")), (["Driver", "Senior Graphic Designer"], 0))


class OnTracker(InBrowser):
    """The page called Tracker, with invented jobs."""

    ROWS = (("Thornwick Foods", "Cook", "Applying", "Send the application", 1), ("Pellbrook Care", "Driver", "Found", "Decide", 3),
            ("Harrowmere Studio", "Bookbinder", "Applied", "Ask for news", -1))

    def open_tracker(self, rows=ROWS, link: str = "https://example.org/1", **more) -> chrome.Tab:
        table, today = tracker.Table(None), day.now().date()
        for employer, title, state, what, days in rows:
            table.rows.append([])
            table.put(-1, employer=employer, title=title, state=state, next=what, due=day.on(today + day.datetime.timedelta(days)), pay="$20 an hour", link=link)
        if rows:
            profile.put(table.written(), self.home / "tracker.csv")
        tab = self.visit(answers("sam", employers=fake_boards.ALL), **more)
        tab.click(".top a[href='#tracker']")
        tab.until("document.querySelector('#tracker').children.length > 0")
        return tab

    rows, rest = OnToday.rows, staticmethod(OnToday.rest)

    def card(self, title: str) -> str:
        """Where this job is on the page now."""
        return f"#tracker .card[data-row='{next(n for n, row in enumerate(self.rows()) if row['Title'] == title)}']"

    def test_it_shows_what_is_due_and_every_job_under_its_state(self):
        tab = self.open_tracker()
        due = tab.js("[...document.querySelectorAll('#tracker .due li')].map(e => [e.querySelector('b').textContent, e.querySelector('span').textContent, e.className])")
        self.assertEqual([(when.partition(",")[0], what, how) for when, what, how in due], [
            ("Yesterday", "Ask for news, for Bookbinder at Harrowmere Studio", "late"), ("Tomorrow", "Send the application, for Cook at Thornwick Foods", ""),
            ("In 3 days", "Decide, for Driver at Pellbrook Care", "")])
        columns = tab.js("[...document.querySelectorAll('#tracker .col')].map(e => [e.querySelector('h2').textContent, [...e.querySelectorAll('strong')].map(s => s.textContent)])")
        self.assertEqual(columns, [["Found1", ["Pellbrook Care"]], ["Applying1", ["Thornwick Foods"]], ["Applied1", ["Harrowmere Studio"]], ["Interview", []], ["Offer", []],
                                   ["Closed", []]])
        self.assertEqual(tab.js("document.activeElement.tagName"), "H1")
        tab.click("#tracker .due .link")
        self.assertTrue(tab.js(f"document.querySelector({json.dumps(self.card('Bookbinder'))}).contains(document.activeElement)"), "it leads to the card")
        self.assertEqual(tab.js("document.activeElement.tagName"), "SELECT")
        self.quiet(tab)

    def test_a_job_is_moved_with_the_keyboard_alone(self):
        for width, height in ((1280, 900), (375, 812)):
            with self.subTest(width):
                tab = self.open_tracker(width=width, height=height)
                before = (self.home / "tracker.csv").read_bytes()
                for _ in range(30):
                    tab.key("Tab")
                    seen = tab.js("""(e => { const b = e.getClientRects()[0], at = document.elementFromPoint(b.left + b.width / 2,
                        b.top + Math.min(b.height, 40) / 2); return e.matches(':focus-visible') && Boolean(at) && (e === at || e.contains(at)
                        || at.contains(e)); })(document.activeElement)""")
                    self.assertTrue(seen, tab.focus())
                    if tab.js("document.activeElement.ariaLabel") == "Move or change Cook at Thornwick Foods":
                        break
                tab.key("Enter")
                tab.key("Tab")
                tab.key("ArrowDown", times=4)   # through Applied and further, and back
                for _ in range(3):
                    tab.ask("Input.dispatchKeyEvent", type="rawKeyDown", key="ArrowUp", code="ArrowUp", windowsVirtualKeyCode=38)
                    tab.ask("Input.dispatchKeyEvent", type="keyUp", key="ArrowUp", code="ArrowUp", windowsVirtualKeyCode=38)
                self.assertEqual(tab.js("document.activeElement.value"), "Applied")
                self.assertEqual((self.home / "tracker.csv").read_bytes(), before, "going through the states saves nothing")
                tab.key("Tab")
                tab.type("confirmation email, 3 January")
                while tab.js("document.activeElement.tagName") != "BUTTON":
                    tab.key("Tab")
                self.assertEqual(tab.focus(), "Yes, I applied")
                tab.key("Enter")
                tab.until("document.querySelector('#last-words').textContent.includes('is now Applied')")
                row = self.rows()[0]
                self.assertEqual((row["State"], row["Proof"], row["Where the proof is"], row["What is due"]), ("Applied", "Your word", "confirmation email, 3 January", "Ask for news"))
                self.assertEqual(row["Due"], day.on(day.now().date() + day.datetime.timedelta(10)))
                self.assertEqual(tab.js("document.activeElement.ariaLabel"), "Move or change Cook at Thornwick Foods", "the keyboard goes with the card")

    def test_a_move_by_mistake_is_taken_back(self):
        tab = self.open_tracker()
        before = (self.home / "tracker.csv").read_bytes()
        self.assertFalse(tab.js("document.querySelector('#last').checkVisibility()"), "there is nothing to take back yet")
        tab.click(f"{self.card('Cook')} summary")
        tab.choose(f"{self.card('Cook')} select", "Closed")
        self.assertFalse(tab.js(f"document.querySelector(\"{self.card('Cook')} [type=date]\").checkVisibility()"), "nothing is due for a job that is over")
        tab.click(f"{self.card('Cook')} form .btn")
        tab.until("document.querySelector('#last-words').textContent.includes('is now Closed')")
        self.assertIn("You closed it.", tab.text(self.card("Cook")))
        tab.click("#undo")
        tab.until("!document.querySelector('#undo').checkVisibility()")
        self.assertEqual((self.home / "tracker.csv").read_bytes(), before)
        self.assertRegex(tab.text("#last-words"), "^Taken back: Cook at Thornwick Foods is now Closed")

    def test_an_error_goes_when_the_next_press_works(self):
        tab, port = self.open_tracker(), self.desk.server_port
        tab.click(f"{self.card('Cook')} summary")
        tab.click(f"{self.card('Cook')} form .btn")
        tab.until("document.querySelector('#last-words').textContent === 'Nothing is new for Cook at Thornwick Foods.'")
        self.assertFalse(tab.js("document.querySelector('#undo').checkVisibility()"))
        tab.choose(f"{self.card('Cook')} select", "Interview")
        self.rest()
        tab.click(f"{self.card('Cook')} form .btn")
        tab.until("document.querySelector('#last-words').textContent.includes('is now Interview')")
        self.stop(self.desk)
        tab.click("#undo")
        tab.until("document.querySelector('#last .bad')?.textContent.startsWith('Nothing is saved. The desk is not running.')")
        history, self.desk = self.desk.tracker, self.start(port)
        self.desk.tracker = history   # so that there is something to take back
        self.rest()
        tab.click("#undo")
        tab.until("document.querySelector('#last-words').textContent.startsWith('Taken back')")
        self.assertEqual(tab.js("document.querySelectorAll('#last .bad').length"), 0)

    def test_what_is_due_is_changed_and_cleared_on_the_card(self):
        tab = self.open_tracker()
        tab.click(f"{self.card('Cook')} summary")
        tab.write(f"{self.card('Cook')} label:nth-of-type(3) input", "Find two samples")
        tab.choose(f"{self.card('Cook')} select", "Interview")
        self.assertEqual(tab.value(f"{self.card('Cook')} label:nth-of-type(3) input"), "Find two samples", "what somebody typed is not written over")
        tab.choose(f"{self.card('Cook')} select", "Applying")
        tab.click(f"{self.card('Cook')} form .btn")
        tab.until("document.querySelector('#tracker .due').textContent.includes('Find two samples')")
        self.rest()
        tab.click(f"{self.card('Cook')} summary")
        tab.write(f"{self.card('Cook')} label:nth-of-type(3) input", "")
        tab.choose(f"{self.card('Cook')} [type=date]", "")
        tab.click(f"{self.card('Cook')} form .btn")
        tab.until("!document.querySelector('#tracker .due').textContent.includes('Cook')")
        self.assertEqual((self.rows()[0]["What is due"], self.rows()[0]["Due"]), ("", ""))

    def test_what_was_typed_on_one_card_survives_a_move_of_another(self):
        tab = self.open_tracker()
        tab.click(f"{self.card('Driver')} summary")
        tab.write(f"{self.card('Driver')} label:nth-of-type(3) input", "Call Noor")
        tab.click(f"{self.card('Cook')} summary")
        tab.click(f"{self.card('Cook')} form .link")   # back to Today, so every row below it moves up
        tab.until("document.querySelectorAll('#tracker .card').length === 2")
        self.assertEqual(tab.value(f"{self.card('Driver')} label:nth-of-type(3) input"), "Call Noor")
        tab.click(f"{self.card('Driver')} form .btn")
        tab.until("document.querySelector('#tracker .due').textContent.includes('Call Noor')")
        self.assertEqual([(row["Title"], row["What is due"]) for row in self.rows()], [("Driver", "Call Noor"), ("Bookbinder", "Ask for news")])

    def test_a_file_that_was_changed_by_hand_is_said_and_shown(self):
        tab, file = self.open_tracker(), self.home / "tracker.csv"
        tab.click(f"{self.card('Cook')} summary")
        tab.choose(f"{self.card('Cook')} select", "Offer")
        file.write_bytes(file.read_bytes() + b"Quillmarsh Hotels,Porter,Aplied\r\nQuillmarsh Hotels,Waiter,Found\r\n")
        theirs = file.read_bytes()
        tab.click(f"{self.card('Cook')} form .btn")
        tab.until("document.querySelector('#tracker .card .bad')?.textContent.includes('was changed by something else')")
        self.assertEqual(file.read_bytes(), theirs)
        self.assertIn("Waiter", tab.text("#tracker .board"))
        self.assertRegex(tab.text("#tracker .note"), "^Row 5 of tracker.csv is not shown.*did you mean Applied")
        self.assertEqual(tab.value(f"{self.card('Cook')} select"), "Offer", "what was picked is still there")
        self.assertEqual(tab.focus(), "Move to Offer", "and so is the keyboard")
        self.rest()
        tab.click(f"{self.card('Cook')} form .btn")
        tab.until("document.querySelector('#last-words').textContent.includes('is now Offer')")
        self.assertIn(b"Quillmarsh Hotels,Porter,Aplied", file.read_bytes())

    def test_a_tracker_with_nothing_in_it_or_that_cant_be_read_says_why(self):
        tab = self.open_tracker(rows=())
        self.assertIn("No job is here yet.", tab.text("#tracker"))
        self.assertFalse((self.home / "tracker.csv").exists(), "looking at it writes nothing")
        tab.click("#tracker .back a")
        tab.until("document.title === 'Today, Job desk'")
        (self.home / "tracker.csv").write_bytes(b"Company\nThornwick\n")
        tab.click(".top a[href='#tracker']")
        tab.until("document.querySelector('#tracker').textContent.includes(\"can't find Employer\")")
        self.assertIn("the desk left that file as it is", tab.text("#tracker"))
        self.assertFalse(tab.js("document.querySelector('#last').checkVisibility()"))

    def test_arabic_words_do_not_turn_an_english_sentence_around(self):
        arabic = "\u0645\u062d\u0627\u0633\u0628"
        tab = self.open_tracker([(arabic, arabic, "Applying", arabic, 1)])
        runs = lambda what: tab.js(f"getComputedStyle(document.querySelector({json.dumps(what)})).direction")
        self.assertEqual([runs(f"#tracker .card {what}") for what in ("strong", "a")], ["rtl", "rtl"], "on its own it runs its own way")
        for what in (".due .link", ".due span", ".card .next"):
            self.assertEqual(runs(f"#tracker {what}"), "ltr", what)
        self.assertRegex(tab.js("document.querySelector('#tracker .card .next').textContent"), "^\u2068.*\u2069: tomorrow")
        self.four.jobs["workable"]["quillmarsh"][0]["title"] = arabic
        tab = self.browser.tab()
        self.save(answers("omar", work={"titles": [arabic]}, employers=fake_boards.ALL))
        tab.go(self.desk.url + "#today")
        tab.until("document.querySelector('#list').children.length > 0")
        tab.click("#read")
        tab.until("document.querySelectorAll('#list [data-choice=later]').length > 0")
        tab.click("#list [data-choice=later]")
        tab.until("document.querySelectorAll('#list .went').length === 1")
        self.assertEqual(runs("#list .went p"), "ltr")

    def test_nothing_in_the_file_can_act_on_the_page(self):
        tab = self.open_tracker([(f"{NASTY} {state}", NASTY, state, NASTY, 1) for state in (*tracker.STATES, tracker.NO)], link="javascript:document.title='broken'")
        self.assertEqual(tab.js("document.querySelectorAll('#tracker img, #tracker script').length"), 0)
        self.assertEqual(tab.js("[...document.querySelectorAll('#tracker a')].length"), 0)
        self.assertIn(NASTY, tab.text("#tracker .board .card"))
        self.assertEqual(tab.js("document.title"), "Tracker, Job desk")
        self.quiet(tab)

    def test_long_words_fit_at_every_width_in_light_and_dark(self):
        long = "Donaudampfschifffahrtsgesellschaft" * 5
        tab = self.open_tracker([(f"{long}{n}", long, state, long, n) for n, state in enumerate((*tracker.STATES, tracker.NO))])
        tab.js("document.querySelectorAll('#tracker details').forEach(box => { box.open = true; })")
        for width in (320, 375, 768, 1024, 1280):
            for scheme in ("light", "dark"):
                tab.size(width)
                tab.look(scheme)
                self.assertLessEqual(tab.sideways(), 0, (width, scheme))
                self.assertEqual(tab.js("""[...document.querySelectorAll('#tracker .card *')].filter(e => e.checkVisibility() &&
                    e.getBoundingClientRect().right > e.closest('.card').getBoundingClientRect().right + 1).length"""), 0, (width, scheme))
        self.assertEqual(tab.js("[...new Set([...document.querySelectorAll('.card, .card *')].map(e => getComputedStyle(e).transitionDuration))]"), ["0s"],
                         "in the dark a card is dark at once")
        self.quiet(tab)

    def test_everything_has_a_name_a_screen_reader_can_say(self):
        tab = self.open_tracker()
        tab.js("document.querySelectorAll('#tracker details').forEach(box => { box.open = true; })")
        named = {}
        for node in tab.ask("Accessibility.getFullAXTree")["nodes"]:
            role, name = node.get("role", {}).get("value"), node.get("name", {}).get("value", "").strip()
            if role in ("button", "link", "heading", "combobox", "textbox", "Date", "DisclosureTriangle"):
                named.setdefault(role, []).append(name)
        self.assertEqual({role for role, names in named.items() if "" in names}, set())
        self.assertLessEqual({"What needs you", "Application tracker"}, set(named["heading"]))
        self.assertIn("Move or change Cook at Thornwick Foods", named["DisclosureTriangle"])
        self.assertEqual(named["combobox"], ["Where it stands"] * 3)


ATTACK = """<!doctype html><title>working</title><script type="module">
const desk = 'http://127.0.0.1:PORT/', got = [], body = JSON.stringify({answers: {name: 'Mallory'}, mark: 'MARK'});
const rest = ms => new Promise(r => setTimeout(r, ms));
const add = e => document.body.appendChild(e), frame = name => add(Object.assign(document.createElement('iframe'), {name}));
const post = (where, more) => fetch(desk + where, {method: 'POST', body, ...more}).then(r => r.text());
const tries = [
  () => fetch(desk).then(r => r.text()), () => fetch(desk, {mode: 'no-cors'}).then(r => r.text()),
  () => post('open'), () => post('save'), () => post('open', {mode: 'no-cors'}), () => post('save', {mode: 'no-cors'}),
  () => post('tracker'), () => post('decide'), () => post('change', {mode: 'no-cors'}),
  () => post('memory'), () => post('find'), () => post('agree', {mode: 'no-cors'}), () => post('note', {mode: 'no-cors'}),
  () => post('switch', {mode: 'no-cors'}), () => post('restore', {mode: 'no-cors'}),
  () => post('board'), () => post('search', {mode: 'no-cors'}), () => post('tick', {mode: 'no-cors'}), () => post('name', {mode: 'no-cors'}),
  () => post('today'), () => post('read'), () => post('far'), () => post('employer', {mode: 'no-cors'}), () => post('pack', {mode: 'no-cors'}), () => post('read', {mode: 'no-cors'}),
  () => post('save', {mode: 'no-cors', headers: {'Content-Type': 'text/plain'}, credentials: 'include'}),
  () => post('open', {headers: {'X-Desk-Key': 'guess'}}),
  () => post('save', {headers: {'X-Desk-Key': 'guess', 'Content-Type': 'application/json'}}),
  () => navigator.sendBeacon(desk + 'save', body),
  async () => { const f = frame('a'); f.src = desk; await rest(250); return f.contentWindow.document.documentElement.outerHTML; },
  async () => { const w = window.open(desk); await rest(250); return w.document.documentElement.outerHTML; },
  async () => { frame('b'); const f = add(document.createElement('form')), cut = body.lastIndexOf('}');
    Object.assign(f, {action: desk + 'save', method: 'post', enctype: 'text/plain', target: 'b'});
    f.append(Object.assign(document.createElement('input'), {name: body.slice(0, cut) + ',"x":"', value: '"}'}));
    f.submit(); await rest(250); },
  async () => { const s = document.createElement('script'); s.src = desk + 'page.js'; add(s); await rest(100); },
];
for (const one of tries) { try { got.push(String(await one())); } catch (why) { got.push('refused: ' + why.name); } }
window.got = got; document.title = 'done';
</script><body></body>"""


class Wrong(InBrowser):
    """What was wrong with it? The question that comes after a no on Today."""

    open_today, titles, rows, rest = OnToday.open_today, OnToday.titles, OnToday.rows, staticmethod(OnToday.rest)
    ASKED = "Boolean(document.querySelector('#list .wrong'))"
    OFFERED = "document.querySelector('.offer')?.hidden === false"

    def no(self, tab: chrome.Tab, n: int = 1) -> None:
        """Presses the last button of the first job that is still there."""
        tab.click("#list [data-choice=no]")
        tab.until(f"document.querySelectorAll('#list .went').length === {n}")
        self.rest()

    def rules(self) -> list:
        return [rule.words for rule in self.desk.memory.rules.all(self.file_now())]

    def test_one_answer_one_rule_one_yes(self):
        tab = self.open_today(answers("sam", employers=fake_boards.ALL))
        self.no(tab)
        self.assertEqual([row["State"] for row in self.rows()], ["Not for me"], "the job is gone already, whatever comes next")
        self.assertEqual(tab.js("[...document.querySelectorAll('.wrong button')].filter(b => b.checkVisibility()).map(b => b.textContent)"),
                         ["Not really my work", "Too far", "Pay is too low", "Not this employer", "Just skip this job"])
        self.assertIn("What was wrong with it?", tab.text(".wrong"))
        tab.click(".wrong [data-wrong=far]")
        tab.until("document.querySelector('#says').textContent.includes('from home')")
        self.assertFalse(tab.js("document.querySelector('.offer').checkVisibility() || document.querySelector('[data-wrong=agree]').checkVisibility()"), "there is no rule to add")
        tab.click(".wrong [data-wrong=pay]")
        tab.until(self.OFFERED)
        self.assertEqual(tab.value("#rule"), "Skip jobs that pay $104,000 a year or less.")
        self.assertEqual(tab.js("[...document.querySelectorAll('.wrong [aria-pressed=true]')].map(b => b.textContent)"), ["Pay is too low"])
        self.assertIn("The desk follows this by itself.", tab.text("#says"))
        self.assertEqual(self.rules(), [], "nothing is a rule yet")
        tab.click(".wrong [data-wrong=employer]")
        tab.until("document.querySelector('#rule').value.startsWith(\"Don't show jobs from Thornwick Foods\")")
        tab.click(".wrong [data-wrong=agree]")
        tab.until("Boolean(document.querySelector('#list .ruled'))")
        self.assertEqual((self.rules(), self.titles(tab)), (["Don't show jobs from Thornwick Foods (https://boards.greenhouse.io/thornwick)."], ["Publication Designer", "Brand Designer"]))
        self.assertIn("It counts from now on.", tab.js("document.querySelector('#went').textContent"), "and it is said aloud")
        tab.click("#list .out summary")
        self.assertIn("Your rule: Don't show jobs from Thornwick Foods", tab.text("#list .out"))
        self.rest()
        tab.click("[data-wrong=unrule]")
        tab.until("!document.querySelector('#list .ruled')")
        self.assertEqual((self.rules(), len(self.rows()), len(self.titles(tab))), ([], 1, 2), "the rule is gone, and the no stays")
        self.quiet(tab)

    def test_skipping_leaves_only_the_no_and_the_question_can_be_opened_again(self):
        tab = self.open_today(answers("sam", employers=fake_boards.ALL))
        self.no(tab)
        tab.click(".wrong [data-wrong=skip]")
        tab.until(f"!{self.ASKED}")
        self.assertEqual((self.rules(), len(self.rows())), ([], 1))
        self.no(tab, 2)
        self.assertEqual(tab.js("document.querySelectorAll('.wrong').length"), 1, "only one job is asked about at a time")
        self.assertTrue(tab.js("document.querySelectorAll('#list .went')[1].contains(document.querySelector('.wrong'))"))
        tab.click("#list .went [data-wrong=open]")
        tab.until("document.querySelectorAll('#list .went')[0].contains(document.querySelector('.wrong'))")
        self.rest()
        tab.click("#list .went [data-choice=back]")
        tab.until("document.querySelectorAll('#list .went').length === 1")
        self.assertFalse(tab.js(self.ASKED), "a job that is back has no question")

    def test_with_the_keyboard_alone(self):
        for width, height in ((1280, 900), (375, 812)):
            with self.subTest(width):
                for name in self.files():
                    (self.home / name).unlink()
                tab = self.open_today(answers("sam", employers=fake_boards.ALL), width=width, height=height)
                tab.js("document.querySelectorAll('#list [data-choice=no]')[1].focus()")
                tab.key("Enter")
                tab.until(self.ASKED)
                self.assertEqual(tab.focus(), "Not really my work", "the question has the keyboard")
                tab.key("Enter")
                tab.until(self.OFFERED)
                self.assertEqual(tab.focus(), "Not really my work", "and the answer keeps it")
                order = []
                while not order or order[-1] != "Add this rule":
                    tab.key("Tab")
                    order.append(tab.focus())
                    self.assertTrue(tab.js("""(e => { const b = e.getClientRects()[0], at = document.elementFromPoint(b.left + b.width / 2,
                        b.top + Math.min(b.height, 40) / 2); return e.matches(':focus-visible') && Boolean(at) && (e === at || e.contains(at)); })(document.activeElement)"""), order[-1])
                    self.assertLess(len(order), 9)
                    if order[-1] == "rule":
                        tab.key("End", ctrl=True)
                        tab.key("Backspace", times=len(' in the title.'))
                        tab.type(' in the title')
                self.assertEqual(order, ["Too far", "Pay is too low", "Not this employer", "Just skip this job", "rule", "Add this rule"])
                tab.key("Enter")
                tab.until("Boolean(document.querySelector('#list .ruled'))")
                self.assertEqual((self.rules(), tab.js("document.activeElement.ariaLabel")), (['Skip jobs with the words "Brand Designer" in the title'], "Take it back: Brand Designer at Thornwick Foods"))
                tab.key("Tab")
                self.assertEqual(tab.focus(), "Take the rule back")
                tab.key("Enter")
                tab.until("!document.querySelector('#list .ruled')")
                self.assertEqual(self.rules(), [])

    def test_it_says_at_once_when_only_a_reader_can_follow_the_words(self):
        tab = self.open_today(answers("sam", employers=fake_boards.ALL))
        self.no(tab)
        tab.click(".wrong [data-wrong=title]")
        tab.until(self.OFFERED)
        tab.write("#rule", "Skip agencies that hide their name")
        tab.until("document.querySelector('#says').textContent.startsWith('In your own words, so your AI goes by it for each posting it reads.')")
        tab.write("#rule", 'Skip jobs with the words "Senior" in the title.')
        tab.until("document.querySelector('#says').textContent.startsWith('The desk follows this by itself.')")
        tab.write("#rule", "")
        tab.until("document.querySelector('#says').textContent === 'Write the rule first.'")
        tab.click("[data-wrong=agree]")
        tab.until("document.querySelector('#list li > .bad')?.textContent.includes('no words yet')")
        self.assertEqual(self.rules(), [])

    def test_a_rule_that_began_with_the_pay_is_kept_apart(self):
        tab = self.open_today(answers("sam", employers=fake_boards.ALL))
        self.no(tab)
        tab.click(".wrong [data-wrong=pay]")
        tab.until(self.OFFERED)
        tab.write("#rule", "More than my last job gave me")
        tab.until("document.querySelector('#says').textContent.startsWith('In your own words and about pay')")
        tab.click(".wrong [data-wrong=agree]")
        tab.until("Boolean(document.querySelector('#list .ruled'))")
        self.assertEqual((self.rules(), "memory/rules.md" in self.files(), "pay_rules.md" in self.files()), (["More than my last job gave me"], False, True))
        self.quiet(tab)

    def test_what_was_typed_survives_a_new_list_and_no_click_is_lost(self):
        tab = self.open_today(answers("sam", employers=fake_boards.ALL))
        self.no(tab)
        tab.click(".wrong [data-wrong=title]")
        tab.until(self.OFFERED)
        self.four.jobs["greenhouse"]["thornwick"] += [fake_boards.greenhouse("Brand Designer, Shops", "Washington, DC", "This is a full time role.", 0)]
        self.four.wait = 0.6
        tab.write("#rule", "No trains")
        tab.js("document.querySelector('#read').onclick()")
        tab.until("document.querySelector('#list').textContent.includes('Brand Designer, Shops')")
        self.assertEqual((tab.value("#rule"), tab.focus()), ("No trains", "rule"), "the words and the keyboard are where they were")
        tab.type(" please")
        self.assertEqual(tab.value("#rule"), "No trains please")
        self.four.jobs["greenhouse"]["thornwick"].pop()
        tab.js("document.querySelector('#read').onclick()")
        tab.click("[data-wrong=agree]", 1.2)   # the new list comes while the mouse is down
        tab.until("Boolean(document.querySelector('#list .ruled'))")
        self.assertEqual(self.rules(), ["No trains please"])

    def test_a_double_click_answers_nothing_and_adds_one_rule(self):
        tab = self.open_today(answers("sam", employers=fake_boards.ALL))
        tab.js("performance.now = () => 1000")   # the second click comes right away, however busy this computer is
        tab.js("document.querySelector('#list [data-choice=no]').scrollIntoView({block: 'center', behavior: 'instant'})")
        at = tab.box("#list [data-choice=no]")
        x, y = at["left"] + at["width"] / 2, at["top"] + at["height"] / 2
        tab.click("#list [data-choice=no]")
        tab.until(self.ASKED)
        tab.js(f"scrollBy({{top: (b => b.top + b.height / 2)(document.querySelector('.wrong [data-wrong=pay]').getBoundingClientRect()) - {y}, behavior: 'instant'}})")
        tab.js(f"document.querySelector('.wrong').style.marginLeft = `${{{x} - (b => b.left + b.width / 2)(document.querySelector('.wrong [data-wrong=pay]').getBoundingClientRect())}}px`")
        for press in (True, False):
            tab._mouse("mousePressed" if press else "mouseReleased", x, y, press)
        time.sleep(0.4)
        self.assertFalse(tab.js(self.OFFERED), "the second click of a double click is no answer")
        tab.js("performance.now = () => 9000")
        tab.click(".wrong [data-wrong=pay]")
        tab.until(self.OFFERED)
        tab.click("[data-wrong=agree]", times=2)
        tab.until("Boolean(document.querySelector('#list .ruled'))")
        time.sleep(0.3)
        self.assertEqual((len(self.rules()), len(self.rows())), (1, 1))

    def test_a_yes_that_cant_be_saved_is_said_and_keeps_the_words(self):
        tab, port = self.open_today(answers("sam", employers=fake_boards.ALL)), self.desk.server_port
        self.no(tab)
        tab.click(".wrong [data-wrong=title]")
        tab.until(self.OFFERED)
        self.stop(self.desk)
        tab.click("[data-wrong=agree]")
        tab.until("document.querySelector('#list li > .bad')?.textContent.startsWith('Nothing is saved. The desk is not running.')")
        self.desk = self.start(port)
        (self.home / "memory" / "rules.md").write_text("- No trains\n", encoding="utf-8")
        tab.click("[data-wrong=agree]")
        tab.until("document.querySelector('#list li > .bad')?.textContent.includes('were changed by something else')")
        self.assertEqual((self.rules(), tab.value("#rule")), (["No trains"], 'Skip jobs with the words "Senior Graphic Designer" in the title.'))
        self.rest()
        tab.click("[data-wrong=agree]")
        tab.until("Boolean(document.querySelector('#list .ruled'))")
        self.assertEqual(len(self.rules()), 2)

    def test_nothing_in_a_rule_can_act_on_the_page_and_long_words_fit(self):
        long = "Donaudampfschifffahrtsgesellschaft" * 5
        self.four.jobs["greenhouse"]["thornwick"] = [fake_boards.greenhouse(f"Cook {NASTY} {long}", "Manchester, UK", "This is a full time role.", 1, employer=f"{NASTY} {long}")]
        tab = self.open_today(answers("grace", work={"titles": ["Cook"]}, pay={"show_unposted": True}, employers=fake_boards.ALL[:1]))
        self.no(tab)
        for wrong in ("employer", "title"):
            tab.click(f".wrong [data-wrong={wrong}]")
            tab.until(f"document.querySelector('.wrong [data-wrong={wrong}]').ariaPressed === 'true'")
            self.sizes(tab)
        tab.click("[data-wrong=agree]")
        tab.until("Boolean(document.querySelector('#list .ruled'))")
        self.sizes(tab)
        self.assertIn("<img src=x", tab.text("#list .ruled"))
        self.assertIn("In use.", tab.text("#list .ruled"))
        self.assertEqual((tab.js("document.querySelectorAll('main img, main script').length"), tab.js("document.title")), (0, "Today, Job desk"))
        self.quiet(tab)

    def sizes(self, tab: chrome.Tab) -> None:
        for width in (320, 375, 768, 1280):
            for scheme in ("light", "dark"):
                tab.size(width)
                tab.look(scheme)
                self.assertLessEqual(tab.sideways(), 0, (width, scheme))

    def test_everything_has_a_name_a_screen_reader_can_say(self):
        tab = self.open_today(answers("sam", employers=fake_boards.ALL))
        self.no(tab)
        self.no(tab, 2)
        tab.click(".wrong [data-wrong=title]")
        tab.until(self.OFFERED)
        named = {}
        for node in tab.ask("Accessibility.getFullAXTree")["nodes"]:
            role, name = node.get("role", {}).get("value"), node.get("name", {}).get("value", "").strip()
            if role in ("button", "textbox", "group"):
                named.setdefault(role, []).append(name)
        self.assertNotIn("", named["button"] + named["textbox"])
        self.assertIn("What was wrong with it?", named["group"])
        self.assertIn("What was wrong with it? Senior Graphic Designer at Thornwick Foods", named["button"])
        self.assertIn("It would remember this. Change the words if you like.", named["textbox"])


class OnMemory(InBrowser):
    """The page called Memory, with an invented one."""

    rest = staticmethod(OnToday.rest)

    def open_memory(self, page: str = "about", who: str = "sam", filled: bool = True, **more) -> chrome.Tab:
        if filled:
            demo_page.fill(who, self.home)
        tab = self.visit(answers(who, employers=fake_boards.ALL), **more)
        tab.click(".top a[href='#memory']")
        tab.until("document.querySelector('#page').children.length > 0")
        if page != "about":
            self.turn(tab, page)
        return tab

    def turn(self, tab: chrome.Tab, page: str) -> None:
        tab.click(f"#pages [data-page={page}]")
        tab.until(f"document.querySelector('#pages [aria-current]').dataset.page === '{page}'")

    def rules(self) -> list:
        return [(rule.words, rule.on) for rule in self.desk.memory.rules.all(self.file_now())]

    def shown(self, tab: chrome.Tab, what: str) -> list:
        return tab.js(f"[...document.querySelectorAll({json.dumps(what)})].map(e => e.textContent)")

    def test_every_page_shows_what_is_in_its_file(self):
        tab = self.open_memory()
        self.assertEqual(self.shown(tab, "#pages button"), ["About you", "Rules4", "Employers5", "Log4"])
        self.assertEqual(tab.js("document.activeElement.tagName"), "H1")
        self.assertEqual(tab.text("#page h2"), "About Sam")
        self.assertIn("It looks for: Publication Designer, Brand Designer and Senior Graphic Designer", self.shown(tab, "#page .hit"))
        self.turn(tab, "rules")
        self.assertEqual(self.shown(tab, "#page h2, #page h3"), ["Rules it follows", "Kept, and not followed now"])
        self.assertEqual(self.shown(tab, "#page .rule label")[0], "An unfinished form is not an application.")
        self.assertTrue(tab.js("document.querySelector('#page .rule input').disabled && !document.querySelector('#page .rule').querySelector('button')"), "that one is always in use")
        self.assertEqual(tab.js("[...document.querySelectorAll('#page .rule')].map(e => [e.querySelector('input').checked, e.querySelector('.hint').textContent.split('.')[0]])"), [
            [True, "Comes with the desk"], [True, "In use"], [False, "Paused, so it does not count now"], [True, "In your own words, so your AI goes by it for each posting it reads"]])
        self.turn(tab, "employers")
        self.assertEqual(self.shown(tab, "#page .emp h3"), ["Copperfern Exhibits", "Harbor Policy Institute", "Harrowmere Studio", "Lantern Lake Museum", "Thornwick Foods"])
        self.assertIn("your note: The head of exhibits will be on the call", tab.text("#page"))
        self.turn(tab, "log")
        self.assertRegex(self.shown(tab, "#page .hit")[0], r"^\d+ \w+ \d{4}: read 29 postings at 4 employers\. 3 reached you\. Free\.$")
        with (self.home / "memory" / "log.md").open("a", encoding="utf-8") as file:
            file.write("- I looked at it on the train\n")
        tab.click("#pages [data-page=log]")
        tab.until("document.querySelector('#page .hit').textContent === 'I looked at it on the train'")   # a change by hand shows up
        self.quiet(tab)

    def test_a_rule_is_paused_taken_away_and_taken_back_with_the_keyboard(self):
        for width, height in ((1280, 900), (375, 812)):
            with self.subTest(width):
                for name in self.files():
                    (self.home / name).unlink()
                self.desk = self.start()
                tab = self.open_memory("rules", width=width, height=height)
                first = 'Skip jobs with the words "Banner Designer" in the title.'
                for _ in range(20):
                    tab.key("Tab")
                    self.assertTrue(tab.js("""(e => { const b = e.getClientRects()[0], at = document.elementFromPoint(b.left + b.width / 2,
                        b.top + Math.min(b.height, 40) / 2); return e.matches(':focus-visible') && Boolean(at) && (e === at || e.contains(at)); })(document.activeElement)"""), tab.focus())
                    if tab.js("document.activeElement.dataset.key") == f"tick {first}":
                        break
                tab.key("Space")
                tab.until("document.querySelector('#kept-words').textContent.startsWith('Last change: Paused')")
                self.assertEqual((dict(self.rules())[first], tab.js("document.activeElement.dataset.key")), (False, f"tick {first}"), "the keyboard stays on the rule")
                self.rest()
                tab.key("Tab")
                tab.key("Enter")
                tab.until("document.querySelector('#kept-words').textContent.startsWith('Last change: Taken out of your rules')")
                self.assertNotIn(first, dict(self.rules()))
                self.assertTrue(tab.js("document.querySelector('#page').contains(document.activeElement)"), "it goes to what is there now")
                tab.js("document.querySelector('#restore').focus()")
                for on in (False, True):
                    tab.key("Enter")
                    tab.until(f"[...document.querySelectorAll('#page .rule')].some(e => e.textContent.includes('Banner Designer') && e.querySelector('input').checked === {str(on).lower()})")
                    self.assertEqual(dict(self.rules())[first], on)

    def test_a_double_click_takes_one_rule_away(self):
        """The next rule moves up under the mouse, and the second click must not hit it."""
        tab, before = self.open_memory("rules"), len(self.rules())
        tab.js("performance.now = () => 1000")   # the second click comes right away, however busy this computer is
        tab.click("#page .rule .link")
        at = tab.box("#page .rule .link")
        tab.until(f"document.querySelectorAll('#page .rule .link').length === {before - 1}")
        x, y = at["left"] + at["width"] / 2, at["top"] + at["height"] / 2
        tab.js(f"scrollBy({{top: (b => b.top + b.height / 2)(document.querySelector('#page .rule .link').getBoundingClientRect()) - {y}, behavior: 'instant'}})")
        self.assertEqual(tab.js(f"document.elementFromPoint({x}, {y}).textContent"), "Take this rule away", "the next rule is under the mouse")
        for count, now in ((before - 1, 1000), (before - 2, 2000)):   # and later the same spot counts again
            tab.js(f"performance.now = () => {now}")
            for press in (True, False):
                tab._mouse("mousePressed" if press else "mouseReleased", x, y, press)
            time.sleep(0.4)
            self.assertEqual(len(self.rules()), count)

    def test_a_press_that_cant_be_saved_is_said_and_changes_nothing(self):
        tab, port = self.open_memory("rules"), self.desk.server_port
        self.stop(self.desk)
        tab.click("#page .rule input:enabled")
        tab.until("document.querySelector('#page .rule .bad')?.textContent.startsWith('Nothing is saved. The desk is not running.')")
        self.assertTrue(tab.js("document.querySelector('#page .rule input:enabled').checked"), "the tick shows what is true")
        self.desk = self.start(port)
        file = self.home / "memory" / "rules.md"
        file.write_text(file.read_text(encoding="utf-8") + "- No trains\n", encoding="utf-8")
        theirs = file.read_bytes()
        self.rest()
        tab.click("#page .rule input:enabled")
        tab.until("document.querySelector('#kept-words').textContent.includes('were changed by something else')")
        self.assertEqual(file.read_bytes(), theirs)
        self.assertIn("No trains", tab.text("#page"))
        self.assertTrue(tab.js("document.querySelector('#page .rule input:enabled').checked"))

    def test_a_line_of_your_own_about_an_employer(self):
        tab = self.open_memory("employers")
        tab.click("#page .emp:nth-of-type(2) summary")
        tab.write("#page .emp:nth-of-type(2) input", "They call back on Fridays")
        tab.click("#page .emp:nth-of-type(1) summary")
        tab.write("#page .emp:nth-of-type(1) input", "Ask for Noor")
        tab.key("Enter")
        tab.until("document.querySelector('#page .emp').textContent.includes('your note: Ask for Noor')")
        self.assertEqual((tab.value("#page .emp:nth-of-type(1) input"), tab.value("#page .emp:nth-of-type(2) input")), ("", "They call back on Fridays"), "what was typed elsewhere stays")
        self.assertTrue(tab.js("document.activeElement === document.querySelector('#page .emp input')"), "ready for the next line")
        self.turn(tab, "log")
        self.turn(tab, "employers")
        self.assertEqual(tab.value("#page .emp:nth-of-type(2) input"), "They call back on Fridays", "also when somebody looks at another page")
        self.rest()
        tab.click("#restore")
        tab.until("!document.querySelector('#page .emp').textContent.includes('Ask for Noor')")
        tab.click("#page .emp:nth-of-type(2) summary")
        tab.click("#page .emp:nth-of-type(2) .btn")
        tab.until("document.querySelectorAll('#page .emp')[1].textContent.includes('your note: They call back on Fridays')")
        self.rest()
        tab.click("#page .emp:nth-of-type(2) .btn")
        tab.until("document.querySelector('#page .emp .bad')?.textContent === 'Nothing is saved, because the line is empty.'")

    def test_ask_your_notes_finds_marks_and_goes_back(self):
        tab = self.open_memory("log")
        self.four.asked.clear()
        tab.write("#asked", "noor")
        tab.until("document.querySelector('#found').textContent === 'Nothing in your notes about that yet.'")
        tab.write("#asked", "designer interview")
        tab.until("document.querySelector('#found').textContent === 'Found in 2 places.'")
        self.assertEqual(sorted(set(word.lower() for word in self.shown(tab, "#hits mark"))), ["designer", "interview"])
        self.assertEqual(self.shown(tab, "#hits .hint"), ["Employers", "Tracker"])
        self.assertFalse(tab.js("document.querySelector('#mem').checkVisibility()"), "the answer takes the place of the pages")
        for odd in ("(", "\\", ".*", NASTY):
            tab.write("#asked", odd)
            time.sleep(0.3)
        self.assertEqual((tab.js("document.querySelectorAll('main img, main script').length"), tab.js("document.title")), (0, "Memory, Job desk"))
        tab.write("#asked", "")
        tab.until("document.querySelector('#mem').checkVisibility()")
        self.assertEqual((tab.text("#found"), tab.js("document.querySelector('#pages [aria-current]').dataset.page"), self.four.asked), ("", "log", []))
        self.quiet(tab)

    def test_a_late_answer_does_not_take_the_place_of_a_newer_one(self):
        tab = self.open_memory()
        tab.js("""const real = fetch; window.waiting = []; window.fetch = (what, ...more) => what !== 'find' ? real(what, ...more)
            : new Promise(done => { window.waiting.push(() => real(what, ...more).then(done)); })""")
        for n, words in enumerate(("postings", "canada"), 1):
            tab.write("#asked", words)
            tab.until(f"waiting.length === {n}")
        tab.js("waiting[1]()")
        tab.until("document.querySelector('#hits').textContent.includes('Canada')")
        tab.js("waiting[0]()")
        time.sleep(0.3)
        self.assertIn("Canada", tab.text("#hits"))
        self.assertNotIn("postings", tab.text("#hits"))

    def test_nothing_in_the_memory_can_act_on_the_page_and_long_words_fit(self):
        long = "Donaudampfschifffahrtsgesellschaft" * 5
        folder = self.home / "memory"
        (folder / "employers").mkdir(parents=True)
        (folder / "employers" / "x.md").write_text(f"# {NASTY} {long}\n- {NASTY} {long}\n", encoding="utf-8")
        (folder / "rules.md").write_text(f"- {NASTY} {long}\n      {NASTY} {long}\n- Skip jobs with the words \"{long}\" in the title.\n", encoding="utf-8")
        (folder / "log.md").write_text(f"- {NASTY} {long}\n", encoding="utf-8")
        (folder / "about.md").write_text(f"# {NASTY} {long}\n{NASTY} {long}\n", encoding="utf-8")
        tab = self.open_memory(filled=False)
        for page in ("about", "rules", "employers", "log", "find"):
            if page == "find":
                tab.write("#asked", "donau so")
                tab.until("document.querySelectorAll('#hits li').length > 3")
            else:
                self.turn(tab, page)
            tab.js("document.querySelectorAll('#page details').forEach(box => { box.open = true; })")
            self.assertIn("<img src=x", tab.text("#hits" if page == "find" else "#page"))
            for width in (320, 375, 768, 1280):
                for scheme in ("light", "dark"):
                    tab.size(width)
                    tab.look(scheme)
                    self.assertLessEqual(tab.sideways(), 0, (page, width, scheme))
            self.assertEqual(tab.js("document.querySelectorAll('main img, main script').length"), 0, page)
        self.assertEqual(tab.js("document.title"), "Memory, Job desk")
        self.quiet(tab)

    def test_with_nothing_saved_or_answers_it_cant_read_it_says_why(self):
        tab = self.visit()
        tab.click(".top a[href='#memory']")
        tab.until("document.querySelector('#page').children.length > 0")
        for page, words in (("about", "Nothing is saved in Set up yet."), ("rules", "You have no rules of your own yet."), ("employers", "One page for each employer appears here"),
                            ("log", "Nothing is here yet.")):
            self.turn(tab, page)
            self.assertIn(words, tab.text("#page"))
        self.nothing_written()
        self.file.write_bytes(b'{"place": {"country": "Narnia"}}')
        tab.js("document.querySelector('#pages [data-page=about]')?.click()")   # the answer to the last turn can show it already, without the tabs
        tab.until("document.querySelector('#page').textContent.includes('Narnia')")
        tab.click("#page .back a")
        tab.until("document.title === 'Set up, Job desk'")

    def test_everything_has_a_name_a_screen_reader_can_say(self):
        tab = self.open_memory("rules")
        named = {}
        for page in ("rules", "employers"):
            self.turn(tab, page)
            tab.js("document.querySelectorAll('#page details').forEach(box => { box.open = true; })")
            for node in tab.ask("Accessibility.getFullAXTree")["nodes"]:
                role, name = node.get("role", {}).get("value"), node.get("name", {}).get("value", "").strip()
                if role in ("button", "checkbox", "heading", "textbox", "DisclosureTriangle", "navigation"):
                    named.setdefault(role, []).append(name)
        self.assertEqual({role for role, names in named.items() if "" in names}, set())
        self.assertIn('Skip jobs with the words "Banner Designer" in the title.', named["checkbox"])
        self.assertIn('Take this rule away: Skip jobs with the words "Banner Designer" in the title.', named["button"])
        self.assertLessEqual({"Ask your notes", "A line of your own about Harbor Policy Institute"}, set(named["textbox"]))


class AnotherSite(InBrowser):
    """A second site, open in the same browser, on another port of this computer."""

    def test_it_can_neither_read_nor_change_the_answers(self):
        before = profile.save(profile.load(answers("grace", name="Zebulon", employers=fake_boards.ALL)), self.file)
        words = ATTACK.replace("PORT", str(self.desk.server_port)).replace("MARK", server.mark(before)).encode()

        class Site(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(words)

            def log_message(self, *said):
                pass

        site = ThreadingHTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=site.serve_forever, args=[0.02], daemon=True).start()
        self.addCleanup(self.stop, site)
        for name in ("127.0.0.1", "localhost", "another.test"):
            with self.subTest(name):
                tab = self.browser.tab()
                tab.go(f"http://{name}:{site.server_port}/")
                tab.until("document.title === 'done'", 40)
                got = tab.js("window.got")
                self.assertEqual(len(got), 33)
                for one in got:
                    self.assertNotIn("Zebulon", one)
                    self.assertNotIn(self.desk.key, one)
                self.assertEqual((self.file.read_bytes(), self.files()), (before, ["profile.json"]))
                self.assertEqual(self.four.asked, [], "no other site can make the desk ask an employer")
        tab.go(f"http://another.test:{self.desk.server_port}/")   # its own name, pointed at the desk
        self.assertEqual(tab.text("body"), "This page answers only on the computer it runs on.")


if __name__ == "__main__":
    unittest.main(verbosity=2)
