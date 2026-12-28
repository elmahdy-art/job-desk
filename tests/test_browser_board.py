"""Uses the Job board in a real browser, with a mouse and with keys, for free, and with it the first question in Set up and what Today shows of the job
sites. This computer plays the sites, and every job is invented. It needs Python and Chrome or Edge.

    python tests/test_browser_board.py
    python tests/test_browser_board.py Ticks      one group

Every test has a desk of its own, in a folder that is thrown away."""
import csv
import json
import time
import unittest
from unittest import mock

import chrome
import test_page   # it says where the desk is, so it comes before everything that needs it
import fake_boards
import fake_sites as fake
from desk import board, form, profile, sites
from test_browser import BUTTON, NASTY, READ, SAVED, InBrowser
from test_page import answers
from test_sites import TEACHER, person

THERE = "document.querySelector('#openings').children.length > 0 && document.querySelector('#state').textContent !== ''"
LOOKED = "document.querySelector('#board-state').textContent.startsWith('Looked on') && !document.querySelector('#look-now').ariaDisabled"
ASKING = f"document.querySelector('#board-state').textContent === {json.dumps(board.ASKING)}"
QUICK = 800   # thousandths of a second. It takes about 6 here, and much longer while the computer has many other browsers open
ARABIC = "\u0645\u062d\u0627\u0633\u0628 \u0623\u0648\u0644"   # senior accountant
SEEN = """(e => { const b = e.getClientRects()[0], at = document.elementFromPoint(b.left + b.width / 2, b.top + Math.min(b.height, 40) / 2);
    return e.matches(':focus-visible') && Boolean(at) && (e === at || e.contains(at) || at.contains(e)); })(document.activeElement)"""


class OnBoard(InBrowser):
    """The Job board of an invented person."""

    def open_board(self, me: dict | None, look: bool = True, **more) -> chrome.Tab:
        """The page, as if this person had looked before, or never."""
        if me is not None:
            profile.save(me, self.file)
        if look:
            self.desk.board(look=True)
        tab = self.browser.tab(**more)
        tab.go(self.desk.url + "#board")
        tab.until(THERE)
        return tab

    @staticmethod
    def to(tab: chrome.Tab, part: str) -> None:
        """Another part of the desk, and it is really there. A hand can't be quicker than that either."""
        tab.click(f".top a[href='#{part}']")
        tab.until(f"!document.querySelector('[data-view={part}]').hidden && document.title.startsWith(document.querySelector(\".top a[href='#{part}']\").textContent)")

    @staticmethod
    def key(what: str) -> str:
        """Everything that can be pressed there has a name of its own, which stays the same when the list is made again."""
        return f"[data-key={json.dumps(what, ensure_ascii=False)}]"

    def jobs(self, tab: chrome.Tab, part: int = 1) -> list:
        """The jobs that can be seen in one part of the list and are still to be decided on."""
        return tab.js(f"""[...document.querySelectorAll('#openings .sec:nth-of-type({part}) .found > li:not(.went)')].filter(e => e.checkVisibility())
            .map(e => `${{e.querySelector('h3').textContent}} at ${{e.querySelector('.who').firstChild.textContent}}`)""")

    def count(self, tab: chrome.Tab) -> list:
        return tab.js("[...document.querySelectorAll('#openings h2.counted')].map(e => e.textContent)")

    def rows(self) -> list[dict]:
        with (self.home / "tracker.csv").open(encoding="utf-8-sig", newline="") as file:
            return list(csv.DictReader(file))

    @staticmethod
    def rest() -> None:
        """Longer than a double click takes, for a second press on the same spot."""
        time.sleep(0.45)

    def top(self, tab: chrome.Tab, what: str) -> float:
        return tab.box(what)["top"]


class Moments(OnBoard):
    """What the page is like before a look, while the desk asks, and after it."""

    def test_opening_it_asks_nobody_and_it_says_exactly_what_would_go_out(self):
        tab = self.open_board(person(), look=False)
        words, page = tab.text("#openings"), self.ask("board")
        self.assertEqual(tab.js("document.title"), "Job board, Job desk")
        self.assertIn("Nothing has left this computer yet.", words)
        self.assertIn(page["ask"], words)
        for title in ("Staff Nurse", "Practice Nurse", "Registered Nurse", "Manchester, England and 10 miles", "Arbeitnow gets nothing about you"):
            self.assertIn(title, words)
        self.assertEqual((self.four.sites.asked, tab.text("#board-state")), ([], ""))
        self.assertIn("The employers behind the jobs show up here after a look.", tab.text("#hiring"))
        self.assertEqual(tab.js("[...document.querySelectorAll('#sites input')].map(e => [e.checked, e.disabled])"), [[True, False], [False, False], [True, False], [False, True], [False, True]])
        tab.click("#look-now")
        tab.until(LOOKED)
        heard = {word for asked in self.four.sites.questions("nhs") for word in (asked["keyword"], asked.get("location"))}
        self.assertTrue(all(word in words for word in heard), "and nothing else goes out")
        self.quiet(tab)

    def test_look_now_counts_along_and_says_the_start_and_the_end(self):
        self.four.wait = 0.08
        tab = self.open_board(person(), look=False)
        tab.js("""window.said = []; window.counted = [];
            new MutationObserver(() => said.push(document.querySelector('#board-state').textContent)).observe(document.querySelector('#board-state'), {childList: true, characterData: true, subtree: true});
            new MutationObserver(() => counted.push(document.querySelector('#board-far').textContent)).observe(document.querySelector('#board-far'), {childList: true})""")
        tab.click("#look-now")
        tab.until("document.querySelector('#board-far').textContent !== ''")
        self.assertIn("The first jobs show up here in a moment.", tab.text("#openings"))
        self.assertEqual((tab.js(ASKING), tab.focus()), (True, "look-now"))
        tab.click("#look-now", times=2)   # and nothing happens
        tab.key("Enter")
        tab.until(LOOKED)
        said = tab.js("said")
        self.assertEqual((said[0], len(said)), (board.ASKING, 2), "a screen reader hears that it began and that it is over, and not every step")
        self.assertRegex(said[1], r"^Looked on \d+ \w+ \d{4} at \d\d:\d\d\. 2 job sites sent 16 jobs\. 5 fit your titles and 2 come close\.$")
        self.assertRegex(tab.js("counted[0]"), r"^NHS Jobs: \d+ of about 11\. Arbeitnow")
        self.assertEqual((tab.js("counted.at(-1)"), tab.js("Boolean(document.querySelector('#board-far').closest('[role=status], [aria-live]'))")), ("", False))
        self.assertEqual((len(self.four.sites.questions("nhs")), tab.focus()), (11, "look-now"), "it was asked once")
        self.assertEqual(self.jobs(tab), ["Practice Nurse at Larkfield Surgery", "Staff Nurse at Irkdale Hospital", "Staff Nurse at Brackenwater Care", "Senior Staff Nurse at Fernacre Hospice",
                                          "Bank Staff Nurse at Irkdale Hospital"])
        self.assertEqual(self.count(tab), ["Fits your titles 5 jobs", "Close to your titles 2 jobs"])
        self.quiet(tab)

    def test_whoever_comes_back_sees_the_look_that_runs(self):
        """Another part of the desk, the page loaded again, and a second window. None of them starts another look."""
        self.four.wait = 0.12
        tab = self.open_board(person(), look=False)
        tab.click("#look-now")
        tab.until(ASKING)
        self.to(tab, "tracker")
        tab.until("document.title === 'Tracker, Job desk'")
        self.to(tab, "board")
        self.assertTrue(tab.js(ASKING))
        self.assertTrue(tab.js("document.querySelector('#look-now').ariaDisabled === 'true'"))
        other = self.open_board(None, look=False)
        other.until("document.querySelector('#board-far').textContent.includes('NHS Jobs')")
        self.assertTrue(other.js(ASKING))
        other.click("#look-now")
        for one in (tab, other):
            one.until(LOOKED)
            self.assertEqual(len(self.jobs(one)), 5)
        self.assertEqual(len(self.four.sites.questions("nhs")), 11)

    def test_a_look_that_began_on_today_is_seen_here(self):
        self.four.wait = 0.12
        tab = self.open_board(person(mind="both", employers=fake_boards.ALL), look=False)
        self.to(tab, "today")
        tab.until("document.querySelector('#list').children.length > 0")
        tab.click("#read")
        self.assertEqual(tab.text("#read-state"), "Asking the employers and the job sites, one question a second at each.")
        self.to(tab, "board")
        tab.until(ASKING)
        tab.until(LOOKED)
        self.assertEqual((len(self.jobs(tab)), len(self.four.sites.questions("nhs"))), (5, 11))

    def test_somebody_who_names_the_employers_is_led_to_set_up(self):
        for me, words in ((profile.load(answers("grace")), "You name the employers yourself, so no job site is asked."), (None, "Nothing is saved in Set up yet.")):
            self.file.unlink(missing_ok=True)
            tab = self.open_board(me, look=False)
            self.assertIn(words, tab.text("#openings"))
            self.assertEqual(tab.js("['#board-go', '#where', '#who-part'].map(e => document.querySelector(e).checkVisibility())"), [False] * 3, "there is no site to ask")
            self.assertEqual(tab.js("['#hiring', '#places'].map(e => document.querySelector(e).checkVisibility())"), [bool(me)] * 2, "and the places to look yourself are there for everybody")
            tab.click("#openings .back a")
            tab.until("document.title === 'Set up, Job desk'")
        self.assertEqual(self.four.sites.asked, [])

    def test_with_no_tick_there_is_nobody_to_ask(self):
        tab = self.open_board(person(ticks=[]), look=False)
        self.assertIn("No job site is ticked, so there is nobody to ask.", tab.text("#openings"))
        self.assertEqual(tab.js("document.querySelector('#look-now').ariaDisabled"), "true")
        tab.click("#look-now")
        time.sleep(0.2)
        self.assertEqual((self.four.sites.asked, tab.text("#board-state")), ([], ""))
        tab.click(self.key("nhs"))
        tab.until("!document.querySelector('#look-now').ariaDisabled")
        self.assertIn("Look now asks NHS Jobs.", tab.text("#openings"))
        tab = self.open_board(person("omar", place={"ways": ["on site"], "also": []}), look=False)
        self.assertIn("None of the job sites suits your answers", tab.text("#openings"))
        self.assertIn("have nothing in Egypt", tab.text("#openings"), "the reasons are there without a press")

    def test_a_site_that_is_silent_and_one_that_breaks_off(self):
        tab = self.open_board(person())
        for trouble, words in (("broken", "NHS Jobs did not answer, because it could not answer (it said 503). Its 12 jobs here are from"), (("broken", 2), "NHS Jobs broke off after 2 questions, because")):
            self.four.sites.trouble["nhs"] = trouble
            self.four.sites.asked.clear()
            tab.click("#look-now")
            tab.until(f"document.querySelector('#openings .note')?.textContent.startsWith({json.dumps(words)})")
            tab.until(LOOKED)
            self.assertEqual(len(self.jobs(tab)), 5, "what there was before is still there")
        self.four.sites.trouble["nhs"] = "broken"
        tab.click("#look-now")
        tab.until("document.querySelector('#sites li').textContent.includes('12 jobs from before')")

    def test_nothing_that_fits_is_said_with_the_reasons(self):
        self.four.sites.jobs |= {"nhs": [fake.nhs("Nurse Educator"), fake.nhs("Staff Nurse", place="Leeds, LS1 9ZZ")], "arbeitnow-uk": []}
        tab = self.open_board(person())
        self.assertIn("None fits your titles and none comes close.", tab.text("#board-state"))
        self.assertIn("Nothing right now.", tab.text("#openings"))
        self.assertEqual((self.count(tab), tab.js("[...document.querySelectorAll('#openings .out summary')].map(e => e.textContent)")),
                         (["Fits your titles 0 jobs"], ["Not where you want to work: 1", "Not one of your titles: 1"]))
        self.assertIn("Nobody has a job for you right now.", tab.text("#hiring"))
        self.four.sites.jobs["nhs"] = []
        tab = self.open_board(person())
        self.assertIn("The job sites have no open jobs for you now.", tab.text("#openings"))

    def test_the_desk_can_stop_while_it_asks_and_the_list_comes_back(self):
        tab, port = self.open_board(person()), self.desk.server_port
        before = tab.text("#openings")
        self.stop(self.desk)
        tab.click("#look-now")
        tab.until("document.querySelector('#board-state').textContent === 'Nothing new was asked. The desk is not running. Start it again, and press the button again.'")
        self.assertEqual(tab.text("#openings"), before)
        self.desk = self.start(port)
        tab.click("#look-now")
        tab.until(LOOKED)

    def test_answers_the_desk_cant_read_are_said_here_too(self):
        tab = self.open_board(person())
        self.file.write_bytes(b'{"place": {"country": "Narnia"}}')
        self.to(tab, "today")
        self.to(tab, "board")
        tab.until("document.querySelector('#openings').textContent.includes('Narnia')")
        self.assertEqual((self.jobs(tab), tab.js("document.querySelector('#where').checkVisibility()")), ([], False))


