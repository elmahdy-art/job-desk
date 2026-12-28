"""The memory: plain text pages on this computer that the person can read, fix or delete.

    memory/about.md            who the person is and what they look for, out of their answers in Set up
    memory/rules.md            the rules they agreed to, see rules.py
    memory/employers/*.md      one page for each employer they dealt with
    memory/log.md              one line for each day the desk read the job pages
    reports/2027-01-24.md      the list of that day

    Memory(folder).view(me)            the page called Memory, in words
    Memory(folder).find("words", me)   "Ask your notes". It compares letters and uses no AI
    Memory(folder).day(me, ...)        what a reading leaves behind: a line in the log and a report

In Claude Code a reader is given the memory and the reports. So nothing here is made from the lowest pay, from a rule about pay or from
the answers about a degree, a licence or a work permit. Not even the order of a report is: it holds the list the way a reader may know it."""
import datetime
import re
from pathlib import Path
from typing import NamedTuple

from . import boards, day, pages, profile, rules, shape
from .tracker import NO, NOT_YET, STATES, Refused

ABOUT = ("It looks for", "It skips by title, before any AI", "Where", "Your main list", "Your For now list", "What you check yourself", "What it asks about every posting it reads",
         "Each morning you see")   # the lines of the panel in Set up that are about the person
PAGES = {"about": "About you", "rules": "Rules", "employers": "Employers", "log": "Log"}
MOST = 100      # hits shown for one question
WORDS = 12      # words of a question that count
FREE = "Free."
NOT_BY_PAY = "Nothing you said about pay is used for this page, so Today can have other jobs on the list or another order."
_DAY = r"\d\d? [A-Z][a-z]+ \d{4}"
_NUMBER = r"\d[\d,]*"
_WHO_READ = rf"(?:{'|'.join(shape.first_up(name) for name in dict.fromkeys(day.NAMES.values()))}) read {_NUMBER} postings?(?: inside your plan| for free)?\."
# A line of the log the way the desk writes it. One that somebody changed stays, and the next reading gets a line of its own.
_READ = rf"read {_NUMBER} postings? (?:at {_NUMBER} employers?(?: and {_NUMBER} on {_NUMBER} job sites?)?|on {_NUMBER} job sites?)"
_ASKED = rf"asked (?:{_NUMBER} employers?(?: and {_NUMBER} job sites?)?|{_NUMBER} job sites?), and none answered"
_LOGGED = re.compile(rf"- ({_DAY}): (?:{_READ}|{_ASKED})\. {_NUMBER} reached you\.(?: {_NUMBER} employers? did not answer\.)?(?: {_NUMBER} job sites? did not answer\.)? "
                     rf"(?:Free\.|{_WHO_READ}(?: {_WHO_READ})*)(?P<itself> It looked by itself at \d\d:\d\d\.)?")
_TAKEN = re.compile(r"(?i)(?:con|prn|aux|nul|com\d|lpt\d)")   # names Windows does not give to a file


class Page(NamedTuple):
    file: Path
    name: str
    lines: list[str]


def _line(line: str) -> str:
    return re.sub(r"^[-*]\s+", "", pages.shown(line))


def _why(problem: OSError) -> str:
    return (problem.strerror or "no reason given").lower()


