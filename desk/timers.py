"""The scheduler of the computer, which starts a look at the time somebody picked. So nothing of the desk keeps running between two looks.

    kind()                      "windows", "mac", or "" where the desk can't do it yet
    name_of(home)               what it is called there: "Job desk, look for me (3f2a91)". The letters stand for the person's folder
    plan(home, setting)         the task the way it has to be. put(name, task, first) makes it so
    there(name)                 the task the way the computer has it now, or None when there is none
    away(name)                  takes it off the computer

On Windows it is a task in the Task Scheduler, and on a Mac a launch agent. Both are under the person's own name, with no administrator rights and no
password, and hold nothing about the person: only which program to start, the folder of the desk and the person's folder. The desk starts two programs for
this and no other: schtasks.exe, which is a part of Windows, or launchctl, which is a part of macOS. See _start().

What such a program prints is in the language of the computer. So nothing here goes by its words, only by its numbers and by the XML of the task. Nobody
has tried the launch agent on a real Mac yet."""
import hashlib
import os
import plistlib
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ElementTree
from datetime import datetime
from pathlib import Path
from typing import NamedTuple
from xml.sax.saxutils import escape

from . import ROOT, turns
from .profile import WEEK

PROGRAM = "look_for_me.py"
HALF_AN_HOUR = "PT30M"          # as Windows writes it. After that it ends a look that hangs
NONE_THERE = (0x80070002, 0x80070003)   # what Windows says when there is no task with this name
DAYS = {"every day": tuple(range(7)), "weekdays": tuple(range(5))}
_TASK = "{http://schemas.microsoft.com/windows/2004/02/mit/task}"


class Refused(Exception):
    """The computer did not do it. The words say what it answered, in a piece of a sentence."""


class Task(NamedTuple):
    program: str        # the Python that is started
    words: str          # what comes behind it: the program of the desk and the person's folder
    folder: str         # the folder of the desk
    days: tuple | None  # 0 is Monday. None when it is set to something the desk never sets
    at: str
    on: bool = True


def kind() -> str:
    return {"win32": "windows", "darwin": "mac"}.get(sys.platform, "")


def python() -> str:
    """The Python that runs the desk now, in the kind that opens no window. On Windows that is another file beside it, and empty when there is none."""
    here = Path(sys.executable or "python")
    if kind() != "windows":
        return str(here)
    quiet = here.with_name("pythonw.exe")
    return str(quiet) if quiet.is_file() else ""


def _letters(home: Path) -> str:
    return hashlib.sha256(turns.of(home).encode("utf-8", "replace")).hexdigest()[:6]


def name_of(home: Path) -> str:
    """Two desks on one computer have two names, so neither takes the task of the other."""
    return f"job-desk.look-for-me.{_letters(home)}" if kind() == "mac" else f"Job desk, look for me ({_letters(home)})"


def plan(home: Path, setting: dict) -> Task:
    days = DAYS.get(setting["often"]) or (WEEK.index(setting["day"]),)
    return Task(python(), _line([str(ROOT / PROGRAM), str(Path(home).resolve())]), str(ROOT), days, setting["at"])


def _line(words: list[str]) -> str:
    """Windows wants everything behind the program in one line. A Mac wants a list, so there nothing can be mixed up either."""
    return subprocess.list2cmdline(words) if kind() == "windows" else "\0".join(words)


