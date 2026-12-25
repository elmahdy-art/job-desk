"""Job desk: a person's answers decide which jobs they see."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_env(path: Path) -> None:
    """The settings in .env, for whatever is not set already."""
    for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else ():
        name, equals, value = line.strip().partition("=")
        if equals and not name.startswith("#"):
            os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


_load_env(ROOT / ".env")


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
