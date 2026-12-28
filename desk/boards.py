"""Reads the open jobs of an employer from the service behind its job page. Four services give them to anybody who asks, with
no key and no account: Greenhouse, Lever, Ashby and Workable.

    find("https://jobs.lever.co/pellbrook/7f2")   which service it is, and which employer. Nothing is asked yet
    read(board)                                   asks that service once: the employer's name and every open job
    read_all(boards)                              the same for many. One that fails never stops the others

The four services are asked side by side. At one service the desk asks for one employer after the other, and never sooner than a second
after the question before, also when that one came from another program: the page, a look by itself and Claude Code take turns, see
turns.py. Lever keeps the job pages of Europe at an address of their own, so it is in the lists below twice. sites.py asks whole job
sites through the same few lines, see heard().

A pasted address is never opened. Only the employer's name is taken out of it, and the service is asked for that name at
the one address in ASK. The four answer in four shapes, and every job comes out of here in the same one."""
import atexit
import contextlib
import datetime
import html
import http.client
import json
import os
import re
import ssl
import sys
import time
import traceback
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import NamedTuple
from urllib.parse import parse_qs, quote, unquote, urlsplit

from . import pay, turns
from .places import country, spots

ASK = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true",
    "lever": "https://api.lever.co/v0/postings/{}?mode=json",
    "lever-eu": "https://api.eu.lever.co/v0/postings/{}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}?includeCompensation=true",
    "workable": "https://apply.workable.com/api/v1/widget/accounts/{}?details=true",
}
TITLES = {"greenhouse": "Greenhouse", "lever": "Lever", "lever-eu": "Lever", "ashby": "Ashby", "workable": "Workable"}
PAGES = {"boards.greenhouse.io": "greenhouse", "job-boards.greenhouse.io": "greenhouse", "jobs.lever.co": "lever",
         "jobs.eu.lever.co": "lever-eu", "jobs.ashbyhq.com": "ashby", "apply.workable.com": "workable"}
IN_EUROPE = {"job-boards.eu.greenhouse.io": "Greenhouse", "boards.eu.greenhouse.io": "Greenhouse"}
NEVER = {"linkedin": "LinkedIn", "indeed": "Indeed"}   # these two don't want to be read by a program
PAUSE = 1.0             # seconds from one question to the next at the same service. Lever asks every program for this
LONGEST = 20            # seconds for one employer
PATIENCE = 120          # seconds to wait until another program has asked. Whoever waits longer than that does not ask at all
WHOSE = ""              # only the tests change this: a played service has turns of its own, and nobody waits for the real one
LARGEST = 60_000_000    # bytes from one employer. The largest answer seen so far has 12 million
# Ashby and Workable refuse a program that does not say what it is. This says it, and nothing about who is asking. One job site wants the person's
# mail address in its place, see sites._with_key().
HEADERS = {"User-Agent": "job-page-reader/1.0", "Accept": "application/json"}
NAMES = {}   # {(service, name in the address): the name}, for the employers in the starter packs. packs.py fills it


class BadAddress(ValueError):
    """An address the desk can't use, explained in one plain sentence."""


class NoAnswer(Exception):
    """Why there are no jobs from an employer. `wrong` when the service says it doesn't know that employer, and `key` when a job site does not take the
    person's key."""

    def __init__(self, why: str, wrong: bool = False, key: bool = False):
        super().__init__(why)
        self.wrong, self.key = wrong, key


ODD = []   # the kind and the place of every problem nobody thought of. A look by itself has no window, so it writes them down, see byself.py


def where(problem: BaseException) -> str:
    """The kind of a problem and its place, and never its words."""
    at = problem.__traceback__
    while at.tb_next:
        at = at.tb_next
    return f"{type(problem).__name__} in {os.path.basename(at.tb_frame.f_code.co_filename)}, line {at.tb_lineno}"


def unthought(problem: Exception) -> None:
    """For a problem nobody thought of: its kind and where it happened, in the window the desk was started from. Its words are left out, because they can
    hold an address with a key in it, or whatever a site has sent."""
    if len(ODD) < 20:
        ODD.append(where(problem))
    print("".join(traceback.format_tb(problem.__traceback__)) + type(problem).__name__, file=sys.stderr)


class Board(NamedTuple):
    service: str
    name: str       # the employer's name in its own address
    address: str    # its job page, the way a person would paste it

    @property
    def title(self) -> str:
        return TITLES[self.service]

    @property
    def id(self) -> str:
        """The same for one employer, however its address is written."""
        return f"{self.service}/{self.name.casefold()}"


