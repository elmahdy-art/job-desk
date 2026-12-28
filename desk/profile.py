"""Reads the answers from profile.json and writes them there. A skipped answer gets a sensible default. An answer the
desk can't use is explained in one plain sentence, and nothing is guessed.

    load(path or answers)   the finished profile, or BadAnswer with the first sentence
    check(answers)          the finished profile, and a sentence for every answer that can't be used
    save(me, path)          the whole file or nothing"""
import difflib
import hashlib
import json
import os
import re
import tempfile
import threading
import time
from pathlib import Path

from . import boards, sites
from .pay import IN_A_YEAR
from .shape import BREAKERS, COUNTRIES, KINDS, PRIVATE, WAYS, join

PARTS = {"name": (), "work": ("industry", "titles", "most_of_the_day", "skip_titles"),
         "place": ("country", "city", "ways", "distance", "also"), "pay": ("lowest", "currency", "per", "show_unposted"),
         "kinds": ("goal", "for_now"), "deal_breakers": tuple(BREAKERS), "employers": (),
         "reader": ("model", "most_per_day", "without_asking", "jobs_per_day"),
         "search": ("mind", "sites"),   # only there once the person was asked. Without it they name the employers, see shape.mind()
         # Only there once somebody picked a time. Without it the desk never looks by itself, see shape.by_itself(). `read` is how many postings an AI may read then, and `by`
         # which one. They are only there when that is more than none.
         "by_itself": ("often", "at", "day", "read", "by")}
MINDS = ("yes", "no", "both")
READERS = ("code", "codex", "claude", "other", "local", "none")   # who reads the postings, see ai.py
PAID = ("claude", "other")           # with these every posting is paid for
OFTEN = ("never", "every day", "weekdays", "once a week")
WEEK = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
HIDDEN = ("pay.lowest", *(f"deal_breakers.{key}" for key in PRIVATE))   # the answers that never go to a reader
SHORT = {"us": "United States", "usa": "United States", "uk": "United Kingdom", "uae": "United Arab Emirates"}
SETTINGS = {"rule out": "rule out", "rule it out": "rule out", "tell me": "tell me", "fine": "fine"}


class BadAnswer(ValueError):
    """An answer the desk can't use, explained in one plain sentence."""


def said(value) -> str:
    """A bad answer the way it was written, so the person can find it. A very long one is cut."""
    words = f'"{" ".join(value.split())}"' if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return words if len(words) <= 60 else words[:56] + "..." + words[-1]


def _blank(value) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def plain(value) -> str:
    return re.sub(r"[\s_-]+", " ", str(value)).strip().lower()


def one_of(value, allowed, default, what: str, short: dict | None = None):
    """One answer out of a short list. Capitals and hyphens don't matter. A slip in spelling gets a hint."""
    if _blank(value):
        return default
    names = {plain(a): a for a in allowed} | (short or {})
    if plain(value) in names and isinstance(value, str):
        return names[plain(value)]
    close = difflib.get_close_matches(plain(value), names, 1, 0.75)
    hint = f"did you mean {names[close[0]]}?" if close else f"pick from {join(dict.fromkeys(names.values()), 'or')}."
    raise BadAnswer(f"I don't know the {what} {said(value)}, {hint}")


def _many(value, allowed, default, what: str, short: dict | None = None) -> list:
    if value is None:
        return list(default)
    if not isinstance(value, list):
        value = [value]
    return list(dict.fromkeys(one_of(v, allowed, None, what, short) for v in value if not _blank(v)))


def _text(value, what: str) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise BadAnswer(f"The {what} has to be words in quote marks, and I got {said(value)}.")
    return value.strip()


def _titles(value, what: str) -> list:
    if value is None:
        return []
    value = [value] if isinstance(value, str) else value
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise BadAnswer(f'The {what} have to be a list like ["Staff Nurse", "Practice Nurse"], and I got {said(value)}.')
    return [v.strip() for v in value if v.strip()]


def _employers(value) -> list:
    """The job pages of the employers this person follows, each once, as the address of the page."""
    if value is None:
        return []
    value = [value] if isinstance(value, str) else value
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise BadAnswer(f'The employers have to be a list like ["https://jobs.lever.co/their-name"], and I got {said(value)}.')
    once = {}
    try:
        for board in (boards.find(v) for v in value if v.strip()):
            once.setdefault((board.service, board.name.casefold()), board.address)
    except boards.BadAddress as problem:
        raise BadAnswer(str(problem)) from None
    return list(once.values())


def _yes_no(value, default: bool, what: str) -> bool:
    if value is not None and not isinstance(value, bool):
        raise BadAnswer(f"The answer {what} has to be true or false, and I got {said(value)}.")
    return default if value is None else value


