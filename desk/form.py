"""What the page offers: every list in Set up, the name of everything on it and the hints, the buttons on Today, and what a card
in the tracker asks, and the answers to "What was wrong with it?". The page has none of its own, so it can't offer something the desk doesn't know."""
import datetime
import json
from pathlib import Path

from . import day
from .pay import IN_A_YEAR
from .profile import PAID
from .shape import BREAKERS, COUNTRIES, KINDS, PRIVATE, WAYS, first_up
from .tracker import DUE, STATES

# The titles the form suggests for each field of work. The field also picks the starter pack, see packs.py, and which job sites are ticked at first, see sites.py.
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
# The first question. What each answer does stands under it, and the panel says the rest.
MINDS = {
    "yes": ("Yes, I'll name them", "Add their job pages under Sources & AI. The desk will check those employers."),
    "no": ("No, search my field", "The desk asks job sites for your titles. You choose the sites on the Job board."),
    "both": ("Both", "The desk reads the employers you name and asks the job sites too."),
}
# How often the desk looks by itself, on the Job board and on Today. Behind the words stands what else has to be picked: the time, and the day.
OFTEN = {"never": ("Never", False, False), "every day": ("Every day", True, False), "weekdays": ("On weekdays", True, False), "once a week": ("Once a week", True, True)}
# A part of the form that has nothing to do for one of these answers is folded away, with a sentence in its place. It can be opened any day.
FOLDED = {"employers": {"no": "The desk reads nobody by name now, because it searches your field. Open this part if you want to name somebody for later."}}
READERS = {
    "code": "Claude Code, my plan",
    "codex": "Codex, my ChatGPT plan",
    "claude": "Claude, with an API key",
    "other": "Another AI, with a key",
    "local": "A model on my computer",
    "none": "Nobody, just filter",
}
# Who pays, and what is needed first. It stands under the choice.
WHAT_IT_TAKES = {
    "code": "It uses your Claude plan, and no key. You need Claude Code on this computer, signed in with your Claude account.",
    "codex": "It uses your ChatGPT plan, and no key. You need Codex on this computer, signed in with your ChatGPT account. On Windows it can come inside the ChatGPT app, and the "
             "desk finds it there. Codex always reads your own file AGENTS.md too, if you have one.",
    "claude": "You pay Anthropic for every posting it reads. You need an account at platform.claude.com and a key from there, which goes into the file .env in the desk's "
              "folder and never on this page.",
    "other": "You pay the company behind it for every posting it reads. It has to understand OpenAI's form, as most do. Its address, your key, the model and its "
             "price go into the file .env in the desk's folder and never on this page.",
    "local": "It is free, and nothing leaves this computer. You need a program like LM Studio or Ollama with a model in it, and its server has to run.",
    "none": "No AI at all, so there is nothing to pay and nothing to set up. The desk sorts, and you read.",
}
ONLY_FOR = {"reader.most_per_day": PAID, "reader.without_asking": tuple(who for who in READERS if who != "none")}   # asked only when one of these reads
DECISIONS = {"apply": "I'll apply", "later": "Later", "no": "Not for me"}   # the buttons on Today
WRONG = {"title": "Not really my work", "far": "Too far", "pay": "Pay is too low", "employer": "Not this employer"}   # after the last one
ASKS = {"Applied": "Where the proof is, if you have it", "Closed": "Why, if you want to keep it"}
SAYS = {"Applied": "Yes, I applied", "Closed": "Close it"}   # the button for a move that says something
HINTS = {
    "work.industry": "It changes the suggested titles and the starter packs under Sources & AI. When the desk searches your field, it also decides which job sites "
                     "are ticked at first.",
    "work.titles": "A job fits when its title has every word of one of these. Senior, junior and lead make no difference.",
    "work.most_of_the_day": "On this page you check it yourself. When Claude or Codex reads for you in a chat, it gets these words, and a job "
                            "that is mostly something else is ruled out.",
    "work.skip_titles": "A job is skipped when its title has every word of one of these.",
    "place.city": "When more than one town has the name, add the state, as in Springfield, IL.",
    "place.distance": "In a straight line, not by road.",
    "employers": "The desk can read job pages on Greenhouse, Lever, Ashby and Workable. To find one, open a job on the employer's own "
                 "site and press Apply. When the address then has one of these four names in it, paste it here. The desk asks that "
                 "service right away how many open jobs there are.",
    "pay.lowest": "Leave it empty if you have no lowest. The desk compares it on this computer and never sends it to a model.",
    "reader.without_asking": "Up to this many postings a day, once you have pressed a button that asks for open jobs. When there are more, it says how many and waits for your yes. With 0 it "
                             "always asks.",
}
# The same place of a hint, with other words for somebody who has picked an AI.
HINTS_WITH_AN_AI = {"work.most_of_the_day": dict.fromkeys(ONLY_FOR["reader.without_asking"], "Your AI gets these words with every posting it reads, and a job that is plainly something else is ruled "
                                                                                              "out. When nobody has read a posting, you check it yourself.")}
# What each question is called. The page and Claude Code ask the same ones.
ASKED = {
    "Do you have employers in mind?": {"search.mind": "Do you have employers in mind?"},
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
        "picks": {"search.mind": [[value, *words] for value, words in MINDS.items()]},   # [answer, how it is said, what it does]
        "folded": FOLDED,
        "titles": TITLES,
        "hints": HINTS,
        "hints_with_an_ai": HINTS_WITH_AN_AI,
        "takes": WHAT_IT_TAKES,
        "only_for": ONLY_FOR,
    }
