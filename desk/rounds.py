"""One round: the AI somebody picked reads some postings, one after the other or a few at once, and nobody has to wait for it. The money, Stop and how far it is are
in here. There are three kinds of rounds, "Try your AI" with the invented postings (tryout.py), the real ones (postings.py), and the scout, which asks one question and lets
the AI search the web for it (scout.py). This is the only place where any of them asks.

A kind says which posting is next, writes down that it goes out, and hears what came back:

    _next(round)                       the next Question, or None when there is none right now
    _out(round, question)              it goes out now. False when it may not, and then the round ends
    _heard(round, question, ...)       what was said, and the answers out of it that can be used
    _ended(round)                      the last one is done

The first question goes alone. When something is wrong with this AI, it was only one. A trouble that would stay ends the round at once, and so do three postings in a
row without an answer that can be used.

Who pays for every posting sees first what a round can cost at most. Before each question its highest cost is set aside from "Dollars a day, at most", and what it did
not use comes back afterwards, so more than that is never spent. On a plan nobody gets a bill, so no dollars are shown there, also when the program names some."""
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import ai, boards, profile, reader, shape
from .ai import Stop
from .day import NAMES, many
from .pay import money

IN_A_ROW = 3         # so many postings without an answer, one after the other, and it stops by itself
A_WORD = 0.75        # of a token, roughly, in English
WHOSE = {"code": "your Claude plan", "codex": "your ChatGPT plan"}
YOU = "You stopped it."
LIMIT = "Your limit for today is reached, so the desk stopped there."
NO_PRICE = "The desk does not know any more what this model costs, so it stopped."


@dataclass(frozen=True)
class Question:
    """One posting that goes to an AI, or the question of the scout. `check` makes the answers that count out of a reply, and raises ValueError when it is none."""
    ask: dict
    words: str
    check: Callable[[str], dict]
    about: object = None   # what its own kind of round wants to know again when the answer is there
    fixed: str = reader.RULES
    form: dict | None = None   # of the answer. Without one it is the form for the questions in `ask`
    search: bool = False       # may it search the web for this one?

    @property
    def shape(self) -> dict:
        return reader.form(self.ask) if self.form is None else self.form


def dollars(amount: float) -> str:
    return money(round(amount + 0.0049, 2), "USD") if amount >= 0.01 else "less than $0.01"


def about(count: float) -> int:
    """55,321 is about 55,000."""
    return round(count, -3 if count >= 10_000 else -2) if count >= 1_000 else round(count)


def name(which: str) -> str:
    return shape.first_up(NAMES[which])


