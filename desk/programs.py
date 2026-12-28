"""Starts the program of an AI that the person has on their computer, hears it out, and leaves nothing of it running.

    find("claude")                          where that program is, or nothing. It is only looked for and never started for this. On Windows also inside an app
    run(make, question, seconds=180)        starts it, gives it the question, and says how it went. `make` gets a room and gives back the words of
                                            the command, and `files` are put into that room

What such a program gets, and what not:

    its surroundings    a short list of names from the surroundings of the desk, see NEEDED, and nothing else. Whatever is called a key is not on it, so the
                        plan of the person can't be passed over by one, and neither are the marks of a chat the desk was started from
    its folder          an empty one that is gone afterwards. The files the desk makes for it lie beside that folder, and so does whatever it puts away
    the question        through its standard input and never on the command line, which every other program of the person can read

It ends when it has answered, when the time is over, when somebody presses Stop, and when the desk is closed or crashes, and with it everything it has
started. On Windows a job object does that, which the computer itself ends together with the desk. On a Mac and on Linux a small keeper stands between the two
and hears when the desk is gone. Nobody has tried the keeper on a real Mac yet.

Only ai.py uses this. The only other place in the desk that starts a program is timers.py."""
import contextlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

# What a program needs to run at all: where things are on this computer, whose it is, its language, and the way through the network of an office.
NEEDED = (
    "PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "OS", "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS",
    "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "HOME", "USERNAME", "USER", "LOGNAME", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432",
    "LANG", "LC_ALL", "LC_CTYPE", "TZ",
    "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "NODE_EXTRA_CA_CERTS", "SSL_CERT_FILE", "SSL_CERT_DIR")
LARGEST = 4_000_000   # bytes. An answer is a few thousand
ROOM = "jobdesk-ask-"
# A program that comes inside an app from the Microsoft Store: how the name of the app begins and ends, and where in it the program lies. The letters at the end stand
# for the company that has signed the app, so no other one can have that name. The app gives the program no command, and its folder has another name after each update.
IN_AN_APP = {"codex": ("OpenAI.Codex_", "__2p2nqsd0c76g0", ("app", "resources", "codex.exe"))}
_A_DAY = 86_400


class CantStart(Exception):
    """The program did not start, or the desk could not make sure that it ends."""


class Stop:
    """Somebody may want an end. Whoever is at work says how it can be ended, and hears it at once."""

    def __init__(self):
        self.pressed, self._ends, self._one = threading.Event(), [], threading.Lock()

    def __call__(self) -> None:
        with self._one:
            self.pressed.set()
            ends = list(self._ends)
        for end in ends:
            end()

    @contextlib.contextmanager
    def or_after(self, seconds: float, end: Callable):
        """For as long as this lasts, `end` is called when somebody presses Stop and when the time is over. Gives back what tells if it was the time."""
        late = threading.Event()

        def over() -> None:
            late.set()
            end()

        clock = threading.Timer(max(0, seconds), over)
        clock.daemon = True
        with self._one:
            self._ends.append(end)
            pressed = self.pressed.is_set()
        if pressed:
            end()
        clock.start()
        try:
            yield late
        finally:
            clock.cancel()
            with self._one:
                self._ends.remove(end)


@dataclass(frozen=True)
class Ran:
    """How it went. What the program said is only for ai.py, which never shows it: it can hold anything."""
    code: int
    out: str
    err: str
    late: bool = False
    stopped: bool = False


# ---------------------------------------------------------------- where it is
def find(name: str) -> str:
    """The program with this name in one of the folders on the person's PATH, or in the one where such programs put themselves. Never the one in the folder
    the desk was started in, which Windows would take first: anybody could have put it there."""
    places = [place for place in os.environ.get("PATH", "").split(os.pathsep) if os.path.isabs(place)]
    for place in (*places, str(Path.home() / ".local" / "bin")):
        there = shutil.which(os.path.join(place, name))
        if there and (os.name != "nt" or there.lower().endswith((".exe", ".cmd", ".bat"))):
            return there
    return _in_an_app(name)


def _apps() -> list[tuple[str, str]]:
    """The apps of this person and their folders, from the list that Windows keeps. It is only read. The tests play it, see tests/fake_ais.py."""
    if os.name != "nt":
        return []
    import winreg
    found = []
    with contextlib.suppress(OSError), winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, r"Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\Repository\Packages") as apps:
        for name in [winreg.EnumKey(apps, n) for n in range(winreg.QueryInfoKey(apps)[0])]:
            with contextlib.suppress(OSError), winreg.OpenKey(apps, name) as app:
                found.append((name, str(winreg.QueryValueEx(app, "PackageRootFolder")[0])))
    return found