class Memory:
    def __init__(self, home: Path):
        self.home, self.folder = Path(home), Path(home) / "memory"
        self.about_file, self.log_file = self.folder / "about.md", self.folder / "log.md"
        self.changes = pages.Changes()
        self.rules = rules.Rules(home, self.changes)
        self.lock = self.rules.lock

    # ------------------------------------------------------------ about you
    @staticmethod
    def about(me: dict, names: list[str]) -> list[str]:
        """What the desk knows about the person, without what is private. The same for everybody who only differs in that."""
        said = shape.summary(shape.without_private(me))
        found = {"Field": me["work"]["industry"]} | {name: said[name] for name in ABOUT if name in said}
        found |= {"Employers you follow": shape.join(names)} if names else {}
        return [f"# About {pages.kept(me['name']) or 'you'}", ""] + [
            pages.kept(f"{name}: {' '.join(words) if isinstance(words, list) else words}") for name, words in found.items()]

    def write_about(self, me: dict, names: list[str]) -> str:
        """After a save in Set up and after a reading. Gives a sentence when the page can't be written."""
        try:
            with self.lock:
                pages.write_again(self.about_file, self.about(me, names), day.now())
        except OSError as problem:
            return f"The page about you can't be written ({_why(problem)})."
        except profile.BadAnswer as problem:
            return str(problem)
        return ""

    # ------------------------------------------------------------ employers
    @property
    def employers(self) -> Path:
        return self.folder / "employers"

    def _employers(self) -> tuple[list[Page], list[str]]:
        """Every page there is, also one that somebody wrote or renamed by hand, and a sentence for each one that can't be read."""
        found, problems = [], []
        for file in sorted(self.employers.glob("*.md")):
            try:
                lines = pages.read(file)
            except profile.BadAnswer as problem:
                problems.append(f"{file.name} is not shown, and it stays as it is. {problem}")
                continue
            if lines is not None:
                head = next((line for line in lines if line.startswith("#")), "")
                found.append(Page(file, pages.heading(head) or file.stem, lines))
        return sorted(found, key=lambda page: page.name.casefold()), problems

    def _page_of(self, employer: str) -> Page:
        """The page of this employer, or the one it would get. Its name comes from a posting, so only letters, digits and a few
        signs of it get into the name of the file."""
        for page in self._employers()[0]:
            if page.name.casefold() == employer.casefold():
                return page
        stem = " ".join(re.sub(r"[^\w &'()+,-]|_", " ", employer).split())[:60].strip(" -") or "Employer"
        stem += " page" if _TAKEN.fullmatch(stem) else ""
        file, n = self.employers / f"{stem}.md", 2
        while file.exists():   # another employer whose name looks the same without its signs
            file, n = self.employers / f"{stem} {n}.md", n + 1
        return Page(file, employer, [f"# {pages.kept(employer)}", ""])

    def _put_in(self, employer: str, line: str):
        page = self._page_of(employer)
        pages.write(page.file, [*page.lines, line])
        return lambda: self._take_out(employer, line)

    def _take_out(self, employer: str, line: str):
        """Takes one line out again, and the whole page when that was all there was on it."""
        page = self._page_of(employer)
        if line not in page.lines:
            return None
        at = len(page.lines) - 1 - page.lines[::-1].index(line)
        left = page.lines[:at] + page.lines[at + 1:]
        if any(map(str.strip, left[1:])) or not left[0].startswith("#"):
            pages.write(page.file, left)
        else:
            page.file.unlink()
        return lambda: self._put_in(employer, line)

    def told(self, before: dict | None, now: dict | None) -> tuple:
        """What a change in the tracker adds to the page of that employer: a job went in, moved or was closed. Gives back how to take
        that back, and a sentence when the page can't be written. `before` and `now` are the row of the job. A job the person said no to is
        nothing to remember about an employer, and neither is what they typed on the card, because that can be private."""
        e, was, state = now or before, before and before["state"], now and now["state"]
        if not e["employer"] or NO in (was, state) or was == state:
            return None, ""
        title, today = pages.kept(e["title"] or "A job without a title"), day.on(day.now().date())

        def write():
            if not before:
                return self._put_in(e["employer"], f"- {today}: {title} went into your tracker as {state}.")
            if now:
                said = f"{title} is closed" if state == STATES[-1] else f"{title} moved to {state}"
                return self._put_in(e["employer"], f"- {today}: {said}.")
            went_in = [f"- {day.on(e['added'])}: {title} went into your tracker as {one}." for one in NOT_YET] if e["added"] else []
            about_it = [line for line in self._page_of(e["employer"]).lines if f": {title} " in line]
            if len(about_it) == 1 and about_it[0] in went_in:   # it went in by mistake, so there is nothing to remember
                return self._take_out(e["employer"], about_it[0])
            return self._put_in(e["employer"], f"- {today}: {title} is out of your tracker again.")

        def safely(act) -> tuple:   # the tracker is written already, so a page that can't be is only said
            try:
                with self.lock:
                    return act(), ""
            except OSError as problem:
                return None, f" The page of {e['employer']} in your memory can't be written ({_why(problem)})."
            except profile.BadAnswer as problem:
                return None, f" {problem}"

        back, trouble = safely(write)
        return back and (lambda: safely(back)), trouble

    def note(self, page: str, words: str) -> str:
        """A line of the person's own. `page` is the name of the file, and only one that is there counts."""
        with self.lock:
            there, words = next((one for one in self._employers()[0] if one.file.name == page), None), boards.line(words, pages.LONGEST - 100)
            if not there:
                raise Refused("Nothing is saved, because that page is not there any more.")
            if not words:
                raise Refused("Nothing is saved, because the line is empty.")
            line = f"- {day.on(day.now().date())}, your note: {pages.kept(words)}"
            try:
                return self.changes.make(there.file, [*there.lines, line], f"Added to the page of {there.name}: {words}")
            except OSError as problem:
                raise Refused(f"Nothing is saved, because {there.file.name} can't be written ({_why(problem)}).") from None

    def note_about(self, words: str) -> str:
        """A line of the person's own on the page about them. It goes under the desk's own lines, where the desk leaves it alone."""
        with self.lock:
            lines, words = pages.read(self.about_file), boards.line(words, pages.LONGEST - 100)
            if lines is None:
                raise Refused("Nothing is saved, because there is no page about you yet. Save something in Set up first.")
            if not words:
                raise Refused("Nothing is saved, because the line is empty.")
            try:
                return self.changes.make(self.about_file, [*lines, f"- {day.on(day.now().date())}, your note: {pages.kept(words)}"],
                                         f"Added to the page about you: {words}")
            except OSError as problem:
                raise Refused(f"Nothing is saved, because {self.about_file.name} can't be written ({_why(problem)}).") from None

    def names(self) -> dict:
        """{the name of an employer: the name of the file with its page}."""
        return {page.name: page.file.name for page in self._employers()[0]}

    def undo(self) -> str:
        with self.lock:
            try:
                said = self.changes.undo()
            except OSError as problem:
                raise Refused(f"Nothing is saved, because the file can't be written ({_why(problem)}).") from None
        if not said:
            raise Refused("Nothing is saved, because there is no change to take back any more.")
        return f"Taken back: {said}"

    # ------------------------------------------------------------ what a reading leaves behind
    def day(self, me: dict, sorted_jobs: dict, page: dict, read: dict | None = None, itself: str | None = "") -> list[str]:
        """A line in the log and the report of the day, and the page about you when it is older than the answers. Gives a
        sentence for each one that can't be written. `sorted_jobs` and `page` are the list the way a reader may know it, and `read` says
        how many postings each AI has read today, see Handed.who_read(). `itself` is the time at which the desk looked by itself, empty when somebody pressed a button, and None when nobody
        was asked now. Then the line keeps what it said about that."""
        now, trouble = day.now(), [self.write_about(me, [one["name"] for one in page["employers"]])]
        for what, write in (("log", lambda: self._log(sorted_jobs["tally"], now, read or {}, itself)), ("report", lambda: self._report(report(sorted_jobs, page), now))):
            try:
                with self.lock:
                    write()
            except OSError as problem:
                trouble.append(f"The {what} of today can't be written ({_why(problem)}).")
            except profile.BadAnswer as problem:
                trouble.append(str(problem))
        return [one for one in trouble if one]

    def _log(self, tally: dict, now: datetime.datetime, read: dict | None = None, itself: str | None = "") -> None:
        many, today = day.many, day.on(now.date())
        sent, there, mute = (tally.get(name, 0) for name in ("sent", "sites", "silent_sites"))   # only for somebody whose field is searched
        silent = [(count, what) for count, what in ((tally["silent"], "employer"), (mute, "job site")) if count]
        if tally["answered"] or there:
            own = f"{many(tally['jobs'], 'posting')} at {many(tally['answered'], 'employer')}" if tally["answered"] else ""
            found = f"{f'{sent:,}' if own else many(sent, 'posting')} on {many(there, 'job site')}" if there else ""
            said = f"read {' and '.join(filter(None, (own, found)))}"
            silent = "".join(f" {many(*one)} did not answer." for one in silent)
        else:
            said, silent = f"asked {' and '.join(many(*one) for one in silent)}, and none answered", ""
        paid = {"chat": " inside your plan", "code": " inside your plan", "codex": " inside your plan", "local": " for free"}
        cost = " ".join(f"{shape.first_up(day.NAMES[who])} read {many(count, 'posting')}{paid.get(who, '')}." for who, count in (read or {}).items()) or FREE
        line = f"- {today}: {said}. {tally['reached']:,} reached you.{silent} {cost}"
        lines = pages.read(self.log_file) or ["# Log", ""]
        same_day = [n for n, one in enumerate(lines) if (m := _LOGGED.fullmatch(one)) and m[1] == today]
        if itself is None and same_day:
            line += _LOGGED.fullmatch(lines[same_day[-1]])["itself"] or ""
        elif itself:
            line += f" It looked by itself at {itself}."
        if same_day:
            lines[same_day[-1]] = line
        else:
            lines.append(line)
        pages.write(self.log_file, lines)

    @property
    def reports(self) -> Path:
        return self.home / "reports"

    def _report(self, lines: list[str], now: datetime.datetime) -> None:
        """One page for each day. When somebody wrote in it, the next reading of that day gets a page beside it."""
        for name in (f"{now:%Y-%m-%d}", f"{now:%Y-%m-%d at %H.%M}", f"{now:%Y-%m-%d at %H.%M.%S}"):
            if pages.write_again(self.reports / f"{name}.md", lines, now):
                return

    # ------------------------------------------------------------ the page called Memory
    def view(self, me: dict, saved: bool, names: list[str], named, for_a_reader: bool = False) -> dict:
        """Everything on the page, in words. The page itself only puts them in their place. `named` tells how a file is called there.
        For a reader the rules about pay are not in it."""
        about, own, employers, log = self._see_about(me, saved, names), self._see_rules(me, for_a_reader), self._see_employers(), self._see_log()
        about["file"], log["file"] = named(self.about_file), named(self.log_file)
        own["file"] = shape.join(named(file) for private, file in self.rules.files.items() if not private or (file.exists() and not for_a_reader))
        employers["file"] = named(self.employers)
        log["hint"] += f" The whole list of each day is in {named(self.reports)}."
        count = {"about": "", "rules": len(own["follows"]) + len(own["kept"]), "employers": len(employers["list"]), "log": len(log["lines"])}
        return {"pages": [[page, name, count[page]] for page, name in PAGES.items()], "about": about, "rules": own, "employers": employers,
                "log": log, "mark": own.pop("mark"), "undo": self.changes.last()}

    def _see_about(self, me: dict, saved: bool, names: list[str]) -> dict:
        seen = {"title": PAGES["about"], "notes": [], "lines": [], "yours": [], "empty": "",
                "hint": "This comes from your answers in Set up. Your lowest pay and what you answered about a degree, a licence or a work permit "
                        "are never written here, and in no report either."}
        try:
            lines = pages.read(self.about_file)
        except profile.BadAnswer as problem:
            return seen | {"notes": [str(problem)]}
        if lines is None and not saved:
            return seen | {"empty": "Nothing is saved in Set up yet. Fill it in first, and this page goes by your answers."}
        if lines is None:
            lines = self.about(me, names)
            seen["notes"].append("There is no file for this page now. The next save in Set up or the next reading writes it.")
        elif not pages.is_the_desks(lines):
            seen["notes"].append("You changed this page, so the desk leaves it as it is, also when your answers change. To start it over, delete "
                                 "the file, and the next save in Set up or the next reading writes it.")
        above, below = pages.own_and_yours(lines)
        if above and above[0].startswith("#"):
            seen["title"] = pages.heading(above.pop(0)) or seen["title"]
        return seen | {"lines": [_line(line) for line in above], "yours": [_line(line) for line in below]}

    def _see_rules(self, me: dict, for_a_reader: bool = False) -> dict:
        seen = {"title": "Rules it follows", "notes": [], "follows": [], "kept": [], "mark": "", "empty": "",
                "hint": "Each one says where it came from. Untick a rule to pause it, and it stops counting at once."}
        seen["follows"] = [{"n": -1, "words": words, "on": True, "state": came, "came": "", "fixed": True} for words, came in rules.BUILT_IN]
        try:
            seen["mark"], there = "" if for_a_reader else self.rules.mark, self.rules.all(me, not for_a_reader)
        except profile.BadAnswer as problem:
            return seen | {"notes": [f"{problem} None of your own rules counts until that is fixed."]}
        if not for_a_reader:
            seen["distance"] = rules.distance_summary(me, there)
        for n, rule in enumerate(there):
            if for_a_reader and rules.about_pay(rule.words, rule.meaning):
                seen["notes"].append(f"Rule {n + 1} is about pay, so its words are left out here. It is in {self.rules.files[False].name}, and the person should move "
                                     f"it to {self.rules.files[True].name}.")
                continue
            state = rules.state(rule)
            if not for_a_reader and rule.meaning.says == rules.NAMES_MONEY:
                state = "Private and inactive. This wording may refer to pay, so it stays on your computer and is never sent to a reader."
                if re.search(r"\bvisas?\b", rule.words, re.I):
                    state += " For visa sponsorship, use the work permit question in Set up. Check who covers the fee yourself."
            seen["follows" if rule.meaning.takes else "kept"].append({
                "n": n, "words": rule.words, "on": rule.on, "state": state, "fixed": False,
                "came": rule.came or "You wrote it in the file yourself."})
            if not rule.private and rules.about_pay(rule.words, rule.meaning):
                seen["notes"].append(f"This rule is about pay and is in {self.rules.files[False].name}, which Claude may read in Claude Code. "
                                     f"Move it to {self.rules.files[True].name}: {rule.words}")
        if not there:
            seen["empty"] = f'You have no rules of your own yet. Press "{NO}" on a job on Today and say what was wrong with it, and the desk suggests one.'
        return seen

    def _see_employers(self) -> dict:
        there, problems = self._employers()
        return {"title": PAGES["employers"], "notes": problems,
                "hint": "The desk adds a line when a job of theirs goes into your tracker, moves or is closed, and you can add your own. In a chat, "
                        "Claude and Codex may read these pages, so leave out what is private.",
                "list": [{"page": page.file.name, "name": page.name,
                          "lines": [_line(line) for line in page.lines if line.strip() and not line.startswith("#")]} for page in there],
                "empty": "" if there else "One page for each employer appears here once you deal with them."}

    def _see_log(self) -> dict:
        seen = {"title": PAGES["log"], "notes": [], "lines": [], "empty": "",
                "hint": "One line for each day the desk reads the job pages. When it reads twice on one day, the line is about the last time. Jobs "
                        "that only a rule about pay took away are counted too, because this page never says anything about your pay."}
        try:
            lines = pages.read(self.log_file) or []
        except profile.BadAnswer as problem:
            return seen | {"notes": [str(problem)]}
        seen["lines"] = [_line(line) for line in reversed(lines) if line.strip() and not line.startswith("#")]
        return seen | {"empty": "" if seen["lines"] else "Nothing is here yet. The first line comes when the desk reads the job pages."}

    # ------------------------------------------------------------ ask your notes
    def find(self, asked: str, me: dict, saved: bool, names: list[str], jobs: list[dict], for_a_reader: bool = False) -> dict:
        """Every line that has all of these words. `jobs` are the rows of the tracker. A hit comes in pieces, and every second one is
        a word that was asked for, so the page needs no rule of its own to mark it. For a reader the rules about pay are left out."""
        words = list(dict.fromkeys(boards.line(asked).split()))[:WORDS]
        if len("".join(words)) < 2:
            return {"said": "", "hits": []}
        about, own, employers, log = self._see_about(me, saved, names), self._see_rules(me, for_a_reader), self._see_employers(), self._see_log()
        notes = [(PAGES["about"], line) for line in [*about["lines"], *about["yours"]]]
        notes += [(PAGES["rules"], f"{rule['words']} {rule['came'] or rule['state']}") for rule in own["follows"] + own["kept"]]
        notes += [(PAGES["employers"], f"{one['name']}: {line}") for one in employers["list"] for line in one["lines"]]
        notes += [(PAGES["log"], line) for line in log["lines"]]
        notes += [("Tracker", f"{e['title'] or 'A job without a title'}{' at ' if e['employer'] else ''}{e['employer']}: " + " ".join(
            shape.stop(part) for part in (e["state"], e["next"], e["where"], e["why"]) if part)) for e in jobs]
        any_of = re.compile("(" + "|".join(re.escape(word) for word in sorted(words, key=len, reverse=True)) + ")", re.I)
        found = [(where, line) for where, line in notes if all(re.search(re.escape(word), line, re.I) for word in words)]
        said = (f"Found in {day.many(len(found), 'place')}." if found else "Nothing in your notes about that yet.") + (
            f" Here are the first {MOST}." if len(found) > MOST else "")
        return {"said": said, "hits": [{"where": where, "pieces": any_of.split(line)} for where, line in found[:MOST]]}


