"""The texts that tell a chat how to help somebody with the desk. There is one of each, in the folder chat, and Claude Code and Codex get the same.

    rules("codex")            the rules of this folder, which are CLAUDE.md for the one and AGENTS.md for the other
    skill("codex", "track")   how to help with one of the five things to ask for. On top of it stands its name and what it is for

What is different for the two is marked in the text, and it is short:

    {{tracker}}               the command with this name, or the tool. {{Tracker}} is for the beginning of a sentence
    <<codex: some words>>     words that only one of them gets
    <!-- some words -->       a note for whoever changes the text. Nobody else gets it

chat/make.py writes the files that the two programs load by themselves."""
import re

from . import ROOT

FOLDER = ROOT / "chat"
SKILLS = ("set-me-up", "morning-list", "job-board", "track", "remember")   # in the order in which somebody needs them


def tool(command: str) -> str:
    """The name of a command as a tool. Codex takes no hyphen in it and would write an underscore there by itself."""
    return command.replace("-", "_")


def _called(who: str, name: str) -> str:
    """A command or a tool in the middle of a sentence, or at its beginning when the name is written that way."""
    command = name[:1].lower() + name[1:]
    return f"`python claude_desk.py {command}`" if who == "claude" else f"{'the' if command == name else 'The'} tool `{tool(command)}`"


def told(who: str, text: str) -> str:
    """The text the way one of the two gets it."""
    text = re.sub(r"<!--.*?-->\n?", "", text, flags=re.S)
    text = re.sub(r"<<(\w+): (.*?)>>", lambda found: found[2] if found[1] == who else "", text, flags=re.S)
    return re.sub(r"\{\{([\w-]+)\}\}", lambda found: _called(who, found[1]), text)


def rules(who: str) -> str:
    return told(who, (FOLDER / "rules.md").read_text(encoding="utf-8"))


def skill(who: str, name: str) -> str:
    return told(who, (FOLDER / "skills" / f"{name}.md").read_text(encoding="utf-8"))


def parts(text: str) -> tuple[str, str]:
    """What a skill is for, and the text of it."""
    _, head, body = text.split("---\n", 2)
    return re.search(r"^description: (.+)$", head, re.M)[1], body.strip()
