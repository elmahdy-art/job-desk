"""Checks "Look for me": the setting, the task on the computer, a look with nobody there, and two programs that ask at the same moment. It is free, asks no
real employer and no real job site, and puts no task on the computer it runs on: the scheduler is played, see fake_timers.py. One check lets the real
Windows read a task and tell if it is one, without adding it.

    python tests/test_byself.py
    python tests/test_byself.py Runs      one group
"""
import contextlib
import datetime
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import xml.etree.ElementTree as ElementTree
from pathlib import Path
from unittest import mock

import test_page
import demo_page
import fake_boards
import fake_sites as fake
import fake_timers
import desk as desk_itself
from desk import board, boards, byself, claude, day, keys, profile, server, shape, sites, timers, turns
from test_page import ROOT, Served, answers
from test_sites import later, person

PAUSE = boards.PAUSE
EVERY_DAY = {"often": "every day", "at": "07:00", "day": "Monday"}
SPACE = "{http://schemas.microsoft.com/windows/2004/02/mit/task}"
MONDAY = datetime.datetime(2027, 1, 25, 6, 30)   # half an hour before seven
PLAYED = fake_timers.played


def on_the_clock(moment: datetime.datetime):
    """This computer thinks that it is that moment."""
    return mock.patch.object(day, "now", lambda: moment.astimezone())


def child(code: str, *words: str, env: dict | None = None) -> subprocess.Popen:
    """Another program, with everything played as in this one."""
    start = "import sys\nsys.path[:0] = [sys.argv[1], sys.argv[1] + '/tests']\nimport json, time\nfrom pathlib import Path\nimport fake_boards\nfrom desk import boards, byself, claude, day, server, sites\n"
    return subprocess.Popen([sys.executable, "-c", start + code, str(ROOT), *words], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            encoding="utf-8", env=os.environ | (env or {}))


class Itself(Served):
    """A desk that can look by itself, on a computer with a played Windows."""

    def setUp(self):
        self.enterContext(fake_timers.on("windows", python=sys.executable))
        PLAYED.clear()
        self.addCleanup(PLAYED.clear)
        super().setUp()
        self.name = timers.name_of(self.home)

    def person(self, me: dict | None = None, **setting) -> dict:
        """Saves somebody's answers, with a setting that was made on the page."""
        me = me or profile.load(answers("grace", employers=fake_boards.ALL))
        profile.save(me, self.file)
        if setting:
            got = self.when(**setting)
            self.assertEqual(got["refused"], "", got)
        return profile.load(self.file)

    def when(self, often: str = "every day", at: str = "07:00", day: str = "Monday", place: str | None = None, **more) -> dict:
        me = profile.load(self.file) if self.file.exists() else {}
        return self.ask("when", often=often, at=at, day=day, saved=self.ask("open").get("mark", ""), **{"from": place or ("today" if shape.mind(me) == "yes" else "board")}, **more)

    def saved(self) -> dict:
        return json.loads(self.file.read_text(encoding="utf-8"))

    def state(self) -> dict:
        return json.loads((self.home / byself.FILE).read_text(encoding="utf-8"))

    def shown(self, place: str = "board") -> dict:
        return self.ask(place)["itself"]

    def run_it(self) -> dict:
        """What the scheduler starts, in this program. Gives back what it wrote down."""
        self.assertEqual(byself.run(self.home), 0)
        return self.state()["run"]

    def log(self) -> list[str]:
        return [line for line in (self.home / "memory" / "log.md").read_text(encoding="utf-8").splitlines() if line.startswith("- ")]


# ---------------------------------------------------------------- the clock
class Clock(unittest.TestCase):
    """When it should have looked, and when it does next."""

    def test_every_day_on_weekdays_and_once_a_week(self):
        at = lambda days, hour=6, minute=30: (MONDAY + datetime.timedelta(days)).replace(hour=hour, minute=minute).astimezone()  # noqa: E731
        for often, now, last, following in (
                ("every day", at(0), at(-1, 7, 0), at(0, 7, 0)), ("every day", at(0, 7, 0), at(0, 7, 0), at(1, 7, 0)), ("every day", at(0, 23, 59), at(0, 7, 0), at(1, 7, 0)),
                ("weekdays", at(0), at(-3, 7, 0), at(0, 7, 0)), ("weekdays", at(4, 12, 0), at(4, 7, 0), at(7, 7, 0)), ("weekdays", at(5, 12, 0), at(4, 7, 0), at(7, 7, 0)),
                ("once a week", at(0), at(-5, 7, 0), at(2, 7, 0)), ("once a week", at(2, 7, 0), at(2, 7, 0), at(9, 7, 0)), ("once a week", at(2, 6, 59), at(-5, 7, 0), at(2, 7, 0))):
            with self.subTest(often, now=now):
                setting = {"often": often, "at": "07:00", "day": "Wednesday"}
                self.assertEqual((byself.last_due(setting, now), byself.next_due(setting, now)), (last, following))

    def test_seven_o_clock_stays_seven_o_clock_when_summer_begins_and_ends(self):
        """In a program of its own, on a computer in New York."""
        code = ("import sys, datetime\nsys.path[:0] = [sys.argv[1], sys.argv[1] + '/tests']\nimport fake_boards\nfrom desk import byself, timers\n"
                "one = {'often': 'every day', 'at': '07:00', 'day': 'Monday'}\n"
                "for when in ((2027, 3, 13, 12), (2027, 3, 14, 12), (2027, 11, 6, 12), (2027, 11, 7, 12)):\n"
                "    now = datetime.datetime(*when).astimezone()\n    a, b = byself.last_due(one, now), byself.next_due(one, now)\n"
                "    print(f'{a:%H:%M} {b:%H:%M}', (b - a).total_seconds() / 3600, byself._say(b, now), f'{a:%z} {b:%z}')\n"
                "    print(timers.as_xml('x', timers.Task('p', 'w', 'f', (0,), '07:00'), b).split('<StartBoundary>')[1][:19])\n")
        got = subprocess.run([sys.executable, "-c", code, str(ROOT)], capture_output=True, text=True, env=os.environ | {"TZ": "EST5EDT"}, timeout=60)
        self.assertEqual(got.stdout.splitlines(), [
            "07:00 07:00 23.0 tomorrow at 07:00 -0500 -0400", "2027-03-14T07:00:00", "07:00 07:00 24.0 tomorrow at 07:00 -0400 -0400", "2027-03-15T07:00:00",
            "07:00 07:00 25.0 tomorrow at 07:00 -0400 -0500", "2027-11-07T07:00:00", "07:00 07:00 24.0 tomorrow at 07:00 -0500 -0500", "2027-11-08T07:00:00"], got.stderr)

    def test_an_answer_in_the_file_that_cant_be_used_is_explained(self):
        for raw, words in (({"often": "daily"}, "I don't know the answer about looking by itself"), ({"at": "7 o'clock"}, 'The time to look has to be like "07:00"'), ({"at": "24:00"}, "The time to look"),
                           ({"day": "Mondy"}, "did you mean Monday?"), ({"time": "07:00"}, 'I don\'t know the answer "time"')):
            self.assertIn(words, " ".join(profile.check({"by_itself": raw})[1].values()), raw)
        for raw, one in (({"often": "Every day", "at": "7:05"}, ("every day", "07:05", "Monday")), ({"often": "once a week", "at": "23:59", "day": "sunday"}, ("once a week", "23:59", "Sunday"))):
            self.assertEqual(tuple(profile.load({"by_itself": raw})["by_itself"].values()), one)
        self.assertEqual((profile.load({}).get("by_itself"), shape.by_itself(profile.load({}))["often"], shape.when_by_itself(profile.load({}))), (None, "never", ""))


