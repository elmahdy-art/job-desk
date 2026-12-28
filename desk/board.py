"""The Job board: what the job sites sent when they were last asked, and the page that shows it.

    Looking(folder).ask(me)         asks the ticked sites side by side, and remembers what each one sent
    Looking(folder).how_far()       how far each of them is, while it asks
    Looking(folder).keep(me)        writes that down in last_look.json, beside the answers
    Looking(folder).found(me)       a verdict on every job that is still open, for day.Reading.sort()
    page(me, saved, jobs, looking)  the whole page in words: what fits, what is close by name, who is hiring, what was ruled out and why

The sites themselves are in sites.py. Like the last reading, this keeps of every job only what the list needs and not the text of the posting, and
makes the list again each time it is shown. So a change in Set up counts at once. When the sites would be asked something else now, the page says so.

Nothing is sorted here. The jobs go through the same checks, rules and tracker as those of Today."""
import datetime
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import boards, day, form, profile, shape, sites
from .day import many

FILE = "last_look.json"
SHAPE = 1          # goes up when the file changes its shape
WHOLE_AGAIN = 7    # days until the whole list of a site is read again, so that a job that was taken off it does not stay
LATE = 1           # day that such a list may stay longer when the desk looks once a week by itself, because that look can begin a little late
ROWS = 100         # jobs that are named in one group of what was ruled out
FIRST, NAMES = 5, 10   # jobs that fit, and employers, that are there before somebody asks for the rest
PRESS, ALL = "Look now", "Show everybody again"   # the names of two buttons
ASKING = "Asking the job sites, one question a second at each."
NO_KEY, OLD = "Needs a key", "Too old to show"   # what stands beside a site then


