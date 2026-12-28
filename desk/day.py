"""Today: what the job pages said when they were last read, and the list the answers make of it.

    Reading(folder).ask(boards)     asks the employers, and remembers what each one said
    Reading(folder).how_far()       how many of them are done, while it asks
    Reading(folder).keep(boards)    writes that down in last_reading.json, beside the answers
    Reading(folder).sort(me)        the last reading, sorted by the answers, the tracker and the rules
    Reading(folder).today(me)       the whole page in words: the lists, what was ruled out and why, and who did not answer

A job the person decided on today leaves a line in its place that says where it went. From the next day on it is only counted.
A job that one of their rules takes away is ruled out, with that rule as the reason.

Of every job only what the list needs is kept, not the text of the posting. The list is made again from the saved answers
each time it is shown, so a change in Set up counts at once. When an AI has read some of them, on the page, in a look by itself or in Claude Code, sort() takes
what it answered and decides by that. What there is to read is in toread.py, and nothing in this file asks anybody.

For somebody whose field is searched, the jobs of the job sites are sorted together with these, see board.py. Today takes the best ones, and the
rest stays on the Job board."""
import datetime
import json
import threading
from collections import Counter
from pathlib import Path
from typing import NamedTuple

from . import boards, profile, shape, sites

FILE = "last_reading.json"
SHAPE = 1   # goes up when the file changes its shape. An older one is then read again and not misunderstood
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
          "December")
RULED_OUT = {   # the ones that came closest are shown first
    "rule": "Taken away by a rule of yours", "breaker": "Ruled out by a deal breaker of yours", "work": "Most of the day is something else", "pay": "They don't post their pay", "kind": "A kind of job you said no to", "place": "Not where you want to work",
    "title": "Not one of your titles"}
NOBODY = ("Nobody has read these jobs. The desk only looked at the title, the place, the kind of job and the pay, so read a posting yourself before "
          "you decide.")
BOARD = "Job board"   # the name of the page that shows everything the job sites have
LEAD = (f"What fits best comes first, and the rest stays on the {BOARD}. A job's title opens the real posting in a new tab. Once you decide on a job, it leaves this "
        "list. Say why when a job is wrong, and the desk suggests a rule.")
# Who reads, in the middle of a sentence. In the chat of Claude Code it is Claude itself.
NAMES = {"chat": "Claude", "code": "Claude Code", "codex": "Codex", "claude": "Claude", "other": "your AI", "local": "the model on your computer"}
_ASKS = "in Set up, and it reads after you say yes to a number."
READERS = {"claude": f"You picked Claude with an API key {_ASKS}", "other": f"You picked another AI with a key {_ASKS}", "codex": f"You picked Codex {_ASKS}",
           "local": f"You picked a model on your own computer {_ASKS}", "code": f"You picked Claude Code {_ASKS}", "none": ""}


def now() -> datetime.datetime:
    """This moment, on this computer's clock."""
    return datetime.datetime.now().astimezone()


def many(count: int, what: str) -> str:
    return f"{count:,} {what}{'' if count == 1 else 's'}"


def on(day: datetime.date) -> str:
    return f"{day.day} {MONTHS[day.month - 1]} {day.year}"


def at(when: str) -> str:
    moment = datetime.datetime.fromisoformat(when).astimezone()
    return f"{on(moment)} at {moment:%H:%M}"


def since(when: str) -> str:
    """The reading before, the short way."""
    moment = datetime.datetime.fromisoformat(when).astimezone()
    return f"{moment:%H:%M} today" if moment.date() == now().date() else on(moment)


def ago(day: datetime.date, today: datetime.date) -> str:
    """How old a posting is, the way a person would say it."""
    days = (today - day).days
    if days < 2:
        return "yesterday" if days == 1 else "today"
    if days < 14:
        return f"{days} days ago"
    if days < 60:
        return f"{days // 7} weeks ago"
    if days < 365:
        return f"{days // 30} months ago"
    return "more than a year ago" if days < 730 else f"more than {days // 365} years ago"


def mark(job: dict) -> str:
    """Tells one version of a posting from another. What was read in the old one does not count for the new one."""
    words = json.dumps([job[k] for k in ("title", "location", "employment_type", "pay", "stated", "text")], ensure_ascii=False)
    return profile.mark(words.encode("utf-8", "replace"))[:12]


