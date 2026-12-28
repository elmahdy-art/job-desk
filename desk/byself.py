"""Looking by itself: how often and when somebody wants that, whether the computer really has the task for it, and how the last look went.

    Itself(folder).page(me, place, sure)   "Look for me" in words, for the Job board or for Today
    Itself(folder).put(me)                 the task the way these answers want it, or none
    Itself(folder).check(me)               asks the computer about its task, and says what is wrong with it
    run(folder)                            one look with nobody there. look_for_me.py is the program that calls it

It is off until somebody picks something. Then the scheduler of the computer starts a look at that time, see timers.py, and nothing runs in between. When
the setting is an answer in profile.json, the task is on the computer, and the two can part ways: the folder was moved, or somebody took the task away. So
the computer is asked each time, and what it says counts.

Nobody is there when it looks. So it writes down when it began, when it ended and what came of it, in look_for_me.json beside the answers. When something
goes wrong that nobody thought of, only its kind and its place go in there and never its words, because those can hold an address with a key in it."""
import datetime
import json
import os
import socket
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from . import ai, boards, day, form, keys, profile, rounds, shape, sites, timers, turns
from .profile import WEEK

FILE = "look_for_me.json"
SHAPE = 1                 # goes up when the file changes its shape
LIMIT = 29 * 60           # seconds. Windows ends it after half an hour, and nothing ends it on a Mac. So it stops a moment earlier and can still say so
READ_UNTIL = LIMIT - 60   # and an AI that is still reading then ends a minute before that, so that what it has read can be written down
SOON = datetime.timedelta(minutes=2)     # a task can start a little late, and a clock can be set right in between
NO_NET = (0, 10, 20, 30, 60, 60, 120)    # seconds between two tries. A computer that just woke up needs a moment until it is on the network again
WHO = {"windows": "Windows", "mac": "this Mac"}
LATER = {   # what happens when the computer is off at that time, beside the control and after a look that did not happen
    "windows": ("When this computer is off or asleep at that time, it looks about ten minutes after it is on again and you are logged in.",
                "Most likely this computer was off or asleep then, or you were not logged in, or there was no network. Windows makes up for it about ten minutes after that is over."),
    "mac": ("When this Mac is asleep at that time, it looks when it wakes up. When it is off, it waits for the next time.",
            "Most likely this Mac was off then, or you were not logged in. In that case it waits for the next time.")}
LONGER = " If it has been over for longer, press the button."   # on Windows, as long as nobody has looked since
NOT_HERE = "The desk can't look by itself on this computer yet. It can on Windows and on a Mac, and Linux comes later."
NO_QUIET_PYTHON = ("The desk can't look by itself with this Python, because the program pythonw.exe is not beside it. Without it a window would open at every look. The Python from "
                   "python.org has it.")


# ---------------------------------------------------------------- the clock
def _moment(date: datetime.date, at: str) -> datetime.datetime:
    """This time on that day, on the clock of this computer. Seven o'clock is seven o'clock in summer and in winter."""
    return datetime.datetime.combine(date, datetime.time.fromisoformat(at)).astimezone()


def _on_that_day(setting: dict, date: datetime.date) -> bool:
    return {"every day": True, "weekdays": date.weekday() < 5, "once a week": WEEK[date.weekday()] == setting["day"]}[setting["often"]]


def last_due(setting: dict, now: datetime.datetime) -> datetime.datetime:
    """When it should have looked last."""
    days = (now.date() - datetime.timedelta(back) for back in range(9))
    return next(moment for one in days if _on_that_day(setting, one) and (moment := _moment(one, setting["at"])) <= now)


def next_due(setting: dict, now: datetime.datetime) -> datetime.datetime:
    days = (now.date() + datetime.timedelta(on) for on in range(9))
    return next(moment for one in days if _on_that_day(setting, one) and (moment := _moment(one, setting["at"])) > now)