# ---------------------------------------------------------------- what the computer gets
class OnWindows(unittest.TestCase):
    """The task the desk hands to Windows, held against what Windows' own documentation says about it."""

    HOME = Path("C:/Work & <Life>/\u0645\u0643\u062a\u0628 M\u00fcller/my_desk")

    def task(self, often: str = "every day", day_name: str = "Monday", first=datetime.datetime(2027, 1, 25, 7, 0)) -> tuple:
        with fake_timers.on("windows", python="C:/Python/pythonw.exe"):
            words = timers.as_xml("Job desk, look for me (123abc)", timers.plan(self.HOME, {"often": often, "at": "07:00", "day": day_name}), first)
        tree = ElementTree.fromstring(words.partition("?>")[2])
        return words, {"/".join(part.removeprefix(SPACE) for part in path): text for path, text in self.leaves(tree)}

    def leaves(self, one, path: tuple = ()) -> list:
        inside = [found for part in one for found in self.leaves(part, (*path, part.tag))]
        return inside or [(path, (one.text or "").strip())]

    def test_it_asks_for_everything_that_was_promised(self):
        """Under the person's own name, without more rights, made up for when it was missed, on battery too, only with a network, never twice, and with an end."""
        words, said = self.task()
        for where, value in {
                "Principals/Principal/LogonType": "InteractiveToken", "Principals/Principal/RunLevel": "LeastPrivilege", "Settings/MultipleInstancesPolicy": "IgnoreNew",
                "Settings/DisallowStartIfOnBatteries": "false", "Settings/StopIfGoingOnBatteries": "false", "Settings/StartWhenAvailable": "true", "Settings/RunOnlyIfNetworkAvailable": "true",
                "Settings/ExecutionTimeLimit": "PT30M", "Settings/WakeToRun": "false", "Settings/Enabled": "true", "Settings/Hidden": "false", "Settings/RunOnlyIfIdle": "false",
                "Triggers/CalendarTrigger/StartBoundary": "2027-01-25T07:00:00", "Triggers/CalendarTrigger/ScheduleByDay/DaysInterval": "1"}.items():
            self.assertEqual(said.get(where), value, where)
        self.assertEqual(Path(said["Actions/Exec/Command"]).name, "pythonw.exe", "the one that opens no window")
        self.assertNotRegex(words, "UserId|Password|HighestAvailable|S-1-5", "Windows knows by itself who is asking")

    def test_the_days_of_the_week(self):
        for often, name, days in (("weekdays", "", list(profile.WEEK[:5])), ("once a week", "Sunday", ["Sunday"]), ("once a week", "Wednesday", ["Wednesday"])):
            _, said = self.task(often, name or "Monday")
            self.assertEqual([where.rpartition("/")[2] for where in said if "DaysOfWeek" in where], days)
            self.assertEqual(said["Triggers/CalendarTrigger/ScheduleByWeek/WeeksInterval"], "1")

    def test_a_folder_can_have_any_name(self):
        _, said = self.task()
        self.assertEqual(said["Actions/Exec/WorkingDirectory"], str(ROOT))
        self.assertIn(str(self.HOME), said["Actions/Exec/Arguments"])
        self.assertTrue(said["Actions/Exec/Arguments"].endswith('my_desk"'), "with spaces in it, it stands between quote marks")
        self.assertIn(str(ROOT / "look_for_me.py"), said["Actions/Exec/Arguments"])

    @unittest.skipUnless(os.name == "nt", "only Windows can read it")
    def test_windows_itself_reads_it_and_adds_nothing(self):
        """With the flag TASK_VALIDATE_ONLY it checks the task and does not register it."""
        room = Path(tempfile.mkdtemp(dir=test_page.THROWAWAY.name))
        cases = {"every day": True, "weekdays": True, "once a week": True, "a mistake": False}
        for name in cases:
            words, _ = self.task(name if name in profile.OFTEN else "every day")
            (room / f"{name}.xml").write_bytes((words if cases[name] else words.replace("<Hidden>false</Hidden>", "<Hiden>false</Hiden>")).encode("utf-16"))
        ask = (f"$s = New-Object -ComObject Schedule.Service; $s.Connect(); $f = $s.GetFolder('\\'); foreach ($one in Get-ChildItem '{room}') {{ "
               "$x = [IO.File]::ReadAllText($one.FullName, [Text.Encoding]::Unicode); try { [void]$f.RegisterTask('Job desk, only a check', $x, 1, $null, $null, 3); \"$($one.BaseName): fine\" } "
               "catch { \"$($one.BaseName): no\" } }")
        got = subprocess.run([str(Path(os.environ["SystemRoot"], "System32", "WindowsPowerShell", "v1.0", "powershell.exe")), "-NoProfile", "-NonInteractive", "-Command", ask],
                             capture_output=True, text=True, timeout=60)
        if "fine" not in got.stdout and "no" not in got.stdout:
            self.skipTest("this Windows does not let anybody ask")
        self.assertEqual(sorted(got.stdout.split("\n")[:-1]), sorted(f"{name}: {'fine' if fine else 'no'}" for name, fine in cases.items()))

    def test_it_is_handed_over_the_way_windows_wants_it_and_read_by_its_numbers(self):
        """The file is in UTF-16, the program is the one of Windows and no other with its name, and what counts is a number and never a word."""
        PLAYED.clear()
        self.addCleanup(PLAYED.clear)
        with fake_timers.on("windows", python="C:/Python/pythonw.exe"):
            task = timers.plan(self.HOME, {"often": "weekdays", "at": "18:30", "day": "Monday"})
            timers.put("one", task, datetime.datetime(2027, 1, 25, 18, 30))
            self.assertEqual(Path(PLAYED.asked[0][0]).parent.name.casefold(), "system32")
            self.assertTrue(Path(PLAYED.asked[0][0]).is_absolute())
            got = timers.there("one")
            self.assertEqual((got.days, got.at, got.on, got.program), ((0, 1, 2, 3, 4), "18:30", True, "C:/Python/pythonw.exe"))
            self.assertNotEqual(got.words, task.words, "an American terminal has no Arabic letters")
            self.assertTrue(timers.same(task.words, got.words))
            self.assertFalse(timers.same(task.words.replace("my_desk", "your_desk"), got.words))
            timers.away("one")
            self.assertIsNone(timers.there("one"))
            timers.away("one")   # and once more is no mistake
            PLAYED.refuses["/Query"] = 0x80041315
            with self.assertRaisesRegex(timers.Refused, "it said 0x80041315"):
                timers.there("one")

    def test_nothing_of_the_person_is_in_it(self):
        """Two people who only differ in what is private get the same task, and so does somebody with another name and other titles."""
        some = []
        for raw in (answers("grace", pay={"lowest": 45678}, deal_breakers={"degree": "rule out", "permit": "rule out"}), answers("grace", pay={"lowest": 0}, deal_breakers={}),
                    answers("omar", name="Zebulon", work={"titles": ["Chef"]})):
            me = profile.load(raw | {"by_itself": EVERY_DAY})
            with fake_timers.on("windows", python="C:/Python/pythonw.exe"):
                some.append(timers.as_xml("one", timers.plan(self.HOME, shape.by_itself(me)), datetime.datetime(2027, 1, 25, 7, 0)))
        self.assertEqual(len(set(some)), 1)
        self.assertNotRegex(some[0], "(?i)grace|zebulon|chef|nurse|45678|manchester|degree|permit")

    def test_two_desks_have_two_names_and_one_desk_has_one(self):
        with fake_timers.on("windows"):
            home = Path(tempfile.mkdtemp(dir=test_page.THROWAWAY.name))
            names = {timers.name_of(home), timers.name_of(str(home) + "/"), timers.name_of(home / ".." / home.name)}
            self.assertEqual(len(names), 1)
            self.assertRegex(names.pop(), r"^Job desk, look for me \([0-9a-f]{6}\)$")
            self.assertNotEqual(timers.name_of(home), timers.name_of(home / "other"))

    def test_the_python_that_opens_no_window_is_the_one_beside_it(self):
        room = Path(tempfile.mkdtemp(dir=test_page.THROWAWAY.name))
        with mock.patch.object(sys, "executable", str(room / "python.exe")), mock.patch.object(timers, "kind", lambda: "windows"):
            self.assertEqual(timers.python(), "")
            (room / "pythonw.exe").write_bytes(b"")
            self.assertEqual(timers.python(), str(room / "pythonw.exe"))

    def test_only_two_places_start_a_program_and_no_window_opens(self):
        """The scheduler in timers.py, and the program of an AI in programs.py."""
        for file in (ROOT / "desk").glob("*.py"):
            words = file.read_text(encoding="utf-8")
            starts = re.findall(r"subprocess\.(?:run|call|Popen)\(|os\.(?:system|startfile|spawn|exec)|webbrowser", words)
            self.assertEqual(len(starts), int(file.name in ("timers.py", "programs.py")), file.name)
        for name in ("timers.py", "programs.py"):
            self.assertIn('"creationflags": subprocess.CREATE_NO_WINDOW', (ROOT / "desk" / name).read_text(encoding="utf-8"))
        for name in ("schtasks.exe", "launchctl", "look_for_me.py", "claude or codex"):
            self.assertIn(name, server.__doc__)


class OnAMac(Served):
    """The same with a played launchctl. Nobody has tried it on a real Mac."""

    def setUp(self):
        self.mac = Path(tempfile.mkdtemp(dir=test_page.THROWAWAY.name))
        self.enterContext(fake_timers.on("mac", home=self.mac, python=sys.executable))
        PLAYED.clear()
        self.addCleanup(PLAYED.clear)
        super().setUp()
        profile.save(profile.load(answers("grace", employers=fake_boards.ALL)), self.file)
        self.agent = self.mac / "Library" / "LaunchAgents" / f"{timers.name_of(self.home)}.plist"

    def when(self, often: str, day: str = "Monday") -> dict:
        return self.ask("when", often=often, at="07:05", day=day, saved="", **{"from": "today"})

    def test_a_launch_agent_in_the_persons_own_folder(self):
        self.assertEqual(self.when("every day")["refused"], "")
        said = plistlib.loads(self.agent.read_bytes())
        self.assertEqual((said["Label"], said["StartCalendarInterval"], said["ProcessType"]), (self.agent.stem, {"Hour": 7, "Minute": 5}, "Background"))
        self.assertEqual(said["ProgramArguments"], [sys.executable, str(ROOT / "look_for_me.py"), str(self.home.resolve())])
        self.assertRegex(said["Label"], r"^job-desk\.look-for-me\.[0-9a-f]{6}$")
        self.assertEqual([Path(words[0]).name for words in PLAYED.asked], ["launchctl"] * len(PLAYED.asked))
        self.assertTrue(all(words[0] == "/bin/launchctl" for words in PLAYED.asked))
        self.when("weekdays")
        self.assertEqual([one["Weekday"] for one in plistlib.loads(self.agent.read_bytes())["StartCalendarInterval"]], [1, 2, 3, 4, 5], "Monday is 1 there")
        self.when("once a week", "Sunday")
        self.assertEqual(plistlib.loads(self.agent.read_bytes())["StartCalendarInterval"], [{"Hour": 7, "Minute": 5, "Weekday": 7}])
        self.assertEqual(self.ask("task", **{"from": "today"})["itself"]["wrong"], "")

    def test_switching_it_off_leaves_nothing(self):
        self.when("every day")
        self.assertEqual(self.when("never")["said"], "The desk does not look by itself any more. Its task is gone from this Mac.")
        self.assertEqual((self.agent.exists(), PLAYED.tasks), (False, {}))

    def test_what_is_wrong_with_it_is_said_there_too(self):
        self.when("every day")
        saved = self.agent.read_bytes()
        for wrong, change in (("This Mac has no task for it any more", self.agent.unlink), ("Its task is switched off in this Mac", PLAYED.tasks.clear),
                              ("is set to every day at 08:05", lambda: self.agent.write_bytes(saved.replace(b"<integer>7<", b"<integer>8<")))):
            self.assertIn(wrong, (change(), self.ask("task", **{"from": "today"})["itself"]["wrong"])[1])
            self.assertEqual(self.ask("task", right=True, **{"from": "today"})["itself"]["wrong"], "")

    def test_a_mac_that_says_no_gets_no_file_left_behind(self):
        PLAYED.refuses["bootstrap"] = 5
        with mock.patch.object(timers.time, "sleep"):
            got = self.when("every day")
        self.assertEqual(got["refused"], "Nothing is saved, because this Mac did not take the task: it said 5.")
        with mock.patch.object(timers.time, "sleep"), self.assertRaises(timers.Refused):
            timers.put(self.agent.stem, timers.plan(self.home, EVERY_DAY), datetime.datetime.now())
        self.assertEqual((self.agent.exists(), "by_itself" in json.loads(self.file.read_text(encoding="utf-8"))), (False, False))

    def test_the_page_says_what_a_mac_does_when_it_is_asleep_or_off(self):
        self.assertIn("When this Mac is asleep at that time, it looks when it wakes up. When it is off, it waits for the next time.", self.when("every day")["page"]["itself"]["control"]["says"])
        with later(1.5):
            self.ask("task", **{"from": "today"})
            self.assertRegex(self.ask("today")["itself"]["went"], r"^It did not look by itself .*\. Most likely this Mac was off then, or you were not logged in\. In that case it waits for the next time\.$")