_FROM_A_SITE = ("site", "there", "closes", "full", "contract")   # what only a job from a job site has, see sites.py


def kept(job: dict) -> dict:
    """One job without its text."""
    seen = shape.skim(job)
    for part in seen.values():
        part["quote"] = part["quote"][:400]
    return ({k: job[k] for k in ("id", "employer", "title", "posted", "url", "spots", "ranges")} | {k: job[k] for k in _FROM_A_SITE if k in job}
            | {"seen": seen, "mark": mark(job)})


def _kept(got: dict) -> dict:
    """One employer's answer, without the texts."""
    return {"name": got["name"], "jobs": [kept(job) for job in got["jobs"]], "unread": got["unread"]}


def mark_new(jobs: list[dict], old: dict | None, when: str) -> dict:
    """The jobs that were not there at the reading before, and when that was. What was new this morning stays new all day, so a
    second press does not make it look seen. An employer that is read for the first time has nothing marked, or it would be everything."""
    if not (old and old["when"]):
        return {"jobs": [job | {"new": False} for job in jobs], "before": ""}
    same_day = old["when"][:10] == when[:10]
    there = {job["id"]: same_day and job.get("new", False) for job in old["jobs"]}
    return {"jobs": [job | {"new": there.get(job["id"], True)} for job in jobs],
            "before": same_day and old.get("before") or old["when"]}


def newest(written: dict, heard: dict) -> dict:
    """What is in the file, and what this program heard and could not write down yet. Another program can have written something newer meanwhile, and then
    that counts."""
    return written | {who: one for who, one in heard.items() if who not in written or one["when"] >= written[who]["when"]}


def answered(said: dict, since: datetime.datetime | None) -> bool:
    """Is there anybody in here at all, or somebody who has answered since that moment?"""
    return any(not since or (one["when"] and datetime.datetime.fromisoformat(one["when"]) > since) for one in said.values())


class Found(NamedTuple):
    """What the job sites sent, for somebody whose field is searched. board.Looking.found() makes it. For everybody else there is none."""
    jobs: list      # a verdict on each
    read: list      # when each site answered last
    before: list    # and when it did before that
    sent: int       # how many jobs are still open
    tally: dict     # for the log: the jobs of the sites that answered, how many those are, and how many did not
    sites: list     # the ones that are ticked, in a few words each
    notes: list


