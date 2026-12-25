"""Today: what the job pages said when they were last read, and the list the answers make of it.

    Reading(folder).ask(boards)     asks the employers, and remembers what each one said
    Reading(folder).how_far()       how many of them are done, while it asks
    Reading(folder).keep(boards)    writes that down in last_reading.json, beside the answers
    Reading(folder).sort(me)        the last reading, sorted by the answers, the tracker and the rules
    Reading(folder).today(me)       the whole page in words: the lists, what was ruled out and why, and who did not answer

A job the person decided on today leaves a line in its place that says where it went. From the next day on it is only counted.
A job that one of their rules takes away is ruled out, with that rule as the reason.

Of every job only what the list needs is kept, not the text of the posting. The list is made again from the saved answers
each time it is shown, so a change in Set up counts at once. No model reads these jobs on the page, whoever the person picked. When
Claude has read some of them in Claude Code, sort() takes what it answered and decides by that."""
import datetime
import json
import threading
from pathlib import Path

from . import boards, profile, shape

FILE = "last_reading.json"
SHAPE = 1   # goes up when the file changes its shape. An older one is then read again and not misunderstood
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
          "December")
RULED_OUT = {   # the ones that came closest are shown first
    "rule": "Taken away by a rule of yours", "breaker": "Ruled out by a deal breaker of yours", "work": "Most of the day is something else", "pay": "They don't post their pay", "kind": "A kind of job you said no to", "place": "Not where you want to work",
    "title": "Not one of your titles"}
NOBODY = ("Nobody has read these jobs. The desk only looked at the title, the place, the kind of job and the pay, so read a posting yourself before "
          "you decide.")
READERS = {"claude": "You picked Claude with an API key in Set up, and that can't read real jobs yet.",
           "local": "You picked a model on your own computer in Set up, and it can't read real jobs yet.",
           "code": "You picked Claude Code in Set up. It reads when you open this folder there and ask for your morning list.", "none": ""}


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


def _kept(got: dict) -> dict:
    """One employer's answer, without the texts."""
    jobs = []
    for job in got["jobs"]:
        seen = shape.skim(job)
        for part in seen.values():
            part["quote"] = part["quote"][:400]
        jobs.append({k: job[k] for k in ("id", "employer", "title", "posted", "url", "spots", "ranges")} | {"seen": seen, "mark": mark(job)})
    return {"name": got["name"], "jobs": jobs, "unread": got["unread"]}


def _mark_new(jobs: list[dict], old: dict | None, when: str) -> dict:
    """The jobs that were not there at the reading before, and when that was. What was new this morning stays new all day, so a
    second press does not make it look seen. An employer that is read for the first time has nothing marked, or it would be everything."""
    if not (old and old["when"]):
        return {"jobs": [job | {"new": False} for job in jobs], "before": ""}
    same_day = old["when"][:10] == when[:10]
    there = {job["id"]: same_day and job.get("new", False) for job in old["jobs"]}
    return {"jobs": [job | {"new": there.get(job["id"], True)} for job in jobs],
            "before": same_day and old.get("before") or old["when"]}


class Reading:
    """What every employer said last. One that does not answer now keeps what it said before."""

    def __init__(self, home: Path):
        self.file, self.lock, self.heard = Path(home) / FILE, threading.Lock(), {}   # `heard` is not written down yet
        self.rounds, self.counting = {}, threading.Lock()   # for every ask() that is going on: how many are done, out of how many

    def _written(self) -> dict:
        try:
            there = json.loads(self.file.read_bytes())
            return there["employers"] if there["shape"] == SHAPE else {}
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            return {}   # nothing is lost: the next press on the button reads it all again

    def _all(self) -> dict:
        return self._written() | self.heard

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
                    self.heard[board.address] = said | _mark_new(said["jobs"], old, when) | {"when": when, "problem": "", "wrong": False}
                    continue
                if said.wrong or not old:   # an employer the service does not know has no jobs, also none from before
                    old = {"name": boards.called(board, []), "jobs": [], "unread": 0, "when": ""}
                old |= _mark_new(old["jobs"], old, when)   # what it said another day is not new today
                self.heard[board.address] = old | {"problem": str(said), "wrong": said.wrong}
        return {address: str(said) for address, said in got.items() if isinstance(said, boards.NoAnswer) and said.wrong}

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
        following = [boards.find(address) for address in me["employers"]]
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

    def job(self, me: dict, key: str, read: dict | None = None) -> dict | None:
        """One job of the last reading, by the key it has on the page."""
        return next((v for v in self._verdicts(me, self._said(me)[1], read) if v["key"] == key), None)

    def sort(self, me: dict, known=None, agreed=None, read: dict | None = None) -> dict:
        """The last reading: what is on the list, what fits and did not get a place, and what is not here and why. `known` is the
        tracker.Known with the jobs the person decided on already, and `agreed` the rules.Agreed with the rules they agreed to. `read`
        has the postings somebody read and what they answered, by the key of the job."""
        following, said = self._said(me)
        today, verdicts = now().date(), self._verdicts(me, said, read)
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
        shown, over = shape.pick(me, here)
        answered = [one for one in said.values() if one["when"] and not one["problem"]]
        tally = {"jobs": sum(len(one["jobs"]) for one in answered), "answered": len(answered), "silent": len(said) - len(answered), "reached": len(shown)}
        return {"following": following, "said": said, "today": today, "verdicts": verdicts, "here": here, "elsewhere": elsewhere, "shown": shown,
                "over": over, "tally": tally, "known": known}

    def today(self, me: dict, saved: bool = True, known=None, agreed=None, jobs: dict | None = None) -> dict:
        """The page called Today, in words. The page itself only puts them in their place. `jobs` is what sort() made of it."""
        jobs = jobs or self.sort(me, known, agreed)
        following, said, today, verdicts, here, elsewhere, shown, over, known = (jobs[name] for name in (
            "following", "said", "today", "verdicts", "here", "elsewhere", "shown", "over", "known"))
        left, more = ([v for v in some if not v["went"]] for some in (shown, over))
        read = [one["when"] for one in said.values() if one["when"]]
        page = {"state": "", "notes": self._notes(following, said), "nobody": "", "empty": "", "lists": [], "over": None,
                "out": [], "employers": self.about(following), "done": "", "elsewhere": _elsewhere(elsewhere, known),
                "check": shape.summary(me).get("What you check yourself", [])}
        if read:
            page["state"] = (f"Read on {at(min(read))}. {many(len(verdicts), 'open job')} at {many(len(read), 'employer')}."
                             + _news([one["before"] for one in said.values() if one.get("before") and not one["problem"]], shown + over))
        page["empty"] = "" if shown else self._empty(me, saved, following, said, len(verdicts), any(v["list"] != "out" for v in elsewhere),
                                                     any(v["because"] == "rule" for v in here))
        if shown and not left:
            page["done"] = "You have been through today's list."
        if left or more:
            page["nobody"] = " ".join(filter(None, (NOBODY, READERS[me["reader"]["model"]])))
            if any(v["read"] for v in left):
                page["nobody"] = who_read(left)
        for which, name in (("main", "Your main list"), ("now", "Your For now list")) if shown else ():
            page["lists"].append({"name": name, "jobs": [job(v, today) for v in shown if v["list"] == which]})
        if over:
            page["over"] = {"name": f"{len(more):,} more {'fits' if len(more) == 1 else 'fit'}, over the "
                                    f"{me['reader']['jobs_per_day']:,} a day you asked for" if more else "You have been through the others too",
                            "jobs": [job(v, today) for v in over]}
        if me["work"]["titles"]:
            page["out"] = _ruled_out(here)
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
    def _empty(me: dict, saved: bool, following: list, said: dict, jobs: int, decided: bool, by_rule: bool) -> str:
        """Why there is nothing on the list."""
        if not saved:
            return "Nothing is saved in Set up yet. Fill it in first, and this list goes by your answers."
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


