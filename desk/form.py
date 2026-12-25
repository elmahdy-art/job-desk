"""What the page offers: every list in Set up, the name of everything on it and the hints, the buttons on Today, and what a card
in the tracker asks, and the answers to "What was wrong with it?". The page has none of its own, so it can't offer something the desk doesn't know."""
import datetime
import json
from pathlib import Path

from . import day
from .pay import IN_A_YEAR
from .shape import BREAKERS, COUNTRIES, KINDS, PRIVATE, WAYS, first_up
from .tracker import DUE, STATES

# The titles the form suggests for each field of work. The field also picks the starter pack, see packs.py, and changes nothing else.
TITLES = json.loads(Path(__file__).with_name("fields.json").read_text(encoding="utf-8"))
KIND_COLUMNS = {"goal": "My goal", "for_now": "For now", "no": "No"}
BREAKER_COLUMNS = {"rule out": "Rule it out", "tell me": "Tell me", "fine": "Fine"}
BREAKER_NAMES = {
    "travel": "Regular nights away from home",
    "shifts": "Night shifts or weekends",
    "clearance": "A security clearance or a long background check",
    "degree": "A degree I don't have",
    "licence": "A licence I don't have",
    "permit": "An employer who can't sponsor a work permit",
    "drive": "Driving as part of the job",
    "commission": "Pay that is mostly commission",
}
READERS = {
    "claude": "Claude, with an API key",
    "local": "A model on my computer",
    "none": "Nobody, just filter",
    "code": "Claude Code, my plan",
}
ONLY_FOR = {"reader.most_per_day": ("claude",), "reader.without_asking": ("code",)}   # asked only when one of these reads
DECISIONS = {"apply": "I'll apply", "later": "Later", "no": "Not for me"}   # the buttons on Today
WRONG = {"title": "Not really my work", "far": "Too far", "pay": "Pay is too low", "employer": "Not this employer"}   # after the last one
ASKS = {"Applied": "Where the proof is, if you have it", "Closed": "Why, if you want to keep it"}
SAYS = {"Applied": "Yes, I applied", "Closed": "Close it"}   # the button for a move that says something
HINTS = {
    "work.industry": "It only changes the titles suggested below and the starter packs in part 6.",
    "work.titles": "A job fits when its title has every word of one of these. Senior, junior and lead make no difference.",
    "work.most_of_the_day": "On this page you check it yourself. When Claude reads for you in Claude Code, it gets these words, and a job "
                            "that is mostly something else is ruled out.",
    "work.skip_titles": "A job is skipped when its title has every word of one of these.",
    "place.city": "When more than one town has the name, add the state, as in Springfield, IL.",
    "place.distance": "In a straight line, not by road.",
    "employers": "The desk can read job pages on Greenhouse, Lever, Ashby and Workable. To find one, open a job on the employer's own "
                 "site and press Apply. When the address then has one of these four names in it, paste it here. The desk asks that "
                 "service right away how many open jobs there are.",
    "pay.lowest": "Leave it empty if you have no lowest. The desk compares it on this computer and never sends it to a model.",
    "reader.without_asking": "Up to this many postings. When there are more, it says how many and waits for your yes. With 0 it always asks.",
}
# What each question is called. The page and Claude Code ask the same ones.
ASKED = {
    "Your work": {"name": "First name", "work.industry": "Field", "work.titles": "Job titles you'd say yes to",
                  "work.most_of_the_day": "What should fill most of your day?", "work.skip_titles": "Titles that sound right but aren't"},
    "Where": {"place.country": "Country", "place.city": "City or region", "place.distance": "How far you'd go",
              "place.ways": "How you'd like to work", "place.also": "Other countries you'd take a job in"},
    "Pay": {"pay.lowest": "The least you'd accept", "pay.currency": "Currency", "pay.per": "For each",
            "pay.show_unposted": "Show jobs that don't post their pay"},
    "Kind of job": {"kinds": "Kind of job"},
    "Deal breakers": {"deal_breakers": "Deal breakers"},
    "Employers you follow": {"employers": "Paste the address of an employer's job page"},
    "How it runs": {"reader.model": "Who reads the postings", "reader.most_per_day": "Dollars a day, at most",
                    "reader.without_asking": "Read without asking", "reader.jobs_per_day": "Jobs a day"},
}


def _same(values) -> list:
    return [[value, value] for value in values]


def moves() -> list[dict]:
    """Every state a job can go to, what is usually due then, and what the card asks."""
    today = day.now().date()
    return [{"state": state, "next": DUE[state][0] if state in DUE else "",
             "date": (today + datetime.timedelta(DUE[state][1])).isoformat() if state in DUE else "",
             "ask": ASKS.get(state, ""), "button": SAYS.get(state, f"Move to {state}"), "over": state == STATES[-1]} for state in STATES]


def choices() -> dict:
    """Lists as [answer, how it is said], under the place of the answer in profile.json."""
    return {
        "lists": {
            "work.industry": _same(TITLES),
            "place.country": _same(sorted(COUNTRIES)),
            "place.ways": [[way, first_up(way)] for way in WAYS],
            "place.also": _same(sorted(COUNTRIES)),
            "pay.currency": _same(sorted({c[0] for c in COUNTRIES.values()})),
            "pay.per": _same(IN_A_YEAR),
            "reader.model": list(READERS.items()),
        },
        "grids": {   # a row is an answer, how it is said, and whether it is private
            "kinds": {"rows": [[kind, first_up(kind), False] for kind in KINDS], "columns": list(KIND_COLUMNS.items())},
            "deal_breakers": {"rows": [[key, BREAKER_NAMES[key], key in PRIVATE] for key in BREAKERS],
                              "columns": list(BREAKER_COLUMNS.items())},
        },
        "titles": TITLES,
        "hints": HINTS,
        "only_for": ONLY_FOR,
    }