class Reading:
    """What every employer said last. One that does not answer now keeps what it said before."""

    def __init__(self, home: Path):
        self.file, self.lock, self.heard = Path(home) / FILE, threading.Lock(), {}   # `heard` is not written down yet
        self.rounds, self.counting = {}, threading.Lock()   # for every ask() that is going on: how many are done, out of how many

    def _written(self) -> dict:
        try:
            there = json.loads(profile.opened(self.file))
            return there["employers"] if there["shape"] == SHAPE else {}
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            return {}   # nothing is lost: the next press on the button reads it all again

    def _all(self) -> dict:
        return newest(self._written(), self.heard)

    def ever(self, since: datetime.datetime | None = None) -> bool:
        """Was any employer asked before, also one that is not followed any more? With `since`: has one answered after that moment?"""
        with self.lock:
            return answered(self._all(), since)

    def ask(self, following: list, whole: dict | None = None) -> dict:
        """Asks these employers, see boards.read_all(). Gives back a sentence for each one its service does not know. `whole` gets every job with
        the text of its posting, by its key, for somebody who is going to read some of them."""
        mine = object()

        def one_done() -> None:
            with self.counting:
                self.rounds[mine][0] += 1

        with self.counting:
            self.rounds[mine] = [0, len(following)]
        try:
            got = boards.read_all(following, lambda one: _kept(one) | ({"whole": one["jobs"]} if whole is not None else {}), one_done)
        finally:
            with self.counting:
                del self.rounds[mine]
        when = now().isoformat(timespec="seconds")
        with self.lock:
            before = self._all()
            for board in following:
                said, old = got[board.address], before.get(board.address)
                if not isinstance(said, boards.NoAnswer):
                    for job in said.pop("whole", ()):
                        whole[f"{board.id} {job['id']}"] = job
                    self.heard[board.address] = said | mark_new(said["jobs"], old, when) | {"when": when, "problem": "", "wrong": False}
                    continue
                if said.wrong or not old:   # an employer the service does not know has no jobs, also none from before
                    old = {"name": boards.called(board, []), "jobs": [], "unread": 0, "when": ""}
                old |= mark_new(old["jobs"], old, when)   # what it said another day is not new today
                self.heard[board.address] = old | {"problem": str(said), "wrong": said.wrong}
        return {address: str(said) for address, said in got.items() if isinstance(said, boards.NoAnswer) and said.wrong}

    def take(self, board: boards.Board, said: dict) -> None:
        """What this employer said when somebody else asked it, see scout.py. What the desk knows itself and is newer stays."""
        with self.lock:
            there = self._all().get(board.address)
            if not there or there["when"] < said["when"]:
                self.heard[board.address] = said

    def how_far(self) -> str:
        """What the page says while it waits. Empty when nobody is asked, or only one, because then there is nothing to count."""
        with self.counting:
            done, out_of = (sum(one[n] for one in self.rounds.values()) for n in (0, 1))
        return f"{done:,} of {out_of:,} are done." if out_of > 1 else ""

    def keep(self, following: list) -> str:
        """Writes down what these employers said and forgets everybody else in the file. Gives a sentence when it can't."""
        with profile.alone(self.file.parent), self.lock:
            said, there = self._all(), self._written()
            now = {board.address: said[board.address] for board in following if board.address in said}
            if now != there:
                words = json.dumps({"shape": SHAPE, "employers": now}, ensure_ascii=False)
                try:
                    profile.put(words.encode("utf-8", "replace"), self.file)
                except OSError as problem:
                    why = (problem.strerror or "no reason given").lower()
                    return f"This list can't be kept in {self.file.name} ({why}), so it is gone when you close the desk."
            for address in now:
                self.heard.pop(address, None)
        return ""

    def about(self, following: list) -> list[dict]:
        """Every employer in a few words, for the list in Set up and for the one beside Today."""
        with self.lock:
            said = self._all()
        found = []
        for board in following:
            one = said.get(board.address)
            if not one:
                words = "Not read yet"
            elif one["wrong"]:
                words = f"{board.title} does not know this name"
            elif one["problem"]:
                words = "Did not answer" + (f", {many(len(one['jobs']), 'job')} from before" if one["jobs"] else "")
            else:
                words = many(len(one["jobs"]), "open job") if one["jobs"] else "No open jobs now"
            name = one["name"] if one else boards.called(board, [])
            found.append({"address": board.address, "id": board.id, "name": name, "words": words})
        return found

    def marks(self, me: dict) -> dict:
        """{the key of a job: which version of its posting this is}, for every job in the last reading."""
        return {f"{board.id} {job['id']}": job.get("mark") for board, one in self._said(me)[1].items() for job in one["jobs"]}

    def _said(self, me: dict) -> tuple[list, dict]:
        """The employers in these answers, and what each one said last."""
        following = [boards.find(address) for address in shape.named(me)]
        with self.lock:
            everything = self._all()
        return following, {board: everything[board.address] for board in following if board.address in everything}

    @staticmethod
    def _verdicts(me: dict, said: dict, read: dict | None = None) -> list[dict]:
        found = []
        for board, one in said.items():
            for job in one["jobs"]:
                key = f"{board.id} {job['id']}"
                there = (read or {}).get(key)
                if there and there["mark"] == job.get("mark"):   # read, and still the same posting
                    v = shape.decide(me, there["job"] | {"new": job.get("new", False)}, there["answers"]) | {"answers": there["answers"]}
                else:
                    v = shape.decide(me, job)
                found.append(v | {"board": board.id, "key": key, "before": one.get("before", "")})
        return found

    def silent(self, me: dict) -> int:
        """How many of the employers did not answer when they were asked last."""
        return sum(bool(one["problem"]) for one in self._said(me)[1].values())

    def job(self, me: dict, key: str, read: dict | None = None) -> dict | None:
        """One job of the last reading, by the key it has on the page."""
        return next((v for v in self._verdicts(me, self._said(me)[1], read) if v["key"] == key), None)

    def sort(self, me: dict, known=None, agreed=None, read: dict | None = None, found: Found | None = None) -> dict:
        """The last reading: what is on the list, what fits and did not get a place, and what is not here and why. `known` is the
        tracker.Known with the jobs the person decided on already, and `agreed` the rules.Agreed with the rules they agreed to. `read`
        has the postings somebody read and what they answered, by the key of the job. `found` has the jobs of the job sites. One that only has
        a name close to the titles never gets on Today."""
        following, said = self._said(me)
        today, verdicts = now().date(), shape.once(self._verdicts(me, said, read), found.jobs if found else [])
        rows = known.among(verdicts) if known else {}
        here, elsewhere = [], []
        for v in agreed.take_away(verdicts) if agreed else verdicts:
            row = rows.get(v["key"])
            first = v.get("was", v)   # before the rules. One that was decided on today stays, also when a rule came out of it
            if row and (row["added"] != today or first["list"] == "out"):
                elsewhere.append(first | {"row": row})
            elif row:   # it keeps its place, so that the list does not fill up again behind it
                here.append(first | {"row": row, "went": known.went(row, today) | {"rule": agreed.after(row, today) if agreed else None}})
            else:
                here.append(v | {"went": None})
        shown, over = shape.pick(me, [v for v in here if not v["near"]])
        answered = [one for one in said.values() if one["when"] and not one["problem"]]
        tally = {"jobs": sum(len(one["jobs"]) for one in answered), "answered": len(answered), "silent": len(said) - len(answered), "reached": len(shown)}
        tally |= found.tally if found else {}
        return {"following": following, "said": said, "today": today, "verdicts": verdicts, "here": here, "elsewhere": elsewhere, "shown": shown,
                "over": over, "tally": tally, "known": known, "found": found}

    def today(self, me: dict, saved: bool = True, known=None, agreed=None, jobs: dict | None = None) -> dict:
        """The page called Today, in words. The page itself only puts them in their place. `jobs` is what sort() made of it."""
        jobs = jobs or self.sort(me, known, agreed)
        following, said, today, verdicts, here, elsewhere, shown, over, known, found = (jobs[name] for name in (
            "following", "said", "today", "verdicts", "here", "elsewhere", "shown", "over", "known", "found"))
        elsewhere = [v for v in elsewhere if not v["near"]]
        over, on_board = [v for v in over if not on_a_site(v)], [v for v in over if on_a_site(v)]
        left, more = ([v for v in some if not v["went"]] for some in (shown, over))
        read = [one["when"] for one in said.values() if one["when"]]
        page = {"state": "", "notes": self._notes(following, said) + (found.notes if found else []), "nobody": "", "empty": "", "lists": [], "over": None,
                "out": [], "employers": self.about(following), "done": "", "elsewhere": left_out(elsewhere, known),
                "check": [] if left and all(v["read"] for v in left) else shape.checks(me), "sites": found.sites if found else [],
                "more": _on_the_board([v for v in on_board if not v["went"]], [v for v in here if v["near"] and v["list"] != "out" and not v["went"]]),
                "lead": "", "asking": "", "way": None, "board": []}
        if found:
            page |= {"lead": f"One press asks {_whom(following, found, ' you follow', ' you ticked')}. {LEAD}", "board": _with_a_way(page["more"]),
                     "asking": f"Asking {_whom(following, found)}, one question a second at each."}
        if read or (found and found.read):
            own = sum(len(one["jobs"]) for one in said.values())
            page["state"] = (f"Read on {at(min([*read, *(found.read if found else [])]))}. {_how_many(own, len(read), found)}"
                             + _news(_before(jobs), new_ones(jobs)))
        out = [v for v in here if v["list"] == "out" and (v["read"] or not on_a_site(v))]   # the others are on the Job board, with their reasons
        page["empty"] = "" if shown else self._empty(me, saved, following, said, len(verdicts), any(v["list"] != "out" for v in elsewhere),
                                                     any(v["because"] == "rule" for v in here), found, bool(out))
        if found and BOARD in page["empty"]:
            page["way"] = {"to": "#board", "words": f"Go to the {BOARD}"}
        if shown and not left:
            page["done"] = "You have been through today's list."
        if left or more:
            page["nobody"] = " ".join(filter(None, (NOBODY, READERS[me["reader"]["model"]], *what_they_lack(left))))
            if any(v["read"] for v in left):
                page["nobody"] = who_read(left)
        for which, name in (("main", "Your main list"), ("now", "Your For now list")) if shown else ():
            page["lists"].append({"name": name, "jobs": [job(v, today, bool(found)) | {"read": in_the_posting(v, any(one["read"] for one in shown))} for v in shown if v["list"] == which]})
        if over:
            page["over"] = {"name": f"{len(more):,} more {'fits' if len(more) == 1 else 'fit'}, over the "
                                    f"{me['reader']['jobs_per_day']:,} a day you asked for" if more else "You have been through the others too",
                            "jobs": [job(v, today) | {"read": in_the_posting(v)} for v in over]}
        if me["work"]["titles"]:
            page["out"] = ruled_out(out)
        return page

    @staticmethod
    def _notes(following: list, said: dict) -> list[str]:
        notes = []
        for board in following:
            one = said.get(board)
            if not one and said:   # when nobody is read yet, the page says so once
                notes.append(f"{boards.called(board, [])} is not read yet, so press the button.")
            elif one and one["wrong"]:
                notes.append(f"{one['problem']}. Its address in Set up is wrong, or the employer has moved: {board.address}")
            elif one and one["problem"]:
                notes.append(f"{one['name']} did not answer, because {one['problem']}. " + (
                    f"Its {many(len(one['jobs']), 'job')} here {'is' if len(one['jobs']) == 1 else 'are'} from {at(one['when'])}."
                    if one["jobs"] else "None of its jobs are here."))
            if one and one["unread"]:
                notes.append(f"{many(one['unread'], 'job')} of {one['name']} could not be read, so look at its own page too: "
                             f"{board.address}")
        return notes

    @staticmethod
    def _empty(me: dict, saved: bool, following: list, said: dict, jobs: int, decided: bool, by_rule: bool, found: Found | None = None,
               below: bool = False) -> str:
        """Why there is nothing on the list. `below` says if some reasons are on this page too, and not only on the Job board."""
        if not saved:
            return "Nothing is saved in Set up yet. Fill it in first, and this list goes by your answers."
        if found:
            asked = shape.join([*([f"your {many(len(following), 'employer')}"] if following else []), *(one["name"] for one in found.sites)])
            if not asked:
                return f"{sites.none(me, ' on the Job board')}, so there is nobody to ask."
            if not said and not found.read:
                return f"Nothing is read yet. Press the button, and the desk asks {asked} for open jobs."
            if not jobs:
                return "Nobody that was asked sent an open job."
            if me["work"]["titles"] and not decided:
                why = "Below and on the Job board you see why." if below else "The Job board says why."
                return f"None of the {many(jobs, 'open job')} fits {'your answers and your rules' if by_rule else 'your answers'}. {why}" if jobs > 1 else (
                    f"The one open job does not fit your answers. {why}")
        if not following:
            return "You follow no employers yet. Add one in Set up, and its jobs come here."
        if not said:
            return (f"Nothing is read yet. Press the button, and the desk asks your {many(len(following), 'employer')} for "
                    "their open jobs.")
        if not jobs and all(one["problem"] for one in said.values()):
            return "None of your employers answered, so there is nothing to show."
        if not jobs:
            some = any(one["problem"] for one in said.values())
            return f"{'The employers that answered' if some else 'Your employers'} have no open jobs now."
        if not me["work"]["titles"]:
            return "Add a job title in Set up. Without one, no job fits."
        yours = "your answers and your rules" if by_rule else "your answers"
        if decided and by_rule:
            return "There is nothing new for you. You decided on some of the jobs that fit, and your rules take the others away. Below you see which."
        if decided:
            return "There is nothing new for you. You have decided on every open job that fits your answers."
        return (f"None of the {many(jobs, 'open job')} fits {yours}. Below you see why." if jobs > 1 else
                f"The one open job does not fit {yours}. Below you see why.")