# ---------------------------------------------------------------- from an address to an employer
def find(typed: str) -> Board:
    """The service and the employer in the address of a job page, or of any job on it."""
    typed = typed.strip().strip("<>\"'")
    shown = f'"{typed if len(typed) <= 60 else typed[:56] + "..."}"'
    try:
        parts = urlsplit(typed if "://" in typed else f"https://{typed}")
        host = (parts.hostname or "").lower()
    except ValueError:
        parts = host = None
    if not host or "." not in host or re.search(r"\s", typed):
        raise BadAddress(f"I need the address of a job page, like https://jobs.lever.co/their-name, and I got {shown}.")
    for name, title in NEVER.items():
        if name in host.split("."):
            raise BadAddress(f"The desk never reads {title}, so paste the address of the employer's own job page instead.")
    if host in IN_EUROPE:
        raise BadAddress(f"The desk can't read the European pages of {IN_EUROPE[host]} yet, so I can't use {shown}.")
    asked = parse_qs(parts.query)
    if host not in PAGES:
        if "gh_jid" in asked:
            raise BadAddress(f"{shown} is the employer's own page for a job on Greenhouse and does not hold its name there, so "
                             "try https://boards.greenhouse.io/ with the employer's name behind it.")
        raise BadAddress(f"I can't read {host}, because the desk only knows job pages on Greenhouse, Lever, Ashby and Workable.")
    service, path = PAGES[host], [unquote(piece) for piece in parts.path.split("/") if piece]
    if service == "greenhouse" and path[:1] == ["embed"]:   # a job page shown inside the employer's own
        path = asked.get("for", [])
    if service == "workable" and path[:1] == ["j"]:
        raise BadAddress(f"The short link {shown} does not hold the employer's name, so open it in your browser and paste the "
                         "address it leads to.")
    if not path:
        raise BadAddress(f"{shown} names no employer, and I need one behind it, like https://{host}/their-name.")
    # Letters, digits and very little else, so that no address can lead the question anywhere but to an employer.
    if not re.fullmatch(r"(?=.*[A-Za-z0-9])[A-Za-z0-9._-]+(?: [A-Za-z0-9._-]+)*", path[0]) or len(path[0]) > 100:
        raise BadAddress(f"I can't find the name of an employer in {shown}.")
    return Board(service, path[0], f"https://{host}/{quote(path[0])}")


# ---------------------------------------------------------------- asking
class _StayThere(urllib.request.HTTPRedirectHandler):
    """The question goes to an address the desk knows and nowhere else, also when that one points somewhere."""

    def redirect_request(self, *_):
        return None


_ASKER = urllib.request.build_opener(_StayThere)
_over = 0.0   # when the pause after the last question of this program ends


@contextlib.contextmanager
def _in_turn(service: str):
    """One question at a time for each service, whichever part and whichever program of the desk asks, and a pause after each. During the pause the turn
    is free, so that somebody else is not kept waiting by a long list."""
    global _over
    turn, end = turns.shared(f"asking {WHOSE}{service}"), time.monotonic() + PATIENCE
    while turn.take(max(0, end - time.monotonic())):
        left = turn.numbers[0] + PAUSE - time.monotonic()   # more than the pause can only be a number from before the computer was started again
        if 0 < left <= PAUSE:
            turn.give()
            time.sleep(left)
            continue
        try:
            turn.put(0, time.monotonic())
            _over = max(_over, time.monotonic() + PAUSE)
            yield
        finally:
            turn.give()
        return
    raise TimeoutError


@atexit.register
def _wait_for_the_pause() -> None:
    """The time of the last question is only known as long as some program knows it. So this one does not end before the second is over."""
    time.sleep(max(0, _over - time.monotonic()))


def _ask(address: str, end: float, kind: str = HEADERS["Accept"], headers: dict | None = None) -> bytes:
    question = urllib.request.Request(address, headers=HEADERS | {"Accept": kind} | (headers or {}))
    with _ASKER.open(question, timeout=LONGEST / 2) as reply:
        pieces, size = [], 0
        while piece := reply.read1(1 << 16):
            pieces.append(piece)
            size += len(piece)
            if size > LARGEST:
                raise NoAnswer("it sent more than the desk can take")
            if time.monotonic() > end:   # one that sends a letter at a time would go on for ever
                raise TimeoutError
        return b"".join(pieces)


