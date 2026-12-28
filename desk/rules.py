"""The rules a person agreed to, in plain words, and what each one does to the list.

    suggest("pay", job, me)       one rule for an answer to "What was wrong with it?", or why there is none
    understand(words, me)         what the desk makes of the words of a rule
    take_away(rules, jobs)        rules out every job that a rule in use takes away, with that rule as the reason
    questions(rules)              what a reader is asked about a posting, for the rules only a reader can follow
    heard(rules, job)             what those rules make of a job, once somebody has read its posting
    Rules(folder).all(me)         every rule there is

The words are the rule. There are five sentences the desk can follow, and each time it reads the title, the distance, the pay or
the employer out of the words themselves. So a rule that somebody changed by hand does what it says now. Any other words are kept
as a rule that only a reader can follow, and the desk never says that it follows them. The reader says what such a rule asks for and
quotes the posting. What happens to the job is decided here.

They are plain text in memory/rules.md. A rule about pay is in pay_rules.md, outside the memory. A reader is given the memory, and
which pay is too low for a person never goes to a model. So a rule counts as one about pay when it speaks of pay or money in any way, and
also when it came out of the answer "Pay is too low", whatever words the person made of it."""
import datetime
import hashlib
import re
from pathlib import Path
from typing import Callable, NamedTuple

from . import boards, day, pages, pay, profile, shape
from .towns import distance
from .tracker import Refused

LONGEST = 600   # letters in a rule. The title of a job can have 300
HEAD = {False: "# Rules. [x] counts and [ ] is paused.", True: "# Rules about pay. No reader ever gets this page. [x] counts and [ ] is paused."}

# What the desk really does by itself, whoever uses it.
BUILT_IN = (("An unfinished form is not an application.",   # tracker.NOT_YET, and "apply" in tracker.DECIDED
             "Comes with the desk. It is always in use: a job under Found or Applying shows no proof and never counts as applied."),)

# This one only holds for a job somebody has read (shape._believe). For any other job the desk believes what the service gives in a field
# of its own first (shape.skim), so there it is not shown.
WHEN_READ = ("When the listing and the posting disagree, believe the posting.", "Comes with the desk. It holds for every job that was read.")

FOR_A_READER = ("In your own words, so only a reader can follow it. Nobody reads on this page, so here it does nothing. Claude or Codex goes by "
                "it when one of them reads for you in a chat.")
ON_THE_PAGE = "In your own words, so your AI goes by it for each posting it reads. For a job nobody has read it does nothing."   # for somebody who picked one in Set up
WITH_A_READER = "In your own words, so {} goes by it for each posting it reads. For a job nobody has read it does nothing."   # Claude or Codex, in a chat
ASKED_FOR = ("away", "last", "show")   # what such a rule can ask for with one posting
NAMES_MONEY = ("In your own words and about pay, so nobody can follow it: the desk only knows its own sentence about pay, and "
               "what you say about pay never goes to a reader.")

# Pay in words. When in doubt it is about pay, because a rule nobody follows does less harm than one a model should never have seen.
_COUNT = (r"(?:\d[\d.,]*|(?:an?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|(?:thir|four|fif|six|seven|eigh|nine)teen|twenty|thirty|forty|"
          r"fifty|sixty|seventy|eighty|ninety|hundred|thousand))")
_OF_PAY = re.compile(r"\b(?:salar(?:y|ies)|wages?|pay(?:s|ing)?(?!\s+attention)|earn(?:s|ing|ings)?|compensation|remuneration)\b", re.I)
_OF_MONEY = re.compile(rf"\b{_COUNT}[\s-]+(?:dollars?|pounds?|euros?|quid|bucks|grand|rupees?|naira|pesos?|shillings?|dirhams?|riyals?|reais|cents?|pence)\b", re.I)
_A_RATE = re.compile(rf"\b{_COUNT}\s+(?:an?|per|each|every)\s+(?:hour|day|week|month|year)\b", re.I)
_THOUSANDS = re.compile(rf"\b{_COUNT}[\s-]+thousand\b", re.I)
_A_WEIGHT = re.compile(r"\b(?:lift|carry|weigh|heav)\w*", re.I)   # "no lifting of more than 50 pounds"