# ---------------------------------------------------------------- the switch
class Switching(Itself):
    """"Look for me" on the page."""

    def test_it_is_off_until_somebody_picks_something_and_no_program_is_started_for_that(self):
        self.person()
        self.ask("read")
        for where in ("open", "today", "board", "task", "memory"):
            self.ask(where)
        control = self.shown("today")["control"]
        self.assertEqual((control["name"], control["often"], control["says"]), ("Look for me", "never", "The desk looks only when you press the button."))
        self.assertEqual([words for _, words, _, _ in control["options"]], ["Never", "Every day", "On weekdays", "Once a week"])
        self.assertEqual((PLAYED.asked, (self.home / byself.FILE).exists(), "by_itself" in self.saved()), ([], False, False))

    def test_a_time_is_saved_at_once_and_the_task_is_there(self):
        before = self.person()
        got = self.when("weekdays", "18:30")
        self.assertEqual((got["said"], got["refused"]), ("The desk looks by itself on weekdays at 18:30 from now on.", ""))
        self.assertEqual(self.saved(), json.loads(profile.written(before)) | {"by_itself": {"often": "weekdays", "at": "18:30", "day": "Monday"}}, "and nothing else is another one")
        self.assertEqual(list(PLAYED.tasks), [self.name])
        self.assertEqual((timers.there(self.name).days, timers.there(self.name).at), ((0, 1, 2, 3, 4), "18:30"))
        control = got["page"]["itself"]["control"]
        self.assertEqual((control["often"], control["at"]), ("weekdays", "18:30"))
        self.assertRegex(control["says"], r"^It asks the employers you follow, sorts, and stops\. It never applies\. When this computer is off or asleep at that time, it looks about ten minutes after it is "
                                          r"on again and you are logged in\. The next look is .* at 18:30\.$")
        self.assertEqual(self.ask("open")["mark"], got["saved"], "Set up goes on from there")

    def test_the_first_time_is_never_in_the_past(self):
        """Windows would take it for one that was missed, and look right away."""
        self.person()
        for often, now, first in (("every day", MONDAY, "2027-01-25"), ("every day", MONDAY.replace(hour=7, minute=0), "2027-01-26"), ("weekdays", MONDAY + datetime.timedelta(5), "2027-02-01"),
                                  ("once a week", MONDAY.replace(hour=8), "2027-02-01")):
            with on_the_clock(now):
                self.assertEqual(self.when(often)["refused"], "")
            self.assertIn(f"<StartBoundary>{first}T07:00:00</StartBoundary>", PLAYED.tasks[self.name], (often, now))

    def test_never_takes_the_task_off_the_computer(self):
        self.person(often="every day")
        got = self.when("never")
        self.assertEqual(got["said"], "The desk does not look by itself any more. Its task is gone from Windows.")
        self.assertEqual((PLAYED.tasks, self.saved()["by_itself"]["often"], self.saved()["by_itself"]["at"]), ({}, "never", "07:00"), "the time is kept for another day")
        self.assertEqual((self.state()["task"], self.state()["since"]), ("", ""))
        PLAYED.asked.clear()
        self.ask("task")
        self.assertEqual(PLAYED.asked, [], "and Windows is not asked about it any more")

    def test_when_windows_does_not_let_it_go_the_page_says_so_and_it_is_off_all_the_same(self):
        self.person(often="every day")
        PLAYED.refuses["/Delete"] = 0x80070005
        got = self.when("never")
        self.assertEqual(got["said"], "The desk does not look by itself any more. Its task is still in Windows, because that did not work: it said 0x80070005. It does nothing there.")
        self.assertEqual(self.saved()["by_itself"]["often"], "never")
        seen = got["page"]["itself"]
        self.assertEqual((seen["wrong"], seen["press"]), ("It is off here, and its task is still in Windows. It does nothing there, and one press takes it away.", "Take it away"))
        asked = len(self.four.asked)
        byself.run(self.home)
        self.assertEqual(len(self.four.asked), asked, "and that is true")
        PLAYED.refuses.clear()
        got = self.ask("task", right=True, **{"from": "today"})
        self.assertEqual((got["said"], got["itself"]["wrong"], PLAYED.tasks), ("It is set right.", "", {}))

    def test_when_windows_says_no_nothing_is_saved_and_nothing_is_left(self):
        self.person()
        PLAYED.refuses["/Create"] = 0x80070005
        got = self.when()
        self.assertEqual((got["said"], got["refused"]), ("", "Nothing is saved, because Windows did not take the task: it said 0x80070005."))
        self.assertEqual((got["page"]["itself"]["control"]["often"], "by_itself" in self.saved(), PLAYED.tasks, self.state()["task"]), ("never", False, {}, ""))

    def test_when_the_file_cant_be_written_the_task_goes_back_too(self):
        self.person(often="every day")
        with mock.patch.object(server.profile, "save", side_effect=OSError(13, "Permission denied")):
            got = self.when("weekdays", "09:00")
        self.assertIn("can't be written (permission denied)", got["refused"])
        self.assertEqual((timers.there(self.name).days, timers.there(self.name).at, got["page"]["itself"]["wrong"]), (tuple(range(7)), "07:00", ""))

    def test_sites_that_nobody_has_said_yes_to_are_asked_about_first(self):
        self.person(person())
        self.ask("read")   # on Today nobody sees the ticks
        got = self.when()
        self.assertEqual((got["said"], got["refused"], PLAYED.tasks, "by_itself" in self.saved()), ("", "", {}, False))
        seen = got["page"]["itself"]
        self.assertEqual(seen["ask"], {"words": "NHS Jobs and Arbeitnow are ticked because they suit your answers, and you have not said yes to them yet. Should the desk ask them with nobody there, "
                                                "every day at 07:00? What each of them gets stands beside the ticks.", "sites": ["nhs", "arbeitnow"],
                                       "yes": "Yes, ask them every day at 07:00", "no": "No, leave it off"})
        self.assertEqual((seen["control"]["often"], self.shown()["control"]["often"], self.shown()["ask"]), ("every day", "never", None), "without a yes it stays off")
        self.assertEqual(self.when(sites=["nhs"])["page"]["itself"]["ask"], seen["ask"], "a yes to other sites is no yes")
        self.assertEqual(self.when(sites=["nhs", "arbeitnow"])["said"], "The desk looks by itself every day at 07:00 from now on.")
        self.assertEqual((self.saved()["search"], list(PLAYED.tasks)), ({"mind": "no", "sites": ["nhs", "arbeitnow"]}, [self.name]))

    def test_one_site_is_asked_about_as_one(self):
        self.person(person(place={"city": "Belfast"}))
        words = self.when()["page"]["itself"]["ask"]["words"]
        self.assertEqual(words, "Arbeitnow is ticked because it suits your answers, and you have not said yes to it yet. Should the desk ask it with nobody there, every day at 07:00? What it gets stands "
                                "beside the tick.")

    def test_a_press_on_look_now_and_a_tick_are_a_yes(self):
        self.person(person())
        self.ask("search")
        self.ask("read")   # a look after that takes nothing back
        self.assertEqual(self.when()["said"], "The desk looks by itself every day at 07:00 from now on.")
        self.assertEqual(self.saved()["search"]["sites"], ["nhs", "arbeitnow"], "from now on they are the person's own")
        self.person(person())
        (self.home / board.FILE).unlink()
        self.ask("tick", site="teaching", on=True, saved="")
        self.assertNotEqual(self.when()["said"], "")

    def test_an_answer_in_set_up_brings_no_new_site_after_that(self):
        """Another country suits other sites, and nobody has seen a tick there."""
        self.person(person())
        self.ask("search")
        self.when()
        self.save(answers("sam") | {"search": {"mind": "no"}})
        self.assertEqual(sites.ticked(profile.load(self.file)), [])
        self.four.sites.asked.clear()
        self.assertEqual(self.run_it()["how"], "nobody")
        self.assertEqual(self.four.sites.asked, [])

    def test_with_nobody_to_ask_it_stays_off(self):
        for me, words in ((profile.load(answers("grace")), "Add an employer in Set up first."), (person(ticks=[]), "Tick a job site first."), (person(ticks=["reed"]), "Tick a job site first.")):
            self.person(me)
            self.assertEqual(self.when()["refused"], f"Nothing is saved. There is nobody to ask yet. {words}")
        self.file.unlink()
        self.assertEqual(self.when()["refused"], "Nothing is saved, because Set up comes first.")
        self.assertEqual(PLAYED.tasks, {})

    def test_what_makes_no_sense_switches_nothing(self):
        self.person(often="every day")
        for body in ({}, {"often": ""}, {"often": "hourly"}, {"often": "every day", "at": "25:00"}, {"often": ["never"]}, {"often": "once a week", "day": "Someday"}):
            got = self.ask("when", saved="", **{"from": "today"} | body)
            self.assertTrue(got["refused"].startswith("Nothing is saved. "), body)
        self.assertEqual((self.saved()["by_itself"], list(PLAYED.tasks)), (EVERY_DAY, [self.name]))

    def test_a_save_in_set_up_keeps_it_and_cant_change_it(self):
        self.person(often="every day")
        for sent in (answers("grace", name="Gwen", employers=fake_boards.ALL), answers("grace", name="Gwen", employers=fake_boards.ALL) | {"by_itself": {"often": "never"}}):
            got = self.save(sent)
            self.assertTrue(got["words"].startswith("Saved in"))
            self.assertEqual((self.saved().get("by_itself"), self.saved()["name"]), (EVERY_DAY, "Gwen"))
            self.assertIn("When it looks by itself", dict(got["lines"]))
        self.file.unlink()
        self.save(answers("grace") | {"by_itself": EVERY_DAY})
        self.assertNotIn("by_itself", self.saved(), "a form can't switch it on without the computer")

    def test_the_panel_in_set_up_says_what_happens_and_when(self):
        self.person(person(mind="both", employers=fake_boards.ALL))
        before = dict(self.ask("open")["lines"])
        self.ask("search")
        self.when("once a week", "09:15", "Friday")
        lines = dict(self.ask("open")["lines"])
        self.assertNotIn("When it looks by itself", before)
        self.assertEqual(lines.get("When it looks by itself"), "Every Friday at 09:15. The scheduler of this computer starts it then. It sorts what comes in, writes it down and stops. It never applies, and no "
                                                           "AI reads anything. You change that on the Job board.")
        self.assertTrue(lines["Whose jobs it reads"].endswith("each time you press the button on Today or on the Job board, and by itself every Friday at 09:15."), lines["Whose jobs it reads"])
        self.assertEqual((byself.FILE in before["What it writes"], byself.FILE in lines["What it writes"]), (False, True))
        named = shape.summary(profile.load(answers("grace", employers=fake_boards.ALL) | {"by_itself": EVERY_DAY}))
        self.assertEqual(named["Whose jobs it reads"], "The 4 employers you follow, each time you press the button on Today, and by itself every day at 07:00. It does not search anywhere else.")
        self.assertIn("You change that on Today.", named["When it looks by itself"])

    def test_it_is_one_setting_on_the_page_where_it_belongs(self):
        self.person(often="every day")
        self.assertEqual((self.shown("today")["control"]["often"], self.shown("board")), ("every day", None), "somebody who names the employers has it on Today")
        self.save(answers("grace", employers=fake_boards.ALL) | {"search": {"mind": "both"}})
        self.assertEqual(self.shown("board")["control"]["often"], "every day")
        self.assertIsNone(self.shown("today"), "nothing has happened yet")
        self.assertEqual(self.shown("board")["ask"]["yes"], "Yes, ask them too")
        self.run_it()
        today = self.shown("today")
        self.assertEqual((today["control"], today["way"]), (None, {"to": "#board", "words": "Change when it looks, on the Job board"}))
        self.assertTrue(today["went"].startswith("Looked by itself today at "))

    def test_on_linux_it_comes_later_and_nothing_breaks(self):
        self.person()
        with fake_timers.on(""):
            control = self.shown("today")["control"]
            self.assertEqual((control["can"], control["says"]), (False, byself.NOT_HERE))
            self.assertEqual(self.when()["refused"], f"Nothing is saved. {byself.NOT_HERE}")
            profile.save(profile.load(self.saved() | {"by_itself": EVERY_DAY}), self.file)   # a folder that came from a Mac
            for where in ("today", "board", "task", "read"):
                self.ask(where)
            self.assertTrue(self.shown("today")["control"]["can"])
            self.assertEqual(self.when("never")["said"], "The desk does not look by itself any more.")
        self.assertEqual(PLAYED.asked, [])

    def test_without_the_python_that_opens_no_window_it_says_so(self):
        self.person()
        with fake_timers.on("windows", python=""):
            self.assertEqual(self.shown("today")["control"]["says"], byself.NO_QUIET_PYTHON)
            self.assertEqual(self.when()["refused"], f"Nothing is saved. {byself.NO_QUIET_PYTHON}")

    def test_a_key_that_only_one_window_knows_is_no_key_for_a_look_by_itself(self):
        me = person("sam", place={"also": []}, ticks=["himalayas", "reed", "usajobs"])
        with mock.patch.object(desk_itself, "GIVEN", {name: fake.KEYS[name] for name in ("USAJOBS_KEY", "USAJOBS_EMAIL")}):
            self.person(me)
            says = self.when()["page"]["itself"]["control"]["says"]
            self.assertIn("The key for USAJOBS is only known to the window that runs the desk. A look by itself can't see it there, so put it into the file .env.", says)
            self.four.give("usajobs")
            self.assertNotIn("only known to the window", self.shown()["control"]["says"])


