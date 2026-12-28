"""Plays schtasks.exe of Windows and launchctl of macOS, so that no test and no demo ever puts a task on the computer it runs on, or looks at the real ones.
fake_boards.py puts it in the place of the real ones as soon as it is loaded, and everything the desk hands over ends up here.

    fake_timers.played.tasks      what is "on the computer": {name: the XML of the task}, or {name: the plist} on a Mac
    fake_timers.played.asked      every program the desk wanted to start, with everything behind it
    fake_timers.played.refuses    the number it answers with, when it is to refuse: {"/Create": 0x80070005}
    fake_timers.really_start      the real way to start a program, for a test that wants to know how that one ends
    fake_timers.on("mac", home)   for the length of a test this is a Mac, whose person has this home

It answers with the numbers of Windows, and prints the XML the way Windows does: with UTF-16 at the top and in the letters of an American terminal, so that an
Arabic letter comes back as a question mark."""
import contextlib
import functools
import plistlib
import re
import tempfile
from pathlib import Path
from unittest import mock

import desk.timers as timers

NOT_THERE = 0x80070002


class Played:
    def __init__(self):
        self.tasks, self.asked, self.refuses = {}, [], {}

    def __call__(self, words: list[str], seconds: float = 20) -> tuple[int, bytes]:
        self.asked.append(words)
        program = Path(words[0]).name
        return {"schtasks.exe": self._windows, "launchctl": self._mac}[program](words[1:])

    def _windows(self, words: list[str]) -> tuple[int, bytes]:
        what, name = words[0], words[words.index("/TN") + 1]
        if words[-1] != "/HRESULT":
            raise AssertionError("without /HRESULT it only says 1")
        if what in self.refuses:
            return self.refuses[what], b"ERROR: Zugriff verweigert.\r\n"
        if what == "/Create":
            saved = Path(words[words.index("/XML") + 1]).read_bytes()
            if saved[:2] not in (b"\xff\xfe", b"\xfe\xff") or "/F" not in words:
                return 0x8004131A, b""
            self.tasks[name] = saved.decode("utf-16")
            return 0, b"ERFOLGREICH.\r\n"
        if name not in self.tasks:
            return NOT_THERE, b""
        if what == "/Query":
            return 0, self.tasks[name].replace("\n", "\r\r\n").encode("cp437", "replace")
        del self.tasks[name]
        return 0, b""

    def _mac(self, words: list[str]) -> tuple[int, bytes]:
        what = words[0]
        if what in self.refuses:
            return self.refuses[what], b""
        if what == "bootstrap":
            said = plistlib.loads(Path(words[2]).read_bytes())
            self.tasks[said["Label"]] = said
            return 0, b""
        name = words[1].rpartition("/")[2]
        if what == "bootout":
            return (0 if self.tasks.pop(name, None) else 3), b""
        return (0 if name in self.tasks or what == "enable" else 113), b""

    def clear(self) -> None:
        for some in (self.tasks, self.asked, self.refuses):
            some.clear()

    def change(self, name: str, *swaps: tuple[str, str]) -> None:
        """Somebody changes a task by hand, in the scheduler of Windows."""
        for now, then in swaps:
            changed = re.sub(now, lambda _: then, self.tasks[name], count=1)
            if changed == self.tasks[name]:
                raise AssertionError(f"{now} is not in the task")
            self.tasks[name] = changed


played, really_start, _real_agent = Played(), timers._start, timers._agent
timers._start = played


@functools.cache
def _room() -> tempfile.TemporaryDirectory:
    return tempfile.TemporaryDirectory(prefix="jobdesk-agents-", ignore_cleanup_errors=True)


timers._agent = lambda name: Path(_room().name, f"{name}.plist")   # on a Mac the desk writes a file itself, and not into the real folder of whoever runs this


@contextlib.contextmanager
def on(kind: str, home: Path | None = None, python: str | None = None):
    """Another computer than this one: "windows", "mac", or "" for Linux."""
    with contextlib.ExitStack() as some:
        some.enter_context(mock.patch.object(timers, "kind", lambda: kind))
        if home:
            some.enter_context(mock.patch.object(Path, "home", lambda: home))
            some.enter_context(mock.patch.object(timers, "_agent", _real_agent))
        if python is not None:
            some.enter_context(mock.patch.object(timers, "python", lambda: python))
        yield played
