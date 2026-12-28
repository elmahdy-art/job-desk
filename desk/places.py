"""What a few words say about a place: the country, the town and the way of working. Nothing is looked up online.

    find_place("Toronto, ON", listing=True)         the countries, the towns, and a name that can mean several
    spots("Leeds, UK; Remote, Poland")              every place a listing names, each with its own way of working
    area("IP")                                      the corner of the United Kingdom where the postcodes start with these letters

Where the towns are, and which one is meant when several share a name, is in towns.py."""
import functools
import json
import re
from pathlib import Path
from typing import NamedTuple

from . import towns

WAYS = ("remote", "hybrid", "on site")
_PLACES, _WORLD = (json.loads(Path(__file__).with_name(name).read_text(encoding="utf-8"))
                   for name in ("places.json", "world.json"))
THE = set(_WORLD["the"])   # the Netherlands, but not the Poland

# Every name of a country, and the countries it can mean.
_NAMES = {name: [name] for name in _WORLD["names"].values()}
_NAMES |= {other: [name] for name, others in _WORLD["also"].items() for other in others}
_NAMES |= {"Georgia": ["United States", "Georgia"]}
_STATES = {state: country for country, states in _WORLD["states"].items() for state in states.split(", ")}
_KNOWN = {" ".join(re.split(r"[\s-]+", name.lower())): name for name in [*_NAMES, *_STATES]}
_SHORT = {short: name for name, shorts in _PLACES["countries"].items() for short in shorts}
_PARTS_OF = dict.fromkeys(("PR", "GU", "VI", "AS", "MP"), "United States")   # a country code of their own, and no country

# A part of the world is a country and the letters of a state in it, or no letters for the whole country. Every state by its name,
# and what the letters after a town can mean, the usual meaning first. The rest counts only when the town is there: Berlin, DE
# is in Germany, Dover, DE is not, and Hyderabad, IN is not in Indiana.
_PART, _LETTERS, _SELDOM = {"Qu\u00e9bec": ("Canada", "QC")}, {}, {"GA": [("Georgia", "")]}
for _country, _states in _PLACES["states"].items():
    for _letters, _state in (one.split(" ", 1) for one in _states.split(", ")):
        _PART[_state] = (_country, _letters)
        if _country != "United Kingdom":
            _LETTERS.setdefault(_letters, []).append((_country, _letters))
for _letters, _country in _WORLD["names"].items():
    _usual = _letters not in _LETTERS or _letters in _PLACES["two"].split()
    (_LETTERS if _usual else _SELDOM).setdefault(_letters, []).append((_country, ""))
_AREAS = {letters: (name, int(miles)) for letters, name, miles in (re.fullmatch(r"(\w+) (.+) (\d+)", one).groups() for one in _PLACES["areas"].split(", "))}
_NOT_ALONE = {towns.plain(word) for word in _PLACES["words"].split(", ")}


def _any_of(names, flags: int = 0) -> re.Pattern:
    """The longest first, so that New South Wales is not Wales and New Mexico is not Mexico."""
    longest = sorted(names, key=len, reverse=True)
    return re.compile(r"(?<![\w.])(?:" + "|".join(re.escape(n).replace(r"\ ", r"[\s-]+") for n in longest) + r")(?!\w)", flags)


_NAMED, _SHORTS = _any_of(_KNOWN.values(), re.I), _any_of(_SHORT)
_CODE = re.compile(r",\s*([A-Z]{2,3})\b")
_WAY = {"remote": re.compile(r"\bremote(?:ly)?\b|\bwork(?:ing)? from home\b|\bhome[- ]based\b", re.I),
        "hybrid": re.compile(r"\bhybrid\b", re.I), "on site": re.compile(r"\bon[- ]?site\b|\bin person\b", re.I)}


