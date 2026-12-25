"""The postings that were handed to Claude in Claude Code, and what it answered about each of them. It is one file beside the answers,
claude_reading.json.

    Handed(folder).renew(whole, marks, wanted)   after the job pages were asked: the postings that can be read, and the answers that still hold
    Handed(folder).agree(5)                      the person said yes to this many today
    Handed(folder).give(key, asked, most)        one posting goes to Claude, and never more than `most` of them on one day
    Handed(folder).answer(key, answers)          what it said about it, after the quotes were checked
    Handed(folder).read(me)                      everything that was read and still holds, for Reading.sort()

An answer holds as long as the posting and the question stay the same. So a posting that is still open tomorrow is not read again, and not paid
for again. One question has the person's own words in it: what should fill most of the day. When these change, its answer ends, and the other
answers stay. A rule in their own words needs nothing for that, because every rule is a question with a name of its own.

Nothing in this file says anything about the person. Of those words it only keeps a few letters that are other ones for other words."""
import datetime
import json
from pathlib import Path

from . import day, profile, shape

FILE = "claude_reading.json"
SHAPE = 1   # goes up when the file changes its shape
WORK = "work"   # the question with the person's own words in it, see shape.questions()


def about(me: dict) -> str:
    """A few letters that stand for that question."""
    return profile.mark(shape.work_question(me).encode("utf-8", "replace"))[:8]


class Handed:
    def __init__(self, home: Path):
        self.file, self.lock = Path(home) / FILE, profile.alone(home)

    def _load(self) -> dict:
        today = day.now().date().isoformat()
        try:
            there = json.loads(self.file.read_bytes())
            there = there if there["shape"] == SHAPE and isinstance(there["jobs"], dict) else {}
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            there = {}   # nothing of the person is lost. The next morning list starts over
        if there.get("day") != today:   # a yes is for one day
            there |= {"day": today, "agreed": 0, "given": []}
        return {"shape": SHAPE, "jobs": {}} | there

    def _keep(self, there: dict) -> None:
        profile.put(json.dumps(there, ensure_ascii=False).encode("utf-8", "replace"), self.file)

    def renew(self, whole: dict, marks: dict, wanted) -> None:
        """`whole` has the postings as they came in now, `marks` the version of every posting in the last reading, and `wanted` the keys of
        the ones that can be read."""
        with self.lock:
            there, jobs = self._load(), {}
            for key, old in there["jobs"].items():
                if old["mark"] == marks.get(key) and (old["answers"] or key in wanted):
                    jobs[key] = old
            for key in wanted:
                if key not in jobs and key in whole:
                    jobs[key] = {"mark": day.mark(whole[key]), "job": whole[key], "answers": None}
            self._keep(there | {"jobs": jobs})

    def jobs(self, me: dict) -> dict:
        """Every posting that is here, each with the answers that still hold for this person."""
        now = about(me)
        return {key: one | {"answers": {name: a for name, a in (one["answers"] or {}).items() if name != WORK or a.get("about") == now}}
                for key, one in self._load()["jobs"].items()}

    def read(self, me: dict) -> dict:
        return {key: one for key, one in self.jobs(me).items() if one["answers"]}

    def one(self, key: str, me: dict) -> dict | None:
        return self.jobs(me).get(key)

    def agreed(self) -> int:
        """How many the person said yes to today."""
        return self._load()["agreed"]

    def given(self) -> list[str]:
        """The postings that were handed over today, each once and in that order."""
        return list(dict.fromkeys(key for key, _ in self._load()["given"]))

    def times(self) -> int:
        """How often a posting was handed over today. One that has to be read again for a new question counts again."""
        return len(self._load()["given"])

    def has(self, key: str, asked: str) -> bool:
        """Was this posting handed over today with these questions?"""
        return [key, asked] in self._load()["given"]

    def agree(self, many: int) -> None:
        with self.lock:
            self._keep(self._load() | {"agreed": many})

    def give(self, key: str, asked: str, most: int, me: dict) -> dict | None:
        """The posting, or None when that would be more than was agreed. `asked` stands for the questions that go with it. The same posting
        with the same questions does not count twice."""
        with self.lock:
            there = self._load()
            if key not in there["jobs"]:
                return None
            if [key, asked] not in there["given"]:
                if len(there["given"]) >= most:
                    return None
                there["given"] = [*there["given"], [key, asked]]
            there["jobs"][key]["about"] = about(me)   # the answer that comes back is about these words, also when they change until then
            self._keep(there)
            return there["jobs"][key]

    def answer(self, key: str, answers: dict) -> None:
        with self.lock:
            there = self._load()
            one = there["jobs"][key]
            if WORK in answers:
                answers = answers | {WORK: answers[WORK] | {"about": one.get("about", "")}}
            one["answers"] = (one["answers"] or {}) | answers
            self._keep(there)
