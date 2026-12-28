"""The AI somebody picked in Set up reads the real postings that are on Today, and quotes them. The desk checks every quote and decides, see shape.decide().

    Postings(desk).box(me, jobs, own)       what Today shows about it: how many there are to read and what that takes, how far it is, or how it went
    Postings(desk).start(5, "codex")        a press on "Read 5 postings". It is a yes to this number and to this AI, and to nothing else
    Postings(desk).after_a_press(me)        after "Get the open jobs" or "Look now". It begins by itself when the person allowed that many in Set up
    Postings(desk).by_itself(me, end)       a look with nobody there. It reads as many as were allowed for that, and that is a number of its own
    Postings(desk).stop()                   ends it, and with it whatever is left of the yes. close() does the same when the desk is closed

A plan is used, and money is spent, only for a number the person has said yes to. So every question goes through Handed.give(), which counts them in the file, for
this window and for every other one, and a yes ends with the day. Only one of them reads at a time, also when the page and a look by itself begin at the same moment.

Which postings go out, in which order and with which questions comes from what a reader may know, see toread.py. The page and its numbers are for the person alone.
Each answer is kept as soon as it is there. So a Stop, a crash or a closed desk loses the postings that were being read at that moment and no others."""
import contextlib
import threading
import time

from . import ai, handed, rounds, shape, sites, toread, turns
from .day import NAMES, many
from .rounds import LIMIT, YOU, Question

SOMEBODY = "Another window of the desk, or a look by itself, is reading right now. Load this page again in a moment."
THEN = "Another window of the desk was reading at that moment."   # the same, for somebody who hears of it later
OTHER_ANSWERS = "Your answers in Set up have changed, so the desk stopped there."
USED_UP = "The desk stopped there, because the number you said yes to is used up for today."
NOT_WRITTEN = "The desk can't write your yes down in claude_reading.json, so nothing was read."
TIME_IS_OVER = "The half hour for a look by itself was over."
ALL_OF_IT = "The number you allowed for a look by itself was used up for that day."
NO_KEY = "Its key is not in the file .env, and a look by itself only takes it from there."
PRESS = "Get the open jobs"   # the button that asks for them


class _Round(rounds.Round):
    """`most` is how many postings may go out in it, and `todo` how many there are right now. `yes` is what the person has just said yes to. A round that begins by
    itself has none."""

    def __init__(self, me: dict, todo: int, most: int, place: str = handed.PAGE, yes: int = 0):
        super().__init__(me["reader"]["model"], me["reader"]["most_per_day"], min(todo, most))
        self.most, self.place, self.yes, self.out, self.read, self.me, self.seen, self.queue = most, place, yes, [], 0, me, None, []


