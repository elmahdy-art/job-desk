"""Whole job sites, for somebody who has no employer in mind. Five answer anybody who asks, with no key and no account: NHS Jobs, Teaching Vacancies,
Himalayas, Jobicy and Arbeitnow. Three want a free key, which the person gets there and puts into .env: Reed, Adzuna and USAJOBS.

    offered(me)              the sites that suit these answers. left_out(me) says why the others don't
    ticked(me)               the ones that are asked. Nothing goes to any other, and a site that wants a key is never one of them without it
    how_to(site)             how somebody gets that key, in words
    search(me)               the only answers a site can hear about: the titles, the country, the town, the distance and the other countries
    questions(site, who)     exactly what a site is asked, without asking it. `who` comes from search(), so there is nothing else in it
    gets(site, who)          the same in one plain sentence, and exact(site, who) word for word
    look(site, who)          asks it, one question a second, and stops at a limit

Two of them can't be searched. The desk reads their whole list and tells them nothing. A site is asked through the same few lines as the four
job services, see boards.heard(), and never at an address that came out of an answer. The key goes along only in that moment, see _with_key(), so
nothing that questions() gives back holds one. Every site answers in a shape of its own, and every job comes out of here in the one that
boards._job() makes. It also has these:

    site, there     which site it came from, and its address there
    closes          the day it is over, when the site says so. Such a job is never shown after that
    full            False when the site only sends the first lines of the posting
    contract        a word of the site's own for the kind of job, when it is none the desk knows, and None when it never says the kind

A place can have a point on the map too, under "at"."""
import datetime
import html
import itertools
import math
import re
import xml.etree.ElementTree as ElementTree
from typing import NamedTuple
from urllib.parse import quote, urlencode, urlsplit

from . import boards, close, keys, pay, places, shape
from .boards import line

UK, US, EVERY_COUNTRY = "United Kingdom", "United States", tuple(shape.COUNTRIES)
# Adzuna has a site of its own in each country, and its name at a job has to lead to that one.
ADZUNA = {US: "https://www.adzuna.com/", UK: "https://www.adzuna.co.uk/", "Canada": "https://www.adzuna.ca/", "Australia": "https://www.adzuna.com.au/",
          "Germany": "https://www.adzuna.de/", "France": "https://www.adzuna.fr/", "India": "https://www.adzuna.in/", "Brazil": "https://www.adzuna.com.br/"}
ASK = {
    "nhs": "https://www.jobs.nhs.uk/api/v1/search_xml?",
    "teaching": "https://teaching-vacancies.service.gov.uk/api/v1/jobs.json?",
    "himalayas": "https://himalayas.app/jobs/api/search?",
    "jobicy": "https://jobicy.com/api/jobs?",
    "arbeitnow": "https://www.arbeitnow.com/api/job-board-api?",
    "arbeitnow-uk": "https://www.arbeitnow.co.uk/api/job-board-api?",
    "reed": "https://www.reed.co.uk/api/1.0/search?",
    "adzuna": "https://api.adzuna.com/v1/api/jobs/",
    "usajobs": "https://data.usajobs.gov/api/search?",
}


class Site(NamedTuple):
    name: str
    page: str          # its address for people
    covers: str
    countries: tuple
    ways: tuple        # the ways of working its jobs can have
    field: str         # the field it is made for, and empty for any
    searched: bool     # False when it can't be searched, so that the desk reads its whole list
    credit: str        # what it wants to have said about itself
    parts: tuple = ()        # the parts of the United Kingdom it can be asked for
    hardly: tuple = ()       # and the ones of these where it has next to nothing
    closing: bool = False    # does it say until when somebody can apply? The others only say how long they list a job
    posted: str = "Posted"   # what its day means
    lacks: str = ""          # what none of its jobs says, so that it is said once and not for every job
    first: str = ""          # how long the first look takes, when that is long
    missing: str = "the oldest ones"   # what is missing when the desk stops at the limit
    key: str = ""            # the page where somebody gets the free key it wants. Empty when it wants none
    before: str = ""         # what somebody should know before they sign up there
    also: str = ""           # what it gets besides the words it searches for and the key
    fresh: int = 0           # its jobs are not shown any more so many days after the look they came in
    framed: bool = False     # its name has to stand at every job of it, in a frame as big as it wants, and lead to its own site
    follow: bool = True      # may the desk go to an employer it only knows from here?


# In this order. When two of them have the same job, the first one wins, but Adzuna never does, see same_first().
SITES = {
    "nhs": Site("NHS Jobs", "https://www.jobs.nhs.uk/", "Health care in England and Wales, its offices too.", (UK,), ("hybrid", "on site"),
                "Health care", True, "The jobs come from NHS Jobs, and each one links to its posting there.", ("ENG", "SCT", "WLS"), ("SCT",), closing=True,
                lacks="NHS Jobs sends only the first lines of a posting and does not say if a job is full time or part time.",
                missing="the ones that match least"),
    "teaching": Site("Teaching Vacancies", "https://teaching-vacancies.service.gov.uk/", "Schools and colleges in England, their offices too.", (UK,),
                     ("hybrid", "on site"), "Teaching", False, "Contains public sector information licensed under the Open Government Licence v3.0.", ("ENG",),
                     closing=True, first="The first look at Teaching Vacancies takes about a minute and a half."),
    "himalayas": Site("Himalayas", "https://himalayas.app/", "Remote jobs in any field.", EVERY_COUNTRY, ("remote",), "", True,
                      "The jobs come from Himalayas, and each one links to its page there.", posted="Updated"),
    "jobicy": Site("Jobicy", "https://jobicy.com/", "Remote jobs in any field, of the last 7 days.", EVERY_COUNTRY, ("remote",), "", True,
                   "The jobs come from Jobicy, and each one links to its page there."),
    "arbeitnow": Site("Arbeitnow", "https://www.arbeitnow.com/", "Any field, mostly offices, in the United Kingdom, Germany and France.",
                      (UK, "Germany", "France"), ("remote", "hybrid", "on site"), "", False,
                      "The jobs come from Arbeitnow, and each one links to its page there.", ("ENG", "SCT", "WLS", "NIR")),
    "reed": Site("Reed", "https://www.reed.co.uk/", "Any field in the United Kingdom.", (UK,), ("hybrid", "on site"), "", True,
                 "The jobs come from Reed, and each one links to its page there.", lacks="Reed sends only the first lines of a posting and does not say what kind of job it is.",
                 missing="some of them", key="https://www.reed.co.uk/developers/jobseeker",
                 before="Its terms come with the key, and nobody has read them for this desk. So read them yourself before you tick the box."),
    "adzuna": Site("Adzuna", ADZUNA[US], f"Any field, in {len(ADZUNA)} countries.", tuple(ADZUNA), ("hybrid", "on site"), "", True,
                   "The jobs come from Adzuna. Each one has that name beside it, and its title leads there first.",
                   lacks="Adzuna sends only the first lines of a posting. Some of its pay is a guess of its own, and that is left out here.",
                   key="https://developer.adzuna.com/signup", before="It has two parts, an application id and a key. Both come right away, and no payment details are needed. "
                   "Adzuna writes the application id into the links it sends, so that part is no secret.", fresh=7, framed=True, follow=False),
    "usajobs": Site("USAJOBS", "https://www.usajobs.gov/", "Jobs with the US government. Most of them are only for citizens of the United States.", (US,),
                    ("remote", "hybrid", "on site"), "", True, "The jobs come from USAJOBS, and each one links to its announcement there. Job desk has nothing to do with the US "
                    "government.", closing=True, key="https://developer.usajobs.gov/apirequest/", before="Its form asks for your name, your mail address, a phone number and a company or "
                    "agency, and the key comes by mail. Put that same mail address into .env too.", also="your mail address"),
}