class Ticks(OnBoard):
    """Where it looks."""

    def on(self, tab: chrome.Tab) -> list:
        return tab.js("[...document.querySelectorAll('#sites input')].filter(e => e.checked).map(e => e.dataset.key)")

    def saved(self) -> list | None:
        return self.file_now()["search"].get("sites")

    def test_a_tick_is_saved_at_once_and_its_jobs_go_with_it(self):
        tab = self.open_board(person(pay={"show_unposted": True}))
        found = self.jobs(tab)
        tab.click(self.key("teaching"))
        tab.until("document.querySelector('#tick-says').textContent === 'The next look asks Teaching Vacancies too.'")
        self.assertEqual((self.on(tab), self.saved()), (["nhs", "teaching", "arbeitnow"], ["nhs", "teaching", "arbeitnow"]))
        self.assertIn("Teaching Vacancies is not asked yet.", tab.text("#openings"))
        self.assertIn("Not asked yet", tab.text("#sites li:nth-child(2)"))
        tab.click(self.key("nhs"))
        tab.until("document.querySelector('#tick-says').textContent === 'NHS Jobs is not asked any more.'")
        self.assertEqual(self.saved(), ["teaching", "arbeitnow"])
        self.assertEqual(self.jobs(tab), ["Practice Nurse at Larkfield Surgery", "Staff Nurse, Day Surgery at Brackenwater Care"], "only what Arbeitnow has")
        tab.key("Space")   # the keyboard is still at that tick
        tab.until("document.querySelector('#tick-says').textContent === 'The next look asks NHS Jobs too.'")
        self.assertEqual((self.jobs(tab), tab.js("document.activeElement.dataset.key"), self.saved()), (found, "nhs", ["nhs", "teaching", "arbeitnow"]))
        self.quiet(tab)
        self.assertEqual(self.on(self.open_board(None, look=False)), ["nhs", "teaching", "arbeitnow"])

    def test_set_up_can_save_afterwards_and_the_ticks_stay(self):
        """The two pages write into one file. Neither may write over the other, and nobody hears about a change by somebody else when it was their own."""
        tab = self.open_board(person())
        tab.click(self.key("teaching"))
        tab.until("document.querySelector('#tick-says').textContent !== ''")
        self.to(tab, "setup")
        self.says(tab, "Whose jobs it reads", "NHS Jobs, Teaching Vacancies and Arbeitnow")
        tab.click("#all-steps")
        tab.write("#city", "Leeds")
        self.save_and_wait(tab)
        self.assertEqual((self.file_now()["place"]["city"], self.file_now()["search"]), ("Leeds", {"mind": "no", "sites": ["nhs", "teaching", "arbeitnow"]}))
        self.assertTrue(tab.js("document.querySelector('#choose').hidden"))
        tab.click("[name='search.mind'][value='yes']")
        self.save_and_wait(tab)
        tab.click("[name='search.mind'][value='no']")
        tab.until("document.querySelector('#state').textContent.startsWith('You have changes')")
        self.save_and_wait(tab)
        self.assertEqual(self.saved(), ["nhs", "teaching", "arbeitnow"], "also after a day on which they named the employers")

    def test_what_somebody_else_saved_is_not_written_over_after_a_tick(self):
        tab = self.open_board(person())
        profile.save(person(name="Somebody else"), self.file)
        tab.click(self.key("teaching"))
        tab.until("document.querySelector('#tick-says').textContent !== ''")
        self.assertEqual((self.file_now()["name"], self.saved()), ("Somebody else", ["nhs", "teaching", "arbeitnow"]))
        self.to(tab, "setup")
        tab.click("#steps button:nth-child(2)")
        tab.write("#city", "Leeds")
        tab.click(BUTTON)
        tab.until("!document.querySelector('#choose').hidden")
        self.assertIn("changed by something else", tab.text("#state"))
        self.assertEqual(self.file_now()["name"], "Somebody else")

    def test_the_last_of_two_quick_presses_counts(self):
        tab = self.open_board(person())
        real, sent, done = self.desk.tick, [], []

        def slowly(site, on, last=""):
            sent.append(on)
            time.sleep(0.25)
            got = real(site, on, last)
            done.append(time.monotonic())
            return got

        with mock.patch.object(self.desk, "tick", slowly):
            for times, want in ((2, False), (3, True)):
                sent.clear()
                done.clear()
                tab.click(self.key("teaching"), times=times)
                end = time.monotonic() + 30
                while len(done) < max(1, len(sent)) or time.monotonic() - done[-1] < 1:   # until nothing new has come for a second
                    self.assertLess(time.monotonic(), end)
                    time.sleep(0.05)
                tab.until(f"""document.querySelector('#tick-says').textContent.startsWith('{"The next" if want else "Teaching"}')""")
                self.assertEqual(("teaching" in self.on(tab), "teaching" in (self.saved() or []), sent[-1]), (want, want, want))

    def test_a_tick_that_cant_be_saved_goes_back_and_the_reason_stands_there(self):
        tab, port = self.open_board(person()), self.desk.server_port
        before = self.file.read_bytes()
        with mock.patch.object(profile.os, "replace", side_effect=PermissionError(13, "Permission denied")), mock.patch.object(profile.time, "sleep"):
            tab.click(self.key("teaching"))
            tab.until("document.querySelector('#sites li:nth-child(2) .bad')?.textContent.includes('(permission denied)')")
        self.assertEqual((self.on(tab), self.file.read_bytes(), tab.text("#tick-says")), (["nhs", "arbeitnow"], before, ""))
        self.stop(self.desk)
        tab.click(self.key("nhs"))
        tab.until("document.querySelector('#sites li:nth-child(1) .bad')?.textContent === 'Nothing is saved. The desk is not running. Start it again, and tick it again.'")
        self.assertEqual(self.on(tab), ["nhs", "arbeitnow"])
        self.desk = self.start(port)
        profile.save(person("sam"), self.file)   # somebody else has moved this person to another country meanwhile
        tab.click(self.key("nhs"))
        tab.until("document.querySelector('#tick-says').textContent === 'Nothing is saved, because that job site is not on the list any more.'")
        self.assertEqual(self.on(tab), ["himalayas", "jobicy"])
        self.assertEqual(self.file_now(), person("sam"))

    def test_an_answer_the_page_cant_show_does_not_swallow_the_next_press(self):
        """All presses wait in one queue. One that falls over must not take the others with it."""
        tab = self.open_board(person())
        tab.js("""const real = fetch; window.fetch = async (what, ...more) => what !== 'tick' ? real(what, ...more)
            : { ok: true, status: 200, json: async () => ({ said: 'x', refused: '', page: { moment: 'found' } }) }""")
        tab.click(self.key("teaching"))
        tab.until("document.querySelector('#tick-says').textContent.startsWith('Something went wrong on this page')")
        tab.click("#openings [data-choice=apply]")
        tab.until("document.querySelectorAll('#openings .went').length === 1")
        self.assertEqual(len(self.rows()), 1)

    def test_the_sites_follow_the_country_the_field_and_the_way_of_working(self):
        tab = self.open_board(person(), look=False)
        self.assertIn("Himalayas and Jobicy only have remote jobs, and you asked for on site.", tab.js("document.querySelector('#left').textContent"))
        self.to(tab, "setup")
        tab.click("#all-steps")
        for act, line, words in ((lambda: tab.click("[name='place.ways'][value='remote']"), "Job sites that suit your answers", "NHS Jobs, Teaching Vacancies, Himalayas, Jobicy, Arbeitnow, Reed and Adzuna."),
                                 (lambda: tab.choose("#industry", "Teaching"), "Whose jobs it reads", "you ticked, Teaching Vacancies, Himalayas, Jobicy and Arbeitnow"),
                                 (lambda: tab.choose("#country", "Kenya"), "Job sites that suit your answers", "Himalayas and Jobicy. You tick them on the Job board.")):
            act()
            self.says(tab, line, words)
        self.save_and_wait(tab)
        self.to(tab, "board")
        tab.until("document.querySelectorAll('#sites li').length === 2")
        self.assertEqual(self.on(tab), ["himalayas", "jobicy"])
        self.assertIn("NHS Jobs, Teaching Vacancies, Arbeitnow, Reed, Adzuna and USAJOBS have nothing in Kenya.", tab.js("document.querySelector('#left').textContent"))
        self.assertIn("No open job site that the desk can ask covers Kenya itself.", tab.text("#openings"))
        tab = self.open_board(person("sam", ticks=["nhs", "himalayas"]), look=False)
        self.assertIn("You ticked NHS Jobs. It doesn't suit your answers now, so nobody asks it.", tab.text("#openings"))

    def test_a_nurse_in_glasgow_hears_why_her_board_is_empty(self):
        words = "The health service in Scotland posts its jobs on a site of its own, which the desk can't read."
        tab = self.open_board(person(place={"city": "Glasgow"}), look=False)
        self.assertEqual(self.on(tab), ["arbeitnow"])
        self.assertIn(words, tab.text("#openings .note"))
        self.assertIn(words, tab.text("#sites li:first-child"))
        tab.click("#look-now")
        tab.until(LOOKED)
        self.assertGreater(self.top(tab, "#openings .sec"), tab.box("#openings .note")["bottom"] + 20, "and there is room between the two")
        tab.click(self.key("nhs"))
        tab.until("document.querySelector('#tick-says').textContent === 'The next look asks NHS Jobs too.'")

    def test_every_site_is_named_with_a_link_and_its_credit(self):
        me = person(place={"ways": ["remote", "on site"], "also": ["United States"]})   # every one of them suits somebody like that
        tab = self.open_board(me, look=False)
        tab.click("#credits summary")
        tab.click("#left summary") if tab.js("!document.querySelector('#left').hidden") else None
        words = tab.text("#credits")
        for it in sites.SITES.values():
            self.assertIn(f"{it.name}: {it.credit}", words)
            self.assertIn(it.covers, tab.text("#sites"))
        self.assertEqual(tab.js("[...document.querySelectorAll('#credits a')].map(a => [a.href, a.target, a.rel])"), [[sites.page_of(site, me), "_blank", "noopener noreferrer"] for site in sites.SITES])