def _say(moment: datetime.datetime, now: datetime.datetime) -> str:
    """ "today at 07:00", or the whole date when it is not that near."""
    days = {0: "today", 1: "yesterday", -1: "tomorrow"}.get((now.date() - moment.date()).days)
    return f"{days or f'on {day.on(moment)}'} at {moment:%H:%M}"


def _read(when: str) -> datetime.datetime | None:
    try:
        return datetime.datetime.fromisoformat(when).astimezone()
    except (TypeError, ValueError):
        return None


class Itself:
    """What one person's desk does by itself."""

    def __init__(self, home: Path):
        self.home, self.file, self.lock = Path(home), Path(home) / FILE, profile.alone(home)
        self.name = timers.name_of(home)
        self.going = turns.shared(f"by itself {turns.of(home)}")       # whoever looks by itself has it, so nobody starts a second time
        self.switching = turns.shared(f"switching {turns.of(home)}")   # and whoever changes the task
        self.checked = {"wrong": "", "press": ""}   # what the computer said last

    # ------------------------------------------------------------ the file
    def known(self) -> dict:
        """`task` and `home` say which task was made and for which folder, `since` from when on it counts, and `run` how the last look went."""
        none = {"shape": SHAPE, "task": "", "home": "", "since": "", "run": {}}
        try:
            there = json.loads(profile.opened(self.file))
            return none | there if there["shape"] == SHAPE and isinstance(there.get("run", {}), dict) else none
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            return none

    def keep(self, **what) -> None:
        """When it can't be written, the page knows less, and nothing else is wrong."""
        try:
            with self.lock:
                profile.put(json.dumps(self.known() | what, ensure_ascii=False, indent=1).encode("utf-8", "replace"), self.file)
        except OSError:
            pass

    # ------------------------------------------------------------ the task
    def why_not(self) -> str:
        """Why the desk can't do it on this computer. Empty when it can."""
        return NOT_HERE if not timers.kind() else "" if timers.python() else NO_QUIET_PYTHON

    def _left_behind(self) -> str:
        """The name of the task from the folder this desk was in before. When there still is a desk in that folder, this one is a copy and the task is not ours."""
        known = self.known()
        return known["task"] if known["task"] not in ("", self.name) and known["home"] and not Path(known["home"], "profile.json").exists() else ""

    def put(self, me: dict) -> None:
        """Puts the task there, or takes it away when the answers say never. Raises timers.Refused when the computer does not do it."""
        setting = shape.by_itself(me)
        with self.switching:
            known, old, now = self.known(), self._left_behind(), day.now()
            if setting["often"] == "never":
                for name in filter(None, (self.name, old)) if timers.kind() else ():
                    timers.away(name)
                self.keep(task="", home="", since="")
                return
            if self.why_not():
                raise timers.Refused("the desk can't do it on this computer")
            self.keep(task=self.name, home=turns.of(self.home))   # first, so that it is known also when the desk is closed in the middle
            try:
                timers.put(self.name, timers.plan(self.home, setting), next_due(setting, now))
            except timers.Refused:
                self.keep(task=known["task"], home=known["home"])
                raise
            self.keep(since=now.isoformat(timespec="seconds"))
            if old:
                timers.away(old)

    def check(self, me: dict) -> dict:
        """Asks the computer, and keeps what is wrong in words, with the words of the button that sets it right."""
        self.checked = {"wrong": "", "press": ""}
        if not self.to_check(me):
            return self.checked
        on = shape.by_itself(me)["often"] != "never"
        try:
            got = timers.there(self.name)
            if on:
                wrong = self._wrong(me, got)
            elif got or (self._left_behind() and timers.there(self._left_behind())):
                wrong = f"It is off here, and its task is still in {WHO[timers.kind()]}. It does nothing there, and one press takes it away."
            else:
                wrong = ""
                self.keep(task="", home="", since="")
            self.checked = {"wrong": wrong, "press": "" if not wrong or (on and self.why_not()) else "Set it right" if on else "Take it away"}
        except timers.Refused as problem:
            self.checked = {"wrong": f"The desk can't ask {WHO[timers.kind()]} about its task now, because {problem}.", "press": ""}
        return self.checked

    def to_check(self, me: dict) -> bool:
        """Somebody who never used it has no task, so nobody is asked about one."""
        return bool(timers.kind()) and (shape.by_itself(me)["often"] != "never" or bool(self.known()["task"]))

    def _wrong(self, me: dict, got: timers.Task | None) -> str:
        who, when, want = WHO[timers.kind()], shape.when_by_itself(me), timers.plan(self.home, shape.by_itself(me))
        nothing = "so the desk does not look by itself"
        if not got and self._left_behind():
            return f"This desk was in another folder when you switched that on. The task in {who} still belongs to the old place, {nothing}."
        if not got:
            return f"{shape.first_up(who)} has no task for it{' any more' if self.known()['task'] == self.name else ''}, {nothing}."
        if not got.on:
            return f"Its task is switched off in {who}, {nothing}."
        if not (timers.same(want.folder, got.folder) and timers.same(want.words, got.words)):
            return f"Its task in {who} starts something else than this desk: {got.folder or got.program}."
        if "?" not in got.program and not Path(got.program).is_file():
            return f"Its task in {who} starts a Python that is not there any more, {nothing}: {got.program}"
        if (got.days, got.at) != (want.days, want.at):
            days = {tuple(range(7)): "every day", tuple(range(5)): "on weekdays"} | {(n,): f"every {name}" for n, name in enumerate(WEEK)}
            return f"In {who} its task is set to {f'{days[got.days]} at {got.at}' if got.days in days and got.at else 'another time'}, and here it says {when}."
        return ""

    # ------------------------------------------------------------ in words
    def went(self, me: dict, now: datetime.datetime, looked=lambda since: False) -> str:
        """How the last look by itself went, or that one was due and did not happen. Empty when there is nothing to say yet. `looked` says if anybody has
        answered since a moment. Then nobody is sent to the button any more."""
        setting = shape.by_itself(me)
        if setting["often"] == "never":
            return ""
        known = self.known()
        if self.going.taken():
            return "It is looking by itself right now. What it finds shows up when you come back to this page."
        due, began, since = last_due(setting, now), _read(known["run"].get("began", "")), _read(known["since"])
        if since and since < due and now - due > SOON and not (began and began > due - SOON):
            why = "" if self.checked["wrong"] or not timers.kind() else f" {LATER[timers.kind()][1]}"
            return f"It did not look by itself {_say(due, now)}.{why}" + (LONGER if why and timers.kind() == "windows" and not looked(due) else "")
        return self._told(known["run"], began, now, looked) if began else ""

    @staticmethod
    def _told(run: dict, began: datetime.datetime, now: datetime.datetime, looked) -> str:
        when, how, new, out_of = _say(began, now), run.get("how", ""), run.get("new"), run.get("asked", 0)
        named = {name: [site for site in run.get(name, ()) if site in sites.SITES] for name in ("refused", "locked", "unsure")}
        more = [f"{sites.names_of(named['refused'])} did not take your key."] if named["refused"] else []
        more += [f"{sites.names_of([site])} was not asked, because its key is not in .env." for site in named["locked"]]
        if named["unsure"]:
            more.append(f"{sites.names_of(named['unsure'])} {'was' if len(named['unsure']) == 1 else 'were'} not asked, because you have not said yes to that yet.")
        silent = run.get("silent", 0)
        if how == "looked" and silent:
            more.append(f"{silent:,} of the {out_of:,} it asked did not answer.")
        more += [f"Something in the desk itself went wrong on the way: {one}." for one in run.get("odd", ())[:1]] + list(run.get("trouble", ()))
        more = [*Itself._was_read(run.get("reading")), *more]
        said = {
            "looked": f"Looked by itself {when}{'' if new is None else f', {new:,} new' if new else ', nothing new'}.",
            "silent": f"It tried to look by itself {when}, and nobody that it asked sent anything.",
            "offline": f"It did not look by itself {when}, because this computer had no network.",
            "nobody": f"It did not look by itself {when}, because there is nobody to ask.",
            "broken": f"It did not look by itself {when}, because the desk could not use your answers.",
            "late": f"It began to look by itself {when} and was not done after half an hour, so it stopped.",
            "wrong": f"It began to look by itself {when}, and something in the desk went wrong: {run.get('what', '')}."
                     f"{'' if looked(_read(run.get('ended', '')) or began) else ' Press the button to look now.'}",
        }.get(how, f"It began to look by itself {when} and broke off. Most likely this computer was switched off in the middle.")
        return " ".join([said, *more])

    @staticmethod
    def _was_read(one) -> list[str]:
        """What an AI has read then, or why it has not. Nothing for somebody who has allowed none."""
        if not isinstance(one, dict) or one.get("which") not in ai.KINDS:
            return []
        who, count, why = rounds.name(one["which"]), one.get("read"), str(one.get("why") or "")
        if not count and not why:
            return [f"{who} had nothing to read."]
        return [f"{who} read {day.many(count, 'posting') if count else 'nothing'}.{why and f' {why}'}"]

    @staticmethod
    def reads(me: dict) -> dict | None:
        """The line with the number of postings an AI may read with nobody there. Only for somebody who has picked an AI and lets the desk look by itself."""
        which, one = me["reader"]["model"], shape.by_itself(me)
        if which not in ai.KINDS or one["often"] == "never":
            return None
        who, pays = rounds.name(which), {"plan": f"It uses {rounds.WHOSE.get(which)} while nobody is there.", "use": "You pay for that, up to your limit for a day in Set up.", "": "It costs nothing."}[ai.KINDS[which].pays]
        count, says = shape.reads_by_itself(me), f"{pays} With 0 it reads nothing then."
        if not count and one.get("read"):
            says = f"You allowed {one['read']:,} for {day.NAMES.get(one.get('by'), 'another AI')} and have picked {day.NAMES[which]} since then, so nothing is read until you say a number for it. {says}"
        if count and not ai.in_the_file(which):
            says += f" The key for {day.NAMES[which]} is only known to the window that runs the desk. A look by itself can't see it there, so put it into the file .env."
        return {"name": f"Postings {day.NAMES[which]} may read each time", "value": str(count), "says": says, "by": which}

    def says(self, me: dict, now: datetime.datetime, sure: bool = True) -> str:
        """What stands beside the control."""
        setting, why = shape.by_itself(me), self.why_not()
        if why:
            return why
        if setting["often"] == "never":
            return "The desk looks only when you press the button."
        some = [*(["the employers you follow"] if shape.named(me) else []), *(["the job sites you ticked"] if sites.ticked(me) and sure else [])]
        asks = f"It asks {shape.join(some)}, sorts, and stops. It never applies." if some else "There is nobody to ask yet, so it does nothing."
        only_here = [site for site in sites.ticked(me) if not keys.in_the_file(site)]
        if only_here:
            asks += (f" The key for {sites.names_of(only_here)} is only known to the window that runs the desk. A look by itself can't see it there, so put it into the file .env.")
        following = "" if self.checked["wrong"] else f" The next look is {_say(next_due(setting, now), now)}."   # nobody can promise one without its task
        return f"{asks} {LATER[timers.kind()][0]}{following}"

    def ask_first(self, me: dict, setting: dict, on: bool = False) -> dict:
        """The question before job sites are asked with nobody there, for somebody who has never pressed "Look now" with these ticks. `on` is for a desk that looks
        by itself already, and leaves them out until then."""
        some, one, when = sites.ticked(me), len(sites.ticked(me)) == 1, shape.when_by_itself({"by_itself": setting})
        it = "it" if one else "them"
        words = f"{sites.names_of(some)} {'is' if one else 'are'} ticked because {'it suits' if one else 'they suit'} your answers, and you have not said yes to {it} yet. "
        words += (f"A look by itself leaves {it} out until you say yes." if on else f"Should the desk ask {it} with nobody there, {when}?")
        return {"words": f"{words} What {'it' if one else 'each of them'} gets stands beside the tick{'' if one else 's'}.", "sites": some,
                "yes": f"Yes, ask {it} too" if on else f"Yes, ask {it} {when}", "no": "" if on else "No, leave it off"}

    def page(self, me: dict, place: str, sure: bool, wish: dict | None = None, looked=lambda since: False) -> dict | None:
        """Everything about it on Today or on the Job board. Somebody who names the employers has the control on Today, and everybody else on the Job board.
        `wish` is a setting that waits for the answer to ask_first(), and `looked` is for went()."""
        home, now, setting = "today" if shape.mind(me) == "yes" else "board", day.now(), shape.by_itself(me)
        on, went = setting["often"] != "never", self.went(me, now, looked)
        if place != home and (place == "board" or not (went or self.checked["wrong"])):
            return None
        seen = {"went": went, **self.checked, "check": self.to_check(me), "control": None, "ask": None, "way": None}
        if place != home:
            return seen | {"way": {"to": "#board", "words": f"Change when it looks, on the {day.BOARD}"}}
        shown = wish or setting
        if wish or (on and not sure and sites.ticked(me)):
            seen["ask"] = self.ask_first(me, shown, not wish)
        return seen | {"control": {
            "name": "Look for me", "options": [[often, *words] for often, words in form.OFTEN.items()], "often": shown["often"], "can": on or not self.why_not(),
            "days": list(WEEK), "day": shown["day"], "day_name": "On which day", "at": shown["at"], "at_name": "At what time", "says": "" if wish else self.says(me, now, sure), "reads": None if wish else self.reads(me)}}


