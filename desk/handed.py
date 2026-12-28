"""The postings an AI can read for the person, what they said yes to today, and what was answered about each posting. It is one file beside the answers,
claude_reading.json. It has this name because Claude Code was the first that read.

    Handed(folder).renew(whole, marks, wanted)       after the job pages were asked: the postings that can be read, and the answers that still hold
    Handed(folder).agree(5, "code")                  the person said yes to this many today, for this AI
    Handed(folder).give(key, asked, place, ...)      one posting goes out, and never more of them on one day than was allowed
    Handed(folder).answer(key, answers, place, by)   what was said about it, after the quotes were checked
    Handed(folder).read(me)                          everything that was read and still holds, for Reading.sort()

Everything that leads to a question goes through give(), whoever asks: the page, a look by itself, or a chat in Claude Code or in Codex. It counts and writes down in one
go, with nobody else in the file, so two windows and two programs share one number. A yes is for one day and for one AI.

An answer holds as long as the posting and the question stay the same. So a posting that is still open tomorrow is not read again, and not paid for again. When the
person changes their own words for what should fill most of the day, or when the desk asks something in other words, that answer ends and the others stay. A rule
in their own words needs nothing for that, because every rule is a question with a name of its own.

Nothing in this file says anything about the person. Of their words it only keeps a few letters that are other ones for other words."""
import json
from pathlib import Path

from . import day, profile, shape

FILE = "claude_reading.json"
SHAPE = 2   # goes up when the file changes its shape, or when no answer in it may count any more
WORK = "work"   # the question with the person's own words in it, see shape.questions()
CHAT, PAGE, ITSELF = "chat", "page", "by itself"   # where somebody reads: Claude Code with this folder open, the desk's page, and a look with nobody there
CODEX_CHAT = "chat in codex"       # Codex with this folder open, see tools.py
CHATS = (CHAT, CODEX_CHAT)
_POSTING = {"title", "text", "employer", "location", "employment_type", "pay", "stated"}   # what a reader gets of one


def about(me: dict) -> dict:
    """A few letters that stand for each question a reader gets about this person's jobs, as they are now."""
    return {name: profile.mark(words.encode("utf-8", "replace"))[:8] for name, (words, _) in shape.questions(shape.for_a_reader(me)).items()}