def reader_of(v: dict) -> tuple:
    """Who read this job, by a name of NAMES, and which model. When several did, the one with the most answers. ("", "") when nobody has read it."""
    by = Counter(tuple(one["by"]) for one in (v.get("answers") or {}).values() if one.get("by"))
    return by.most_common(1)[0][0] if v["read"] and by else ("chat", "") if v["read"] else ("", "")


def who_read(shown: list[dict]) -> str:
    """Which jobs on the list were read, and by whom."""
    by = Counter(shape.first_up(NAMES.get(reader_of(v)[0], "your AI")) for v in shown if v["read"])
    read, them = sum(by.values()), "it" if sum(by.values()) == 1 else "them"
    if len(by) == 1:
        who, quotes = f"{next(iter(by))} read", "quotes"
        some = f"{'the one job' if read == 1 else f'all {read:,} jobs'} on this list" if read == len(shown) else f"{read:,} of the {many(len(shown), 'job')} on this list"
    else:
        first, *more = by.items()
        who, quotes = f"{first[0]} read {first[1]:,}", "each quotes"
        some = shape.join(["", *(f"{name} {count:,}" for name, count in more)]).removeprefix(", ") + f" of the {many(len(shown), 'job')} on this list"
    said = f"{who} {some.strip()}, and {quotes} the posting for what it says about {them}."
    if read == len(shown):
        return said
    others = len(shown) - read
    return (f"{said} Nobody has read the "
            f"other{'' if others == 1 else f' {others:,}'}: there the desk only looked at the title, the place, the kind of job and the pay.")