def who_read(shown: list[dict]) -> str:
    """Which jobs on the list were read, and by whom."""
    read = sum(v["read"] for v in shown)
    if read == len(shown):
        return f"Claude read {'the one job' if read == 1 else f'all {read:,} jobs'} on this list, and quotes the posting for what it says about {'it' if read == 1 else 'them'}."
    others = len(shown) - read
    return (f"Claude read {read:,} of the {many(len(shown), 'job')} on this list, and quotes the posting for what it says about {'it' if read == 1 else 'them'}. Nobody has read the "
            f"other{'' if others == 1 else f' {others:,}'}: there the desk only looked at the title, the place, the kind of job and the pay.")


def _news(before: list[str], jobs: list[dict]) -> str:
    """How many of the jobs that fit are new. Nothing is said when there was no reading before."""
    if not before:
        return ""
    count, then = sum(v["new"] for v in jobs), since(min(before))
    return f" Nothing that fits is new since {then}." if not count else (
        f" One that fits is new since {then}, and it comes first." if count == 1 else f" {count:,} that fit are new since {then}, and they come first.")


def _elsewhere(verdicts: list[dict], known) -> str:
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
    return f"Posted {on(day)}, {ago(day, now)}."


def job(v: dict, now: datetime.date) -> dict:
    """One job with everything the list says about it, or only where it went."""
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
        also.append({"words": f"{shape.stop(words)} {other['why']}" if other["list"] != v["list"] else words, "url": other["url"]})
    return {"key": v["key"], "title": v["title"], "url": v["url"], "employer": v["employer"], "posted": _posted(v, now),
            "new": f"New since {since(v['before'])}" if v["new"] and v["before"] else "",
            "why": f"Here because {v['why'][:1].lower()}{v['why'][1:]}." if v["list"] == "now" else "",
            "lines": [shape.stop(part) for part in (v["place"], v["kind"], v["pay"]) if part], "check": check,
            "also": also}


def what_was_read(v: dict) -> list[str]:
    """What the reader said about one job, with its quotes, and where the posting beat the listing. Empty when nobody read it."""
    silent = [name for name, words in v["facts"] if words == "not mentioned"]
    return [f"{name}: {shape.stop(words)}" for name, words in v["facts"] if words != "not mentioned"] + (
        [f"Not mentioned: {shape.join(name.lower() for name in silent)}."] if silent else []) + v["against"]


def _ruled_out(verdicts: list[dict]) -> list[dict]:
    """What did not make it, by reason. The same job with the same reason is said once."""
    found = {because: {} for because in RULED_OUT}
    for v in sorted((v for v in verdicts if v["list"] == "out"), key=lambda v: v["posted"], reverse=True):
        found[v["because"] if v["because"] in found else "breaker"].setdefault((v["employer"], v["title"], v["why"]), []).append(v)
    groups = []
    for because, jobs in found.items():
        count = sum(map(len, jobs.values()))
        rows = [{"title": title, "employer": employer, "url": same[0]["url"],
                 "why": ("" if why == shape.NOT_YOURS else shape.stop(why)) + (f" Posted {len(same)} times." if len(same) > 1 else "")}
                for (employer, title, why), same in jobs.items()]
        groups += [{"because": because, "name": f"{RULED_OUT[because]}: {count:,}", "jobs": rows}] if rows else []
    return groups