class Meaning(NamedTuple):
    kind: str                  # title, far, pay or employer, and empty for words only a reader can follow
    takes: Callable | None     # does it take this job away? None when the desk can't follow the rule
    says: str                  # what the desk does with it, or why it can't


class Rule(NamedTuple):
    words: str
    on: bool
    came: str        # where it came from
    private: bool    # which of the two files it is in
    line: int        # where it is there
    lines: int       # and how many lines it has
    meaning: Meaning


# ---------------------------------------------------------------- the four sentences, written and read
def _title_words(title: str) -> str:
    return f'Skip jobs with the words "{title}" in the title.'


def _far_words(number: float, unit: str, town: str) -> str:
    return f"Skip jobs more than {number:g} {'mile' if (number, unit) == (1, 'miles') else unit} from {town} in a straight line, unless they are remote."


def _pay_words(amount: str) -> str:
    return f"Skip jobs that pay {amount} or less."


def _employer_words(name: str, address: str) -> str:
    return f"Don't show jobs from {name} ({address})."


def _name_words(name: str) -> str:
    """For an employer that was only seen on a job site, so there is no job page to go by. The quote marks tell it from words like "jobs from agencies"."""
    return f'Don\'t show jobs from the employer "{name}".'


def _title(title: str, me: dict) -> Meaning | None:
    if not shape.has_words(title, title):
        return None
    return Meaning("title", lambda v: shape.has_words(v["title"], title),
                   "It looks only at the title, and the order of the words makes no difference.")


def _too_far(at: dict, home, number: float, unit: str) -> bool:
    """One place of a job. When the desk does not know how far it is, it is not too far."""
    if at["way"] == "remote" or at["shared"] or not at["towns"]:
        return False
    return min(distance(home, town, unit) for town in at["towns"]) > number


def _far(number: str, unit: str, town: str, me: dict) -> Meaning:
    country, unit = me["place"]["country"], "km" if unit.lower() == "km" else "miles"
    home, shared = shape.home_of({"city": town, "country": country})
    if not home:
        return Meaning("far", None, f"Not in use, because {f'there is more than one {shared}' if shared else f'the desk does not know a town called {town}'} "
                                    f"in {shape.the(country)}.")
    return Meaning("far", lambda v: bool(v["suits"]) and all(_too_far(at, home, float(number), unit) for at in v["suits"]),
                   "It measures from the middle of one town to the middle of another. A job in a town the desk doesn't know stays, with a note.")


def _pay(amount: str, me: dict) -> Meaning | None:
    mine = me["pay"]["currency"]
    most = pay.only(amount, mine)
    if not most:
        return None
    if not most["currency"] or not most["per"]:
        missing = "which money that is" if not most["currency"] else "if that is for a year, a month, a day or an hour"
        return Meaning("pay", None, f"Not in use, because it does not say {missing}.")
    if most["currency"] != mine:
        return Meaning("pay", None, f"Not in use, because your pay in Set up is in {mine}, and the desk does not compare that with {most['currency']}.")
    return Meaning("pay", lambda v: pay.at_most(v["amount"], most),
                   "A range counts by its top, and another period at full time hours. A job whose pay can't be compared stays. This rule never "
                   "leaves your computer.")


def _same(name: str) -> str:
    return _straight(" ".join(name.split())).casefold()


def _employer(name: str, address: str, me: dict) -> Meaning | None:
    try:
        board = boards.find(address)
    except boards.BadAddress:
        return None
    follows = board.id in [boards.find(one).id for one in me["employers"]]
    return Meaning("employer", lambda v: v["board"] == board.id or _same(v["employer"]) == _same(name),
                   "It goes by the name and by the address of the job page. " + (
                       "The employer stays in Set up, so its jobs are still read and are listed under what was ruled out." if follows else
                       "You don't follow this employer in Set up now."))