class WithAKey(OnBoard):
    """The job sites that want a free key: their rows without one and with one, and the name of Adzuna at each of its jobs."""

    BIG = """[...document.querySelectorAll('.framed')].filter(e => e.checkVisibility()).map(e => { const b = e.getBoundingClientRect(), all = e.closest('li, p').getBoundingClientRect();
        return [e.textContent, e.href, e.target, b.width >= 116 && b.height >= 23, b.left >= all.left - 1 && b.right <= all.right + 1, b.width < 160 && b.height < 40]; })"""

    def setUp(self):
        super().setUp()
        self.name = ["Adzuna", "https://www.adzuna.com/", "_blank", True, True, True]
        self.me = person("sam", place={"also": []}, ticks=["himalayas", "adzuna", "usajobs"])

    def row(self, tab: chrome.Tab, site: str) -> list:
        return tab.js(f"(e => [e.querySelector('input').checked, e.querySelector('input').disabled, e.querySelector('.count').textContent, Boolean(e.querySelector('details'))])"
                      f"(document.querySelector('[data-site={site}]'))")

    def test_a_row_without_a_key_cant_be_ticked_and_says_how_to_get_one(self):
        tab = self.open_board(person("sam"), look=False)
        self.assertIn("Without a key the desk only finds remote jobs for you. Adzuna and USAJOBS have the jobs around Washington DC, and each of them gives you a free key.", tab.text("#openings"))
        self.assertEqual([self.row(tab, site) for site in ("jobicy", "adzuna", "usajobs")], [[True, False, "Not asked yet", False], [False, True, "Needs a key", True], [False, True, "Needs a key", True]])
        self.assertIn("It also gets your mail address, because it asks for one.", tab.text("[data-site=usajobs]"))
        for press in (lambda: tab.click("[data-site=adzuna] input"), lambda: tab.click("[data-site=adzuna] label span")):
            press()
            self.rest()
            self.assertFalse(self.row(tab, "adzuna")[0])
        self.assertNotIn("sites", profile.load(self.file)["search"], "nothing was sent for it")
        tab.click("[data-site=adzuna] summary")
        tab.until("document.querySelector('[data-site=adzuna] details').open")
        words = tab.text("[data-site=adzuna] details")
        for part in ("Get your free key", "Sign up on its page for developers, put the key into the file .env", "The key stays in that file. git ignores it, and the desk gives it to nobody but Adzuna."):
            self.assertIn(part, words)
        self.assertEqual(tab.js("(a => [a.href, a.target, a.rel])(document.querySelector('[data-site=adzuna] details a'))"), [sites.SITES["adzuna"].key, "_blank", "noopener noreferrer"])
        self.assertEqual(tab.js("[...document.querySelectorAll('#sites summary')].map(e => e.ariaLabel)"), ["Get your free key: Adzuna", "Get your free key: USAJOBS"])
        tab.click("[data-site=jobicy] input")   # every row is made again after that
        tab.until("document.querySelector('#tick-says').textContent.includes('Jobicy is not asked any more.')")
        self.assertTrue(tab.js("document.querySelector('[data-site=adzuna] details').open"), "what somebody was reading stays open")
        tab.click("[data-site=adzuna] summary")
        tab.click("[data-site=jobicy] input")
        tab.until("document.querySelector('#tick-says').textContent.includes('The next look asks Jobicy too.')")
        self.assertFalse(tab.js("document.querySelector('[data-site=adzuna] details').open"))
        self.quiet(tab)

    def test_the_fold_opens_with_the_keyboard_and_keeps_its_place(self):
        tab = self.open_board(person("sam"), look=False)
        tab.js("document.querySelector('[data-site=jobicy] input').focus()")
        tab.key("Tab")
        self.assertEqual(tab.js("document.activeElement.dataset.key"), "key adzuna", "a tick that can't be pressed is no stop for the keyboard")
        tab.key("Enter")
        tab.until("document.querySelector('[data-site=adzuna] details').open")
        tab.key("Tab")
        self.assertEqual(tab.js("document.activeElement.href"), sites.SITES["adzuna"].key)
        tab.key("Tab", shift=True)
        tab.js("dispatchEvent(new Event('hashchange'))")   # the page asks the desk again
        self.rest()
        self.assertEqual(tab.js("document.activeElement.dataset.key"), "key adzuna")

    def test_the_keyboard_stays_in_the_row_when_the_last_tick_is_taken_away(self):
        """The tick of a site whose key is gone can be taken away once, and not made again."""
        tab = self.open_board(person("sam", ticks=["himalayas", "adzuna"]), look=False)
        tab.js("document.querySelector('[data-site=adzuna] input').focus()")
        tab.key("Space")
        tab.until("document.querySelector('#tick-says').textContent.includes('Adzuna is not asked any more.')")
        self.assertEqual((self.row(tab, "adzuna")[:2], tab.js("document.activeElement.dataset.key")), ([False, True], "key adzuna"))

    def test_a_key_counts_after_the_page_is_loaded_again(self):
        tab = self.open_board(person("sam"), look=False)
        self.four.give("adzuna")
        tab.go("about:blank")   # from there it is really loaded again
        tab.go(self.desk.url + "#board")
        tab.until(THERE)
        self.assertEqual(self.row(tab, "adzuna"), [False, False, "", False])
        self.assertIn("your key for it is there. Tick it, and the next look asks for them.", tab.text("#openings"))
        tab.click("[data-site=adzuna] input")
        tab.until("document.querySelector('#tick-says').textContent.includes('The next look asks Adzuna too.')")
        self.assertNotIn("your key for it is there", tab.text("#openings"))
        tab.click("#look-now")
        tab.until(LOOKED)
        self.assertTrue(tab.js(self.BIG))
        self.four.take()
        tab.go("about:blank")   # from there it is really loaded again
        tab.go(self.desk.url + "#board")
        tab.until(THERE)
        self.assertEqual(self.row(tab, "adzuna"), [True, False, "Needs a key", True])
        self.assertIn("You ticked Adzuna, and its key is not in .env any more, so nobody asks it.", tab.text("#openings"))
        tab.click("[data-site=adzuna] input")
        tab.until("document.querySelector('#tick-says').textContent.includes('Adzuna is not asked any more.')")
        self.assertEqual(self.row(tab, "adzuna"), [False, True, "Needs a key", True])
        self.quiet(tab)

    def test_a_key_that_is_not_taken_is_said_on_the_page(self):
        self.four.give("usajobs", ADZUNA_APP_ID="ab", ADZUNA_APP_KEY="not0the0one")
        tab = self.open_board(self.me)
        self.assertIn("Adzuna did not take your key. See if what is in .env is the one from Adzuna, put the right one there and look again. None of its jobs are here.", tab.text("#openings"))
        self.assertEqual(self.row(tab, "adzuna"), [True, False, "No answer", True])
        self.assertNotIn("not0the0one", tab.js("document.documentElement.outerHTML"))

    def test_the_name_of_adzuna_is_big_enough_wherever_a_job_of_it_is_shown(self):
        """At least 116 by 23 points, as a link to its own site, on the board and on Today, in what is folded away and in the tracker, on a big screen and on a phone."""
        self.four.give("adzuna", "usajobs")
        self.four.sites.jobs["adzuna-us"] += [fake.adzuna("Brand Designer", "Quarry Lane Theatre", ("US", "Virginia", "Alexandria"), 5), fake.adzuna("Brand Designer", "Paper Archive", days=2, text="An internship.", time=None),
                                              fake.adzuna("Graphic Designer", "Tidewater Press", days=0)]
        self.me["reader"]["jobs_per_day"] = 4
        for width in (1280, 375):
            with self.subTest(width):
                tab = self.open_board(self.me, width=width)
                tab.js("document.querySelectorAll('#openings details').forEach(box => box.querySelector('summary').click()); document.querySelector('[data-does=rest]')?.click()")
                tab.until("document.querySelectorAll('#openings details:not([open])').length === 0")
                tab.js("document.querySelectorAll('#openings details').forEach(box => { box.open = true; })")
                seen = tab.js(self.BIG)
                shown = self.ask("board")
                many = json.dumps([[job["line"], job["also"]] for some in (shown["fits"], *shown["close"]["names"]) for job in some["jobs"]] + shown["out"]).count('"framed": true')
                self.assertEqual((seen, len(seen) >= 7), ([self.name] * many, True))
                self.assertEqual(tab.sideways(), 0)
                self.to(tab, "today")
                tab.until("document.querySelectorAll('#list .jobs > li').length > 3")
                today = tab.js(self.BIG)
                self.assertEqual((today, len(today) >= 2), ([self.name] * json.dumps(self.ask("today")["lists"]).count('"framed": true'), True))
                self.assertEqual(tab.js("(e => [e.tagName, e.className])(document.querySelector('.framed').closest('p'))"), ["P", "hint"], "in the line of the job")
                self.quiet(tab)
        key = next(job["key"] for job in self.ask("board")["fits"]["jobs"] if job["employer"] == "Larkspur Museum")
        self.desk.decide(key, "apply", self.ask("board")["mark"])
        for width in (1280, 375):
            tab = self.browser.tab(width=width)
            tab.go(self.desk.url + "#tracker")
            tab.until("Boolean(document.querySelector('#tracker .card'))")
            self.assertEqual(tab.js(self.BIG), [self.name], width)

    def test_no_line_begins_with_the_full_stop_behind_the_name(self):
        """The frame and the full stop behind it stay together, however wide the page is."""
        self.four.give("adzuna", "usajobs")
        tab = self.open_board(self.me, width=375)
        lost = """[...document.querySelectorAll('.framed')].filter(e => e.checkVisibility() && e.nextSibling?.nodeType === Node.TEXT_NODE).map(e => {
            const dot = document.createRange(); dot.setStart(e.nextSibling, 0); dot.setEnd(e.nextSibling, 1);
            return dot.getBoundingClientRect().left < e.getBoundingClientRect().right - 2; })"""
        for width in range(340, 440, 2):
            tab.size(width)
            seen = tab.js(lost)
            self.assertEqual((any(seen), len(seen) > 2), (False, True), width)

    def test_everything_fits_at_every_width_in_light_and_dark(self):
        self.four.give("adzuna", "usajobs")
        for me, look in ((self.me, True), (person("sam"), False)):
            if not look:
                self.four.take()
            tab = self.open_board(me, look)
            for scheme in ("light", "dark"):
                tab.look(scheme)
                for width in (375, 820, 1280):
                    tab.size(width)
                    tab.js("document.querySelectorAll('#sites details').forEach(box => { box.open = true; })")
                    self.assertEqual((tab.sideways(), tab.js("""[...document.querySelectorAll('#sites *, .framed')].filter(e => e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline')
                        .map(e => e.className || e.tagName)""")), (0, []), (scheme, width))
            self.quiet(tab)


