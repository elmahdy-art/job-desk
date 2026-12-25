"""One morning as a LangGraph state graph.

    sift       code checks title and place, and works out how many postings fit under the daily limit
    agree      only when reading costs money: the graph stops here until the person says yes or no
    read_one   one posting each, side by side
    sort_out   code decides every posting and picks today's list

A reading that fails does not stop the morning. That posting is sorted by what code can see, and the list says so."""
import operator
from typing import Annotated, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, Send, interrupt

from . import pay, shape
from . import reader as readers


class Morning(TypedDict, total=False):
    me: dict
    jobs: list
    to_read: list
    question: str        # empty when reading is free
    agreed: bool
    set_aside: float     # the most this morning can cost, written down before anything is sent
    notes: list
    replies: Annotated[list, operator.add]   # the readings run side by side, so each one adds to the list
    verdicts: list
    shown: list
    over: list


def many(postings: int) -> str:
    return "1 posting" if postings == 1 else f"{postings} postings"


def build(reader):
    """The graph for one reader. None is nobody."""

    def sift(s: Morning) -> dict:
        me = s["me"]
        jobs = [j for j in s["jobs"] if reader and shape.worth_reading(me, j)]
        jobs.sort(key=lambda j: j["posted"], reverse=True)
        if not jobs or not reader.price:
            return {"to_read": jobs, "question": "", "notes": [], "set_aside": 0.0}
        # The limit is a promise, so a posting fits only if its highest possible cost fits.
        ask, limit, spent = shape.questions(me), me["reader"]["most_per_day"], readers.spent_today()
        fits, highest = [], 0.0
        for j in jobs:
            if spent + highest + reader.highest(ask, j) > limit:
                break
            highest += reader.highest(ask, j)
            fits.append(j)
        left, most = len(jobs) - len(fits), pay.money(limit, "USD")
        notes = [f"Not read, to stay under {most} a day: {left} of {many(len(jobs))}."] if left else []
        usual = sum(reader.usual(ask, j) for j in fits)
        question = (f"Reading {many(len(fits))} with {reader.name} should cost about ${usual:.2f}, and ${highest:.2f} at "
                    f"the very most. Your limit is {most} a day and ${spent:.2f} is spent today. Go ahead? [y/N] ")
        return {"to_read": fits, "question": question if fits else "", "notes": notes, "set_aside": highest}

    def agree(s: Morning) -> dict:
        if str(interrupt(s["question"])).strip().lower() not in ("y", "yes"):
            return {"agreed": False, "set_aside": 0.0, "notes": s["notes"] + ["You said no to the cost, so nothing was sent."]}
        readers.add_spending(s["set_aside"])   # if the morning stops halfway, the limit still holds
        return {"agreed": True}

    def fan_out(s: Morning):
        if not s["to_read"] or s.get("agreed") is False:
            return "sort_out"
        return [Send("read_one", {"ask": shape.questions(s["me"]), "job": j}) for j in s["to_read"]]

    def after_sift(s: Morning):
        return "agree" if s["question"] else fan_out(s)

    def read_one(one: dict) -> dict:
        reply = {"id": one["job"]["id"], "answers": None, "problem": ""}
        try:
            reply["answers"], reply["dollars"] = reader.read(one["ask"], one["job"])
        except Exception as problem:   # one bad reply must not lose the morning
            reply |= {"problem": readers.in_words(problem), "dollars": getattr(problem, "dollars", 0.0)}
        if reader.tell:
            reader.tell(f"  read: {one['job']['employer']}" if reply["answers"] else f"  not read: {one['job']['employer']}")
        return {"replies": [reply]}

    def sort_out(s: Morning) -> dict:
        replies = {r["id"]: r for r in s.get("replies", [])}
        if replies:
            readers.add_spending(sum(r["dollars"] for r in replies.values()) - s["set_aside"])
        verdicts = [shape.decide(s["me"], j, replies.get(j["id"], {}).get("answers")) for j in s["jobs"]]
        shown, over = shape.pick(s["me"], verdicts)
        failed = [r["problem"] for r in replies.values() if r["answers"] is None]
        notes = [f"{many(len(failed))} could not be read, and what code can see decided instead. "
                 f"The first problem: {failed[0]}"] if failed else []
        return {"verdicts": verdicts, "shown": shown, "over": over, "notes": s["notes"] + notes}

    g = StateGraph(Morning)
    for name, step in (("sift", sift), ("agree", agree), ("read_one", read_one), ("sort_out", sort_out)):
        g.add_node(name, step)
    g.add_edge(START, "sift")
    g.add_conditional_edges("sift", after_sift, ["agree", "read_one", "sort_out"])
    g.add_conditional_edges("agree", fan_out, ["read_one", "sort_out"])
    g.add_edge("read_one", "sort_out")
    g.add_edge("sort_out", END)
    return g.compile(checkpointer=InMemorySaver())   # stopping for a yes needs somewhere to keep the morning


def run(me: dict, jobs: list[dict], reader, agree) -> dict:
    """A whole morning. `agree` gets the question about the cost and gives back the answer."""
    graph = build(reader)
    thread = {"configurable": {"thread_id": "today"}, "max_concurrency": reader.at_once if reader else 1}
    morning = graph.invoke({"me": me, "jobs": jobs}, thread)
    while "__interrupt__" in morning:
        morning = graph.invoke(Command(resume=agree(morning["__interrupt__"][0].value)), thread)
    return morning