def _number(value, default, what: str, example: str, least: float = 0, whole: bool = False):
    if _blank(value):
        return default
    typed = value.strip() if isinstance(value, str) else ""
    if re.fullmatch(r"[1-9]\d{0,2}\.\d{3}", typed):   # forty five thousand in Germany, forty five in the United States
        raise BadAnswer(f"I can't tell if {said(typed)} means {float(typed):g} or {typed.replace('.', ',')}, "
                        "so write it without the dot.")
    if re.fullmatch(r"-?(\d{1,3}(,\d{3})+|\d+)(\.\d+)?", typed):
        value = float(typed.replace(",", ""))
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not abs(value) < 1e15:
        raise BadAnswer(f"The {what} has to be a number like {example}, and I got {said(value)}.")
    if value < least:
        raise BadAnswer(f"The {what} has to be {least:g} or more, and I got {said(value)}.")
    if whole and value != int(value):
        raise BadAnswer(f"The {what} has to be a whole number, and I got {said(value)}.")
    return int(value) if value == int(value) else value


def _distance(value, unit: str) -> str:
    if _blank(value):
        return f"20 {unit}"
    m = re.fullmatch(r"(\d[\d.,]*)\s*(miles?|mi|km|kilomet(?:er|re)s?)?", str(value).strip().lower())
    if not m:
        raise BadAnswer(f'The distance has to be a number with miles or km, like "15 {unit}", and I got {said(value)}.')
    return f"{_number(m[1], 0, 'distance', '15')} " + (unit if not m[2] else "miles" if m[2].startswith("mi") else "km")


def _clock(value) -> str:
    if _blank(value):
        return "07:00"
    m = re.fullmatch(r"(\d|[01]\d|2[0-3]):([0-5]\d)", value.strip()) if isinstance(value, str) else None
    if not m:
        raise BadAnswer(f'The time to look has to be like "07:00" or "18:30", and I got {said(value)}.')
    return f"{int(m[1]):02}:{m[2]}"


def opened(path: Path) -> bytes:
    """What is in the file. On Windows nobody can open one in the moment in which another window of the desk puts a new one in its place, see put(). That is no empty
    file, so this tries again for about a second."""
    for wait in (0.01, 0.02, 0.05, 0.1, 0.2, 0.4, 0):
        try:
            return path.read_bytes()
        except PermissionError:
            if not wait:
                raise
            time.sleep(wait)


def read(path: Path) -> bytes | None:
    """What is in the file, still as it is on the disk. None when there is no file yet."""
    try:
        return opened(path)
    except FileNotFoundError:
        return None
    except OSError as problem:
        raise BadAnswer(f"I can't open {path.name} ({(problem.strerror or 'no reason given').lower()}).") from None


def mark(saved: bytes | None) -> str:
    """Tells one version of a file from another. Empty when there is no file."""
    return "" if saved is None else hashlib.sha256(saved).hexdigest()


def understand(saved: bytes, name: str) -> dict:
    """The answers in a file, not checked yet."""
    try:
        return json.loads(saved)
    except json.JSONDecodeError as problem:
        raise BadAnswer(f"I can't read {name} because something is off near line {problem.lineno}, "
                        "often a missing comma or quote mark.") from None
    except (ValueError, RecursionError):
        raise BadAnswer(f"I can't read {name} because it is not saved as plain UTF-8 text.") from None


def _known(answers, allowed, where: str) -> None:
    """A misspelled name would be skipped without a word, so it is pointed out instead."""
    if not isinstance(answers, dict):
        raise BadAnswer(f"I expected named answers in curly brackets for {where}, and I got {said(answers)}.")
    for key in answers:
        if key not in allowed:
            close = difflib.get_close_matches(str(key), allowed, 1)
            raise BadAnswer(f"I don't know the answer {said(key)} in {where}, " + (
                f"did you mean {said(close[0])}?" if close else f"it can hold {join(allowed)}."))