class Checked(Itself):
    """What the computer has counts, and not what the file says."""

    def setUp(self):
        super().setUp()
        self.person(often="every day")

    def wrong(self, place: str = "today") -> tuple[str, str]:
        seen = self.ask("task", **{"from": place})["itself"]
        return seen["wrong"], seen["press"]

    def right(self) -> None:
        got = self.ask("task", right=True, **{"from": "today"})
        self.assertEqual((got["said"], got["refused"], got["itself"]["wrong"]), ("It is set right.", "", ""))
        want = timers.plan(self.home, EVERY_DAY)
        got = timers.there(self.name)
        self.assertEqual((got.program, got.words, got.folder, got.days, got.at, got.on), (want.program, want.words, want.folder, want.days, want.at, True))

    def test_everything_is_fine_and_opening_the_page_does_not_wait_for_it(self):
        PLAYED.asked.clear()
        self.assertTrue(self.shown("today")["check"], "the page asks afterwards")
        self.assertEqual(PLAYED.asked, [])
        self.assertEqual(self.wrong(), ("", ""))
        self.assertEqual(len(PLAYED.asked), 1)

    def test_somebody_took_it_away(self):
        PLAYED.tasks.clear()
        self.assertEqual(self.wrong(), ("Windows has no task for it any more, so the desk does not look by itself.", "Set it right"))
        self.assertEqual(self.shown("today")["wrong"], self.wrong()[0], "and the page keeps saying it")
        self.assertNotIn("The next look is", self.shown("today")["control"]["says"], "there is none now")
        self.right()
        self.assertIn("The next look is", self.shown("today")["control"]["says"])

    def test_it_is_checked_each_time_the_desk_opens_and_set_up_says_it_too(self):
        """Set up is the first page, and its panel promises when the desk looks."""
        PLAYED.tasks.clear()
        self.desk = self.start()
        end = time.monotonic() + 20
        while not self.desk.itself.checked["wrong"] and time.monotonic() < end:
            time.sleep(0.02)
        line = dict(self.ask("open")["lines"])["When it looks by itself"]
        self.assertTrue(line.startswith("Every day at 07:00.") and line.endswith("Windows has no task for it any more, so the desk does not look by itself."), line)
        self.right()
        self.assertNotIn("no task", dict(self.ask("open")["lines"])["When it looks by itself"])

    def test_somebody_changed_it(self):
        for swaps, words in (((("<Enabled>true</Enabled>\n    <Hidden>", "<Enabled>false</Enabled>\n    <Hidden>"),), "Its task is switched off in Windows, so the desk does not look by itself."),
                             ((("T07:00:00", "T08:30:00"),), "In Windows its task is set to every day at 08:30, and here it says every day at 07:00."),
                             ((("<DaysInterval>1", "<DaysInterval>3"),), "In Windows its task is set to another time, and here it says every day at 07:00."),
                             (((r"<ScheduleByDay>.*</ScheduleByDay>", "<ScheduleByWeek><DaysOfWeek><Tuesday /></DaysOfWeek></ScheduleByWeek>"),),
                              "In Windows its task is set to every Tuesday at 07:00, and here it says every day at 07:00."),
                             (((r"<Triggers>[\s\S]*</Triggers>", "<Triggers />"),), "In Windows its task is set to another time, and here it says every day at 07:00.")):
            PLAYED.change(self.name, *swaps)
            self.assertEqual(self.wrong(), (words, "Set it right"))
            self.right()

    def test_the_folder_of_the_desk_was_moved(self):
        old = PLAYED.tasks[self.name]
        PLAYED.tasks[self.name] = old.replace(str(ROOT), "D:\\Old\\job-desk")
        self.assertEqual(self.wrong(), ("Its task in Windows starts something else than this desk: D:\\Old\\job-desk.", "Set it right"))
        self.right()

    def test_python_was_updated(self):
        with fake_timers.on("windows", python="C:/Python313/pythonw.exe"):
            self.when(at="07:00")
        self.assertEqual(self.wrong(), ("Its task in Windows starts a Python that is not there any more, so the desk does not look by itself: C:/Python313/pythonw.exe", "Set it right"))
        self.right()

    def test_the_persons_folder_was_moved_and_the_old_task_goes_with_it(self):
        new = self.home.with_name(self.home.name + " moved")
        self.home.rename(new)
        self.assertEqual(server.Folder(new).itself.known()["task"], self.name)
        desk = server.Folder(new)
        seen = desk.task("today")["itself"]
        self.assertEqual((seen["wrong"], seen["press"]), ("This desk was in another folder when you switched that on. The task in Windows still belongs to the old place, so the desk does not look by itself.",
                                                         "Set it right"))
        self.assertEqual(desk.task("today", right=True)["said"], "It is set right.")
        self.assertEqual(list(PLAYED.tasks), [timers.name_of(new)], "and the old one is gone")
        self.assertIn(str(new), PLAYED.tasks[timers.name_of(new)])
        new.rename(self.home)

    def test_switching_it_off_in_the_new_folder_takes_the_old_task_away(self):
        new = self.home.with_name(self.home.name + " moved")
        self.home.rename(new)
        desk = server.Folder(new)
        desk.switch({"often": "never", "at": "07:00", "day": "Monday"}, [], "", "today")
        self.assertEqual(PLAYED.tasks, {})
        new.rename(self.home)

    def test_a_copy_of_the_folder_leaves_the_task_of_the_first_one_alone(self):
        copy = self.home.with_name(self.home.name + " copy")
        shutil.copytree(self.home, copy)
        desk = server.Folder(copy)
        self.assertEqual(desk.task("today")["itself"]["wrong"], "Windows has no task for it, so the desk does not look by itself.")
        desk.task("today", right=True)
        self.assertEqual(set(PLAYED.tasks), {self.name, timers.name_of(copy)})
        desk.switch({"often": "never", "at": "07:00", "day": "Monday"}, [], "", "today")
        self.assertEqual(set(PLAYED.tasks), {self.name})

    def test_a_move_that_windows_refuses_does_not_forget_the_old_task(self):
        new = self.home.with_name(self.home.name + " moved")
        self.home.rename(new)
        desk = server.Folder(new)
        PLAYED.refuses["/Create"] = 0x80070005
        self.assertIn("That did not work, because Windows did not do it: it said 0x80070005.", desk.task("today", right=True)["refused"])
        PLAYED.refuses.clear()
        desk.task("today", right=True)
        self.assertEqual(list(PLAYED.tasks), [timers.name_of(new)])
        new.rename(self.home)

    def test_answers_that_were_put_away_leave_a_task_that_is_named(self):
        profile.save(profile.load(answers("grace", employers=fake_boards.ALL)), self.file)   # somebody starts over
        self.assertEqual(self.wrong(), ("It is off here, and its task is still in Windows. It does nothing there, and one press takes it away.", "Take it away"))
        self.ask("task", right=True, **{"from": "today"})
        self.assertEqual(PLAYED.tasks, {})

    def test_a_scheduler_that_does_not_answer_is_no_reason_to_say_it_is_wrong(self):
        PLAYED.refuses["/Query"] = 0x80041315
        self.assertEqual(self.wrong(), ("The desk can't ask Windows about its task now, because it said 0x80041315.", ""))

    def test_a_question_that_windows_never_answers_has_an_end(self):
        with self.assertRaisesRegex(timers.Refused, "it did not answer"):
            fake_timers.really_start([sys.executable, "-c", "import time; time.sleep(30)"], 0.5)
        self.assertEqual(fake_timers.really_start([sys.executable, "-c", "print('fine'); raise SystemExit(3)"])[0], 3)


