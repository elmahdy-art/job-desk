"""The tracker: where every job stands, what is due, and the proof behind "applied". It is one plain file, tracker.csv,
with a row for each job, and it opens in any spreadsheet.

    Tracker(folder).view()                       the page called Tracker, in words
    Tracker(folder).known()                      which jobs the person decided on, for Today
    Tracker(folder).add(job, "apply", mark)      a press on Today
    Tracker(folder).change(row, mark, ...)       a move, or something new that is due
    Tracker(folder).off(row, mark)               a job goes back to Today
    Tracker(folder).undo(mark)                   takes the last change back

A person may change the file by hand. A column the desk doesn't know stays, and so does a row it can't read, with a
sentence that says why. `mark` tells which version of the file the page showed. When the file is another one by now,
nothing is written.

The only proof the desk has is the person's own word. It reads nobody's mail, so it never says that there is a receipt."""
import csv
import datetime
import io
import re
from pathlib import Path
from urllib.parse import urlsplit

from . import boards, day, profile, shape, sites

FILE = "tracker.csv"
COLUMNS = {"employer": "Employer", "title": "Title", "state": "State", "next": "What is due", "due": "Due", "proof": "Proof",
           "said": "Proof day", "where": "Where the proof is", "why": "Why closed", "pay": "Pay", "place": "Place", "kind": "Kind",
           "link": "Link", "added": "Added"}
NEEDED = ("employer", "title", "state")
STATES = ("Found", "Applying", "Applied", "Interview", "Offer", "Closed")
NO = "Not for me"                       # it is kept so that the job stays away from Today. It is none of the six
NOT_YET = ("Found", "Applying")         # an unfinished form is not an application, so these two never show a proof
DECIDED = {"apply": "Applying", "later": "Found", "no": NO}
DUE = {"Found": ("Decide", 3), "Applying": ("Send the application", 1), "Applied": ("Ask for news", 10)}   # and in how many days
YOUR_WORD, YOU_CLOSED, NO_PAY, NO_KIND = "Your word", "You closed it", "Not posted", "Not said"


class Refused(Exception):
    """Nothing was written, and the words say why."""


# ---------------------------------------------------------------- words in a spreadsheet
# A cell that begins with one of these can be run as a formula. It gets an apostrophe in front, which keeps it words. Some
# spreadsheets also start a new cell at a comma or a semicolon inside the words, so the same goes for what comes after one.
_RUNS = "(?=[=+\\-@\uff1d\uff0b\uff0d\uff20\t\r\n])"
_BARE = re.compile(r"(\A|[,;\t\r\n])([ \"]*)('*)" + _RUNS)
_GUARDED = re.compile(r"(\A|[,;\t\r\n])([ \"]*)'('*)" + _RUNS)


def guarded(words: str) -> str:
    return _BARE.sub(r"\1\2'\3", words)


def unguarded(cell: str) -> str:
    """The words as they were before guarded()."""
    return _GUARDED.sub(r"\1\2\3", cell)


# ---------------------------------------------------------------- days, the way people and spreadsheets write them
def _month(name: str) -> int:
    return next((n for n, month in enumerate(day.MONTHS, 1) if len(name) > 2 and month.lower().startswith(name.lower())), 0)


def day_of(words: str) -> datetime.date | None:
    """The day in a cell. A spreadsheet writes it its own way when it saves the file, so more than one way is understood."""
    words = re.sub(r"[ T]\d\d?:\d\d(:\d\d)?$", "", words.strip())
    if not words:
        return None
    try:
        if m := re.fullmatch(r"(\d{4})[-/.](\d\d?)[-/.](\d\d?)", words):
            return datetime.date(*map(int, m.groups()))
        if m := re.fullmatch(r"(\d\d?)[ ./-]*([A-Za-z]+)[ .,/-]*(\d{4}|\d\d)", words):
            date, month, year = int(m[1]), _month(m[2]), int(m[3])
        elif m := re.fullmatch(r"([A-Za-z]+)[ .-]*(\d\d?)[ .,/-]+(\d{4}|\d\d)", words):
            month, date, year = _month(m[1]), int(m[2]), int(m[3])
        elif m := re.fullmatch(r"(\d\d?)[./-](\d\d?)[./-](\d{4}|\d\d)", words):
            date, month, year = map(int, m.groups())
            if date <= 12 and month <= 12 and date != month:
                raise profile.BadAnswer(f"I can't tell which number in {profile.said(words)} is the month, so write the month as a word.")
            date, month = (month, date) if month > 12 else (date, month)
        else:
            raise ValueError
        return datetime.date(year + 2000 * (year < 100), month, date)
    except ValueError as problem:
        if isinstance(problem, profile.BadAnswer):
            raise
        raise profile.BadAnswer(f"I can't read the day {profile.said(words)}, so write it like {day.on(day.now().date())}.") from None