class Limit(NamedTuple):
    """Pages for a title of the person's own, pages for a close name, and questions in one look. Nobody is asked without an end."""
    own: int
    close: int
    all: int


# A free key has a limit that nobody names, so where one is needed ten questions are enough for a look.
LIMITS = {"nhs": Limit(3, 2, 30), "teaching": Limit(150, 0, 150), "himalayas": Limit(5, 2, 40), "jobicy": Limit(3, 3, 9), "arbeitnow": Limit(15, 0, 30),
          "reed": Limit(2, 1, 10), "adzuna": Limit(2, 1, 10), "usajobs": Limit(2, 1, 10)}
PAGE = {"reed": 100, "adzuna": 50, "usajobs": 500}   # jobs in one answer, at the sites where the desk goes by that number


# ---------------------------------------------------------------- which sites suit somebody
def _home(me: dict):
    return shape.home_of(me["place"])[0]


def _outside(site: str, me: dict) -> str:
    """The part of the United Kingdom somebody lives in, when this site has no jobs there."""
    home, parts = _home(me), SITES[site].parts
    return "" if not home or home.country != UK or not parts or home.state in parts else _PARTS[home.state]


def _why_not(site: str, me: dict) -> str:
    """What does not suit: country, part or way. Empty when it does."""
    it, wanted = SITES[site], (me["place"]["country"], *me["place"]["also"])
    if not set(it.countries) & set(wanted):
        return "country"
    if it.searched and _outside(site, me):   # it can only be asked for a town in the other parts
        return "part"
    return "" if set(it.ways) & set(me["place"]["ways"]) else "way"


def offered(me: dict) -> list[str]:
    """A site is offered when it covers one of the countries and one of the ways of working."""
    return [site for site in SITES if not _why_not(site, me)]


def _chosen(me: dict) -> list[str]:
    """The sites with a tick, also one whose key is gone. As long as the person has not chosen any, they are the ones that also cover their field. One that
    wants a key is never among those, because only the person can say that it gets what they look for."""
    if shape.mind(me) == "yes":
        return []
    chosen = me.get("search", {}).get("sites")
    if chosen is not None:
        return [site for site in offered(me) if site in chosen]
    return [site for site in offered(me) if not SITES[site].key and SITES[site].field in ("", me["work"]["industry"]) and not _outside(site, me)
            and not elsewhere(site, me)]


def ticked(me: dict) -> list[str]:
    """The sites that are asked: the ones with a tick, as long as the key is there where one is needed."""
    return [site for site in _chosen(me) if keys.there(site)]


def without_key(me: dict) -> list[str]:
    """The ones that have a tick and no key any more. The tick stays, and nobody asks them."""
    return [site for site in _chosen(me) if not keys.there(site)]


def none(me: dict, where: str = "") -> str:
    """Why there is no site to ask, as the first half of a sentence. `where` is for a page that has no ticks itself."""
    return f"No job site that you ticked{where} has its key" if without_key(me) else f"No job site is ticked{where}"


def page_of(site: str, me: dict) -> str:
    """The site's own address for people. Adzuna has one for each country."""
    return next((ADZUNA[country] for country in (me["place"]["country"], *me["place"]["also"]) if country in ADZUNA), ADZUNA[US]) if site == "adzuna" else SITES[site].page


def how_to(site: str) -> dict:
    """How somebody gets the key for this site: the words of a fold, and what is in it. Each line comes in pieces, and the ones with an address are links."""
    it, still = SITES[site], keys.missing(site)
    begun = [[{"words": f"{shape.join(still)} {'is' if len(still) == 1 else 'are'} not in .env yet, or what is there can't be right.", "url": ""}]] if still and keys.begun(site) else []
    if still and keys.misnamed():
        begun = [[{"words": "There is a file called .env.txt in the desk's folder. Windows can hide that ending. Take it away, so that the file is called .env.", "url": ""}]]
    return {"name": "Get your free key", "lines": [*begun, [
        {"words": f"{it.name} gives everybody a free key of their own. Sign up on ", "url": ""}, {"words": "its page for developers", "url": it.key},
        {"words": ", put the key into the file .env in the desk's folder, load this page again and tick the box. The file .env.example shows how that looks.", "url": ""}],
        [{"words": it.before, "url": ""}],
        [{"words": f"The key stays in that file. git ignores it, and the desk gives it to nobody but {it.name}.", "url": ""}]]}


def framed(link: str) -> dict | None:
    """The name that has to stand at a job behind this address, for a place that only knows the address, like the tracker."""
    try:
        host = (urlsplit(link).hostname or "").removeprefix("www.")
    except ValueError:   # somebody wrote it into the tracker by hand
        host = ""
    home = next((home for home in ADZUNA.values() if host and (host == urlsplit(home).hostname[4:] or host.endswith(f".{urlsplit(home).hostname[4:]}"))), None)
    return {"words": SITES["adzuna"].name, "url": home, "framed": True} if home else None


def lasting(link: str) -> str:
    """The part of an address that is the same at every look. Behind the question mark of its links Adzuna writes something new each time."""
    return link.partition("?")[0] if link and framed(link) else link


def may_follow(v: dict) -> bool:
    """May the desk go to the employer of this job? Adzuna does not want that for one that is only known from there, so nobody is followed, offered or named
    to an AI because of its jobs."""
    return any(not site or SITES[site].follow for site in (v["site"], *(one["site"] for one in v["also_on"])))


def same_first(some) -> list[str]:
    """The sites in the order in which they win when two have the same job. Adzuna only leads to jobs that are posted elsewhere, so it comes last."""
    return sorted(some, key=lambda site: not SITES[site].follow)


def elsewhere(site: str, me: dict) -> str:
    """Why NHS Jobs has nothing for somebody in Scotland or in Northern Ireland, in one sentence. Empty for every other site and everybody else."""
    home, it = _home(me), SITES[site]
    if site != "nhs" or not home or home.country != UK or (home.state in it.parts and home.state not in it.hardly):
        return ""
    return f"The health service in {_PARTS[home.state]} posts its jobs on a site of its own, which the desk can't read."


def names_of(some) -> str:
    return shape.join(SITES[site].name for site in some)


