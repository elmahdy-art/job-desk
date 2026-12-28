"""The heart of the desk: a person's answers become the rules their postings are sorted by.

    summary(me)             the setup in plain words, the same lines the page shows
    questions(me)           what a model is asked about every posting
    decide(me, job, said)   one posting in, one verdict out: main list, For now list, or ruled out and why
    near(me, job, said)     the same for a job from a job site, which can also have a name that is close to one of the titles
    once(own, found)        the same job from two places becomes one
    pick(me, verdicts)      today's list, no longer than the person asked for

A model only answers and quotes. The decision is made here, by the same rules every time."""
import functools
import re

from . import boards, close, pay
from .places import THE, WAYS, Place, area, at_a_point, bare, besides, find_place, flat, not_ways, saying_no, spots, with_postcode
from .towns import distance, how_many

COUNTRIES = {  # currency, how pay is usually given, miles or km, and "the " where the name needs it
    "United States": ("USD", "year", "miles", "the "),
    "United Kingdom": ("GBP", "year", "miles", "the "),
    "Egypt": ("EGP", "month", "km", ""),
    "United Arab Emirates": ("AED", "month", "km", "the "),
    "Saudi Arabia": ("SAR", "month", "km", ""),
    "Canada": ("CAD", "year", "km", ""),
    "Australia": ("AUD", "year", "km", ""),
    "Germany": ("EUR", "year", "km", ""),
    "France": ("EUR", "year", "km", ""),
    "India": ("INR", "year", "km", ""),
    "Nigeria": ("NGN", "month", "km", ""),
    "Kenya": ("KES", "month", "km", ""),
    "Brazil": ("BRL", "month", "km", ""),
    "Philippines": ("PHP", "month", "km", "the "),
}
KINDS = {"full time": "full time", "part time": "part time", "contract": "contract work", "freelance": "freelance work",
         "temporary": "temporary", "internship": "an internship"}   # and how each is said in a sentence

# The deal breakers: the question about the posting, its short name on the list, and the answers that rule a job out for
# someone who chose "Rule it out". Work permits are the odd one: there a No is the problem. A posting that says nothing
# about them stays on the list with a note, because saying nothing is not a No.
BREAKERS = {
    "travel": ("Does it need regular nights away from home?", "Nights away", ("yes",)),
    "shifts": ("Are there night shifts or weekends?", "Nights or weekends", ("yes",)),
    "clearance": ("Does it need a security clearance or a long background check?", "Clearance or long check", ("yes",)),
    "degree": ("Is a degree required, with no other way in?", "Degree", ("yes",)),
    "licence": ("Is a licence or certificate required?", "Licence", ("yes",)),
    "permit": ("Does it say whether they sponsor work permits?", "Work permit", ("no",)),
    "drive": ("Is driving part of the job?", "Driving", ("yes",)),
    "commission": ("Is most of the pay commission?", "Commission", ("yes",)),
}
PRIVATE = {"degree": "which degree you don't have", "licence": "which licence you don't have", "permit": "your work permit"}
IN_CLAUDE_CODE = ("When you use the desk in Claude Code, Claude also gets the postings it reads, your answers, your tracker, your memory and your "
                  "reports. It never gets your lowest pay, your rules about pay, or what you answered about a degree, a licence or a work permit.")
IN_CODEX = ("When you use the desk in Codex, it also gets the postings it reads there, your answers, your tracker and your memory. It never gets your lowest pay, your rules about pay, "
            "or what you answered about a degree, a licence or a work permit.")
IN_A_CHAT = {"code": IN_CLAUDE_CODE, "codex": IN_CODEX}   # the two programs in which the desk can be a chat too
# Who gets the invented postings after a press under "Try your AI", see tryout.py. A model on this computer keeps them here.
TRIED = {"code": "Claude, on your plan", "codex": "ChatGPT, on your plan", "claude": "Anthropic, with your key", "other": "the address you put into .env, with your key"}
TITLES = {"code": "Claude Code", "codex": "Codex", "claude": "Claude with an API key", "other": "another AI with your key", "local": "a model on your own computer"}
USE = ("claude", "other")   # the ones where every posting is paid for
SEARCHERS = ("code", "codex", "claude")   # the ones that can search the web for somebody, see scout.py
ASK_ABOUT_PERMITS = "It does not say if they sponsor work permits, so ask before you apply."
YES_NO = ("yes", "no")


def join(items, word: str = "and") -> str:
    items = list(items)
    return f"{', '.join(items[:-1])} {word} {items[-1]}" if len(items) > 1 else "".join(items)


def first_up(text: str) -> str:
    return text[:1].upper() + text[1:]


def stop(sentence: str) -> str:
    """With a full stop, and never with two: Washington, D.C."""
    return sentence if sentence.endswith((".", "!", "?")) else sentence + "."


def the(country: str) -> str:
    return (COUNTRIES[country][3] if country in COUNTRIES else "the " if country in THE else "") + country


def without_private(me: dict) -> dict:
    """The answers without the lowest pay and the three private ones. The memory and the reports are only made from these, so
    whoever reads a page there can't find them."""
    return me | {"pay": me["pay"] | {"lowest": 0}, "deal_breakers": {k: v for k, v in me["deal_breakers"].items() if k not in PRIVATE}}


def sent(me: dict) -> str:
    """What the AI that was picked gets on the page when it reads real postings. What a chat gets besides is in IN_A_CHAT."""
    model = me["reader"]["model"]
    who = {"code": "Claude Code", "codex": "Codex", "claude": "Anthropic", "other": "The address you put into .env", "local": "The model on this computer"}[model]
    what = join(["each posting it reads for you", "the questions about it", *(["your own words for the work"] if work_question(me) else []), "your rules in your own words"])
    return f"{who} gets {what}, and nothing else about you." + (
        "" if model in IN_A_CHAT else " Not your lowest pay, not your rules about pay, and not what you answered about a degree, a licence or a work permit.") + (
        " What it gets stays on this computer." if model == "local" else "")


