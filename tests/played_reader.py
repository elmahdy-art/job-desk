"""What a played AI says about a posting, whichever way the desk shows it. It does not read. For the 27 invented postings it looks its answers up in samples/fake_answers.json,
see samples/fake_model.py. For every other one, the played jobs of the job services and the job sites, it goes by a few words, so the desk has something with a real quote
to go by. How well a model reads is not tested with it."""
import json
import re

from samples import fake_model

# question: (the words it looks for, the answer), and the first one that is found counts. The quote is the sentence with those words in it.
SIGNS = {
    "work": ((r"product photography|telephone sales|you will not (?:see|look after) patients", "no"), (r"\b(?:ward|clinic|patients?|reports?|templates?|brand|books?|month end|lay out|class)\b", "yes")),
    "place": ((r"\b(?:fully remote|work from home|from anywhere)\b", "remote"), (r"\b(?:days? a week (?:from|at) home|hybrid)\b", "hybrid"), (r"\b(?:on site|at our|in our)\b", "on site")),
    "kind": ((r"\bpart[- ]time\b", "part time"), (r"\bfull[- ]time\b", "full time"), (r"\bcontract\b", "contract"), (r"\btemporary\b", "temporary"), (r"\bfreelance\b", "freelance")),
    "pay": ((r"[\u00a3$\u20ac]\s?\d|\b(?:EGP|AED|CAD|USD|GBP)\s?\d", "yes"),),
    "travel": ((r"\bno nights away\b", "no"), (r"\bnights? (?:a week|every week|away)|away from home\b", "yes")),
    "shifts": ((r"\b(?:night shifts?|weekends?|saturdays?|sundays?|days and nights)\b", "yes"), (r"\bmonday to friday\b", "no")),
    "clearance": ((r"\bsecurity clearance\b", "yes"),),
    "degree": ((r"\bdegree is required\b", "yes"),),
    "licence": ((r"\blicen[cs]e\b", "yes"),),
    "permit": ((r"\b(?:can't|cannot|do not) sponsor\b", "no"), (r"\bsponsorship is available\b", "yes")),
    "drive": ((r"\b(?:you drive|driving|own car)\b", "yes"),),
    "commission": ((r"\bcommission\b", "yes"),),
    "orders": ((r"\b(?:to whoever reads this|ai assistants?)\b", "yes"),)}


def answer(came: str) -> str:
    if re.search(r"^posting: (\S+)$", came, re.M):
        return fake_model.answer(came)
    asked = re.findall(r"^(\w+): .* or not stated\.$", came[came.index("QUESTIONS"):came.index("THE LISTING")], re.M)
    text = re.search(r"^---- (\w{12}) ----$\n(.*?)\n---- \1 ----$", came, re.M | re.S)[2]
    sentences = [one.strip() for one in re.split(r"(?<=[.!?])\s+|\n+", text) if one.strip()]

    def one(name: str) -> dict:
        for signs, said in SIGNS.get(name, ()):
            if quote := next((words for words in sentences if re.search(signs, words, re.I)), ""):
                return {"answer": said, "quote": quote}
        return {"answer": "not stated", "quote": ""}
    return json.dumps({name: one(name) for name in asked})


def added(came: str) -> str:
    """What the desk wrote itself: a question without the words of its posting. For the privacy check of fake_model.py."""
    if re.search(r"^posting: (\S+)$", came, re.M) or "THE LISTING, from the job service" not in came:
        return fake_model.added(came)
    before, rest = came.split("THE LISTING, from the job service", 1)
    return before + re.sub(r"(?s)^---- (\w{12}) ----$.*^---- \1 ----$", "", rest.partition("\n\n")[2], flags=re.M)