def left_out(me: dict) -> list[str]:
    """Why a site is not offered, one sentence for each reason."""
    wanted, ways = [me["place"]["country"], *me["place"]["also"]], shape.join(me["place"]["ways"], "or") or "no way of working"
    by = {}
    for site in SITES:
        if why := _why_not(site, me):
            by.setdefault((why, why == "way" and SITES[site].ways == ("remote",)), []).append(site)
    said = []
    for (why, only_remote), some in by.items():
        one = len(some) == 1
        if why == "country":
            said.append(f"{names_of(some)} {'has' if one else 'have'} nothing in {shape.join(map(shape.the, wanted), 'or')}.")
        elif why == "part":
            said.append(" ".join(filter(None, (f"{names_of(some)} can't be asked for a town in {_outside(some[0], me)}.", *(elsewhere(site, me) for site in some)))))
        elif only_remote:
            said.append(f"{names_of(some)} only {'has' if one else 'have'} remote jobs, and you asked for {ways}.")
        else:
            said.append(f"{names_of(some)} never {'says' if one else 'say'} that a job is remote, and you asked for {ways}.")
    return said


def note(me: dict) -> str:
    """What somebody has to know when no site has jobs at a place in their country, or when the health service there posts elsewhere."""
    country = me["place"]["country"]
    if (why := elsewhere("nhs", me)) and (me["work"]["industry"] == SITES["nhs"].field or "nhs" in ticked(me)):
        return why
    if any(country in it.countries and it.ways != ("remote",) and not it.key for it in SITES.values()):
        return ""
    if with_key := [site for site, it in SITES.items() if it.key and country in it.countries]:
        return _only_with_a_key(me, with_key)
    return f"No open job site that the desk can ask covers {shape.the(country)} itself." + (
        " What comes in is remote work that you can do from there." if "remote" in me["place"]["ways"] else " The ones it can ask only have remote jobs.")


def _only_with_a_key(me: dict, some: list[str]) -> str:
    """For somebody in a country where only these sites have jobs at a place. It is gone as soon as one of them is asked, and it is nothing to somebody
    who only wants to work from home."""
    if not set(me["place"]["ways"]) - {"remote"} or set(some) & set(ticked(me)):
        return ""
    where = f"around {me['place']['city']}" if me["place"]["city"] else f"in {shape.the(me['place']['country'])}"
    if ready := [site for site in some if keys.there(site)]:
        one = len(ready) == 1
        return f"{names_of(ready)} {'has' if one else 'have'} the jobs {where}, and your key{'' if one else 's'} for {'it is' if one else 'them are'} there. Tick {'it' if one else 'one of them'}, and the next look asks for them."
    free = f"{names_of(some)} have the jobs {where}, and each of them gives you a free key." if len(some) > 1 else f"{names_of(some)} has the jobs {where}, and it gives you a free key."
    return f"Without a key the desk {'only finds remote jobs' if 'remote' in me['place']['ways'] else 'finds no jobs'} for you. {free}"


# ---------------------------------------------------------------- what a site hears
class Search(NamedTuple):
    """The only answers a job site can hear about. The questions are made from this and from nothing else."""
    own: tuple        # the titles, without senior, junior and lead, because those make no difference
    close: tuple      # and the names close to them
    country: str
    city: str
    distance: str
    also: tuple


_LEVEL = re.compile(r"\b(?:" + "|".join(shape._LEVELS) + r")\b\.?", re.I)
_PARTS = {"ENG": "England", "SCT": "Scotland", "WLS": "Wales", "NIR": "Northern Ireland"}


def search(me: dict) -> Search:
    own = {}
    for title in me["work"]["titles"]:
        name = " ".join(_LEVEL.sub(" ", title).split()).strip(" ,/-")
        name = " ".join((name if shape._words(name) else title).split())[:100]
        if shape.needed(name):
            own.setdefault(shape.needed(name), name)
    own = {need: name for need, name in own.items() if not any(other < need for other in own)}   # who asks for Nurse gets every Staff Nurse
    place = me["place"]
    return Search(tuple(own.values()), tuple(close.names(me["work"]["titles"])), place["country"], place["city"], place["distance"], tuple(place["also"]))


class Question(NamedTuple):
    address: str
    pages: int         # and not one more
    names: tuple = ()  # the names it asks for, or the countries whose list it is
    best: bool = False    # the best ones come first, so the desk can stop when no title fits any more
    country: str = ""     # the one it is for, at a site that has a list for each of them
    remote: bool = False  # only for work from home


def _code(country: str) -> str:
    return next(code for code, name in places._WORLD["names"].items() if name == country)


def _ask(site: str, **words) -> str:
    return ASK[site] + urlencode(words, quote_via=quote)


def _whole(who: Search, unit: str) -> int:
    """The distance as a whole number of miles or km, and never less than the person said."""
    number, own = who.distance.split()
    return max(1, math.ceil(float(number) * (1 if own == unit else 0.621371 if unit == "miles" else 1.609344)))


def _near(who: Search) -> dict:
    """The town for NHS Jobs, which wants miles and the part of the country. Without a town it gets nothing about the place."""
    if who.country != UK or not who.city:
        return {}
    home = shape.home_of({"city": who.city, "country": UK})[0]
    return {"location": who.city.split(",")[0].strip(), "distance": _whole(who, "miles"), "countryCode": f"GB-{home.state if home and home.state in SITES['nhs'].parts else 'ENG'}"}


def _nhs_questions(who: Search) -> list[Question]:
    """It takes any of the words, also with quote marks around them, and sends the best ones first. So one title at a time, and no other order."""
    return [Question(_ask("nhs", keyword=name, **_near(who), limit=100), LIMITS["nhs"][n], (name,), True) for n in (0, 1) for name in who[n]]


def _teaching_questions(who: Search) -> list[Question]:
    return [Question(ASK["teaching"], LIMITS["teaching"].own)]


def _arbeitnow_questions(who: Search) -> list[Question]:
    """It has a list for each part of Europe. The one of the United Kingdom has an address of its own."""
    wanted = {who.country, *who.also}
    return [Question(ASK[name], LIMITS["arbeitnow"].own, there) for name, there in (("arbeitnow-uk", (UK,)), ("arbeitnow", ("Germany", "France"))) if wanted & set(there)]


def _himalayas_questions(who: Search) -> list[Question]:
    return [Question(_ask("himalayas", q=name, country=_code(country), sort="recent"), LIMITS["himalayas"][n], (name,))
            for n in (0, 1) for name in who[n] for country in (who.country, *who.also)]


# Jobicy has names of its own for places. For a country it has no name for, the part of the world has to do.
_GEO = {"United States": "usa", UK: "uk", "United Arab Emirates": "united-arab-emirates", "Egypt": "emea", "Saudi Arabia": "emea", "Nigeria": "emea",
        "Kenya": "emea", "India": "apac"}


def _geo(who: Search) -> list[str]:
    return list(dict.fromkeys(_GEO.get(country, country.lower()) for country in (who.country, *who.also)))


