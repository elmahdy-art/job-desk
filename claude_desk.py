"""The desk for Claude Code. The skills in .claude/skills call it, and a person can too.

    python claude_desk.py              every command there is
    python claude_desk.py morning      asks the employers and says how many postings there are to read

It never prints the lowest pay, a rule about pay, or what was answered about a degree, a licence or a work permit."""
import os
import sys

if sys.version_info < (3, 13):
    sys.exit("Job desk needs Python 3.13 or newer, and this is Python %d.%d." % sys.version_info[:2])

from desk import claude, folder  # noqa: E402


def main(words: list[str]) -> int:
    if any(os.getenv(name) for name in claude.MARKS_OF_CODEX):   # there the desk has tools, and a command would come past everything that holds
        print(claude.NOT_IN_CODEX)
        return 2
    if os.getenv("CLAUDECODE") and os.getenv("JOBDESK_GUARDED") != "yes":   # Claude is asking, and the settings of this folder don't hold
        print(claude.NOT_HERE)
        return 2
    try:
        code, said = claude.run(folder(), words)
    except Exception as problem:   # the words of a problem can hold an answer, so only its kind and its place are said
        code, said = 1, f"Something went wrong in the desk: {claude.boards.where(problem)}."
    print(said)
    return code


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")   # some terminals on Windows can't print every letter otherwise
    sys.exit(main(sys.argv[1:]))
