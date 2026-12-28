"""A lock that every program of the desk on this computer shares, with two numbers in it that all of them see.

    turn = shared("lever")
    turn.take(120)          waits until nobody else has it, and gives up after so many seconds. True when it is ours
    turn.numbers            the two numbers, also for somebody who does not have the lock
    turn.give()             the next one can have it

The page, a look by itself and Claude Code are three programs, and all of them can ask a job service or work in one person's folder at the same moment.
boards.py keeps the pause between two questions with this, and server.py sees with it that somebody else has just asked everybody.

When a program is closed or crashes, the computer gives the lock back, so nobody waits for a program that is gone. On Windows nothing is written
anywhere: the numbers are gone when the last program that knows them ends. On a Mac and on Linux each lock is a file with these two numbers in it, in the
computer's own folder for temporary files. A program of another user may not get either of them. Then it keeps its own turns, as if it were alone."""
import hashlib
import mmap
import os
import struct
import tempfile
import threading
import time

_TWO = struct.Struct("<2d")
_ONE = struct.Struct("<d")
_LOOK_AGAIN = 0.25   # seconds. Nobody waits longer than that in one piece, or Ctrl and C would not be heard

if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    _windows = ctypes.WinDLL("kernel32")
    _windows.CreateMutexW.argtypes, _windows.CreateMutexW.restype = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR), wintypes.HANDLE
    _windows.WaitForSingleObject.argtypes, _windows.WaitForSingleObject.restype = (wintypes.HANDLE, wintypes.DWORD), wintypes.DWORD
    _windows.ReleaseMutex.argtypes = (wintypes.HANDLE,)
    _NOT_YET = 0x102

    def _open(name: str) -> tuple:
        """The lock, or None when another user has it, and the place for the numbers."""
        lock = _windows.CreateMutexW(None, False, f"Global\\job-desk-{name}")
        try:
            return lock, mmap.mmap(-1, _TWO.size, tagname=f"Local\\job-desk-{name}")
        except OSError:
            return lock, mmap.mmap(-1, _TWO.size)

    def _try(lock, seconds: float) -> bool:
        """Also ours when the program that had it is gone and never gave it back, and when Windows can't say. Then nobody waits for ever."""
        return _windows.WaitForSingleObject(lock, int(seconds * 1000)) != _NOT_YET

    def _let_go(lock) -> None:
        _windows.ReleaseMutex(lock)
else:
    import fcntl

    def _open(name: str) -> tuple:
        try:
            lock = os.open(os.path.join(tempfile.gettempdir(), f"job-desk-{os.getuid()}-{name}"), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
            if os.fstat(lock).st_size < _TWO.size:
                os.ftruncate(lock, _TWO.size)
            return lock, mmap.mmap(lock, _TWO.size)
        except OSError:
            return None, mmap.mmap(-1, _TWO.size)

    def _try(lock, seconds: float) -> bool:
        end = time.monotonic() + seconds
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return True
            except BlockingIOError:
                if time.monotonic() >= end:
                    return False
                time.sleep(0.02)

    def _let_go(lock) -> None:
        fcntl.flock(lock, fcntl.LOCK_UN)


class Shared:
    """See shared(). The thread that took it has to give it back, and can't take it twice."""

    def __init__(self, name: str):
        self.here = threading.Lock()
        self.lock, self.place = _open(name)

    def take(self, seconds: float = float("inf")) -> bool:
        end = time.monotonic() + seconds
        if not self.here.acquire(timeout=-1 if seconds == float("inf") else max(0, seconds)):
            return False
        try:
            while self.lock is not None and not _try(self.lock, max(0, min(_LOOK_AGAIN, end - time.monotonic()))):
                if time.monotonic() >= end:
                    self.here.release()
                    return False
        except BaseException:
            self.here.release()
            raise
        return True

    def give(self) -> None:
        if self.lock is not None:
            _let_go(self.lock)
        self.here.release()

    def __enter__(self) -> "Shared":
        self.take()
        return self

    def __exit__(self, *problem) -> None:
        self.give()

    def taken(self) -> bool:
        """Does somebody have it right now, in this program or in another one? Whoever only asks this has it for a moment too, and that does not count."""
        if self.take(0.1):
            self.give()
            return False
        return True

    @property
    def numbers(self) -> tuple[float, float]:
        return _TWO.unpack_from(self.place)

    def put(self, which: int, number: float) -> None:
        """Only for whoever has the lock."""
        _ONE.pack_into(self.place, which * _ONE.size, number)

    def one_more(self, which: int) -> None:
        self.put(which, self.numbers[which] + 1)


_ALL, _ONE_BY_ONE = {}, threading.Lock()


def shared(name: str) -> Shared:
    """The lock with this name. It stays open as long as the program runs, and so do its numbers."""
    name = hashlib.sha256(name.encode("utf-8", "replace")).hexdigest()[:32]
    with _ONE_BY_ONE:
        if name not in _ALL:
            _ALL[name] = Shared(name)
        return _ALL[name]


def of(home) -> str:
    """One person's folder as the name of a lock, however its path is written."""
    return os.path.normcase(os.path.realpath(home))