def saying_no(it: str) -> re.Pattern:
    """Where a few words say no to this: "not remote", "no part-time work" or "remote work is not available". But "remote, not available in New
    York" says no to a place, and "not only remote" says no to nothing."""
    about = r"(?:\s+(?:work(?:ing)?|hours|roles?|positions?|jobs?|options?|available))"
    return re.compile(
        rf"\b(?:not?|non|never|without|isn['\u2019]t)[\s-]+(?:(?:an?|any|longer|open to|offering|offered as|available(?: as)?|currently|fully|100%|completely)\s+)*"
        rf"(?:{it}){about}*|(?:{it}){about}*(?:\s+(?:is|are))?(?:\s+currently)?\s+(?:not|never|un)[\s-]?(?:available|possible|offered|allowed|permitted|an option)\b"
        r"(?!\s+(?:in|for|to|from|at|outside|within)\b)", re.I)


_NO_WAY = {way: saying_no(it.pattern) for way, it in _WAY.items()}


_EDGES = re.compile(r"^(?:[\s,;:/\u2010-\u2015-]|(?:or|and|in|within)\b)+|[\s,;:/\u2010-\u2015-]+$")
_LINKS = re.compile(r"\b(?:within|anywhere|across|based|only|in|the|from|and|or)\b", re.I)


def _known(words: str) -> str:
    """The name of a country or a state the way the desk writes it, or nothing."""
    return _KNOWN.get(" ".join(re.split(r"[\s-]+", words.strip().lower())), "")


def flat(text: str) -> str:
    return " " + " ".join(re.findall(r"[^\W_]+", text.replace(".", "").lower())) + " "


def country(said: str | None) -> str:
    """The desk's own name for a country that was given as a name or as two letters. Empty when it doesn't know it."""
    said = " ".join((said or "").split())
    if said in _WORLD["names"] or said in _PARTS_OF:
        return _PARTS_OF.get(said) or _WORLD["names"][said]
    return _SHORT.get(said) or (_NAMES.get(_known(said)) or [""])[-1]


def _settle(found: list[list]) -> list:
    """One list of countries out of many names. A name that can mean two is settled by the others when they name one."""
    sure = {one[0] for one in found if len(one) == 1}
    return list(dict.fromkeys(c for one in found if len(one) == 1 or not sure & set(one) for c in one))


class Place(NamedTuple):
    countries: list    # none when nobody can tell
    towns: list        # each one is a towns.Town, with its name the way it is written here
    shared: str = ""   # the name of a town that can be several ones, when nothing says which


_PARTS = re.compile(r"[,;/|()\[\]:+\u2022]|\s[-\u2010-\u2015]\s")
_SMALLER = re.compile(r"\s*(?:[-&]|\band\b|\bor\b)\s*")
_AROUND = {"office", "offices", "based", "home", "hq", "headquarters", "area", "bay", "metro", "metropolitan", "greater", "central", "downtown", "centre",
           "center", "city", "region", "governorate", "hub", "campus", "site", "studio", "only", "near", "in", "the", "within", "north", "south", "east", "west"}


def _bare_name(part: str) -> str:
    """The name in one part of a listing: London, in "Greater London office"."""
    words = bare(part).split()
    while words and not towns.called(" ".join(words)) and not _known(" ".join(words)):
        if words[-1].lower() in _AROUND:
            words.pop()
        elif words[0].lower() in _AROUND:
            words.pop(0)
        else:
            break
    return " ".join(words)


def _names_in(text: str) -> list[str]:
    """Every part of a listing that can be a town. A part that is none is looked at in smaller pieces: Berlin-Mitte."""
    names = []
    for part in filter(str.strip, _PARTS.split(text)):
        name = _bare_name(part)
        whole = not name or towns.called(name) or _known(name)
        names += [name] if whole else [_bare_name(piece) for piece in _SMALLER.split(name)]
    return [name for name in names if name]


def _there(town: towns.Town, parts: list) -> bool:
    """Whether a town is in one of these parts of the world."""
    return any(town.country == country and state in ("", town.state) for country, state in parts)


def _once(found: list) -> list:
    """Washington, DC names one town and not two."""
    return list({t.at: t for t in reversed(found)}.values())[::-1]


def _comma(m: re.Match) -> str:
    """Austin TX, the way it is usually written."""
    return f"{m[1]}, {m[2]}" if towns.called(m[1]) and any(state for _, state in _LETTERS.get(m[2], ())) else m[0]