def _jobicy_questions(who: Search) -> list[Question]:
    """Names with a comma between them mean any of them, and all of them together may have 140 letters."""
    tags = []
    for name in (*who.own, *who.close):
        name = " ".join(name.replace(",", " ").replace('"', " ").split())
        if len(name) > 1:
            if tags and len(",".join([*tags[-1], name])) <= 140:
                tags[-1].append(name)
            else:
                tags.append([name])
    return [Question(_ask("jobicy", count=100, geo=",".join(_geo(who)), tag=",".join(some)), LIMITS["jobicy"].own, tuple(some)) for some in tags]


def _in_turn(who: Search) -> tuple:
    """The titles, and the names close to them: the first one of each title, then the second one of each. Where a look has few questions, no title goes
    without a close name then."""
    rows = [[name for name in close.names([title]) if name in who.close] for title in who.own]
    mixed = [name for turn in itertools.zip_longest(*rows) for name in turn if name]
    return who.own, tuple(dict.fromkeys([*mixed, *who.close]))


def _near_reed(who: Search) -> dict:
    return {"locationName": who.city, "distanceFromLocation": _whole(who, "miles")} if who.country == UK and who.city else {}


def _reed_questions(who: Search) -> list[Question]:
    return [Question(_ask("reed", keywords=name, **_near_reed(who), resultsToTake=PAGE["reed"]), LIMITS["reed"][n], (name,)) for n in (0, 1) for name in _in_turn(who)[n]]


def _near_adzuna(who: Search) -> dict:
    """It measures in km and takes five of them when nobody says how many."""
    return {"where": who.city, "distance": _whole(who, "km")} if who.country in ADZUNA and who.city else {}


def _adzuna_lands(who: Search) -> list[str]:
    return [country for country in (who.country, *who.also) if country in ADZUNA]


def _adzuna_questions(who: Search) -> list[Question]:
    """The country and the page are in the middle of its address. The person's own titles come first, and for those their own country."""
    return [Question(f"{ASK['adzuna']}{_code(country).lower()}/search/{{page}}?" + urlencode(
                {"title_only": name, **(_near_adzuna(who) if country == who.country else {}), "results_per_page": PAGE["adzuna"], "sort_by": "date"}, quote_via=quote),
                     LIMITS["adzuna"][n], (name,), country=country) for n in (0, 1) for country in _adzuna_lands(who) for name in _in_turn(who)[n]]


def _near_usajobs(who: Search) -> dict:
    """It goes by its own names for places, and those have the whole name of the state behind the town: Atlanta, Georgia. Two letters are not enough, and it
    calls the capital Washington DC, District of Columbia."""
    if who.country != US or not who.city:
        return {}
    town, _, letters = map(str.strip, who.city.partition(","))
    home = shape.home_of({"city": who.city, "country": US})[0]
    code = home.state if home else letters.upper()
    state = next((name for name, part in places._PART.items() if part == (US, code)), "")
    town = "Washington DC" if code == "DC" and home else town
    return {"LocationName": f"{town}, {state}" if state else who.city, "Radius": _whole(who, "miles")}


def _usajobs_questions(who: Search) -> list[Question]:
    """Only what everybody can apply for. Around a town it does not say if it leaves out the work from home, so for somebody with a town it is asked for all of
    that once, without any title. That is the biggest answer, so it comes last, and a place among the questions is kept for it."""
    near = _near_usajobs(who)
    rest = {"HiringPath": "public", "ResultsPerPage": PAGE["usajobs"], "SortField": "openingdate", "SortDirection": "desc"}
    own, others = ([Question(_ask("usajobs", PositionTitle=name, **near, **rest), LIMITS["usajobs"][n], (name,)) for name in _in_turn(who)[n]] for n in (0, 1))
    at_home = [Question(_ask("usajobs", RemoteIndicator="True", **rest), LIMITS["usajobs"].own, ("remote work",), remote=True)] if near and own else []
    room = LIMITS["usajobs"].all - len(at_home)
    return [*own, *others][:room] + at_home + [*own, *others][room:]


ASKING = {"nhs": _nhs_questions, "teaching": _teaching_questions, "himalayas": _himalayas_questions, "jobicy": _jobicy_questions,
          "arbeitnow": _arbeitnow_questions, "reed": _reed_questions, "adzuna": _adzuna_questions, "usajobs": _usajobs_questions}


def questions(site: str, who: Search) -> list[Question]:
    """What the site is asked, before anybody asks it. Only the number of the page and the key are not in these addresses."""
    return ASKING[site](who)[:LIMITS[site].all]


def beyond(site: str, who: Search) -> list[Question]:
    """What nobody asks, because one look has no more questions than that."""
    return ASKING[site](who)[LIMITS[site].all:]


def _never_asked(site: str, who: Search) -> set:
    """The names that are in none of the questions of a look."""
    return {name for one in beyond(site, who) for name in one.names} - {name for one in questions(site, who) for name in one.names}


def _far(number: int, unit: str) -> str:
    return f"{number} {unit}{'' if number == 1 else 's'}"


def _place_words(site: str, who: Search) -> list[str]:
    """What the site hears about the place, in words."""
    if site == "nhs":
        near = _near(who)
        return [near["location"], _PARTS[near["countryCode"][3:]], _far(near["distance"], "mile")] if near else []
    if site == "reed":
        return [who.city, _far(_whole(who, "miles"), "mile")] if _near_reed(who) else []
    if site == "usajobs":
        return [near["LocationName"], _far(near["Radius"], "mile")] if (near := _near_usajobs(who)) else []
    if site == "adzuna":   # with many titles a look does not get to every country, and nobody says then that it does
        return [*([who.city, f"{_whole(who, 'km')} km"] if _near_adzuna(who) else []), *map(shape.the, dict.fromkeys(one.country for one in questions(site, who)))]
    if site == "jobicy":
        return [{"emea": "Europe, the Middle East and Africa", "apac": "Asia and the Pacific"}.get(geo) or shape.the(country) for geo, country in
                {_GEO.get(one, one.lower()): one for one in reversed((who.country, *who.also))}.items()][::-1]
    return [shape.the(country) for country in (who.country, *who.also)]


def exact(site: str, who: Search) -> list[str]:
    """Every word the site hears."""
    never = _never_asked(site, who)
    return [*(name for name in (*who.own, *who.close) if name not in never), *_place_words(site, who)] if SITES[site].searched else []


def gets(site: str, who: Search, name: str = "It") -> str:
    """What a site gets about the person, in one or two plain sentences."""
    if not SITES[site].searched:
        return f"{name} gets nothing about you. The desk reads its whole list."
    if not who.own:
        return f"{name} gets nothing yet, because there is no job title in Set up."
    never = _never_asked(site, who)
    own, near = ("" if never.issuperset(some) else "some of " if never & set(some) else "all" for some in (who.own, who.close))
    names = [f"{own.replace('all', '')}your titles", *([f"{near.replace('all', '')}the names close to them"] if near else [])]
    also = f" It also gets {SITES[site].also}, because it asks for one." if SITES[site].also else ""
    return f"{name} gets {shape.join([*names, *_place_words(site, who)])}.{also}"