def _before(jobs: dict) -> list[str]:
    """When everybody that answered was asked before this. Empty when nobody was."""
    return [one["before"] for one in jobs["said"].values() if one.get("before") and not one["problem"]] + (jobs["found"].before if jobs["found"] else [])


def new_ones(jobs: dict) -> int | None:
    """How many of the jobs that fit are new, out of what sort() made. None when nobody was asked before."""
    return sum(v["new"] for v in jobs["shown"] + jobs["over"]) if _before(jobs) else None


def _news(before: list[str], count: int | None) -> str:
    """The same in words. Nothing is said when there was no reading before."""
    if count is None:
        return ""
    then = since(min(before))
    return f" Nothing that fits is new since {then}." if not count else (
        f" One that fits is new since {then}, and it comes first." if count == 1 else f" {count:,} that fit are new since {then}, and they come first.")


def _how_many(own: int, employers: int, found: Found | None) -> str:
    """The jobs that were read, and at how many places."""
    sent = many(found.sent, "open job" if not employers else "job") if found else ""
    parts = ([f"{many(own, 'open job')} at {many(employers, 'employer')}"] if employers or not found else []) + (
        [f"{sent} on {many(len(found.read), 'job site')}"] if found and found.read else [])
    return f"{shape.join(parts)}."


