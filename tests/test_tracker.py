"""Checks every promise the tracker makes, for free: the file, the moves, and what Today does with a job that is in it. It needs
Python and nothing else.

    python tests/test_tracker.py
    python tests/test_tracker.py Sheet      one group

Every test has a folder of its own that is thrown away, so nobody's real tracker is touched."""
import contextlib
import csv
import datetime
import io
import json
import random
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import test_page
import demo_page
import fake_boards
from desk import day, form, profile, server, tracker
from test_page import answers

HEAD = "Employer,Title,State,What is due,Due,Proof,Proof day,Where the proof is,Why closed,Pay,Place,Kind,Link,Added"
ARABIC = "\u0645\u0643\u062a\u0628\u0629 \u0627\u0644\u0641\u0644\u0648\u0643\u0629 \u0627\u0644\u0632\u0631\u0642\u0627\u0621"   # the blue felucca library
REAL = day.now
NASTY = ("=1+1", "+1", "-1", "@SUM(A1)", "\t=1", "\r=1", "\n=1", '=HYPERLINK("https://example.org","press")', "=cmd|' /C calc'!A0", "Cook;=1+1",
         "Cook,=1+1", "Cook, =1+1", 'Cook;"=1+1"', "'=1", "''=1", ";;-1", " =1", "\uff1d1", "Cook\t@1", "a,b;c", "'", "'quoted'", '"', "Cook - Nights",
         "1-2", "", "caf\u00e9", ARABIC)


def on(days: int):
    """The desk on another day."""
    return mock.patch.object(day, "now", lambda: REAL() + datetime.timedelta(days))


def said(days: int) -> str:
    return day.on(REAL().date() + datetime.timedelta(days))


def job(title: str = "Cook", employer: str = "Thornwick Foods", **more) -> dict:
    """What Today knows about a job."""
    number = abs(hash((title, employer))) % 10 ** 6
    return {"employer": employer, "title": title, "kind": "Full time", "place": "On site in Manchester", "pays": "\u00a330,000 a year",
            "url": f"https://jobs.lever.co/{re.sub('[^a-z]', '', employer.lower()) or 'someone'}/{number}", "board": "", "key": str(number)} | more


class Alone(unittest.TestCase):
    """The tracker in a folder of its own, without a page."""

    def setUp(self):
        self.home = Path(tempfile.mkdtemp(dir=test_page.THROWAWAY.name))
        self.tracker, self.file = tracker.Tracker(self.home), self.home / "tracker.csv"

    def mark(self) -> str:
        return profile.mark(profile.read(self.file))

    def add(self, choice: str = "apply", **more) -> str:
        return self.tracker.add(job(**more), choice, self.mark())

    def change(self, row: int, state: str, *more, **and_more) -> str:
        return self.tracker.change(row, self.mark(), state, *more, **and_more)

    def write(self, words: str, how: str = "utf-8") -> None:
        self.file.write_bytes(words.encode(how))

    def rows(self) -> list[dict]:
        """The file the way a spreadsheet reads it."""
        return list(csv.DictReader(io.StringIO(self.file.read_bytes().decode("utf-8-sig"), newline="")))

    def cards(self, view: dict | None = None) -> dict:
        """{state: the cards under it}"""
        return {one["name"]: one["jobs"] for one in (view or self.tracker.view())["states"]}

    def card(self, row: int = 0) -> dict:
        return next(one for jobs in self.cards().values() for one in jobs if one["row"] == row)

    def refused(self, act, *words, **more) -> str:
        """Nothing was written, and this is what was said."""
        before = profile.read(self.file)
        with self.assertRaises(tracker.Refused) as no:
            act(*words, **more)
        self.assertEqual(profile.read(self.file), before)
        self.assertRegex(str(no.exception), "^Nothing is saved")
        return str(no.exception)