class Handed:
    def __init__(self, home: Path):
        self.file, self.lock = Path(home) / FILE, profile.alone(home)

    def _load(self) -> dict:
        today = day.now().date().isoformat()
        try:
            there = json.loads(profile.opened(self.file))
            there = there if there["shape"] == SHAPE and self._whole(there) else {}
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            there = {}   # nothing of the person is lost. The next morning list starts over
        if there.get("day") != today:   # a yes is for one day
            there |= {"day": today, "agreed": {}, "given": []}
        return {"shape": SHAPE, "jobs": {}} | there

    @staticmethod
    def _whole(there: dict) -> bool:
        """Is it the file the way the desk writes it? Somebody can have changed it by hand. A half of it is no yes, and the page has to open anyway."""
        def posting(one: dict) -> bool:
            return isinstance(one["mark"], str) and _POSTING <= set(one["job"]) and (one["answers"] is None or all({"answer", "quote"} <= set(a) for a in one["answers"].values()))

        return (all(map(posting, there["jobs"].values())) and all(type(many) is int for many in there["agreed"].values()) and isinstance(there["given"], list)
                and all({"key", "asked", "place", "which"} <= set(one) for one in there["given"]))

    def _keep(self, there: dict) -> None:
        profile.put(json.dumps(there, ensure_ascii=False).encode("utf-8", "replace"), self.file)

    # ------------------------------------------------------------ the postings
    def renew(self, whole: dict, marks: dict, wanted) -> None:
        """`whole` has the postings as they came in now, `marks` the version of every posting in the last reading, and `wanted` the keys of
        the ones that can be read. The first lines of a posting are none, see sites.py."""
        with self.lock:
            there, jobs = self._load(), {}
            for key, old in there["jobs"].items():
                if old["mark"] == marks.get(key) and (old["answers"] or key in wanted):
                    jobs[key] = old
            for key in wanted:
                if key not in jobs and key in whole and whole[key].get("full", True):
                    jobs[key] = {"mark": day.mark(whole[key]), "job": whole[key], "answers": None}
            self._keep(there | {"jobs": jobs})

    def forget(self) -> None:
        """The person picked nobody to read. What was read stays, because it still tells them something, and every other text goes."""
        with self.lock:
            if self.file.exists():
                there = self._load()
                self._keep(there | {"jobs": {key: one for key, one in there["jobs"].items() if one["answers"]}})

    def jobs(self, me: dict) -> dict:
        """Every posting that is here, each with the answers that still hold for this person."""
        now = about(me)
        return {key: one | {"answers": {name: a for name, a in (one["answers"] or {}).items() if (name not in now and name != WORK) or a.get("about") == now.get(name)}}
                for key, one in self._load()["jobs"].items()}

    def read(self, me: dict) -> dict:
        return {key: one for key, one in self.jobs(me).items() if one["answers"]}

    def one(self, key: str, me: dict) -> dict | None:
        return self.jobs(me).get(key)

    # ------------------------------------------------------------ the number the person said yes to
    def agreed(self, which: str = "code") -> int:
        """How many the person said yes to today, for this AI."""
        return self._load()["agreed"].get(which, 0)

    def agree(self, many: int, which: str = "code", more: bool = False) -> None:
        """`more` is for a yes to so many besides the ones that went out already."""
        with self.lock:
            there = self._load()
            self._keep(there | {"agreed": there["agreed"] | {which: many + len(there["given"]) * more}})

    def given(self, place: str = CHAT) -> list[str]:
        """The postings that went out today in this place, each once and in that order."""
        return list(dict.fromkeys(one["key"] for one in self._load()["given"] if one["place"] == place))

    def times(self, place: str = "") -> int:
        """How often a posting went out today, everywhere or in one place. One that has to be read again for a new question counts again."""
        return sum(place in ("", one["place"]) for one in self._load()["given"])

    def has(self, key: str, asked: str, place: str = CHAT) -> bool:
        """Was this posting handed to this chat today with these questions?"""
        return any((one["key"], one["asked"], one["place"]) == (key, asked, place) for one in self._load()["given"])

    def give(self, key: str, asked: str, me: dict, place: str = CHAT, which: str = "code", free: int = 0, alone: int = 0) -> dict | None:
        """The posting, or None when that would be more than the person allowed. `asked` stands for the questions that go with it, and `free` is the number that needs
        no yes. A look by itself only has the number that was allowed for it, which is `alone`. A chat can be shown the same posting twice, and that counts
        once. For every other AI each time is a question of its own, so it counts each time."""
        with self.lock:
            there = self._load()
            if key not in there["jobs"]:
                return None
            if place not in CHATS or not self.has(key, asked, place):
                out, most = (self.times(ITSELF), alone) if place == ITSELF else (self.times(), max(free, there["agreed"].get(which, 0)))
                if out >= most:
                    return None
                there["given"] = [*there["given"], {"key": key, "asked": asked, "place": place, "which": which}]
            there["jobs"][key]["about"] = about(me)   # the answer that comes back is about these words, also when they change until then
            self._keep(there)
            return there["jobs"][key]

    # ------------------------------------------------------------ the answers
    def answer(self, key: str, answers: dict, place: str = CHAT, by: tuple = (CHAT, "")) -> None:
        """`by` says who read it: which AI, and the name of its model when that is known."""
        with self.lock:
            there = self._load()
            one = there["jobs"].get(key)
            if not one:   # it was taken off its job page in the meantime
                return
            asked = one.get("about", {})
            one["answers"] = (one["answers"] or {}) | {name: a | {"by": list(by)} | ({"about": asked[name]} if name in asked else {}) for name, a in answers.items()}
            last = next((one for one in reversed(there["given"]) if (one["key"], one["place"]) == (key, place)), None)
            if last:
                last["done"] = True
            self._keep(there)

    def who_read(self) -> dict:
        """{who: how many postings}, today. A chat counts what it was shown, and everybody else what they answered."""
        found = {}
        for one in self._load()["given"]:
            if one["place"] in CHATS or one.get("done"):
                found.setdefault(CHAT if one["place"] == CHAT else one["which"], set()).add(one["key"])
        return {who: len(keys) for who, keys in found.items()}