class Looking:
    """What every site sent last. One that does not answer now keeps what it sent before."""

    def __init__(self, home: Path):
        self.file, self.lock, self.heard = Path(home) / FILE, threading.Lock(), {}   # `heard` is not written down yet
        self.rounds, self.counting = {}, threading.Lock()   # for every ask() that is going on: how far each site is
        self.last_read = (None, {})   # the file as it was read last, because it can hold thousands of jobs

    # ------------------------------------------------------------ the file
    def _written(self) -> dict:
        try:
            now = self.file.stat()
            if self.last_read[0] != (now.st_mtime_ns, now.st_size):
                there = json.loads(profile.opened(self.file))
                self.last_read = (now.st_mtime_ns, now.st_size), there["sites"] if there["shape"] == SHAPE else {}
            return self.last_read[1]
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            return {}   # nothing is lost: the next look asks again

    def _all(self) -> dict:
        return day.newest(self._written(), self.heard)

    def _write(self, now: dict) -> None:
        words = json.dumps({"shape": SHAPE, "sites": now}, ensure_ascii=False, separators=(",", ":"))
        profile.put(words.encode("utf-8", "replace"), self.file)

    def keep(self, me: dict) -> str:
        """Writes down what the ticked sites sent and forgets the others. Gives a sentence when it can't."""
        with profile.alone(self.file.parent), self.lock:
            sent, there = self._all(), self._written()
            now = {site: sent[site] for site in sites.ticked(me) if site in sent}
            if now != there:
                try:
                    self._write(now)
                except OSError as problem:
                    why = (problem.strerror or "no reason given").lower()
                    return f"What the job sites sent can't be kept in {self.file.name} ({why}), so it is gone when you close the desk."
            for site in now:
                self.heard.pop(site, None)
        return ""

    def saw(self, me: dict) -> None:
        """Somebody pressed "Look now" with these ticks in front of them."""
        with profile.alone(self.file.parent), self.lock:
            there = self._written()
            now = {site: one | {"seen": True} if site in sites.ticked(me) else one for site, one in there.items()}
            if now != there:
                try:
                    self._write(now)
                except OSError:   # then the page asks once more before the desk looks by itself
                    pass

    def seen(self, me: dict) -> bool:
        """Did somebody press "Look now" with every one of these ticks? Then a look by itself may ask the same sites."""
        with self.lock:
            sent = self._all()
        return all(sent.get(site, {}).get("seen") for site in sites.ticked(me))

    # ------------------------------------------------------------ asking
    @staticmethod
    def _asked(site: str, who: sites.Search) -> str:
        """A few letters that stand for the questions, to see later if they would be other ones."""
        asked = [(one.address.partition("?")[2], one.names) for one in sites.questions(site, who)]
        return profile.mark(json.dumps(asked).encode("utf-8", "replace"))[:12]

    def ask(self, me: dict, whole: dict | None = None, have=None) -> None:
        """Asks every ticked site. `whole` gets the jobs whose title fits with the text of their posting, by their key, for somebody who is going to
        read some of them, and `have` says which texts are there already."""
        who, some, mine, when = sites.search(me), sites.ticked(me), object(), day.now()
        with self.lock:
            before = self._all()

        def one(site: str) -> sites.Look:
            old, known, wanted = before.get(site), frozenset(), frozenset()
            if old and not sites.SITES[site].searched and old["whole"] and old["asked"] == self._asked(site, who) and (
                    when - datetime.datetime.fromisoformat(old["whole"])).days < WHOLE_AGAIN:
                known = frozenset(job["id"] for job in old["jobs"])   # only what is new since then
                wanted = frozenset(v["id"] for v in self._verdicts(me, {site: old}) if v["list"] != "out" and not v["near"] and v["key"] not in have) if have is not None else wanted

            def then(job: dict) -> dict:
                if whole is not None and job["full"] and shape.title_problem(me, job["title"]) is None:
                    whole[f"{site} {job['id']}"] = job
                return day.kept(job)

            def step(done: int, out_of: int) -> None:
                with self.counting:
                    self.rounds[mine][site][:2] = done, out_of

            try:
                return sites.look(site, who, known, wanted, then, step)
            except Exception as problem:   # an answer nobody thought of stops only this site. The window the desk was started from says where
                boards.unthought(problem)
                return sites.Look([], 0, f"{sites.SITES[site].name} sent something the desk can't read", "", False, 0)
            finally:
                with self.counting:
                    self.rounds[mine][site][2] = True

        with self.counting:
            self.rounds[mine] = {site: [0, len(sites.questions(site, who)), False] for site in some}
        try:
            with ThreadPoolExecutor(len(sites.SITES)) as side_by_side:
                sent = dict(zip(some, side_by_side.map(one, some)))
            with self.lock:
                for site, look in sent.items():
                    self.heard[site] = self._told(site, look, before.get(site), when.isoformat(timespec="seconds")) | {"asked": self._asked(site, who)}
        finally:   # and not a moment earlier: a page that hears that the look is over comes for the jobs right away
            with self.counting:
                del self.rounds[mine]

    @staticmethod
    def _told(site: str, look: sites.Look, old: dict | None, when: str) -> dict:
        """What a site sent now, together with what it sent before. When it was asked for everything and got to the end, the old jobs are gone."""
        old = old or {"jobs": [], "when": "", "whole": "", "before": "", "unread": 0, "stopped": ""}
        if look.problem and not look.jobs:
            return old | day.mark_new(old["jobs"], old, when) | {"problem": look.problem, "after": 0, "refused": look.refused}
        now, jobs = datetime.datetime.fromisoformat(when), list(look.jobs)
        if sites.SITES[site].fresh:   # each job knows when it came, because one from the look before can stay beside the new ones
            jobs = [job | {"came": when} for job in jobs]
        if look.problem or not look.whole:
            there = {job["id"] for job in jobs}
            jobs += [job for job in old["jobs"] if job["id"] not in there]
        marked = day.mark_new([job for job in jobs if not sites.over(job["closes"], now)], old if old["when"] else None, when)
        since = marked["before"][:10]
        for job in marked["jobs"]:   # a site that is asked for one more title sends old jobs too, and those are not new
            job["new"] = job["new"] and (not job["posted"] or job["posted"] >= since)
        return marked | {"when": when, "seen": old.get("seen", False), "whole": "" if look.problem else when if look.whole else old["whole"], "problem": look.problem, "after": look.asked,
                         "stopped": look.stopped, "unread": look.unread, "refused": look.refused}

    def trouble(self, me: dict) -> tuple[list, list]:
        """The ticked sites that did not take the key, and the ones that did not answer, when they were asked last."""
        with self.lock:
            sent = {site: one for site, one in self._all().items() if site in sites.ticked(me) and one["problem"] and not one.get("after")}
        refused = [site for site, one in sent.items() if one.get("refused")]
        return refused, [site for site in sent if site not in refused]

    def busy(self) -> bool:
        with self.counting:
            return bool(self.rounds)

    def ever(self, since: datetime.datetime | None = None) -> bool:
        """Was any job site asked before, also one that is not ticked any more? With `since`: has one answered after that moment?"""
        with self.lock:
            return day.answered(self._all(), since)

    def how_far(self) -> str:
        """What the page says while it waits. Empty when nobody is asked."""
        with self.counting:
            now = {}
            for one in self.rounds.values():
                now |= one
        words = []
        for site, (done, out_of, over) in now.items():
            it = sites.SITES[site]
            about = "" if site == "teaching" and done else "about "   # the only one that says how many pages it has
            words.append(f"{it.name} is done." if over else f"{it.name}: {done:,} of {about}{max(out_of, done, 1):,}.")
        return " ".join(words)

    # ------------------------------------------------------------ sorting
    def _open(self, me: dict) -> dict:
        """What each ticked site sent last, without the jobs that are over by now. `old` counts the ones that came so long ago that the site does not want
        them shown any more."""
        with self.lock:
            sent = self._all()
        now, found = day.now(), {}
        late = LATE if shape.by_itself(me)["often"] == "once a week" else 0
        for site in sites.same_first(sites.ticked(me)):
            if site in sent:
                jobs = [job for job in sent[site]["jobs"] if not sites.over(job["closes"], now)]
                fresh = [job for job in jobs if not self._too_old(site, job.get("came") or sent[site]["when"], now, late)]
                found[site] = sent[site] | {"jobs": fresh, "old": len(jobs) - len(fresh)}
        return found

    @staticmethod
    def _too_old(site: str, when: str, now: datetime.datetime, late: int = 0) -> bool:
        most = sites.SITES[site].fresh
        return bool(most) and now - datetime.datetime.fromisoformat(when) > datetime.timedelta(days=most + late)

    @staticmethod
    def _verdict(me: dict, site: str, one: dict, job: dict, read: dict | None = None) -> dict:
        key = f"{site} {job['id']}"
        there = (read or {}).get(key)
        if there and there["mark"] == job["mark"]:   # read, and still the same posting
            v = shape.near(me, there["job"] | {"new": job.get("new", False)}, there["answers"]) | {"answers": there["answers"]}
        else:
            v = shape.near(me, job)
        # One site has many employers, so it is no board. Whoever needs the employer goes by its name.
        return v | {"board": "", "key": key, "before": one.get("before", "")}

    def _verdicts(self, me: dict, sent: dict, read: dict | None = None) -> list[dict]:
        return [self._verdict(me, site, one, job, read) for site, one in sent.items() for job in one["jobs"]]

    def found(self, me: dict, read: dict | None = None) -> day.Found | None:
        """Everything the ticked sites have open, for day.Reading.sort(). None for somebody who names the employers."""
        if shape.mind(me) == "yes":
            return None
        sent = self._open(me)
        read_ones, silent = [one for one in sent.values() if one["when"]], [one for one in sent.values() if one["problem"] and not one.get("after")]
        answered = [one for one in sent.values() if one not in silent]
        return day.Found(self._verdicts(me, sent, read), [one["when"] for one in read_ones],
                         [one["before"] for one in read_ones if one.get("before") and not one["problem"]], sum(len(one["jobs"]) for one in sent.values()),
                         {"sent": sum(len(one["jobs"]) for one in answered), "sites": len(answered), "silent_sites": len(silent)},
                         [{"id": site, "name": sites.SITES[site].name, "url": sites.page_of(site, me), "words": self._count(sent.get(site))} for site in sites.ticked(me)],
                         self.notes(me, sent))

    def job(self, me: dict, key: str, read: dict | None = None) -> dict | None:
        """One job by the key it has on the page."""
        site, _, name = key.partition(" ")
        one = self._open(me).get(site)
        return next((self._verdict(me, site, one, job, read) for job in one["jobs"] if job["id"] == name), None) if one else None

    def marks(self, me: dict) -> dict:
        """{the key of a job: which version of its posting this is}, see day.Reading.marks()."""
        return {f"{site} {job['id']}": job["mark"] for site, one in self._open(me).items() for job in one["jobs"]}

    # ------------------------------------------------------------ in words
    @staticmethod
    def _count(one: dict | None) -> str:
        if not one:
            return "Not asked yet"
        if one["old"] and not one["jobs"]:
            return OLD
        if one["problem"] and not one["jobs"]:
            return "No answer"
        old = " from before" if one["problem"] and not one.get("after") else ""
        return many(len(one["jobs"]), "job") + old if one["jobs"] else "No jobs now"

    def notes(self, me: dict, sent: dict) -> list[str]:
        """What went wrong, what is missing, and what is older than the answers."""
        notes, some, who, locked = [sites.note(me)], sites.ticked(me), sites.search(me), sites.without_key(me)
        if locked:
            one = len(locked) == 1
            notes.append(f"You ticked {sites.names_of(locked)}, and {'its key is' if one else 'their keys are'} not in .env any more, so nobody asks {'it' if one else 'them'}. "
                         f"Put {'the key' if one else 'the keys'} back there, or take the tick{'' if one else 's'} away on the Job board.")
        if gone := [site for site in me.get("search", {}).get("sites", []) if site not in (*some, *locked)]:
            one = len(gone) == 1
            notes.append(f"You ticked {sites.names_of(gone)}. {'It does' if one else 'They do'}n't suit your answers now, so nobody asks {'it' if one else 'them'}.")
        for site, one in sent.items():
            name, count = sites.SITES[site].name, len(one["jobs"])
            why = f"it{one['problem'].removeprefix(name)}" if one["problem"].startswith(name) else one["problem"]
            if one["old"]:
                alone = one["old"] == 1
                notes.append(f"{many(one['old'], 'job')} of {name} {'is' if alone else 'are'} not shown any more. The desk got {'it' if alone else 'them'} more than a week ago, "
                             f"and {name} wants its list to be fresh. The next look brings a new one.")
            if one["problem"] and one.get("refused"):
                notes.append(f"{name} did not take your key. See if what is in .env is the one from {name}, put the right one there and look again. " + (
                    f"Its {many(count, 'job')} here {'is' if count == 1 else 'are'} from {day.at(one['when'])}." if count else "None of its jobs are here."))
            elif one["problem"] and one.get("after"):
                notes.append(f"{name} broke off after {many(one['after'], 'question')}, because {why}. What came until then is here.")
            elif one["problem"]:
                notes.append(f"{name} did not answer, because {why}. " + (
                    f"Its {many(count, 'job')} here {'is' if count == 1 else 'are'} from {day.at(one['when'])}." if count else "None of its jobs are here."))
            notes += [one["stopped"]] if one["stopped"] else []
            if one["unread"]:
                notes.append(f"{many(one['unread'], 'job')} on {name} could not be read, so look there too: {sites.SITES[site].page}")
        changed = [site for site, one in sent.items() if one["when"] and one["asked"] != self._asked(site, who)]
        if changed:
            notes.append(f"What you look for has changed since the last look, so the next one asks {sites.names_of(changed)} with your new answers. Until then you see "
                         "what fits out of the jobs from before.")
        if sent and (new := [site for site in some if site not in sent]):
            notes.append(f"{sites.names_of(new)} {'is' if len(new) == 1 else 'are'} not asked yet.")
        return list(filter(None, notes))

    def beside(self, me: dict) -> list[dict]:
        """Every site that suits these answers, for the list with the ticks. One that wants a key can't be ticked before it is there, and says how to get one.
        When the key of a ticked one is gone, the tick can still be taken away."""
        some, locked, who, sent = sites.ticked(me), sites.without_key(me), sites.search(me), self._open(me)
        found = []
        for site in sites.offered(me):
            it, gets, ready = sites.SITES[site], sites.gets(site, who), sites.keys.there(site)
            found.append({"id": site, "name": it.name, "url": sites.page_of(site, me), "covers": it.covers, "gets": gets, "exact": sites.exact(site, who),
                          "about": " ".join(filter(None, (it.covers, gets, sites.elsewhere(site, me)))),
                          "on": site in some or site in locked, "can": ready or site in locked,
                          "words": NO_KEY if not ready else self._count(sent.get(site)) if site in some else "", "credit": it.credit,
                          "key": sites.how_to(site) if not ready or sent.get(site, {}).get("refused") else None})
        return found