def with_them(site: str) -> str:
    """What goes along with the words to a site that wants a key. Empty for the others."""
    it = SITES[site]
    return "" if not it.key else f" It also gets your key and {it.also}, because it asks for one." if it.also else " It also gets your key."


KEPT = ("your name", "your pay", "your private answers", "your tracker", "your memory")
STAYS = f"No job site gets {shape.join(KEPT, 'or')}."


def stays(me: dict) -> str:
    """What no job site gets. A name is often a part of a mail address, so for somebody who can tick USAJOBS that is said."""
    if "usajobs" not in offered(me):
        return STAYS
    return f"No job site gets {shape.join(KEPT[1:], 'or')}. Your name stays here too, unless it is in the mail address that USAJOBS asks for."


def stays_here(me: dict) -> str:
    """The same for the next look, which only asks the ticked ones."""
    if "usajobs" not in ticked(me):
        return f"{shape.first_up(shape.join(KEPT))} stay here."
    return f"{shape.first_up(shape.join(KEPT[1:]))} stay here. So does your name, unless it is in your mail address."


def panel(me: dict, employers: str, chat: str) -> dict:
    """The lines of the panel in Set up that are different for somebody whose field is searched. `employers` says who sees which employers they ask
    for, and `chat` what Claude gets in Claude Code."""
    some, follows, who = ticked(me), len(shape.named(me)), search(me)
    read = f"The {f'{follows} employers' if follows > 1 else 'one employer'} you follow" if follows else "Nobody by name"
    asks = f"the job site{'s' if len(some) > 1 else ''} you ticked, {names_of(some)}"
    when, itself = "each time you press the button on Today or on the Job board" + shape.and_by_itself(me), shape.and_by_itself(me)
    whose = f"{read}, and {asks}, {when}." if follows and some else f"{read}. It asks {asks}, {when}." if some else (
        f"{read}, each time you press the button on Today{itself}. {none(me)}." if follows else f"Nobody's yet. {none(me)}, so Today stays empty.")
    leaves = [employers, *(gets(site, who, SITES[site].name).replace(" The desk reads its whole list.", "") for site in some), chat]
    suits = offered(me)
    locked = [site for site in suits if not keys.there(site)]
    first = f" {names_of(locked)} need{'s' if len(locked) == 1 else ''} a free key first." if locked else ""
    never = f"{shape.first_up(shape.join(KEPT))}." if "usajobs" not in some else (
        f"{shape.first_up(shape.join(KEPT[1:]))}. Your name only when it is in your mail address, which USAJOBS gets.")
    return {"Whose jobs it reads": whose, "Leaves your computer": " ".join(filter(None, leaves)) or "Nothing.",
            "Job sites that suit your answers": f"{names_of(suits)}. You tick them on the Job board.{first}" if suits else "None. The Job board says why.",
            "Never goes to a job site": never}


# ---------------------------------------------------------------- the shapes
def _said(words) -> str:
    return line(html.unescape(words if isinstance(words, str) else ""))


def _until(when) -> str:
    """The moment a job is over, on this computer's clock, or only the day when the site gives no more."""
    try:
        if isinstance(when, str) and len(when) == 10:
            return datetime.date.fromisoformat(when).isoformat()
        moment = datetime.datetime.fromisoformat(when) if isinstance(when, str) else datetime.datetime.fromtimestamp(when, datetime.timezone.utc)
        return moment.astimezone().isoformat(timespec="minutes")
    except (ValueError, TypeError, OverflowError, OSError):
        return ""


def over(closes: str, now: datetime.datetime) -> bool:
    """Is this job over? On its last day it is still open."""
    return bool(closes) and (now.date().isoformat() > closes if len(closes) == 10 else now > datetime.datetime.fromisoformat(closes))


def _with_period(words: str, least: int, by_the_hour: bool = False) -> str:
    """Pay in a field that means a year and does not say so. An amount that can't be one is left alone."""
    found = pay.read(words)
    if not found or found["per"]:
        return words
    return f"{words} a year" if found["low"] >= least else f"{words} an hour" if by_the_hour and found["high"] < 100 else words


_POSTCODE = re.compile(r",?\s*\b([A-Z]{1,2})\d[A-Z\d]?\s*(?:\d[A-Z]{2})?\s*$")


def _with_postcode(town: str, code: str, where: str = UK) -> dict:
    """A place in the United Kingdom. Of the postcode only the letters it starts with are kept, because they say in which corner it is."""
    letters, town = _POSTCODE.fullmatch(code.upper()), line(town)
    town = town.title() if town == town.upper() and len(town) > 3 else town   # some employers write their town in capitals
    return boards._spot(town, where) | ({"area": letters[1]} if letters else {})


def _nhs(one: ElementTree.Element) -> dict:
    """Bank and locum work is temporary work under other names. The pay is for a year or for an hour, and nobody says which: 10,000 pounds or more is
    taken for a year, and less than 100 for an hour."""
    said = {name: _said(one.findtext(name)) for name in ("id", "reference", "title", "description", "employer", "type", "salary", "url")}
    towns = [(said, _POSTCODE.search(said)) for said in dict.fromkeys(_said(spot.text) for spot in one.iter("location"))]
    towns = [(town[:code.start()], code[0].strip(" ,")) if code else (town, "") for town, code in towns]
    kind, url = said["type"], boards.link(said["url"])
    return boards._job(id=said["reference"] or said["id"], employer=line(said["employer"], 80), title=said["title"], posted=boards._day((one.findtext("postDate") or "")[:10]),
                       url=url, spots=[_with_postcode(*one) for one in dict.fromkeys(towns or [("", "")])], employment_type="Temporary" if kind in ("Bank", "Locum") else kind,
                       contract=kind, stated=_with_period(said["salary"], 10_000, True), text=said["description"], site="nhs", there=url,
                       closes=_until((one.findtext("closeDate") or "").strip()), full=False)


def _teaching(j: dict) -> dict:
    where, money = (j.get("jobLocation") or {}).get("address") or {}, ((j.get("baseSalary") or {}).get("value") or {})
    stated, url = _said(money.get("value")), boards.link(j.get("url"))
    return boards._job(id=urlsplit(url).path.rpartition("/")[2] or str(j["url"]), employer=line(_said((j.get("hiringOrganization") or {}).get("name")), 80),
                       title=_said(j["title"]), posted=boards._day((j.get("datePosted") or "")[:10]), url=url,
                       spots=[_with_postcode(where.get("addressLocality") or where.get("addressRegion") or "", where.get("postalCode") or "", where.get("addressCountry") or "")],
                       employment_type=", ".join(j.get("employmentType") or []).replace("_", " ").lower(),
                       stated=_with_period(stated, 1000) if money.get("unitText") == "YEAR" else stated, text=boards._text(j.get("description")),
                       site="teaching", there=url, closes=_until(j.get("validThrough")), full=True)


_EVERY = {"annual": "year", "hourly": "hour", "daily": "day", "weekly": "week", "monthly": "month", "yearly": "year"}


