"""Try your AI: the AI somebody picked in Set up reads the 27 invented postings, and the desk says how well it did.

    Tryout(folder).block(reader)     what the page shows for these answers about the reader: what a press does, how far it is, or how it went
    Tryout(folder).start(reader)     begins, and comes back at once. The reading goes on by itself
    Tryout(folder).stop()            ends it, and whatever it has started. close() does the same when the desk is closed

None of the person's answers go into it. The postings are the ones in samples, and they are read with the questions of Sam, Grace and Omar, nine each. It changes
nothing on the Job board, on Today, in the tracker or in the memory.

How it counts:

    a job landed right     when the desk, with these answers, puts it on the list where the answer key has it, and for the same reason
    an answer is right     when it is the one in the answer key, or when it tells the person the same. "No nights away" and "it does not say" are the same, because
                           neither rules the job out. "Remote" for a job on site is wrong, also when the job stays on its list. An answer without a real quote is
                           never right
    a quote is made up     when it is not in the posting. Such an answer rules nothing out

An answer that can't be used counts as not one right answer, and its job did not land. What came of it stays in your_ai.json beside the answers: which AI, which
model, which day and the numbers. No word of an answer is in there, and none is shown.

What it costs, and how a round goes on, is in rounds.py."""
import functools
import json
from pathlib import Path

from . import ROOT, ai, day, form, pay, profile, reader, rounds, shape
from .rounds import LIMIT, YOU, Question, took

FILE = "your_ai.json"
SHAPE = 1            # goes up when the file changes its shape
TITLE = "Try your AI"
PEOPLE = ("sam", "grace", "omar")


# ---------------------------------------------------------------- the 27 postings
@functools.cache
def postings() -> tuple:
    """(the person, the questions, the posting, the answers it should get, the list it belongs on, and the one it lands on when nobody reads)."""
    script, some = json.loads((ROOT / "samples" / "fake_answers.json").read_text(encoding="utf-8")), []
    for who in PEOPLE:
        there = ROOT / "samples" / who
        me, key = profile.load(there / "profile.json"), json.loads((there / "answer_key.json").read_text(encoding="utf-8"))
        ask = shape.questions(me)
        for job in json.loads((there / "postings.json").read_text(encoding="utf-8")):
            right = {name: dict(zip(("answer", "quote"), script.get(job["id"], {}).get(name, ("not stated", "")))) for name in ask}
            some.append((me, ask, job, right, key[job["id"]]["read"], key[job["id"]]["nobody"]))
    return tuple(some)


def lands(me: dict, job: dict, answers: dict | None) -> str:
    """Where the desk puts this job with these answers, the way the answer key says it: "main", "now: kind" or "out: travel"."""
    v = shape.decide(me, job, answers)
    return v["list"] + (f": {v['because']}" if v["because"] else "")


def _tells(me: dict, job: dict, name: str, given: dict):
    """What the person learns from this one answer."""
    said = given["answer"]
    if name == "place":
        there = shape.look_at_place(me, job, given if said != "not stated" else None)
        return bool(there["problem"]), bool(there["doubt"]), there["words"]
    if name == "kind":
        return {kind for kind in shape.KINDS if kind in said}
    if name == "pay":
        amount = pay.read(given["quote"], me["place"]["country"]) if said == "yes" else None
        return pay.compare(me["pay"], amount)[0] if amount else f"nothing the desk can read, and {'one' if said == 'yes' else 'none'} is named"
    if name in ("work", "permit"):   # silence is news here. About a permit, for one, the desk tells the person to ask first
        return said
    return said in shape.BREAKERS[name][2]


def right(me: dict, job: dict, name: str, given: dict, key: dict) -> bool:
    if given["answer"] == "unsure":
        return False
    same = given["answer"] == key["answer"] and name != "pay"   # a yes about pay with another amount in it is not the same answer
    mine, expected = _tells(me, job, name, given), _tells(me, job, name, key)
    if (name, given["answer"], key["answer"]) == ("place", "on site", "not stated"):   # a posting that only names a place means that place
        mine, expected = mine[:2], expected[:2]
    return same or mine == expected


def score(one: tuple, answers: dict | None) -> dict:
    """What one posting adds to the numbers. `answers` is None when there was nothing that could be used."""
    me, ask, job, key, belongs, nobody = one
    known = {"postings": 1, "questions": len(ask), "alone": int(belongs == nobody)}
    if answers is None:
        return known | {"read": 0, "landed": 0, "right": 0, "made_up": 0}
    return known | {
            "read": 1, "landed": int(lands(me, job, answers) == belongs),
            "right": sum(right(me, job, name, answers[name], key[name]) for name in ask),
            "made_up": sum(given["answer"] == "unsure" and bool(given["quote"]) and not reader.quote_is_real(given["quote"], reader.shown(job)) for given in answers.values())}


def question(one: tuple) -> Question:
    """One of them the way it goes to the AI."""
    _, ask, job, *_ = one
    return Question(ask, reader.request(ask, job), functools.partial(reader.read_reply, ask=ask, job=job), one)


# ---------------------------------------------------------------- one round
class _Round(rounds.Round):
    def __init__(self, which: str, limit: float):
        super().__init__(which, limit, len(postings()))
        self.next, self.numbers = 0, {"postings": 0, "read": 0, "landed": 0, "questions": 0, "right": 0, "made_up": 0, "alone": 0, "in": 0, "out": 0}