def for_a_reader(me: dict) -> dict:
    """The answers a reader may know. The three private questions are asked for everybody and in the same way, so neither a question nor
    the list tells what this person answered."""
    known = without_private(me)
    return known | {"deal_breakers": known["deal_breakers"] | dict.fromkeys(PRIVATE, "tell me")}


# ---------------------------------------------------------------- employers in mind, or a whole field
def mind(me: dict) -> str:
    """ "yes" when the person names the employers, "no" when the desk searches their field on job sites, or "both". Somebody who was never asked named them."""
    return me.get("search", {}).get("mind", "yes")


def named(me: dict) -> list:
    """The employers whose job pages are read. With "no" it is nobody, also when some are still on the list."""
    return [] if mind(me) == "no" else me["employers"]


# ---------------------------------------------------------------- when the desk looks by itself
ITSELF = "When it looks by itself"   # the name of its line in the panel


def by_itself(me: dict) -> dict:
    """How often, at what time and on which day. Never, for somebody who did not pick anything."""
    return me.get("by_itself") or {"often": "never", "at": "07:00", "day": "Monday"}


def somebody_reads(me: dict) -> bool:
    """Did the person pick an AI in Set up?"""
    return me["reader"]["model"] != "none"


def reads_by_itself(me: dict) -> int:
    """How many postings an AI may read in a look with nobody there. None, unless the person has said a number for exactly that, and for the AI that is picked now: somebody
    who allowed a free one has not allowed one that costs money."""
    one = by_itself(me)
    return one.get("read", 0) if one["often"] != "never" and one.get("by") == me["reader"]["model"] and somebody_reads(me) else 0


def when_by_itself(me: dict) -> str:
    """ "every day at 07:00", and empty when it never does."""
    one = by_itself(me)
    often = {"never": "", "every day": "every day", "weekdays": "on weekdays", "once a week": f"every {one['day']}"}[one["often"]]
    return often and f"{often} at {one['at']}"


def and_by_itself(me: dict) -> str:
    """The same behind a sentence about pressing a button."""
    return f", and by itself {when_by_itself(me)}" if when_by_itself(me) else ""