def _name(name: str, me: dict) -> Meaning | None:
    return Meaning("employer", lambda v: _same(v["employer"]) == _same(name),
                   "It goes by the name, letter for letter, on every job site and on every job page. An employer that writes its name in another way "
                   "is not caught.") if _same(name) else None


FAR = r"Skip jobs more than (\d+(?:\.\d+)?) (miles?|km) from (.+) in a straight line, unless they are remote"
SENTENCES = {   # the words between the brackets are what the desk goes by
    r'Skip jobs with the words "(.+)" in the title': _title,
    FAR: _far,
    r"Skip jobs that pay (.+) or less": _pay,
    r'Don\'t show jobs from the employer "(.+)"': _name,
    r"Don't show jobs from (.+) \((\S+)\)": _employer,
}


def _straight(words: str) -> str:
    """Some programs turn a quote mark while somebody types."""
    return words.translate({0x201c: '"', 0x201d: '"', 0x2018: "'", 0x2019: "'"})


def names_money(words: str) -> bool:
    """Pay or money, in figures or in words."""
    return bool(pay.read(words) or re.search(r"\d\s?k\b|\d[.,\s]\d{3}\b|\b(?!(?:19|20)\d\d\b)\d{4,}", words, re.I)
                or _OF_PAY.search(words) or _A_RATE.search(words) or _THOUSANDS.search(words) or (_OF_MONEY.search(words) and not _A_WEIGHT.search(words)))


def about_pay(words: str, meaning: Meaning) -> bool:
    """Does it say what the person thinks of a pay? In the desk's other sentences a number is a part of a title, a name or a distance."""
    return meaning.kind == "pay" or (not meaning.kind and names_money(words))


def understand(words: str, me: dict, from_pay: bool = False) -> Meaning:
    """`from_pay` says that these words came out of the answer "Pay is too low"."""
    for sentence, means in SENTENCES.items():
        found = re.fullmatch(sentence + r"\.?", _straight(words), re.I)
        if found and (meaning := means(*found.groups(), me)):
            return meaning
    return Meaning("", None, NAMES_MONEY if from_pay or names_money(words) else ON_THE_PAGE if shape.somebody_reads(me) else FOR_A_READER)


def distance_summary(me: dict, saved: list[Rule]) -> str:
    """Describe the narrowest active radius for this home. Do not combine unrelated towns."""
    place = me["place"]
    if not set(place["ways"]) - {"remote"}:
        return ""
    home, _ = shape.home_of(place)
    if not home:
        return ""
    def limit(number: str, unit: str) -> tuple[float, str]:
        value = float(number)
        km = unit.lower() == "km"
        label = "km" if km else "mile" if value == 1 else "miles"
        return (value if km else value * 1.609344, f"{number} {label}")

    setup = limit(*place["distance"].split())
    extra = []
    for rule in saved:
        if not (rule.on and rule.meaning.kind == "far" and rule.meaning.takes):
            continue
        found = re.fullmatch(FAR + r"\.?", _straight(rule.words), re.I)
        if found and shape.home_of({"city": found[3], "country": place["country"]})[0] == home:
            extra.append(limit(found[1], found[2]))
    if not extra:
        return ""
    limits = sorted([setup, *extra], key=lambda pair: pair[0])
    current = limits[0][1]
    text = f"Current limit from {place['city']} is {current}. Set up alone allows {setup[1]}. The shortest active distance applies to local jobs."
    if limits[0][0] < min(limits[1][0], setup[0]):
        text += f" Pause the shortest rule to return to {limits[1][1]}."
    return text


# ---------------------------------------------------------------- what was wrong with it?
def suggest(wrong: str, v: dict, me: dict) -> tuple[str, str]:
    """The rule for this answer, with the figures of this job in it. Or an empty rule and the reason why there is none, because a
    rule the desk can't follow, or one that would not even catch this job, is not worth a yes."""
    return {"title": _suggest_title, "far": _suggest_far, "pay": _suggest_pay, "employer": _suggest_employer}[wrong](v, me)