def _in_an_app(name: str) -> str:
    """The newest app that is really there counts, because Windows can keep the name of an old one for a while."""
    if name not in IN_AN_APP:
        return ""
    begins, ends, inside = IN_AN_APP[name]
    some = [(tuple(int(one) for one in re.findall(r"\d+", app.removeprefix(begins).partition("_")[0])), Path(folder, *inside)) for app, folder in _apps()
            if app.startswith(begins) and app.endswith(ends) and os.path.isabs(folder)]
    return next((str(file) for _, file in sorted(some, reverse=True) if file.is_file()), "")


# ---------------------------------------------------------------- what it gets
def surroundings(room: Path, more: tuple = (), own: dict | None = None) -> dict:
    """What the program gets of the desk's surroundings, by name, and nothing else. `more` are the names that only this program knows, and `own` is what the
    desk tells it itself. What it puts away for a moment goes into the room."""
    wanted = {*NEEDED, *more}
    there = {name: value for name, value in sorted(os.environ.items()) if name.upper() in wanted}
    return there | dict.fromkeys(("TEMP", "TMP", "TMPDIR"), str(room / "temp")) | (own or {})


def _command(words: list[str]) -> list[str] | str:
    """The words as Windows wants them. A program that came with npm is a .cmd, and those go through cmd.exe, which reads some signs in its own way. So there
    every word stands between quote marks, and a word that would not get through is refused before anything starts."""
    if os.name != "nt" or not words[0].lower().endswith((".cmd", ".bat")):
        return words
    if any(set(word) & set('"%\r\n') or word.endswith("\\") for word in words):
        raise CantStart("a folder has a sign in its name that Windows reads as something else")
    shell = Path(os.environ.get("SystemRoot") or r"C:\Windows", "System32", "cmd.exe")
    line = " ".join(f'"{word}"' for word in words)
    return f'"{shell}" /d /v:off /s /c "{line}"'


@contextlib.contextmanager
def _room():
    """A folder for one question. In it are the empty folder the program starts in, and a place for what it puts away."""
    _clean()
    room = Path(tempfile.mkdtemp(prefix=ROOM))
    try:
        for name in ("here", "temp"):
            (room / name).mkdir()
        yield room
    finally:
        for _ in range(30):   # on Windows a program that was just ended holds on to its files for a moment longer
            shutil.rmtree(room, ignore_errors=True)
            if not room.exists():
                break
            time.sleep(0.1)


def _clean() -> None:
    """Takes away what a desk left behind that crashed in the middle of a question. A day is long enough to be sure that nobody is at work in there."""
    for old in Path(tempfile.gettempdir()).glob(f"{ROOM}*"):
        with contextlib.suppress(OSError):
            if time.time() - old.stat().st_mtime > _A_DAY:
                shutil.rmtree(old, ignore_errors=True)


# ---------------------------------------------------------------- how it ends
if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    _windows, _nt = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("ntdll")
    _windows.CreateJobObjectW.argtypes, _windows.CreateJobObjectW.restype = (wintypes.LPVOID, wintypes.LPCWSTR), wintypes.HANDLE
    _windows.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD)
    _windows.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    _windows.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
    _windows.CloseHandle.argtypes = (wintypes.HANDLE,)
    _nt.NtResumeProcess.argtypes = (wintypes.HANDLE,)
    _ALL_LIMITS, _END_WITH_THE_DESK, _SLEEPING = 9, 0x2000, 0x4

    class _Limits(ctypes.Structure):
        """JOBOBJECT_EXTENDED_LIMIT_INFORMATION, of which the desk only needs the flags."""
        _fields_ = [("times", ctypes.c_int64 * 2), ("flags", wintypes.DWORD), ("sizes", ctypes.c_size_t * 2), ("programs", wintypes.DWORD),
                    ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD), ("order", wintypes.DWORD),
                    ("traffic", ctypes.c_uint64 * 6), ("memory", ctypes.c_size_t * 4)]

    class _Together:
        """A job object. Everything the program starts belongs to it too, and Windows ends all of it when nobody holds the job any more. Only the desk holds it,
        so that also happens when the desk crashes or its window is closed."""
        ways = {"creationflags": subprocess.CREATE_NO_WINDOW | _SLEEPING}   # it wakes up when it is in the job, or it could start another one before that

        def __init__(self):
            self._one, self.job = threading.Lock(), _windows.CreateJobObjectW(None, None)
            limits = _Limits(flags=_END_WITH_THE_DESK)
            if not self.job or not _windows.SetInformationJobObject(self.job, _ALL_LIMITS, ctypes.byref(limits), ctypes.sizeof(limits)):
                raise CantStart("Windows did not let the desk watch over it")

        def words(self, command: list[str] | str) -> list[str] | str:
            return command

        def take(self, process: subprocess.Popen) -> None:
            handle = int(process._handle)
            if not _windows.AssignProcessToJobObject(self.job, handle) or _nt.NtResumeProcess(handle) < 0:
                raise CantStart("Windows did not let the desk watch over it")

        def end(self) -> None:
            with self._one:
                if self.job:
                    _windows.TerminateJobObject(self.job, 1)
                    _windows.CloseHandle(self.job)
                    self.job = None