def on_a_site(v: dict) -> bool:
    """Is this job on the Job board? One that is also on the job page of an employer the person follows is on both."""
    return bool(v["site"] or v["also_on"])


def _on_the_board(more: list[dict], close: list[dict]) -> str:
    """What is on the Job board and not on Today, in one or two sentences."""
    names = len({shape.one_job(v) for v in close})
    return " ".join(([f"{many(len(more), 'more job')} that {'fits is' if len(more) == 1 else 'fit are'} on the {BOARD}."] if more else []) + (
        [f"{many(names, 'job')} {'there' if more else f'on the {BOARD}'} {'comes' if names == 1 else 'come'} close to your titles by name."] if names else []))


def _with_a_way(words: str) -> list[dict]:
    """The same sentence in pieces, where the name of the board leads to it."""
    before, name, after = words.partition(BOARD)
    return [{"words": before, "to": ""}, {"words": name, "to": "#board"}, {"words": after, "to": ""}] if name else []


def _whom(following: list, found: Found, they="", ticked="") -> str:
    """Whom one press asks, for somebody whose field is searched."""
    some = ([f"the employers{they}"] if following else []) + ([f"the job sites{ticked}"] if found.sites else [])
    return shape.join(some or [f"the employers{they}", f"the job sites{ticked}"])