def _suggest_title(v: dict, me: dict) -> tuple[str, str]:
    return (_title_words(v["title"]), "") if _title(v["title"], me) else ("", "This title has no words to go by.")


def _suggest_far(v: dict, me: dict) -> tuple[str, str]:
    place, (limit, unit) = me["place"], me["place"]["distance"].split()
    home, _ = shape.home_of(place)
    if any(at["way"] == "remote" for at in v["suits"]):
        return "", "You can do this job from home, so there is no distance to go by. If you want no remote jobs, change that in Set up."
    if not home:
        return "", ("The desk does not know which town you mean in Set up, so it can't measure from there." if place["city"] else
                    "You gave no city in Set up, so the desk can't measure how far a job is.")
    if not v["suits"] or any(at["shared"] or not at["towns"] for at in v["suits"]):
        return "", f"The desk does not know for sure how far this job is from {place['city']}, so a rule about distance would not catch it."
    far = min(distance(home, town, unit) for at in v["suits"] for town in at["towns"])
    # A job on the list is inside the distance in Set up already, so that number would change nothing. The next one below this job does.
    number = float(limit) if far > float(limit) else round(far, -1) - 10 if far >= 100 else round(far) - 1
    if number < 1:
        return "", f"This job is in {place['city']} or right beside it, so there is no shorter distance to set."
    return _far_words(number, unit, place["city"]), ""


def _suggest_pay(v: dict, me: dict) -> tuple[str, str]:
    amount, mine = v["amount"], me["pay"]["currency"]
    if not amount:
        return "", "This job does not post its pay, so there is nothing to compare. If you want only jobs that post it, change that in Set up."
    if not amount["currency"]:
        return "", "This posting does not say which money it means, so the desk can't compare it."
    if amount["currency"] != mine:
        return "", f"This pay is in {amount['currency']} and yours is in {mine}, and the desk does not compare the two."
    if not amount["per"]:
        return "", "This posting does not say if that is for a year, a month, a day or an hour, so the desk does not compare it."
    if amount["edge"] == "From ":
        return "", "This posting does not say how high the pay goes, so the desk does not compare it."
    return _pay_words(pay.posted(amount | {"low": amount["high"]}, mine)), ""


def _suggest_employer(v: dict, me: dict) -> tuple[str, str]:
    if v["site"]:
        return (_name_words(v["employer"]), "") if v["employer"] else ("", "This job does not say who the employer is, so there is no name to go by.")
    address = next((one for one in me["employers"] if boards.find(one).id == v["board"]), "")
    return (_employer_words(v["employer"], address), "") if address else ("", "You don't follow this employer in Set up any more.")


# ---------------------------------------------------------------- the rules only a reader can follow
def for_a_reader(rules: list[Rule]) -> list[Rule]:
    """The ones a reader gets: in use, in the person's own words, and with nothing about pay."""
    return [rule for rule in rules if rule.on and not rule.meaning.kind and not rule.private and not names_money(rule.words)]


def _asks(rule: Rule) -> str:
    """The name of the question about this rule. Other words are another question."""
    return "rule_" + hashlib.sha256(rule.words.encode("utf-8", "replace")).hexdigest()[:6]


def questions(rules: list[Rule]) -> dict:
    """The same shape as shape.questions(): {name: (question, the answers it can have)}."""
    return {_asks(rule): (f'A rule in the words of the person who looks for work: "{shape.stop(rule.words)}" What does it ask for with this posting? Away '
                          "means it leaves this job out, last means it puts it after the others, and show means they want to see something that is in "
                          "this posting. Quote the words of the posting that decide it.", ASKED_FOR) for rule in for_a_reader(rules)}


