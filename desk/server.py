"""The page: a small web server on this computer, for this computer only.

    GET  /       the page itself, with a key that is new at every start
    POST /open   the saved answers, or the desk's own defaults when nothing is saved yet
    POST /look   what the answers change, in the words of shape.summary()
    POST /save   checks the answers and writes profile.json
    POST /employer   asks one employer's job service who it is and how many open jobs it has
    POST /pack       the same for every employer in a starter pack that is not on the list yet
    POST /far        how many of the employers that are being asked right now are done
    POST /today      the list the saved answers make of the last reading. Nobody is asked
    POST /read       asks every employer in the saved answers, and then the same as /today
    POST /decide     a press on a job on Today: it goes to the tracker, or away, or back
    POST /tracker    where every job stands, and what is due
    POST /change     moves a job in the tracker, or changes what is due
    POST /off        takes a job out of the tracker, back to Today
    POST /undo       takes the last change of the tracker back
    POST /why        the rule the desk suggests for an answer to "What was wrong with it?"
    POST /words      what the desk makes of the words of a rule, and what the rule would do right now
    POST /agree      adds a rule on Today, after a yes
    POST /unrule     takes the rule that came out of a job on Today out again
    POST /memory     about the person, their rules, their employers and the log
    POST /switch     pauses a rule, or lets it count again
    POST /drop       takes a rule away
    POST /note       adds a line of the person's own to the page of an employer
    POST /restore    takes the last change of the memory back
    POST /find       every line in the memory and the tracker with these words

What it writes, all in the person's own folder: profile.json with the answers, last_reading.json with what the job pages said
last, tracker.csv with the jobs the person decided on, plain pages under memory (about.md, rules.md, log.md and one for each of
the employers), a rule about pay in pay_rules.md, and one page for each day it reads under reports. Nothing else, and nowhere
else. Only Python asks those services, never the page. When Claude reads for the person in Claude Code, claude.py uses the same
files and keeps two more.

Any website open in the same browser can send requests to this computer. So a request counts only when it names this
computer as its host, comes from the page itself and brings the key. No website can read the key, because a browser does
not let one site read another."""
import json
import os
import secrets
import sys
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer

from . import ROOT, boards, day, form, handed, memory, packs, profile, rules, shape, tracker
from .profile import mark

PORT = 5627           # JOBS on a phone keypad
LONGEST = 1_000_000   # bytes in one request, far more than any answers need
ABOUT_PAY = "pay"     # the answer to "What was wrong with it?" that no reader hears of
FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/page.css": ("page.css", "text/css; charset=utf-8"),
    "/page.js": ("page.js", "text/javascript; charset=utf-8"),
    "/fonts/Jost-Regular.ttf": ("fonts/Jost-Regular.ttf", "font/ttf"),
    "/fonts/Jost-Bold.ttf": ("fonts/Jost-Bold.ttf", "font/ttf"),
}
HEADERS = {
    "Cache-Control": "no-store",                       # the browser keeps no copy of the answers
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; connect-src 'self'; "
                               "img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "Cross-Origin-Opener-Policy": "same-origin",       # a site that opens the page gets no hold on it
    "Cross-Origin-Resource-Policy": "same-origin",     # and can't load any piece of it
    "Referrer-Policy": "same-origin",                  # with "no-referrer" some browsers hide where a request comes from
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",                         # or show it inside a page of its own
}


def following(me: dict) -> list[boards.Board]:
    return [boards.find(address) for address in me["employers"]]