class Openings(OnBoard):
    """The jobs that were found: the first five and the others, the close names, and the jobs of one employer."""

    def many(self, fits: int = 12, near: int = 3) -> dict:
        self.four.sites.jobs["nhs"] = [fake.nhs("Staff Nurse", f"Hospital {n:02}", days=n) for n in range(fits)] + [fake.nhs("Registered Nurse", f"Hospital {n:02}", days=n) for n in range(near)]
        return person(ticks=["nhs"])

    def test_the_first_five_and_one_press_for_the_others(self):
        for press in ("mouse", "keys"):
            with self.subTest(press):
                tab = self.open_board(self.many())
                self.assertEqual((len(self.jobs(tab)), tab.text(self.key("rest "))), (5, "Show the other 7"))
                tab.js(f"document.querySelector({json.dumps(self.key('rest '))}).scrollIntoView({{block: 'center'}})")
                at = self.top(tab, "#openings .found > li:nth-child(5)")
                if press == "mouse":
                    tab.click(self.key("rest "))
                else:
                    tab.js(f"document.querySelector({json.dumps(self.key('rest '))}).focus({{preventScroll: true}})")
                    tab.key("Enter")
                tab.until("document.querySelectorAll('#openings .sec:first-of-type .found > li').length === 12")
                self.assertAlmostEqual(self.top(tab, "#openings .found > li:nth-child(5)"), at, delta=1, msg="nothing jumps")
                self.assertEqual(tab.js("document.activeElement.ariaLabel"), "Staff Nurse at Hospital 05", "the keyboard goes on at the first new one")
                self.assertFalse(tab.js(f"Boolean(document.querySelector({json.dumps(self.key('rest '))}))"))
                tab.click(self.key("teaching"))   # the list is made again, and they are still there
                tab.until("Boolean(document.querySelector('#openings .note'))")
                self.assertEqual(len(self.jobs(tab)), 12)

    def test_a_close_name_moves_up_and_can_be_taken_back(self):
        for press in ("mouse", "keys"):
            with self.subTest(press):
                tab = self.open_board(person(), height=600)
                self.assertEqual(self.count(tab), ["Fits your titles 5 jobs", "Close to your titles 2 jobs"])
                self.assertEqual(self.jobs(tab, 2), [], "they are folded away, by name")
                tab.click(f"{self.key('near Registered Nurse')} > summary")
                self.assertEqual(self.jobs(tab, 2), ["Registered Nurse, Stroke Ward at Irkdale Hospital"])
                add = self.key("name Registered Nurse")
                self.assertEqual(tab.text(add), "Add Registered Nurse")

                def go():
                    if press == "mouse":
                        return tab.click(add)
                    tab.js(f"document.querySelector({json.dumps(add)}).focus()")
                    tab.key("Enter")

                tab.js(f"document.querySelector({json.dumps(add)}).scrollIntoView({{block: 'center', behavior: 'instant'}})")
                at = self.top(tab, add)
                go()
                tab.until("Boolean(document.querySelector('#openings .added'))")
                self.assertAlmostEqual(self.top(tab, add), at, delta=1, msg="the way back is right where the press was")
                self.assertEqual(self.count(tab), ["Fits your titles 6 jobs", "Close to your titles 1 job"])
                self.assertIn("Registered Nurse is one of your titles now, here and in Set up.", tab.text("#openings .added"))
                self.assertEqual((self.file_now()["work"]["titles"][-1], tab.js("document.activeElement.ariaLabel")), ("Registered Nurse", "Take it back: Registered Nurse"))
                self.assertEqual(tab.text("#board-went"), "Registered Nurse is one of your titles now.")
                self.to(tab, "setup")
                self.assertIn("Registered Nurse", tab.js("[...document.querySelectorAll('[data-f=\"work.titles\"] .chip')].map(e => e.dataset.title)"))
                self.says(tab, "It looks for", "Registered Nurse")
                self.assertNotIn("not saved", tab.text("#state"), "the title is saved already")
                tab.write("#name", "Ada")
                self.save_and_wait(tab)
                self.assertEqual((self.file_now()["name"], self.file_now()["work"]["titles"][-1]), ("Ada", "Registered Nurse"))
                self.to(tab, "board")
                self.rest()
                go()
                tab.until("!document.querySelector('#openings .added')")
                self.assertEqual(self.count(tab), ["Fits your titles 5 jobs", "Close to your titles 2 jobs"])
                self.assertEqual((tab.focus(), self.jobs(tab, 2)), ("Add Registered Nurse", ["Registered Nurse, Stroke Ward at Irkdale Hospital"]), "it is open again, as it was before")
                self.assertEqual(self.file_now()["work"]["titles"], person()["work"]["titles"])
                self.assertNotIn("Registered Nurse", tab.js("[...document.querySelectorAll('[data-f=\"work.titles\"] .chip')].map(e => e.dataset.title)"))
                self.quiet(tab)

    def test_a_name_can_be_taken_back_after_the_page_was_loaded_again(self):
        self.open_board(person())
        self.ask("name", name="Registered Nurse", on=True)
        tab = self.open_board(None, look=False)
        tab.click(self.key("name Registered Nurse"))
        tab.until("!document.querySelector('#openings .added')")
        self.assertEqual(tab.focus(), "Registered Nurse, 1 job", "it is folded away, and the keyboard is at its name")

    def test_a_name_goes_to_set_up_beside_what_is_not_saved_there_yet(self):
        tab = self.open_board(person())
        self.to(tab, "setup")
        tab.write("#titles", "Ward Manager,")
        self.to(tab, "board")
        tab.until("document.querySelector('#openings').textContent.includes('You have changes in Set up that are not saved yet.')")
        tab.click(f"{self.key('near Registered Nurse')} > summary")
        tab.click(self.key("name Registered Nurse"))
        tab.until("Boolean(document.querySelector('#openings .added'))")
        self.assertNotIn("Ward Manager", self.file_now()["work"]["titles"])
        self.to(tab, "setup")
        self.assertIn("not saved yet", tab.text("#state"))
        self.save_and_wait(tab)
        self.assertEqual(self.file_now()["work"]["titles"][-2:], ["Ward Manager", "Registered Nurse"])

    def test_only_the_jobs_of_one_employer_and_a_way_back(self):
        for press, width, height in (("mouse", 1280, 900), ("keys", 1280, 900), ("mouse", 1280, 3000), ("mouse", 375, 812)):
            with self.subTest(press, width=width, height=height):
                tab = self.open_board(person(), width=width, height=height)
                name = self.key("who Irkdale Hospital")

                def go(what: str):
                    if press == "mouse":
                        return tab.click(what)
                    tab.js(f"document.querySelector({json.dumps(what)}).focus()")
                    tab.key("Enter")

                go(name)
                tab.until("Boolean(document.querySelector('#openings .only'))")
                self.assertRegex(tab.text("#openings .only"), "^Only the jobs at Irkdale Hospital\\. Show everybody again$")
                self.assertIn("Only the jobs at Irkdale Hospital.", tab.text("#board-went"), "and it is said aloud")
                self.assertEqual((self.count(tab), self.jobs(tab)), (["Fits your titles 2 jobs", "Close to your titles 1 job"], ["Staff Nurse at Irkdale Hospital", "Bank Staff Nurse at Irkdale Hospital"]))
                self.assertEqual(tab.js("[...document.querySelectorAll('.names summary')].map(e => e.textContent)"), ["Registered Nurse, 1 job"])
                self.assertEqual((tab.js(f"document.querySelector({json.dumps(name)}).ariaPressed"), tab.js("document.querySelectorAll('#openings .out').length")), ("true", 0))
                top = self.top(tab, "#openings .only")
                self.assertTrue(tab.box(".top")["bottom"] <= top < height, "the list is on the screen")
                self.assertEqual(tab.focus(), "Show everybody again")
                go(self.key("all "))
                tab.until("!document.querySelector('#openings .only')")
                self.assertEqual((len(self.jobs(tab)), tab.focus()), (5, "Fits your titles 5 jobs"))
                tab.click(name)
                tab.until("Boolean(document.querySelector('#openings .only'))")
                tab.js(f"document.querySelector({json.dumps(name)}).scrollIntoView({{block: 'center'}})")
                at = self.top(tab, name)
                tab.click(name)   # the same name again
                tab.until("!document.querySelector('#openings .only')")
                self.assertAlmostEqual(self.top(tab, name), at, delta=1)
                self.assertEqual(tab.js("document.activeElement.dataset.who"), "Irkdale Hospital")

    def test_an_employer_without_a_close_name_or_without_a_fit(self):
        self.four.sites.jobs["nhs"] = [fake.nhs("Staff Nurse", "Hospital A"), fake.nhs("Registered Nurse", "Hospital B")]
        tab = self.open_board(person(ticks=["nhs"]))
        tab.click(self.key("who Hospital A"))
        tab.until("Boolean(document.querySelector('#openings .only'))")
        self.assertEqual(self.count(tab), ["Fits your titles 1 job"])
        tab.click(self.key("who Hospital B"))
        tab.until("document.querySelector('#openings .only').textContent.includes('Hospital B')")
        self.assertEqual(self.count(tab), ["Fits your titles 0 jobs", "Close to your titles 1 job"])
        self.assertIn("Nothing right now.", tab.text("#openings"))

    def test_what_was_opened_is_open_again_after_a_look_and_after_one_employer(self):
        tab = self.open_board(self.many())
        opened = """[...document.querySelectorAll('#openings details[open]')].map(e => e.dataset.key)"""
        for one in ("near Registered Nurse", "out title"):
            self.four.sites.jobs["nhs"].append(fake.nhs("Nurse Educator"))
        tab.click("#look-now")
        tab.until(LOOKED)
        for one in ("near Registered Nurse", "out title"):
            tab.click(f"{self.key(one)} > summary")
        tab.click(self.key("rest "))
        for act in (lambda: tab.click("#look-now"), lambda: (tab.click(self.key("who Hospital 01")), tab.until("Boolean(document.querySelector('#openings .only'))"), tab.click(self.key("all ")))):
            act()
            tab.until(f"{LOOKED} && !document.querySelector('#openings .only') && document.querySelectorAll('#openings .found').length > 0")
            self.assertEqual((tab.js(opened), len(self.jobs(tab))), (["near Registered Nurse", "out title"], 12))
        self.assertEqual(tab.focus(), "Fits your titles 12 jobs")
        tab.click(f"{self.key('near Registered Nurse')} > summary")   # and what was closed stays closed
        tab.click("#look-now")
        tab.until(f"{LOOKED} && document.querySelectorAll('#openings .found').length > 0")
        self.assertEqual(tab.js(opened), ["out title"])

    def test_the_first_names_and_one_press_for_the_others(self):
        tab = self.open_board(self.many(14, 0))
        self.assertEqual((tab.js("document.querySelectorAll('#who [data-who]').length"), tab.text(self.key("names "))), (10, "Show the other 4"))
        tab.click(self.key("names "))
        tab.until("document.querySelectorAll('#who [data-who]').length === 14")
        self.assertEqual(tab.js("document.activeElement.dataset.who"), "Hospital 10")

    def test_the_links_are_the_ones_the_sites_gave(self):
        tab = self.open_board(person("omar"))
        said = tab.js("""[...document.querySelectorAll('#openings .found > li')].map(li => [li.querySelector('h3').textContent, li.querySelector('h3 a').href,
            [...li.querySelectorAll('.foot .hint a')].map(a => [a.textContent, a.href, a.ariaLabel])])""")
        himalayas = {job["applicationLink"]: job["guid"] for job in self.four.sites.jobs["himalayas"]}   # it wants its own link to apply
        jobicy = {job["url"]: job["url"] for job in self.four.sites.jobs["jobicy"]}
        self.assertEqual((len(said), {places[0][0] for *_, places in said}), (4, {"Himalayas", "Jobicy"}))
        for title, url, places in said:
            self.assertEqual({"Himalayas": himalayas, "Jobicy": jobicy}[places[0][0]][url], places[0][1])
            self.assertTrue(places[0][2].startswith(f"{places[0][0]}: {title} at "), "a list of links tells them apart")
        self.assertTrue(all(tab.js("[...document.querySelectorAll('#openings a')].map(a => a.protocol === 'https:' && a.target === '_blank' && a.rel === 'noopener noreferrer')")))


