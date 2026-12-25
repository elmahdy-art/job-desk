"""The list of towns: where each one is, and which one is meant when several share a name. It is read from towns.txt, beside this
file. Nothing is looked up online.

    called("Zuerich")           every town with that name, the biggest first
    own(name, some)             the ones that have it as their own name, when there are any
    the_one(some)               the one that is clearly meant, or None
    alone(some)                 the same for a town that is named without a country, and much stricter
    distance(one, other, unit)  in a straight line"""
import functools
import json
import math
import re
import unicodedata
from pathlib import Path
from typing import NamedTuple

FILE = Path(__file__).with_name("towns.txt")
COUNTRY = json.loads(Path(__file__).with_name("world.json").read_text(encoding="utf-8"))["names"]
TIMES = 10          # so many times as big as the others, and the biggest one is meant
BIG = 100_000       # fewer people than that, and a town alone does not tell its country
SMALLEST = 15_000   # the list starts here. A town with no number counts as this
SAME_PLACE = 15     # km between two that are as good as one, like the two Kansas Cities


class Town(NamedTuple):
    name: str
    country: str
    state: str      # two or three letters, only for the United States, Canada, Australia and the United Kingdom
    at: tuple
    people: int
    capital: bool


_LETTERS = str.maketrans({"ß": "ss", "ø": "o", "ł": "l", "đ": "d", "ð": "d", "æ": "ae", "œ": "oe", "ı": "i", "þ": "th",
                          "ə": "a", "'": "", "’": "", "‘": "", "ʼ": "", "ʻ": "", "`": "", ".": ""})


def plain(words: str) -> str:
    """A name without accents, dots and capitals, so that München is Munchen and St. Albans is Saint Albans. New lines and ;
    stay, so the names of the whole list can be done in one go."""
    words = "".join(c for c in unicodedata.normalize("NFKD", words.lower().translate(_LETTERS)) if not unicodedata.combining(c))
    words = re.sub(r"[^\w\n;]+|_+", " ", words)
    return re.sub(r"\bst\b", "saint", re.sub(r" ?([\n;]) ?", r"\1", words)).strip(" ")


def _read() -> tuple[list, dict]:
    """The lines of the file, and for every name the numbers of the lines that have it."""
    lines = [line for line in FILE.read_text(encoding="utf-8").splitlines() if not line.startswith("#")]
    names = {}
    for n, said in enumerate(plain("\n".join(";".join(line.split("|", 2)[:2]) for line in lines)).split("\n")):
        for name in dict.fromkeys(said.split(";")):
            names.setdefault(name, []).append(n)
    names.pop("", None)
    return lines, names


_LINES, _CALLED = _read()


def _town(n: int) -> Town:
    name, _, country, state, at, people, capital = _LINES[n].split("|")
    north, east = at.split(",")
    return Town(name, COUNTRY[country], state, (float(north), float(east)), int(people) or SMALLEST, capital == "*")


@functools.lru_cache(4096)
def called(name: str) -> tuple:
    """Every town with this name, in any language, the biggest first."""
    name = plain(name)
    # Makati is on the list as Makati City, and Mansoura as El Mansoura.
    name = next((one for one in (name, f"{name} city", f"el {name}", f"al {name}") if one in _CALLED), name)
    return tuple(sorted(map(_town, _CALLED.get(name, ())), key=lambda t: -t.people))


def own(name: str, some) -> list:
    """Out of these towns the ones with this as their own name, or as a part of it, before the ones that had it long ago or have it
    in another language. So Victoria is not Hong Kong, but Cologne is Köln. Ask it after the country is known: Mansoura is a town in
    Algeria, and in Egypt it is Al Mansurah."""
    return [t for t in some if f" {plain(name)} " in f" {plain(t.name)} "] or list(some)


@functools.cache
def how_many(country: str) -> int:
    code = next(code for code, name in COUNTRY.items() if name == country)
    return sum(line.split("|", 3)[2] == code for line in _LINES)


def the_one(some) -> Town | None:
    """The one that is meant out of several with the same name: the only one, or one that is ten times as big as every other.
    Two that lie side by side are as good as one."""
    if not some:
        return None
    first, *others = sorted(some, key=lambda t: -t.people)
    clear = all(first.people >= TIMES * t.people or distance(first, t, "km") < SAME_PLACE for t in others)
    return first if clear else None


def alone(some) -> Town | None:
    """The one that is meant when nothing but its name is there. It is a big town, ten times as big as every other one, and
    either its name is found in no other country or it is a capital. So London is in the United Kingdom, and nobody knows which
    Cambridge or which Alexandria is meant."""
    one = the_one(some)
    return one if one and one.people >= BIG and (one.capital or all(t.country == one.country for t in some)) else None


def distance(one: Town, other: Town, unit: str) -> float:
    """In a straight line, between the middle of two towns."""
    (a, b), (c, d) = (map(math.radians, t.at) for t in (one, other))
    h = math.sin((c - a) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((d - b) / 2) ** 2
    return 2 * (3959 if unit == "miles" else 6371) * math.asin(math.sqrt(h))
