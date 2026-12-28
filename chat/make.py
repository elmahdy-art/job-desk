"""Writes every file that Claude Code and Codex load by themselves when somebody opens this folder in one of them.

    python chat/make.py                    writes them into this folder
    python chat/make.py --to somewhere     writes them somewhere else, to look at them

    Claude Code    CLAUDE.md, .claude/settings.json, .claude/skills
    Codex          AGENTS.md, .codex/config.toml, .codex/hooks.json, .agents/skills

The words come from the texts beside this file, see desk/texts.py. Before which commands the person is asked comes from the desk, claude.ONLY_WITH_A_YES. So change
those and run this again. A test holds that the files in the folder are the ones that are made here."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from desk import claude, guard, texts  # noqa: E402

PYTHONS = ("python", "python3")   # it has one of these names, and it depends on the computer which one


# ---------------------------------------------------------------- Claude Code
def settings() -> dict:
    """What Claude may do without a question, what it has to ask about, what it never may, and the guard before every tool."""
    def lines(command: str) -> list[str]:
        return [f"{shell}({python} claude_desk.py {command}*)" for shell in guard.SHELLS for python in PYTHONS]

    return {
        "$schema": "https://json.schemastore.org/claude-code-settings.json",
        "autoMemoryEnabled": False,
        "env": {"JOBDESK_GUARDED": "yes"},
        "permissions": {
            "allow": [*lines(""), f"Edit(/my_desk/{claude.FROM_CLAUDE})"],
            "ask": [line for command in claude.ONLY_WITH_A_YES for line in lines(f"{command} ")],
            "deny": ["Read(/my_desk/profile.json)", "Read(/my_desk/pay_rules.md)", "Read(/my_desk/private_list.md)", "Read(/my_desk/*.part)", "Read(/.env)", "mcp__*",
                     "WebFetch", "WebSearch", "Agent", "Monitor"],
        },
        "hooks": {"PreToolUse": [{"matcher": "*", "hooks": [{
            "type": "command", "command": " || ".join(f'{python} -I "${{CLAUDE_PROJECT_DIR}}/desk/guard.py"' for python in PYTHONS), "timeout": 30, "onFailure": "block"}]}]},
    }


# ---------------------------------------------------------------- Codex
# Everything that would give the model another way to do something here. What is not known to a newer Codex does nothing.
OFF = ("shell_tool", "unified_exec", "view_image", "image_generation", "apps", "plugins", "browser_use", "browser_use_external", "browser_use_full_cdp_access", "computer_use",
       "in_app_browser", "in_app_local_automation", "code_mode_host", "sleep_tool", "memories", "goals", "tool_suggest", "skill_mcp_dependency_install", "workspace_dependencies")
LONGEST = 900   # seconds. The first look at a job site that sends its whole list takes minutes


def config() -> str:
    asks = "\n".join(f'\n[mcp_servers.{guard.SERVER}.tools.{texts.tool(command)}]\napproval_mode = "prompt"' for command in claude.ONLY_WITH_A_YES)
    return f"""# How Codex works in this folder. It counts as soon as you trust the folder. chat/make.py writes this file.
# On a Mac or on Linux Python can be called python3. Then change the word behind "command" below, and the first word of the command in hooks.json.

# You are asked and no machine, also when your own settings say that nobody is asked.
approval_policy = "on-request"
approvals_reviewer = "user"
# There is no switch for the tool that changes files. With this one it has to ask you first, and the guard refuses it.
sandbox_mode = "read-only"
web_search = "disabled"

# The model gets no command line and can open no file. It gets the tools of the desk.
[features]
{chr(10).join(f"{name} = false" for name in OFF)}
hooks = true

[agents]
enabled = false

# The desk itself. Codex waits for it before the chat begins, and says so when it can't start.
[mcp_servers.{guard.SERVER}]
command = "python"
args = ["-I", "desk_tools.py"]
required = true
# Some models write a script to reach their tools, and that way is closed above. So the desk is left out of it, and every model gets these tools directly.
omit_tools_from = ["code_mode"]
env_vars = ["JOBDESK_FOLDER", "JOBDESK_ENV"]
startup_timeout_sec = 30
tool_timeout_sec = {LONGEST}
default_tools_approval_mode = "approve"

# You are asked before each of these.{asks}
"""


def hooks() -> dict:
    """The second layer. Codex asks you to look at it once, under /hooks, and skips it until then."""
    command = " ".join(["python -I desk/guard.py codex", *map(texts.tool, claude.ONLY_WITH_A_YES)])
    return {"hooks": {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": command, "timeout": 30}]}]}}


# ---------------------------------------------------------------- all of them
def files() -> dict[str, str]:
    """Every file by its place in the folder."""
    def as_json(what: dict) -> str:
        return json.dumps(what, indent=2) + "\n"

    return {
        "CLAUDE.md": texts.rules("claude"),
        ".claude/settings.json": as_json(settings()),
        **{f".claude/skills/{name}/SKILL.md": texts.skill("claude", name) for name in texts.SKILLS},
        "AGENTS.md": texts.rules("codex"),
        ".codex/config.toml": config(),
        ".codex/hooks.json": as_json(hooks()),
        **{f".agents/skills/{name}/SKILL.md": texts.skill("codex", name) for name in texts.SKILLS},
    }


def write(folder: Path) -> list[str]:
    """Writes them all and gives back the names of the ones that were not like that before."""
    new = []
    for name, words in files().items():
        file = Path(folder) / name
        if not file.exists() or file.read_text(encoding="utf-8") != words:
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(words, encoding="utf-8", newline="\n")
            new.append(name)
    return new


def main(words: list[str]) -> int:
    asked = argparse.ArgumentParser(description="Writes the files that Claude Code and Codex load by themselves.")
    asked.add_argument("--to", type=Path, default=ROOT, help="another folder to write them into")
    new = write(asked.parse_args(words).to)
    print("\n".join(f"Written: {name}" for name in new) or "They are all there already, and nothing has changed.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
