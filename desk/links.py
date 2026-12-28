"""Places to look yourself: links that the desk shows and never opens.

    yourself(me)         the job sites of look_yourself.json for this person's field and countries, in the words of the page
    stranger(address)    an address that an AI has named, the way it may be shown, or None
    page(address)        the job page behind it, when it is one the desk can read
    called(words, link)  the name an AI gave it, or its host when that name could lead somebody astray
    plain(words)         what an AI wrote about it, as one short line, or nothing

There are two kinds, and the page keeps them apart. The list in look_yourself.json was put together once, and somebody opened every address in it on the day that stands
beside it. Anybody can change it there. The others come out of an AI that has read search results, and whoever writes a page on the web can put an address in its way.
So such a link is a stranger's link. Only a plain https address with a real name for its host gets through, nothing is left behind it that could carry something along,
and its host stands beside it in plain letters. The desk itself never asks such an address, not even to see if it is there."""
import datetime
import json
import re
from pathlib import Path
from typing import NamedTuple
from urllib.parse import urlsplit

from . import boards, day
from .shape import join, stop, the

_ALL = json.loads(Path(__file__).with_name("look_yourself.json").read_text(encoding="utf-8"))
COUNTRIES = _ALL["countries"]
NAME = "Places to look yourself"
LONGEST = 200    # letters in an address
A_HOST = 80      # and in its host, so that the page can show all of it
A_NAME, A_REASON = 70, 110

_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_HOST = re.compile(rf"(?:{_LABEL}\.)+[a-z]{{2,24}}", re.A)
_PATH = re.compile(r"(?:/[A-Za-z0-9._~%!$&'()*+,;=:@-]*)*", re.A)
# The names of this computer and of a network at home, and the ones that are for no real place at all.
_AT_HOME = {"localhost", "local", "localdomain", "internal", "intranet", "lan", "home", "corp", "private", "arpa", "test", "invalid", "onion", "alt"}
_LEADS_HOME = ("fritz.box", "localtest.me", "lvh.me", "nip.io", "sslip.io", "xip.io", "vcap.me", "lacolhost.com", "yoogle.com",   # real names that lead back to it
               "routerlogin.net", "tplinkwifi.net", "router.asus.com", "myfritz.net", "plex.direct")
_HIDES = ("bit.ly", "t.co", "tinyurl.com", "goo.gl", "ow.ly", "is.gd", "buff.ly", "lnkd.in", "rb.gy", "cutt.ly", "shorturl.at", "t.ly", "tiny.cc", "rebrand.ly", "s.id")   # and the
# ones that only point somewhere else, so that nobody could see where the link goes
_NUMBERS = re.compile(r"\d+[.-]\d+[.-]\d+[.-]\d+")
_ENDS = "com|net|org|io|co|info|biz|me|app|xyz|ru|cn|top|site|online|link|click"
_SENDS_AWAY = re.compile(rf"://|\bwww\.|@|\b[\w-]+\.(?:{_ENDS})\b|\+?\d(?:[\s().-]*\d){{6,}}", re.I)
_LEADS_ON = re.compile(rf"//|/www\.|/[\w.-]+\.(?:{_ENDS})(?:/|$)", re.I)   # an address inside an address: some big sites pass everybody on to it, so the host beside the link would be wrong


class Link(NamedTuple):
    url: str
    host: str


def _under(host: str, names) -> bool:
    return any(host == name or host.endswith(f".{name}") for name in names)


def stranger(address) -> Link | None:
    """What is behind a question mark or a # is cut off, and everything else that could be a trick means that there is no link at all."""
    if not isinstance(address, str) or len(address) > 2_000 or not address.isascii() or not address.isprintable():
        return None
    address = address.strip().partition("#")[0].partition("?")[0]
    if not address[:8].lower() == "https://" or len(address) > LONGEST:
        return None
    try:
        parts = urlsplit(address)
    except ValueError:
        return None
    host = parts.netloc.lower()   # all of it, so a name, a password or a port in front of it or behind it is a wrong host
    if not _HOST.fullmatch(host) or len(host) > A_HOST or "xn--" in host or not _PATH.fullmatch(parts.path):
        return None
    if host.rpartition(".")[2] in _AT_HOME or _under(host, _LEADS_HOME) or _under(host, _HIDES) or _NUMBERS.search(host) or _LEADS_ON.search(parts.path):
        return None
    return Link(f"https://{host}{parts.path or '/'}", host)


def page(address) -> boards.Board | None:
    """A job page on one of the four services. Its address is made again out of the name in it, so nothing else of what the AI wrote goes any further."""
    if not stranger(address):
        return None
    try:
        return boards.find(address)
    except boards.BadAddress:
        return None


def on_a_service(host: str) -> bool:
    """Is this the host of one of the four services? Then an address there that names no employer is of no use to anybody."""
    return host in boards.PAGES


def plain(words, longest: int = A_REASON) -> str:
    """One short line of text. One that names another address, a mail address or a phone number is left out, because it could be sent by a stranger too."""
    words = boards.line(words, longest)
    return "" if _SENDS_AWAY.search(words) else words


def called(words, link: Link) -> str:
    """Some job sites are called like their address, and that is fine as long as it is this one."""
    words = boards.line(words, A_NAME)
    own = re.sub(re.escape(bare(link.host)), "", words, flags=re.I)
    return bare(link.host) if not re.search(r"\w", words) or _SENDS_AWAY.search(own) else words


# ---------------------------------------------------------------- the list that somebody has opened
def _days(some: list[dict]) -> str:
    return join(day.on(one) for one in sorted({datetime.date.fromisoformat(one["opened"]) for one in some}))


def yourself(me: dict) -> dict:
    """The general ones for each country and the ones for this field, the person's own country first."""
    field, wanted = me["work"]["industry"], [me["place"]["country"], *me["place"]["also"]]
    here = [country for country in wanted if country in COUNTRIES]
    some = [(country, one) for country in here for one in COUNTRIES[country] if not one["fields"] or field in one["fields"]]
    some.sort(key=lambda one: (here.index(one[0]), not one[1]["fields"]))   # the ones for this field come first
    without = [country for country in wanted if country not in COUNTRIES]
    rows = [{"name": one["name"], "url": one["url"], "words": one["what"] + (f", in {the(country)}" if len(here) > 1 else "")} for country, one in some]
    return {"name": NAME, "rows": rows,
            "hint": f"The desk does not read these, so they are only links. Somebody opened them on {stop(_days([one for _, one in some]))} It is no advice, and the desk has no tie "
                    "to any of them." if some else "",
            "none": f"The desk has no list for {join(map(the, without), 'or')} yet. An AI that can search the web can look for some." if without else ""}


def hosts(me: dict) -> set[str]:
    """The hosts of that list for this person, to know which sites are there already."""
    return {bare(urlsplit(one["url"]).hostname) for one in yourself(me)["rows"]}


def bare(host: str) -> str:
    return host.removeprefix("www.")