class Deciding(OnBoard):
    """The three buttons and the question after a no, with the same code as on Today."""

    def test_a_press_moves_a_job_and_it_is_gone_everywhere(self):
        tab = self.open_board(person())
        for n, choice, state, words in ((1, "apply", "Applying", "is in your tracker as Applying"), (2, "later", "Found", "is in your tracker as Found"), (3, "no", "Not for me", "so it stays away")):
            first = self.jobs(tab)[0]
            tab.click(f"#openings [data-choice={choice}]")
            tab.until(f"document.querySelectorAll('#openings .went').length === {n}")
            self.assertNotIn(first, self.jobs(tab))
            self.assertIn(words, tab.text(f"#openings .found > li:nth-child({n})"))
            self.assertIn(words, tab.text("#board-went"), "and it is said aloud")
            self.assertEqual(self.rows()[-1]["State"], state)
            self.rest()
        self.assertEqual(self.count(tab)[0], "Fits your titles 2 jobs")
        self.to(tab, "today")
        tab.until("document.querySelectorAll('#list .went').length === 3")
        self.assertEqual(tab.js("document.querySelectorAll('#list .jobs h3').length"), 2)
        tab.click("#list [data-choice=back]")   # and the other way round
        tab.until("document.querySelectorAll('#list .went').length === 2")
        self.to(tab, "tracker")
        tab.until("document.querySelectorAll('#tracker .board .card').length === 1")
        self.to(tab, "board")
        tab.until("document.querySelectorAll('#openings .went').length === 2")
        self.assertEqual(self.jobs(tab)[0], "Practice Nurse at Larkfield Surgery")
        self.quiet(tab)

    def test_the_buttons_are_quiet_ones_in_one_line(self):
        for width in (1280, 820, 375):
            tab = self.open_board(person(), width=width)
            tops = tab.js("[...document.querySelector('#openings .quick').children].map(e => [e.className, e.getBoundingClientRect().top])")
            self.assertEqual([name for name, _ in tops], ["link"] * 3)
            self.assertEqual(len({top for _, top in tops}), 1)

    def test_what_was_wrong_with_it(self):
        tab = self.open_board(person())
        tab.click("#openings [data-choice=no]")
        tab.until("Boolean(document.querySelector('#openings .wrong'))")
        self.assertEqual(tab.js("[...document.querySelectorAll('#openings .wrong .acts:first-of-type button')].map(e => e.textContent)"), [*form.WRONG.values(), "Just skip this job"])
        self.rest()
        tab.click("#openings [data-wrong=employer]")
        tab.until("document.querySelector('#rule').value === 'Don\\'t show jobs from the employer \"Larkfield Surgery\".'")
        self.assertIn("It would remember this", tab.text("#board-went"))
        tab.click("#openings [data-wrong=agree]")
        tab.until("Boolean(document.querySelector('#openings .ruled'))")
        self.assertEqual([rule.words for rule in self.desk.memory.rules.all(self.file_now())], ['Don\'t show jobs from the employer "Larkfield Surgery".'])
        self.rest()
        tab.click("#openings [data-wrong=unrule]")
        tab.until("!document.querySelector('#openings .ruled')")
        self.assertEqual(self.desk.memory.rules.all(self.file_now()), [])
        self.rest()
        tab.click("#openings [data-choice=back]")
        tab.until("!document.querySelector('#openings .went')")
        self.assertEqual((len(self.jobs(tab)), self.rows()), (5, []))

    def test_a_rule_that_takes_jobs_away_above_moves_nothing_under_the_mouse(self):
        self.four.sites.jobs["nhs"] = [fake.nhs(f"Staff Nurse, Ward {n}", "Hospital A", days=n) for n in range(1, 5)] + [
            fake.nhs("Practice Nurse", "Hospital A", days=6), *(fake.nhs("Staff Nurse", f"Hospital {n}", days=9) for n in range(12))]
        tab = self.open_board(person(ticks=["nhs"]), height=1300)
        tab.click(self.key("rest "))
        row = next(n for n, name in enumerate(self.jobs(tab), 1) if name.startswith("Practice Nurse"))
        self.assertGreater(row, 2)
        tab.click(f"#openings .found > li:nth-child({row}) [data-choice=no]")
        tab.until("Boolean(document.querySelector('#openings .wrong'))")
        self.rest()
        tab.click("#openings [data-wrong=employer]")
        tab.until("document.querySelector('#rule').value !== ''")
        tab.js("document.querySelector('#openings [data-wrong=agree]').scrollIntoView({block: 'center', behavior: 'instant'})")
        at = self.top(tab, "#openings .went")
        self.assertGreater(at, tab.box(".top")["bottom"], "all of it can be seen")
        tab.click("#openings [data-wrong=agree]")
        tab.until("Boolean(document.querySelector('#openings .ruled'))")
        self.assertTrue(tab.js("document.querySelector('#openings .found').firstChild.classList.contains('went')"), "everything above it is gone")
        self.assertAlmostEqual(self.top(tab, "#openings .went"), at, delta=1)

    def test_the_question_is_asked_on_one_page_at_a_time(self):
        """The box of the question is one, and the job can be on both pages. What is typed on one is never sent from the other."""
        tab = self.open_board(person())
        tab.click("#openings [data-choice=no]")
        tab.until("Boolean(document.querySelector('#openings .wrong'))")
        self.rest()
        tab.click("#openings [data-wrong=title]")
        tab.until("document.querySelector('#rule').value !== ''")
        self.to(tab, "today")
        tab.until("Boolean(document.querySelector('#list [data-wrong=open]'))")
        self.assertTrue(tab.js("document.querySelector('#openings').contains(document.querySelector('.wrong'))"), "looking at Today takes nothing away")
        tab.click("#list [data-wrong=open]")
        tab.until("Boolean(document.querySelector('#list .wrong'))")
        self.assertEqual(tab.js("[document.querySelectorAll('.wrong').length, document.querySelectorAll('#rule').length]"), [1, 1])
        tab.click("#list [data-wrong=pay]")
        tab.until("document.querySelector('#rule').value.startsWith('Skip jobs that pay')")
        self.to(tab, "board")
        tab.until("Boolean(document.querySelector('#openings [data-wrong=open]'))")
        self.to(tab, "today")
        tab.until("document.title === 'Today, Job desk'")
        self.assertTrue(tab.js("document.querySelector('#rule').value.startsWith('Skip jobs that pay')"))
        tab.click("#list [data-wrong=agree]")
        tab.until("Boolean(document.querySelector('#list .ruled'))")
        self.assertTrue((self.home / "pay_rules.md").exists(), "and what began with the pay stays apart")

    def test_with_the_keyboard_alone(self):
        tab = self.open_board(person())
        tab.js("document.querySelectorAll('#openings [data-choice=later]')[1].focus()")
        for again in (False, True):   # a key that is held down. Only the first one counts
            tab.ask("Input.dispatchKeyEvent", type="keyDown", key="Enter", code="Enter", windowsVirtualKeyCode=13, text="\r", autoRepeat=again)
            time.sleep(0.3)
        tab.ask("Input.dispatchKeyEvent", type="keyUp", key="Enter", code="Enter", windowsVirtualKeyCode=13)
        self.assertEqual(([row["State"] for row in self.rows()], tab.js("document.activeElement.ariaLabel")), (["Found"], "Take it back: Staff Nurse at Irkdale Hospital"))
        tab.key("Enter")
        tab.until("!document.querySelector('#openings .went')")
        self.assertEqual((self.rows(), tab.js("document.activeElement.ariaLabel")), ([], "I'll apply: Staff Nurse at Irkdale Hospital"))

    def test_a_double_click_decides_on_one_job_only(self):
        tab = self.open_board(person())
        tab.js("performance.now = () => 1000")   # the second click comes right away, however busy this computer is
        tab.js("document.querySelector('#openings [data-choice=no]').scrollIntoView({block: 'center', behavior: 'instant'})")
        at = tab.box("#openings [data-choice=no]")
        x, y = at["left"] + at["width"] / 2, at["top"] + at["height"] / 2
        tab.click("#openings [data-choice=no]")
        tab.until("document.querySelectorAll('#openings .went').length === 1")
        tab.js(f"scrollBy({{top: (b => b.top + b.height / 2)(document.querySelector('#openings [data-choice=no]').getBoundingClientRect()) - {y}, behavior: 'instant'}})")
        self.assertIn("Not for me: ", tab.js(f"document.elementFromPoint({x}, {y}).ariaLabel"), "the next job is under the mouse")
        for press in (True, False):
            tab._mouse("mousePressed" if press else "mouseReleased", x, y, press)
        time.sleep(0.3)
        self.assertEqual(len(self.rows()), 1)

    def test_a_press_that_cant_be_saved_is_said_beside_the_button(self):
        tab, port = self.open_board(person()), self.desk.server_port
        self.stop(self.desk)
        tab.click("#openings [data-choice=apply]")
        tab.until("document.querySelector('#openings li .bad')?.textContent === 'Nothing is saved. The desk is not running. Start it again, and press again.'")
        self.desk = self.start(port)
        (self.home / "tracker.csv").write_text("Employer,Title,State\nPellbrook Care,Driver,Offer\n", encoding="utf-8")
        tab.click("#openings [data-choice=apply]")
        tab.until("document.querySelector('#openings li .bad')?.textContent.includes('was changed by something else')")
        self.rest()
        tab.click("#openings [data-choice=apply]")
        tab.until("Boolean(document.querySelector('#openings .went'))")
        self.assertEqual(len(self.rows()), 2)

    def test_an_answer_that_comes_late_does_not_bring_a_job_back(self):
        """Somebody comes to the page and presses before the desk has sent the list once more."""
        tab = self.open_board(person())
        tab.js("""const real = fetch; window.fetch = (what, ...more) => what !== 'board' || window.answer ? real(what, ...more)
            : real(what, ...more).then(old => new Promise(done => { window.answer = () => done(old); }))""")
        self.to(tab, "today")
        self.to(tab, "board")
        tab.until("Boolean(window.answer)")
        tab.click("#openings [data-choice=apply]")
        tab.until("document.querySelectorAll('#openings .went').length === 1")
        tab.js("answer()")
        time.sleep(0.2)
        self.assertEqual(tab.js("document.querySelectorAll('#openings .went').length"), 1)

    def test_what_was_opened_stays_open_and_no_click_is_lost(self):
        """A new list arrives while the mouse is down on something in the old one."""
        self.four.sites.jobs["nhs"] += [fake.nhs("Staff Nurse", days=n, closes=9) for n in (3, 4)]
        tab = self.open_board(person())
        for one in ("near Registered Nurse", "out title"):
            tab.click(f"{self.key(one)} > summary")
        tab.click("#openings [data-key^='also '] summary")
        real = self.desk.decide

        def slowly(*words):
            time.sleep(0.4)
            return real(*words)

        with mock.patch.object(self.desk, "decide", slowly):
            tab.click("#openings .found > li:last-child [data-choice=later]")
            tab.click(f"{self.key('out place')} > summary", 0.8)   # the answer comes in between
            tab.until("document.querySelectorAll('#openings .went').length === 1")
        self.assertEqual(tab.js("[...document.querySelectorAll('#openings details[open]')].map(e => e.dataset.key.split(' ').slice(0, 2).join(' '))"),
                         ["also nhs", "near Registered", "out place", "out title"])
        self.assertIn("Leeds is about", tab.text(self.key("out place")))