def _in_listing(text: str) -> Place:
    """What a listing says. A town counts only where the listing puts it, so Manchester, NH is not the one in the United Kingdom,
    and Aurora, IL is not the one in Colorado."""
    text = re.sub(r"\s-\sDC\b", ", DC", re.sub(r"\bD\.\s?C\.", "DC", text))
    text = re.sub(r"([^,;/|()]+?) ([A-Z]{2,3})(?=\s*(?:$|[,;/|()\d]))", _comma, text)
    names = _names_in(text)
    known = {name: _known(name) for name in names}
    for name, after in zip(names, names[1:]):   # Lebanon, PA is a town, and Melbourne, Victoria is a town in a state
        state = [_PART[known[after]]] if known[after] in _PART else [part for part in _LETTERS.get(after, []) if part[1]]
        if known[name] in _NAMES and any(_there(t, state) for t in towns.called(name)):
            known[name] = ""
        if after == "Victoria" and any(_there(t, [_PART[after]]) for t in towns.called(name)):
            known[after] = after
    rest = text
    for name in names:   # Kansas City says nothing about Kansas, and Panama City nothing about Panama
        if not known[name] and towns.called(name):
            rest = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", "", rest, count=1)
    said = [_known(m[0]) for m in _NAMED.finditer(rest)] + ["Victoria"] * ("Victoria" in known.values())
    lands = [_NAMES[name] for name in said if name in _NAMES] + [[_SHORT[m[0]]] for m in _SHORTS.finditer(_NAMED.sub("", rest))]
    states = {name: [_PART.get(name) or (_STATES[name], "")] for name in said if name in _PART or name in _STATES}
    states |= {c: _LETTERS[c] + _SELDOM.get(c, []) for c in _CODE.findall(text) if c in _LETTERS and c not in _SHORT}
    if "Georgia" in states:
        states["Georgia"] = [_PART["Georgia"], ("Georgia", "")]
    named = {country for land in lands for country in land}

    def meant(name: str) -> list:
        """The towns this name can be, as far as the rest of the listing allows it."""
        others = [parts for say, parts in states.items() if say != known[name]]
        here = [t for t in towns.called(name) if any(_there(t, parts) for parts in others)]
        if here or (known[name] and name != "New York"):   # Washington alone is as much the state as the town
            return towns.own(name, here)
        inside = {country for parts in others for country, _ in parts}   # Paris, KY is not the one in Texas
        return towns.own(name, [t for t in towns.called(name) if t.country in named - inside or not (named or inside)])

    found, open_ones = [], []
    for name in names:
        some = [] if known[name] in _NAMES or name in _SHORT else meant(name)
        one = towns.the_one(some)
        own = _STATES.get(known[name])   # Ontario, CA is a town in California, or the province in Canada
        if some and (not one or own not in (None, one.country) and (not named or own in named)):
            open_ones.append(name)
        elif one:
            found.append(one._replace(name=name))

    def settled(parts: list, usual: list) -> list:
        """What a name or letters with two meanings say here: the countries where the town is, or the usual meaning."""
        there = {t.country for name in names if known[name] not in _NAMES for t in meant(name) if _there(t, parts)}
        return [c for c in dict.fromkeys(country for country, _ in parts) if c in there] or list(dict.fromkeys(c for c, _ in usual))

    lands = [settled(states["Georgia"], states["Georgia"]) if len(land) > 1 else land for land in lands] or [
        settled(parts, _LETTERS.get(say, parts)) for say, parts in states.items()]
    if not lands:
        return _alone(names)
    if named:   # Boston, MA / London, UK is in two countries, and only one is named
        lands += [[t.country] for t in found if t.country not in named]
    countries = _settle(lands)
    found = _once([t for t in found if t.country in countries])
    if not found:
        open_ones += [name for name in names if known[name] in _STATES and any(t.country in countries for t in towns.called(name))]
    return Place(countries, found, open_ones[0] if open_ones else "")