def check(raw: dict) -> tuple[dict, dict]:
    """The finished profile, and a sentence for every answer the desk can't use. Each sentence is kept under the place
    of its answer in the file, as in {"pay.lowest": "The lowest pay has to be a number like 40000, ..."}, so the page can
    show it beside its own field. When there is a sentence, the profile is not to be used."""
    problems = {}

    def take(where: str, how, *words, **more):
        try:
            return how(*words, **more)
        except BadAnswer as problem:
            problems[where] = str(problem)

    take("", _known, raw, tuple(PARTS), "the profile")
    raw, part = raw if isinstance(raw, dict) else {}, {}
    for name, inside in PARTS.items():
        if inside:   # everything but the name and the employers, which are one answer each and not a part
            answers = {} if raw.get(name) is None else raw[name]
            take(name, _known, answers, inside, f"the part {said(name)}")
            part[name] = answers if isinstance(answers, dict) else {}
    work, place, money, kinds, asked, reader, looks, itself = part.values()

    country = take("place.country", one_of, place.get("country"), COUNTRIES, "United States", "country", SHORT) or "United States"
    currency, per, unit, _ = COUNTRIES[country]
    ways = take("place.ways", _many, place.get("ways"), WAYS, WAYS, "way of working") or []
    also = take("place.also", _many, place.get("also"), COUNTRIES, [], "country", SHORT) or []
    for_now = take("kinds.for_now", _many, kinds.get("for_now"), KINDS, [], "kind of job") or []
    usual = [k for k in ["full time"] if k not in for_now]
    goal = take("kinds.goal", _many, kinds.get("goal"), KINDS, usual, "kind of job") or []
    both = [k for k in goal if k in for_now]
    if both:
        problems["kinds.goal"] = f"You put {said(both[0])} under both goal and for_now, so keep it in one of them."
    settings = {k: take(f"deal_breakers.{k}", one_of, asked.get(k), SETTINGS, "fine", f"{k} answer", SETTINGS) for k in BREAKERS}
    model = take("reader.model", one_of, reader.get("model"), READERS, "claude", "reader",
                 {"nobody": "none"})
    money_names = sorted({c[0] for c in COUNTRIES.values()})
    me = {
        "name": take("name", _text, raw.get("name"), "name"),
        "work": {"industry": take("work.industry", _text, work.get("industry"), "industry") or "Something else",
                 "titles": take("work.titles", _titles, work.get("titles"), "titles"),
                 "most_of_the_day": take("work.most_of_the_day", _text, work.get("most_of_the_day"), "answer most_of_the_day"),
                 "skip_titles": take("work.skip_titles", _titles, work.get("skip_titles"), "titles to skip")},
        "place": {"country": country, "city": take("place.city", _text, place.get("city"), "city"),
                  "ways": sorted(ways, key=WAYS.index),   # one order, whichever way they were picked
                  "distance": take("place.distance", _distance, place.get("distance"), unit),
                  "also": sorted(c for c in also if c != country)},
        "pay": {"lowest": take("pay.lowest", _number, money.get("lowest"), 0, "lowest pay", "40000"),
                "currency": take("pay.currency", one_of, money.get("currency"), money_names, currency, "currency"),
                "per": take("pay.per", one_of, money.get("per"), IN_A_YEAR, per, "pay period"),
                "show_unposted": take("pay.show_unposted", _yes_no, money.get("show_unposted"), True, "show_unposted")},
        "kinds": {"goal": sorted(goal, key=list(KINDS).index), "for_now": sorted(for_now, key=list(KINDS).index)},
        "deal_breakers": {k: v for k, v in settings.items() if v != "fine"},
        "employers": take("employers", _employers, raw.get("employers")) or [],
        "reader": {"model": model,
                   "most_per_day": take("reader.most_per_day", _number, reader.get("most_per_day"),
                                        1 if model in PAID else 0, "most to spend a day", "1"),
                   "without_asking": take("reader.without_asking", _number, reader.get("without_asking"), 0,
                                          "number of postings to read without asking", "5", 0, whole=True),
                   "jobs_per_day": take("reader.jobs_per_day", _number, reader.get("jobs_per_day"), 5,
                                        "number of jobs a day", "5", 1, whole=True)}}
    if looks:   # a file from before this question stays the way it is
        me["search"] = {"mind": take("search.mind", one_of, looks.get("mind"), MINDS, "yes", "answer about employers in mind")}
        if looks.get("sites") is not None:   # as long as nobody ticked one, the ones that suit count, see sites.ticked()
            some = take("search.sites", _many, looks["sites"], sites.SITES, [], "job site", {plain(it.name): site for site, it in sites.SITES.items()}) or []
            me["search"]["sites"] = [site for site in sites.SITES if site in some]
    if itself:
        me["by_itself"] = {"often": take("by_itself.often", one_of, itself.get("often"), OFTEN, "never", "answer about looking by itself"),
                           "at": take("by_itself.at", _clock, itself.get("at")),
                           "day": take("by_itself.day", one_of, itself.get("day"), WEEK, WEEK[0], "day of the week")}
        read = take("by_itself.read", _number, itself.get("read"), 0, "number of postings to read then", "5", 0, whole=True)
        by = take("by_itself.by", one_of, itself.get("by"), READERS, "none", "reader")
        if read and by != "none":
            me["by_itself"] |= {"read": read, "by": by}
    return me, problems


