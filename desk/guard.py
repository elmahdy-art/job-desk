"""Stands between Claude and the private files when this folder is open in Claude Code. The settings in .claude/settings.json run it before
every tool Claude wants to use, and Claude Code goes by its answer in every permission mode.

It is a short list of what may happen, and everything else is refused, also a tool nobody thought of:

    a command       python claude_desk.py with a few plain words behind it, or python open_desk.py. Nothing else runs here
    reading         files in this folder. In the person's own folder only the memory, the reports and the tracker
    writing         one file, from_claude.json, which hands words to claude_desk.py. So Claude can't change the desk to get around it
    the rest        questions to the person, the skills and a list of tasks

When it can't tell, it refuses. When it can't run at all, Claude Code blocks the tool, because the settings say so. That needs Claude Code
2.1.295 or newer.

In Codex it is the second layer, and .codex/hooks.json runs it. The first one is .codex/config.toml: with it the model has no command line there and can open no file. So here
the list is even shorter: the tools of the desk and the question to the person. That keeps out what somebody has added to their own Codex, and the tool
that changes files: Codex has no switch for it, and with full access it would ask nobody. The words behind "codex" in
hooks.json are the tools that need a yes, and those are refused when Codex would ask nobody."""
from __future__ import annotations   # so that an older Python can still say that the desk needs a newer one

import os
import sys

IN_CODEX = __name__ == "__main__" and sys.argv[1:2] == ["codex"]
if IN_CODEX:   # Codex goes on with a tool when its guard falls over or takes too long, but not when it ends with 2 and says why. So every problem from here on ends like that
    import threading

    def _give_up(*_) -> None:
        print("The guard of the desk could not tell what this is, so it says no.", file=sys.stderr, flush=True)
        os._exit(2)

    sys.excepthook = _give_up
    _clock = threading.Timer(20, _give_up)   # hooks.json gives it 30 seconds
    _clock.daemon = True
    _clock.start()

import json  # noqa: E402
import re  # noqa: E402
from pathlib import Path  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from desk import folder  # noqa: E402

COMMAND = re.compile(r"python3? (?:claude_desk\.py(?: [A-Za-z0-9-]{1,80}){0,13}|open_desk\.py)")
SHELLS = ("Bash", "PowerShell")
HARMLESS = ("AskUserQuestion", "EnterPlanMode", "ExitPlanMode", "Skill", "TaskCreate", "TaskGet", "TaskList", "TaskStop", "TaskUpdate", "TodoWrite", "ToolSearch")
OPEN_FOLDERS, OPEN_FILES = ("memory", "reports"), ("tracker.csv", "from_claude.json")   # in the person's own folder
WRITES = "from_claude.json"

ONLY_THE_DESK = ("In this folder Claude runs one program: python claude_desk.py, with a few plain words behind it and nothing around it. Words of the person go "
                 "into from_claude.json first. That keeps the lowest pay and the private answers away from Claude.")
NOT_THIS_FILE = ("Claude can't open this. In the person's own folder it may read the memory, the reports and the tracker. The rest holds private answers, and "
                 "python claude_desk.py gives what is needed from it.")
NOT_OUTSIDE = "In this folder Claude reads nothing from anywhere else on the computer."
TOO_WIDE = "This search would go through the person's private answers too. Search in one folder, like desk or my_desk/memory, or use: python claude_desk.py find"
NOT_WRITTEN = ("Claude writes one file here: from_claude.json in the person's own folder. Everything else is written by the desk itself, so use python "
               "claude_desk.py. To change the desk's own code, open a copy of the folder that holds nobody's answers and has no .claude folder.")
NOT_NEEDED = "The desk does not use {} here. It works with python claude_desk.py alone, sends nothing, and opens no web page."

SERVER = "job_desk"   # what .codex/config.toml calls the tools of the desk
OF_THE_DESK = re.compile(rf"mcp__{SERVER}__([a-z]+(?:_[a-z]+)*)")   # one name of ours. A server that somebody calls job_desk__x has two lines in a row more, and is none
ASKS_THE_PERSON = ("request_user_input", "request_user_input_async", "send_message_to_user_async")   # a question to them, or a word in between. It depends on the model which one it has
ONLY_TOOLS = "In this folder Codex uses the tools of job_desk and nothing else. That keeps the lowest pay and the private answers away from it."
NOBODY_IS_ASKED = ("This needs the person's own yes, and Codex is set to ask nobody now. Tell them to let Codex ask again, in the settings of this chat, and then try once more.")