def heard(rules: list[Rule], v: dict) -> dict:
    """A job after the rules only a reader can follow, by what the reader answered. Each one that did something is named with the words of
    the posting. An answer that is not sure moves nothing."""
    answers = v.get("answers") or {}
    for rule in for_a_reader(rules) if v["list"] != "out" else ():
        if v["read"] and _asks(rule) not in answers:   # it was read before there was this rule
            v = v | {"facts": [*v["facts"], ("Your rule", f"{shape.stop(rule.words)} Not looked for yet in this posting")]}
        said = answers.get(_asks(rule), {"answer": "not stated"})
        because = f'{shape.stop(rule.words)} The posting says "{said.get("quote", "")}"'
        if said["answer"] == "away":
            return v | {"list": "out", "because": "rule", "why": f"Your rule: {because}", "was": v}
        if said["answer"] == "last":
            v = v | {"last": True, "facts": [*v["facts"], ("Your rule", f"{because}, so this job comes after the others")]}
        elif said["answer"] == "show":
            v = v | {"facts": [*v["facts"], ("Your rule", because)]}
        elif said["answer"] == "unsure":
            why = "the words that were quoted for it are not in the posting" if said["quote"] else "there was no clear answer"
            v = v | {"facts": [*v["facts"], ("Your rule", f"{shape.stop(rule.words)} Nobody knows if it touches this job, because {why}")]}
    return v


# ---------------------------------------------------------------- what a rule does
def take_away(rules: list[Rule], verdicts: list[dict]) -> list[dict]:
    """Every job as it was, and the ones a rule takes away as ruled out. "was" keeps what each of them was before."""
    in_use = [rule for rule in rules if rule.on and rule.meaning.takes]

    def one(v: dict) -> dict:
        rule = next((rule for rule in in_use if rule.meaning.takes(v)), None) if v["list"] != "out" else None
        return v | {"list": "out", "because": "rule", "why": f"Your rule: {rule.words}", "was": v} if rule else v

    return [one(v) for v in verdicts]


def effect(rule: Meaning, v: dict, others: list[dict]) -> str:
    """What this rule would do right now, in numbers: to this job, and to the others that are still on Today."""
    if not rule.takes:
        return ""
    before = {shape.one_job(one) for one in others} - {shape.one_job(v)}
    more = len(before - {shape.one_job(one) for one in others if not rule.takes(one)})
    if rule.takes(v):
        return f"Of the jobs that fit now it takes away this one{f' and {more:,} more' if more else ' and no other'}."
    return f"Of the jobs that fit now it takes away {f'{more:,}' if more else 'none'}, and it does not catch this one."


# ---------------------------------------------------------------- the two files
_RULE = re.compile(r"(?:[-*]\s+)?(?:\[([ xX]?)\]\s*)?(.*)")