def _amounts(low, high, money, period) -> dict:
    """Two weeks are no period the desk knows, so that pay is given by the week."""
    if period == "fortnightly":
        low, high, period = (end / 2 if end else end for end in (low, high)), None, "weekly"
        low, high = low
    return boards._pay([(low, high, money, _EVERY.get(str(period).lower(), ""))])


def _himalayas(j: dict) -> dict:
    there = [places.country(one) or line(one) for one in j.get("locationRestrictions") or []]
    words = f"{len(there)} countries" if len(there) > 4 else shape.join(map(shape.the, there), "or") or "anywhere"
    kind, link = _said(j.get("employmentType")), boards.link(j.get("applicationLink"))   # the link stays the way Himalayas gives it, because it asks for that
    return boards._job(id=urlsplit(j["guid"]).path.strip("/"), employer=line(_said(j.get("companyName")), 80), title=_said(j["title"]),
                       posted=boards._day((j.get("pubDate") or 0) * 1000), url=link, spots=[{"words": words, "country": "", "way": "remote", "open": there}],
                       employment_type=kind, contract="" if kind == "Other" else kind, text=boards._text(j.get("description")), site="himalayas",
                       there=boards.link(j["guid"]) or link, closes=_until(j.get("expiryDate")), full=True,
                       **_amounts(j.get("minSalary"), j.get("maxSalary"), j.get("currency"), j.get("salaryPeriod") or "annual"))


_REGIONS = {   # in words, and which of the countries of the desk are in it
    "EMEA": ("Europe, the Middle East and Africa", (UK, "Germany", "France", "Egypt", "United Arab Emirates", "Saudi Arabia", "Nigeria", "Kenya")),
    "Europe": ("Europe", (UK, "Germany", "France")), "APAC": ("Asia and the Pacific", ("Australia", "India", "Philippines")), "LATAM": ("Latin America", ("Brazil",))}


def _jobicy_spot(said: str) -> dict:
    parts = [part for part in map(str.strip, said.split(",")) if part]
    if "Anywhere" in parts:
        return {"words": "anywhere", "country": "", "way": "remote", "open": []}
    known = [_REGIONS.get(part) or ((shape.the(one), (one,)) if (one := places.country(part)) else None) for part in parts]
    if not known or None in known:   # a part of the world nobody has heard of. The words are shown, and nobody guesses
        return {"words": said, "country": "", "way": "remote"}
    return {"words": shape.join((words for words, _ in known), "or"), "country": "", "way": "remote",
            "open": list(dict.fromkeys(country for _, some in known for country in some))}


def _jobicy(j: dict) -> dict:
    link, kinds = boards.link(j.get("url")), [_said(one) for one in j.get("jobType") or []]
    return boards._job(id=str(j["id"]), employer=line(_said(j.get("companyName")), 80), title=_said(j["jobTitle"]), posted=boards._day(j.get("pubDate")), url=link,
                       spots=[_jobicy_spot(_said(j.get("jobGeo")))], employment_type=", ".join(kinds), text=boards._text(j.get("jobDescription")), site="jobicy",
                       there=link, closes=_until(j.get("expiryDate")), full=True,
                       **_amounts(j.get("salaryMin"), j.get("salaryMax"), j.get("salaryCurrency"), j.get("salaryPeriod")))


_HERE = {"www.arbeitnow.co.uk": UK, "www.arbeitnow.com": "Germany", "www.arbeitnow.fr": "France", "www.arbeitnow.ch": "Switzerland", "www.arbeitnow.nl": "Netherlands"}


def _in_the_list_of(words: str, here: str) -> str:
    """Bristol can be in several countries. On the list of the United Kingdom it is the one there."""
    sure = not here or places.find_place(words, listing=True).countries
    return "" if sure or not places.find_place(f"{places.bare(words)}, {here}", listing=True).towns else here


def _arbeitnow(j: dict) -> dict:
    """Employers are in small letters now and then, and then the way the posting writes them is better. Not remote can mean hybrid or on site."""
    link, name, text = boards.link(j.get("url")), line(_said(j.get("company_name")), 80), boards._text(html.unescape(j.get("description") or ""))
    here = _HERE.get(urlsplit(link).hostname, "")
    spots = [spot | {"way": spot["way"] or ("remote" if j.get("remote") is True else ""), "country": _in_the_list_of(spot["words"], here)}
             for spot in places.spots(_said(j.get("location")))]
    return boards._job(id=str(j["slug"]), employer=name if name != name.lower() or not name else boards.written(name, [text]), title=_said(j["title"]),
                       posted=boards._day((j.get("created_at") or 0) * 1000), url=link, spots=spots, employment_type=", ".join(map(_said, j.get("job_types") or [])),
                       text=text, site="arbeitnow", there=link, closes="", full=True)


# The three with a key. Each of them also hears which question its answer belongs to.
def _british(day) -> str:
    """25/12/2026, the way a computer writes it."""
    found = re.fullmatch(r"(\d\d?)/(\d\d?)/(\d{4})", day if isinstance(day, str) else "")
    return boards._day(f"{found[3]}-{found[2]:0>2}-{found[1]:0>2}") if found else ""


def _by_size(low, high, money: str) -> dict:
    """Pay without a period. 10,000 or more is taken for a year and less than 100 for an hour, as at NHS Jobs. Anything else stays without one."""
    ends = [end for end in (low, high) if isinstance(end, (int, float)) and end]
    return boards._pay([(low, high, money, "year" if ends and min(ends) >= 10_000 else "hour" if ends and max(ends) < 100 else "")])


def _reed(j: dict, asked: Question) -> dict:
    """The search never says what kind of job it is."""
    link = boards.link(j.get("jobUrl"))
    return boards._job(id=str(j["jobId"]), employer=line(_said(j.get("employerName")), 80), title=_said(j["jobTitle"]), posted=_british(j.get("date")), url=link,
                       spots=[boards._spot(_said(j.get("locationName")), UK)], contract=None, text=boards._text(j.get("jobDescription")), site="reed", there=link,
                       closes=_until(_british(j.get("expirationDate"))), full=False, **_by_size(j.get("minimumSalary"), j.get("maximumSalary"), j.get("currency") or "GBP"))


def _point(one: dict, north: str, east: str) -> dict:
    """Where on the map a job is, when the site says so."""
    at = [one.get(north), one.get(east)]
    return {"at": at} if all(isinstance(end, (int, float)) and end for end in at) and abs(at[0]) <= 90 and abs(at[1]) <= 180 else {}


def _adzuna_spot(j: dict, country: str) -> dict:
    """The place comes from the biggest part to the smallest: US, Maryland, Montgomery County, Bethesda. Where towns go by their state, that one stands behind
    the town. A point only counts for a town, because the one for a whole state is somewhere in the middle of it."""
    where = j.get("location") or {}
    parts = [_said(one) for one in where.get("area") or []][1:]
    words = f"{parts[-1]}, {parts[0]}" if len(parts) > 1 and country in shape.ADD_THE_STATE and country != UK else _said(where.get("display_name")) or ", ".join(parts[::-1])
    return boards._spot(words, country) | (_point(j, "latitude", "longitude") if len(parts) > 1 else {})


