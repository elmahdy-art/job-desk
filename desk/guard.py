"""Stands between Claude and the private files when this folder is open in Claude Code. The settings in .claude/settings.json run it before
every tool Claude wants to use, and Claude Code goes by its answer in every permission mode.

It is a short list of what may happen, and everything else is refused, also a tool nobody thought of:

    a command       python claude_desk.py with a few plain words behind it, or python open_desk.py. Nothing else runs here
    reading         files in this folder. In the person's own folder only the memory, the reports and the tracker
    writing         one file, from_claude.json, which hands words to claude_desk.py. So Claude can't change the desk to get around it
    the rest        questions to the person, the skills and a list of tasks

When it can't tell, it refuses. When it can't run at all, Claude Code blocks the tool, because the settings say so. That needs Claude Code
2.1.295 or newer."""
from __future__ import annotations   # so that an older Python can still say that the desk needs a newer one

import json
import os
import re
import sys
from pathlib import Path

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
    if _same_name(real.name, ".env"):   # it can hold a key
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


def main() -> int:
    asked = json.load(sys.stdin)
    given = asked.get("tool_input")
    why = refuse(str(asked["tool_name"]), given if isinstance(given, dict) else {}, str(asked.get("cwd") or ""))
    if why:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": why}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