# ---------------------------------------------------------------- the setup in plain words
def summary(me: dict, samples: bool = False) -> dict:
    """What the answers will do, line by line. Every line says what really happens, also when that is less than the
    person asked for. `samples` is for the invented postings of today.py. The real ones are read on the page called Today by the AI that was picked, after a yes to a number, see
    postings.py, and in a chat by Claude Code or Codex, see claude.py."""
    work, place, money, reader, asked = me["work"], me["place"], me["pay"], me["reader"], me["deal_breakers"]
    goal, now, model, limit = me["kinds"]["goal"], me["kinds"]["for_now"], reader["model"], reader["most_per_day"]
    free = reader["without_asking"]
    can = model != "none" and not (model in USE and not limit)   # with a limit of $0 an AI that is paid for by use reads nothing
    reads = samples and (model == "local" or (model == "claude" and limit > 0))
    office, (home, shared) = join((w for w in place["ways"] if w != "remote"), "or"), home_of(place)
    where = [f"{office} in {place['city']}" + (f" or up to {place['distance']} away" if home else "") if place["city"]
             else f"{office} anywhere in {the(place['country'])}"] if office else []
    if "remote" in place["ways"]:
        where.append(f"remote in {the(place['country'])}")
    if place["also"]:
        where.append(f"jobs in {join(map(the, place['also']), 'or')}")
    at_home = COUNTRIES[place["country"]][0]
    lowest = (f"{pay.money(money['lowest'], money['currency'], money['currency'] == at_home)} {pay.a(money['per'])}"
              if money["lowest"] else "")
    less = "anything that pays less" if lowest else ""
    other_money = lowest and any(COUNTRIES[c][0] != money["currency"] for c in [place["country"], *place["also"]])

    lines = {"It looks for": join(work["titles"]) or "Add a job title to start."}
    if work["skip_titles"]:
        lines["It skips by title, before any AI"] = join(work["skip_titles"])
    if not samples:
        many = len(me["employers"])
        lines["Whose jobs it reads"] = (
            f"The {f'{many} employers' if many > 1 else 'one employer'} you follow, each time you press the button on Today{and_by_itself(me)}. It "
            "does not search anywhere else." if many else "Nobody's yet. Add an employer, or Today stays empty.")
        if when_by_itself(me):
            lines[ITSELF] = (
                f"{first_up(when_by_itself(me))}. The scheduler of this computer starts it then. It sorts what comes in, writes it down and stops. It never applies, and "
                f"{f'{TITLES[model]} reads up to {reads_by_itself(me):,} postings then' if reads_by_itself(me) else 'no AI reads anything'}. You change that on {'Today' if mind(me) == 'yes' else 'the Job board'}.")
        if mind(me) != "yes":
            lines["Job sites that suit your answers"] = ""   # its place in the panel. sites.panel() fills it in
    lines["Where"] = first_up("; ".join(where)) or "Pick at least one way of working."
    if office and not place["city"]:
        lines["How far"] = "You gave no city, so the distance is not checked."
    elif office and home:
        lines["How far"] = (f"It knows {how_many(place['country']):,} towns in {the(place['country'])} and measures in a straight line, from "
                            "the middle of one town to the middle of another. A job in any other town stays on your list, with a note.")
    elif office and shared:
        lines["How far"] = (f"There is more than one {shared} in {the(place['country'])}, so your {place['distance']} is not used. "
                            f"{ADD_THE_STATE.get(place['country'], '')}A job anywhere else in {the(place['country'])} stays on your list, with a "
                            "note.")
    elif office:
        lines["How far"] = (f"It can't tell how far other towns are from {place['city']} yet, so your {place['distance']} is "
                            f"not used. A job anywhere else in {the(place['country'])} stays on your list, with a note.")
    lines["Your main list"] = (first_up(join(goal, "or")) + (f", from {lowest}" if lowest else "") + (
        ". Pay in another currency is shown and not compared." if other_money else "")
        if goal else "Mark at least one kind of job as your goal.")
    lines["Your For now list"] = first_up(", and ".join(x for x in (join(now), less) if x) or "nothing yet")
    if samples and reads and checks(me, True):
        lines["What it asks about every job"] = checks(me, True)
    elif can and not samples and checks(me, True):
        lines["What it asks about every posting it reads"] = checks(me, True)
    elif checks(me):
        lines["What you check yourself"] = checks(me)
    in_a_chat = " ".join([sent(me), *([IN_A_CHAT[model]] if model in IN_A_CHAT else [])]) if can and not samples else ""
    lines["Leaves your computer"], asked_for = in_a_chat or "Nothing.", ""
    if named(me) and not samples:
        services = sorted({boards.find(address).title for address in named(me)})
        see = "each see the ones on their own pages" if len(services) > 1 else "sees the ones on its own pages"
        asked_for = f"Which employers you ask for. {join(services)} {see}."
        lines["Leaves your computer"] = f"Only which employers you ask for. {join(services)} {see}. " + (
            in_a_chat or "Your answers, your tracker and your memory stay here.")
    if mind(me) != "yes" and not samples:
        lines["Never goes to a job site"] = ""   # its place too
    if model == "claude" and reads:
        lines["Leaves your computer"] = ("Each posting it reads, a few questions about it and your own words for the work."
                                         if work_question(me) else "Each posting it reads and a few questions about it.")
        kept = (["your lowest pay"] if lowest else []) + [PRIVATE[k] for k in asked if k in PRIVATE]
        if kept:
            lines["Never leaves your computer"] = first_up(join(kept)) + "."
    if not samples:
        looked = "" if mind(me) == "yes" else " last_look.json with what the job sites sent last,"
        looked += " look_for_me.json with how the last look by itself went," if "by_itself" in me else ""
        looked += " your_ai.json with how an AI did, once you try one," + (" spending.json with what was spent today," if model in USE else "")
        looked += " claude_reading.json with the postings an AI can read, what it said about them and how many you said yes to today," if model != "none" else ""
        looked += ' found_employers.json with what your AI found, once you press "Find more employers for me",' if model in SEARCHERS and can else ""
        lines["What it writes"] = ("Files on this computer, in one folder: profile.json with your answers, last_reading.json with what the "
                                   f"job pages said last,{looked} and tracker.csv with the jobs you decided on. Under memory it keeps plain pages: about "
                                   "you, your rules, the employers you deal with and a log. Under reports it keeps one page for each day it "
                                   "reads. A rule about pay is kept apart, in pay_rules.md.")
    quotes = " It has to quote the posting for every answer."
    yes = f" It reads the ones on Today after you say yes to a number{f'. Up to {free:,} a day need no question' if free else ''}.{quotes}"
    filters = " The desk filters by title, place, kind of job and pay."
    lines["Who reads the postings"] = {
        "claude": (f"Claude, up to {pay.money(limit, 'USD')} a day." + quotes if reads else
                   "You do. With a limit of $0 a day, Claude reads nothing." + filters),
        "local": "A model on your own computer, for free." + quotes,
        "none": "You do." + filters,
        "codex": "You do. This command can't ask Codex, and Try your AI in Set up can." + filters,
        "other": "You do. This command can't ask another AI, and Try your AI in Set up can." + filters,
        "code": "You do. Claude Code reads real jobs, and not these invented ones." + filters}[model] if samples else {
        **dict.fromkeys(USE, (f"{first_up(TITLES.get(model, ''))}, up to {pay.money(limit, 'USD')} a day.{yes}" if limit else f"You do. With a limit of $0 a day, {TITLES.get(model, '')} reads nothing.") + filters),
        **{one: f"{first_up(TITLES[one])}, {how}.{yes}{filters}" for one, how in (("codex", "on your ChatGPT plan"), ("local", "for free"), ("code", "on your Claude plan"))},
        "none": "You do." + filters}[model]
    if model in IN_A_CHAT and not samples:
        lines["Who reads the postings"] += f" You can also open this folder in {TITLES[model]} and ask for your morning list."
    lines["Each morning you see"] = f"Up to {reader['jobs_per_day']:,} job{'s' if reader['jobs_per_day'] > 1 else ''}" + (
        ", with or without posted pay." if money["show_unposted"] else ", and only ones that post their pay.")
    if mind(me) != "yes" and not samples:
        from . import sites   # it needs the towns and the titles from here, so it can't come first
        lines |= sites.panel(me, asked_for, in_a_chat)
    if model in TRIED and not samples:
        lines["Leaves your computer"] += f' When you press the button under "Try your AI", the 27 invented postings go to {TRIED[model]}, and none of your answers do.'
    if model in SEARCHERS and can and not samples:
        lines["Leaves your computer"] += (f' When you press "Find more employers for me" on the Job board and say yes, your field, your titles and where you look go to {TRIED[model]}, for a search on '
                                          "the web. Then the desk asks the job services about the employers it names.")
    return lines


# ---------------------------------------------------------------- what a model is asked
def work_question(me: dict) -> str:
    """The person's own words for a good day's work, as a question about a posting. Empty when they gave none."""
    words = " ".join(me["work"]["most_of_the_day"].split()).rstrip(".?! ")
    return f"Is this what fills most of the day: {words}?" if words else ""


# What an AI is told besides the question, so that a yes means the same to it as to the person. On 27 December 2026 three of them read the invented postings, and
# "regular" and "weekends" were not clear enough. The panel in Set up shows the short questions, because those are for the person.
CLEARER = {
    "travel": "Regular means at least once a month. Once every few months is not regular.",
    "shifts": "Only nights, Saturdays and Sundays count. A late evening or a late opening does not.",
    "permit": "Yes means they do, no means they say they don't."}


def checks(me: dict, reads: bool = False) -> list[str]:
    """What there is to find out about every job, in the person's own terms. With nobody reading, nobody answers these. They stay the person's own to check, and nothing is promised."""
    out, tell = (" it is ruled out.", " It tells you.") if reads else (" skip it.", "")
    ask = [f"{work_question(me)} If no,{out}"] if work_question(me) else []
    return ask + [BREAKERS[k][0] + ((" If it says no," if k == "permit" else " If yes,") + out if v == "rule out" else tell) for k, v in me["deal_breakers"].items()]