def _adzuna(j: dict, asked: Question) -> dict:
    """A guess at the pay is no pay. The amounts are in the money of the country, and only where people give their pay by the year does a high one mean that."""
    sure, money = str(j.get("salary_is_predicted")) == "0", shape.COUNTRIES[asked.country]
    kinds = [_said(j.get(name)).replace("_", " ") for name in ("contract_time", "contract_type")]
    amounts = _by_size(j.get("salary_min"), j.get("salary_max"), money[0]) if sure and asked.country != "India" and money[1] == "year" else (
        boards._pay([(j.get("salary_min"), j.get("salary_max"), money[0], "")]) if sure else {})
    return boards._job(id=str(j["id"]), employer=line(_said((j.get("company") or {}).get("display_name")), 80), title=line(boards._text(j["title"])),
                       posted=boards._day(j.get("created")), url=boards.link(j.get("redirect_url")),   # the link stays the way it came, because Adzuna wants that
                       spots=[_adzuna_spot(j, asked.country)], employment_type=", ".join(filter(None, kinds)), contract=shape.first_up(kinds[1]),
                       text=boards._text(j.get("description")), site="adzuna", there=ADZUNA[asked.country], closes="", full=False, **amounts)


_US_KINDS = {"Term": "Fixed term", "Internships": "Internship"}   # its own words for two kinds the desk knows by another name
_US_RATES = {"PA": "year", "PH": "hour", "PD": "day", "PM": "month", "PW": "week", "BW": "two weeks"}


def _number(words):
    """Its amounts are words. None for anything else."""
    try:
        return float(words)
    except (TypeError, ValueError):
        return None


def _us_pay(some) -> dict:
    ranges = []
    for one in some or []:
        low, high, per = _number(one.get("MinimumRange")), _number(one.get("MaximumRange")), _US_RATES.get(one.get("RateIntervalCode"), "")
        if per == "two weeks":   # the desk knows no such period, so it is given by the week
            low, high, per = low and low / 2, high and high / 2, "week"
        ranges.append((low, high, "USD", per))
    return boards._pay(ranges)


def _usajobs(j: dict, asked: Question) -> dict:
    """An announcement can name hundreds of towns. Work from home has a mark of its own, and only when it is missing the question says it."""
    about = j["MatchedObjectDescriptor"]
    more = (about.get("UserArea") or {}).get("Details") or {}
    said = more.get("RemoteIndicator")
    remote = asked.remote if said is None else str(said).lower() == "true"
    names = [_said(one.get("Name")) for part in ("PositionSchedule", "PositionOfferingType") for one in about.get(part) or []]
    kinds = ", ".join(dict.fromkeys(_US_KINDS.get(name, name) for name in names if name))
    spots = [boards._spot(_said(one.get("LocationName")), one.get("CountryCode")) | (_point(one, "Latitude", "Longitude") if "," in (one.get("LocationName") or "") else {})
             for one in about.get("PositionLocation") or []]
    texts = [more.get("JobSummary"), more.get("MajorDuties"), about.get("QualificationSummary"), more.get("Education"), more.get("Requirements"), more.get("KeyRequirements"),
             more.get("OtherInformation")]
    link = boards.link(about.get("PositionURI"))
    return boards._job(id=str(j["MatchedObjectId"]), employer=line(_said(about.get("OrganizationName") or about.get("DepartmentName")), 80), title=_said(about["PositionTitle"]),
                       posted=boards._day((about.get("PublicationStartDate") or "")[:10]), url=link,
                       spots=[{"words": shape.the(US), "country": "", "way": "remote", "open": [US]}] if remote else spots or [boards._spot("", US)],
                       employment_type=kinds, contract=kinds, text="\n".join(boards._text(one) for part in texts for one in (part if isinstance(part, list) else [part]) if isinstance(one, str)),
                       site="usajobs", there=link, closes=_until((about.get("ApplicationCloseDate") or "")[:10]), full=bool(more.get("MajorDuties")),
                       **_us_pay(about.get("PositionRemuneration")))


SHAPES = {"nhs": _nhs, "teaching": _teaching, "himalayas": _himalayas, "jobicy": _jobicy, "arbeitnow": _arbeitnow, "reed": _reed, "adzuna": _adzuna, "usajobs": _usajobs}


# ---------------------------------------------------------------- one page of an answer
class Page(NamedTuple):
    jobs: list       # the way the site sent them
    more: str        # what comes behind the question for the next page. Empty on the last one
    out_of: int = 0  # how many pages there are, when the site says so


def _xml(said: bytes) -> ElementTree.Element:
    """A document can bring entities of its own, and a small one can grow until the computer stops. So one that declares anything is refused."""
    words = said.decode("utf-8")
    if re.search(r"<!\s*(?:doctype|entity)", words, re.I):
        raise ValueError("a document with declarations of its own")
    try:
        return ElementTree.fromstring(words.encode())
    except ElementTree.ParseError:   # Python does not count it among the wrong values
        raise ValueError("no whole document") from None


def _nhs_page(got: ElementTree.Element, n: int) -> Page:
    jobs, pages = list(got.iter("vacancyDetails")), int(got.findtext("totalPages") or 0)
    if got.tag != "nhsJobs":
        raise ValueError("something else than a list of jobs")
    return Page(jobs, f"&page={n + 1}" if jobs and n < pages else "", pages)


def _teaching_page(got: dict, n: int) -> Page:
    pages = int(got["meta"]["totalPages"])
    return Page(got["data"], f"page={n + 1}" if got["data"] and n < pages else "", pages)


def _arbeitnow_page(got: dict, n: int) -> Page:
    """Behind the last job of a list it goes on with jobs from the lists of other countries, and then `from` is empty."""
    return Page(got["data"], f"page={n + 1}" if got["data"] and got["links"].get("next") and got["meta"].get("from") else "")


def _himalayas_page(got: dict, n: int) -> Page:
    """A page before the last one can be short, so the desk goes on until a page is empty, or until it has seen as many as there are. Himalayas says
    that its count is never too low by more than a day."""
    return Page(got["jobs"], f"&page={n + 1}" if got["jobs"] and got.get("offset", 0) + len(got["jobs"]) < got.get("totalCount", math.inf) else "")


def _jobicy_page(got: dict, n: int) -> Page:
    return Page(got["jobs"], f"&cursor={quote(got['nextCursor'], safe='')}" if got["jobs"] and isinstance(got.get("nextCursor"), str) else "")


def _is_more(site: str, jobs: list, n: int, count) -> bool:
    """Is there another page? Most say how many jobs there are. One that does not is asked on as long as a page is full."""
    return bool(jobs) and ((n - 1) * PAGE[site] + len(jobs) < count if isinstance(count, int) else len(jobs) >= PAGE[site])


def _reed_page(got: dict, n: int) -> Page:
    return Page(got["results"], f"&resultsToSkip={n * PAGE['reed']}" if _is_more("reed", got["results"], n, got.get("totalResults")) else "")