def by(when: datetime.date, today: datetime.date) -> str:
    """The day something is due, in words."""
    days = (when - today).days
    near = {-1: "yesterday", 0: "today", 1: "tomorrow"}.get(days) or (f"in {days:,} days" if days > 0 else f"{-days:,} days late")
    return f"{near}, {day.on(when)}"


def _apart(words: str) -> str:
    """Words that run from right to left keep their own order inside an English sentence."""
    return f"\u2068{words}\u2069" if re.search("[\u0590-\u08ff\ufb1d-\ufefc]", words) else words


# ---------------------------------------------------------------- the file
class Table:
    """The file as it is: its own columns in its own order, and every row, also one the desk can't read."""

    def __init__(self, saved: bytes | None):
        self.names, self.rows, self.first, self.sep = list(COLUMNS.values()), [], 2, ","
        self.saved, self.mark = saved, profile.mark(saved)
        if saved is not None:
            self._read(saved)
        self.at = {}
        for n, name in enumerate(self.names):
            self.at.setdefault(profile.plain(name), n)
        missing = [COLUMNS[key] for key in NEEDED if profile.plain(COLUMNS[key]) not in self.at]
        if missing:
            raise profile.BadAnswer(f"The first line of {FILE} has to hold the names of the columns, and I can't find "
                                    f"{shape.join(missing)} there.")

    def _read(self, saved: bytes) -> None:
        try:
            words = saved.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise profile.BadAnswer(f"I can't read {FILE} because it is not saved as plain UTF-8 text. In a spreadsheet, save it as "
                                    "CSV UTF-8.") from None
        self.sep = max(",;\t", key=words.lstrip().partition("\n")[0].count)   # in many countries a spreadsheet writes semicolons
        reader, rows, line = csv.reader(io.StringIO(words, newline=""), delimiter=self.sep, strict=True), [], 1
        try:
            for row in reader:
                rows.append(row)
                line = reader.line_num + 1
        except csv.Error:
            raise profile.BadAnswer(f"I can't read {FILE} because something is off in the row that starts on line {line}, often a quote "
                                    "mark that is not closed.") from None
        head = next((n for n, row in enumerate(rows) if any(map(str.strip, row))), None)
        if head is None:
            raise profile.BadAnswer(f"{FILE} is empty, also without the names of the columns. Move it away, and the desk starts a new one.")
        self.names, self.rows, self.first = rows[head], rows[head + 1:], head + 2

    def get(self, n: int, key: str) -> str:
        at, row = self.at.get(profile.plain(COLUMNS[key])), self.rows[n]
        return unguarded(row[at]) if at is not None and at < len(row) else ""

    def put(self, n: int, **cells) -> None:
        for key, words in cells.items():
            name, row = COLUMNS[key], self.rows[n]
            if profile.plain(name) not in self.at:   # a person took this column out, or never had it
                if any(len(one) > len(self.names) for one in self.rows):
                    raise Refused(f"Nothing is saved, because {FILE} needs the column {name}, and a row there has more cells than the first "
                                  "line has names. Fix that row first.")
                self.at[profile.plain(name)] = len(self.names)
                self.names.append(name)
            at = self.at[profile.plain(name)]
            row += [""] * (at + 1 - len(row))
            row[at] = guarded(words)

    def written(self) -> bytes:
        """The mark at the start tells a spreadsheet that the letters can come from any alphabet."""
        words = io.StringIO(newline="")
        csv.writer(words, delimiter=self.sep, lineterminator="\r\n").writerows([self.names, *self.rows])
        return words.getvalue().encode("utf-8-sig", "replace")

    def entry(self, n: int) -> dict | None:
        """One row in words. None when nothing is in it, and BadAnswer when it can't be read."""
        row = self.rows[n]
        if not any(map(str.strip, row)):
            return None
        if any(map(str.strip, row[len(self.names):])):
            raise profile.BadAnswer("It has more cells than the first line has names, often because of a comma that needs quote marks "
                                    "around its words.")
        e = {key: boards.line(self.get(n, key)) for key in COLUMNS} | {"row": n, "notes": []}
        if not e["employer"] and not e["title"]:
            raise profile.BadAnswer("It names no employer and no job.")
        e["state"] = profile.one_of(e["state"], (*STATES, NO), "Found", "state")
        e["job"] = " at ".join(_apart(words) for words in (e["title"], e["employer"]) if words)
        for key in ("due", "said", "added"):
            try:
                e[key] = day_of(e[key])
            except profile.BadAnswer as problem:
                e["notes"].append(f"{COLUMNS[key]}: {problem}")
                e[key] = None
        if e["link"] and not boards.link(e["link"]):
            e["notes"].append("Its address does not start with https, so there is no link.")
        if e["state"] in NOT_YET and (e["proof"] or e["said"] or e["where"]):
            e["notes"].append(f"The file has a proof for it, and it is not {STATES[2]} yet. Move it when you have sent it.")
        return e

    def entries(self) -> tuple[list[dict], list[str]]:
        """Every row the desk can read, and a sentence for every other one."""
        found, problems = [], []
        for n in range(len(self.rows)):
            try:
                found += filter(None, [self.entry(n)])
            except profile.BadAnswer as problem:
                problems.append(f"Row {n + self.first} of {FILE} is not shown, and it stays in the file as it is. {problem}")
        return found, problems