class Rules:
    """The rules in one person's folder. `last` is always the mark of the files the page showed. When they are other ones by now,
    nothing is written."""

    def __init__(self, home: Path, changes: pages.Changes):
        self.files = {False: Path(home) / "memory" / "rules.md", True: Path(home) / "pay_rules.md"}
        self.lock, self.changes = profile.alone(home), changes

    @property
    def mark(self) -> str:
        return " ".join(profile.mark(profile.read(file)) or "none" for file in self.files.values())

    @property
    def open_mark(self) -> str:
        """The mark of the file a reader may see."""
        return profile.mark(profile.read(self.files[False]))

    def all(self, me: dict, about_pay_too: bool = True) -> list[Rule]:
        """Every line in the two files is a rule, but for headings. A line that is moved in says where the rule above it came from.
        For a reader the file about pay is not even opened."""
        found = []
        for private, file in self.files.items():
            if private and not about_pay_too:
                break   # it comes last, so the other rules keep their numbers
            for n, line in enumerate(pages.read(file) or []):
                words = pages.shown(line)
                if not re.search(r"\w", words) or line.startswith("#"):
                    continue
                if line[0] in " \t" and not re.match(r"[-*]\s", words) and found and found[-1].private == private:
                    found[-1] = found[-1]._replace(came=f"{found[-1].came} {words}".strip(), lines=n + 1 - found[-1].line)
                    continue
                box, words = _RULE.fullmatch(words).groups()
                if words:
                    found.append(Rule(words, box in (None, "x", "X"), "", private, n, 1, understand(words, me, private)))
        return found

    def _fresh(self, last: str, me: dict) -> list[Rule]:
        try:
            if self.mark == last:
                return self.all(me)
        except profile.BadAnswer as problem:
            raise Refused(f"Nothing is saved. {problem}") from None
        raise Refused("Nothing is saved, because your rules were changed by something else after this page showed them. You see them the way they are "
                      "now, so look again and press again.")

    def _save(self, private: bool, lines: list[str], said: str) -> str:
        file = self.files[private]
        try:
            return self.changes.make(file, lines, said)
        except OSError as problem:
            raise Refused(f"Nothing is saved, because {file.name} can't be written ({(problem.strerror or 'no reason given').lower()}).") from None

    @staticmethod
    def _one(rules: list[Rule], n: int) -> Rule:
        if not 0 <= n < len(rules):
            raise Refused("Nothing is saved, because that rule is not there.")
        return rules[n]

    def add(self, words: str, came: str, last: str, me: dict, from_pay: bool = False) -> str:
        """Only after a yes. The desk never adds a rule by itself."""
        with self.lock:
            rules, words = self._fresh(last, me), boards.line(words, LONGEST)
            if not re.search(r"\w", words):
                raise Refused("Nothing is saved, because the rule has no words yet.")
            there = next((rule for rule in rules if _same(rule.words) == _same(words)), None)
            if there:
                raise Refused("Nothing is saved, because you have this rule already" + ("." if there.on else ", and it is paused. You find it in Memory."))
            meaning = understand(words, me)   # one of the desk's own sentences about something else is what it says, wherever it came from
            private = about_pay(words, meaning) or (from_pay and not meaning.kind)
            lines = pages.read(self.files[private]) or [HEAD[private], ""]
            return self._save(private, [*lines, f"- [x] {pages.kept(words)}", f"      {pages.kept(came)}"], f"Added to your rules: {words}")

    def switch(self, n: int, on: bool, last: str, me: dict) -> str:
        """Pauses a rule, or lets it count again."""
        with self.lock:
            rule = self._one(self._fresh(last, me), n)
            if rule.on == on:   # a second page did it already
                return ""
            lines = pages.read(self.files[rule.private])
            lines[rule.line] = f"- [{'x' if on else ' '}] {pages.kept(rule.words)}"
            return self._save(rule.private, lines, f"{'It counts again' if on else 'Paused'}: {rule.words}")

    def drop(self, n: int, last: str, me: dict) -> str:
        with self.lock:
            rule = self._one(self._fresh(last, me), n)
            lines = pages.read(self.files[rule.private])
            del lines[rule.line:rule.line + rule.lines]
            return self._save(rule.private, lines, f"Taken out of your rules: {rule.words}")


def came_after(e: dict, today: datetime.date) -> str:
    """Where a rule came from that somebody added on Today. `e` is the row of that job in the tracker."""
    return f"You added it after {boards.line(' at '.join(filter(None, (e['title'], e['employer']))), pages.LONGEST - 100)}, on {day.on(today)}."


class Agreed(NamedTuple):
    """The rules as they are now, for Today."""
    rules: list[Rule]

    def take_away(self, verdicts: list[dict]) -> list[dict]:
        return take_away(self.rules, [heard(self.rules, v) for v in verdicts])

    def after(self, e: dict, today: datetime.date) -> dict | None:
        """The rule that came out of this job today, and its number."""
        came = pages.shown(pages.kept(came_after(e, today)))
        return next(({"n": n, "words": rule.words, "state": state(rule)} for n, rule in reversed(list(enumerate(self.rules))) if rule.came == came), None)


def state(rule: Rule) -> str:
    """What is said under a rule. It says in use only when the desk follows it."""
    if not rule.meaning.takes:
        return ("" if rule.on else "Paused. ") + rule.meaning.says
    return f"{'In use' if rule.on else 'Paused, so it does not count now'}. {rule.meaning.says}"