def _alone(names: list[str]) -> Place:
    """Towns with no country and no state beside them. The country is only said when every one of them is sure, or when the
    biggest one with that name is in the country of a sure one: Cambridge, London."""
    some = {name: towns.own(name, towns.called(name)) for name in names if towns.called(name)}
    sure = {name: one for name, ones in some.items() if towns.plain(name) not in _NOT_ALONE and (one := towns.alone(ones))}
    lands = {t.country for t in sure.values()}
    for name in [name for name in some if name not in sure]:
        near = [t for t in some[name] if t.country in lands]
        if near and near[0] == some[name][0] and towns.the_one(near):
            sure[name] = near[0]
    found = _once([one._replace(name=name) for name, one in sure.items()])
    open_ones = [name for name in some if name not in sure]
    shared = next((name for name in open_ones if len(some[name]) > 1), "")
    if open_ones:   # nobody knows the country then. A sure town beside a shared one stays, because it can be near
        return Place([], found if shared else [], shared)
    return Place(list(dict.fromkeys(t.country for t in found)), found)


# What stands between two towns of one row: "our Boston office, our Denver office or in Austin". IN with capitals is Indiana.
_ROW = re.compile(r"(?:\s*\b(?i:offices?|hubs?|hq|area|campus|studio|site|locations?)\b)?\s*(?:,\s*(?:(?i:or|and)\b)?|[/&]|\b(?i:or|and)\b)\s*(?:(?:in|at|our|the)\b\s*)*")


_ENDS = re.compile(r"\w{3}[.!?]$")   # a sentence, but not the one that would end in "St. Louis"


def _a_name(words: str) -> bool:
    """Whether this can begin a name in a sentence: with a capital, or with the number in 6th of October City."""
    return words[:1].isupper() or words[:1].isdigit()


def _belongs(name: str, town: towns.Town) -> bool:
    """Whether this is the state or the country of the town before it, as in Buffalo, New York."""
    known = _known(name)
    return _there(town, [_PART[known]] if known in _PART else _LETTERS.get(name, [])) or town.country in (_NAMES.get(known) or [_SHORT.get(name)])


def _in_sentence(text: str, near: tuple | None) -> Place:
    """What a sentence of a posting says. Letters, states and countries that are also a person's name can be anything there, so
    they are not read, and a town counts only after a word like "in", or in one row with such a town."""
    said = [_known(m[0]) for m in _NAMED.finditer(text)]
    lands = [_NAMES[name] for name in said if name in _NAMES and name not in _WORLD["two"]]
    countries = _settle(lands + [[_SHORT[m[0]]] for m in _SHORTS.finditer(_NAMED.sub("", text))])

    def called(name: str, in_a_row: bool = False) -> towns.Town | None:
        """The town with this name. New York and Washington alone are as much the states, and in a row with other towns they are the towns."""
        some = towns.called(name) if _a_name(name) and (not _known(name) or in_a_row and name in ("New York", "Washington")) else ()
        here = towns.own(name, [t for t in some if t.country in (countries or near)])
        return towns.the_one(here) or (None if countries else towns.alone(towns.own(name, some)))

    def row(rest: str, before: towns.Town) -> list:
        """The other towns in one row with this one. A name the desk doesn't know is passed over, and a word without a capital ends the row."""
        more, rest = [], re.split(r"(?<=\w{3})[.!?]\s", " ".join(re.sub(r"\bD\.\s?C\.", "DC", rest).split()))[0]
        while (link := _ROW.match(rest)) and _a_name(rest := rest[link.end():]):
            piece = re.split(r"[,;:()/&]|\s(?:or|and)\s", rest, maxsplit=1)[0]
            names = (" ".join(piece.split()[:size]).rstrip(".!?") for size in range(4, 0, -1))
            name = next((one for one in names if _belongs(one, before) or called(one, True)), "")
            if name and not _belongs(name, before):
                before = called(name, True)
                more.append(before._replace(name=name))
            rest = rest[len(name or piece):]
        return more

    words, found = list(re.finditer(r"[^\s,;:()/&]+", text)) if near is not None else [], []
    for n, word in enumerate(words):
        if word[0].lower() not in ("in", "at", "near"):
            continue
        after = words[n + 1:n + 6]
        after = after[1:] if after and after[0][0].lower() in ("our", "the", "central") else after
        ends = next((n for n, one in enumerate(after, 1) if _ENDS.search(one[0])), 4)
        for size in range(min(4, ends, len(after)), 0, -1):
            name = " ".join(one[0] for one in after[:size]).strip(".!?")
            if town := called(name):
                found += [town._replace(name=name), *row(text[after[size - 1].end():], town)]
                break
    return Place(countries or list(dict.fromkeys(t.country for t in found)), _once(found))