# ---------------------------------------------------------------- one look
class Runs(Itself):
    """One look with nobody there. It does what a press does and no more."""

    def test_it_does_the_same_as_a_press_on_get_the_open_jobs(self):
        """The same questions, the same files, the same list. Only the log says that nobody pressed anything."""
        me = person(mind="both", employers=fake_boards.ALL, ticks=["nhs", "arbeitnow"])
        self.person(me, often="every day")
        me = profile.load(self.file)
        (self.home / byself.FILE).unlink()
        self.ask("read")
        pressed, asked = self.everything(), ([one[:2] for one in self.four.asked], [one[:2] for one in self.four.sites.asked])
        page = {part: one for part, one in self.ask("today").items() if part != "itself"}
        for name in pressed:
            (self.home / name).unlink()
        self.four.asked.clear()
        self.four.sites.asked.clear()
        self.person(me)
        self.assertEqual(self.run_it()["how"], "looked")
        after = self.everything()
        self.assertEqual(sorted(asked[0]), sorted(one[:2] for one in self.four.asked))
        self.assertEqual(sorted(asked[1], key=str), sorted((one[:2] for one in self.four.sites.asked), key=str))
        self.assertEqual(set(after) - set(pressed), {byself.FILE}, "and one file more, with how it went")
        clock = lambda words: re.sub(rb"\d\d:\d\d(:\d\d)?|\(mark [0-9a-f]+\)", b"", words)  # noqa: E731
        for name in ("profile.json", "memory/about.md", f"reports/{day.now():%Y-%m-%d}.md", "last_reading.json", "last_look.json"):
            self.assertEqual(clock(after[name]), clock(pressed[name]), name)
        self.assertEqual({part: one for part, one in self.ask("today").items() if part != "itself"} | {"state": ""}, page | {"state": ""})
        self.assertRegex(self.log()[0], r"^- .*: read 29 postings at 4 employers and 16 on 2 job sites\. \d+ reached you\. Free\. It looked by itself at \d\d:\d\d\.$")
        self.assertNotIn("looked by itself", pressed["memory/log.md"].decode())

    def test_the_page_says_how_many_are_new(self):
        self.person(person(mind="both", employers=fake_boards.ALL, ticks=["nhs"]), often="every day")
        before = datetime.datetime.now().replace(hour=6, minute=30, second=0, microsecond=0) - datetime.timedelta(1)
        with on_the_clock(before):
            self.ask("read")
        self.four.sites.jobs["nhs"] += [fake.nhs("Staff Nurse", f"Hospital {n}", days=0) for n in range(3)]
        with on_the_clock(before + datetime.timedelta(1, 1800)):
            self.assertEqual(self.run_it()["new"], 3)
            for place in ("today", "board"):
                self.assertEqual(self.shown(place)["went"], "Looked by itself today at 07:00, 3 new.")
        with on_the_clock(before + datetime.timedelta(2, 900)):
            self.assertEqual(self.shown("today")["went"], "Looked by itself yesterday at 07:00, 3 new.")
        with on_the_clock(before + datetime.timedelta(2, 1800)):
            self.run_it()
            self.assertEqual(self.shown("today")["went"], "Looked by itself today at 07:00, nothing new.")

    def test_a_later_press_that_day_is_the_one_in_the_log(self):
        self.person(often="every day")
        self.run_it()
        self.assertIn("It looked by itself at", self.log()[0])
        self.ask("read")
        self.assertEqual((len(self.log()), "by itself" in self.log()[0]), (1, False), "the line is about the last time")
        self.run_it()
        self.assertEqual((len(self.log()), "by itself" in self.log()[0]), (1, True))
        with mock.patch.object(day, "now", lambda moment=day.now(): moment):
            claude.Chat(self.home).show()   # nobody is asked now, so the line still says it
        self.assertIn("It looked by itself at", self.log()[0])

    def test_a_site_that_nobody_said_yes_to_is_not_asked(self):
        """Also when the answers changed after it was switched on."""
        self.person(often="every day")
        profile.save(profile.load(self.saved() | {"search": {"mind": "both"}}), self.file)
        self.assertEqual(sites.ticked(profile.load(self.file)), ["nhs", "arbeitnow"], "they are ticked by themselves")
        went = self.run_it()
        self.assertEqual((self.four.sites.asked, went["how"], went["unsure"]), ([], "looked", ["nhs", "arbeitnow"]))
        self.assertEqual(len(self.four.asked), 4, "the employers are the person's own")
        self.assertRegex(self.shown("today")["went"], r"NHS Jobs and Arbeitnow were not asked, because you have not said yes to that yet\.$")
        self.assertIn("A look by itself leaves them out until you say yes.", self.shown("board")["ask"]["words"])
        self.assertIn("It asks the employers you follow, sorts", self.shown("board")["control"]["says"])
        self.when(sites=["nhs", "arbeitnow"])
        self.run_it()
        self.assertEqual({site for site, *_ in self.four.sites.asked}, {"nhs", "arbeitnow-uk"})
        profile.save(person(mind="no"), self.file)
        self.assertEqual(self.when("every day")["said"], "")
        profile.save(profile.load(self.saved() | {"by_itself": EVERY_DAY}), self.file)
        (self.home / board.FILE).unlink()
        self.four.sites.asked.clear()
        self.assertEqual((self.run_it()["how"], self.four.sites.asked), ("nobody", []))

    def test_when_it_is_off_by_now_it_asks_nobody_and_takes_itself_away(self):
        self.person(often="every day")
        profile.save(profile.load(self.saved() | {"by_itself": EVERY_DAY | {"often": "never"}}), self.file)   # by hand
        before = self.everything()
        self.assertEqual(byself.run(self.home), 0)
        self.assertEqual((PLAYED.tasks, self.four.asked, self.everything()), ({}, [], before))

    def test_a_task_that_finds_no_desk_says_nothing_and_does_nothing(self):
        gone = self.home / "gone"
        PLAYED.tasks[timers.name_of(gone)] = PLAYED.tasks[self.name] = "<Task />"
        self.assertEqual(byself.run(gone), 0)
        self.assertEqual((gone.exists(), list(PLAYED.tasks), self.four.asked, self.files()), (False, [self.name], [], []), "and takes itself off the computer")
        PLAYED.asked.clear()
        self.assertEqual(byself.run(self.home / "disk" / "that is not plugged in"), 0)
        self.assertEqual(PLAYED.asked, [], "it may come back")

    def test_the_program_that_windows_starts(self):
        """The real one, with no window to print to. It finds nobody, so it does nothing."""
        nowhere = str(self.home / "no disk" / "my_desk")
        got = subprocess.run([sys.executable, str(ROOT / "look_for_me.py"), nowhere], capture_output=True, text=True, timeout=60, cwd=self.home)
        self.assertEqual((got.returncode, got.stdout, got.stderr, self.files()), (0, "", "", []))
        quiet = Path(sys.executable).with_name("pythonw.exe")
        if quiet.is_file():
            self.assertEqual(subprocess.run([str(quiet), str(ROOT / "look_for_me.py"), nowhere], timeout=60, cwd=self.home).returncode, 0)
        got = subprocess.run([sys.executable, str(ROOT / "look_for_me.py")], capture_output=True, text=True, timeout=60)
        self.assertEqual((got.returncode, "you don't have to start it yourself" in " ".join(got.stdout.split())), (2, True))

    def test_why_it_did_not_look(self):
        self.person(often="every day")
        self.file.write_text("{", encoding="utf-8")
        self.assertEqual(self.run_it()["how"], "broken")
        self.person(often="every day")
        self.assertRegex(self.shown("today")["went"], r"^It did not look by itself today at \d\d:\d\d, because the desk could not use your answers\.$")
        self.save(answers("grace"))
        self.run_it()
        self.assertRegex(self.shown("today")["went"], r"^It did not look by itself today at \d\d:\d\d, because there is nobody to ask\.$")
        self.person(profile.load(self.saved() | {"employers": fake_boards.ALL}))
        waited = []
        with mock.patch.object(byself.socket, "getaddrinfo", side_effect=OSError(11001, "getaddrinfo failed")), mock.patch.object(byself.time, "sleep", waited.append):
            self.assertEqual(self.run_it()["how"], "offline")
        self.assertEqual((waited, self.four.asked), (list(byself.NO_NET), []))
        self.assertRegex(self.shown("today")["went"], r", because this computer had no network\.$")

    def test_a_computer_that_just_woke_up_gets_a_moment(self):
        self.person(often="every day")
        tries, waited = [], []

        def find(host, port):
            tries.append(host)
            if len(waited) < 3:
                raise OSError(11001, "getaddrinfo failed")

        with mock.patch.object(byself.socket, "getaddrinfo", find), mock.patch.object(byself.time, "sleep", waited.append):
            self.assertTrue(byself._online(["https://api.lever.co/v0/postings/x"]))
        self.assertEqual((set(tries), waited), ({"api.lever.co"}, [0, 10, 20]))

    def test_a_key_that_was_refused_and_somebody_who_was_silent(self):
        self.four.give("reed", REED_KEY="a-wrong-one")
        self.person(person(mind="both", employers=fake_boards.ALL[:2], ticks=["nhs", "reed"]), often="every day")
        self.four.sites.trouble["nhs"] = "broken"
        self.run_it()
        for place in ("today", "board"):
            self.assertRegex(self.shown(place)["went"], r"^Looked by itself today at \d\d:\d\d\. Reed did not take your key\. 1 of the 4 it asked did not answer\.$")
        self.four.take()
        self.run_it()
        self.assertRegex(self.shown("board")["went"], r"Reed was not asked, because its key is not in \.env\.")
        self.assertNotIn("a-wrong-one", (self.home / byself.FILE).read_text(encoding="utf-8"))

    def test_when_nobody_answers(self):
        self.person(profile.load(answers("grace", employers=["https://jobs.lever.co/silent", "https://jobs.lever.co/broken"])), often="every day")
        self.assertEqual(self.run_it()["how"], "silent")
        self.assertRegex(self.shown("today")["went"], r"^It tried to look by itself today at \d\d:\d\d, and nobody that it asked sent anything\.$")

    def test_a_surprise_is_kept_by_its_kind_and_its_place_and_never_by_its_words(self):
        """Nobody sees a window, so it is said on the page. There is nothing to print to, and that is no reason to fall over."""
        self.person(often="every day")
        with mock.patch.object(server.Folder, "_leave_behind", side_effect=ValueError("https://example.org/?key=SECRET")), mock.patch.object(sys, "stdout", None), mock.patch.object(sys, "stderr", None):
            went = self.run_it()
        self.assertEqual((went["how"], re.sub(r"\d+", "7", went["what"])), ("wrong", "ValueError in mock.py, line 7"))
        self.assertRegex(self.shown("today")["went"], r"^It began to look by itself today at \d\d:\d\d, and something in the desk went wrong: ValueError in mock\.py, line \d+\. Press the button to look now\.$")
        with mock.patch.object(day, "now", lambda moment=day.now() + datetime.timedelta(minutes=5): moment):
            self.ask("read")
            self.assertRegex(self.shown("today")["went"], r"went wrong: ValueError in mock\.py, line \d+\.$", "and nobody is sent to a button that was pressed")
        with mock.patch.dict(boards.SHAPES, ashby=lambda j: 1 / 0), mock.patch.object(sys, "stdout", None), mock.patch.object(sys, "stderr", None):
            went = self.run_it()
        self.assertEqual((went["how"], went["silent"]), ("looked", 1))
        self.assertRegex(" ".join(went["odd"]), r"^ZeroDivisionError in test_byself\.py, line \d+$")
        self.assertRegex(self.shown("today")["went"], r"Something in the desk itself went wrong on the way: ZeroDivisionError in test_byself\.py, line \d+\.")
        self.assertNotIn("SECRET", (self.home / byself.FILE).read_text(encoding="utf-8"))

    def test_one_that_hangs_ends_itself_and_says_so(self):
        """Windows ends it after half an hour, and nothing ends it on a Mac."""
        self.assertLess(byself.LIMIT, 30 * 60)
        self.person(often="every day")
        code = ("byself.LIMIT = 0.3\nserver.Folder.look_by_itself = lambda *more: time.sleep(60)\n"
                "raise SystemExit(byself.run(Path(sys.argv[2])))\n")
        start = time.monotonic()
        one = child(code, str(self.home))
        one.communicate(timeout=50)
        self.assertLess(time.monotonic() - start, 40)
        self.assertEqual((one.returncode, self.state()["run"]["how"]), (1, "late"))
        self.assertRegex(self.shown("today")["went"], r"was not done after half an hour, so it stopped\.$")

    def test_one_that_was_cut_off_in_the_middle(self):
        self.person(often="every day")
        self.four.wait = 5
        one = child(PLAY + "print('in', flush=True)\nbyself.run(Path(sys.argv[2]))\n", str(self.home), self.how())
        self.addCleanup(one.communicate)
        self.assertEqual(one.stdout.readline(), "in\n")
        self.wait_until(lambda: self.four.asked)
        self.assertEqual(self.shown("today")["went"], "It is looking by itself right now. What it finds shows up when you come back to this page.")
        one.kill()
        one.wait(20)
        self.four.wait = 0
        self.assertRegex(self.shown("today")["went"], r"^It began to look by itself today at \d\d:\d\d and broke off\. Most likely this computer was switched off in the middle\.$")
        self.assertEqual(self.run_it()["how"], "looked", "and it holds up nobody")

    def how(self) -> str:
        return json.dumps({"boards": dict(boards.ASK), "sites": dict(sites.ASK), "whose": boards.WHOSE, "pause": boards.PAUSE})

    def wait_until(self, true) -> None:
        end = time.monotonic() + 30
        while not true():
            self.assertLess(time.monotonic(), end)
            time.sleep(0.02)

    def test_nobody_reads_with_an_ai_as_long_as_no_number_was_allowed_for_that(self):
        """Not even for somebody who has 50 in Set up, because that is for a press. And for somebody who picked nobody no text is kept either."""
        self.person(profile.load(answers("grace", employers=fake_boards.ALL, reader={"model": "code", "without_asking": 50})), often="every day")
        with mock.patch.object(server.handed.Handed, "give", side_effect=AssertionError):
            self.assertEqual((said := self.run_it())["how"], "looked")
        self.assertEqual(said["reading"], {})
        self.assertEqual([name for name in self.files() if "claude" in name or "private" in name or "tracker" in name], ["claude_reading.json"])
        (self.home / "claude_reading.json").unlink()
        self.person(profile.load(answers("grace", employers=fake_boards.ALL, reader={"model": "none", "without_asking": 50})), often="every day")
        with mock.patch.object(server.handed.Handed, "give", side_effect=AssertionError), mock.patch.object(server.handed.Handed, "renew", side_effect=AssertionError):
            self.assertEqual(self.run_it()["how"], "looked")
        self.assertNotIn("claude_reading.json", self.files())