class Folder:
    """Everything a desk can do with the files in one person's folder. The page and Claude Code both go through this."""

    def __init__(self, home: Path):
        self.file, self.one_at_a_time = Path(home) / "profile.json", profile.alone(home)
        self.reading, self.asking, self.readings = day.Reading(home), threading.Lock(), 0
        self.memory = memory.Memory(home)
        self.tracker = tracker.Tracker(home, self.memory.told)
        self.handed, self.whole_list = handed.Handed(home), Path(home) / "private_list.md"   # only Claude Code writes these two

    @staticmethod
    def named(file: Path) -> str:
        """A file the way the page names it: short when it is in the desk's own folder."""
        return str(file.relative_to(ROOT) if file.is_relative_to(ROOT) else file)

    @property
    def name(self) -> str:
        return self.named(self.file)

    def on_disk(self) -> tuple[bytes | None, dict, list]:
        """The file as it is now, the answers in it, and a sentence for everything in it the desk can't use."""
        try:
            saved = profile.read(self.file)
            me, problems = profile.check({} if saved is None else profile.understand(saved, self.file.name))
            return saved, me, list(problems.values())
        except profile.BadAnswer as problem:
            return b"", {}, [str(problem)]

    def seen(self, me: dict) -> dict:
        """The panel beside the form, the finished answers, the employers by name, the starter packs, and the file it would all make."""
        return {"lines": list(shape.summary(me).items()), "answers": me, "text": profile.written(me),
                "employers": self.reading.about(following(me)), "packs": packs.offers(me)}

    def open(self) -> dict:
        """What the form starts with. A file the desk can't use is explained, and left alone."""
        saved, me, broken = self.on_disk()
        if broken:
            return {"broken": broken, "file": self.name}
        words = "Nothing is saved yet." if saved is None else "These are your saved answers."
        return {"choices": form.choices(), "file": self.name, "mark": mark(saved), "words": words,
                **self.seen(me)}

    def look(self, answers: dict, moved: bool = False) -> dict:
        """What these answers change. After a change of country, `put` holds what the new one brings with it."""
        put = profile.moved(answers) if moved else {}
        for where, value in put.items():
            part, name = where.split(".")
            answers[part][name] = value
        me, problems = profile.check(answers)
        return {"put": put, "problems": problems} if problems else {"put": put, **self.seen(me)}

    def save(self, answers: dict, last: str) -> dict:
        """Writes the answers down, unless one can't be used, or the file is not the one the page last saw. `last` is the
        mark of that file. A file the desk can't use is never written over."""
        me, problems = profile.check(answers)
        if problems:
            return {"problems": problems}
        with self.one_at_a_time:
            saved, there, broken = self.on_disk()
            if broken:
                return {"refused": f"Nothing is saved, because the desk can't use what is in {self.name} now, and it does not "
                                   f"write over it. {broken[0]} Fix that file or move it away, then press the button again."}
            if saved is not None and mark(saved) != last and there != me:
                return {"changed": mark(saved), "words": f"Nothing is saved yet, because {self.name} was changed by something "
                                                         "else after this page opened."}
            try:
                saved = profile.save(me, self.file)
            except OSError as problem:
                return {"refused": f"Nothing is saved, because {self.name} can't be written "
                                   f"({(problem.strerror or 'no reason given').lower()})."}
        missing = "" if me["work"]["titles"] else " Add a job title when you can. Without one, no job fits."
        missing += "" if me["employers"] else " Add an employer when you can. Without one, Today stays empty."
        self.reading.keep(following(me))
        trouble = self.memory.write_about(me, self.names(me))
        return {"mark": mark(saved), "words": f"Saved in {self.name}.{missing}{trouble and f' {trouble}'}", **self.seen(me)}

    def names(self, me: dict) -> list[str]:
        return [one["name"] for one in self.reading.about(following(me))]

    def employer(self, typed: str) -> dict:
        """Who is at this address, and how many open jobs there are. An employer that does not answer now can still be
        followed. An address that is wrong can't."""
        try:
            board = boards.find(typed)
        except boards.BadAddress as problem:
            return {"problem": str(problem)}
        wrong = self.reading.ask([board]).get(board.address)
        return {"problem": f"{wrong}, so check the address."} if wrong else self.reading.about([board])[0]

    def pack(self, which: str, have: list) -> dict:
        """The employers of a starter pack that are not on the list on the page, each asked once. `have` holds the ids of the ones that are. One that
        its service does not know any more is left out and named. Nothing is saved here."""
        some = packs.of(which)
        if some is None:
            return {"problem": "The desk does not know this starter pack. Load the page again."}
        some = [board for board in some if board.id not in have]
        wrong = self.reading.ask(some) if some else {}
        there = self.reading.about([board for board in some if board.address not in wrong])
        said = f"{day.many(len(there), 'employer')} added. Take out the ones you don't want." if there else "Nobody was added."
        return {"employers": there, "said": " ".join([said, *(f"Left out: {words}." for words in wrong.values())])}

    def _decided(self) -> tuple:
        """The jobs in the tracker, and a sentence when the file can't be read."""
        try:
            return self.tracker.known(), []
        except profile.BadAnswer as problem:
            return None, [f"The desk can't use your tracker now, so jobs you decided on may be here again, and there are no buttons to decide on "
                          f"one. {problem}"]

    def _agreed(self, me: dict, about_pay_too: bool = True) -> tuple:
        """The rules as they are now, and a sentence when some of them don't count."""
        more = []
        try:
            agreed = rules.Agreed(self.memory.rules.all(me, about_pay_too))
        except profile.BadAnswer as problem:
            more.append(f"Your rules don't count now, so jobs they take away may be here again. {problem}")
            return None, more
        idle = [rule for rule in agreed.rules if rule.on and rule.meaning.kind and not rule.meaning.takes]
        if idle:   # one that counted before, until something changed in Set up
            more.append(f"{day.many(len(idle), 'rule')} of yours can't be followed now, so jobs {'it takes' if len(idle) == 1 else 'they take'} away may be "
                        "here again. Memory says why.")
        return agreed, more

    def for_a_reader(self, me: dict, saved: bool = True) -> tuple[dict, dict]:
        """The list the way a reader may know it, sorted and in words. It is made without the lowest pay, the three private answers and the
        rules about pay, so it is the same for two people who only differ in those. The report of the day is made from it too."""
        me = shape.for_a_reader(me)
        (known, lost), (agreed, idle) = self._decided(), self._agreed(me, about_pay_too=False)
        jobs = self.reading.sort(me, known, agreed, self.handed.read(me))
        page = self.reading.today(me, saved, jobs=jobs)
        page["notes"] += [*lost, *idle]
        return jobs, page

    def today(self, read: bool = False, whole: dict | None = None) -> dict:
        """The page called Today. It goes by the saved answers, also when the form has newer ones. `whole` gets the postings with their
        texts, see Reading.ask()."""
        saved, me, broken = self.on_disk()
        if broken:
            return {"broken": broken, "file": self.name}
        trouble, fresh = "", False
        if read and me["employers"]:
            before = self.readings
            with self.asking:   # a second press waits for the first one, and is content with what that one got
                if self.readings == before:
                    self.reading.ask(following(me), whole)
                    trouble, fresh = self.reading.keep(following(me)), True
                    self.readings += 1
        (known, lost), (agreed, idle) = self._decided(), self._agreed(me)
        more, ruled = [*lost, *idle], self.memory.rules.mark if agreed else ""
        can = {"mark": known.mark, "decisions": list(form.DECISIONS.items())} if known else {"mark": "", "decisions": []}
        jobs = self.reading.sort(me, known, agreed)
        page = self.reading.today(me, saved is not None, jobs=jobs) | can | {"ruled": ruled, "wrong": list(form.WRONG.items()) if agreed else []}
        if read and not me["employers"]:
            page["state"] = "There is nobody to ask yet."
        page["notes"] += [*more, *filter(None, [trouble])]
        if page["nobody"] and self.handed.read(me):   # the page does not use what Claude read, and says where that is
            read_by_claude = {v["key"] for v in self.for_a_reader(me)[0]["here"] if v["read"]}
            if count := sum(v["key"] in read_by_claude for v in jobs["shown"] + jobs["over"] if not v["went"]):
                page["nobody"] = ("Nobody reads on this page. The desk only looked at the title, the place, the kind of job and the pay. Claude read "
                                  f"{day.many(count, 'posting')} of these in Claude Code, and your list with its quotes is in {self.named(self.whole_list)}.")
        if fresh:
            for_a_reader, words = self.for_a_reader(me, saved is not None)
            words["notes"] += filter(None, [trouble])
            page["notes"] += self.memory.day(me, for_a_reader, words, len(self.handed.given()))
        return page

    def decide(self, key: str, choice: str, last: str, ruled: str = "") -> dict:
        """A press on Today. `choice` is one of the buttons, or "back" for a press that is taken back. Then the rule that came out of it
        goes too, or it would keep the job away."""
        _, me, broken = self.on_disk()
        job, said, refused = None if broken else self.reading.job(me, key), "", ""
        try:
            if not job or choice not in (*form.DECISIONS, "back"):
                raise tracker.Refused("Nothing is saved, because this job is not in the last reading any more.")
            if choice != "back":
                said = self.tracker.add(job, choice, last)
            elif row := self.tracker.known().find(job):
                said = self.tracker.off(row["row"], last)
                try:
                    if self.no_rule(row, me, ruled):
                        said += " The rule you added after it is gone too."
                except (tracker.Refused, profile.BadAnswer) as problem:
                    said += f" The rule you added after it is still there. {problem}"
        except (tracker.Refused, profile.BadAnswer) as problem:
            refused = str(problem)
        return {"said": said, "refused": refused, "page": self.today()}

    # ------------------------------------------------------------ what was wrong with it?
    def no_rule(self, row: dict, me: dict, ruled: str) -> str:
        """Takes the rule out that came out of this job today, when there is one."""
        rule = rules.Agreed(self.memory.rules.all(me)).after(row, day.now().date())
        return self.memory.rules.drop(rule["n"], ruled, me) if rule else ""

    def why(self, key: str, wrong: str) -> dict:
        """One rule for this answer, and what it would do. Nothing is written before the person says yes to it."""
        _, me, broken = self.on_disk()
        job = None if broken else self.reading.job(me, key)
        if not job or wrong not in form.WRONG:
            return {"words": "", "says": "This job is not in the last reading any more, so the desk can't suggest a rule."}
        words, none = rules.suggest(wrong, job, me)
        return {"words": words, "says": none or self.says(words, job, me)}

    def words(self, words: str, key: str, wrong: str = "") -> dict:
        """The same for words that the person changed. `wrong` is the answer they came out of."""
        _, me, broken = self.on_disk()
        job = None if broken else self.reading.job(me, key)
        words = boards.line(words, rules.LONGEST)
        return {"says": "Write the rule first." if not words else self.says(words, job, me, wrong == ABOUT_PAY) if job else
                "This job is not in the last reading any more, so the desk can't say what the rule would do."}

    def says(self, words: str, job: dict, me: dict, from_pay: bool = False) -> str:
        meaning = rules.understand(words, me, from_pay)
        if not meaning.takes:
            return meaning.says
        try:
            jobs = self.reading.sort(me, self.tracker.known(), rules.Agreed(self.memory.rules.all(me)))
        except profile.BadAnswer:   # Today says already that something can't be read
            return f"The desk follows this by itself. {meaning.says}"
        here = [one for v in jobs["shown"] + jobs["over"] if not v["went"] for one in (v, *v["also"])]
        return f"The desk follows this by itself. {rules.effect(meaning, job, here)} {meaning.says}"

    def agree(self, words: str, key: str, ruled: str, wrong: str = "") -> dict:
        """The yes. It counts from now on, and the page comes back the way the rule makes it. What came out of "Pay is too low" stays away from
        every reader, also when the words don't show it."""
        _, me, broken = self.on_disk()
        job, said, refused = None if broken else self.reading.job(me, key), "", ""
        try:
            row = job and self.tracker.known().find(job)
            if not row or not tracker.Known.said_no(row):
                raise tracker.Refused("Nothing is saved, because this job is not one you said no to any more.")
            said = shape.stop(self.memory.rules.add(words, rules.came_after(row, day.now().date()), ruled, me, wrong == ABOUT_PAY))
            meaning = rules.understand(boards.line(words, rules.LONGEST), me, wrong == ABOUT_PAY)
            said += " It counts from now on." if meaning.takes else f" {meaning.says}"
        except (tracker.Refused, profile.BadAnswer) as problem:
            refused = str(problem)
        return {"said": said, "refused": refused, "page": self.today()}

    def unrule(self, key: str, ruled: str) -> dict:
        _, me, broken = self.on_disk()
        job, said, refused = None if broken else self.reading.job(me, key), "", ""
        try:
            row = job and self.tracker.known().find(job)
            said = self.no_rule(row, me, ruled) if row else ""
            if not said:
                raise tracker.Refused("Nothing is saved, because that rule is not there any more.")
        except (tracker.Refused, profile.BadAnswer) as problem:
            refused = str(problem)
        return {"said": said, "refused": refused, "page": self.today()}

    # ------------------------------------------------------------ the memory
    def notes(self) -> dict:
        """The page called Memory."""
        saved, me, broken = self.on_disk()
        if broken:
            return {"broken": broken, "file": self.name}
        return self.memory.view(me, saved is not None, self.names(me), self.named)

    def remember(self, act, *words) -> dict:
        """One change of the memory, and the page as it is afterwards."""
        _, me, broken = self.on_disk()
        said = refused = ""
        try:
            said = act(*words, *([me] if act in (self.memory.rules.switch, self.memory.rules.drop) else [])) if not broken else ""
        except (tracker.Refused, profile.BadAnswer) as problem:
            refused = str(problem)
        return {"said": said, "refused": refused, "page": self.notes()}

    def find(self, asked: str) -> dict:
        """ "Ask your notes". Nothing leaves this computer for it."""
        saved, me, broken = self.on_disk()
        try:
            jobs = self.tracker.table().entries()[0]
        except profile.BadAnswer:
            jobs = []
        return {"said": broken[0], "hits": []} if broken else self.memory.find(asked, me, saved is not None, self.names(me), jobs)

    def jobs(self) -> dict:
        """The page called Tracker."""
        return self.tracker.view() | {"file": self.named(self.tracker.file), "moves": form.moves()}

    def track(self, act, *words) -> dict:
        """One change of the tracker, and the page as it is afterwards."""
        said = refused = ""
        try:
            said = act(*words)
        except tracker.Refused as problem:
            refused = str(problem)
        return {"said": said, "refused": refused, "page": self.jobs()}