_TOO_OFTEN = re.compile(rb"(?:limits?|quota) (?:has been |have been |is |was )?(?:exceeded|reached)|too many requests|exceeded (?:\w+ ){0,4}(?:limit|quota)", re.I)


def _asked_too_often(refused: urllib.error.HTTPError) -> bool:
    """Some sites say this with the same number as for a wrong key. Nothing of their words goes any further than this yes or no."""
    try:
        return refused.code == 429 or bool(_TOO_OFTEN.search(refused.read(4000)))
    except (OSError, http.client.HTTPException, ValueError):
        return False


def heard(who: str, title: str, address: str, unknown: str, understand=json.loads, kind: str = HEADERS["Accept"], headers: dict | None = None,
          wrong_key: tuple = ()):
    """What a service or a job site answers to one question. Every way it can go wrong becomes a few plain words, and the address is in none of them.
    `unknown` is what it means when it has nothing under that address, and `wrong_key` the numbers that mean that it does not take the key."""
    try:
        with _in_turn(who):
            said = _ask(address, time.monotonic() + LONGEST, kind, *([headers] if headers else []))
        return understand(said)
    except urllib.error.HTTPError as refused:
        too_often = refused.code in wrong_key and _asked_too_often(refused)
        refused.close()
        if refused.code in wrong_key and not too_often:
            raise NoAnswer(f"{title} did not take your key", key=True) from None
        if refused.code in (404, 410):
            raise NoAnswer(f"{title} {unknown}", wrong=True) from None
        if refused.code == 429 or too_often:
            raise NoAnswer(f"{title} was asked too often and wants a pause, so try again later") from None
        what = "refused to answer" if refused.code in (401, 403) else "could not answer"
        raise NoAnswer(f"{title} {what} (it said {refused.code})") from None
    except (OSError, http.client.HTTPException, ValueError, RecursionError) as problem:
        why = getattr(problem, "reason", problem)
        if isinstance(why, ssl.SSLCertVerificationError):
            raise NoAnswer("Python could not check that the address is safe. On a Mac, open the Python folder in Applications "
                           "and run Install Certificates") from None
        if isinstance(why, TimeoutError):
            raise NoAnswer(f"{title} took too long") from None
        if isinstance(problem, (OSError, http.client.HTTPException)):
            raise NoAnswer(f"this computer could not reach {title}") from None
        raise NoAnswer(f"{title} sent something the desk can't read") from None


# ---------------------------------------------------------------- the words of a posting
_NOT_WORDS = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")   # also what turns the words after it around


def line(words, longest: int = 300) -> str:
    """One line of plain words, and never more than fits on a page."""
    words = " ".join(_NOT_WORDS.sub(" ", words if isinstance(words, str) else "").split())
    return words if len(words) <= longest else words[:longest - 3].rstrip() + "..."


def _text(markup: str) -> str:
    """HTML to plain words, with every paragraph on its own line."""
    markup = re.sub(r"<(?:br|/p|/li|/h\d|/div|/tr|/ul|/ol)[^>]*>", "\n", markup or "", flags=re.I)
    return re.sub(r"[ \t\xa0]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", markup)))


def link(address) -> str:
    """Only an address that starts with https is ever a link."""
    try:
        parts = urlsplit(address if isinstance(address, str) else "")
        good = parts.scheme == "https" and parts.hostname and "@" not in parts.netloc
        good = good and not re.search(r"[\s\x00-\x1f]", address)
    except ValueError:
        good = False
    return address if good else ""


def _day(when) -> str:
    """The day it was posted, on this computer's calendar. Empty when the service does not say."""
    try:
        if isinstance(when, str) and len(when) == 10:
            return datetime.date.fromisoformat(when).isoformat()
        if isinstance(when, str):
            when = datetime.datetime.fromisoformat(when)
        else:
            when = datetime.datetime.fromtimestamp(when / 1000, datetime.timezone.utc) if when else None
        return when.astimezone().date().isoformat() if when else ""
    except (ValueError, TypeError, OverflowError, OSError):
        return ""


def _spot(words, where: str = "", way: str = "") -> dict:
    return {"words": line(words), "country": country(where), "way": way}


def _job(**more) -> dict:
    """One job, in the shape shape.decide() takes. `stated` is pay the service gives in a field of its own, and `ranges` how
    many of them it gives."""
    job = {"id": "", "employer": "", "title": "", "location": "", "posted": "", "url": "", "pay": "", "stated": "", "ranges": 1,
           "employment_type": "", "text": "", "spots": []} | more
    if not job["title"]:
        raise ValueError("a job without a title")
    job["location"] = "; ".join(spot["words"] for spot in job["spots"] if spot["words"])
    return job