# ---------------------------------------------------------------- the page called Job board
def _would_ask(me: dict, first: bool) -> str:
    """Exactly what the next look sends, and to whom."""
    some, who = sites.ticked(me), sites.search(me)
    said = [f"{PRESS} asks {sites.names_of(some)}."]
    for site in some:
        words = sites.exact(site, who)
        said.append(f"{sites.SITES[site].name} gets these words: {shape.join(words)}.{sites.with_them(site)}" if words and who.own else
                    sites.gets(site, who, sites.SITES[site].name))
        said += [sites.SITES[site].first] if first and sites.SITES[site].first else []
    return " ".join([*said, sites.stays_here(me)])


def _fits(fit: int, close: int) -> str:
    one = "One fits your titles" if fit == 1 else f"{fit:,} fit your titles" if fit else "None fits your titles"
    return f"{one} and {'one comes' if close == 1 else f'{close:,} come' if close else 'none comes'} close."


def _open(jobs: list[dict]) -> list[dict]:
    """The ones nobody has decided on. The others keep their place for the day, with a line that says where they went."""
    return [v for v in jobs if not v["went"]]


def _who_read(jobs: list[dict], lacks: list[str]) -> str:
    """Whether anybody has read these jobs. An AI only reads the ones on Today, and the quotes are there."""
    read = [v for v in jobs if v["read"]]
    if not read:
        return " ".join([day.NOBODY, *lacks]) if jobs else ""
    who = shape.join(dict.fromkeys(shape.first_up(day.NAMES[day.reader_of(v)[0]]) for v in read))
    return (f"{who} read {many(len(read), 'posting')} of these, and Today shows what {'it says' if len(read) == 1 else 'they say'}. Nobody has read the others, so read a posting yourself before you "
            "decide.")


