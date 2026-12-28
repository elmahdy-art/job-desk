"""The page: a small web server on this computer, for this computer only.

    GET  /       the page itself, with a key that is new at every start
    POST /open   the saved answers, or the desk's own defaults when nothing is saved yet
    POST /look   what the answers change, in the words of shape.summary()
    POST /save   checks the answers and writes profile.json
    POST /employer   asks one employer's job service who it is and how many open jobs it has
    POST /pack       the same for every employer in a starter pack that is not on the list yet
    POST /far        how many of the employers and the job sites that are being asked right now are done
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
    POST /board      the jobs of the job sites, sorted by the saved answers. Nobody is asked
    POST /search     asks every job site that is ticked, and then the same as /board
    POST /tick       ticks a job site or takes the tick away
    POST /name       adds a name that is close to one of the titles to the titles, or takes that back
    POST /when       how often and at what time the desk looks by itself: puts that into the scheduler of the computer, or takes it out again
    POST /task       asks that scheduler if everything is the way it should be there, and sets it right after a press
    POST /try        Try your AI: what a press on it does, how far it is and how it went. "start" lets the AI read the 27 invented postings, "stop" ends that
    POST /scout      Find more employers for me: "start" is the person's yes to one search of their AI, and to the words that stand there. "stop" ends it
    POST /follow     follows an employer that the scout has found and the desk has asked, or takes that back
    POST /reading    the same for the real postings on Today. "start" is the person's yes to the number of postings and to the AI that go along with it

What leaves the computer: to a job service the employers the person follows, and to a job site that is ticked the titles, the names close to them,
the town, the distance and the countries. Three of the sites also get the key the person has for them, and one of those, USAJOBS, the person's mail
address. Both come out of the file .env and never go to the page, see keys.py. Somebody who names the employers has no such site, and then /read and
/search ask none. A look by itself sends the same and to nobody else.

Somebody can also pick an AI in Set up. Then real postings go to it, and with them the questions about them, the person's own words for the work and their rules in their own
words, but for the ones about pay. Nothing else about the person goes along, see toread.py, and nothing goes there without their yes to a number: a press on Today, "Read without
asking" in Set up, which counts after a press on a button that asks for jobs, or the number under "Look for me", which is for a look by itself alone. The first lines of a
posting, which are all that some job sites send, never go there. After a press under "Try your AI" the 27 invented postings in samples go to the same AI, with the
questions of three invented people about them, and none of the person's answers. A key for that AI comes out of .env too, goes only to its own address and never to
the page, see ai.py. For somebody who picked nobody, no AI gets anything.

And somebody can press "Find more employers for me" on the Job board. Then their AI gets the field, the titles, and the town or the countries for work from home, once for each
yes, and it searches the web with them. It has no other tool for that, and nothing else about the person goes along, see scout.py. The desk then asks the job services about the
employers the AI has named, once each. It never asks any other address that comes from an AI. It only shows it as a link.

What it writes, all in the person's own folder: profile.json with the answers, last_reading.json with what the job pages said
last, last_look.json with what the job sites sent last, look_for_me.json with how the last look by itself went, your_ai.json with how an AI did under "Try your
AI" (which one, the day and the numbers, and no word of an answer), claude_reading.json with the postings an AI can read, what it said about them and how many the
person said yes to today (only for somebody who picked one), found_employers.json with what an AI found the last time somebody pressed "Find more employers for me",
spending.json with what was spent today on an AI that is paid for by use, tracker.csv with
the jobs the person decided on, plain pages under memory (about.md, rules.md, log.md and one for each of the employers), a rule about pay in pay_rules.md, and
one page for each day it reads under reports. Outside that folder there is one more thing, for somebody who picked a time under "Look for me": a task in the scheduler of Windows, or a
launch agent on a Mac. It holds which program to start and which folders, and it is gone after "Never". On a Mac and on Linux there are also a few files with
two numbers each in the computer's folder for temporary files, see turns.py. While Claude Code or Codex answers a question, there is a folder for it in that
same place, and it is gone afterwards. Only Python asks those services, sites and AIs, never the page. When Claude reads for the
person in Claude Code, claude.py uses the same files and keeps two more: private_list.md, and from_claude.json for a moment. In Codex it is the same without the last one,
see tools.py.

Which programs it starts: schtasks.exe on Windows or launchctl on a Mac, to put that task there, to ask about it and to take it away, see timers.py. It starts
them only for somebody who picked a time. The scheduler then starts look_for_me.py. And claude or codex, for somebody who picked the one or the other, when it reads postings
or looks for employers as said above, see programs.py. That one gets no key and none of the person's files, and it ends with its question, with Stop and with the desk.
No other program is ever started from here.

Any website open in the same browser can send requests to this computer. So a request counts only when it names this
computer as its host, comes from the page itself and brings the key. No website can read the key, because a browser does
not let one site read another."""
import json
import os
import secrets
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer

from . import ROOT, board, boards, byself, close, day, form, handed, memory, packs, postings, profile, rounds, rules, scout, shape, sites, timers, toread, tracker, tryout, turns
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
    """Every employer on the list in Set up. Whose pages are read is shape.named()."""
    return [boards.find(address) for address in me["employers"]]


def asked(me: dict) -> list[boards.Board]:
    return [boards.find(address) for address in shape.named(me)]


class Folder:
    """Everything a desk can do with the files in one person's folder. The page and both chats go through this."""

    def __init__(self, home: Path):
        self.file, self.one_at_a_time = Path(home) / "profile.json", profile.alone(home)
        self.reading, self.looking = day.Reading(home), board.Looking(home)
        self.asking = turns.shared(f"in the folder {turns.of(home)}")   # every program that works in it. Its numbers count the readings and the looks
        self.itself, self.asked_now = byself.Itself(home), False
        self.added = []   # the close names that became titles on the Job board. They can be taken back there until the desk is closed
        self.memory = memory.Memory(home)
        self.tracker = tracker.Tracker(home, self.memory.told)
        self.handed, self.whole_list = handed.Handed(home), Path(home) / "private_list.md"   # only a chat writes the second one
        self.to_read = toread.ToRead(self)
        self.trying, self.postings, self.scout = tryout.Tryout(home), postings.Postings(self), scout.Scout(self)
        self.followed = {}   # the employers of the scout that were followed on the Job board, and whether Set up says since then that there are some in mind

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
        """The panel beside the form, the finished answers, the employers by name, the starter packs, the file it would all make, and what "Try your AI" does."""
        lines = shape.summary(me)
        if shape.ITSELF in lines and self.itself.checked["wrong"]:   # or the panel would promise something that does not happen
            lines[shape.ITSELF] += f" {self.itself.checked['wrong']}"
        return {"lines": list(lines.items()), "answers": me, "mind": shape.mind(me), "text": profile.written(me),
                "employers": self.reading.about(following(me)), "packs": packs.offers(me), "try": self.trying.block(me["reader"])}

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
        if problems:
            return {"put": put, "problems": problems}
        return {"put": put, **self.seen(self._with_ticks(me, answers, self.on_disk()[1]))}   # the panel must not show another setup than a save makes

    @staticmethod
    def _with_ticks(me: dict, answers: dict, there: dict) -> dict:
        """These answers with what the form does not know. The ticks are made on the Job board, and a chat does not send the first question either.
        Whoever saves without them does not mean to lose them, so they come from the file that is `there`. When the desk looks by itself always does, because
        the computer has to hear of a change there too, see switch()."""
        me = {part: one for part, one in me.items() if part != "by_itself"}
        me |= {"by_itself": there["by_itself"]} if "by_itself" in there else {}
        kept, given = there.get("search", {}), answers.get("search") or {}
        if given.get("sites") is not None or not kept:
            return me
        ticks = {"sites": kept["sites"]} if "sites" in kept else {}
        return me | {"search": {"mind": me["search"]["mind"]} | ticks if given else kept}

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
            me = self._with_ticks(me, answers, there)
            if saved is not None and mark(saved) != last and there != me:
                return {"changed": mark(saved), "words": f"Nothing is saved yet, because {self.name} was changed by something "
                                                         "else after this page opened."}
            try:
                saved = profile.save(me, self.file)
            except OSError as problem:
                return {"refused": f"Nothing is saved, because {self.name} can't be written "
                                   f"({(problem.strerror or 'no reason given').lower()})."}
        missing = "" if me["work"]["titles"] else " Add a job title when you can. Without one, no job fits."
        missing += "" if shape.named(me) or sites.ticked(me) else " Add an employer when you can. Without one, Today stays empty." if shape.mind(me) == "yes" else (
            f" {sites.none(me, ' on the Job board')}, so Today stays empty.")
        self.reading.keep(following(me))
        if not shape.somebody_reads(me):
            self.handed.forget()
        trouble = self.memory.write_about(me, self.names(me))
        return {"mark": mark(saved), "words": f"Saved in {self.name}.{missing}{trouble and f' {trouble}'}", **self.seen(me)}

    def try_ai(self, do: str, given) -> dict:
        """ "Try your AI", with the answers about the reader as they stand in the form. They don't have to be saved for it, and nothing here saves them."""
        given = given if isinstance(given, dict) else {}
        me, problems = profile.check({"reader": given})
        if do == "stop":
            self.trying.stop()
        if problems:
            return self.trying.block(profile.load({})["reader"], next(iter(problems.values())))
        if do == "start" and given.get("model"):   # nobody is asked by default
            return self.trying.start(me["reader"])
        return self.trying.block(me["reader"])

    def names(self, me: dict) -> list[str]:
        """The employers whose job pages are read, for the memory."""
        return [one["name"] for one in self.reading.about(asked(me))]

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
        jobs = self.sort(me, known, agreed)
        page = self.reading.today(me, saved, jobs=jobs)
        page["notes"] += [*lost, *idle]
        return jobs, page

    def jobs_for_a_reader(self, me: dict) -> dict:
        """The same list without the words. What there is to read comes from this one, see toread.py."""
        me = shape.for_a_reader(me)
        return self.sort(me, self._decided()[0], self._agreed(me, about_pay_too=False)[0])

    def sort(self, me: dict, known, agreed) -> dict:
        """The last reading and the last look together, with what was read of the postings, see day.Reading.sort()."""
        read = self.handed.read(me)
        return self.reading.sort(me, known, agreed, read, self.looking.found(me, read))

    def _ask(self, me: dict, employers: bool = True, whole: dict | None = None, have=None) -> tuple[bool, list[str]]:
        """Asks the employers and the job sites, or only the sites, all side by side. A second press waits for the first one, and is content with
        what that one got, also when the first one is a look by itself or Claude Code. Says if anybody was asked now, and what could not be written down."""
        some, before = [], self.asking.numbers
        self.asked_now = False
        with self.asking:
            readings, looks = self.asking.numbers
            if employers and shape.named(me) and readings == before[0]:
                some.append((0, self._read, whole))
            if sites.ticked(me) and looks == before[1]:
                some.append((1, self._look, whole, have))
            self.asked_now = bool(some)
            if not some:
                return False, []
            with ThreadPoolExecutor(2) as side_by_side:
                trouble = [words for words in side_by_side.map(lambda one: one[1](me, *one[2:]), some) if words]
            for which, *_ in some:   # not before both are done, or somebody who comes in between asks the first ones again
                self.asking.one_more(which)
            return True, trouble

    def _keep(self, keep, me: dict) -> str:
        """Writes down what came, by the answers of now. Somebody may have added an employer or a tick while the desk asked, and what is known about those
        stays."""
        with self.one_at_a_time:
            _, now, broken = self.on_disk()
            return keep(me if broken else now)

    def _read(self, me: dict, whole: dict | None = None) -> str:
        self.reading.ask(asked(me), whole)
        return self._keep(lambda now: self.reading.keep(following(now)), me)

    def _look(self, me: dict, whole: dict | None = None, have=None) -> str:
        self.looking.ask(me, whole, have)
        return self._keep(self.looking.keep, me)

    def how_far(self) -> str:
        return " ".join(filter(None, (self.reading.how_far(), self.looking.how_far())))

    def _leave_behind(self, me: dict, saved: bool, trouble: list[str], itself: str | None = "") -> list[str]:
        """The log and the report of the day, after somebody was asked. `itself` is the time of a look by itself, and None after postings were read."""
        for_a_reader, words = self.for_a_reader(me, saved)
        words["notes"] += trouble
        return self.memory.day(me, for_a_reader, words, self.handed.who_read(), itself)

    def _buttons(self, known, agreed) -> dict:
        """What the page needs so that somebody can decide on a job."""
        can = {"mark": known.mark, "decisions": list(form.DECISIONS.items())} if known else {"mark": "", "decisions": []}
        return can | {"ruled": self.memory.rules.mark if agreed else "", "wrong": list(form.WRONG.items()) if agreed else []}

    def job(self, me: dict, key: str) -> dict | None:
        """One open job, from an employer or from a job site."""
        read = self.handed.read(me)
        return self.reading.job(me, key, read) or self.looking.job(me, key, read)

    def _texts(self, me: dict, whole: dict | None, have) -> tuple:
        """Where the texts of the postings go while everybody is asked, and which ones are here already. Nothing is kept for somebody who picked nobody to read. The chat in Claude Code
        brings a place of its own, because Claude can read there whoever was picked."""
        return ({}, set(self.handed.jobs(me))) if whole is None and shape.somebody_reads(me) else (whole, have)

    def today(self, read: bool = False, whole: dict | None = None, have=None) -> dict:
        """The page called Today. It goes by the saved answers, also when the form has newer ones. `whole` is for the chat in Claude Code: it gets the postings with their
        texts, see Reading.ask(), and `have` says which ones are there already. Then nothing begins to read by itself."""
        saved, me, broken = self.on_disk()
        if broken:
            return {"broken": broken, "file": self.name}
        chat = whole is not None
        whole, have = self._texts(me, whole, have) if read else (None, None)
        fresh, trouble = self._ask(me, True, whole, have) if read else (False, [])
        if read:   # that can take a while, and somebody may have changed an answer or a tick meanwhile
            saved, me, broken = self.on_disk()
            if broken:
                return {"broken": broken, "file": self.name}
            if not chat:
                self._kept(me, whole)
                self.postings.after_a_press(me)
        (known, lost), (agreed, idle) = self._decided(), self._agreed(me)
        jobs = self.sort(me, known, agreed)
        page = self.reading.today(me, saved is not None, jobs=jobs) | self._buttons(known, agreed)
        if not chat:
            # The current posting may differ from a previous job with the same title.
            # No tracker fields beyond the state or changes to the original decision.
            page["revisit"] = [
                {"title": v["title"], "employer": v["employer"], "place": v["place"], "pay": v["pay"],
                 "url": v["url"], "site": sites.framed(v["url"]), "state": v["row"]["state"]}
                for v in jobs["elsewhere"] if not v["near"]]
        if read and not shape.named(me) and not sites.ticked(me):
            page["state"] = "There is nobody to ask yet."
        page["notes"] = [*page["notes"], *lost, *idle, *trouble]
        for row in (row for group in page["out"] for row in group["jobs"]):
            row["why"] = day.once_over(row["why"])
        if fresh:
            page["notes"] += self._leave_behind(me, saved is not None, trouble)
        reading = self.postings.box(me, self.jobs_for_a_reader(me), jobs) if saved is not None and shape.somebody_reads(me) else None
        return page | {"itself": self._itself(me, "today", saved is not None), "reading": reading}

    def _kept(self, me: dict, whole: dict | None) -> None:
        """The texts that can be read. When they can't be written down, the page says that they are missing."""
        if whole or (whole is not None and self.handed.file.exists()):   # with nobody to ask there is nothing to write down
            try:
                self.to_read.keep(me, whole)
            except OSError:
                pass

    def read_postings(self, do: str, count: int, which: str) -> dict | None:
        """The box on Today where an AI reads real postings. "start" is the yes to so many postings and to this AI, and "stop" ends it. Everything else only looks."""
        if do == "stop":
            self.postings.stop()
        if do == "start":
            self.postings.start(count, which)
        saved, me, broken = self.on_disk()
        if broken or saved is None or not shape.somebody_reads(me):
            return None
        if self.postings.runs:   # nothing has to be sorted for that
            return self.postings.box(me, {}, {"here": []})
        box = self.postings.box(me, self.jobs_for_a_reader(me), self.sort(me, self._decided()[0], self._agreed(me)[0]))
        self.postings.note = ""   # why a press did not begin anything is said once
        return box

    # ------------------------------------------------------------ looking by itself
    def _itself(self, me: dict, place: str, saved: bool = True, wish: dict | None = None) -> dict | None:
        looked = lambda since: self.reading.ever(since) or self.looking.ever(since)  # noqa: E731
        return self.itself.page(me, place, self.sure(me), wish, looked) if saved else None

    def sure(self, me: dict) -> bool:
        """Has the person seen these ticks and gone on with them? A tick of their own says so, and so does "Look now". The ones that are there by themselves at
        first are not enough for a look with nobody there."""
        return "sites" in me.get("search", {}) or self.looking.seen(me)

    def look_by_itself(self, at: str, online, end: float = float("inf")) -> dict:
        """What a press on "Get the open jobs" does, with nobody there, and never at a job site whose tick nobody has seen. An AI reads as many postings as the person has
        allowed for this, and none when nobody has said a number. Gives back what the page has to say about it later. `online` hears whom it is going to ask, and waits until
        this computer is on the network. `end` is when all of it has to be over, on the clock of time.monotonic()."""
        saved, me, broken = self.on_disk()
        if broken or saved is None:
            return {"how": "broken"}
        said = {"locked": sites.without_key(me)}
        if sites.ticked(me) and not self.sure(me):
            said["unsure"] = sites.ticked(me)
            me = me | {"search": me["search"] | {"sites": []}}
        employers, some = asked(me), sites.ticked(me)
        if not employers and not some:
            return said | {"how": "nobody"}
        if not online([boards.ASK[one.service] for one in employers] + [one.address for site in some for one in sites.questions(site, sites.search(me))]):
            return said | {"how": "offline"}
        whole, have = self._texts(me, None, None)
        fresh, trouble = self._ask(me, True, whole, have)
        _, now, broken = self.on_disk()   # the answers of now count, as after a press
        now = me if broken else now
        self._kept(now, whole)
        if fresh:
            trouble = [*trouble, *self._leave_behind(now, True, trouble, at)]
        reading = {} if broken else self.postings.by_itself(now, end)
        if reading.get("read"):
            trouble = list(dict.fromkeys([*trouble, *self._leave_behind(now, True, trouble, at if fresh else None)]))
        refused, silent = self.looking.trouble(me)
        silent, out_of = len(silent) + self.reading.silent(me), len(employers) + len(some)
        return said | {"how": "silent" if silent + len(refused) == out_of else "looked", "asked": out_of, "silent": silent, "refused": refused, "trouble": trouble, "reading": reading,
                       "new": day.new_ones(self.sort(now, self._decided()[0], self._agreed(now)[0]))}

    def switch(self, wish: dict, seen: list, last: str, place: str = "board") -> dict:
        """A press on "Look for me". The task goes to the computer first, and the answer is saved when it is there. `seen` are the ticks the person said yes to.
        When there are some that nobody has said yes to, nothing is saved, and the page asks. The number of postings in `wish` is a yes for the AI whose name stood
        beside it, which is `by`. A page on which no number stood leaves it as it is."""
        show = self.board if place == "board" else self.today
        saved, me, broken = self.on_disk()
        was, beside = shape.by_itself(me) if not broken else {}, wish.get("by", "")
        number = {"read": ""} if broken or wish["often"] == "never" else {} if beside else {"read": was.get("read", 0), "by": was.get("by", "none")}
        new, problems = profile.check({"by_itself": wish | number})
        new = {"by_itself": new["by_itself"]}
        on = new["by_itself"]["often"] != "never"
        why = "Pick how often first." if not wish["often"].strip() else next(iter(problems.values()), "") or (self.itself.why_not() if on else "")
        if on and not why and not broken and beside not in ("", me["reader"]["model"]):   # another window of the desk can have changed that
            why = "You have picked another AI in Set up since this page was opened, so look at the number once more."
        if broken or saved is None:
            return self._change(lambda me: ("", ""), last, show)   # which says why
        same = [all(was.get(name) == new["by_itself"].get(name) for name in names) for names in (("often", "at", "day"), ("read", "by"))]
        if on and not why and same == [True, False]:   # only the number for the AI is another one, and the scheduler has nothing to do with that
            return self._change(lambda me: self._allow(me, new), last, show)
        some, sure = sites.ticked(me), self.sure(me)
        if not why and on and not shape.named(me) and not some:
            why = f"There is nobody to ask yet. {'Add an employer in Set up' if shape.mind(me) == 'yes' else 'Tick a job site'} first."
        if why:
            return self._change(lambda me: ("", f"Nothing is saved. {why}"), last, show)
        if on and some and not sure and seen != some:
            page = show()
            return {"said": "", "refused": "", "page": page | {"itself": self._itself(me, place, wish=new["by_itself"])}, "saved": last, "titles": me["work"]["titles"]}
        trouble, who = "", byself.WHO.get(timers.kind(), "")
        try:
            self.itself.put(me | new)
        except timers.Refused as problem:
            if on:
                self._put_back(me)
                return self._change(lambda me: ("", f"Nothing is saved, because {who} did not take the task: {problem}."), last, show)
            trouble = f" Its task is still in {who}, because that did not work: {problem}. It does nothing there."

        def act(me: dict) -> tuple[str, str]:
            if on and sites.ticked(me) != some:
                return "", "Nothing is saved, because the ticks have changed. Look at them and try again."
            me |= new
            if on and some and "sites" not in me["search"]:   # from now on these are the person's own, and an answer in Set up brings no new one
                me["search"]["sites"] = some
            if on:
                return f"The desk looks by itself {shape.when_by_itself(me)} from now on.", ""
            return "The desk does not look by itself any more." + (trouble or (f" Its task is gone from {who}." if who else "")), ""

        def after() -> dict:
            self.itself.check(self.on_disk()[1])
            return show()

        done = self._change(act, last, after)
        if done["refused"] and self._put_back(me):
            done["page"] = after()
        return done

    @staticmethod
    def _allow(me: dict, new: dict) -> tuple[str, str]:
        """How many postings an AI may read with nobody there. It is the yes to that number, and it holds for the AI that is picked now."""
        me |= new
        count, which = shape.reads_by_itself(me), me["reader"]["model"]
        return f"{'No AI' if not shape.somebody_reads(me) else rounds.name(which)} may read {f'up to {day.many(count, "posting")}' if count else 'nothing'} each time the desk looks by itself.", ""

    def _put_back(self, me: dict) -> bool:
        """The task the way the saved answers want it, after a change that came to nothing."""
        try:
            self.itself.put(me)
            return True
        except timers.Refused:   # the next check says so
            return False

    def task(self, place: str, right: bool = False) -> dict:
        """Asks the computer if its task is the way the answers want it, and sets it right first when somebody pressed that."""
        saved, me, broken = self.on_disk()
        said = refused = ""
        if broken or saved is None:
            return {"said": "", "refused": "", "itself": None}
        if right:
            try:
                self.itself.put(me)
                said = "It is set right."
            except timers.Refused as problem:
                refused = f"That did not work, because {byself.WHO[timers.kind()]} did not do it: {problem}."
        self.itself.check(me)
        return {"said": said, "refused": refused, "itself": self._itself(me, place)}

    # ------------------------------------------------------------ the job board
    def board(self, look: bool = False) -> dict:
        """The page called Job board. With `look` the ticked sites are asked first."""
        saved, me, broken = self.on_disk()
        if broken:
            return {"broken": broken, "file": self.name}
        whole, have = self._texts(me, None, None) if look else (None, None)
        fresh, trouble = self._ask(me, False, whole, have) if look else (False, [])
        if look:   # as on Today, the answers of now count
            self.looking.saw(me)
            saved, me, broken = self.on_disk()
            if broken:
                return {"broken": broken, "file": self.name}
            self._kept(me, whole)
            self.postings.after_a_press(me)
        (known, lost), (agreed, idle) = self._decided(), self._agreed(me)
        page = board.page(me, saved is not None, self.sort(me, known, agreed), self.looking, self.added,
                          self.reading.ever() or self.looking.ever()) | self._buttons(known, agreed)
        page["notes"] = [*page["notes"], *lost, *idle, *trouble]
        if fresh:
            page["notes"] += self._leave_behind(me, saved is not None, trouble)
        there = saved is not None
        page |= {"scout": self.scout.box(me, known, agreed) if there else None, "places": self.scout.places(me) if there else None}
        self.scout.note = ""   # why a press did not begin anything is said once
        return page | {"itself": self._itself(me, "board", saved is not None), "reading": self.postings.in_short(me, self.jobs_for_a_reader(me)) if saved is not None else ""}

    def _change(self, act, last: str, show=None) -> dict:
        """One small change of the saved answers from the Job board. `act` changes them, or says why it does not. It starts from the file as it is
        now, so it can't undo what somebody else saved meanwhile. `last` is the mark of the file that Set up saw last, and `saved` the one it has
        seen now. When something else had changed the file in between, that stays the old one, and the next save in Set up says so. `show` makes the page that comes
        back, and that is the Job board when nobody says so."""
        said = refused = ""
        seen, me, added = last, {}, self.added
        with self.one_at_a_time:
            saved, me, broken = self.on_disk()
            if broken or saved is None:
                refused = broken[0] if broken else "Nothing is saved, because Set up comes first."
            else:
                me = json.loads(json.dumps(me))
                said, refused = act(me)
            if not refused:
                try:
                    now = profile.save(me, self.file)
                    seen = mark(now) if mark(saved) == last else last
                except OSError as problem:
                    said, refused = "", f"Nothing is saved, because {self.name} can't be written ({(problem.strerror or 'no reason given').lower()})."
                    self.added = added   # and no name was added or taken back
        if said and not refused:
            said += (trouble := self.memory.write_about(me, self.names(me))) and f" {trouble}"
        return {"said": said, "refused": refused, "page": (show or self.board)(), "saved": seen, "titles": me["work"]["titles"] if me else []}

    def tick(self, site: str, on: bool, last: str = "") -> dict:
        def act(me: dict) -> tuple[str, str]:
            if shape.mind(me) == "yes" or site not in sites.offered(me):
                return "", "Nothing is saved, because that job site is not on the list any more."
            if on and not sites.keys.there(site):
                return "", f"Nothing is saved, because {sites.SITES[site].name} needs a key first, and there is none in .env."
            before = me["search"].get("sites", sites.ticked(me))   # a tick at a site that does not suit right now stays for the day it does
            some = {*before, site} if on else {*before} - {site}
            me["search"]["sites"] = [one for one in sites.SITES if one in some]
            name = sites.SITES[site].name
            return f"The next look asks {name} too." if on else f"{name} is not asked any more.", ""

        return self._change(act, last)

    def add_name(self, name: str, on: bool = True, last: str = "") -> dict:
        """The person wants a close name among their titles. Then its jobs fit, and can get on Today. Without `on` that is taken back."""
        def act(me: dict) -> tuple[str, str]:
            titles = me["work"]["titles"]
            if on:
                if name not in close.names(titles):
                    return "", "Nothing is saved, because that name is not on the list any more."
                titles.append(name)
                self.added = [*(one for one in self.added if one != name), name]
                return f"{name} is one of your titles now.", ""
            if name not in self.added or name not in titles:
                return "", "Nothing is saved, because that name was not added here. Titles are taken out in Set up."
            titles.remove(name)
            self.added = [one for one in self.added if one != name]
            return f"{name} is not one of your titles any more.", ""

        return self._change(act, last)

    def look_for_employers(self, do: str, which: str, yes: str) -> dict:
        """ "Find more employers for me". "start" is the yes to one search, and "stop" ends it. Everything else only looks how far it is."""
        if do == "stop":
            self.scout.stop()
        if do == "start":
            self.scout.start(which, yes)
        return {"scout": self.scout.box({}) if self.scout.runs else None}   # nothing has to be sorted for that. When it is done, the page asks for the whole board

    def follow(self, address: str, on: bool, last: str, board: boards.Board | None = None, then=None) -> dict:
        """The person wants an employer that the scout has found. Then the desk reads its job page like every other one. Without `on` that is taken back. A chat can bring any other employer too: `board`,
        whose job page was asked a moment ago. And it can take out everybody who is followed, as Set up can. `then` makes the page that comes back, and that is the Job board when nobody says so."""
        scouted, news = self.scout.page(address), {}
        found = scouted or (board and (board, self.reading.about([board])[0]))

        def act(me: dict) -> tuple[str, str]:
            there = {board.id: board.address for board in following(me)}
            if not found:
                return "", "Nothing is saved, because that employer is not on the list any more."
            page, one = found
            if on and page.id in there:
                return "", f"You follow {one['name']} already."
            if not on and (page.id not in there or (not board and address not in self.followed)):
                return "", "Nothing is saved, because that employer was not added here. Employers are taken out in Set up."
            said = ""
            if on:
                if scouted:
                    self.reading.take(page, one)   # first, because the memory writes down its name
                turned = shape.mind(me) == "no"
                me["employers"].append(page.address)
                if turned:   # or the desk would never read the page
                    me["search"]["mind"] = "both"
                    said = " Set up says now that you want both, your field and the employers you name."
                self.followed[address] = turned
            else:
                me["employers"].remove(there[page.id])
                if self.followed.pop(address, False) and not me["employers"] and shape.mind(me) == "both":
                    me["search"]["mind"] = "no"
                    said = " Set up says again that you have nobody in mind."
            news["board"] = page
            return (f"You follow {shape.stop(one['name'])} Its jobs can get on Today." if on else f"You don't follow {one['name']} any more.") + said, ""

        def show() -> dict:
            _, me, broken = self.on_disk()
            if news and not broken:
                self.reading.keep(following(me))
            return (then or self.board)()

        before = dict(self.followed)
        done = self._change(act, last, show)
        if done["refused"]:
            self.followed = before
        _, me, broken = self.on_disk()
        about = self.reading.about([news["board"]])[0] if news and not done["refused"] else None
        return done | {"employer": about, "on": on, "mind": "" if broken else shape.mind(me)}

    def decide(self, key: str, choice: str, last: str, ruled: str = "", show=None) -> dict:
        """A press on Today or on the Job board. `choice` is one of the buttons, or "back" for a press that is taken back. Then the rule that came out
        of it goes too, or it would keep the job away. `show` makes the page that comes back, and that is Today when nobody says so."""
        _, me, broken = self.on_disk()
        job, said, refused = None if broken else self.job(me, key), "", ""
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
        return {"said": said, "refused": refused, "page": (show or self.today)()}

    # ------------------------------------------------------------ what was wrong with it?
    def no_rule(self, row: dict, me: dict, ruled: str) -> str:
        """Takes the rule out that came out of this job today, when there is one."""
        rule = rules.Agreed(self.memory.rules.all(me)).after(row, day.now().date())
        return self.memory.rules.drop(rule["n"], ruled, me) if rule else ""

    def why(self, key: str, wrong: str) -> dict:
        """One rule for this answer, and what it would do. Nothing is written before the person says yes to it."""
        _, me, broken = self.on_disk()
        job = None if broken else self.job(me, key)
        if not job or wrong not in form.WRONG:
            return {"words": "", "says": "This job is not in the last reading any more, so the desk can't suggest a rule."}
        words, none = rules.suggest(wrong, job, me)
        return {"words": words, "says": none or self.says(words, job, me)}

    def words(self, words: str, key: str, wrong: str = "") -> dict:
        """The same for words that the person changed. `wrong` is the answer they came out of."""
        _, me, broken = self.on_disk()
        job = None if broken else self.job(me, key)
        words = boards.line(words, rules.LONGEST)
        return {"says": "Write the rule first." if not words else self.says(words, job, me, wrong == ABOUT_PAY) if job else
                "This job is not in the last reading any more, so the desk can't say what the rule would do."}

    def says(self, words: str, job: dict, me: dict, from_pay: bool = False) -> str:
        meaning = rules.understand(words, me, from_pay)
        if not meaning.takes:
            return meaning.says
        try:
            jobs = self.sort(me, self.tracker.known(), rules.Agreed(self.memory.rules.all(me)))
        except profile.BadAnswer:   # Today says already that something can't be read
            return f"The desk follows this by itself. {meaning.says}"
        here = [one for v in jobs["shown"] + jobs["over"] if not v["went"] for one in (v, *v["also"])]
        return f"The desk follows this by itself. {rules.effect(meaning, job, here)} {meaning.says}"

    def agree(self, words: str, key: str, ruled: str, wrong: str = "", show=None) -> dict:
        """The yes. It counts from now on, and the page comes back the way the rule makes it. What came out of "Pay is too low" stays away from
        every reader, also when the words don't show it."""
        _, me, broken = self.on_disk()
        job, said, refused = None if broken else self.job(me, key), "", ""
        try:
            row = job and self.tracker.known().find(job)
            if not row or not tracker.Known.said_no(row):
                raise tracker.Refused("Nothing is saved, because this job is not one you said no to any more.")
            said = shape.stop(self.memory.rules.add(words, rules.came_after(row, day.now().date()), ruled, me, wrong == ABOUT_PAY))
            meaning = rules.understand(boards.line(words, rules.LONGEST), me, wrong == ABOUT_PAY)
            said += " It counts from now on." if meaning.takes else f" {meaning.says}"
        except (tracker.Refused, profile.BadAnswer) as problem:
            refused = str(problem)
        return {"said": said, "refused": refused, "page": (show or self.today)()}

    def unrule(self, key: str, ruled: str, show=None) -> dict:
        _, me, broken = self.on_disk()
        job, said, refused = None if broken else self.job(me, key), "", ""
        try:
            row = job and self.tracker.known().find(job)
            said = self.no_rule(row, me, ruled) if row else ""
            if not said:
                raise tracker.Refused("Nothing is saved, because that rule is not there any more.")
        except (tracker.Refused, profile.BadAnswer) as problem:
            refused = str(problem)
        return {"said": said, "refused": refused, "page": (show or self.today)()}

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
    demo = False  # Only the fixture launcher sets this in its own process.
    allow_reuse_address = os.name != "nt"   # on Windows it would let another program share the port, and hear the answers

    def __init__(self, home: Path, port: int = 0):
        Folder.__init__(self, home)
        self.key = secrets.token_urlsafe(32)
        ThreadingHTTPServer.__init__(self, ("127.0.0.1", port), Request)
        self.url = f"http://127.0.0.1:{self.server_port}/"
        threading.Thread(target=self.ask_the_computer, daemon=True).start()   # on the side, so that nobody waits for it

    def ask_the_computer(self) -> None:
        """Each time the desk opens it looks if the task for "Look for me" is the way it should be, and the first page says it when it is not."""
        try:
            saved, me, broken = self.on_disk()
            if saved is not None and not broken:
                self.itself.check(me)
        except Exception as problem:   # the page asks again, so nothing is lost
            boards.unthought(problem)

    def server_close(self) -> None:
        """Whatever an AI is still doing for this desk ends with it."""
        self.postings.stop()
        self.scout.stop()
        self.trying.close()
        self.postings.close()
        self.scout.close()
        super().server_close()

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
        if name == "index.html":
            body = body.replace(b"THE_KEY", self.server.key.encode())
            if self.server.demo:
                body = body.replace(b"<body>", b'<body class="demo">')
        self.give(200, kind, body)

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
                found = {"far": self.server.how_far(), "looking": self.server.looking.busy()}
            elif self.path in ("/today", "/read"):
                found = self.server.today(read=self.path == "/read")
            elif self.path in ("/decide", "/why", "/words", "/agree", "/unrule"):
                found = self.on_a_job(self.server.board if sent.get("from") == "board" else self.server.today,
                                      *(str(sent.get(name, "")) for name in ("job", "choice", "words", "mark", "ruled", "wrong")))
            elif self.path in ("/board", "/search"):
                found = self.server.board(look=self.path == "/search")
            elif self.path == "/tick":
                found = self.server.tick(str(sent.get("site", "")), sent.get("on") is True, str(sent.get("saved", "")))
            elif self.path == "/name":
                found = self.server.add_name(str(sent.get("name", "")), sent.get("on") is not False, str(sent.get("saved", "")))
            elif self.path == "/when":
                seen = sent.get("sites")
                found = self.server.switch({name: str(sent.get(name, "")) for name in ("often", "at", "day", "read", "by")}, seen if isinstance(seen, list) else [], str(sent.get("saved", "")),
                                           "today" if sent.get("from") == "today" else "board")
            elif self.path == "/task":
                found = self.server.task("today" if sent.get("from") == "today" else "board", sent.get("right") is True)
            elif self.path == "/try":
                found = self.server.try_ai(str(sent.get("do", "")), sent.get("reader"))
            elif self.path == "/scout":
                found = self.server.look_for_employers(*(str(sent.get(name, "")) for name in ("do", "which", "mark")))
            elif self.path == "/follow":
                found = self.server.follow(str(sent.get("address", "")), sent.get("on") is not False, str(sent.get("saved", "")))
            elif self.path == "/reading":
                count = sent.get("many")
                found = {"reading": self.server.read_postings(str(sent.get("do", "")), count if type(count) is int else 0, str(sent.get("which", "")))}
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
        except Exception as problem:
            boards.unthought(problem)
            return self.say(500, "Something went wrong in the desk, and nothing is saved. The window you started it from says "
                                 "where.")
        self.give(200, "application/json", json.dumps(found).encode())

    def on_a_job(self, show, job: str, choice: str, words: str, last: str, ruled: str, wrong: str) -> dict:
        """A press on a job on Today or on the Job board, or on what comes after "Not for me". `wrong` is the answer a rule came out of, and `show`
        makes the page the press was on."""
        desk = self.server
        return {"/decide": lambda: desk.decide(job, choice, last, ruled, show), "/why": lambda: desk.why(job, choice), "/words": lambda: desk.words(words, job, wrong),
                "/agree": lambda: desk.agree(words, job, ruled, wrong, show), "/unrule": lambda: desk.unrule(job, ruled, show)}[self.path]()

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