def for_an_ai(me: dict) -> str:
    """The same words of the person as in work_question(), for an AI. It takes a question about "most of the day" by the letter, and then a job that suits is lost."""
    words = work_question(me).partition(": ")[2].removesuffix("?")
    return (f"The person wants a job where most of the work is this: {words}. Is the main work in this posting of that kind, or close to it? "
            "Go by the tasks it names, and quote the posting's own words for them, never the ones of this question. Answer no only when they are plainly another kind of work.") if words else ""


def questions(me: dict) -> dict:
    """{name: (question, the answers it can have)}. Every question is about the posting. The only thing taken from the
    person is their own words for a good day's work. Their pay, name and town are not in here, and neither is whether
    an answer would rule a job out."""
    ask = {}
    if for_an_ai(me):
        ask["work"] = (for_an_ai(me), YES_NO)
    ask["place"] = ("Is the work remote, hybrid or on site? Quote the words that also name the place.", WAYS)
    ask["kind"] = ("What kind of job does it say it is? Name every one it calls itself, and only those. Do not work it out from the hours or from how long it lasts.", tuple(KINDS))
    ask["pay"] = ("Does it say what the job pays? Quote the amount with its currency and period.", YES_NO)
    for key in me["deal_breakers"]:
        ask[key] = (" ".join(filter(None, (BREAKERS[key][0], CLEARER.get(key)))), YES_NO)
    return ask


# ---------------------------------------------------------------- titles
NOT_YOURS = "Not one of your titles"
_LEVELS = {"senior", "sr", "junior", "jr", "lead", "principal"}


_WORD = re.compile(r"(?<![^\W_])[a-z](?:\+\+|#)(?!\w)|[^\W_]+")   # C, C++ and C# are three words, and "Designer #2" is two


@functools.lru_cache(16384)
def _one_by_one(title: str) -> tuple:
    """Designers and designer count as the same word."""
    return tuple(w[:-1] if len(w) > 3 and w.endswith("s") else w for w in _WORD.findall(title.lower()))


@functools.lru_cache(16384)
def _words(title: str) -> frozenset:
    return frozenset(_one_by_one(title))


def has_words(title: str, words: str, side_by_side: bool = False) -> bool:
    """Does the title have every one of these words, in any order? Never when there is no word at all. `side_by_side` wants them as they stand, with
    nothing between them but senior, junior and lead."""
    if not _words(words) <= _words(title) or not _words(words):
        return False
    wanted, there = _one_by_one(words), [word for word in _one_by_one(title) if word not in _LEVELS]
    return not side_by_side or any(tuple(there[n:n + len(wanted)]) == wanted for n in range(len(there)))


def needed(title: str) -> frozenset:
    """The words of a title that a posting has to have. Senior, junior and lead make no difference, unless there is nothing else."""
    return _words(title) - _LEVELS or _words(title)


def title_problem(me: dict, title: str) -> str | None:
    """A posting fits when its title has every word of one of the person's titles, in any order. Senior, junior and lead
    are left out of that. A title to skip works the same way with every word counted, and it wins."""
    have = _words(title)
    for skip in me["work"]["skip_titles"]:
        if _words(skip) and _words(skip) <= have:
            return f"{skip} is a title you skip"
    for want in me["work"]["titles"]:
        if needed(want) and needed(want) <= have:
            return None
    return NOT_YOURS


# ---------------------------------------------------------------- places
ADD_THE_STATE = {"United States": "Add the state, as in Springfield, IL. ", "Canada": "Add the province, as in Windsor, ON. ",
                 "Australia": "Add the state, as in Newcastle, NSW. ", "United Kingdom": "Add the part of the country, as in Newport, Wales. "}


def home_of(mine: dict) -> tuple:
    """The person's own town, when the desk knows which one it is, and else the name when it can be several ones. Without a
    town no distance is checked."""
    at = find_place(f"{mine['city']}, {mine['country']}", listing=True) if mine["city"] else Place([], [])
    home = next((t for t in at.towns if t.country == mine["country"]), None)
    return home, "" if home else at.shared


def _about(far: float, unit: str) -> str:
    return f"about {round(far, -1) if far >= 100 else round(far):,.0f} {unit}"


def _names(towns: list) -> str:
    return join(dict.fromkeys(t.name for t in towns), "or")


def _where(spot: dict, said: dict | None) -> dict:
    """Where the work is done: what the posting says first, and the listing for the rest. A country the service names in
    a field of its own is surer than the words beside it."""
    listing = bare(spot["words"])
    listed, listed_towns, shared = find_place(", ".join(filter(None, (spot["words"], spot["country"]))), listing=True)
    if spot["country"]:
        listed, listed_towns = [spot["country"]], [t for t in listed_towns if t.country == spot["country"]]
    around = area(spot.get("area", ""))   # some job sites send a postcode
    if around:
        listed_towns, shared = with_postcode(spot["words"], around), ""
    if spot.get("at"):   # and some a point on the map
        listed_towns, shared = at_a_point(spot["words"], spot["country"], tuple(spot["at"])), ""
    way = said["answer"] if said else spot["way"]
    # "Fully remote, and twice a year you visit us in Dublin" is no job in Ireland, so a remote job only goes by the countries.
    countries, towns, _ = find_place(said["quote"], near=None if way == "remote" else tuple(listed)) if said else Place([], [])
    if towns:   # the town of the listing counts too when the posting names it beside others
        towns = [*towns, *(t for t in listed_towns if flat(t.name) in flat(said["quote"]) and t.at not in {one.at for one in towns})]
    at = _names(towns) if {t.at for t in towns} - {t.at for t in listed_towns} else listing
    if not countries:
        countries, towns = listed, listed_towns
    elif towns:
        shared = ""
    else:
        towns = [t for t in listed_towns if t.country in countries]
    named, more = join(map(the, countries), "or"), besides(spot["words"])
    if way == "remote":
        words, differs = f"Remote in {named}" if named else f"Remote, {more}" if more else "Remote", bool(named and more)
    else:
        words, differs = first_up(f"{way} in {at}" if way and at else at or way), bool(listing) and at != listing
    no = not_ways(spot["words"])
    if differs or no:   # what it says no to is only to be seen in its own words
        words = f"{stop(words)} The listing says " + (f'"{spot["words"]}"' if no else listing)
    return {"way": way, "countries": countries, "towns": towns, "spot": at, "named": named, "words": words, "more": more,
            "shared": shared, "no": no, "around": None if towns else around}