def _count(jobs: list[dict]) -> str:
    return many(len(_open(jobs)), "job")


def _rest(count: int, first: int) -> str:
    """The words for the press that shows what is not there yet. Empty when everything is."""
    left = count - first
    return "" if left < 1 else "Show the other one" if left == 1 else f"Show the other {left:,}"


def _hiring(jobs: list[dict], everything: list[dict]) -> list[dict]:
    """The employers behind the jobs, the ones with the most jobs first. The keys and the counts are for showing only the jobs of one of them. A job that
    was decided on today counts for the order and not for the number, so nobody changes places while somebody goes through the list. `follow` says if the
    desk may ever go to this employer by itself: not when all it knows of them comes from Adzuna, see sites.may_follow()."""
    by, open_ones = {}, {shape.flat(v["employer"]) for v in everything if sites.may_follow(v)}
    for v in jobs:
        if v["employer"]:
            by.setdefault(shape.flat(v["employer"]), []).append(v)
    some, found = sorted(by.values(), key=lambda ones: (-len(ones), ones[0]["employer"].casefold())), []
    for ones in some:
        name, near = ones[0]["employer"], [v for v in ones if v["near"]]
        found.append({"name": name, "words": _count(ones), "jobs": [v["key"] for v in ones], "follow": shape.flat(name) in open_ones, "only": f"Only the jobs at {shape.stop(name)}",
                      "fits": _count([v for v in ones if not v["near"]]), "close": _count(near),
                      "names": {one: _count([v for v in near if v["near"] == one]) for one in dict.fromkeys(v["near"] for v in near)}})
    return found