def what_they_lack(jobs: list[dict]) -> list[str]:
    """What no job of a site says, once for each site that is on the list."""
    return [it.lacks for site, it in sites.SITES.items() if it.lacks and any(v["site"] == site for v in jobs)]


def left_out(verdicts: list[dict], known) -> str:
    """The open jobs that are not on the page because the person decided on them, in one sentence."""
    no = {shape.one_job(v) for v in verdicts if known.said_no(v["row"])}
    kept = {shape.one_job(v) for v in verdicts} - no
    parts = ([f"{'one is' if len(kept) == 1 else f'{len(kept):,} are'} in your tracker"] if kept else []) + (
        [f"you said no to {'one' if len(no) == 1 else f'{len(no):,}'}"] if no else [])
    if not parts:
        return ""
    return f"{many(len(kept) + len(no), 'open job')} {'is' if len(kept) + len(no) == 1 else 'are'} left out here, because {shape.join(parts)}."


# ---------------------------------------------------------------- one job in words
def _posted(v: dict, now: datetime.date) -> str:
    if not v["posted"]:
        return "It does not say when it was posted."
    day = datetime.date.fromisoformat(v["posted"])
    return f"{sites.SITES[v['site']].posted if v['site'] else 'Posted'} {on(day)}, {ago(day, now)}."


def _clock(v: dict) -> str:
    """The hour a job closes. Nobody needs to hear that it is at midnight."""
    clock = v["closes"][11:16]
    return f" at {clock}" if clock and clock < "23:" else ""


def _closes(v: dict, now: datetime.date) -> str:
    """Until when somebody can apply. Some sites only say how long they list a job, and that is nothing to tell a person."""
    if not v["closes"] or not v["site"] or not sites.SITES[v["site"]].closing:
        return ""
    last, clock = datetime.date.fromisoformat(v["closes"][:10]), _clock(v)
    days = (last - now).days
    return f"Closes {('today' if not days else 'tomorrow') + clock if days < 2 else f'on {on(last)}{clock}, in {days:,} days'}."


def _its_name(one: dict) -> dict:
    """The name of the site a job was found on, as a link. `framed` is for a site that wants its name to stand out, see sites.Site."""
    it = sites.SITES[one["site"]]
    return {"words": it.name, "url": one["there"]} | ({"framed": True} if it.framed else {})


def _frames(v: dict) -> dict:
    """The names that have to stand at this job wherever it is shown, for a place that says nothing else about where it was found."""
    some = [name for one in ([v] if v["site"] else []) + v["also_on"] if (name := _its_name(one)).get("framed")]
    return {"names": some} if some else {}


def credit(v: dict) -> str:
    """The same in plain words, for a list in a report or in a chat. Empty for most jobs."""
    return "".join(f" On {one['words']}, {one['url']}" for one in _frames(v).get("names", ()))


def _found_on(v: dict, searched: bool) -> list[dict]:
    """Where a job was found, in pieces. The ones with an address are links."""
    places = [*([v] if v["site"] else []), *v["also_on"]]
    if not places:
        return [{"words": "Found on the employer's own job page.", "url": ""}] if searched else []
    pieces = [{"words": "Found on " if v["site"] else "Found on the employer's own job page, and on ", "url": ""}]
    for n, one in enumerate(places):
        pieces += [{"words": " and " if n == len(places) - 1 else ", ", "url": ""}] if n else []
        pieces.append(_its_name(one))
    return [*pieces, {"words": ".", "url": ""}]


def in_short(v: dict, now: datetime.date) -> list[dict]:
    """When a job was posted, where it was found and until when it is open, in one line for the Job board. It comes in pieces, and the ones with an
    address are links."""
    where, closes = _found_on(v, True), ""
    first = f"{sites.SITES[v['site']].posted if v['site'] else 'Posted'} {ago(datetime.date.fromisoformat(v['posted']), now)} on" if v["posted"] else "Found on"
    pieces = [{"words": f"{first} " if v["site"] else f"{first} the employer's own job page{' and ' if len(v['also_on']) == 1 else ', '}", "url": ""}, *where[1:-1]]
    if _closes(v, now):
        last, clock = datetime.date.fromisoformat(v["closes"][:10]), _clock(v)
        days = (last - now).days
        closes = f" Closes {('today' if not days else 'tomorrow') + clock if days < 2 else f'in {days:,} days'}."
    return [*pieces, {"words": f".{closes}{'' if v['posted'] else ' It does not say when it was posted.'}", "url": ""}]