class Postings(rounds.Rounds):
    def __init__(self, desk):
        super().__init__(desk.file.parent)
        self.desk, self.to_read, self.handed = desk, desk.to_read, desk.handed
        self.turn, self.note = turns.shared(f"reading in {turns.of(self.home)}"), ""   # `note` is why a press did not begin anything

    # ------------------------------------------------------------ which postings
    def _me(self) -> dict | None:
        saved, me, broken = self.desk.on_disk()
        return None if saved is None or broken else me

    def _questions(self, me: dict, todo: list[dict]) -> list[Question]:
        def one(key: str, ask: dict, job: dict) -> Question:
            return Question(ask, toread.words(ask, job), lambda text: self.to_read.check(ask, job, text), key)

        return [one(key, *what) for key, what in self.to_read.open(me, *(v["key"] for v in todo)).items()]

    def _next(self, round_: _Round) -> Question | None:
        """The list is made again after every answer and after every change of the person, and it goes by the answers of now. When a posting rules its job out, the next job takes
        its place."""
        if len(round_.out) >= round_.most:
            return None
        me = self._me()
        if not me or me["reader"]["model"] != round_.which:   # a yes is for one AI
            round_.problem = OTHER_ANSWERS
            return None
        round_.me, round_.limit, seen = me, me["reader"]["most_per_day"], (round_.done, me, self._files())
        if seen != round_.seen:
            round_.seen, round_.queue = seen, [v for v in self.to_read.next(me, self.desk.jobs_for_a_reader(me)) if v["key"] not in round_.out]
            round_.all = max(1, min(round_.most, len(round_.out) + len(round_.queue)))
        return next(iter(self._questions(me, [v for v in round_.queue if v["key"] not in round_.out][:1])), None)

    def _files(self) -> list:
        """The files beside the answers that decide what is on the list."""
        some = (self.desk.tracker.file, self.desk.memory.rules.files[False], self.desk.reading.file, self.desk.looking.file)
        return [(one.stat().st_mtime_ns, one.stat().st_size) if one.exists() else None for one in some]

    def _out(self, round_: _Round, one: Question) -> bool:
        me, itself = round_.me, round_.place == handed.ITSELF
        if not self.handed.give(one.about, self.to_read.asked(one.ask), me, round_.place, round_.which, me["reader"]["without_asking"],
                                shape.reads_by_itself(me) if itself else 0):
            round_.problem = USED_UP
            return False
        round_.out.append(one.about)
        return True

    def _heard(self, round_: _Round, one: Question, said: ai.Said, answers: dict | None) -> None:
        if answers is not None:
            self.handed.answer(one.about, answers, round_.place, (round_.which, said.model[:200]))
            round_.read += 1

    def _ended(self, round_: _Round) -> None:
        """The log and the report of the day say what was read."""
        if round_.read and round_.place == handed.PAGE and (me := self._me()):
            self.desk._leave_behind(me, True, [], None)

    def _run(self, round_: _Round) -> None:
        if not self.turn.take(3):
            round_.problem, round_.over = SOMEBODY, True
            return
        try:
            try:
                if round_.yes:
                    self.handed.agree(round_.yes, round_.which, more=True)
            except OSError:
                round_.problem = NOT_WRITTEN
                return
            super()._run(round_)
            if round_.stop.pressed.is_set() and round_.place == handed.PAGE:
                with contextlib.suppress(OSError):
                    self.handed.agree(0, round_.which, more=True)   # nothing more than what went out already
        finally:
            round_.over = True
            self.turn.give()

    # ------------------------------------------------------------ how it begins
    def start(self, count: int, which: str) -> None:
        """Somebody has seen a number and an AI on the page and said yes to them. When there is another number to read by now, or another AI was picked, nothing begins, and the page
        shows the new one."""
        with self.lock:
            me = self._me()
            if self.runs or not me or which not in ai.KINDS:
                return
            todo, self.note = self.to_read.next(me, self.desk.jobs_for_a_reader(me)), ""
            if me["reader"]["model"] != which or len(todo) != count or not todo:
                self.note = "Nothing was read, because this has changed since the page was opened. Look at it once more." if todo else ""
            elif not self._lacks(me, todo):
                self._begin(_Round(me, count, count, yes=count))

    def after_a_press(self, me: dict) -> None:
        """The person pressed a button that asks for open jobs, and said in Set up that so many a day need no question."""
        free, which = me["reader"]["without_asking"], me["reader"]["model"]
        with self.lock:
            self.note = ""
            if self.runs or not free or which not in ai.KINDS:
                return
            todo, out = self.to_read.next(me, self.desk.jobs_for_a_reader(me)), self.handed.times()
            if todo and out + len(todo) <= free and not self._lacks(me, todo):
                self._begin(_Round(me, len(todo), free - out))

    def by_itself(self, me: dict, end: float) -> dict:
        """What came of it, for look_for_me.json. `end` is when it has to be over, on the clock of time.monotonic()."""
        which, most = me["reader"]["model"], shape.reads_by_itself(me)
        if not most:
            return {}
        said, left = {"which": which, "read": 0, "why": ""}, most - self.handed.times(handed.ITSELF)
        todo = self.to_read.next(me, self.desk.jobs_for_a_reader(me))
        if not todo:
            return said
        if left < 1:
            return said | {"why": ALL_OF_IT}
        if not ai.in_the_file(which):
            return said | {"why": NO_KEY}
        if lacks := self._lacks(me, todo):
            return said | {"why": self._for_later(lacks)}
        round_ = self.round = _Round(me, len(todo), left, handed.ITSELF)
        round_.stopped = TIME_IS_OVER
        clock = threading.Timer(min(86_400, max(0, end - time.monotonic())), round_.stop)
        clock.daemon = True
        clock.start()
        self._run(round_)
        clock.cancel()
        return said | {"read": round_.read, "why": self._for_later(round_.problem)}

    # ------------------------------------------------------------ in words
    @staticmethod
    def _for_later(words: str) -> str:
        """Why a look by itself read no more. Somebody hears of it the next morning, or days later, so nothing in it can be about right now."""
        if words in (SOMEBODY, ai.BUSY):
            return THEN
        for now, then in ((" is used up for today", " was used up for that day"), ("for today is reached", "for that day was reached"), (", or try tomorrow", "")):
            words = words.replace(now, then)
        return words

    def _lacks(self, me: dict, todo: list[dict]) -> str:
        return self._in_the_way(me["reader"], next(iter(self._questions(me, todo[:1])), None), there=False)

    def _went(self, round_: _Round) -> str:
        """How the last round went, in one line."""
        if not round_.done:
            return YOU if round_.problem == YOU else ""
        who, lost, tokens, paid = rounds.name(round_.which), round_.done - round_.read, sum(round_.used), ai.KINDS[round_.which].pays == "use"
        said = [YOU] if round_.problem == YOU else []
        if round_.read:
            said.append(f"{who} read {many(round_.read, 'posting')} in {rounds.took(round_.took)}.")
            said += [f"{many(lost, 'posting')} got no answer the desk can use."] if lost else []
        else:
            said.append(f"{who} gave no answer the desk can use for {many(lost, 'posting')}.")
        if tokens or not round_.told:   # a question that was refused has used nothing
            used = f"It used {'about' if round_.told else 'at least'} {rounds.about(tokens):,} tokens" if tokens else "It did not say how much it used"
            said.append(f"{used}{f', and that cost {rounds.dollars(round_.dollars)}' if paid else ''}.")
        return " ".join(said)

    def box(self, me: dict, jobs: dict, own: dict) -> dict | None:
        """Everything Today shows about it. `jobs` is the list a reader may know, and `own` the one with everything the person answered in it. None for somebody who
        picked nobody."""
        which = me["reader"]["model"]
        if which not in ai.KINDS:
            return None
        who, orders = rounds.name(which), self._orders(own)
        title = f"{who} reads for you"
        if self.runs:
            return self._while_it_reads(f"{rounds.name(self.round.which)} reads for you") | {"orders": orders, "count": 0, "which": self.round.which}
        round_ = self.round if self.round and self.round.which == which else None
        todo, about = self.to_read.next(me, jobs), []
        some = self._questions(me, todo)
        lacks = self._lacks(me, todo) if todo else ""
        if some:
            each = "it says" if len(some) == 1 else "each one says"
            about.append(f"There {'is' if len(some) == 1 else 'are'} {many(len(some), 'posting')} to read. {who} quotes what {each} about the work, your deal breakers and your rules, and the desk "
                         f"checks every quote.{self._other_jobs(todo, own)}")
            about.append(self._what_it_uses(me["reader"], some, lacks))
        elif missing := self.to_read.without_text(me, jobs):
            one = len(missing) == 1
            about.append(f"The desk does not have the text{'' if one else 's'} of {many(len(missing), 'job')} on this list, because {'it' if one else 'they'} did not fit, or nobody was picked to read, when it asked "
                         f'for {"it" if one else "them"}. Press "{PRESS}" once more, and then {NAMES[which]} can read {"it" if one else "them"}.')
        about += self._first_lines(own["shown"])
        over = round_ and (round_.problem == YOU or (round_.problem == LIMIT and lacks) or (round_.problem == SOMEBODY and not self.turn.taken()))   # said elsewhere, or not true any more
        problem = self.note or (round_.problem if round_ and not over else "")
        far = self._went(round_) if round_ else ""
        if not (about or problem or far or orders):
            return None
        return self._box(title, about=about, lacks=lacks, problem="" if problem == lacks else problem, far=far,
                         press=f"Read {many(len(some), 'posting')}" if some and not lacks else "") | {"orders": orders, "count": len(some), "which": which}

    def in_short(self, me: dict, jobs: dict) -> list[dict]:
        """One line for the Job board, in pieces, where the last one leads to Today. Empty when there is nothing to say."""
        which = me["reader"]["model"]
        if self.runs:
            return [{"words": f"{rounds.name(self.round.which)} is reading now. ", "to": ""}, {"words": "See how far it is on Today", "to": "#today"}]
        if which not in ai.KINDS or not (todo := self.to_read.next(me, jobs)):
            return []
        if self._lacks(me, todo):
            return [{"words": f"There {'is' if len(todo) == 1 else 'are'} {many(len(todo), 'posting')} to read on Today, and something is missing for {NAMES[which]}. ", "to": ""}, {"words": "Go to Today", "to": "#today"}]
        return [{"words": f"{rounds.name(which)} can read {many(len(todo), 'posting')} of the jobs on Today, and waits for your yes. ", "to": ""}, {"words": "Go to Today", "to": "#today"}]

    @staticmethod
    def _first_lines(shown: list[dict]) -> list[str]:
        some = toread.left_out(shown)
        if not some:
            return []
        which, one = [site for site in sites.SITES if any(v["site"] == site for v in some)], len(some) == 1
        return [f"{many(len(some), 'job')} on this list {'is' if one else 'are'} from {sites.names_of(which)}, which send{'s' if len(which) == 1 else ''} only the first lines of a posting. No AI gets "
                f"{'that one' if one else 'those'}, so open {'it' if one else 'them'} yourself."]

    @staticmethod
    def _other_jobs(todo: list[dict], own: dict) -> str:
        """What goes to an AI must not tell anything private, so it can be other jobs than the ones the person sees."""
        mine = {v["key"] for v in own["shown"] if not v["went"] and v["full"] and not v["read"]}
        if {v["key"] for v in todo} == mine:
            return ""
        return " Which ones it gets does not depend on your lowest pay, your rules about pay or your private answers, so they are not exactly the ones you see here."

    @staticmethod
    def _orders(own: dict) -> list[str]:
        """The postings that tell their reader what to do, as the AI sees it. It can be wrong about that, so the person sees the words. Nobody does what they say."""
        return [f'"{v["title"]}" at {v["employer"]} seems to tell an AI what to do: "{words}". The desk did nothing it says.' for v in own["here"]
                if v["read"] and not v["went"] and (words := toread.gives_orders(v.get("answers")))]

