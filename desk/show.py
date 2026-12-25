"""Prints a setup and a morning's list in plain words."""
from . import shape


def setup(me: dict) -> str:
    out = [f"Job desk for {me['name']}" if me["name"] else "Job desk", "", "YOUR SETUP"]
    for name, said in shape.summary(me, samples=True).items():
        out += [f"  {name}: {said}"] if isinstance(said, str) else [f"  {name}:"] + [f"    {line}" for line in said]
    return "\n".join(out)


def _job(n: int, v: dict) -> list[str]:
    lines = [f"{n}. {v['employer']}: {v['title']}"]
    if v["list"] == "now":
        lines.append(f"   Here because: {v['why'][:1].lower()}{v['why'][1:]}.")
    lines += ["   " + " ".join(shape.stop(part) for part in (v["place"], v["kind"]) if part), f"   {shape.stop(v['pay'])}"]
    lines += [f"   {name}: {words}" for name, words in v["facts"] if words != "not mentioned"]
    silent = [name for name, words in v["facts"] if words == "not mentioned"]
    lines += [f"   Not mentioned: {', '.join(name.lower() for name in silent)}"] if silent else []
    lines += [f"   Check: {doubt}" for doubt in v["check"]]
    lines += [f"   Also posted in: {'; '.join(other['place'] for other in v['also'])}"] if v["also"] else []
    return lines + [f"   {v['url']}", ""]


def today(me: dict, day: dict, reader) -> str:
    """The list, and every posting that did not make it with the reason."""
    if not me["work"]["titles"]:
        return "TODAY\n  Nothing to look for yet. Add a job title to start."
    count = sum(v["read"] for v in day["verdicts"])
    out = ["TODAY", f"  Sample postings that came in: {len(day['verdicts'])}. On your list: {len(day['shown'])}."]
    if count:
        out.append(f"  Read by {reader.name}: {count}. {reader.note}".rstrip())
    else:
        out.append("  Nobody read them. The desk looked at the title, the place, the kind of job and the pay."
                   + (" The questions above are yours to check." if me["deal_breakers"] or shape.work_question(me) else ""))
    out += [f"  {note}" for note in day["notes"]] + [""]

    n = 0
    for which, name in (("main", "YOUR MAIN LIST"), ("now", "YOUR FOR NOW LIST")):
        out.append(name)
        jobs = [v for v in day["shown"] if v["list"] == which]
        for v in jobs:
            n += 1
            out += _job(n, v)
        out += [] if jobs else ["  Nothing today.", ""]
    if day["over"]:
        out.append(f"ALSO FITS, BUT OVER THE {me['reader']['jobs_per_day']} A DAY YOU ASKED FOR")
        out += [f"  {v['employer']}: {v['title']}" for v in day["over"]] + [""]

    gone = [v for v in day["verdicts"] if v["list"] == "out"]
    others = [v for v in gone if v["why"] == shape.NOT_YOURS]
    out.append("RULED OUT, AND WHY")
    out += [f"  {v['employer']}: {v['title']}. {v['why']}." for v in gone if v not in others]
    out += [f"  Not one of your titles: {len(others)} more."] if others else []
    return "\n".join(out)