def _adzuna_page(got: dict, n: int) -> Page:
    """The number of its page is not at the end of the address, see _at()."""
    return Page(got["results"], "next" if _is_more("adzuna", got["results"], n, got.get("count")) else "")


def _usajobs_page(got: dict, n: int) -> Page:
    found = got["SearchResult"]
    return Page(found["SearchResultItems"], f"&Page={n + 1}" if _is_more("usajobs", found["SearchResultItems"], n, found.get("SearchResultCountAll")) else "")


PAGES = {"nhs": _nhs_page, "teaching": _teaching_page, "himalayas": _himalayas_page, "jobicy": _jobicy_page, "arbeitnow": _arbeitnow_page, "reed": _reed_page,
         "adzuna": _adzuna_page, "usajobs": _usajobs_page}
FIRST = {"nhs": "&page=1", "teaching": "page=1", "himalayas": "&page=1", "jobicy": "", "arbeitnow": "page=1", "reed": "", "adzuna": "", "usajobs": "&Page=1"}


def _at(question: Question, more: str, n: int) -> str:
    """The address of one page. No word of the person can look like the place for the number, because brackets are written another way in an address."""
    return question.address.replace("{page}", str(n)) if "{page}" in question.address else question.address + more


WRONG_KEY = (401, 403, 410)   # what the three answer to somebody they don't know. In the documents of Adzuna it is 410


def _with_key(site: str, mine: dict) -> tuple[str, dict]:
    """What goes behind the address, and in front of the question, so that the site knows whose key it is. These two are the only place where a key of a site leaves the
    desk, and each one only goes to its own site."""
    if site == "adzuna":
        return "&" + urlencode({"app_id": mine["ADZUNA_APP_ID"], "app_key": mine["ADZUNA_APP_KEY"]}, quote_via=quote), {}
    if site == "usajobs":   # it wants the mail address in the place where a program says its name
        return "", {"User-Agent": mine["USAJOBS_EMAIL"], "Authorization-Key": mine["USAJOBS_KEY"]}
    return "", {"Authorization": f"Basic {keys.as_a_name(mine['REED_KEY'])}"}


def _heard(site: str, address: str, n: int, town: str = "", mine: dict | None = None) -> Page:
    title = SITES[site].name
    unknown = f'does not know a town called "{town}"' if town else "has nothing at the address the desk knows"
    if mine:
        behind, headers = _with_key(site, mine)
        got = boards.heard(site, title, address + behind, unknown, headers=headers, wrong_key=WRONG_KEY)
    elif site == "nhs":   # it refuses a question that asks for anything else
        got = boards.heard(site, title, address, unknown, _xml, "application/xml")
    else:
        got = boards.heard(site, title, address, unknown)
    try:
        page = PAGES[site](got, n)
        if not isinstance(page.jobs, list):
            raise TypeError
        return page
    except (KeyError, TypeError, ValueError, AttributeError):
        raise boards.NoAnswer(f"{title} sent something the desk can't read") from None


# ---------------------------------------------------------------- one look at a site
class Look(NamedTuple):
    jobs: list       # whatever `then` made of each job
    unread: int      # how many jobs could not be read
    problem: str     # why it broke off, when it did
    stopped: str     # what is missing because the desk stopped at a limit, in words
    whole: bool      # did it get to the end of the list, and not only to what was known before?
    asked: int       # how many questions it was
    refused: bool = False   # did it not take the person's key?


def _named(site: str, some: list[Question], home: str) -> str:
    """The names in these questions. In another country than the person's own there can be many of them, and those are only counted."""
    own, elsewhere_too = {}, {}
    for one in some:
        (own if one.country in ("", home) else elsewhere_too.setdefault(one.country, {})).update(dict.fromkeys(one.names or (SITES[site].name,)))
    return shape.join([*own, *(f"{next(iter(names)) if len(names) == 1 else f'{len(names)} names'} in {shape.the(country)}" for country, names in elsewhere_too.items())])


def _left(site: str, more: list[Question], never: list[Question], home: str) -> str:
    """The sentence for a look that stopped at a limit."""
    it = SITES[site]
    said = [f"{it.name} has more{f' for {_named(site, more, home)}' if it.searched else ''} than the desk asks for in one look, so {it.missing} are missing."] if more else []
    return " ".join(said + ([f"The desk did not get to {_named(site, never, home)} at {it.name}, because one look has {LIMITS[site].all} questions at most."] if never else []))


def look(site: str, who: Search, known=frozenset(), wanted=frozenset(), then=lambda job: job, step=lambda done, out_of: None) -> Look:
    """Asks one site. `known` has the ids of the jobs from the look before. On a site that can't be searched the newest come first, so the desk stops at a
    page where it knows every job and has seen all of `wanted`. `step` hears how far it is. When the site stops answering, what came so far counts. At a
    site with a key there are few questions, so every name gets its first page before one gets a second."""
    it, found, mine = SITES[site], {}, keys.of(site) if SITES[site].key else {}
    if len(mine) < len(keys.NEEDED.get(site, ())):   # it went away between the press and the question
        return Look([], 0, f"{it.name} needs a key, and there is none in .env now", "", False, 0, True)
    todo = [(question, FIRST[site], 1) for question in questions(site, who)]
    unread, asked, problem, refused, whole, more_for, never = 0, 0, "", False, True, [], beyond(site, who)
    while todo:
        question, more, n = todo.pop(0)
        if asked == LIMITS[site].all:
            (never if n == 1 else more_for).append(question)
            continue
        try:
            page = _heard(site, _at(question, more, n), n, _near(who).get("location", "") if site == "nhs" else "", mine)
        except boards.NoAnswer as why:
            problem, refused = str(why), why.key
            break
        asked += 1
        ids, titles = set(), []
        for one in page.jobs:
            try:
                job = SHAPES[site](one, question) if it.key else SHAPES[site](one)
                if it.key and keys.repeats(job, mine):   # no real one does that, and what it sent is not to be shown or written down then
                    raise ValueError("a job with the key in it")
                ids.add(job["id"])
                titles.append(job["title"])
                if job["id"] not in found:
                    found[job["id"]] = then(job)
            except (KeyError, TypeError, ValueError, AttributeError, OverflowError, OSError):
                unread += 1
            except Exception as problem_with_it:   # a job nobody thought of. The window the desk was started from says where
                boards.unthought(problem_with_it)
                unread += 1
        step(asked, min(LIMITS[site].all, asked + len(todo) + (page.out_of - n if page.out_of and not it.searched else 1 if page.more else 0)))
        more, n = page.more, n + 1
        if more and question.best and not any(shape.has_words(title, question.names[0]) for title in titles[-(len(titles) // 4 or 1):]):
            more = ""   # the last quarter of the page has nothing with these words any more
        if more and not it.searched and known and ids and ids <= known and wanted <= found.keys():
            more, whole = "", False
        if more and n > question.pages:
            more_for.append(question)
        elif more:
            todo.insert(len(todo) if it.key else 0, (question, more, n))
    return Look(list(found.values()), unread, problem, _left(site, more_for, never, who.country), whole and not problem, asked, refused)