# ---------------------------------------------------------------- starting a program
def _start(words: list[str], seconds: float = 20) -> tuple[int, bytes]:
    """The only place where the desk starts one of these two. It gets no window, can ask nothing, and is ended when it takes too long."""
    try:
        got = subprocess.run(words, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=seconds,
                             **({"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}))
    except (OSError, subprocess.SubprocessError):
        raise Refused("it did not answer") from None
    return got.returncode & 0xFFFFFFFF, got.stdout


# ---------------------------------------------------------------- Windows
def _schtasks(*words: str) -> tuple[int, bytes]:
    """The number it ends with is a number of Windows itself then, the same in every language."""
    return _start([str(Path(os.environ.get("SystemRoot") or r"C:\Windows", "System32", "schtasks.exe")), *words, "/HRESULT"])


def as_xml(name: str, task: Task, first: datetime) -> str:
    """The task the way Windows wants to have it. `first` is the first time it is due, on the clock of this computer and without a time zone, so that seven
    o'clock stays seven o'clock in summer. It is never in the past, or Windows would take the first look for one that was missed."""
    if len(task.days) == 7:
        when = "<ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>"
    else:
        when = f"<ScheduleByWeek><WeeksInterval>1</WeeksInterval><DaysOfWeek>{''.join(f'<{WEEK[day]} />' for day in task.days)}</DaysOfWeek></ScheduleByWeek>"
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="{_TASK[1:-1]}">
  <RegistrationInfo>
    <Description>Job desk looks for open jobs at the time that was picked on its page, and is switched off there too. This task only holds which program to start and which folders.</Description>
    <URI>\\{escape(name)}</URI>
  </RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>{first:%Y-%m-%dT%H:%M:%S}</StartBoundary>
      <Enabled>true</Enabled>
      {when}
    </CalendarTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>true</RunOnlyIfNetworkAvailable>
    <IdleSettings>
      <StopOnIdleEnd>false</StopOnIdleEnd>
      <RestartOnIdle>false</RestartOnIdle>
    </IdleSettings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>{HALF_AN_HOUR}</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{escape(task.program)}</Command>
      <Arguments>{escape(task.words)}</Arguments>
      <WorkingDirectory>{escape(task.folder)}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


def _put_windows(name: str, task: Task, first: datetime) -> None:
    with tempfile.TemporaryDirectory(prefix="jobdesk-task-", ignore_cleanup_errors=True) as room:
        file = Path(room, "task.xml")
        file.write_bytes(as_xml(name, task, first).encode("utf-16"))
        code, _ = _schtasks("/Create", "/TN", name, "/XML", str(file), "/F")
    if code:
        raise Refused(f"it said 0x{code:08X}")


def _when(trigger) -> tuple[tuple | None, str]:
    """On which days and at what time, or None when somebody made something else out of it."""
    parts = {part.tag.removeprefix(_TASK): part for part in trigger}
    start = (parts["StartBoundary"].text or "") if "StartBoundary" in parts else ""
    at, days = start[11:16], None
    if trigger.tag != f"{_TASK}CalendarTrigger" or not set(parts) <= {"StartBoundary", "Enabled", "ScheduleByDay", "ScheduleByWeek"} or len(start) != 19:
        return None, at
    if "ScheduleByDay" in parts and parts["ScheduleByDay"].findtext(f"{_TASK}DaysInterval", "1") == "1":
        days = DAYS["every day"]
    elif "ScheduleByWeek" in parts and parts["ScheduleByWeek"].findtext(f"{_TASK}WeeksInterval", "1") == "1":
        named = {day.tag.removeprefix(_TASK) for day in parts["ScheduleByWeek"].iterfind(f"{_TASK}DaysOfWeek/*")}
        days = tuple(n for n, day in enumerate(WEEK) if day in named)
    return days, at


def _there_windows(name: str) -> Task | None:
    code, said = _schtasks("/Query", "/TN", name, "/XML")
    if code in NONE_THERE:
        return None
    if code:
        raise Refused(f"it said 0x{code:08X}")
    # It says UTF-16 at the top and prints the letters of the terminal. A letter that is not among those is a question mark then, see same().
    words = said.decode("utf-16") if said[:2] in (b"\xff\xfe", b"\xfe\xff") else said.decode("oem" if os.name == "nt" else "utf-8", "replace")
    try:
        task = ElementTree.fromstring(re.sub(r"^\s*<\?xml[^>]*\?>", "", words))
        triggers, run = list(task.find(f"{_TASK}Triggers")), task.find(f"{_TASK}Actions/{_TASK}Exec")
        days, at = _when(triggers[0]) if len(triggers) == 1 else (None, "")
        on = all(one.findtext(f"{_TASK}Enabled", "true").strip() != "false" for one in (task.find(f"{_TASK}Settings"), *triggers))
        return Task(*(run.findtext(f"{_TASK}{part}", "").strip().strip('"' if part == "Command" else None) for part in ("Command", "Arguments", "WorkingDirectory")), days, at, on)
    except (ElementTree.ParseError, AttributeError, TypeError):
        raise Refused("the desk can't read what it said") from None


def _away_windows(name: str) -> None:
    code, _ = _schtasks("/Delete", "/TN", name, "/F")
    if code and code not in NONE_THERE:
        raise Refused(f"it said 0x{code:08X}")


# ---------------------------------------------------------------- a Mac
def _agent(name: str) -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{name}.plist"


def _mine() -> str:
    """Where the launch agents of this person run: only while they are logged in."""
    return f"gui/{os.getuid()}" if hasattr(os, "getuid") else "gui/501"


def as_plist(name: str, task: Task) -> bytes:
    """A launch agent has no first time and no limit of its own. The look ends itself after half an hour, see byself.py. Its Monday is 1."""
    hour, minute = map(int, task.at.split(":"))
    clock = {"Hour": hour, "Minute": minute}
    return plistlib.dumps({"Label": name, "ProgramArguments": [task.program, *task.words.split("\0")], "WorkingDirectory": task.folder, "ProcessType": "Background",
                           "StartCalendarInterval": clock if len(task.days) == 7 else [clock | {"Weekday": day + 1} for day in task.days]})


def _launchctl(*words: str) -> int:
    return _start(["/bin/launchctl", *words])[0]


def _put_mac(name: str, task: Task, first: datetime) -> None:
    file = _agent(name)
    _launchctl("bootout", f"{_mine()}/{name}")   # an older one. When there is none, that is fine too
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(as_plist(name, task))
    except OSError as problem:
        raise Refused(f"its file can't be written ({(problem.strerror or 'no reason given').lower()})") from None
    _launchctl("enable", f"{_mine()}/{name}")
    for wait in (0, 0.5, 1, 2):   # the older one can take a moment to go
        time.sleep(wait)
        if not (code := _launchctl("bootstrap", _mine(), str(file))):
            return
    file.unlink(missing_ok=True)
    raise Refused(f"it said {code}")


def _there_mac(name: str) -> Task | None:
    try:
        said = plistlib.loads(_agent(name).read_bytes())
        program, *words = said["ProgramArguments"]
        clock = said["StartCalendarInterval"]
        each = [clock] if isinstance(clock, dict) else clock
        days = DAYS["every day"] if isinstance(clock, dict) and "Weekday" not in clock else tuple(sorted((one["Weekday"] - 1) % 7 for one in each))
        at = {f"{one['Hour']:02}:{one['Minute']:02}" for one in each}
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError, AttributeError, plistlib.InvalidFileException):
        raise Refused("the desk can't read its file") from None
    return Task(program, _line(words), said.get("WorkingDirectory", ""), days if len(at) == 1 else None, min(at), not _launchctl("print", f"{_mine()}/{name}"))


def _away_mac(name: str) -> None:
    _launchctl("bootout", f"{_mine()}/{name}")
    try:
        _agent(name).unlink(missing_ok=True)
    except OSError as problem:
        raise Refused(f"its file can't be removed ({(problem.strerror or 'no reason given').lower()})") from None


# ---------------------------------------------------------------- for everybody else
def put(name: str, task: Task, first: datetime) -> None:
    {"windows": _put_windows, "mac": _put_mac}[kind()](name, task, first)


def there(name: str) -> Task | None:
    return {"windows": _there_windows, "mac": _there_mac}[kind()](name)


def away(name: str) -> None:
    {"windows": _away_windows, "mac": _away_mac}[kind()](name)


def same(ours: str, theirs: str) -> bool:
    """Is this the same path? Windows prints a question mark, or a few signs, for every letter that its terminal does not have."""
    letters = "".join(re.escape(one) if one.isascii() else ".{1,4}" for one in os.path.normcase(ours))
    return re.fullmatch(letters, os.path.normcase(theirs), re.S) is not None