def _job(v: dict, today: datetime.date) -> dict:
    """One job the way the board shows it: like on Today, with one short line for the days and the sites."""
    said = day.job(v, today, True)
    if v["went"]:
        return said
    return said | {"line": day.in_short(v, today), "follow": sites.may_follow(v), "why": f"For your For now list, because {v['why'][:1].lower()}{v['why'][1:]}." if v["list"] == "now" else ""}


def page(me: dict, saved: bool, jobs: dict, looking: Looking, added: list | tuple = (), asked: bool = False) -> dict:
    """The page in words. `jobs` is what day.Reading.sort() made of everything, and `added` has the close names that became titles here. `asked` says
    if the desk has asked anybody before, an employer or a site. `moment` says which of these it is: "off" when the person names the employers, "nobody"
    when no site is ticked, "before" when none of the ticked ones was asked yet, "asking", or "found"."""
    found, today, some = jobs["found"], jobs["today"], sites.ticked(me)
    seen = {"moment": "off", "state": "", "notes": [], "nobody": "", "empty": "", "ask": "", "sites": looking.beside(me), "left": sites.left_out(me),
            "where": f"Nothing goes to a site without a tick. {sites.stays(me)}",
            "fits": {"name": "Fits your titles", "words": "", "none": "Nothing right now.", "first": FIRST, "rest": "", "jobs": []},
            "close": {"name": "Close to your titles", "words": "", "names": [], "hint": "Other names for the same kind of work. These stay here and never go to Today, "
                                                                                       "unless you add the name to your titles.",
                      "added": [{"name": name, "words": f"{name} is one of your titles now, here and in Set up."} for name in added if name in me["work"]["titles"]]},
            "hiring": {"name": "Who is hiring", "hint": "The employers behind the jobs show up here after a look.", "first": NAMES, "rest": "", "all": ALL, "who": []},
            "out": [], "elsewhere": "", "sum": "", "numbers": {}}
    # What the page looks like while the desk asks. It has this beforehand, because it shows it the moment the button is pressed.
    seen["asking"] = {"moment": "asking", "state": ASKING, "notes": list(filter(None, [sites.note(me)])), "nobody": "", "hiring": seen["hiring"],
                      "empty": "Your list comes back in a moment." if found and found.read else "The first jobs show up here in a moment."}
    if not saved:
        return seen | {"empty": "Nothing is saved in Set up yet. Fill it in first, and the desk knows what to look for."}
    if not found:
        return seen | {"empty": "You name the employers yourself, so no job site is asked.", "sites": [], "left": [],
                       "nobody": f'If you want the desk to search your field, pick "{form.MINDS["no"][0]}" or "{form.MINDS["both"][0]}" at the top of Set up.'}
    seen["notes"] = found.notes
    if not some:
        return seen | {"moment": "nobody"} | ({"empty": f"{sites.none(me)}, so there is nobody to ask."} if seen["sites"] else
                                              {"empty": "None of the job sites suits your answers, so there is nobody to ask.", "nobody": " ".join(seen["left"])})
    if not me["work"]["titles"]:
        seen["notes"] = [*seen["notes"], "Add a job title in Set up. Without one, no job fits."]
    seen["ask"] = _would_ask(me, not found.read)
    if looking.busy():
        return seen | seen["asking"]
    if not found.read:
        return seen | {"moment": "before", "empty": "No job site answered, so there is nothing to show." if found.tally["silent_sites"] else
                       "No job site that you ticked was asked yet." if asked else "Nothing has left this computer yet."}

    here, elsewhere = ([v for v in some_jobs if day.on_a_site(v)] for some_jobs in (jobs["here"], jobs["elsewhere"]))
    fits, near = (shape.in_order([v for v in here if bool(v["near"]) == close]) for close in (False, True))
    open_fits, open_near = _open(fits), _open(near)
    names = {}
    for v in near:
        names.setdefault(v["near"], []).append(v)
    groups = []
    for name, ones in sorted(names.items(), key=lambda one: (-len(one[1]), one[0])):   # the ones that are decided too, so that no group changes places meanwhile
        groups.append({"name": name, "words": _count(ones), "add": f"Add {name}", "hint": "With this name in your titles, these jobs move up, and Today can show them too.",
                       "jobs": [_job(v, today) for v in ones]})
    out = [v for v in here if v["list"] == "out"]
    everything = [*here, *elsewhere]
    decided = len(elsewhere) + sum(1 + len(v["also"]) for v in (*fits, *near) if v["went"])
    again = sum(len(v["also"]) for v in (*open_fits, *open_near)) + sum(bool(v["site"]) + len(v["also_on"]) - 1 for v in everything)
    numbers = {"sent": found.sent, "fits": len(open_fits), "close": len(open_near), "out": len(out), "decided": decided, "again": again}
    parts = [f"{len(open_fits):,} {'fits' if len(open_fits) == 1 else 'fit'}", f"{len(open_near):,} {'comes' if len(open_near) == 1 else 'come'} close by name",
             f"{len(out):,} {'is' if len(out) == 1 else 'are'} ruled out"]
    parts += [f"you decided on {decided:,}"] if decided else []
    parts += [f"{again:,} {'is' if again == 1 else 'are'} a job that is here already, posted once more"] if again else []
    ruled = day.ruled_out(out)
    for group in ruled:
        more = len(group["jobs"]) - ROWS
        group |= {"jobs": group["jobs"][:ROWS], "more": f"And {more:,} more." if more > 0 else ""}
    lacks = day.what_they_lack([*open_fits, *open_near])
    return seen | {
        "moment": "found", "numbers": numbers,
        "state": f"Looked on {day.at(min(found.read))}. {many(len(found.read), 'job site')} sent {many(found.sent, 'job')}. {_fits(len(open_fits), len(open_near))}",
        "nobody": _who_read([*open_fits, *open_near], lacks),
        "empty": "" if found.sent else "The job sites have no open jobs for you now.",
        "fits": seen["fits"] | {"words": _count(fits), "rest": _rest(len(fits), FIRST), "jobs": [_job(v, today) for v in fits]},
        "close": seen["close"] | {"words": many(len(open_near), "job"), "names": groups},
        "hiring": seen["hiring"] | {"hint": "Press a name to see only its jobs." if open_fits or open_near else "Nobody has a job for you right now.",
                                    "who": (who := _hiring([*fits, *near], everything)), "rest": _rest(len(who), NAMES)},
        "out": ruled if me["work"]["titles"] else [], "elsewhere": day.left_out(elsewhere, jobs["known"]) if elsewhere else "",
        "sum": f"Of the {many(found.sent, 'job')} that came in, {shape.join(parts)}." if found.sent else ""}