def _too_far(mine: dict, around, unknown: str) -> str:
    """A town the desk does not know, when even the nearest corner of its postcode area is too far away. Empty when that is not sure."""
    home, (limit, unit) = home_of(mine)[0], mine["distance"].split()
    if not home or distance(home, around.town, unit) <= float(limit) + around.miles * (1.609344 if unit == "km" else 1):
        return ""
    return (f"{unknown or 'It'} has a postcode of {around.town.name}, which is {_about(distance(home, around.town, unit), unit)} from {mine['city']} in a "
            "straight line")


def _open_to(me: dict, spot: dict) -> dict:
    """A remote job from a site that says from which countries one can work. When it names none, that is anywhere."""
    mine, there = me["place"], spot["open"]
    wanted = [c for c in (mine["country"], *mine["also"]) if not there or c in there]
    words, problem = "Remote, from anywhere", None
    if wanted and there:
        words = f"Remote in {the(wanted[0])}" + ("" if spot["words"] == the(wanted[0]) else f". The listing says {spot['words']}")
    elif there:
        words = f"Remote in {spot['words']}"
        problem = f"It is only open to people in {spot['words']}" + (f", and {the(mine['country'])} is not one of them" if spot["words"][:1].isdigit() else "")
    if not problem and "remote" not in mine["ways"] and not set(wanted) & set(mine["also"]):
        problem = f"It is remote, and you asked for {join(mine['ways'], 'or') or 'none of the three ways of working'}"
    at = {"way": "remote", "countries": there, "towns": [], "spot": "", "named": "", "words": words, "more": "", "shared": "", "no": [], "around": None}
    return {"problem": problem, "words": words, "doubt": None, "abroad": [], "spot": f"remote in {spot['words']}", "at": at,
            "country": there[0] if len(there) == 1 else ""}


def _look(me: dict, spot: dict, said: dict | None) -> dict:
    """One place of a job, and whether it suits this person."""
    if "open" in spot and not (said and (said["answer"] != "remote" or find_place(said["quote"], near=None).countries)):
        return _open_to(me, spot)   # a posting that was read and names a country, or a place to come to, is believed before that
    mine, at = me["place"], _where(spot, said)
    way, countries, towns, spot, words = at["way"], at["countries"], at["towns"], at["spot"], at["words"]
    asked_for = join(mine["ways"], "or") or "none of the three ways of working"
    also = [c for c in countries if c in mine["also"]]
    problem = doubt = None
    abroad = bool(countries) and mine["country"] not in countries and not also
    if abroad:
        problem = f"It is in {at['named']}"
    elif also and (mine["country"] not in countries or any(t.country in also for t in towns)):
        pass   # "jobs in Canada" means any town there and any way of working
    elif way == "remote":
        if "remote" not in mine["ways"]:
            problem = f"It is remote, and you asked for {asked_for}"
        elif not countries:
            doubt = (f"It says {at['more']} and names no country, so see if you can work from {the(mine['country'])}."
                     if at["more"] else "It does not say from which country you can work.")
    elif way and way not in mine["ways"]:
        problem = f"It is {way}, and you asked for {asked_for}"
    elif not way and at["no"] and set(mine["ways"]) <= set(at["no"]):
        problem = f"It says it is not {join(at['no'], 'or')}, and you asked for {asked_for}"
    elif not set(mine["ways"]) - {"remote"}:
        problem = f"It does not say you can work from home, and you asked for {asked_for}"
    elif not spot and not countries:
        doubt = "It does not say where the job is."
    elif not mine["city"]:
        doubt = "You gave no city, so the distance is not checked."
    elif at["around"] and (beyond := _too_far(mine, at["around"], spot)):
        problem = beyond
    elif not at["more"] and not towns:
        doubt = f"It names no town, only {at['named']}, so see where you would work."
    else:
        home, (limit, unit) = home_of(mine)[0], mine["distance"].split()
        far = min((distance(home, t, unit) for t in towns), default=None) if home else None
        several = at["shared"]   # nothing says which town of that name it is, so none is picked
        if several and (far is None or far > float(limit)):
            doubt = (f"There is more than one {several}, and it does not say which one this is." if flat(mine["city"]) in flat(spot) else
                     f"I don't know how far {spot} is from {mine['city']}, because there is more than one {several}.")
        elif far is None:
            doubt = None if flat(mine["city"]) in flat(spot) else f"I don't know how far {spot} is from {mine['city']}."
        elif far > float(limit):
            problem = f"{_names(towns)} is {_about(far, unit)} from {mine['city']} in a straight line"
        elif far >= 1:
            words += f", {_about(far, unit)} away in a straight line"
        if not problem and not way and "on site" not in mine["ways"]:
            doubt = "It does not say if it is hybrid or on site."
    return {"problem": problem, "words": words, "doubt": doubt, "abroad": countries if abroad else [],
            "spot": f"remote in {at['named']}" if way == "remote" and at["named"] else spot or at["named"], "at": at,
            "country": countries[0] if len(countries) == 1 else ""}


