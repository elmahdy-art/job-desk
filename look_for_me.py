"""One look by itself. The scheduler of your computer starts this at the time you picked under "Look for me", and you don't have to start it yourself.

    python look_for_me.py my_desk      the folder with the answers of the person it looks for

It does what a press on "Get the open jobs" does: it asks the employers you follow and the job sites you ticked, sorts what comes in, writes it down and stops. No AI reads
anything, unless you have picked one and said under "Look for me" how many postings it may read then. It opens no window, asks nothing and applies to nothing. How it went
stands on the page the next time you open it."""
import sys

if sys.version_info < (3, 13):
    sys.exit("Job desk needs Python 3.13 or newer, and this is Python %d.%d." % sys.version_info[:2])

from desk import byself  # noqa: E402


def main(words: list[str]) -> int:
    if len(words) != 1:
        print(__doc__)
        return 2
    return byself.run(words[0])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