PLAY = ("how = json.loads(sys.argv[3])\nboards.ASK.update(how['boards'])\nsites.ASK.update(how['sites'])\nboards.WHOSE, boards.PAUSE = how['whose'], how['pause']\n")


class Missed(Itself):
    """A look that was due and did not happen."""

    def setUp(self):
        super().setUp()
        with on_the_clock(MONDAY):
            self.person(often="weekdays")

    def went(self, now: datetime.datetime, place: str = "today") -> str:
        with on_the_clock(now):
            self.ask("task", **{"from": place})
            return self.shown(place)["went"]

    def test_it_is_said_with_the_likely_reason(self):
        self.assertEqual(self.went(MONDAY), "", "it was not due yet")
        self.assertEqual(self.went(MONDAY.replace(hour=7, minute=1)), "", "it can start a little late")
        why = (" Most likely this computer was off or asleep then, or you were not logged in, or there was no network. Windows makes up for it about ten minutes after that is over. If it has been over for "
               "longer, press the button.")
        self.assertEqual(self.went(MONDAY.replace(hour=7, minute=5)), f"It did not look by itself today at 07:00.{why}")
        self.assertEqual(self.went(MONDAY + datetime.timedelta(1)), f"It did not look by itself yesterday at 07:00.{why}")
        self.assertEqual(self.went(MONDAY + datetime.timedelta(6)), f"It did not look by itself on 29 January 2027 at 07:00.{why}")

    def test_somebody_who_looked_since_is_not_sent_to_the_button(self):
        """The reason still stands there. A press that nobody answered changes nothing, and neither does the one of yesterday."""
        press, nine = "If it has been over for longer, press the button.", MONDAY.replace(hour=9)
        for me, place, button in ((None, "today", "read"), (person(ticks=["nhs"]), "board", "search")):
            with self.subTest(button):
                for name in (byself.FILE, "last_reading.json", board.FILE):   # two people, and neither knows the other
                    (self.home / name).unlink(missing_ok=True)
                with on_the_clock(MONDAY):
                    self.person(me, often="weekdays")
                with on_the_clock(nine), mock.patch.object(boards, "_ask", side_effect=OSError(10054, "reset")):
                    self.ask(button)
                self.assertIn(press, self.went(nine, place))
                with on_the_clock(nine):
                    self.ask(button)
                self.assertRegex(self.went(nine, place), r"^It did not look by itself today at 07:00\. Most likely .* about ten minutes after that is over\.$")
                self.assertIn(press, self.went(MONDAY + datetime.timedelta(1, 3600), place))

    def test_one_that_came_late_is_no_missed_one(self):
        with on_the_clock(MONDAY.replace(hour=9, minute=12)):
            self.run_it()
        self.assertEqual(self.went(MONDAY.replace(hour=10)), "Looked by itself today at 09:12.")
        self.assertIn("It did not look by itself today at 07:00.", self.went(MONDAY + datetime.timedelta(1, 3600)))

    def test_when_the_task_is_wrong_that_is_the_reason(self):
        PLAYED.tasks.clear()
        self.assertEqual(self.went(MONDAY.replace(hour=8)), "It did not look by itself today at 07:00.")
        self.assertIn("has no task for it any more", self.shown("today")["wrong"])

    def test_a_time_from_before_it_was_switched_on_was_not_missed(self):
        with on_the_clock(MONDAY.replace(hour=8)):
            self.when("every day")
            self.assertEqual(self.went(MONDAY.replace(hour=9)), "")
        self.assertIn("did not look by itself today", self.went(MONDAY + datetime.timedelta(1, 3600)))