def look_at_place(me: dict, job: dict, said: dict | None) -> dict:
    """Does the place suit this person? A job can name several, and the one that suits best counts. Gives the problem if
    there is one, the place in words, a doubt worth checking, and the country when there is only one."""
    here = job.get("spots") or spots(job["location"])

    def says(spot: dict) -> dict | None:
        """What code found in the text is only for a place the listing says nothing about. So a job that is listed as
        hybrid is never called remote, and "one of our offices, or remotely in the United States" is both."""
        if not said or not said.get("by code"):
            return said
        beside_a_town = said["answer"] == "remote" and len(here) > 1 and besides(spot["words"])
        return None if spot["way"] or not_ways(spot["words"]) or beside_a_town else said

    found = [_look(me, spot, says(spot)) for spot in here]
    suits = [one["at"] for one in found if not one["problem"]]
    best = min(found, key=lambda one: 3 if one["abroad"] else 2 if one["problem"] else 1 if one["doubt"] else 0)
    others = list(dict.fromkeys(one["spot"] for one in found if one["spot"] and one["spot"] != best["spot"]))
    if best["abroad"]:
        best["problem"] = f"It is in {join(dict.fromkeys(the(c) for one in found for c in one['abroad']), 'or')}"
    elif others and not best["problem"]:
        more = [f"{len(others) - 3} more"] if len(others) > 4 else others[3:]
        best["words"] = f"{stop(best['words'])} Also listed: {join([*others[:3], *more])}"
    return best | {"suits": suits}


# ---------------------------------------------------------------- what code can see without any AI
_SAYS_REMOTE = re.compile(r"\b(?:fully|completely|100%) remote\b|\bremote(?:ly)? (?:within|across|anywhere in|in the)\b", re.I)
_SAYS_HYBRID = re.compile(r"\bhybrid (?:role|position|job|work|working|model|approach|schedule|basis|setup|set-up)\b", re.I)
_SAYS_NO = re.compile(r"\b(?:no|not|never|cannot)\b|n['\u2019]t\b", re.I)
# "Our fully remote team" and "two days remotely in the week" don't say that this job is remote.
_NOT_THIS_JOB = re.compile(r"\b(?:teams?|workers?|employees|colleagues|compan(?:y|ies)|organi[sz]ations?|environments?|settings?|"
                           r"culture|experience|days?|hybrid)\b", re.I)
_PAY_WORDS = re.compile(r"\b(?:salary|salaries|wages?|pays?|rate|compensation)\b", re.I)
_KIND = {k: re.compile(p, re.I) for k, p in {
    "full time": r"\bfull[- ]?time\b", "part time": r"\bpart[- ]?time\b",
    "contract": r"\bfixed[- ]term\b|\b(?:month|year)s?[- ]contract\b", "freelance": r"\bfreelance\b",
    "temporary": r"\btemp(?:orary)?\b", "internship": r"\bintern(?:ship)?\b"}.items()}
# A sentence in the text counts when it is about this job, and not about who gets the benefits or what someone did before.
_THIS_JOB = re.compile(r"\b(?:role|position|job|contract|assignment|employment|vacancy|work|basis|duration|internship)\b", re.I)
_AN_ASIDE = re.compile(r"\b(?:employees?|workers?|colleagues?|experience|experienced|prefer\w*|eligib\w+|right to work|visas?|"
                       r"permits?|if you|years? (?:as|of|in)|previous(?:ly)?|housing|exposure|study|work[- ](?:from[- ])?home)\b", re.I)


_NOT_KIND = {k: saying_no(it.pattern) for k, it in _KIND.items()}
_CONTRACT = r"\bcontract(?:or)?\b"   # in a field that holds nothing but the kind of job
_HOURS = ("full time", "part time")   # one job is one of the two, so a posting that names both leaves the choice to the person


def _kinds(words: str, contract: str = r"(?!)") -> list:
    """The kinds of job named in a few words, but for one they say no to. "Contract" on its own can be the thing a person works on, as in
    Contract Manager, so the caller says where it does mean the kind of job."""
    return [k for k in KINDS if _KIND[k].search(_NOT_KIND[k].sub(" ", words)) or (k == "contract" and re.search(contract, words, re.I))]


def kinds_of(words: str) -> list:
    """The kinds of job in a field that holds nothing else."""
    return _kinds(words, _CONTRACT)


def _kinds_in(sentences: list) -> list:
    """The kinds of job a text gives this job. A few words that only say "Full time, with benefits" count too."""
    about = [s for s in sentences if not _AN_ASIDE.search(s)]
    return [k for s in about for k in _kinds(s) if _THIS_JOB.search(s) or (k in _HOURS and len(s.split()) < 9)]


def skim(job: dict) -> dict:
    """The place, the kind of job and the pay, as far as code can see them. The posting is believed before the listing,
    and what the service gives in a field of its own before both. It never tries a deal breaker: a pattern can't tell "no
    travel" from "travel"."""
    said, sentences = {}, re.split(r"(?<=[.!?])\s+|\n+", job["text"])
    remote = next((s for s in sentences if _SAYS_REMOTE.search(s) and not (_SAYS_NO.search(s) or _NOT_THIS_JOB.search(s))), None)
    if remote:
        said["place"] = {"answer": "remote", "quote": remote, "by code": True}
    elif any(_SAYS_HYBRID.search(s) and not _SAYS_NO.search(s) for s in sentences):
        said["place"] = {"answer": "hybrid", "quote": "", "by code": True}
    kinds = (_kinds(job["employment_type"], _CONTRACT) + _kinds(job["title"], r"[,(]\s*contract\s*(?:[,)]|$)")
             or _kinds_in(sentences))
    if kinds:
        said["kind"] = {"answer": ", ".join(dict.fromkeys(kinds)), "quote": ""}
    about_pay = [s for s in sentences if _PAY_WORDS.search(s)]
    complete = [s for s in about_pay if (p := pay.read(s)) and p["sign"] and p["per"]]
    quote = next((words for words in [job.get("stated", ""), *complete, job["pay"], *about_pay] if pay.read(words)), None)
    if quote:
        said["pay"] = {"answer": "yes", "quote": quote}
    return said