# ---------------------------------------------------------------- the report of a day
def report(sorted_jobs: dict, page: dict) -> list[str]:
    """The list of the day the way a reader may know it (Folder.for_a_reader), with links and notes, what Claude read in the postings, and how
    many jobs were ruled out for each reason. It leaves out the texts of the postings and the rules themselves."""
    today, lines = sorted_jobs["today"], [f"# Jobs on {day.on(sorted_jobs['today'])}", "", page["state"], page["nobody"], NOT_BY_PAY, *page["notes"], page["empty"]]
    shown = sorted(sorted_jobs["shown"], key=lambda v: v["posted"], reverse=True)
    shown.sort(key=lambda v: (v["last"], not v["new"], v["unsure"]))
    for which, name in (("main", "On your list"), ("now", "For now, because of the kind of job")):
        some = [v for v in shown if v["list"] == which]
        lines += ["", f"## {name}: {len(some)}", ""] if some else []
        for n, v in enumerate(some, 1):
            lines += _in_report(n, v, day.job(v | {"went": None}, today))
    if sorted_jobs["over"]:
        lines += ["", f"## Also fits, and did not get a place: {len(sorted_jobs['over']):,}", ""]
        lines += [f"{n}. {v['title']}, {v['employer']}.{day.credit(v)} {v['url']}".rstrip() for n, v in enumerate(sorted(
            sorted_jobs["over"], key=lambda v: v["posted"], reverse=True), 1)]
    lines += ["", "## Ruled out, and why", "", *(f"- {group['name']}" for group in page["out"])] if page["out"] else []
    return [" " * (len(line) - len(line.lstrip())) + pages.kept(line) for n, line in enumerate(lines) if line or (n and lines[n - 1])]


def _in_report(n: int, v: dict, said: dict) -> list[str]:
    went = v["went"] and ("You said no to it." if v["row"]["state"] == NO else f"It is in your tracker as {v['row']['state']}.")
    return [f"{n}. {v['title']}, {v['employer']}", *(f"   {words}" for words in (
        " ".join(said["lines"]), " ".join(filter(None, (said["posted"], said["new"] and f"{said['new']}.", went))), day.where_from(said), said["why"],
        *day.what_was_read(v), *(f"Check: {one}" for one in said["check"]), v["url"],
        *(f"Also: {other['words']}{''.join(f' (on {one['words']})' for one in other.get('names', ()))} {other['url']}".rstrip() for other in said["also"])) if words)]