class Weekly(Itself):
    """The list of Adzuna is hidden after a week, and a look once a week can begin a little late."""

    def test_the_board_is_not_empty_for_the_hour_that_a_weekly_look_is_late(self):
        self.four.give("adzuna")
        me = person("sam", place={"also": []}, ticks=["adzuna"])
        for setting, days, there in (({}, 7.05, False), ({"often": "every day"}, 7.05, False), ({"often": "once a week"}, 7.05, True), ({"often": "once a week"}, 8.1, False)):
            with self.subTest(setting, days=days):
                self.person(me, **setting)
                self.ask("search")
                with later(days):
                    page = self.ask("board")
                    self.assertEqual((bool(page["fits"]["jobs"]), "are not shown any more" in " ".join(page["notes"])), (there, not there))


# ---------------------------------------------------------------- two programs at once
class TakingTurns(Itself):
    """The page, a look by itself and Claude Code are three programs. A service hears from one of them at a time, and never sooner than a second after another."""

    how, wait_until = Runs.how, Runs.wait_until

    def test_two_programs_share_the_second(self):
        self.four.jobs["lever"] |= {name: [] for name in ("alder", "birch", "cedar")}
        code = PLAY + ("with fake_boards.watched() as seen:\n    print('ready', flush=True)\n    sys.stdin.readline()\n"
                       "    boards.read(boards.find('https://jobs.lever.co/' + sys.argv[2]))\nprint(json.dumps(seen), flush=True)\n")
        with mock.patch.object(boards, "PAUSE", PAUSE):
            others = [child(code, name, self.how()) for name in ("alder", "birch")]
            for one in others:
                self.assertEqual(one.stdout.readline(), "ready\n")
            for one in others:
                one.stdin.write("go\n")
                one.stdin.flush()
            with fake_boards.watched() as mine:
                boards.read(boards.find("https://jobs.lever.co/cedar"))
        times = sorted([start for _, start, _ in mine] + [json.loads(one.communicate(timeout=40)[0])[0][1] for one in others])
        self.assertEqual(len(times), 3)
        for one, after in zip(times, times[1:]):
            self.assertGreaterEqual(after - one, 0.99)
        self.assertLess(times[-1] - times[0], 15, "and nobody waits longer than that")

    def test_a_program_that_ends_right_after_its_question_is_not_forgotten(self):
        """Nobody else knows yet when it asked. So it does not end before the second is over."""
        self.four.jobs["lever"] |= {"alder": []}
        code = PLAY + "boards.read(boards.find('https://jobs.lever.co/alder'))\nprint(time.monotonic(), flush=True)\n"
        with mock.patch.object(boards, "PAUSE", PAUSE):
            one = child(code, "", self.how())
            asked = float(one.stdout.readline())
            one.communicate(timeout=30)
        self.assertGreaterEqual(time.monotonic() - asked, 0.8)

    def test_a_program_that_is_killed_while_it_asks_holds_nobody_up(self):
        self.four.wait = 20
        one = child(PLAY + "boards.read(boards.find('https://jobs.lever.co/pellbrook'))\n", "", self.how())
        self.addCleanup(one.communicate)
        self.wait_until(lambda: self.four.asked)
        self.assertTrue(turns.shared(f"asking {boards.WHOSE}lever").taken())
        one.kill()
        one.wait(20)
        self.four.wait = 0
        start = time.monotonic()
        self.assertEqual(len(boards.read(boards.find("https://jobs.lever.co/pellbrook"))["jobs"]), 5)
        self.assertLess(time.monotonic() - start, 15)

    def test_somebody_who_waits_too_long_does_not_ask(self):
        turn = turns.shared(f"asking {boards.WHOSE}lever")
        self.assertTrue(turn.take(1))
        try:
            with mock.patch.object(boards, "PATIENCE", 0.3), self.assertRaisesRegex(boards.NoAnswer, "Lever took too long"):
                boards.read(boards.find("https://jobs.lever.co/pellbrook"))
        finally:
            turn.give()
        self.assertEqual(self.four.asked, [])

    def test_a_number_from_before_the_computer_was_started_again_holds_nobody_up(self):
        turn = turns.shared(f"asking {boards.WHOSE}lever")
        with turn:
            turn.put(0, time.monotonic() + 100_000)
        start = time.monotonic()
        with mock.patch.object(boards, "PAUSE", PAUSE):
            boards.read(boards.find("https://jobs.lever.co/pellbrook"))
        self.assertLess(time.monotonic() - start, 10)

    def both(self, code: str) -> subprocess.Popen:
        """The other program begins, and is asking somebody when this comes back. Its first questions take two seconds, and everything after them no time, so
        whoever comes now comes in the middle, also on a computer that is busy."""
        self.four.wait = 2
        one = child(PLAY + code, str(self.home), self.how())
        self.addCleanup(one.communicate)
        self.wait_until(lambda: self.four.asked and self.four.sites.asked)
        quick = threading.Timer(0.5, setattr, (self.four, "wait", 0))
        quick.start()
        self.addCleanup(quick.join)
        return one

    def asked(self) -> tuple[int, int]:
        return len(self.four.asked), len(self.four.sites.asked)

    def test_a_press_during_a_look_by_itself_is_content_with_what_it_gets(self):
        me = person(mind="both", employers=fake_boards.ALL, ticks=["nhs", "arbeitnow"])
        self.person(me, often="every day")
        one = self.both("byself.run(Path(sys.argv[2]))\n")
        page = self.ask("read")
        one.communicate(timeout=60)
        self.assertEqual(self.asked()[0], 4, "every employer is asked once")
        self.assertEqual(len(self.four.sites.questions("nhs")), len({json.dumps(words, sort_keys=True) for words in self.four.sites.questions("nhs")}), "and every site too")
        self.assertRegex(page["state"], r"29 open jobs at 4 employers and 16 jobs on 2 job sites\.")
        self.assertEqual((len(self.log()), "by itself" in self.log()[0]), (1, True))
        before = self.asked()
        self.ask("search")
        self.assertGreater(self.asked()[1], before[1], "a press after that is a look of its own")

    def test_a_look_by_itself_during_a_press_is_content_too(self):
        self.person(person(mind="both", employers=fake_boards.ALL, ticks=["nhs", "arbeitnow"]), often="every day")
        one = self.both("server.Folder(Path(sys.argv[2])).today(read=True)\n")
        went = self.run_it()
        one.communicate(timeout=60)
        self.assertEqual((self.asked()[0], went["how"], went["asked"]), (4, "looked", 6))
        self.assertNotIn("by itself", self.log()[0], "somebody pressed a button")

    def test_somebody_who_comes_when_half_of_a_look_is_over_asks_nobody_again(self):
        """The employers have answered, and the job sites have not."""
        self.person(person(mind="both", employers=fake_boards.ALL, ticks=["nhs"]))
        half, go_on, real, got = threading.Event(), threading.Event(), server.Folder._look, []

        def slow(*words):
            half.set()
            go_on.wait(20)
            return real(*words)

        with mock.patch.object(server.Folder, "_look", slow):
            first, second = (threading.Thread(target=lambda: got.append(self.ask("read"))) for _ in range(2))
            first.start()
            half.wait(20)
            self.wait_until(lambda: (self.home / "last_reading.json").exists())
            second.start()
            time.sleep(0.4)
            go_on.set()
            for one in (first, second):
                one.join(30)
        self.assertEqual((len(got), len(self.four.asked)), (2, 4))

    def test_when_the_first_one_is_killed_the_second_one_asks(self):
        self.person(person(mind="both", employers=fake_boards.ALL, ticks=["nhs"]), often="every day")
        one = self.both("byself.run(Path(sys.argv[2]))\n")
        got = []
        here = threading.Thread(target=lambda: got.append(server.Folder(self.home).today(read=True)))
        here.start()
        time.sleep(0.3)
        one.kill()
        here.join(40)
        self.assertRegex(got[0]["state"], "29 open jobs at 4 employers")

    def test_two_looks_by_themselves_are_one(self):
        self.person(often="every day")
        self.four.wait = 0.5
        one = child(PLAY + "byself.run(Path(sys.argv[2]))\n", str(self.home), self.how())
        self.addCleanup(one.communicate)
        self.wait_until(lambda: self.four.asked)
        with mock.patch.object(byself.Itself, "keep", side_effect=AssertionError("the second one has nothing to say")), mock.patch.object(turns.Shared, "take", lambda turn, seconds=0: False):
            self.assertEqual(byself.run(self.home), 0)
        one.communicate(timeout=60)
        self.assertEqual((len(self.four.asked), self.state()["run"]["how"]), (4, "looked"))

    def test_claude_code_during_a_look_by_itself_says_that_the_texts_are_missing(self):
        self.person(person(mind="both", employers=fake_boards.ALL, ticks=["nhs"], reader={"model": "code"}), often="every day")
        one = self.both("byself.run(Path(sys.argv[2]))\n")
        code, said = claude.run(self.home, ["morning"])
        one.communicate(timeout=60)
        self.assertEqual((code, self.asked()[0]), (0, 4))
        self.assertIn("Somebody else asked at the same moment, the page or a look by itself. So nobody was asked twice", said)
        self.assertNotIn("Somebody else asked", claude.run(self.home, ["morning"])[1])

    def test_what_somebody_saved_during_a_look_stays(self):
        """An employer that was added and a tick that was made while the desk asked. The look began before them and writes its files after them."""
        self.person(person(mind="both", employers=fake_boards.ALL[:1], ticks=["nhs", "arbeitnow"]), often="every day")
        self.four.wait = 0.25
        one = child(PLAY + "byself.run(Path(sys.argv[2]))\n", str(self.home), self.how())
        self.addCleanup(one.communicate)
        self.wait_until(lambda: self.four.asked and self.four.sites.asked)
        self.ask("employer", address=fake_boards.ALL[1])
        self.save(json.loads(json.dumps(person(mind="both", employers=fake_boards.ALL[:2]))))
        self.ask("tick", site="arbeitnow", on=False, saved="")
        one.communicate(timeout=60)
        self.assertEqual([line["words"] for line in self.ask("today")["employers"]], ["17 open jobs", "5 open jobs"], "nobody has to be asked again")
        self.assertEqual((self.saved()["search"]["sites"], list(json.loads((self.home / board.FILE).read_text(encoding="utf-8"))["sites"])), (["nhs"], ["nhs"]))

    def test_what_another_program_wrote_later_wins_over_what_could_not_be_written(self):
        self.person()
        with mock.patch.object(profile, "put", side_effect=OSError(28, "No space left on device")):
            self.desk.reading.ask(server.following(profile.load(self.file)))
            self.assertIn("can't be kept", self.desk.reading.keep(server.following(profile.load(self.file))))
        self.four.jobs["lever"]["pellbrook"] = []
        other = server.Folder(self.home)
        with later(0.01):
            other.today(read=True)
        self.assertEqual(self.ask("today")["employers"][1]["words"], "No open jobs now")