class Long(OnBoard):
    """Real boards are long: 81 jobs that fit a teacher in Leeds, 35 that come close, and 7,822 that were ruled out."""

    def teacher(self) -> dict:
        schools = [f"School {n:03}" for n in range(116)]
        self.four.sites.page["teaching"] = 2000
        self.four.sites.jobs["teaching"] = [
            *[fake.teaching("Primary Teacher", school, days=n % 30, text="") for n, school in enumerate(schools[:81])],
            *[fake.teaching(("Class Teacher", "KS1 Teacher", "KS2 Teacher")[n % 3], school, days=n % 30, text="") for n, school in enumerate(schools[81:])],
            *[fake.teaching(f"Caretaker {n}", f"School {n % 900}", days=n % 60, text="") for n in range(7822)]]
        return person(**TEACHER, ticks=["teaching"])

    def test_a_real_board_is_quick_and_nothing_jumps(self):
        tab = self.open_board(self.teacher())
        self.assertRegex(tab.text("#board-state"), r"1 job site sent 7,938 jobs\. 81 fit your titles and 35 come close\.$")
        self.assertEqual((self.count(tab), tab.text(self.key("rest "))), (["Fits your titles 81 jobs", "Close to your titles 35 jobs"], "Show the other 76"))
        self.assertLess(tab.js("document.querySelectorAll('#openings *').length"), 400, "what is folded away is not made before somebody opens it")
        fifth = "#openings .found > li:nth-child(5)"
        tab.js(f"document.querySelector({json.dumps(self.key('rest '))}).scrollIntoView({{block: 'center'}})")
        at = self.top(tab, fifth)
        took = tab.js(f"(e => {{ const t = performance.now(); e.click(); document.body.offsetHeight; return performance.now() - t; }})(document.querySelector({json.dumps(self.key('rest '))}))")
        self.assertLess(took, QUICK, "Show the other 76")
        self.assertEqual(len(self.jobs(tab)), 81)
        self.assertAlmostEqual(self.top(tab, fifth), at, delta=1)
        far = "#openings .found > li:nth-child(60)"   # deep in the list
        tab.js(f"document.querySelector('{far} [data-choice=no]').scrollIntoView({{block: 'center'}})")
        at = self.top(tab, far)
        tab.click(f"{far} [data-choice=no]")
        tab.until("Boolean(document.querySelector('#openings .wrong'))")
        self.assertAlmostEqual(self.top(tab, far), at, delta=1, msg="a job that was decided on stays where it was")
        self.to(tab, "today")
        tab.until("document.title === 'Today, Job desk'")
        self.to(tab, "board")
        tab.until("document.title === 'Job board, Job desk'")
        self.assertEqual(len(self.jobs(tab)), 80, "they are still all there when somebody comes back")
        took = tab.js(f"(e => {{ const t = performance.now(); e.click(); document.body.offsetHeight; return performance.now() - t; }})(document.querySelector('{self.key('out title')} > summary'))")
        self.assertLess(took, QUICK, "what was ruled out")
        self.assertEqual(tab.js(f"document.querySelectorAll('{self.key('out title')} li').length"), 101)
        self.assertIn("And 7,722 more.", tab.text(self.key("out title")))
        took = tab.js("(e => { const t = performance.now(); e.click(); document.body.offsetHeight; return performance.now() - t; })(document.querySelector('#who [data-who]'))")
        self.assertLess(took, QUICK, "only one employer")
        self.quiet(tab)

    def test_a_tick_far_away_from_the_list_moves_nothing_under_the_mouse(self):
        for width, height in ((1280, 900), (375, 812)):
            with self.subTest(width):
                tab = self.open_board(person(), width=width, height=height)
                tab.js(f"document.querySelector({json.dumps(self.key('nhs'))}).scrollIntoView({{block: 'center'}})")
                at = self.top(tab, self.key("nhs"))
                tab.click(self.key("nhs"))
                tab.until("document.querySelector('#tick-says').textContent !== ''")
                self.assertAlmostEqual(self.top(tab, self.key("nhs")), at, delta=1)

    def test_long_words_arabic_and_anything_else_are_only_words(self):
        long = "Donaudampfschifffahrtsgesellschaft" * 5
        self.four.sites.jobs["nhs"] = [
            fake.nhs(f"Staff Nurse {long}", long, days=1), fake.nhs(f"Staff Nurse {NASTY}", NASTY, days=2, url="javascript:document.title='broken'"),
            fake.nhs(f"Registered Nurse {long}", f"{long} two", days=3), fake.nhs(f"{ARABIC} Staff Nurse", ARABIC, days=4), fake.nhs(f"Nurse Cook {long}", long), fake.nhs(f"Nurse Cook {NASTY}", NASTY)]
        tab = self.open_board(person(ticks=["nhs"]))
        tab.js("document.querySelectorAll('#openings details, .where details').forEach(box => { box.open = true; })")
        tab.until("document.querySelectorAll('#openings ol').length === 3")
        tab.click("#openings [data-choice=no]")
        tab.until("Boolean(document.querySelector('#openings .wrong'))")
        self.rest()
        tab.click("#openings [data-wrong=title]")
        tab.until("document.querySelector('.offer')?.hidden === false")
        for width in (320, 375, 768, 1024, 1280):
            for scheme in ("light", "dark"):
                tab.size(width)
                tab.look(scheme)
                self.assertLessEqual(tab.sideways(), 0, (width, scheme))
                self.assertEqual(tab.js("""[...document.querySelectorAll('.board-cols > * *')].filter(e => e.checkVisibility() &&
                    e.getBoundingClientRect().right > e.closest('.board-cols > *').getBoundingClientRect().right + 1).length"""), 0, (width, scheme))
        self.assertEqual((tab.js("document.querySelectorAll('main img, main script').length"), tab.js("document.title")), (0, "Job board, Job desk"))
        self.assertEqual(tab.js("[...document.querySelectorAll('#openings a')].filter(a => a.protocol !== 'https:').length"), 0)
        way = lambda what: tab.js(f"getComputedStyle([...document.querySelectorAll('{what}')].find(e => e.textContent.includes('\\u0645'))).direction")
        self.assertEqual((way("#openings .who"), way("#who button")), ("rtl", "rtl"), "on its own it runs its own way")
        tab.size(1280)
        tab.click(self.key(f"who {ARABIC}"))
        tab.until("Boolean(document.querySelector('#openings .only'))")
        self.assertEqual(tab.js("getComputedStyle(document.querySelector('.only')).direction"), "ltr")
        self.quiet(tab)

    def test_five_parts_in_one_line_on_a_phone(self):
        tab = self.open_board(person(), width=375, height=812)
        self.assertEqual(tab.js("[...document.querySelectorAll('.top nav a')].map(e => e.textContent)"), ["Set up", "Today", "Job board", "Tracker", "Memory"])
        self.assertEqual(tab.js("new Set([...document.querySelectorAll('.top nav a')].map(e => e.getBoundingClientRect().top)).size"), 1)
        self.assertLess(self.top(tab, "#where"), self.top(tab, "#openings"), "the sites come before the jobs on a small screen")
        self.assertLess(self.top(tab, "#openings"), self.top(tab, "#hiring"))
        self.assertLessEqual(tab.sideways(), 0)

    def test_everything_has_a_name_a_screen_reader_can_say(self):
        tab = self.open_board(person())
        tab.js("document.querySelectorAll('#openings details').forEach(box => { box.open = true; })")
        tab.until("document.querySelectorAll('#openings ol').length > 4")
        named = {}
        for node in tab.ask("Accessibility.getFullAXTree")["nodes"]:
            role, name = node.get("role", {}).get("value"), node.get("name", {}).get("value", "").strip()
            if role in ("button", "link", "heading", "checkbox", "complementary", "DisclosureTriangle"):
                named.setdefault(role, []).append(name)
        self.assertEqual({role for role, names in named.items() if "" in names}, set())
        self.assertLessEqual({"Where it looks", "Who is hiring"}, set(named["complementary"]))
        self.assertIn("Job board", named["heading"])
        self.assertTrue(named["checkbox"][0].startswith("NHS Jobs"))
        buttons = [name for name in named["button"] if name.startswith(tuple(f"{words}: " for words in form.DECISIONS.values()))]
        self.assertEqual((len(buttons), len(set(buttons))), (21, 21), "no two buttons sound the same")
        self.assertIn("Health care in England and Wales", tab.js("document.getElementById(document.querySelector('#sites input').getAttribute('aria-describedby')).textContent"))

    def test_with_the_keyboard_alone(self):
        """Every press on the page can be reached, seen and made, in a wide window and in one as narrow as a phone."""
        for width, height in ((1280, 900), (375, 812)):
            with self.subTest(width):
                self.four.sites.asked.clear()
                self.file.unlink(missing_ok=True)
                (self.home / board.FILE).unlink(missing_ok=True)
                self.desk.looking.heard.clear()
                tab, order = self.open_board(person(), look=False, width=width, height=height), []
                for _ in range(90):
                    tab.key("Tab")
                    order.append(tab.js("document.activeElement.ariaLabel || document.activeElement.dataset.key || document.activeElement.textContent.trim()"))
                    self.assertTrue(tab.js(SEEN), f"{order[-1]} has the focus and can't be seen")
                    if order[-1] == "Look now":
                        tab.key("Enter")
                        tab.until(LOOKED)
                    elif order[-1].startswith(("Registered Nurse, 1 job", "Not one of your titles: ", "Left out, because", "Links and credits")):
                        tab.key("Enter")
                        tab.until("document.activeElement.parentElement.open")
                    elif order[-1] == "who Larkfield Surgery":   # the last one
                        break
                for wanted in ("Look now", "nhs", "teaching", "arbeitnow", "Practice Nurse at Larkfield Surgery", "NHS Jobs: Practice Nurse at Larkfield Surgery",
                               "Not for me: Bank Staff Nurse at Irkdale Hospital", "Registered Nurse, 1 job", "name Registered Nurse", "Later: Registered Nurse, Stroke Ward at Irkdale Hospital",
                               next(one["name"] for one in self.desk.board()["out"] if one["because"] == "title"), "who Irkdale Hospital"):
                    self.assertIn(wanted, order)


