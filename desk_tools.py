"""The desk for Codex, as a set of tools. Codex starts this by itself in a folder that is trusted, see .codex/config.toml, and nobody else has to.

It waits for one line of JSON after the other and answers each one, see desk/tools.py. It never gives out the lowest pay, a rule about pay, or what was answered about a degree, a
licence or a work permit."""
import os
import sys

if sys.version_info < (3, 13):
    sys.exit("Job desk needs Python 3.13 or newer, and this is Python %d.%d." % sys.version_info[:2])
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # Python is started with -I here, and then it does not look in this folder by itself

from desk import boards, folder, tools  # noqa: E402

if __name__ == "__main__":
    try:
        done = tools.main(folder())
    except KeyboardInterrupt:
        done = False
    except Exception as problem:   # only its kind and its place, because its words can hold an answer
        boards.unthought(problem)
        done = False
    if not done:   # something still runs, and nobody waits for it
        os._exit(0)