else:
    # It starts the program in a group of its own and waits. When the desk lets go of the line between them, because it is done with it or because it is gone,
    # the keeper ends the whole group.
    _KEEPER = """
import os, signal, sys, threading
from subprocess import Popen
line = int(sys.argv[1])
one = Popen(sys.argv[2:], start_new_session=True)
def end():
    try:
        os.killpg(one.pid, signal.SIGKILL)
    except OSError:
        pass
def listen():
    os.read(line, 1)
    end()
    os._exit(1)
threading.Thread(target=listen, daemon=True).start()
code = one.wait()
end()
os._exit(code if 0 <= code < 256 else 1)
"""

    class _Together:
        def __init__(self):
            self._one = threading.Lock()
            self.theirs, self.ours = os.pipe()
            self.ways = {"start_new_session": True, "pass_fds": (self.theirs,)}

        def words(self, command: list[str]) -> list[str]:
            return [sys.executable, "-I", "-S", "-c", _KEEPER, str(self.theirs), *command]

        def take(self, process: subprocess.Popen) -> None:
            os.close(self.theirs)
            self.theirs = None

        def end(self) -> None:
            with self._one:
                for line in filter(None, (self.ours, self.theirs)):
                    os.close(line)
                self.ours = self.theirs = None


def nobody() -> bool:
    """Is no AI to be started or asked from here at all, whichever one was picked? The tests say so to every other desk they start."""
    return bool(os.environ.get("JOBDESK_NO_AI"))


def _start(command: list[str] | str, here: Path, around: dict, ways: dict) -> subprocess.Popen:
    """The only place where the desk starts the program of an AI. The tests put a played one here, see tests/fake_ais.py."""
    if nobody():
        raise CantStart("JOBDESK_NO_AI is set")
    return subprocess.Popen(command, cwd=here, env=around, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **ways)


# ---------------------------------------------------------------- one question
def run(make: Callable[[Path], list[str]], question: str = "", files: dict | None = None, more: tuple = (), own: Callable[[Path], dict] | None = None,
        seconds: float = 180, stop: Stop | None = None) -> Ran:
    """Starts the program and waits for its end. `make` and `own` get the room, because a command and a setting can name a file in it. Raises CantStart."""
    stop, heard = stop or Stop(), {"out": bytearray(), "err": bytearray()}
    if stop.pressed.is_set():
        return Ran(1, "", "", stopped=True)
    with _room() as room:
        for name, words in (files or {}).items():
            (room / name).write_bytes(words.encode())
        command, together, process, ears = _command(make(room)), _Together(), None, []

        def tell() -> None:
            with contextlib.suppress(OSError, ValueError):   # it ended without listening
                process.stdin.write(question.encode())
            with contextlib.suppress(OSError, ValueError):
                process.stdin.close()

        def listen(pipe, into: bytearray) -> None:
            with contextlib.suppress(OSError, ValueError):
                while piece := pipe.read1(65_536):
                    into += piece
                    if len(into) > LARGEST:
                        return together.end()

        try:
            try:
                process = _start(together.words(command), room / "here", surroundings(room, more, own(room) if own else None), together.ways)
            except OSError:
                raise CantStart("the computer could not start it") from None
            together.take(process)
            ears = [threading.Thread(target=tell, daemon=True), *(threading.Thread(target=listen, args=(pipe, heard[name]), daemon=True)
                                                                 for name, pipe in (("out", process.stdout), ("err", process.stderr)))]
            for ear in ears:
                ear.start()
            with stop.or_after(seconds, together.end) as late:
                code = process.wait()
        finally:
            together.end()   # whatever it has left running
            if process:
                with contextlib.suppress(OSError):
                    process.kill()
                process.wait()
                for ear in ears:
                    ear.join(5)
                for pipe in (process.stdin, process.stdout, process.stderr):
                    with contextlib.suppress(OSError, ValueError):
                        pipe.close()
    out, err = (bytes(heard[name]).decode("utf-8", "replace") for name in ("out", "err"))
    return Ran(code, out, err, late.is_set(), stop.pressed.is_set())