def _pay(ranges: list[tuple]) -> dict:
    """Several ranges of pay as one, from the lowest to the highest, when they are in the same money and for the same time."""
    ranges = [one for one in ranges if one[2] and all(isinstance(end, (int, float, type(None))) for end in one[:2]) and any(one[:2])]
    if not ranges:
        return {}
    _, _, money, per = ranges[0]
    same = [one for one in ranges if one[2:] == (money, per)]
    lows, highs = [one[0] for one in same if one[0]], [one[1] for one in same if one[1]]
    ends = [f"{money} {end:,.2f}" for end in (min(lows, default=0), max(highs, default=0)) if end]
    edge = "" if lows and highs else "From " if lows else "Up to "
    return {"stated": edge + " to ".join(ends) + (f" {pay.a(per)}" if per else ""), "ranges": len(set(ranges))}


def _per(words) -> str:
    """year, out of "1 YEAR" or "per-year-salary"."""
    return next((per for per in pay.IN_A_YEAR if per in str(words).lower()), "")


# ---------------------------------------------------------------- the four shapes
_KIND_FIELD = re.compile(r"\b(?:employment|time|job|worker|contract|position)\s+(?:type|length|status|basis)\b", re.I)


def _greenhouse_pay(markup: str, by_the_hour: bool) -> dict:
    """Greenhouse has a block of its own for pay: a title such as "Annual Base Salary Range", and two amounts."""
    ranges = []
    for block in markup.split('<div class="pay-input">')[1:]:
        title, _, amounts = block.partition('<div class="pay-range">')
        title = _text(title.rpartition('<div class="title">')[2])
        ends = [line(_text(one)) for one in re.findall(r"<span>(.*?)</span>", amounts, re.S)]
        if len(ends) != 2 or not all(re.search(r"\d", end) for end in ends):
            continue
        letters = re.search(r"\b([A-Z]{3})$", ends[1])
        money = letters[1] if letters else (re.match(r"[^\d\s]+", ends[0]) or [""])[0]
        per = pay.period(title) or ("hour" if by_the_hour else "")
        ranges.append((*(pay.amount(end) for end in ends), money, per))
    return _pay(ranges)


def _greenhouse(j: dict) -> dict:
    fields = {str(m.get("name")): str(m.get("value") or "") for m in j.get("metadata") or []}
    kinds = [value for name, value in fields.items() if _KIND_FIELD.search(name)]
    by_the_hour = any(re.search(r"\bpay\b.*\btype\b", name, re.I) and said.lower() == "hourly" for name, said in fields.items())
    markup = html.unescape(j.get("content") or "")
    return _job(id=str(j.get("id")), title=line(j["title"]), posted=_day(j.get("first_published")), url=link(j.get("absolute_url")),
                spots=spots(line((j.get("location") or {}).get("name"))), employment_type=", ".join(kinds),
                text=_text(markup), **_greenhouse_pay(markup, by_the_hour))


def _lever(j: dict) -> dict:
    kinds, money = j.get("categories") or {}, j.get("salaryRange") or {}
    way = {"onsite": "on site", "on-site": "on site", "hybrid": "hybrid", "remote": "remote"}.get(j.get("workplaceType"), "")
    where = [kinds.get("location") or ""]
    where += [one for one in kinds.get("allLocations") or [] if one not in where]
    lists = [f"{one.get('text', '')}\n{_text(one.get('content', ''))}" for one in j.get("lists") or []]
    return _job(id=str(j.get("id")), title=line(j["text"]), posted=_day(j.get("createdAt")), url=link(j.get("hostedUrl")),
                spots=[_spot(words, "" if n else j.get("country"), way) for n, words in enumerate(where)],
                employment_type=line(kinds.get("commitment")),
                text="\n".join([j.get("descriptionPlain") or "", *lists, j.get("additionalPlain") or ""]),
                **_pay([(money.get("min"), money.get("max"), money.get("currency"), _per(money.get("interval")))]))


