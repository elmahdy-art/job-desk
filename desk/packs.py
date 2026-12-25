"""Starter packs: a few employers to follow for each field and country, so that nobody begins with an empty list.

    offers(me)     the packs for this person, one for each country they'd take a job in, in the words of the page
    told(me)       the same for a chat in Claude Code
    of(which)      the job pages in one pack

The list itself is packs.json, and anybody can change it there. An employer is in a pack because it had an open job of that field in that
country on the day in the file. It says nothing more than that, and none of them knows about it. Nobody is ever added without a press."""
import datetime
import json
from pathlib import Path

from . import boards, day
from .shape import join, the

_ALL = json.loads(Path(__file__).with_name("packs.json").read_text(encoding="utf-8"))
ASKED_ON = datetime.date.fromisoformat(_ALL["day"])
EMPLOYERS, PACKS = _ALL["employers"], _ALL["packs"]
SHORT = 3   # a pack with this many employers or fewer says why it is so short
MOSTLY = "These four job services are used mostly by technology employers"

_WHAT = (f"Employers to start with. Each of them had an open job in this field and country on {day.on(ASKED_ON)}, on its public job page. It is no advice, "
         "and the desk has no tie to any of them. ")
ABOUT = _WHAT + "One press asks each of these pages once and puts them on your list below. You can take any of them out again."
IN_A_CHAT = _WHAT + "Add the ones the person picks, and none before they say so."
NO_FIELD = "Pick one of the fields in part 1, and employers to start with show up here."

# Lever and Ashby don't give the name of an employer. When its postings never say it either, the one in packs.json is better than the one in the address.
boards.NAMES |= {(board.service, board.name.casefold()): name for name, board in ((name, boards.find(address)) for name, address in EMPLOYERS.items())}


def of(which: str) -> list[boards.Board] | None:
    """The job pages in a pack, by the name offers() gave it. None when there is no such pack."""
    country, _, field = which.partition(": ")
    names = PACKS.get(country, {}).get(field)
    return None if names is None else [boards.find(EMPLOYERS[name]) for name in names]


def offers(me: dict) -> dict:
    """What Set up offers right now: a sentence about the packs, and one offer for each country, the person's own one first."""
    field, wanted = me["work"]["industry"], [me["place"]["country"], *me["place"]["also"]]
    here = [country for country in wanted if country in PACKS]
    if not any(field in fields for fields in PACKS.values()):
        return {"about": NO_FIELD, "offers": [], "none": ""}
    have = {boards.find(address).id for address in me["employers"]}
    without = join((the(country) for country in wanted if country not in PACKS), "or")
    return {"about": ABOUT if any(PACKS[country][field] for country in here) else "", "offers": [_offer(country, field, have) for country in here],
            "none": f"There is no starter pack for {without}, only for {join(map(the, PACKS))}. Paste the job pages you know." if without else ""}


def _offer(country: str, field: str, have: set) -> dict:
    which, names = f"{country}: {field}", PACKS[country][field]
    left = sum(board.id not in have for board in of(which))
    words = f"{join(names)}." if names else "Nobody yet."
    if len(names) <= SHORT:
        words += f" {MOSTLY}, " + ("so this list is short. Paste the job pages you know too." if names else
                                   "and none that was asked had such a job here. Paste the job pages you know.")
    press = "" if not names else "On your list" if not left else f"Add the other {left}" if left < len(names) else f"Add these {left}" if left > 1 else "Add this one"
    return {"which": which, "name": f"{field}, {country}", "words": words, "press": press, "left": left}


def told(me: dict) -> list[str]:
    """The same offers for a chat, where nobody can press anything: every employer with its address, and the person says which ones they want."""
    now = offers(me)
    lines = [now["about"].replace(ABOUT, IN_A_CHAT)] + [
        f"Starter pack, {one['name']}: " + ("; ".join(f"{name} {EMPLOYERS[name]}" for name in PACKS[one["which"].partition(": ")[0]][me["work"]["industry"]])
                                            or one["words"]) for one in now["offers"]] + [now["none"]]
    return [line for line in lines if line]