class FirstQuestion(OnBoard):
    """Do you have employers in mind? The first thing in Set up."""

    def folded(self, tab: chrome.Tab) -> bool:
        return not tab.js("document.querySelector('#employer').checkVisibility()")

    def mind(self, tab: chrome.Tab) -> str:
        return tab.js("document.querySelector('[name=\"search.mind\"]:checked').value")

    def test_it_comes_first_and_says_what_each_answer_does(self):
        tab = self.visit(answers("grace"))
        self.assertEqual(tab.js("document.querySelector('#form h2').textContent"), "Do you have employers in mind?")
        self.assertEqual(tab.js("[...document.querySelectorAll('.pick label')].map(e => [e.querySelector('input').value, e.children[1].firstChild.textContent, e.querySelector('span span').textContent])"),
                         [[value, *words] for value, words in form.MINDS.items()])
        self.assertEqual((self.mind(tab), self.folded(tab)), ("yes", False), "somebody who saved before this question named the employers")
        self.assertEqual(self.mind(self.browser_page_with_nothing()), "yes")

    def browser_page_with_nothing(self) -> chrome.Tab:
        self.file.unlink()
        return self.visit()

    def test_the_answer_changes_the_panel_and_part_six_at_once(self):
        tab = self.visit(answers("grace", employers=fake_boards.ALL[1:2]))
        tab.click("[name='search.mind'][value='no']")
        self.says(tab, "Whose jobs it reads", "Nobody by name. It asks the job sites you ticked, NHS Jobs and Arbeitnow")
        shown = self.panel(tab)
        self.assertIn("NHS Jobs gets your titles, the names close to them, Manchester, England and 10 miles. Arbeitnow gets nothing about you.", shown["Leaves your computer"])
        self.assertEqual(shown["Never goes to a job site"], "Your name, your pay, your private answers, your tracker and your memory.")
        self.assertTrue(self.folded(tab))
        self.assertIn(form.FOLDED["employers"]["no"], tab.text("[data-folds] summary"))
        tab.click("[data-folds] summary")
        self.assertFalse(self.folded(tab), "it can be opened")
        tab.write("#name", "Ada")
        self.says(tab, "It looks for", "Staff Nurse")
        time.sleep(0.3)
        self.assertFalse(self.folded(tab), "and it stays open when something else changes")
        tab.click("[name='search.mind'][value='both']")
        self.says(tab, "Whose jobs it reads", "The one employer you follow, and the job sites you ticked")
        self.assertEqual((self.folded(tab), tab.js("document.querySelector('[data-folds] summary').checkVisibility()")), (False, False))
        tab.click("[name='search.mind'][value='yes']")
        self.says(tab, "Whose jobs it reads", "It does not search anywhere else.")
        self.assertNotIn("Never goes to a job site", self.panel(tab))
        self.quiet(tab)

    def test_it_is_saved_and_there_the_next_time(self):
        tab = self.visit(answers("grace", employers=fake_boards.ALL[1:2]))
        tab.click("[name='search.mind'][value='no']")
        tab.until("document.querySelector('#state').textContent.startsWith('You have changes')")
        self.save_and_wait(tab)
        self.assertEqual(self.file_now(), self.with_mind(answers("grace", employers=fake_boards.ALL[1:2]), "no"), "the employers stay on the list for later")
        again = self.visit()
        self.assertEqual((self.mind(again), self.folded(again), again.text("#state")), ("no", True, "These are your saved answers."))
        self.assertEqual(self.four.sites.asked, [], "a save asks nobody")

    def test_with_the_keyboard_alone(self):
        for width, height in ((1280, 900), (375, 812)):
            with self.subTest(width):
                tab, order = self.visit(answers("grace"), width=width, height=height), []
                while not order or order[-1] not in ("Shape my desk", "folded"):
                    tab.key("Tab")
                    order.append(tab.js("document.activeElement.closest('summary') ? 'folded' : document.activeElement.name || document.activeElement.textContent.trim() || document.activeElement.id"))
                    self.assertTrue(tab.js(SEEN), order[-1])
                    if order[-1] == "search.mind":
                        tab.key("ArrowDown")
                        self.assertEqual(self.mind(tab), "no")
                        self.says(tab, "Whose jobs it reads", "Nobody by name.")
                self.assertEqual((order[-1], order.count("search.mind"), self.folded(tab)), ("folded", 1, True), "the fold is where part 6 was, and nothing in it is reached")
                tab.key("Enter")
                tab.key("Tab")
                self.assertEqual(tab.focus(), "employer")

    def test_an_address_that_needs_another_look_opens_the_fold(self):
        tab = self.visit(answers("grace"))
        tab.write("#employer", "https://jobs.lever.co/nobody")
        tab.click("[name='search.mind'][value='no']")   # leaving the field asks about the address, and the answer folds it away
        tab.until("document.getElementById('bad-employers').textContent.includes('nobody')")
        tab.until("document.querySelector('#employer').checkVisibility()")
        tab.click(BUTTON)
        tab.until("document.querySelector('#state').textContent.startsWith('Nothing is saved yet.')")
        self.assertEqual(tab.focus(), "employer")

    def test_long_words_fit_at_every_width_in_light_and_dark(self):
        long = "Donaudampfschifffahrtsgesellschaft" * 5
        tab = self.visit(answers("grace", work={"titles": [long]}, place={"city": long}) | {"search": {"mind": "no"}})
        for width in (320, 375, 768, 1280):
            for scheme in ("light", "dark"):
                tab.size(width)
                tab.look(scheme)
                self.assertLessEqual(tab.sideways(), 0, (width, scheme))