def load(source) -> dict:
    """A finished profile from a file or from answers already in hand. Every part is there afterwards, but for `search` when nobody was asked and
    `by_itself` when nobody picked a time."""
    if not isinstance(source, dict):
        path = Path(source)
        saved = read(path)
        if saved is None:
            raise BadAnswer(f"There is no profile at {path} yet.")
        source = understand(saved, path.name)
    me, problems = check(source)
    if problems:
        raise BadAnswer(next(iter(problems.values())))
    return me


def moved(raw: dict) -> dict:
    """What a new country brings with it: its own currency, pay period and miles or km. The numbers stay as they are, and
    so does a distance the desk can't use, because its sentence is about those words."""
    place = raw["place"]
    currency, per, unit, _ = COUNTRIES[one_of(place.get("country"), COUNTRIES, "United States", "country", SHORT)]
    try:
        far = f"{_distance(place.get('distance'), unit).split()[0]} {unit}"
    except BadAnswer:
        far = place["distance"]
    return {"pay.currency": currency, "pay.per": per, "place.distance": far}


# ---------------------------------------------------------------- one at a time
if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    _windows = ctypes.WinDLL("kernel32")
    _windows.CreateMutexW.argtypes, _windows.CreateMutexW.restype = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR), wintypes.HANDLE
    _windows.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    _windows.ReleaseMutex.argtypes = _windows.CloseHandle.argtypes = (wintypes.HANDLE,)

    def _take(home: str):
        """Windows can't lock a folder, so this is a lock with a name that is made from the folder. A program of another user may not get it. Then
        only the marks of the files are left, as for any other program that writes there."""
        held = _windows.CreateMutexW(None, False, "Global\\job-desk-" + hashlib.sha256(home.encode("utf-8", "replace")).hexdigest()[:32])
        if held:
            _windows.WaitForSingleObject(held, 0xFFFFFFFF)   # as long as it takes, and that is a few milliseconds
        return held

    def _give_back(held) -> None:
        if held:
            _windows.ReleaseMutex(held)
            _windows.CloseHandle(held)
else:
    import fcntl

    def _take(home: str):
        try:
            os.makedirs(home, exist_ok=True)
            held = os.open(home, os.O_RDONLY)
        except OSError:   # then nothing can be written there either, and whoever tries says why
            return None
        fcntl.flock(held, fcntl.LOCK_EX)
        return held

    def _give_back(held) -> None:
        if held is not None:
            os.close(held)


class _Alone:
    """See alone(). The thread that has it may ask again."""

    def __init__(self, home: str):
        self.home, self.here, self.times, self.held = home, threading.RLock(), 0, None

    def __enter__(self) -> None:
        self.here.acquire()
        if not self.times:
            self.held = _take(self.home)
        self.times += 1

    def __exit__(self, *problem) -> None:
        self.times -= 1
        if not self.times:
            _give_back(self.held)
        self.here.release()


_FOLDERS, _ONE_BY_ONE = {}, threading.Lock()


def alone(home: Path) -> _Alone:
    """with alone(home): read a file, see that it is still the one the person looked at, and write it.

    Nobody else of the desk writes in this folder meanwhile: no other request, and no other program, like a second page or Claude Code. Without
    it two of them can find the same file unchanged, and the second one writes over what the first one just called saved. When a program is
    closed or crashes, the computer gives it back. It leaves nothing in the folder."""
    home = os.path.normcase(os.path.realpath(home))
    with _ONE_BY_ONE:
        return _FOLDERS.setdefault(home, _Alone(home))


def written(me: dict) -> str:
    """The words of the file, exactly."""
    return json.dumps(me, ensure_ascii=False, indent=1) + "\n"


def save(me: dict, path: Path) -> bytes:
    """Writes the whole file or nothing, and gives back what is in it now."""
    words = written(me).encode("utf-8", "backslashreplace")   # half an emoji is kept the way JSON writes it
    put(words, path)
    return words


def put(words: bytes, path: Path) -> None:
    """The words go into a second file first, which then takes the place of the old one, so a crash can't leave half a
    file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, beside = tempfile.mkstemp(dir=path.parent, prefix=f"{path.stem}-", suffix=".part")
    try:
        with os.fdopen(handle, "wb") as f:
            f.write(words)
            f.flush()
            os.fsync(f.fileno())
        for wait in (0.05, 0.1, 0.2, 0.4, 0):   # on Windows a file can't be replaced while another program reads it
            try:
                os.replace(beside, path)
                break
            except PermissionError:
                if not wait:
                    raise
                time.sleep(wait)
    except BaseException:
        Path(beside).unlink(missing_ok=True)
        raise