# ---------------------------------------------------------------- which jobs are in it
def _whose(employer: str, link: str) -> set:
    """An employer by its name, and by its job page when the link names one, because the way the name is written can change."""
    try:
        return {employer.casefold(), boards.find(link).id}
    except boards.BadAddress:
        return {employer.casefold()}


def _same_kind(e: dict, v: dict) -> bool:
    """Is the row of a job about the same kind of job as this one? A row somebody wrote by hand may not say what kind it is, and then any kind will do. A
    job site can have a word of its own there, like Permanent. That says nothing against Full time on another page, but on the same site it does say
    something against Temporary."""
    if profile.plain(e["kind"]) in ("", profile.plain(v["kind"] or NO_KIND)):
        return True
    own_word = any(words and words != NO_KIND and not shape.kinds_of(words) for words in (e["kind"], v["kind"]))
    return own_word and urlsplit(e["link"]).hostname != urlsplit(v["url"]).hostname


class Known:
    """The jobs the person decided on. A job that is posted again for another town is the same job, by the same rule that gives it
    one place on the list."""

    def __init__(self, table: Table):
        self.mark, self.links, self.jobs = table.mark, {}, {}
        for e in table.entries()[0]:
            if e["link"]:
                self.links.setdefault(sites.lasting(e["link"]), e)
            for who in _whose(e["employer"], e["link"]):
                self.jobs.setdefault((who, shape.title_key(e["title"])), []).append(e)

    def find(self, v: dict) -> dict | None:
        """The row of this job. A job site has many employers, so there only the name says whose job it is, and a job without that name is nobody's."""
        for link in map(sites.lasting, (v["url"], *(one["url"] for one in v.get("also_on", ())))):   # it may have come from another place on the day it was decided on
            if link in self.links:
                return self.links[link]
        rows = [e for who in (v["employer"].casefold(), v["board"]) if who for e in self.jobs.get((who, shape.title_key(v["title"])), [])]
        return next((e for e in rows if _same_kind(e, v)), None)

    def among(self, verdicts: list[dict]) -> dict:
        """{the key of a job: its row}, for every one of these that the person decided on."""
        rows = {v["key"]: e for v in verdicts if (e := self.find(v))}
        same = {shape.one_job(v): rows[v["key"]] for v in verdicts if v["key"] in rows}
        return {v["key"]: same[shape.one_job(v)] for v in verdicts if shape.one_job(v) in same}

    @staticmethod
    def said_no(e: dict) -> bool:
        return e["state"] == NO

    @staticmethod
    def went(e: dict, today: datetime.date) -> dict:
        """Where a job went that was on Today, and whether one press can bring it back."""
        words = f"You said no to {e['job']}, so it stays away." if e["state"] == NO else (
            f"{e['job']} is in your tracker as {e['state']}." + _due_words(e, today))
        return {"gone": words, "back": e["state"] in (*NOT_YET, NO), "ask": e["state"] == NO}


def _due_words(e: dict, today: datetime.date) -> str:
    if not e["next"] and not e["due"]:
        return ""
    return f" {_apart(e['next']) or 'Look at it again'}{': ' + by(e['due'], today) if e['due'] else ''}."