# ---------------------------------------------------------------- when somebody has read the posting
def _believe(job: dict, answers: dict) -> tuple[dict, list[str]]:
    """The answers that count, and a sentence for each one that says something else than a field the job service gives. The posting wins,
    because it holds the words the employer wrote for this job. Pay that is the same amount in both comes from the field, because
    that one has the currency and the period too."""
    counts = {k: a for k, a in answers.items() if a["answer"] not in ("not stated", "unsure") and (k != "pay" or pay.read(a["quote"]))}
    here, against = job.get("spots") or spots(job["location"]), []

    def wins(over: str, name: str) -> None:
        against.append(f'The listing says {over}, and the posting says "{counts[name]["quote"]}". The posting counts.')

    if "place" in counts:
        way, ways = counts["place"]["answer"], list(dict.fromkeys(spot["way"] for spot in here if spot["way"]))
        there = [find_place(", ".join(filter(None, (spot["words"], spot["country"]))), listing=True) for spot in here]
        listed, near = {t.at for one in there for t in one.towns}, tuple(dict.fromkeys(country for one in there for country in one.countries))
        named = {t.at for t in find_place(counts["place"]["quote"], near=near).towns} if way != "remote" else set()   # a visit is no place of work
        if ways and way not in ways:
            wins(join(ways, "or"), "place")
        elif named and listed and not named & listed:
            wins(job["location"], "place")
    if "kind" in counts:   # "a full time, fixed term contract" is both, also when the answer has only one of them
        counts["kind"] = counts["kind"] | {"answer": ", ".join(k for k in KINDS if k in counts["kind"]["answer"] or k in _kinds(counts["kind"]["quote"]))}
    kinds = _kinds(job.get("employment_type", ""), _CONTRACT)
    if "kind" in counts and kinds and set(kinds) != {k for k in KINDS if k in counts["kind"]["answer"]}:
        wins(join(KINDS[k] for k in kinds), "kind")
    if "pay" in counts and (stated := pay.read(job.get("stated", ""))):
        quoted = pay.read(counts["pay"]["quote"])
        if job.get("ranges", 1) > 1 or (stated["low"], stated["high"]) == (quoted["low"], quoted["high"]):
            del counts["pay"]
        else:
            wins(job["stated"], "pay")
    return counts, against


# ---------------------------------------------------------------- the decision
def _tell(answer: dict) -> str:
    """An answer the way the list shows it."""
    if answer["answer"] == "not stated":
        return "not mentioned"
    if answer["answer"] == "unsure":
        return ("not sure, the words the reader quoted are not in the posting" if answer["quote"] else
                "not sure, the reader gave no clear answer") + ", so check it yourself"
    return f'{answer["answer"]}, "{answer["quote"]}"'


def decide(me: dict, job: dict, answers: dict | None = None) -> dict:
    """One posting in, one verdict out. `answers` is what a model quoted from the posting, or None when nobody read it.
    An answer beats what code saw in the listing. An unsure answer never rules a job out."""
    v = {"id": job["id"], "employer": job["employer"], "title": job["title"], "posted": job["posted"], "url": job["url"],
         "list": "main", "because": "", "why": "", "place": "", "kind": "", "pay": "", "facts": [], "check": [],
         "unsure": False, "also": [], "read": answers is not None, "pays": "", "new": job.get("new", False),
         "suits": [], "amount": None,   # the places that suit, and the pay as it was read, for the rules a person agreed to
         "site": job.get("site", ""), "there": job.get("there", ""), "closes": job.get("closes", ""), "full": job.get("full", True),   # see sites.py
         "spots": job.get("spots") or [], "near": "", "also_on": [],   # the close name it goes by, and the other places with the same job
         "against": [], "last": False}   # where the posting beat the listing, and whether a rule put this job after the others

    def out(because: str, why: str) -> dict:
        return v | {"list": "out", "because": because, "why": why}

    problem = title_problem(me, job["title"])
    if problem:
        return out("title", problem)

    answers = answers or {}
    counts, v["against"] = _believe(job, answers)
    said = (job["seen"] if "seen" in job else skim(job)) | counts
    place = look_at_place(me, job, said.get("place"))
    v["place"] = place["words"]
    v["check"] += [place["doubt"]] if place["doubt"] else []
    v["unsure"], v["suits"] = bool(place["doubt"]), place["suits"]
    if place["problem"]:
        return out("place", place["problem"])

    goal, for_now = me["kinds"]["goal"], me["kinds"]["for_now"]
    kinds = [k for k in KINDS if k in said.get("kind", {"answer": ""})["answer"]]
    v["kind"] = first_up(join(KINDS[k] for k in kinds))
    if set(_HOURS) <= set(kinds):
        others = [k for k in kinds if k not in _HOURS]
        v["kind"] = first_up(join([join(_HOURS, "or"), *(KINDS[k] for k in others)]))
        wanted = [k for some in (goal, for_now) for k in _HOURS if k in some]
        if len(wanted) == 1:
            v["check"].append("It can be full time or part time, so say which one you want.")
        kinds = [k for k in _HOURS if k in wanted[:1] or not wanted] + others
    refused = [KINDS[k] for k in kinds if k not in goal + for_now]
    later = [KINDS[k] for k in kinds if k in for_now]
    if refused:
        return out("kind", f"It is {join(refused)}, and you said no to that")
    if later:
        v |= {"list": "now", "because": "kind", "why": f"It is {join(later)}"}
    if not kinds:
        v["kind"] = job.get("contract", "") or ""   # a job site has words of its own, like Permanent, and what they leave open is said once for the site
        v["check"] += [] if v["kind"] or job.get("contract", "") is None else ["It does not say what kind of job it is."]   # None is for a site that never does
        if not goal:
            v |= {"list": "now", "because": "kind", "why": "You have not marked a kind of job as your goal"}

    if "work" in answers:
        work = answers["work"]
        v["facts"].append(("The work", f'"{work["quote"]}"' if work["answer"] in YES_NO else _tell(work)))
        if work["answer"] == "no":
            return out("work", f'Most of the day is something else: "{work["quote"]}"')
    elif v["read"] and work_question(me):   # it was read before the person said this, or while they said something else
        v["facts"].append(("The work", "not looked for yet, so check it yourself"))
    for key, setting in me["deal_breakers"].items():
        if key in answers:
            _, name, rules_out = BREAKERS[key]
            v["facts"].append((name, _tell(answers[key])))
            if setting == "rule out" and answers[key]["answer"] in rules_out:
                return out(key, f"{name}: {_tell(answers[key])}")
            if (key, setting, answers[key]["answer"]) == ("permit", "rule out", "not stated"):
                v["check"].append(ASK_ABOUT_PERMITS)
        elif v["read"]:   # it was read before the person asked for this
            v["facts"].append((BREAKERS[key][1], "not looked for yet, so check it yourself"))

    amount = pay.read(said["pay"]["quote"], place["country"]) if "pay" in said else None
    result, v["pay"] = pay.compare(me["pay"], amount)
    v["amount"] = amount
    v["pays"] = pay.compare(me["pay"] | {"lowest": 0}, amount)[1] if amount else ""   # as posted, with no word about the lowest
    quoted = answers.get("pay", {"answer": ""})
    if amount is None and quoted["answer"] == "yes":
        v["pay"] = f'"{quoted["quote"]}". The desk can\'t read an amount in that, so it is not compared'
    elif amount is None and not me["pay"]["show_unposted"]:
        return out("pay", "No pay found, and you asked for jobs that post it")
    if amount and "part time" in kinds and amount["per"] in ("year", "month"):
        v["check"].append("It is part time, so see if that pay is for full hours.")
    if job.get("ranges", 1) > 1:
        v["check"].append(f"It gives {job['ranges']} ranges of pay, so see which one is yours.")
    if result == "less" and v["list"] == "main":
        v |= {"list": "now", "because": "pay", "why": "It pays less than your lowest"}
    return v


