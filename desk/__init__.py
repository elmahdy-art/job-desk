"""Job desk: a person's answers decide which jobs they see."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# The file with the settings and the keys. JOBDESK_ENV can name another one, so that no test and no demo ever opens the real one.
SETTINGS = Path(os.getenv("JOBDESK_ENV") or ROOT / ".env")
# The keys of the job sites. They are never copied into the environment, so no program that the desk starts gets them. See keys.py.
SITE_KEYS = ("ADZUNA_APP_ID", "ADZUNA_APP_KEY", "USAJOBS_KEY", "USAJOBS_EMAIL", "REED_KEY")


def settings() -> dict:
    """What is in .env right now. It is empty when there is none, or when it can't be opened. Some programs on Windows save plain text as UTF-16 or
    put a mark in front of it, and that is no reason not to start."""
    try:
        saved = SETTINGS.read_bytes()
    except OSError:
        return {}
    words = saved.decode("utf-16" if saved[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", "replace")
    pairs = (line.strip().partition("=") for line in words.splitlines())
    return {name.strip(): value.strip().strip("\"'") for name, equals, value in pairs if equals and not name.startswith("#")}


# The settings in .env, for whatever is not set already. The key of another AI stays in the file, see ai.py.
_FROM_THE_FILE = {_name: _value for _name, _value in settings().items() if _name and _name not in (*SITE_KEYS, "JOBDESK_AI_KEY") and _name not in os.environ}
os.environ.update(_FROM_THE_FILE)


def setting(name: str) -> str:
    """One setting as it is now, also when somebody has put it into .env a moment ago. What is in the file wins, and what was taken out of it is gone."""
    before = os.environ.get(name, "")
    return settings().get(name) or ("" if before == _FROM_THE_FILE.get(name) else before)


GIVEN = {_name: os.environ.pop(_name) for _name in SITE_KEYS if _name in os.environ}   # a key can also come from the environment, and it ends here


def folder() -> Path:
    """Where everything that belongs to the person is kept. Git ignores it."""
    return Path(os.getenv("JOBDESK_FOLDER") or ROOT / "my_desk")


# LangChain can copy every request to a website when one of these is on. The desk promises that private things stay
# on this computer, so here they are always off.
for _name in ("LANGSMITH_TRACING", "LANGSMITH_TRACING_V2", "LANGCHAIN_TRACING", "LANGCHAIN_TRACING_V2"):
    os.environ[_name] = "false"

# Some offices send all web traffic through another computer first. A model on this computer is never reached that way.
_direct = os.environ.get("NO_PROXY") or os.environ.get("no_proxy")
os.environ["NO_PROXY"] = os.environ["no_proxy"] = ",".join(filter(None, [_direct, "localhost", "127.0.0.1", "::1"]))