class Tryout(rounds.Rounds):
    """One person's desk has one, and at most one round runs in it."""

    def __init__(self, home: Path):
        super().__init__(home)
        self.file = Path(home) / FILE

    # ------------------------------------------------------------ the file
    def known(self) -> dict:
        """The last result of each AI, by the names of ai.py. Whatever is not one is left out, because somebody can have changed the file."""
        try:
            there = json.loads(profile.opened(self.file))
            return {which: one for which, one in there["results"].items() if there["shape"] == SHAPE and which in ai.KINDS and self._whole(one)}
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            return {}

    @staticmethod
    def _whole(one) -> bool:
        numbers = ("postings", "read", "landed", "questions", "right", "made_up", "alone", "in", "out", "seconds")
        return (isinstance(one, dict) and all(isinstance(one.get(name), (int, float)) and not isinstance(one[name], bool) and 0 <= one[name] < 1e12 for name in numbers)
                and 0 < one["postings"] <= len(postings()) and all(isinstance(one.get(name), str) for name in ("day", "model")))

    def _keep(self, which: str, result: dict) -> None:
        """When it can't be written, the page forgets it when the desk is closed, and nothing else is wrong."""
        try:
            with profile.alone(self.home):
                profile.put(json.dumps({"shape": SHAPE, "results": self.known() | {which: result}}, ensure_ascii=False, indent=1).encode("utf-8", "replace"), self.file)
        except OSError:
            pass

    # ------------------------------------------------------------ the reading
    def start(self, setting: dict) -> dict:
        with self.lock:
            if not self.runs and setting["model"] in ai.KINDS and not self._lacks(setting):
                self._begin(_Round(setting["model"], setting["most_per_day"]))
        return self.block(setting)

    def _next(self, round_: _Round) -> Question | None:
        return question(postings()[round_.next]) if round_.next < round_.all else None

    def _out(self, round_: _Round, one: Question) -> bool:
        round_.next += 1
        return True

    def _heard(self, round_: _Round, one: Question, said: ai.Said, answers: dict | None) -> None:
        if said.text or not said.over:   # nobody signed in, or the limit of the plan reached: that says nothing about how it reads
            for name, count in score(one.about, answers).items():
                round_.numbers[name] += count

    def _ended(self, round_: _Round) -> None:
        if result := self._result(round_):
            self._keep(round_.which, result)

    def _result(self, round_: _Round) -> dict | None:
        if not round_.numbers["postings"]:
            return None
        paid = {"dollars": round(round_.dollars, 4)} if ai.KINDS[round_.which].pays == "use" else {}
        return {**round_.numbers, "in": round_.used[0], "out": round_.used[1], "model": round_.model[:200], "day": day.now().date().isoformat(), "seconds": round(round_.took, 1),
                "told": round_.told, **paid}

    # ------------------------------------------------------------ in words
    def _lacks(self, setting: dict) -> str:
        return self._in_the_way(setting, question(postings()[0]))

    def block(self, setting: dict, wrong: str = "") -> dict:
        """Everything the page shows under "Who reads the postings". Empty for somebody who wants no AI. `wrong` is about an answer in the form that the desk can't
        use, and then there is nothing to press."""
        round_ = self.round
        if self.runs:
            return self._while_it_reads(TITLE)
        which = setting["model"]
        if which not in ai.KINDS:
            return {}
        if wrong:
            return self._box(TITLE, lacks=wrong)
        lacks, some = self._lacks(setting), [question(one) for one in postings()]
        problem = round_.problem if round_ and round_.which == which and not (round_.problem == LIMIT and lacks) else ""
        kept, stopped = self.known().get(which), problem == YOU   # that is no trouble, so it does not look like one
        return self._box(TITLE, about=[
            f"{rounds.name(which)} reads {len(some)} invented postings, and the desk says how many jobs landed where they belong. None of your answers go with them, and nothing changes on your lists.",
            self._what_it_uses(setting, some, lacks)], lacks=lacks, problem="" if stopped or problem == lacks else problem,
            press="" if lacks else "Try it again" if kept else "Try it", far=YOU if stopped else "", result=self._in_words(which, kept) if kept else None)

    @staticmethod
    def _in_words(which: str, one: dict) -> dict:
        asked, whole = int(one["postings"]), one["postings"] == len(postings())
        lost, each, spent = asked - int(one["read"]), took(one["seconds"] / asked), one.get("dollars")
        used = rounds.Rounds._used(one["in"] + one["out"], one.get("told"), spent if isinstance(spent, (int, float)) else None)
        try:
            when = day.on(day.datetime.date.fromisoformat(one["day"]))
        except ValueError:
            when = "a day the desk can't read"
        by = f"{form.READERS[which].partition(',')[0]}{' with ' + one['model'] if one['model'] else ''}, on {when}."
        rows = [["Jobs that landed where they belong", f"{int(one['landed'])} of {asked}", f"With nobody reading it would be {int(one['alone'])}."],
                ["Answers that were right", f"{int(one['right'])} of {int(one['questions'])}", ""],
                ["Quotes that are not in the posting", str(int(one["made_up"])), "They rule nothing out." if one["made_up"] else ""]]
        rows += [["Postings without an answer it can use", str(lost), ""]] if lost else []
        rows += [["Time", shape.first_up(took(one["seconds"])), f"{shape.first_up(each)} for each posting." if asked > 1 else ""], ["Used", used, ""]]
        return {"by": by, "rows": rows, "note": "" if whole else f"It read only {asked} of the {len(postings())} postings."}