def took(seconds: float) -> str:
    whole = round(seconds)
    if whole < 1:
        return "less than a second"
    parts = [many(whole // 60, "minute")] if whole >= 60 else []
    return shape.join([*parts, *([many(whole % 60, "second")] if whole % 60 or not parts else [])])


def highest(rate: tuple, one: Question) -> float:
    return ai.highest_search(rate, one.fixed, one.words) if one.search else ai.highest(rate, one.fixed, one.words, one.shape)


def usual(which: str, one: Question) -> tuple[float, float]:
    return ai.usual_search(which, one.fixed + one.words) if one.search else ai.usual(which, one.fixed + one.words)


def usual_tokens(which: str, some: list[Question]) -> int:
    """Roughly, going in and coming out, with what this AI adds to every question. See ai.usual()."""
    return round(sum(sum(usual(which, one)) for one in some))


class Round:
    """`all` is how many postings there are at most, and `limit` the dollars a day."""

    def __init__(self, which: str, limit: float, all_: int):
        self.which, self.limit, self.all, self.stop, self.changed = which, limit, all_, Stop(), threading.Condition()
        self.busy, self.row, self.done, self.begun, self.took, self.over = 0, 0, 0, time.monotonic(), 0.0, False
        self.model, self.used, self.dollars, self.told = ai.model(which) if ai.KINDS[which].pays == "use" else "", [0, 0], 0.0, True
        self.problem, self.stopped, self.thread = "", YOU, None   # `stopped` is what is said when somebody presses Stop


class Rounds:
    """One kind of round in one person's folder. At most one of it runs at a time."""
    ONE, NOTHING, TO_DO = "posting", "it reads nothing", " to try it"   # what one question is about, what a limit of $0 means for it, and what a higher one would be for

    def __init__(self, home: Path):
        self.home, self.lock, self.round = Path(home), threading.Lock(), None

    @property
    def runs(self) -> bool:
        return bool(self.round and not self.round.over)

    def _next(self, round_: Round) -> Question | None:
        raise NotImplementedError

    def _out(self, round_: Round, one: Question) -> bool:
        return True

    def _heard(self, round_: Round, one: Question, said: ai.Said, answers: dict | None) -> None:
        raise NotImplementedError

    def _ended(self, round_: Round) -> None:
        pass

    # ------------------------------------------------------------ the money
    def _spent(self) -> float:
        try:
            with profile.alone(self.home):
                return float(reader.spent_today(self.home))
        except (OSError, ValueError, TypeError, AttributeError):
            return float("inf")   # nobody knows what was spent, so nothing more is

    def _set_aside(self, round_: Round, most: float) -> bool:
        """Takes the highest cost of one question out of the day's limit. False when it does not fit any more."""
        try:
            with profile.alone(self.home):
                if float(reader.spent_today(self.home)) + most > round_.limit:
                    return False
                reader.add_spending(most, self.home)
                return True
        except (OSError, ValueError, TypeError, AttributeError):
            round_.problem = "The desk can't read or write down what was spent today, in spending.json, so it asked nobody."
            return False

    def _give_back(self, amount: float) -> None:
        try:
            with profile.alone(self.home):
                reader.add_spending(-amount, self.home)
        except (OSError, ValueError, TypeError, AttributeError):
            pass   # then the day has a little less to spend, and never more

    # ------------------------------------------------------------ the reading
    def _begin(self, round_: Round) -> None:
        self.round = round_
        round_.thread = threading.Thread(target=self._run, args=(round_,), daemon=True)
        round_.thread.start()

    def stop(self) -> None:
        if self.round:
            self.round.stop()

    def close(self) -> None:
        """The desk is being closed. Whatever was started ends with it, and nobody waits for longer than this takes."""
        self.stop()
        if self.round and self.round.thread:
            self.round.thread.join(15)

    def _run(self, round_: Round) -> None:
        try:
            round_.problem = ai.signed_in(round_.which, round_.stop)
            if not round_.problem and not round_.stop.pressed.is_set():
                self._read_one(round_)
                some = [threading.Thread(target=self._read_on, args=(round_,), daemon=True) for _ in range(ai.KINDS[round_.which].at_once)]
                for one in some:
                    one.start()
                for one in some:
                    one.join()
        except Exception as problem:
            self._broke(round_, problem)
        finally:
            if round_.stop.pressed.is_set():
                round_.problem = round_.stopped
            round_.took = time.monotonic() - round_.begun
            try:
                self._ended(round_)
            finally:
                round_.over = True

    def _read_on(self, round_: Round) -> None:
        try:
            while self._read_one(round_):
                pass
        except Exception as problem:
            self._broke(round_, problem)

    @staticmethod
    def _broke(round_: Round, problem: Exception) -> None:
        boards.unthought(problem)
        round_.problem = "Something went wrong in the desk. The window you started it from says where."

    def _read_one(self, round_: Round) -> bool:
        """The next posting. False when there is none, or when the round is to end."""
        paid, most, rate = ai.KINDS[round_.which].pays == "use", 0.0, ai.price(round_.which)
        with round_.changed:
            while True:
                one = None if round_.stop.pressed.is_set() or round_.problem else self._next(round_)
                if round_.stop.pressed.is_set() or round_.problem:
                    round_.changed.notify_all()
                    return False
                if one:
                    if paid and rate is None:
                        round_.problem = NO_PRICE
                        continue
                    most = highest(rate, one) if paid else 0.0
                    if not paid or self._set_aside(round_, most):
                        break
                if not round_.busy:   # nobody is at work who could give something back, or make room for another one
                    round_.problem = round_.problem or (LIMIT if one else "")
                    round_.changed.notify_all()
                    return False
                round_.changed.wait(0.5)
            if not self._out(round_, one):
                self._give_back(most)
                round_.changed.notify_all()
                return False
            round_.busy += 1
        said, answers, wrong = None, None, ""
        try:
            said = ai.ask(round_.which, one.fixed, one.words, one.shape, stop=round_.stop, search=one.search)
            wrong = said.problem
            if said.text:
                try:
                    answers = one.check(said.text)
                except ValueError:
                    wrong = wrong or f"{name(round_.which)} did not answer in the form that was asked for."
        finally:
            cost = most
            if paid and said and said.used is not None:   # without a number for it, the highest cost stays set aside
                cost = ai.cost(rate, said.used) + said.extra
                self._give_back(most - cost)
            with round_.changed:
                round_.busy -= 1
                round_.dollars += cost
                if said and not (round_.stop.pressed.is_set() and not said.text):   # one that was cut off in the middle counts for nothing
                    self._heard(round_, one, said, answers)   # first, so that nothing counts as done before it is written down
                    self._count(round_, said, answers, wrong)
                round_.changed.notify_all()
        return not round_.problem

    @staticmethod
    def _count(round_: Round, said: ai.Said, answers: dict | None, wrong: str) -> None:
        round_.done += 1
        round_.told = round_.told and said.used is not None
        round_.used = [before + now for before, now in zip(round_.used, said.used or (0, 0))]
        round_.model = said.model or round_.model
        round_.row = 0 if answers is not None else round_.row + 1
        if said.over and not round_.problem:
            round_.problem = wrong
        elif round_.row >= IN_A_ROW and not round_.problem:
            round_.problem = f"{wrong} That was the {('first', 'second', 'third', 'fourth')[IN_A_ROW - 1]} posting in a row without an answer it can use, so the desk stopped."

    # ------------------------------------------------------------ in words
    def _in_the_way(self, setting: dict, first: Question | None, there: bool = True) -> str:
        """Why it can't start, and what to do about it. `there` is for the page called Set up, where the limit stands right above."""
        which = setting["model"]
        lacks = ai.lacks(which)
        if lacks or ai.KINDS[which].pays != "use":
            return lacks
        rate, limit, where = ai.price(which), setting["most_per_day"], ("above", self.TO_DO) if there else ("in Set up", "")
        if rate is None:
            model = ai.model(which)
            return (f"The desk does not know what {model} costs, so it can't keep to your limit and does not start. " + (
                "Pick a model in .env whose price it knows, behind JOBDESK_MODEL=: " + shape.join(reader.PRICES, "or") + "." if which == "claude" else
                "Put its price into .env, behind JOBDESK_AI_PRICE=, as dollars for a million tokens in and out, like 2.50, 10."))
        if not limit:
            return f"With a limit of $0 a day {self.NOTHING}. Raise the limit {where[0]}{where[1]}."
        most, spent = highest(rate, first) if first else 0.0, self._spent()
        if spent == float("inf"):
            return "The desk can't read what was spent today, in spending.json, so it does not start. Take that file away, or wait until tomorrow."
        if spent + most > limit:
            return (f"Your limit of {money(limit, 'USD')} a day is used up for today. Raise it {where[0]}, or try tomorrow." if spent else
                    f"One {self.ONE} can cost up to {dollars(most)}, and your limit is {money(limit, 'USD')} a day. Raise the limit {where[0]}{where[1]}.")
        return ""

    def _what_it_uses(self, setting: dict, some: list[Question], lacks: str) -> str:
        """What reading these takes, and who pays."""
        which, tokens = setting["model"], usual_tokens(setting["model"], some)
        words = tokens * A_WORD
        much = f"It reads and writes about {about(tokens):,} tokens, which is roughly {round(words, -3 if words >= 1_500 else -2):,.0f} words"
        if which in WHOSE:
            return (f"{much}, and that counts toward {WHOSE[which]}. {ai.HOW_MEASURED[which]} The desk can't see how much of your plan that is. You pay nothing on top, unless you have allowed paid "
                    "usage there.")
        if which == "local":
            return f"{much}. That costs nothing, and it can take a while on this computer."
        rate = ai.price(which)
        if rate is None:
            return f"{much}. You pay for that."
        most, usually = sum(highest(rate, one) for one in some), sum(ai.cost(rate, usual(which, one)) for one in some)
        limit, all_ = setting["most_per_day"], "it" if len(some) == 1 else "all of them"
        left = max(0.0, limit - self._spent())
        if lacks:
            return f"{much}. You pay for that, usually about {dollars(usually)} and at most {dollars(most)} for {all_}."
        if most <= left:
            return f"{much}. You pay for that: at most {dollars(most)}, and usually about {dollars(usually)}."
        return (f"{much}. You pay for that: at most {money(int(left * 100) / 100, 'USD')}, because that is what is left of your limit today. {shape.first_up(all_)} would usually cost "
                f"about {dollars(usually)}, and the desk stops before it gets over your limit.")

    @staticmethod
    def _box(title: str, **more) -> dict:
        """What the page shows about a round, and nothing in it yet."""
        return {"title": title, "reads": False, "about": [], "lacks": "", "problem": "", "press": "", "stop": "", "ending": False, "far": "", "share": None, "result": None} | more

    def _while_it_reads(self, title: str) -> dict:
        round_ = self.round
        ending = round_.stop.pressed.is_set()
        far = "It is ending." if ending else f"{name(round_.which)} is reading. {round_.done:,} of {many(round_.all, 'posting')} done." if round_.done or round_.busy else (
            f"The desk is starting {NAMES[round_.which]}.")
        return self._box(title, reads=True, about=["You can go on using the page. Closing the desk ends it too."], stop="Stop", ending=ending, far=far, share=round_.done / round_.all)

    @staticmethod
    def _used(tokens: float, told: bool, spent: float | None) -> str:
        words = f"{'About' if told else 'At least'} {about(tokens):,} tokens" if tokens else "It did not say"
        return words if spent is None else f"{words}, {dollars(spent)}"
