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
    if os.getenv("CLAUDECODE") and os.getenv("JOBDESK_GUARDED") != "yes":   # Claude is asking, and the settings of this folder don't hold
        print(claude.NOT_HERE)
        return 2
    try:
        code, said = claude.run(folder(), words)
    except Exception as problem:   # the words of a problem can hold an answer, so only its kind and its place are said
        at = problem.__traceback__
        while at.tb_next:
            at = at.tb_next
        code, said = 1, f"Something went wrong in the desk: {type(problem).__name__} in {os.path.basename(at.tb_frame.f_code.co_filename)}, line {at.tb_lineno}."
    print(said)
    return code


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")   # some terminals on Windows can't print every letter otherwise
    sys.exit(main(sys.argv[1:]))