class Chatted(Itself):
    """Claude Code sees when the desk looks by itself, and can't change it."""

    def say(self, *words: str) -> tuple[int, str]:
        return claude.run(self.home, list(words))

    def test_it_is_shown_and_only_the_page_can_change_it(self):
        self.person()
        said = self.say("setup")[1]
        self.assertIn(f'LOOK FOR ME\n  by_itself: "Look for me" Now "Never".\n    {claude.ALSO_ON_THE_PAGE}', said)
        self.when("weekdays", "06:45")
        said = self.say("setup")[1]
        self.assertIn('"Look for me" Now "On weekdays at 06:45".', said)
        self.assertIn("When it looks by itself: On weekdays at 06:45.", said)
        mark = re.findall(r"save ([0-9a-f]{12})$", said)[0]
        for given in ({"by_itself.often": "never"}, {"by_itself": {"often": "never"}}, {"by_itself.at": "05:00", "name": "Gwen"}):
            (self.home / claude.FROM_CLAUDE).write_text(json.dumps(given), encoding="utf-8")
            self.assertEqual(self.say("save", mark), (2, f"Nothing is saved. {claude.ALSO_ON_THE_PAGE}"))
        (self.home / claude.FROM_CLAUDE).write_text(json.dumps({"name": "Gwen"}), encoding="utf-8")
        self.assertEqual(self.say("save", mark)[0], 0)
        self.assertEqual((self.saved()["name"], self.saved()["by_itself"]["at"], list(PLAYED.tasks)), ("Gwen", "06:45", [self.name]))

    def test_two_people_who_differ_in_what_is_private_leave_the_same_behind(self):
        """What a look by itself writes where Claude may read, and what the job sites hear."""
        found = []
        for much in (True, False):
            for name in self.files():
                (self.home / name).unlink()
            self.four.sites.asked.clear()
            raw = answers("grace", employers=fake_boards.ALL, pay={"lowest": 45678 if much else 0}, deal_breakers={"degree": "rule out", "permit": "rule out"} if much else {})
            with on_the_clock(MONDAY):
                self.person(profile.load(raw | {"search": {"mind": "both", "sites": ["nhs"]}}), often="every day")
                if much:
                    (self.home / "pay_rules.md").write_text("- [x] Skip jobs that pay \u00a344,000 a year or less.\n", encoding="utf-8")
                self.run_it()
                open_ones = {name: words for name, words in self.everything().items() if name.startswith(("memory/", "reports/"))}
                found.append((open_ones, self.say("setup")[1], self.say("memory")[1], [one[:2] for one in self.four.sites.asked]))
        self.assertEqual(found[0], found[1])
        self.assertIn(b"It looked by itself at 06:30.", found[0][0]["memory/log.md"])


class DemoByItself(unittest.TestCase):
    """python tests/demo_page.py grace --by-itself, for somebody who only looks around."""

    def test_it_looked_this_morning_and_no_task_is_on_the_computer(self):
        seen = {}
        PLAYED.clear()
        self.addCleanup(PLAYED.clear)

        def look(words: list) -> int:
            desk = server.Folder(Path(os.environ["JOBDESK_FOLDER"]))
            seen.update(board=desk.board(), today=desk.today(), task=desk.task("board"))
            return 0

        with fake_timers.on("windows", python=sys.executable), mock.patch("sys.argv", ["demo_page.py", "grace", "--by-itself"]), mock.patch.object(test_page.open_desk, "main", look), (
                mock.patch.dict("os.environ")), mock.patch.object(fake_boards, "go_online"):
            self.assertEqual(demo_page.main(), 0)
        for page in ("board", "today"):
            self.assertRegex(seen[page]["itself"]["went"], r"^Looked by itself (today|yesterday) at 07:00, 3 new\.$")
        self.assertEqual((seen["task"]["itself"]["wrong"], len(PLAYED.tasks), seen["board"]["itself"]["control"]["often"]), ("", 1, "every day"))
        self.assertEqual({Path(words[0]).name for words in PLAYED.asked}, {"schtasks.exe"}, "and those were played")

    def test_nothing_the_tests_and_the_demo_do_reaches_the_real_scheduler(self):
        self.assertIs(timers._start, PLAYED)
        self.assertNotIn("LaunchAgents", str(timers._agent("one")))
        for file in (ROOT / "tests").glob("test_*.py"):
            self.assertRegex(file.read_text(encoding="utf-8"), r"(?m)^import (?:fake_boards|test_page)\b", f"{file.name} could reach the real one")


if __name__ == "__main__":
    unittest.main()