class Sheet(Alone):
    """tracker.csv in a spreadsheet, and changed by hand."""

    def test_it_is_one_plain_file_with_a_row_for_each_job(self):
        self.add(title="Cook")
        self.add("later", title="Baker, Nights", employer=ARABIC)
        self.add("no", title="Waiter", pays="")
        raw = self.file.read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"), "without this mark a spreadsheet garbles every letter that is not English")
        self.assertEqual(raw.decode("utf-8-sig").split("\r\n")[0], HEAD)
        rows = self.rows()
        self.assertEqual([(r["Employer"], r["Title"], r["State"], r["What is due"], r["Due"], r["Pay"], r["Added"]) for r in rows], [
            ("Thornwick Foods", "Cook", "Applying", "Send the application", said(1), "\u00a330,000 a year", said(0)),
            (ARABIC, "Baker, Nights", "Found", "Decide", said(3), "\u00a330,000 a year", said(0)),
            ("Thornwick Foods", "Waiter", "Not for me", "", "", "Not posted", said(0))])
        self.assertEqual({len(row) for row in rows}, {14})
        self.assertEqual([p.name for p in self.home.iterdir()], ["tracker.csv"], "no half a file is left behind")

    def test_nothing_in_a_posting_can_act_in_a_spreadsheet(self):
        """Also in one that starts a new cell at a semicolon or a tab. The page still shows the same words."""
        letters, chance = "=+-@;,\t'\" a1\n\uff1d", random.Random(4)
        for words in [*NASTY, *("".join(chance.choices(letters, k=chance.randint(1, 9))) for _ in range(3000))]:
            cell = tracker.guarded(words)
            self.assertEqual(tracker.unguarded(cell), words)
            for piece in re.split("[,;\t\r\n]", cell):
                self.assertNotRegex(piece, '^[ "]*[=+\\-@\uff1d\uff0b\uff0d\uff20]', repr(words))
            self.assertNotRegex(cell, "^[\t\r\n]", repr(words))
        for words in NASTY:
            with self.subTest(words):
                self.file.unlink(missing_ok=True)
                self.add(title=words or "Cook", employer=words, place=words, pays=words)
                self.change(0, "Applied", words)
                shown, card = " ".join(words.split()), self.card()
                self.assertEqual((card["employer"], card["title"], card["answers"]["Applied"]), (shown, shown or "Cook", shown))
                for cell in self.file.read_bytes().decode("utf-8-sig").replace("\r\n", ",").split(","):
                    self.assertNotRegex(cell, '^[ "]*[=+@]')

    def test_a_row_added_or_changed_by_hand_shows_up(self):
        self.add(title="Cook")
        self.file.write_bytes(self.file.read_bytes().replace(b"Applying", b"interview") + "Pellbrook Care,Driver\r\nThornwick Foods,Porter,applied\r\n".encode())
        cards = self.cards()
        self.assertEqual([one["title"] for one in cards["Interview"]], ["Cook"])
        self.assertEqual([one["job"] for one in cards["Found"]], ["Driver at Pellbrook Care"], "without a state it is only found")
        self.assertEqual([(one["title"], one["proof"]) for one in cards["Applied"]], [("Porter", "You wrote Applied in the file yourself.")])
        self.change(1, "Applying")
        self.assertEqual(self.rows()[1]["Due"], said(1), "and it can be moved like any other")

    def test_a_column_the_desk_does_not_know_is_kept(self):
        self.write("Contact,Title,state , Employer,,Title\nAsk for Noor,Cook,Found,Thornwick Foods,a note,second\nx,Baker,Found,Pellbrook,,\n")
        self.change(0, "Applied", "their page says thanks")
        self.add(title="Waiter")
        rows = self.rows()
        self.assertEqual([row["Contact"] for row in rows], ["Ask for Noor", "x", ""])
        self.assertIn("Ask for Noor,Cook,Applied,Thornwick Foods,a note,second,", self.file.read_text(encoding="utf-8-sig"))
        self.assertEqual(self.card(0)["proof"], f"On {said(0)} you said that you applied: their page says thanks.")

    def test_a_spreadsheet_may_save_it_its_own_way(self):
        """With semicolons, without the mark at the start, with its own way to write a day, and with empty lines."""
        due = REAL().date() + datetime.timedelta(5)
        for sep in ",;\t":
            for written in (f"{due.day}-{due:%b-%y}", due.isoformat(), f"{due.isoformat()} 00:00:00", f"{day.MONTHS[due.month - 1]} {due.day}, {due.year}"):
                with self.subTest(sep=sep, written=written):
                    table = [["Employer", "Title", "State", "What is due", "Due"], [ARABIC, "Cook; Baker, Nights\t", "Applying", "Call them", written], [""] * 5, []]
                    words = io.StringIO()
                    csv.writer(words, delimiter=sep).writerows(table)
                    self.write(words.getvalue())
                    view = self.tracker.view()
                    self.assertNotIn("broken", view)
                    self.assertEqual((view["due"][0]["day"], view["notes"]), (f"In 5 days, {day.on(due)}", []))
                    self.change(0, "Offer")
                    self.assertEqual(self.file.read_bytes().decode("utf-8-sig").splitlines()[0].count(sep), 4, "it stays the kind of file it was")
                    self.assertEqual(self.card()["employer"], ARABIC)

    def test_every_way_to_write_a_day(self):
        want = datetime.date(2027, 1, 24)
        for words in ("24 January 2027", "24-Jan-27", "24 jan 2027", "2027-01-24", "2027/1/24", "1/24/2027", "24/01/2027", "24.1.2027", "January 24, 2027",
                      "Jan 24 2027", "24. January 2027", "2027-01-24T00:00:00"):
            self.assertEqual(tracker.day_of(words), want, words)
        self.assertEqual((tracker.day_of("  "), tracker.day_of("5/5/2027")), (None, datetime.date(2027, 5, 5)))
        for words, why in (("3/4/2027", "which number .* is the month"), ("soon", "can't read the day"), ("31 February 2027", "can't read the day"),
                           ("24 Ja 2027", "can't read the day"), ("0/0/00", "can't read the day")):
            with self.assertRaisesRegex(profile.BadAnswer, why):
                tracker.day_of(words)

    def test_a_row_it_cant_read_gets_a_sentence_and_stays(self):
        by_hand = ("Employer,Title,State\nThornwick Foods,Cook,Found\nPellbrook Care,Driver,Aplied\n,,Offer\nSmith, Jones and Co,Porter,Found\n"
                   "Harrowmere,Binder,Maybe\n")
        self.write(by_hand)
        view = self.tracker.view()
        self.assertEqual([one["title"] for jobs in self.cards(view).values() for one in jobs], ["Cook"])
        self.assertEqual(len(view["notes"]), 4)
        for n, words in enumerate(("Row 3 .*Aplied.*did you mean Applied", "Row 4 .*names no employer and no job", "Row 5 .*more cells .*a comma that needs quote marks",
                                   "Row 6 .*Maybe.*pick from Found, Applying")):
            self.assertRegex(view["notes"][n], words)
            self.assertIn("stays in the file as it is", view["notes"][n])
        self.write(by_hand.replace("Smith, Jones", "Smith Jones"))
        self.change(0, "Closed", "too far")
        text = self.file.read_text(encoding="utf-8-sig")
        for row in ("Pellbrook Care,Driver,Aplied", ",,Offer", "Harrowmere,Binder,Maybe"):
            self.assertIn(f"\n{row}", text, "the desk wrote the file, and the row is still there")
        self.assertIn("can't read", self.refused(self.change, 0, "Found", "", "Call", "next week"))

    def test_a_row_with_too_many_cells_never_slides_into_new_columns(self):
        self.write("Employer,Title,State\nThornwick Foods,Cook,Found\nSmith, Jones and Co,Porter,Found\n")
        self.assertIn("Fix that row first", self.refused(self.change, 0, "Applied"))
        self.assertIn("Fix that row first", self.refused(self.add, title="Baker"))
        self.assertEqual([one["title"] for one in self.cards()["Found"]], ["Cook"])

    def test_a_day_it_cant_read_is_said_and_stays_until_there_is_a_new_one(self):
        self.write("Employer,Title,State,What is due,Due\nThornwick Foods,Cook,Applying,Call them,3/4/2027\n")
        self.assertRegex(self.card()["notes"][0], "^Due: I can't tell which number")
        self.change(0, "Applying", "", "Call them again", "")
        self.assertEqual((self.rows()[0]["Due"], self.rows()[0]["What is due"]), ("3/4/2027", "Call them again"))
        self.change(0, "Applying", "", "Call them again", "2027-04-03")
        self.assertEqual((self.rows()[0]["Due"], self.card()["notes"]), ("3 April 2027", []))

    def test_long_words_typed_by_hand_are_not_cut_by_a_change_of_something_else(self):
        """The page shows the start of them, and pressing Save there must not make that all there is."""
        long = "They wrote back.\n" + "A long story. " * 60
        for state, name in (("Applied", "Where the proof is"), ("Closed", "Why closed")):
            words = io.StringIO()
            csv.writer(words).writerows([["Employer", "Title", "State", name, "What is due", "Due"], ["Thornwick Foods", "Cook", state, long, long, ""]])
            self.write(words.getvalue())
            card = self.card()
            self.assertLess(len(card["answers"][state]), 301)
            self.change(0, state, card["answers"][state], card["next"], "2027-02-01")
            self.assertEqual(self.rows()[0][name], long)

    def test_a_file_it_cant_use_is_explained_and_left_alone(self):
        for raw, words in ((f"Employer,Title,State\n{ARABIC},Cook,Found\n".encode("cp1256"), "save it as CSV UTF-8"), (b"", "is empty"), (b"\xef\xbb\xbf \r\n", "is empty"),
                           (b"Company,Job\nThornwick,Cook\n", "can't find Employer, Title and State"), (b"Thornwick Foods,Cook,Found\n", "names of the columns"),
                           (b'Employer,Title,State\nThornwick,Cook,Found\n"Smith,Baker,Found\nPellbrook,Driver,Found\n', "row that starts on line 3")):
            with self.subTest(words):
                self.file.write_bytes(raw)
                view = self.tracker.view()
                self.assertIn(words, view["broken"][0])
                self.assertNotIn("states", view)
                for act in (lambda: self.add(), lambda: self.change(0, "Offer"), lambda: self.tracker.off(0, self.mark()), lambda: self.tracker.undo(self.mark())):
                    self.assertIn("does not write over it", self.refused(act))

    def test_a_file_that_changed_is_not_written_over(self):
        self.add(title="Cook")
        old = self.mark()
        self.file.write_bytes(self.file.read_bytes() + b"Pellbrook Care,Driver,Offer\r\n")
        for act in (lambda: self.tracker.add(job("Baker"), "apply", old), lambda: self.tracker.change(0, old, "Applied"), lambda: self.tracker.off(0, old),
                    lambda: self.tracker.undo(old)):
            self.assertIn("was changed by something else", self.refused(act))
        self.assertIn("no change to take back", self.refused(self.tracker.undo, self.mark()), "taking back would lose the new row")
        self.change(0, "Applied")
        self.assertEqual([row["State"] for row in self.rows()], ["Applied", "Offer"])

    def test_a_file_that_is_open_in_a_spreadsheet_is_said(self):
        self.add()
        with mock.patch.object(profile.os, "replace", side_effect=PermissionError(13, "Permission denied")), mock.patch.object(profile.time, "sleep"):
            for act in (lambda: self.change(0, "Applied"), lambda: self.add(title="Baker"), lambda: self.tracker.undo(self.mark())):
                self.assertIn("If it is open in a spreadsheet, close it there and press again.", self.refused(act))
        self.assertEqual(self.tracker.undo(self.mark())[:10], "Taken back", "what could not be taken back then can be now")