def _same_name(a: str, b: str) -> bool:
    return a.casefold() == b.casefold()


def _below(path: Path, base: Path) -> tuple | None:
    """The parts of a path below a folder, whatever way its letters are written. None when it is somewhere else."""
    parts, start = path.parts, base.parts
    if len(parts) < len(start) or not all(map(_same_name, parts, start)):
        return None
    return parts[len(start):]


def _where(path, cwd: str) -> Path | None:
    """Where a path really leads, through links, dots and short names. None when that can't be said for sure."""
    if not isinstance(path, str) or not path.strip() or "\0" in path:
        return None
    try:
        whole = Path(cwd, os.path.expanduser(path))
        real = Path(os.path.realpath(whole))
    except (OSError, ValueError):
        return None
    parts = [*whole.parts[1:], *real.parts[1:]]   # a second stream of a file, or a name Windows takes for another one
    if any(":" in part or (part not in (".", "..") and part != part.rstrip(". ")) for part in parts):
        return None
    return real


def _private(real: Path, home: Path) -> bool:
    """Is this a file or a folder Claude may not read? The person's own folder is closed but for a few parts of it."""
    inside = _below(real, home)
    if inside is not None and not (inside and (inside[0].casefold() in OPEN_FOLDERS or (len(inside) == 1 and inside[0].casefold() in OPEN_FILES))):
        return True
    if real.name.casefold().startswith(".env") and not _same_name(real.name, ".env.example"):   # it can hold a key, also as .env.txt
        return True
    try:   # the same file under another name, also when that name is in a part that is open
        closed = [one for one in [*home.glob("*"), ROOT / ".env"] if one.is_file() and one.name.casefold() not in OPEN_FILES]
        return real.exists() and any(os.path.samefile(real, one) for one in closed)
    except OSError:
        return True


def _reading(path, cwd: str, home: Path) -> str:
    real = _where(path, cwd)
    if real is None or _private(real, home):
        return NOT_THIS_FILE
    return "" if _below(real, ROOT) is not None or _below(real, home) is not None else NOT_OUTSIDE


def refuse(tool: str, given: dict, cwd: str = "") -> str:
    """Why Claude may not do this, or nothing when it may."""
    home, cwd = Path(os.path.realpath(folder())), cwd or str(ROOT)
    if tool in SHELLS:
        command = given.get("command")
        at_home = _below(Path(os.path.realpath(cwd)), ROOT) == ()
        return "" if at_home and isinstance(command, str) and COMMAND.fullmatch(command.strip()) else ONLY_THE_DESK
    if tool == "Read":
        return _reading(given.get("file_path"), cwd, home)
    if tool in ("Grep", "Glob"):
        path = given.get("path") or cwd
        why, real = _reading(path, cwd, home), _where(path, cwd)
        if tool == "Glob":   # it only gives names, but not of what is outside
            pattern = str(given.get("pattern", ""))
            outside = ".." in pattern or re.match(r"[/\\~]|[A-Za-z]:", pattern)
            return NOT_OUTSIDE if outside else why
        if real is not None and (_below(home, real) is not None or _below(ROOT, real) is not None):
            return TOO_WIDE
        return why
    if tool in ("Write", "Edit"):
        real = _where(given.get("file_path"), cwd)
        inside = _below(real, home) if real is not None else None
        return "" if inside is not None and len(inside) == 1 and _same_name(inside[0], WRITES) else NOT_WRITTEN
    return "" if tool in HARMLESS else NOT_NEEDED.format(tool)


def refuse_in_codex(tool: str, mode, with_a_yes: list[str]) -> str:
    """The same for Codex. `mode` is how Codex asks the person right now, and in "default" and "plan" it does."""
    ours = OF_THE_DESK.fullmatch(tool)
    if not ours:
        return "" if tool in ASKS_THE_PERSON else ONLY_TOOLS
    return NOBODY_IS_ASKED if ours[1] in with_a_yes and mode not in ("default", "plan") else ""


def main(words: list[str]) -> int:
    asked = json.loads(sys.stdin.buffer.read())   # as bytes, because both programs write UTF-8 and some computers read something else
    given = asked.get("tool_input")
    if IN_CODEX:
        why = refuse_in_codex(asked["tool_name"], asked.get("permission_mode"), words[1:])
    else:
        why = refuse(str(asked["tool_name"]), given if isinstance(given, dict) else {}, str(asked.get("cwd") or ""))
    if why:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": why}}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