def _proof(e: dict) -> str:
    """The proof in words. Who said so and when, and where it is when the person wrote that down."""
    if e["state"] in NOT_YET:
        return ""
    where = f": {_apart(e['where'])}" if e["where"] else ""
    on = f" on {day.on(e['said'])}" if e["said"] else ""
    if profile.plain(e["proof"]) == profile.plain(YOUR_WORD):
        return shape.stop(f"{shape.first_up(on.strip())} you said that you applied{where}" if on else f"You said that you applied{where}")
    if e["proof"]:
        return shape.stop(f"{e['proof']}{on}{where}")
    return shape.stop(f"You wrote {e['state']} in the file yourself{on}{where}") if e["state"] == STATES[2] else shape.stop(e["where"]) if where else ""


class Tracker:
    """The file in one person's folder, and everything that may happen to it."""

    def __init__(self, home: Path, told=lambda before, now: (None, "")):
        """`told` hears of every change, with the row of the job before and after it. It gives back how to take back what it made of
        that, and a sentence when something went wrong there."""
        self.file, self.lock, self.told = Path(home) / FILE, profile.alone(home), told
        self.past = []   # what each change made of the file, what was there before, the change in words, and what told() gave back

    def table(self) -> Table:
        return Table(profile.read(self.file))

    def known(self) -> Known:
        return Known(self.table())

    def _fresh(self, last: str) -> Table:
        """The file to change, when it is still the one the page showed."""
        try:
            table = self.table()
        except profile.BadAnswer as problem:
            raise Refused(f"Nothing is saved, because the desk can't use what is in {FILE} now, and it does not write over it. "
                          f"{problem}") from None
        if table.mark != last:
            raise Refused(f"Nothing is saved, because {FILE} was changed by something else after this page showed it. You see it the way "
                          "it is now, so look again and press again.")
        return table

    def _write(self, words: bytes) -> None:
        try:
            profile.put(words, self.file)
        except OSError as problem:
            raise Refused(f"Nothing is saved, because {FILE} can't be written ({(problem.strerror or 'no reason given').lower()}). If it is "
                          "open in a spreadsheet, close it there and press again.") from None

    def _save(self, table: Table, said: str, before: dict | None, now: dict | None) -> str:
        """Writes the file, and remembers how it was."""
        words = table.written()
        self._write(words)
        back, trouble = self.told(before, now)
        self.past.append((profile.mark(words), Table(None).written() if table.saved is None else table.saved, said, back))
        return said + trouble

    @staticmethod
    def _row(table: Table, n: int) -> dict:
        try:
            e = table.entry(n) if 0 <= n < len(table.rows) else None
        except profile.BadAnswer as problem:
            raise Refused(f"Nothing is saved. {problem}") from None
        if not e:
            raise Refused("Nothing is saved, because that row is not there.")
        return e

    def add(self, v: dict, choice: str, last: str) -> str:
        """A job from Today, after a press on one of its buttons. A job that is there already stays the way it is."""
        with self.lock:
            table, today, state = self._fresh(last), day.now().date(), DECIDED[choice]
            if there := Known(table).find(v):
                return Known.went(there, today)["gone"]
            what, days = DUE.get(state, ("", 0))
            table.rows.append([])
            table.put(-1, employer=v["employer"], title=v["title"], state=state, next=what,
                      due=day.on(today + datetime.timedelta(days)) if what else "", proof="", said="", where="", why="",
                      pay=v["pays"] or NO_PAY, place=v["place"], kind=v["kind"] or NO_KIND, link=v["url"], added=day.on(today))
            now = self._row(table, len(table.rows) - 1)
            return self._save(table, Known.went(now, today)["gone"], None, now)

    def change(self, n: int, last: str, state: str, words: str = "", what: str | None = None, due: str | None = None) -> str:
        """Moves a job, or changes what is due. `words` is where the proof is or why it is closed. Without `what` and `due` a move
        brings what is usual for that state."""
        with self.lock:
            table, today = self._fresh(last), day.now().date()
            e, words = self._row(table, n), boards.line(words)
            try:
                state = profile.one_of(state, STATES, "", "state")
                when = day_of(due or "")
            except profile.BadAnswer as problem:
                raise Refused(f"Nothing is saved. {problem}") from None
            if not state or e["state"] == NO:
                raise Refused("Nothing is saved, because a job can only move from one of the six states to another.")
            moved, cells, also = state != e["state"], {}, ""
            usual, days = DUE.get(state, ("", 0))
            if what is None and due is None:
                what, when = (usual, today + datetime.timedelta(days) if usual else None) if moved else (e["next"], e["due"])
            what, why = boards.line(what), ""
            if state == STATES[-1]:
                what, when, why = "", None, words or YOU_CLOSED
            # Only what is new is written. The page shows the start of a very long cell, and that is not all there is.
            if why != e["why"]:
                cells["why"] = why
            if state == STATES[2]:
                if words != e["where"]:
                    cells["where"] = words
                if moved and not e["proof"]:
                    cells |= {"proof": YOUR_WORD, "said": day.on(today)}
            if moved and state in NOT_YET and (e["proof"] or e["said"] or e["where"]):
                cells |= {"proof": "", "said": "", "where": ""}
                also = " It does not count as applied any more, so your word for it is taken out."
            if what != e["next"]:
                cells["next"] = what
            if when != e["due"]:   # a day the desk could not read stays in the file until there is a new one
                cells["due"] = day.on(when) if when else ""
            if not moved and not cells:
                return f"Nothing is new for {e['job']}."
            table.put(n, **cells, **({"state": state} if moved else {}))
            now = self._row(table, n)
            if state == STATES[2] and moved:
                also = " " + _proof(now)
            return self._save(table, (f"{e['job']} is now {state}." if moved else f"{e['job']} is changed.") + also + (
                _due_words(now, today) or ("" if state == STATES[-1] else " Nothing is due for it.")), e, now)

    def off(self, n: int, last: str) -> str:
        """Takes a job out of the file, so that it can be on Today again. Not one with a proof, or that got further."""
        with self.lock:
            table = self._fresh(last)
            e = self._row(table, n)
            if e["state"] not in (*NOT_YET, NO):
                raise Refused(f"Nothing is saved. {e['job']} is {e['state']}, so it stays in the tracker. Move it to {STATES[-1]} when it is over.")
            del table.rows[n]
            return self._save(table, f"{e['job']} is off the tracker. It is on Today again when it is still open and fits.", e, None)

    def undo(self, last: str) -> str:
        """The file the way it was before the last change."""
        with self.lock:
            table = self._fresh(last)
            if not self.past or self.past[-1][0] != table.mark:
                raise Refused("Nothing is saved, because there is no change to take back any more.")
            self._write(self.past[-1][1])
            _, _, said, back = self.past.pop()
            if back:
                back()
            return f"Taken back: {said}"

    def view(self) -> dict:
        """The page called Tracker, in words. The page itself only puts them in their place."""
        try:
            table = self.table()
        except profile.BadAnswer as problem:
            return {"broken": [str(problem)]}
        today, (entries, problems) = day.now().date(), table.entries()
        due = sorted((e for e in entries if e["state"] in STATES[:-1] and (e["next"] or e["due"])),
                     key=lambda e: (e["due"] is None, e["due"] or today))
        jobs, no = [e for e in entries if e["state"] != NO], [e for e in entries if e["state"] == NO]
        return {
            "mark": table.mark, "notes": problems,
            "empty": "" if jobs or problems else "No job is here yet. Decide on one on Today, and it comes here with what is due next.",
            "due": [{"row": e["row"], "day": shape.first_up(by(e["due"], today)) if e["due"] else "No day yet",
                     "late": bool(e["due"] and e["due"] < today), "what": _apart(e["next"]) or "Look at it again", "job": e["job"]} for e in due],
            "states": [{"name": state, "jobs": [_card(e, today) for e in jobs if e["state"] == state]} for state in STATES],
            "no": {"name": f"{NO}: {len(no):,}", "jobs": [_card(e, today) for e in no]} if no else None,
            "undo": self.past[-1][2] if self.past and self.past[-1][0] == table.mark else ""}


def _card(e: dict, today: datetime.date) -> dict:
    """One job on the page. `answers` is what the person wrote for a state that asks something."""
    lines = ["Pay not posted." if e["pay"] == NO_PAY else shape.stop(e["pay"])] if e["pay"] else []
    if e["state"] == NO:
        lines = [f"You said no on {day.on(e['added'])}."] if e["added"] else []
    elif e["state"] == STATES[-1]:
        lines.append(shape.stop(e["why"] or YOU_CLOSED))
    return {"row": e["row"], "employer": e["employer"], "title": e["title"] or "A job without a title", "link": boards.link(e["link"]), "site": sites.framed(boards.link(e["link"])),   # Adzuna wants its name at a job that leads there
            "job": e["job"], "state": e["state"], "lines": lines, "proof": _proof(e), "due": _due_words(e, today).strip(),
            "next": e["next"], "date": e["due"].isoformat() if e["due"] else "", "notes": e["notes"],
            "answers": {STATES[2]: e["where"], STATES[-1]: e["why"]}, "off": e["state"] in (*NOT_YET, NO)}