# ---------------------------------------------------------------- one look with nobody there
def _online(addresses: list[str]) -> bool:
    """Can one of those that are going to be asked be found? Nothing is asked of them here."""
    hosts = {urlsplit(address).hostname for address in addresses}
    for wait in NO_NET:
        time.sleep(wait)
        for host in hosts:
            try:
                socket.getaddrinfo(host, 443)
                return True
            except OSError:
                pass
    return False


def _stop(itself: Itself, began: str) -> None:
    itself.keep(run={"began": began, "ended": day.now().isoformat(timespec="seconds"), "how": "late"})
    os._exit(1)


def run(home: Path) -> int:
    """One look, and what came of it. It says nothing to anybody, because nobody is there. A task that finds no desk takes itself off the computer, and so does
    one that finds out that the setting is off by now."""
    from .server import Folder   # it needs this file too, so it can't come first

    home = Path(home)
    if not (home / "profile.json").is_file():
        if home.parent.is_dir():   # and not only a disk that is not plugged in
            _take_it_off(timers.name_of(home))
        return 0
    desk = Folder(home)
    itself = desk.itself
    if not itself.going.take(5):   # one is looking already
        return 0
    try:
        _, me, broken = desk.on_disk()
        if not broken and shape.by_itself(me)["often"] == "never":
            _take_it_off(itself.name)
            return 0
        now = day.now()
        began = now.isoformat(timespec="seconds")
        itself.keep(run={"began": began, "ended": "", "how": ""})
        boards.ODD.clear()
        end, until = threading.Timer(LIMIT, _stop, (itself, began)), time.monotonic() + READ_UNTIL
        end.daemon = True
        end.start()
        try:
            said = desk.look_by_itself(f"{now:%H:%M}", _online, until)
        except Exception as problem:   # nobody would ever hear of it otherwise
            said = {"how": "wrong", "what": boards.where(problem)}
        end.cancel()
        itself.keep(run={"began": began, "ended": day.now().isoformat(timespec="seconds"), "odd": boards.ODD[:3]} | said)
        return 0
    finally:
        itself.going.give()


def _take_it_off(name: str) -> None:
    try:
        if timers.kind():
            timers.away(name)
    except timers.Refused:
        pass   # the page says it when somebody opens the desk