class Moves(Alone):
    """Where a job stands, what is due, and the proof."""

    def test_applied_is_the_persons_word_with_the_day_they_said_it(self):
        self.add()
        with on(2):
            words = self.change(0, "Applied", "confirmation email, 3 January")
        row = self.rows()[0]
        self.assertEqual((row["State"], row["Proof"], row["Proof day"], row["Where the proof is"]), ("Applied", "Your word", said(2), "confirmation email, 3 January"))
        self.assertEqual((row["What is due"], row["Due"]), ("Ask for news", said(12)), "ten days after they said it")
        self.assertIn(f"On {said(2)} you said that you applied: confirmation email, 3 January.", words)
        self.assertEqual(self.card()["proof"], f"On {said(2)} you said that you applied: confirmation email, 3 January.")
        with on(30):
            self.change(0, "Interview")
            self.change(0, "Applied", "confirmation email, 3 January")
        self.assertEqual(self.rows()[0]["Proof day"], said(2), "the day they first said it stays")
        self.assertNotRegex(json.dumps([self.tracker.view(), form.moves()]).lower(), "receipt", "it reads nobody's mail, so it never claims one")

    def test_an_unfinished_form_is_never_shown_as_applied(self):
        self.add()
        self.add("later", title="Baker")
        view = self.tracker.view()
        self.assertEqual([len(jobs) for jobs in self.cards(view).values()], [1, 1, 0, 0, 0, 0])
        for one in [*self.cards(view)["Applying"], *self.cards(view)["Found"], *view["due"]]:
            shown = {name: words for name, words in one.items() if name != "answers"}
            self.assertNotRegex(json.dumps(shown), r"(?i)\bapplied\b")
        self.assertEqual([row["Proof"] for row in self.rows()], ["", ""])
        self.write("Employer,Title,State,Proof,Proof day\nThornwick Foods,Cook,Applying,Your word,3 January 2027\n")
        self.assertEqual(self.card()["proof"], "", "also not when the file says two things at once")
        self.assertIn("it is not Applied yet", self.card()["notes"][0])

    def test_going_back_from_applied_takes_the_proof_out_and_says_so(self):
        self.add()
        self.change(0, "Applied", "their page")
        before = self.file.read_bytes()
        self.assertIn("does not count as applied any more", self.change(0, "Applying"))
        self.assertEqual([self.rows()[0][name] for name in ("Proof", "Proof day", "Where the proof is", "What is due")], ["", "", "", "Send the application"])
        self.tracker.undo(self.mark())
        self.assertEqual(self.file.read_bytes(), before)

    def test_closed_keeps_a_reason_and_nothing_is_due(self):
        for typed, kept in (("", "You closed it"), ("They took somebody else", "They took somebody else")):
            self.file.unlink(missing_ok=True)
            self.add()
            self.change(0, "Closed", typed, "Call them", "2027-01-01")
            row = self.rows()[0]
            self.assertEqual((row["Why closed"], row["What is due"], row["Due"]), (kept, "", ""))
            self.assertIn(f"{kept}.", self.card()["lines"])
            self.assertEqual(self.tracker.view()["due"], [])
        self.change(0, "Applying")
        self.assertEqual(self.rows()[0]["Why closed"], "", "open again")

    def test_what_is_due_can_be_changed_and_cleared(self):
        self.add()
        self.assertIn("Find two samples: in 5 days", self.change(0, "Applying", "", "Find two samples", (REAL().date() + datetime.timedelta(5)).isoformat()))
        self.assertEqual((self.rows()[0]["What is due"], self.rows()[0]["Due"]), ("Find two samples", said(5)))
        self.assertIn("Nothing is due for it.", self.change(0, "Applying", "", "", ""))
        self.assertEqual((self.tracker.view()["due"], self.card()["due"]), ([], ""))
        self.change(0, "Applied", "", "Write to Noor", "")
        self.assertEqual(self.tracker.view()["due"][0]["day"], "No day yet", "what the person wrote beats what is usual")
        before = self.mark()
        self.assertIn("Nothing is new", self.change(0, "Applied", "", "Write to Noor", ""))
        self.assertEqual(self.mark(), before)

    def test_what_needs_the_person_comes_soonest_first(self):
        for n, (title, days) in enumerate((("Later on", 20), ("Late", -3), ("Today", 0), ("Tomorrow", 1), ("Yesterday", -1))):
            self.add(title=title)
            self.change(n, "Applying", "", "Call", (REAL().date() + datetime.timedelta(days)).isoformat())
        self.add(title="No day")
        self.change(5, "Applying", "", "Call", "")
        self.add(title="Over")
        self.change(6, "Closed")
        due = self.tracker.view()["due"]
        self.assertEqual([(one["job"].partition(" at ")[0], one["day"], one["late"]) for one in due], [
            ("Late", f"3 days late, {said(-3)}", True), ("Yesterday", f"Yesterday, {said(-1)}", True), ("Today", f"Today, {said(0)}", False),
            ("Tomorrow", f"Tomorrow, {said(1)}", False), ("Later on", f"In 20 days, {said(20)}", False), ("No day", "No day yet", False)])

    def test_every_change_can_be_taken_back_one_by_one(self):
        steps = [None]
        for act in (lambda: self.add(), lambda: self.change(0, "Applied", "their page"), lambda: self.change(0, "Closed"), lambda: self.add("no", title="Baker"),
                    lambda: self.tracker.off(1, self.mark())):
            act()
            steps.append(self.file.read_bytes())
        for before in reversed(steps[:-1]):
            self.assertTrue(self.tracker.view()["undo"])
            self.tracker.undo(self.mark())
            self.assertEqual(self.file.read_bytes(), before or b"\xef\xbb\xbf" + HEAD.encode() + b"\r\n")
        self.assertEqual(self.tracker.view()["undo"], "")
        self.refused(self.tracker.undo, self.mark())

    def test_only_a_job_without_a_proof_can_be_taken_out(self):
        for state in tracker.STATES[2:]:
            self.file.unlink(missing_ok=True)
            self.add()
            self.change(0, state)
            self.assertFalse(self.card()["off"])
            self.assertIn("so it stays in the tracker", self.refused(self.tracker.off, 0, self.mark()))
        self.file.unlink()
        self.add("later")
        self.assertTrue(self.card()["off"])
        self.tracker.off(0, self.mark())
        self.assertEqual(self.rows(), [])

    def test_a_move_that_makes_no_sense_is_refused(self):
        self.add()
        self.add("no", title="Baker")
        for row, state in ((0, "Hired"), (0, ""), (0, "Not for me"), (1, "Applied"), (2, "Offer"), (-1, "Offer")):
            self.refused(self.change, row, state)
        self.assertIn("can't read the day", self.refused(self.change, 0, "Applied", "", "Call", "someday"))

    def test_an_empty_tracker_says_why_and_what_to_do(self):
        self.assertRegex(self.tracker.view()["empty"], "^No job is here yet\\. Decide on one on Today")
        self.add("no")
        view = self.tracker.view()
        self.assertTrue(view["empty"])
        self.assertEqual((view["no"]["name"], view["no"]["jobs"][0]["lines"]), ("Not for me: 1", [f"You said no on {said(0)}."]))
        self.add(title="Baker")
        self.assertEqual(self.tracker.view()["empty"], "")

    def test_the_invented_trackers_of_the_demo_can_be_read(self):
        for who in demo_page.TRACKED:
            demo_page.fill(who, self.home)
            view = self.tracker.view()
            shown = [one for jobs in self.cards(view).values() for one in jobs]
            self.assertEqual((view["notes"], [one["notes"] for one in shown if one["notes"]]), ([], []))
            self.assertGreaterEqual(len(shown), 3)
            self.assertTrue(view["due"])

    def test_words_from_right_to_left_keep_their_order_in_a_sentence(self):
        self.assertIn(f"Cook at \u2068{ARABIC}\u2069 is in your tracker", self.add(employer=ARABIC))
        self.assertEqual(self.card()["employer"], ARABIC)