@functools.lru_cache(8192)
def find_place(text: str, listing: bool = False, near: tuple | None = ()) -> Place:
    """The countries and the towns named in a few words. `near` is for a sentence: the countries its listing names, or None when
    its towns don't matter."""
    return _in_listing(text) if listing else _in_sentence(text, near)


class Area(NamedTuple):
    town: towns.Town   # the biggest one where the postcodes start with the same letters
    miles: int         # how far from it a town with these letters can be


@functools.cache
def area(letters: str) -> Area | None:
    """The corner of the United Kingdom where the postcodes start with these letters."""
    name, miles = _AREAS.get(letters, ("", 0))
    return Area(_in_listing(f"{name}, United Kingdom").towns[0], miles) if name else None


def with_postcode(text: str, around: Area) -> list:
    """The towns in a listing that has a postcode too. The postcode is surer than the name: Newcastle, ST5 is near Stoke. A town that is not where its
    postcode is is another one with the same name, so then nobody knows where it is."""
    found = []
    for name in _names_in(text):
        near = [t for t in towns.called(name) if t.country == around.town.country and towns.distance(t, around.town, "miles") <= around.miles]
        if one := towns.the_one(towns.own(name, near)):
            found.append(one._replace(name=name))
    return _once(found)


NEARBY = 40   # km between a town and a job in it that the map puts somewhere else in the same place


def at_a_point(text: str, country: str, point: tuple) -> list:
    """The town in a listing that also says where on the map it is. The map is surer than the name, so of several towns with one name it is the near one.
    A town the desk does not know gets its place from the map."""
    here = towns.Town(bare(text).split(",")[0], country, "", point, 0, False)
    for name in _names_in(text):
        near = [t for t in towns.called(name) if t.country == country and towns.distance(t, here, "km") <= NEARBY]
        if one := towns.the_one(towns.own(name, near)):
            return [one._replace(name=name)]
    return [here]


def way_in(text: str) -> str:
    """How the work is done, when a listing says it. A mix of home and office is hybrid, whatever words it uses."""
    found = [way for way in WAYS if _WAY[way].search(_NO_WAY[way].sub(" ", text))]
    return "hybrid" if len(found) > 1 else "".join(found)


def not_ways(text: str) -> list[str]:
    """The ways of working a listing says no to."""
    return [way for way in WAYS if _NO_WAY[way].search(text)]


def bare(text: str) -> str:
    """The place in a listing, without the way of working and without what is in brackets."""
    text = re.sub(r"\s*\([^)]*\)", "", text)
    for way in (*_NO_WAY.values(), *_WAY.values()):
        text = way.sub("", text)
    text = " ".join(_EDGES.sub("", text).split())
    return re.sub(r"(?<![^\s,])([^,]+)(?:, \1)+(?=,|$)", r"\1", text)   # Berlin, Berlin, Germany


def besides(text: str) -> str:
    """What a listing says besides a country and a way of working: a town, a region like EMEA, or nothing."""
    text = _NAMED.sub(lambda m: m[0] if _known(m[0]) in _STATES else "", bare(text))
    return bare(_LINKS.sub("", _SHORTS.sub("", text)))


def spots(listing: str) -> list[dict]:
    """Every place a listing names. "Leeds or Remote (UK)" is two of them, and only the second one is remote."""
    found = []
    for part in filter(str.strip, re.split(r"[;\n|\u2022]", listing)):
        ones, way = re.split(r"\s+or\s+(?![^()]*\))", part), ""
        if any(way_in(one) in ("hybrid", "on site") and not bare(one) for one in ones):
            ones = [part]   # "Hybrid or remote, Leeds" is one place
        for one in ones:
            way = way_in(one) or ("" if not_ways(one) else way)   # in "Remote in Canada or Mexico" both are remote
            found.append({"words": " ".join(one.split()), "country": "", "way": way})
    return found or [{"words": "", "country": "", "way": ""}]