class TodayWithSites(OnBoard):
    """Today for somebody whose field is searched, and for somebody who names the employers."""

    def open_today(self, me: dict, press: bool = True) -> chrome.Tab:
        profile.save(me, self.file)
        tab = self.browser.tab()
        tab.go(self.desk.url + "#today")
        tab.until("document.querySelector('#list').children.length > 0 && document.querySelector('#state').textContent !== ''")
        if press:
            tab.click("#read")
            tab.until(READ)
        return tab

    def test_it_says_whom_it_asks_and_where_each_job_was_found(self):
        tab = self.open_today(person("omar", mind="both", employers=fake_boards.ALL))
        tab.click(".how-list summary")
        self.assertIn("One press asks the employers you follow and the job sites you ticked. What fits best comes first", tab.text("[data-view=today] .lead"))
        words = tab.text("#list")
        self.assertIn("Found on the employer's own job page.", words)
        self.assertRegex(words, r"Updated \d+ \w+ \d{4}, yesterday\. Found on Himalayas\.")
        self.assertIn("Himalayas: Senior Accountant at Tidewell Software", tab.js("[...document.querySelectorAll('#list .hint a')].map(a => a.ariaLabel)"))
        self.assertEqual(tab.js("[...document.querySelectorAll('#sources a')].map(a => a.textContent)"), ["Thornwick Foods", "Pellbrook", "Harrowmere", "Quillmarsh Hotels", "Himalayas", "Jobicy"])
        self.assertIn("4 jobs", tab.text("#sources"))
        self.quiet(tab)

    def test_one_line_leads_to_the_board_when_more_fits(self):
        tab = self.open_today(person(reader={"jobs_per_day": 2}))
        self.assertIn("3 more jobs that fit are on the Job board. 2 jobs there come close to your titles by name.", tab.text("#list .elsewhere"))
        tab.click("#list .elsewhere a")
        tab.until("document.title === 'Job board, Job desk' && document.querySelectorAll('#openings .found > li').length > 0")
        self.assertEqual(len(self.jobs(tab)), 5)

    def test_when_the_reason_is_on_the_board_the_way_leads_there(self):
        tab = self.open_today(person(ticks=[]), press=False)
        self.assertIn("No job site is ticked on the Job board", tab.text("#list"))
        self.assertEqual(tab.text("#list .back"), "Go to the Job board")
        tab.click("#list .back a")
        tab.until("document.title === 'Job board, Job desk'")

    def test_for_somebody_who_names_the_employers_it_is_as_before(self):
        tab = self.open_today(person(mind="both", employers=fake_boards.ALL), press=False)
        tab.click(".how-list summary")
        self.assertIn("job sites you ticked", tab.text("[data-view=today] .lead"))
        profile.save(profile.load(answers("sam", employers=fake_boards.ALL)), self.file)
        tab.click("#read")
        tab.until(READ)
        html = (test_page.ROOT / "page" / "index.html").read_text(encoding="utf-8")
        self.assertIn(tab.text("[data-view=today] .lead"), html, "the words that were there before the job sites")
        self.assertEqual(tab.js("document.querySelectorAll('#sources a').length"), 4)
        self.assertNotRegex(tab.text("[data-view=today]"), "Found on|Job board|job site")
        self.assertEqual(self.four.sites.asked, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