def near(me: dict, job: dict, answers: dict | None = None) -> dict:
    """The verdict on a job from a job site. When its title is none of the person's titles, a name that is close to one of them will do. Then it goes
    through every other check as if that name was a title, and says which one it is. A title to skip wins over a close name too."""
    v = decide(me, job, answers)
    if (v["because"], v["why"]) == ("title", NOT_YOURS) and (name := close.called(me["work"]["titles"], job["title"])):
        return decide(me | {"work": me["work"] | {"titles": [name]}}, job, answers) | {"near": name}
    return v


def worth_reading(me: dict, job: dict) -> bool:
    """Title and place are checked by code first, so a model only reads what could fit. When the listing is in the wrong
    place, the posting is still read if it talks about remote work or names the person's own town, because the posting
    beats the listing."""
    first, place = decide(me, job), me["place"]
    if first["because"] == "place":
        return ("remote" in place["ways"] and "remote" in job["text"].lower()) or (
            bool(place["city"]) and flat(place["city"]) in flat(job["text"]))
    return first["because"] != "title"


def title_key(title: str) -> str:
    return " ".join(title.casefold().split())


def one_job(v: dict) -> tuple:
    """The same for every posting of one job: the same employer, title and kind, whichever town it is posted for."""
    return v["employer"], title_key(v["title"]), v["kind"]


def _places(v: dict) -> frozenset | None:
    """Where a job is, to tell it from another one with the same title. None when that is not sure."""
    found = set()
    for spot in v["spots"]:
        if "open" in spot:
            found.add(("remote", frozenset(spot["open"])))
            continue
        at = _where(spot, None)
        if at["shared"] or not (at["countries"] if at["way"] == "remote" else at["towns"]):
            return None
        found |= {("remote", frozenset(at["countries"]))} if at["way"] == "remote" else {t.at for t in at["towns"]}
    return frozenset(found) or None


def once(own: list[dict], found: list[dict]) -> list[dict]:
    """The same job from two places is one job: the same employer, the same title and the same town. When in doubt they stay two. The posting on
    the job page of an employer the person follows wins, then the site that comes first in the list of sites, and the other places are kept with it
    under "also_on". Two postings from one place are never one job here."""
    same, also, dropped = {}, {}, set()
    for v in (*own, *found):
        if v["employer"]:
            same.setdefault((flat(v["employer"]), title_key(v["title"])), []).append(v)
    for ones in same.values():
        for n, v in enumerate(ones) if len({one["site"] for one in ones}) > 1 else ():
            if v["key"] in dropped or not (at := _places(v)):
                continue
            others = {}   # one from every other place at most, so that two wards with the same job stay two
            for other in ones[n + 1:]:
                if other["key"] not in dropped and other["site"] not in (v["site"], *others) and _places(other) == at:
                    others[other["site"]] = {"site": other["site"], "there": other["there"], "url": other["url"]}
                    dropped.add(other["key"])
            if others:
                also[v["key"]] = list(others.values())
    return [v | {"also_on": also.get(v["key"], [])} for v in (*own, *found) if v["key"] not in dropped]


def pick(me: dict, verdicts: list[dict]) -> tuple[list, list]:
    """Today's list and what did not fit on it."""
    fits, most = in_order(verdicts), me["reader"]["jobs_per_day"]
    return fits[:most], fits[most:]


def in_order(verdicts: list[dict]) -> list[dict]:
    """Every job that fits. The main list goes first. In each, the jobs whose place is sure to suit come
    before the ones to check, and the newest first. What is new since the reading before comes before everything else there. A
    job that was posted once for every town takes one place, and the others are kept with it under "also". One that a rule of the person
    puts last comes after all others there."""
    fits = sorted((v for v in verdicts if v["list"] != "out"), key=lambda v: v["posted"], reverse=True)
    fits.sort(key=lambda v: (v["list"] == "now", v["unsure"]))
    jobs = {}
    for v in fits:
        same = one_job(v)
        if same in jobs:
            jobs[same]["also"].append(v)
            jobs[same]["new"] &= v["new"]   # posted again for another town is not new
        else:
            jobs[same] = v | {"also": []}
    return sorted(jobs.values(), key=lambda v: (v["list"] == "now", v["last"], not v["new"]))