def _ashby(j: dict) -> dict:
    # isRemote is true for hybrid jobs too, so it is not used
    way = {"OnSite": "on site", "Hybrid": "hybrid", "Remote": "remote"}.get(j.get("workplaceType"), "")

    def at(one: dict) -> dict:
        return _spot(one.get("location"), ((one.get("address") or {}).get("postalAddress") or {}).get("addressCountry"), way)

    tiers = (j.get("compensation") or {}).get("compensationTiers") or []
    salaries = [part for tier in tiers for part in tier.get("components") or [] if part.get("compensationType") == "Salary"]
    pays = [(s.get("minValue"), s.get("maxValue"), s.get("currencyCode"), _per(s.get("interval"))) for s in salaries]
    return _job(id=str(j.get("id")), title=line(j["title"]), posted=_day(j.get("publishedAt")), url=link(j.get("jobUrl")),
                spots=[at(one) for one in [j, *(j.get("secondaryLocations") or [])]],
                employment_type=line(j.get("employmentType")), text=j.get("descriptionPlain") or "", **_pay(pays))


def _workable(j: dict) -> dict:
    way = "remote" if j.get("telecommuting") else ""   # false can be hybrid or on site
    places = j.get("locations") or [{"city": j.get("city"), "region": j.get("state"), "country": j.get("country")}]
    return _job(id=str(j.get("shortcode")), title=line(j["title"]), posted=_day(j.get("published_on")), url=link(j.get("url")),
                spots=[_spot(", ".join(filter(None, (p.get("city"), p.get("region"), p.get("country")))), p.get("country"), way)
                       for p in places],
                employment_type=line(j.get("employment_type")), text=_text(j.get("description")))


SHAPES = {"greenhouse": _greenhouse, "lever": _lever, "lever-eu": _lever, "ashby": _ashby, "workable": _workable}


# ---------------------------------------------------------------- the employer
def written(name: str, texts: list[str]) -> str:
    """Lever and Ashby don't give the employer's name, only the one in its address. The way the postings write it themselves is
    better: Pellbrook Care, and not pellbrookcare. When they never do, the words of the address have to do, see also NAMES."""
    letters = re.findall(r"[a-z0-9]", name.lower())
    as_written = re.compile(r"(?<![\w.@/-])" + r"[\s.&'\u2019-]{0,3}".join(letters) + r"(?![\w@/-]|\.\w)", re.I)
    seen = Counter(" ".join(m[0].split()) for text in texts[:20] for m in as_written.finditer(text) if not m[0][0].islower())
    if seen:
        return seen.most_common(1)[0][0]
    return " ".join(word[:1].upper() + word[1:] for word in re.split(r"[\s._-]+", name) if word)


def called(board: Board, texts: list[str]) -> str:
    """The name to show for an employer whose service gives none."""
    name = written(board.name, texts)
    return NAMES.get((board.service, board.name.casefold()), name) if name == written(board.name, []) else name


def read(board: Board) -> dict:
    """The employer's name, its open jobs, and how many of them could not be read. Raises NoAnswer with the reason."""
    got = heard(board.service, board.title, ASK[board.service].format(quote(board.name)), f'has no job page under the name "{board.name}"')
    jobs = got if SHAPES[board.service] is _lever else got.get("jobs") if isinstance(got, dict) else None
    if not isinstance(jobs, list):
        raise NoAnswer(f"{board.title} sent something the desk can't read")
    said = jobs[0].get("company_name") if board.service == "greenhouse" and jobs and isinstance(jobs[0], dict) else (
        got.get("name") if board.service == "workable" else "")
    found, unread = [], 0
    for one in jobs:
        try:
            if one.get("isListed") is not False:   # Ashby also gives the ones that are not on the page
                found.append(SHAPES[board.service](one))
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError, OSError):
            unread += 1
    name = line(said, 80) or called(board, [job["text"] for job in found])
    for job in found:
        job["employer"] = name
    return {"name": name, "jobs": found, "unread": unread}


def read_all(boards: list[Board], then, one_done=lambda: None) -> dict:
    """{address: what `then` makes of the answer, or the NoAnswer}, for every employer. `one_done` is called after each of them."""
    def one(board: Board):
        try:
            return then(read(board))
        except NoAnswer as problem:
            return problem
        except Exception as problem:   # an answer nobody thought of. The window the desk was started from says where
            unthought(problem)
            return NoAnswer(f"{board.title} sent something the desk can't read")

    found, services = {}, {}
    for board in boards:
        services.setdefault(board.service, []).append(board)

    def at_one_service(some: list[Board]) -> None:
        for board in some:
            found[board.address] = one(board)
            one_done()

    with ThreadPoolExecutor(len(ASK)) as side_by_side:
        list(side_by_side.map(at_one_service, services.values()))
    return {board.address: found[board.address] for board in boards}