class Desk(Folder, ThreadingHTTPServer):
    """One person's desk as a page, for this computer only."""
    allow_reuse_address = os.name != "nt"   # on Windows it would let another program share the port, and hear the answers

    def __init__(self, home: Path, port: int = 0):
        Folder.__init__(self, home)
        self.key = secrets.token_urlsafe(32)
        ThreadingHTTPServer.__init__(self, ("127.0.0.1", port), Request)
        self.url = f"http://127.0.0.1:{self.server_port}/"

    def server_bind(self) -> None:
        TCPServer.server_bind(self)   # without asking the network for this computer's name, which can take seconds
        self.server_name, self.server_port = self.server_address

    def handle_error(self, request, client_address) -> None:
        if not isinstance(sys.exception(), (ConnectionError, TimeoutError)):   # a closed tab is no news
            super().handle_error(request, client_address)


class Request(BaseHTTPRequestHandler):
    """One request. It answers the page and refuses everybody else."""
    server: Desk
    timeout = 60   # seconds, for a connection that says nothing
    server_version, sys_version = "JobDesk", ""

    def log_message(self, *words) -> None:
        """The window it was started from stays quiet."""

    def give(self, code: int, kind: str, body: bytes) -> None:
        self.send_response(code)
        for name, value in {"Content-Type": kind, "Content-Length": len(body), **HEADERS}.items():
            self.send_header(name, str(value))
        self.end_headers()
        self.wfile.write(body)

    def say(self, code: int, words: str) -> None:
        self.give(code, "text/plain; charset=utf-8", words.encode())

    def host(self) -> str:
        """This computer, by one of its two names. Anything else is empty."""
        said, port = self.headers.get("Host", "").lower(), self.server.server_port
        return said if said in (f"127.0.0.1:{port}", f"localhost:{port}") else ""

    def do_GET(self) -> None:
        name, kind = FILES.get(self.path, ("", ""))
        if not self.host():
            return self.say(403, "This page answers only on the computer it runs on.")
        if not name:
            return self.say(404, "There is nothing here.")
        body = (ROOT / "page" / name).read_bytes()
        self.give(200, kind, body.replace(b"THE_KEY", self.server.key.encode()) if name == "index.html" else body)

    def do_POST(self) -> None:
        said = self.headers.get("Content-Length", "")
        size = int(said) if said.isdecimal() else 0
        body = self.rfile.read(min(size, LONGEST))
        if size > LONGEST:   # it is heard to the end first, or the browser would think the desk has hung up
            left = min(size, 50 * LONGEST) - LONGEST
            while left > 0 and (piece := self.rfile.read(min(left, 65536))):
                left -= len(piece)
            return self.say(413, "That is more than the desk can take, and nothing is saved.")
        host, key = self.host(), self.headers.get("X-Desk-Key", "").encode()
        if not (host and self.headers.get("Origin") == f"http://{host}"
                and secrets.compare_digest(key, self.server.key.encode())):
            return self.say(403, "Only the page itself can ask for this.")
        try:
            sent = json.loads(body)
            answers = sent.get("answers", {})
            if not isinstance(answers, dict):
                raise TypeError
        except (ValueError, TypeError, AttributeError):
            return self.say(400, "The desk can't read that request.")
        try:
            if self.path == "/open":
                found = self.server.open()
            elif self.path == "/look":
                found = self.server.look(answers, bool(sent.get("moved")))
            elif self.path == "/save":
                found = self.server.save(answers, str(sent.get("mark", "")))
            elif self.path == "/employer":
                found = self.server.employer(str(sent.get("address", "")))
            elif self.path == "/pack":
                have = sent.get("have")
                found = self.server.pack(str(sent.get("pack", "")), have if isinstance(have, list) else [])
            elif self.path == "/far":
                found = {"far": self.server.reading.how_far()}
            elif self.path in ("/today", "/read"):
                found = self.server.today(read=self.path == "/read")
            elif self.path in ("/decide", "/why", "/words", "/agree", "/unrule"):
                found = self.on_today(*(str(sent.get(name, "")) for name in ("job", "choice", "words", "mark", "ruled", "wrong")))
            elif self.path == "/tracker":
                found = self.server.jobs()
            elif self.path in ("/change", "/off", "/undo"):
                found = self.changed(sent)
            elif self.path == "/memory":
                found = self.server.notes()
            elif self.path == "/find":
                found = self.server.find(str(sent.get("words", ""))[:300])
            elif self.path in ("/switch", "/drop", "/note", "/restore"):
                found = self.remembered(sent)
            else:
                return self.say(404, "There is nothing here.")
        except Exception:
            traceback.print_exc()
            return self.say(500, "Something went wrong in the desk, and nothing is saved. The window you started it from says "
                                 "what.")
        self.give(200, "application/json", json.dumps(found).encode())

    def on_today(self, job: str, choice: str, words: str, last: str, ruled: str, wrong: str) -> dict:
        """A press on a job on Today, or on what comes after "Not for me". `wrong` is the answer a rule came out of."""
        desk = self.server
        return {"/decide": lambda: desk.decide(job, choice, last, ruled), "/why": lambda: desk.why(job, choice), "/words": lambda: desk.words(words, job, wrong),
                "/agree": lambda: desk.agree(words, job, ruled, wrong), "/unrule": lambda: desk.unrule(job, ruled)}[self.path]()

    def remembered(self, sent: dict) -> dict:
        """A change of the memory, with every piece of it read as what it has to be."""
        desk, last, n = self.server, str(sent.get("ruled", "")), sent.get("rule")
        n = n if type(n) is int else -1
        if self.path == "/restore":
            return desk.remember(desk.memory.undo)
        if self.path == "/note":
            return desk.remember(desk.memory.note, str(sent.get("page", "")), str(sent.get("words", "")))
        if self.path == "/drop":
            return desk.remember(desk.memory.rules.drop, n, last)
        return desk.remember(desk.memory.rules.switch, n, sent.get("on") is True, last)

    def changed(self, sent: dict) -> dict:
        """A change of the tracker, with every piece of it read as what it has to be."""
        desk, last, row = self.server, str(sent.get("mark", "")), sent.get("row")
        row = row if type(row) is int else -1
        if self.path == "/undo":
            return desk.track(desk.tracker.undo, last)
        if self.path == "/off":
            return desk.track(desk.tracker.off, row, last)
        what, due = (None if sent.get(name) is None else str(sent[name]) for name in ("next", "due"))
        return desk.track(desk.tracker.change, row, last, str(sent.get("state", "")), str(sent.get("words", "")), what, due)