def job(v: dict, now: datetime.date, searched: bool = False) -> dict:
    """One job with everything the list says about it, or only where it went. `searched` is for somebody whose field is searched: then every job says
    where it was found."""
    if v["went"]:
        return {"key": v["key"], "title": v["title"], "employer": v["employer"], **v["went"]}
    check = v["check"] + ([] if v["url"] else ["Its address does not start with https, so there is no link."])
    also, places = [], [v["place"]]
    for other in v["also"]:   # the same job, posted again for another town
        words = other["place"] or "No place named"
        if words in places:
            when = other["posted"] and on(datetime.date.fromisoformat(other["posted"]))
            words += f", posted {when}" if when else ", once more"
        places.append(other["place"])
        also.append({"words": f"{shape.stop(words)} {other['why']}" if other["list"] != v["list"] else words, "url": other["url"]} | _frames(other))
    return {"key": v["key"], "title": v["title"], "url": v["url"], "employer": v["employer"], "posted": _posted(v, now),
            "new": f"New since {since(v['before'])}" if v["new"] and v["before"] else "",
            "why": f"Here because {v['why'][:1].lower()}{v['why'][1:]}." if v["list"] == "now" else "",
            "lines": [shape.stop(part) for part in (v["place"], v["kind"], v["pay"]) if part], "check": check,
            "also": also, "found": _found_on(v, searched), "closes": _closes(v, now)}


def where_from(said: dict) -> str:
    """The same as plain words, for a report and for a chat. A name that has to be a link has its address behind it."""
    return " ".join(filter(None, ("".join(piece["words"] + (f" ({piece['url']})" if piece.get("framed") else "") for piece in said["found"]), said["closes"])))


def what_was_read(v: dict) -> list[str]:
    """What the reader said about one job, with its quotes, and where the posting beat the listing. Empty when nobody read it."""
    silent = [name for name, words in v["facts"] if words == "not mentioned"]
    return [f"{name}: {shape.stop(words)}" for name, words in v["facts"] if words != "not mentioned"] + (
        [f"Not mentioned: {shape.join(name.lower() for name in silent)}."] if silent else []) + v["against"]


def once_over(words: str) -> str:
    """A quote that ends with a full stop needs no second one behind it."""
    return words[:-1] if words.endswith(('.".', '!".', '?".')) else words


def in_the_posting(v: dict, some: bool = False) -> dict | None:
    """The same for the page, with who read it. `some` is for a list on which some were read: there a job that nobody has read says so."""
    if v["went"]:
        return None
    if v["read"]:
        which, model = reader_of(v)
        return {"by": f"What the posting says, read by {NAMES.get(which, 'your AI')}{f' with {model}' if model else ''}", "lines": [once_over(words) for words in what_was_read(v)]}
    if not v["full"]:
        return {"by": "", "lines": [f"No AI can read this one. {sites.SITES[v['site']].name} sends only its first lines."]} if some else None
    return {"by": "", "lines": ["Nobody has read this one."]} if some else None


def ruled_out(verdicts: list[dict]) -> list[dict]:
    """What did not make it, by reason. The same job with the same reason is said once."""
    found = {because: {} for because in RULED_OUT}
    for v in sorted((v for v in verdicts if v["list"] == "out"), key=lambda v: v["posted"], reverse=True):
        found[v["because"] if v["because"] in found else "breaker"].setdefault((v["employer"], v["title"], v["why"]), []).append(v)
    groups = []
    for because, jobs in found.items():
        count = sum(map(len, jobs.values()))
        rows = [{"title": title, "employer": employer, "url": same[0]["url"],
                 "why": ("" if why == shape.NOT_YOURS else shape.stop(why)) + (f" Posted {len(same)} times." if len(same) > 1 else "")}
                | next(filter(None, map(_frames, same)), {}) for (employer, title, why), same in jobs.items()]
        groups += [{"because": because, "name": f"{RULED_OUT[because]}: {count:,}", "jobs": rows}] if rows else []
    return groups