# What one of the two programs does: it puts its jobs into the tracker, and tries again when the desk says that the file has changed.
BUSY = """
import sys
from pathlib import Path
sys.path[:0] = [sys.argv[1], sys.argv[1] + "/tests"]
import test_tracker
from desk import server, tracker
desk, name = server.Folder(Path(sys.argv[2])), sys.argv[3]
print("ready", flush=True)
sys.stdin.readline()
for n in range(int(sys.argv[4])):
    while True:
        try:
            desk.tracker.add(test_tracker.job(f"{name} {n}"), "apply", desk.tracker.table().mark)
            break
        except tracker.Refused as problem:
            assert "was changed by something else" in str(problem), problem
    print("saved", flush=True)
"""


class Together(Alone):
    """A page and Claude Code, or two pages, over one folder. They are programs of their own."""

    def test_what_two_programs_save_at_the_same_time_is_all_there(self):
        """Every change the desk called saved, in the tracker and on the page of the employer in the memory."""
        many, there = 20, {}
        for name in ("Cook", "Baker"):
            there[name] = subprocess.Popen([sys.executable, "-c", BUSY, str(test_page.ROOT), str(self.home), name, str(many)], stdin=subprocess.PIPE,
                                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
            self.addCleanup(there[name].kill)
        for one in there.values():
            self.assertEqual(one.stdout.readline(), "ready\n")
        for one in there.values():
            one.stdin.write("go\n")
            one.stdin.flush()
        for name, one in there.items():
            out, problem = one.communicate(timeout=60)
            self.assertEqual((out.count("saved"), problem), (many, ""), name)
        titles = {f"{name} {n}" for name in there for n in range(many)}
        self.assertEqual({row["Title"] for row in self.rows()}, titles)
        page = (self.home / "memory" / "employers" / "Thornwick Foods.md").read_text(encoding="utf-8")
        self.assertEqual({title for title in titles if f": {title} went into" in page}, titles)

    def test_one_program_waits_until_the_other_has_written(self):
        """And then it sees that the file is another one, and changes nothing."""
        self.add(title="Cook")
        old, got = self.mark(), []
        code = ("import sys\nfrom pathlib import Path\nsys.path.insert(0, sys.argv[1])\nfrom desk import profile\nhome = Path(sys.argv[2])\n"
                "with profile.alone(home):\n    print('in', flush=True)\n    sys.stdin.readline()\n"
                "    with open(home / 'tracker.csv', 'ab') as f:\n        f.write(b'Pellbrook Care,Driver,Offer\\r\\n')\n")
        other = subprocess.Popen([sys.executable, "-c", code, str(test_page.ROOT), str(self.home)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(other.kill)
        self.assertEqual(other.stdout.readline(), "in\n")

        def change():
            try:
                got.append(self.tracker.change(0, old, "Applied"))
            except tracker.Refused as problem:
                got.append(str(problem))

        here = threading.Thread(target=change)
        here.start()
        here.join(0.4)
        self.assertEqual((here.is_alive(), got), (True, []), "it waits")
        other.communicate("go\n", timeout=20)
        here.join(20)
        self.assertIn("was changed by something else", got[0])
        self.assertEqual([row["State"] for row in self.rows()], ["Applying", "Offer"])

    def test_everything_the_desk_writes_waits_for_the_other_program(self):
        """The answers, the rules, the last reading and what Claude read, and not only the tracker."""
        desk = server.Folder(self.home)
        me = profile.load(answers("grace"))
        code = ("import sys\nfrom pathlib import Path\nsys.path.insert(0, sys.argv[1])\nfrom desk import profile\n"
                "for line in sys.stdin:\n    with profile.alone(Path(sys.argv[2])):\n        print('in', flush=True)\n        sys.stdin.readline()\n    print('out', flush=True)\n")
        other = subprocess.Popen([sys.executable, "-c", code, str(test_page.ROOT), str(self.home)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.addCleanup(other.communicate)
        files = lambda: {file: file.read_bytes() for file in self.home.rglob("*") if file.is_file()}  # noqa: E731
        for name, act in {"answers": lambda: desk.save(answers("grace"), ""), "rules": lambda: desk.memory.rules.add("No agencies", "", desk.memory.rules.mark, me),
                          "last reading": lambda: desk.reading.keep([]), "what Claude read": lambda: desk.handed.agree(3)}.items():
            with self.subTest(name):
                other.stdin.write("take\n")
                self.assertEqual(other.stdout.readline(), "in\n")
                before, here = files(), threading.Thread(target=act)
                here.start()
                here.join(0.25)
                waits = here.is_alive() and files() == before
                other.stdin.write("give back\n")
                self.assertEqual(other.stdout.readline(), "out\n")
                here.join(20)
                self.assertEqual((waits, here.is_alive()), (True, False))
        self.assertEqual((desk.handed.agreed(), len(desk.memory.rules.all(me))), (3, 1))

    def test_a_program_that_was_stopped_holds_nobody_up(self):
        code = ("import sys\nfrom pathlib import Path\nsys.path.insert(0, sys.argv[1])\nfrom desk import profile\n"
                "with profile.alone(Path(sys.argv[2])):\n    print('in', flush=True)\n    sys.stdin.readline()\n")
        other = subprocess.Popen([sys.executable, "-c", code, str(test_page.ROOT), str(self.home)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(other.communicate)
        self.assertEqual(other.stdout.readline(), "in\n")
        other.kill()
        self.add(title="Cook")
        self.assertEqual([row["Title"] for row in self.rows()], ["Cook"])


class Decided(test_page.Served):
    """Today, and the jobs the person decided on."""

    def setUp(self):
        super().setUp()
        self.save(answers("sam", employers=fake_boards.ALL))
        self.page = self.ask("read")

    def titles(self, page: dict | None = None) -> list:
        return [one["title"] for some in (page or self.page)["lists"] for one in some["jobs"] if "gone" not in one]

    def press(self, title: str, choice: str, **more) -> dict:
        everything = [one for some in [*self.page["lists"], self.page["over"] or {"jobs": []}] for one in some["jobs"]]
        got = self.ask("decide", **{"job": next(one["key"] for one in everything if one["title"] == title), "choice": choice, "mark": self.page["mark"]} | more)
        self.page = got["page"]
        return got

    def test_every_job_has_three_buttons_and_leaves_after_a_press(self):
        self.assertEqual(self.page["decisions"], [["apply", "I'll apply"], ["later", "Later"], ["no", "Not for me"]])
        self.assertEqual(self.titles(), ["Senior Graphic Designer", "Brand Designer", "Publication Designer"])
        for title, choice, words in (("Senior Graphic Designer", "apply", f"is in your tracker as Applying. Send the application: tomorrow, {said(1)}."),
                                     ("Brand Designer", "later", f"is in your tracker as Found. Decide: in 3 days, {said(3)}."),
                                     ("Publication Designer", "no", "so it stays away.")):
            got, before = self.press(title, choice), len(self.four.asked)
            self.assertEqual((got["refused"], title in self.titles()), ("", False))
            gone = next(one for one in self.page["lists"][0]["jobs"] if one["title"] == title)
            self.assertIn(words, gone["gone"])
            self.assertNotRegex(gone["gone"], r"(?i)learn|rule|why")
            self.assertEqual(len(self.four.asked), before, "a press asks no employer")
        self.assertEqual((self.page["done"], self.page["nobody"] != "", self.page["over"]["name"][:10]), ("You have been through today's list.", True, "2 more fit"))
        view = self.ask("tracker")
        self.assertEqual([one["day"] for one in view["due"]], [f"Tomorrow, {said(1)}", f"In 3 days, {said(3)}"])
        link = next(one["absolute_url"] for one in self.four.jobs["greenhouse"]["thornwick"] if one["title"] == "Senior Graphic Designer")
        card = next(some["jobs"][0] for some in view["states"] if some["name"] == "Applying")
        self.assertEqual((card["employer"], card["link"], card["lines"]), ("Thornwick Foods", link, ["$88,000 to $104,000 a year."]))

    def test_the_list_does_not_fill_up_again_behind_a_decision(self):
        over = [one["title"] for one in self.page["over"]["jobs"]]
        self.press("Brand Designer", "no")
        self.assertEqual((self.titles(), [one["title"] for one in self.page["over"]["jobs"]]), (["Senior Graphic Designer", "Publication Designer"], over))
        with on(1):
            self.assertEqual(self.titles(self.ask("today")), ["Senior Graphic Designer", "Publication Designer", over[0]], "tomorrow the next one has room")

    def test_a_decided_job_stays_away_after_a_new_reading_and_from_the_next_day_it_is_only_counted(self):
        self.press("Senior Graphic Designer", "apply")
        self.press("Brand Designer", "no")
        for days in (0, 1, 40):
            with on(days):
                page = self.ask("read")
                there = {(one["title"], one["employer"]) for one in page["lists"][0]["jobs"] if "gone" not in one}
                self.assertFalse({("Senior Graphic Designer", "Thornwick Foods"), ("Brand Designer", "Thornwick Foods")} & there)
                gone = [one for one in page["lists"][0]["jobs"] if "gone" in one]
                self.assertEqual((len(gone), page["elsewhere"]), (2, "") if not days else (
                    0, "2 open jobs are left out here, because one is in your tracker and you said no to one."))
        row = next(row for row in csv.DictReader(io.StringIO((self.home / "tracker.csv").read_text(encoding="utf-8-sig"))) if row["State"] == "Not for me")
        self.assertEqual((row["Employer"], row["Title"], row["Added"]), ("Thornwick Foods", "Brand Designer", said(0)), "which job it was, and the day")

    def test_a_job_posted_again_for_another_town_is_the_same_job(self):
        self.press("Brand Designer", "no")
        self.press("Publication Designer", "later")
        jobs = self.four.jobs["greenhouse"]["thornwick"]
        jobs[:] = [one for one in jobs if "Brand Designer" not in one["title"]] + [
            fake_boards.greenhouse("brand  designer", "Washington, DC", "This is a full time role.", 0),
            fake_boards.greenhouse("Brand Designer", "Remote US", "This is a part time role.", 0)]
        self.four.jobs["ashby"]["harrowmere"][0] = fake_boards.ashby("Publication Designer", [("Washington, D.C.", "United States")], "OnSite", "", 0)
        with on(1), mock.patch.dict(fake_boards.NAMES):
            page = self.ask("read")
            everything = [(one["title"], one["lines"][1]) for some in [*page["lists"], page["over"] or {"jobs": []}] for one in some["jobs"]]
        self.assertNotIn("brand  designer", [title for title, _ in everything])
        self.assertIn(("Brand Designer", "Part time."), everything, "another kind of job is another job, by the rule of the list")
        self.assertNotIn(("Publication Designer", "Full time."), everything)

    def test_an_employer_whose_name_is_written_another_way_is_the_same_employer(self):
        self.press("Publication Designer", "later")
        self.four.jobs["ashby"]["harrowmere"][0] = fake_boards.ashby("Publication Designer", [("Washington, D.C.", "United States")], "OnSite", "", 1)
        file = self.home / "last_reading.json"
        with on(1):
            self.ask("read")
            file.write_text(file.read_text(encoding="utf-8").replace('"Harrowmere"', '"Harrowmere Studio Ltd"'), encoding="utf-8")
            self.assertNotIn("Publication Designer", self.titles(self.ask("today")))

    def test_a_row_written_by_hand_keeps_its_job_away_too(self):
        (self.home / "tracker.csv").write_text("Employer,Title,State\nthornwick foods,Senior graphic designer,Applied\n", encoding="utf-8")
        page = self.ask("today")
        self.assertNotIn("Senior Graphic Designer", self.titles(page))
        self.assertEqual(page["elsewhere"], "1 open job is left out here, because one is in your tracker.")

    def test_every_job_that_came_in_is_somewhere(self):
        self.press("Senior Graphic Designer", "apply")
        self.press("Brand Designer", "no")
        with on(1):
            page = self.ask("today")
        kept = sum(1 + len(one["also"]) for some in [*page["lists"], page["over"] or {"jobs": []}] for one in some["jobs"])
        out = sum(int(some["name"].rpartition(": ")[2]) for some in page["out"])
        self.assertEqual(kept + out + 1 + 3, 29, "one went to the tracker, and one that was posted three times where it fits was refused")

    def test_when_everything_is_decided_it_says_so(self):
        self.save(answers("omar", employers=fake_boards.ALL))
        self.page = self.ask("today")
        self.press("Senior Accountant", "apply")
        self.assertEqual((self.page["done"], self.page["nobody"], self.page["empty"]), ("You have been through today's list.", "", ""))
        with on(1):
            self.assertRegex(self.ask("today")["empty"], "^There is nothing new for you")

    def test_a_press_can_be_taken_back_on_today(self):
        before = self.page["lists"]
        for choice in form.DECISIONS:
            self.press("Brand Designer", choice)
            self.assertTrue(next(one for one in self.page["lists"][0]["jobs"] if "gone" in one)["back"])
            self.press("Brand Designer", "back")
            self.assertEqual(self.page["lists"], before)
        self.press("Brand Designer", "apply")
        got = self.ask("change", row=0, mark=self.page["mark"], state="Applied", words="their page", next=None, due=None)
        self.page = self.ask("today")
        self.assertFalse(next(one for one in self.page["lists"][0]["jobs"] if "gone" in one)["back"], "by now there is a proof in it")
        self.assertRegex(self.press("Brand Designer", "back")["refused"], "stays in the tracker")
        self.assertEqual(self.page["mark"], got["page"]["mark"])

    def test_a_double_press_makes_one_row(self):
        first = self.press("Brand Designer", "apply")
        again = self.press("Brand Designer", "later")
        self.assertEqual((first["refused"], again["refused"], first["page"]["mark"]), ("", "", again["page"]["mark"]))
        self.assertEqual((self.home / "tracker.csv").read_text(encoding="utf-8-sig").count("Brand Designer"), 1)

    def test_a_press_on_an_old_page_changes_nothing_and_shows_what_is_there(self):
        old = self.page["mark"]
        (self.home / "tracker.csv").write_text("Employer,Title,State\nThornwick Foods,Senior Graphic Designer,Offer\n", encoding="utf-8")
        got = self.press("Brand Designer", "apply", mark=old)
        self.assertIn("was changed by something else", got["refused"])
        self.assertEqual((self.titles()[:2], (self.home / "tracker.csv").read_text(encoding="utf-8").count("\n")), (["Brand Designer", "Publication Designer"], 2))
        self.assertIn("not in the last reading", self.ask("decide", job="nobody 1", choice="apply", mark=self.page["mark"])["refused"])
        self.assertIn("Nothing is saved", self.press("Brand Designer", "delete")["refused"])

    def test_a_tracker_the_desk_cant_read_is_said_on_today(self):
        (self.home / "tracker.csv").write_bytes(b"Company\nThornwick\n")
        page = self.ask("today")
        self.assertEqual((page["decisions"], len(self.titles(page))), ([], 3), "the jobs are there, and nothing can be decided")
        self.assertRegex(" ".join(page["notes"]), "^The desk can't use your tracker now, so jobs you decided on may be here again")
        self.assertRegex(self.ask("decide", job=page["lists"][0]["jobs"][0]["key"], choice="apply", mark="")["refused"], "does not write over it")
        self.assertRegex(self.ask("tracker")["broken"][0], "can't find Employer")

    def test_what_is_new_since_the_reading_before_is_said_and_comes_first(self):
        self.assertNotIn("new since", self.page["state"], "there was no reading before the first one")
        self.assertEqual({one["new"] for one in self.page["lists"][0]["jobs"]}, {""})
        jobs = self.four.jobs["greenhouse"]["thornwick"]
        with on(1):
            self.assertIn(f"Nothing that fits is new since {said(0)}.", self.ask("read")["state"])
        jobs += [fake_boards.greenhouse("Brand Designer, Old Labels", "Remote US", "This is a full time role.", 200),
                 fake_boards.greenhouse("Senior Graphic Designer", "Remote US", "This is a full time role.", 0)]
        with on(2):
            page = self.ask("read")
            self.assertEqual(self.titles(page)[0], "Brand Designer, Old Labels", "new here, however old the posting is")
            self.assertEqual([one["new"] for one in page["lists"][0]["jobs"]], [f"New since {said(1)}", "", ""], "the same job for another town is not new")
            self.assertIn(f"One that fits is new since {said(1)}, and it comes first.", page["state"])
            self.assertEqual(self.ask("read")["lists"], page["lists"], "a second press on the same day does not make it look seen")
        with on(3):
            page = self.ask("read")
            self.assertEqual({one["new"] for one in page["lists"][0]["jobs"]}, {""})
            self.four.jobs["greenhouse"]["thornwick"] = jobs[:-2]
        with on(4), mock.patch.dict(fake_boards.boards.ASK, greenhouse=fake_boards.boards.ASK["greenhouse"].replace("{}", "broken")):
            self.assertNotIn("New since", json.dumps(self.ask("read")), "an employer that did not answer has nothing new")

    def test_new_ones_come_first_inside_each_list(self):
        self.save(answers("sam", employers=fake_boards.ALL, reader={"jobs_per_day": 9}))
        jobs = self.four.jobs["greenhouse"]["thornwick"]
        jobs += [fake_boards.greenhouse("Brand Designer, Hats", "Remote US", "This is a full time role.", 300),
                 fake_boards.greenhouse("Brand Designer, Gloves", "Remote US", "This is a part time role.", 300)]
        with on(1):
            page = self.ask("read")
        self.assertEqual([some["jobs"][0]["title"] for some in page["lists"]], ["Brand Designer, Hats", "Brand Designer, Gloves"])

    def test_what_a_person_reads_has_no_dashes(self):
        said_by = []
        for title, choice in (("Senior Graphic Designer", "apply"), ("Brand Designer", "later"), ("Publication Designer", "no")):
            said_by.append(self.press(title, choice))
        mark = self.page["mark"]
        for state in tracker.STATES[::-1]:
            got = self.ask("change", row=0, mark=mark, state=state, words="their page", next=None, due=None)
            mark = got["page"]["mark"]
            said_by += [got, self.ask("off", row=1, mark="old")]
        for words in said_by:
            shown = re.sub(r"https?://\S+|\"(?:date|mark|key|file)\": \"[^\"]*\"", "", json.dumps(words, ensure_ascii=False))
            self.assertNotRegex(shown, r"[\u2010-\u2015]| - |\.\.|\b1 (?:open jobs|days)\b")


if __name__ == "__main__":
    unittest.main(verbosity=2)
