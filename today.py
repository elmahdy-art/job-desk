"""Prints today's list for one person. The same sample postings go in for everybody.

    python today.py sam                      Sam, Grace or Omar, the three sample people
    python today.py grace --reader nobody    no AI at all
    python today.py omar --reader fake       a fake model with scripted answers, free (this is the default)
    python today.py sam --reader real        the reader the person chose: Claude, or a model on this computer
    python today.py my_desk/profile.json     your own answers, on the same sample postings
"""
import argparse
import json
import sys
from pathlib import Path

try:
    from desk import graph, profile, reader, show
except ModuleNotFoundError as missing:
    sys.exit(f"This command needs {missing.name}, which is not installed. All it needs is in requirements.txt: python -m pip install -r requirements.txt.")

ROOT = Path(__file__).resolve().parent
SAMPLES = ROOT / "samples"
PEOPLE = sorted(p.parent.name for p in SAMPLES.glob("*/profile.json"))


def postings() -> list[dict]:
    """Every sample posting, whoever it was written for."""
    return [job for who in PEOPLE for job in json.loads((SAMPLES / who / "postings.json").read_text(encoding="utf-8"))]


def ask(question: str) -> str:
    try:
        return input(question)
    except EOFError:   # nobody is there to say yes, so nothing is spent
        return "no"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("who", help=f"{', '.join(PEOPLE)}, or the path of a profile.json")
    ap.add_argument("--reader", choices=("nobody", "fake", "real"), default="fake", help="who reads the postings")
    args = ap.parse_args(argv)
    sample = args.who.lower() in PEOPLE
    try:
        me = profile.load(SAMPLES / args.who.lower() / "profile.json" if sample else args.who)
        who_reads = reader.open_reader(args.reader, me)
    except (profile.BadAnswer, reader.NoReader) as problem:
        print(problem)
        return 2
    print(show.setup(me), end="\n\n", flush=True)
    print(show.today(me, graph.run(me, postings(), who_reads, ask), who_reads))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")   # some terminals on Windows can't print a pound sign otherwise
    sys.exit(main())
