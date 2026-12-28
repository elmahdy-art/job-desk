"""Asks an AI one thing and gets one answer in a fixed form, whichever AI it is.

    ask("code", fixed, question, form)      one question. `fixed` is the text that is the same for every question, and `form` is the JSON schema of the answer
        .text                               the answer, and empty when there is none that can be used
        .model .seconds .used               which model answered, how long it took, and the tokens that went in and came out. None is for "it did not say"
        .problem                            one plain sentence about what went wrong, and .over when the next question would end the same way
    ask("code", ..., search=True)           the same, and this time it may search the web, and nothing else. .searched is how many searches came back with something,
                                            and .extra the dollars that a search costs besides the tokens
    lacks("code")                           what is missing before it can be asked, as a plain sentence. It only looks and starts nothing
    signed_in("code")                       asks the program itself if somebody is signed in with a plan. Only after somebody has pressed the button
    price("claude")                         dollars for a million tokens in and out, None when the desk does not know it, and (0, 0) on a plan and on this computer
    usual("code", words)                    the tokens one question usually takes, in and out. The numbers behind that were measured
    in_the_file("claude")                   is its key in .env itself? A look with nobody there only takes it from there

Who can be asked, by the same names as in Set up:

    code      Claude Code on this computer, on the person's Claude plan
    codex     Codex on this computer, on the person's ChatGPT plan
    claude    Claude over the web, with a key, in Anthropic's form
    other     any other AI over the web, with a key, in OpenAI's form, or in Anthropic's when its address ends with /messages
    local     a model on this computer, in OpenAI's form
    none      nobody, and that is an answer too

The desk drives and the AI only answers. It gets no tools, no files, no web and nothing of an earlier question. What comes back is text that somebody else has to
hold against the posting, see reader.read_reply().

There is one exception, and it is only for the scout, see scout.py: a question that is asked with search=True comes with the web search of the AI, and still with no
other tool, no file, no command and no page it could open. Three of them can do that, see SEARCHERS. Whoever writes a page on the web can write to an AI that way, so
nothing in such an answer is believed.

A program never gets a key, see programs.py, and a program that says that a key pays anyway is not asked again. A key goes to the one address it is for, over a
safe line, and never on to another one. The keys are in .env and are read again every time. Neither a key nor the words of a program that failed are ever
shown: a failure is told in the desk's own words."""
import contextlib
import http.client
import json
import re
import socket
import ssl
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, replace
from urllib.parse import urlsplit

import desk

from . import programs, turns
from .boards import HEADERS, _StayThere
from .programs import CantStart, Stop
from .reader import LONGEST_REPLY, PRICES
from .shape import SEARCHERS

ANTHROPIC = "https://api.anthropic.com/v1/messages"
LONGEST_LOCAL = 16_000   # tokens. A model on this computer often thinks out loud first, and it costs nothing
LARGEST = 4_000_000      # bytes
CONNECT = 10             # seconds to reach an address
# What a question takes, measured on 27 December 2026 with the invented postings, see tryout.py: 162 questions to Claude Code, with Claude Opus 5.6 and Claude Haiku
# 5.5, and 26 to Codex. Nobody has measured the other three yet. They add nothing that the desk knows of, and their answers have the same form as the ones of Claude.
MEASURED = "27 December 2026"
ADDS = {"code": 830, "codex": 6_250}     # tokens of its own that a program puts before every question
ANSWERS = {"code": 330, "codex": 150}    # tokens of one answer, with the little thinking before it
AN_ANSWER = 400                          # the same for the ones nobody has measured
BUSY = "Another window of the desk is asking it right now. Try again when that is done."
HOW_MEASURED = {"code": f"That includes what Claude Code adds to every question, as it was measured on {MEASURED}.",
                "codex": f"Most of that is what Codex adds to every question, as it was measured on {MEASURED}."}
# A search of the scout: how many seconds it may take, how many searches one question may make, and the longest answer to it, in tokens.
FOR_A_SEARCH, SEARCHES, LONGEST_FOUND = 900, 5, 8_000
A_SEARCH = 0.01          # dollars for one search at Anthropic, besides the tokens. Read on its page about prices on 27 December 2026
FOUND = 40_000           # tokens that one search may bring back when the highest cost is reckoned. Anthropic names no limit for it
FOUND_USUALLY = 9_000    # and what it usually brings
USUAL_SEARCHES = 4       # of the ones it may make
# What a whole search took, in and out: four of them on 27 December 2026, two with Claude Opus 5.6 and two with Claude Haiku 5.5. Nobody has measured the other two yet.
SEARCHED: dict[str, tuple] = {"code": (75_600, 6_300)}
HOW_FAR_MEASURED = f"The four that were measured on {MEASURED} took between 69,000 and 96,000."
A_LONG_ONE = {"claude-haiku-5-5": (100_000, 5)}   # a question with more tokens than that costs so many times as much, by the same page
KEPT_READY = 1.25        # what Anthropic takes for a token it keeps ready for the next step of a search
WHOSE = ""               # only the tests change this: a played AI has turns of its own, and nobody waits for the real one
_KEY = re.compile(r"[!-~]{1,4000}")
_NAME = re.compile(r"[\w.:/@+-]{1,200}(?:\[1m\])?", re.A)   # a model's name can stand on a command line, so it has no other signs
_PRICE = re.compile(r"\s*\$?(\d+(?:\.\d+)?)\s*[,;/ ]\s*\$?(\d+(?:\.\d+)?)\s*")


@dataclass(frozen=True)
class Said:
    text: str = ""
    model: str = ""
    seconds: float = 0.0
    used: tuple[int, int] | None = None
    problem: str = ""
    over: bool = False
    searched: int = 0
    extra: float = 0.0


class _Bad(Exception):
    """Something went wrong, in one plain sentence. `used` is (0, 0) when nobody has worked on it, and None when that is not known."""

    def __init__(self, words: str, over: bool = False, used: tuple | None = None, model: str = "", extra: float = 0.0):
        super().__init__(words)
        self.over, self.used, self.model, self.extra = over, used, model, extra


# ---------------------------------------------------------------- the settings
def _setting(name: str, usual: str = "") -> str:
    return (desk.setting(name) or usual).strip()


def _model(name: str, usual: str) -> str:
    model = _setting(name, usual)
    if not _NAME.fullmatch(model):
        raise _Bad(f"{name} in .env is not the name of a model.", True, (0, 0))
    return model


def _key(name: str, title: str) -> str:
    key = _setting(name)
    if not key:
        raise _Bad(f"There is no key for {title} yet. Put it into the file .env in the desk's folder, behind {name}=. The file .env.example shows how. Never type a "
                   "key into this page.", True, (0, 0))
    if not _KEY.fullmatch(key):
        raise _Bad(f"What stands behind {name}= in .env can't be a key. It has a space or a letter in it that no key has.", True, (0, 0))
    return key


def _other() -> tuple[str, str]:
    """The address of another AI and the name of its owner, as far as the address tells it."""
    address = _setting("JOBDESK_AI_URL")
    if not address:
        raise _Bad("The desk does not know yet which AI to ask. Put its address into the file .env in the desk's folder, behind JOBDESK_AI_URL=. The file .env.example "
                   "shows how.", True, (0, 0))
    where = _parts(address)
    if where.scheme != "https" or not where.hostname or where.username:
        raise _Bad("JOBDESK_AI_URL in .env has to start with https://, or somebody on the way could read your key.", True, (0, 0))
    return address, where.hostname


def _local() -> str:
    address = _setting("JOBDESK_LOCAL_URL", "http://localhost:1234/v1")
    where = _parts(address)
    if where.scheme not in ("http", "https") or where.hostname not in ("localhost", "127.0.0.1", "::1"):
        raise _Bad("JOBDESK_LOCAL_URL in .env is not an address on this computer, so nothing was sent.", True, (0, 0))
    return address


def _local_model() -> str:
    """Ollama can also pass a question on to a big computer of its own. Those models have cloud at the end of their name."""
    model = _model("JOBDESK_LOCAL_MODEL", "local-model")
    if model.lower().endswith("cloud"):
        raise _Bad("The model in JOBDESK_LOCAL_MODEL does not run on this computer but at Ollama, so nothing was sent. Pick one that you have downloaded.", True, (0, 0))
    return model


def _parts(address: str):
    try:
        where = urlsplit(address)
        _ = where.port
        return where
    except ValueError:
        return urlsplit("")


def _dollars() -> tuple[float, float] | None:
    price = _PRICE.fullmatch(_setting("JOBDESK_AI_PRICE"))
    return (float(price[1]), float(price[2])) if price else None


# ---------------------------------------------------------------- one question over the web
def _reach(address: tuple, seconds: float, *_) -> socket.socket:
    """The name localhost stands for two addresses. LM Studio and Ollama listen at the second one, and Windows takes two seconds to find out that nobody is at the
    first. So the desk knocks at the second one first."""
    if address[0] == "localhost":
        with contextlib.suppress(OSError):
            there = socket.create_connection(("127.0.0.1", address[1]), 0.5)
            there.settimeout(seconds)
            return there
    return socket.create_connection(address, seconds)


class _Line:
    """What is open for one question, so that it can be cut off in the middle. On Windows a line that is cut does not wake up whoever listens to it, so the desk
    never listens for longer than a moment without looking up."""
    MOMENT = 0.25

    def __init__(self, seconds: float):
        self.end, self.open, self.cut = time.monotonic() + seconds, [], False

    def left(self) -> float:
        return max(0.1, self.end - time.monotonic())

    def heard(self, kind: type) -> type:
        """A socket of this kind that looks up."""
        line = self

        class One(kind):
            def recv_into(self, *where) -> int:
                while True:
                    self.settimeout(min(line.MOMENT, line.left()))
                    try:
                        return super().recv_into(*where)
                    except TimeoutError:
                        if line.cut or time.monotonic() >= line.end:
                            raise

            def sendall(self, *what) -> None:
                self.settimeout(line.left())
                return super().sendall(*what)
        return One

    def close(self) -> None:
        self.cut = True
        for one in list(self.open):
            with contextlib.suppress(OSError):
                socket.socket.shutdown(one, socket.SHUT_RDWR)

    def asker(self) -> urllib.request.OpenerDirector:
        line, safe = self, ssl.create_default_context()
        safe.sslsocket_class = self.heard(ssl.SSLSocket)

        def watched(kind):
            class One(kind):
                def __init__(self, *some, **more):
                    super().__init__(*some, **more)
                    self._create_connection = _reach

                def connect(self) -> None:
                    super().connect()
                    if kind is http.client.HTTPConnection:
                        self.sock = line.heard(socket.socket)(fileno=self.sock.detach())
                    line.open.append(self.sock)
                    if line.cut:
                        line.close()
            return One

        class Plain(urllib.request.HTTPHandler):
            def http_open(self, question):
                return self.do_open(watched(http.client.HTTPConnection), question)

        class Safe(urllib.request.HTTPSHandler):
            def https_open(self, question):
                return self.do_open(watched(http.client.HTTPSConnection), question, context=safe)

        return urllib.request.build_opener(_StayThere, Plain, Safe)


def _send(asker: urllib.request.OpenerDirector, question: urllib.request.Request):
    """The only place where the desk asks an AI over the web. The tests put a played one here, see tests/fake_ais.py."""
    if programs.nobody():
        raise _Bad("No AI is asked here, because JOBDESK_NO_AI is set.", True, (0, 0))
    return asker.open(question, timeout=CONNECT)


def _post(address: str, headers: dict, body: dict, line: _Line) -> dict:
    question = urllib.request.Request(address, json.dumps(body).encode(), {"User-Agent": HEADERS["User-Agent"], "Content-Type": "application/json", **headers})
    with _send(line.asker(), question) as reply:
        pieces, size = [], 0
        while piece := reply.read1(1 << 16):
            pieces.append(piece)
            size += len(piece)
            if size > LARGEST:
                raise ValueError
        said = json.loads(b"".join(pieces))
    if not isinstance(said, dict):
        raise ValueError
    return said


def _kind_of(refused: urllib.error.HTTPError) -> str:
    """The kind of a refusal by its own name, and never its words."""
    with contextlib.suppress(OSError, http.client.HTTPException, ValueError, AttributeError):
        error = json.loads(refused.read(20_000))["error"]
        return " ".join(str(error.get(name) or "") for name in ("type", "code"))
    return ""


_BUSY, _PLAIN = (408, 409, 429, 500, 502, 503, 504, 529), set()   # the addresses and models that did not take a form with the question


def _over_the_web(title: str, address: str, headers: dict, body: Callable[[bool], dict], hints: dict, seconds: float, stop: Stop, here: bool = False, formed: bool = True) -> dict:
    """Asks, and asks again when it is only busy for a moment. A model that does not know what a fixed form is gets the question once more without it, because the
    fixed text asks for the same form in words. `formed` is False when there was none from the start. `hints` say where to look in .env when the key or the model is wrong."""
    line, waits, which = _Line(seconds), [2, 6], (address, body(True)["model"])
    with stop.or_after(seconds, line.close) as late:
        while True:
            try:
                return _post(address, headers, body(formed and which not in _PLAIN), line)
            except urllib.error.HTTPError as refused:
                kind = _kind_of(refused)
                refused.close()
                number, no_money = refused.code, "billing" in kind or "insufficient_quota" in kind
                if number in (400, 422) and formed and which not in _PLAIN and not no_money:
                    _PLAIN.add(which)
                    continue
                wait = _pause(refused.headers.get("Retry-After"), waits) if number in _BUSY and not no_money else None
                if wait is not None and time.monotonic() + wait < line.end:
                    if stop.pressed.wait(wait):
                        raise _Bad("You stopped it.", used=(0, 0)) from None
                    continue
                raise _refused(title, number, no_money, hints) from None
            except (OSError, http.client.HTTPException, ValueError, AttributeError, RecursionError) as problem:
                why = getattr(problem, "reason", problem)
                if stop.pressed.is_set():
                    raise _Bad("You stopped it.") from None
                if late.is_set() or (isinstance(why, TimeoutError) and line.open):
                    raise _Bad(f"{title} did not answer within {_minutes(seconds)}.") from None
                if isinstance(why, ssl.SSLCertVerificationError):
                    raise _Bad("Python could not check that the address is safe. On a Mac, open the Python folder in Applications and run Install Certificates.",
                               True, (0, 0)) from None
                if not line.open:
                    raise _Bad(hints["silent"] if here else f"This computer could not reach {title}.", True, (0, 0)) from None
                raise _Bad(f"{title} sent something the desk can't read." if isinstance(why, ValueError) else f"The line to {title} broke off.") from None


def _pause(wanted: str | None, waits: list) -> float | None:
    if not waits:
        return None
    usual = waits.pop(0)
    return min(60.0, float(wanted)) if re.fullmatch(r"\d{1,4}(?:\.\d+)?", wanted or "") else usual


def _refused(title: str, number: int, no_money: bool, hints: dict) -> _Bad:
    if no_money or number == 402:
        return _Bad(f"Your account at {title} has no credit left, so it did not answer.", True, (0, 0))
    if number == 401:
        return _Bad(f"{title} did not take your key. {hints['key']}", True, (0, 0))
    if number == 403:
        return _Bad(f"{title} does not let this key use this model. {hints['key']}", True, (0, 0))
    if number == 404:
        return _Bad(f"{title} does not know this model, or there is nothing at this address. {hints['model']}", True, (0, 0))
    if number == 413:
        return _Bad(f"This posting is longer than {title} takes.", used=(0, 0))
    if number == 429:
        return _Bad(f"{title} was asked too often, or your account there has reached its limit. Try again later.", True, (0, 0))
    if 300 <= number < 400:
        return _Bad(f"{title} pointed to another address. The desk does not follow, because your key is only for the one in .env.", True, (0, 0))
    if number in (400, 422):
        return _Bad(f"{title} did not take the question (it said {number}). {hints['model']}", used=(0, 0))
    return _Bad(f"{title} could not answer just now (it said {number}).", used=(0, 0))


def _minutes(seconds: float) -> str:
    return f"{seconds / 60:g} minutes" if seconds > 60 else f"{seconds:g} second{'' if seconds == 1 else 's'}"


def _number(some: dict, *names: str) -> int:
    return sum(value for name in names if isinstance(value := some.get(name), int) and value > 0)


def _anthropic(title: str, address: str, headers: dict, model: str, fixed: str, question: str, form: dict, hints: dict, seconds: float, stop: Stop, search: bool = False) -> Said:
    """Anthropic's form. The model thinks as little as it can, because it only looks for words in a text. An answer after a search always names the places it is from, and
    the desk does not count on such a one keeping to a form. So for a search only the fixed text asks for it."""
    def body(formed: bool) -> dict:
        asked = {"model": model, "max_tokens": LONGEST_FOUND if search else LONGEST_REPLY, "system": fixed, "messages": [{"role": "user", "content": question}]}
        if search:
            return asked | {"output_config": {"effort": "low"}, "tools": [{"type": "web_search_20250305", "name": "web_search", "max_uses": SEARCHES}]}
        return asked | ({"output_config": {"effort": "low", "format": {"type": "json_schema", "schema": form}}} if formed else {})

    said = _over_the_web(title, address, {"anthropic-version": "2026-10-21"} | headers, body, hints, seconds, stop, formed=not search)
    count = said.get("usage") if isinstance(said.get("usage"), dict) else None
    used = (_number(count, "input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"), _number(count, "output_tokens")) if count else None
    name, blocks = str(said.get("model") or model), [one for one in said["content"] if isinstance(one, dict)] if isinstance(said.get("content"), list) else []
    wrong = {"max_tokens": "cut", "refusal": "no", "schema_enforcement_failed": "form", "pause_turn": "paused"}.get(said.get("stop_reason"), "")
    if not search:
        return _whole(title, "".join([str(one.get("text") or "") for one in blocks if one.get("type") == "text"][-1:]), name, used, wrong)
    after = max((n for n, one in enumerate(blocks) if one.get("type") == "web_search_tool_result"), default=-1)   # the answer comes in pieces, one for every place it is from
    searched = sum(one.get("type") == "web_search_tool_result" and isinstance(one.get("content"), list) for one in blocks)
    extra = _extra(model, count, searched)
    if any(one.get("type") not in _SEARCHING and (one.get("type"), one.get("name")) != ("server_tool_use", "web_search") for one in blocks):
        raise _Bad(_TOOL.format(title), True, used, name, extra)
    text = "".join(str(one.get("text") or "") for one in blocks[after + 1:] if one.get("type") == "text")
    return replace(_whole(title, text, name, used, wrong, extra), searched=searched)


_SEARCHING = ("text", "thinking", "redacted_thinking", "web_search_tool_result")   # what can stand in an answer after a search


def _extra(model: str, count: dict | None, searched: int) -> float:
    """The dollars of a search that the price of its tokens does not show: the searches themselves, what is kept ready between two of them, and a long question."""
    rate = PRICES.get(model)
    if not count or not rate:
        return 0.0
    told = count.get("server_tool_use") if isinstance(count.get("server_tool_use"), dict) else {}
    ready, out = _number(count, "cache_creation_input_tokens"), _number(count, "output_tokens")
    came = ready + _number(count, "input_tokens", "cache_read_input_tokens")
    return (cost(rate, (came + ready * (KEPT_READY - 1), out)) * _times(model, came) - cost(rate, (came, out))
            + max(searched, _number(told, "web_search_requests")) * A_SEARCH)


def _times(model: str, tokens: float) -> int:
    """How many times as much a question costs because it is a long one."""
    most, times = A_LONG_ONE.get(model, (float("inf"), 1))
    return times if tokens > most else 1


def _openai(title: str, address: str, headers: dict, model: str, fixed: str, question: str, form: dict, hints: dict, seconds: float, stop: Stop,
            longest: int = LONGEST_REPLY, here: bool = False) -> Said:
    """OpenAI's form, which most others speak too. Only OpenAI itself has another name for the longest answer."""
    most = "max_completion_tokens" if urlsplit(address).hostname == "api.openai.com" else "max_tokens"

    def body(formed: bool) -> dict:
        return {"model": model, most: longest, "messages": [{"role": "system", "content": fixed}, {"role": "user", "content": question}]} | (
            {"response_format": {"type": "json_schema", "json_schema": {"name": "answers", "strict": True, "schema": form}}} if formed else {})

    said = _over_the_web(title, address, headers, body, hints, seconds, stop, here)
    count = said.get("usage") if isinstance(said.get("usage"), dict) else None
    used = (_number(count, "prompt_tokens"), _number(count, "completion_tokens")) if count else None
    first = (said.get("choices") or [{}])[0] if isinstance(said.get("choices"), list) else {}
    first = first if isinstance(first, dict) else {}
    message = first.get("message") if isinstance(first.get("message"), dict) else {}
    text = re.sub(r"<think>.*?</think>", "", str(message.get("content") or ""), flags=re.S)
    return _whole(title, text, str(said.get("model") or model), used,
                  "no" if message.get("refusal") else {"length": "cut", "content_filter": "no"}.get(first.get("finish_reason"), ""))


def _whole(title: str, text: str, model: str, used: tuple | None, wrong: str = "", extra: float = 0.0) -> Said:
    """The answer, when it is a whole one."""
    problem = {"cut": f"The answer of {title} was longer than the desk allows, so it was cut off.", "no": f"{title} did not want to answer this one.",
               "form": f"{title} did not get its answer into the form that was asked for.",
               "paused": f"{title} stopped in the middle of its search, so there is no answer."}.get(wrong) or ("" if text.strip() else f"{title} sent an empty answer.")
    if problem:
        raise _Bad(problem, used=used, model=model, extra=extra)
    return Said(text=text, model=model, used=used, extra=extra)


def _claude_key(fixed: str, question: str, form: dict, seconds: float, stop: Stop, search: bool = False) -> Said:
    key, model = _key("ANTHROPIC_API_KEY", "Claude"), _model("JOBDESK_MODEL", "claude-opus-5-6")
    off = " Or web search is turned off for your account there, and then the Claude Console has a switch for it." if search else ""
    return _anthropic("Anthropic", ANTHROPIC, {"x-api-key": key}, model, fixed, question, form,
                      {"key": "Look at ANTHROPIC_API_KEY in .env.", "model": f"Look at JOBDESK_MODEL in .env.{off}"}, seconds, stop, search)


def _other_key(fixed: str, question: str, form: dict, seconds: float, stop: Stop) -> Said:
    address, title = _other()
    key, model = _key("JOBDESK_AI_KEY", title), _model("JOBDESK_AI_MODEL", "")
    hints = {"key": "Look at JOBDESK_AI_KEY in .env.", "model": "Look at JOBDESK_AI_MODEL and JOBDESK_AI_URL in .env."}
    address = address.rstrip("/")
    if address.endswith("/messages"):
        return _anthropic(title, address, {"x-api-key": key}, model, fixed, question, form, hints, seconds, stop)
    return _openai(title, _chat(address), {"Authorization": f"Bearer {key}"}, model, fixed, question, form, hints, seconds, stop)


def _on_this_computer(fixed: str, question: str, form: dict, seconds: float, stop: Stop) -> Said:
    address, model = _local(), _local_model()
    hints = {"key": "The program on this computer wants a key, and the desk has none for it.",
             "model": "Look at JOBDESK_LOCAL_MODEL in .env. It has to be the name that LM Studio or Ollama shows for the model.",
             "silent": "No model answers on this computer. Open LM Studio, load a model and start its server, or start Ollama. When the server has another address, "
                       "put it into .env behind JOBDESK_LOCAL_URL=."}
    return _openai("The model on this computer", _chat(address.rstrip("/")), {}, model, fixed, question, form, hints, seconds, stop, LONGEST_LOCAL, here=True)


def _chat(address: str) -> str:
    return address if address.endswith("/chat/completions") else f"{address}/chat/completions"


# ---------------------------------------------------------------- one question to a program of a plan
_LINES = {"code": "Claude Code", "codex": "Codex"}
_COMMAND = {"code": "claude", "codex": "codex"}
_WANTS = {"claude": ("ANTHROPIC_API_KEY",), "other": ("JOBDESK_AI_URL", "JOBDESK_AI_KEY", "JOBDESK_AI_MODEL", "JOBDESK_AI_PRICE")}   # what has to stand in .env for them
_THEIRS = {"code": ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_GIT_BASH_PATH"), "codex": ("CODEX_HOME", "CODEX_CA_CERTIFICATE")}   # where the person keeps the program's folder
_MISSING = {
    "code": "The desk did not find Claude Code on this computer. Get it from claude.com/claude-code, open a terminal, type claude and sign in with your Claude account. "
            "Then close the desk and open it again.",
    "codex": "The desk did not find Codex on this computer, not as the command codex and not inside the ChatGPT app either. Get it from chatgpt.com/codex and sign in with your "
             "ChatGPT account. Then close the desk and open it again."}
_NOBODY = {
    "code": "Nobody is signed in to Claude Code on this computer. Open a terminal, type claude and sign in with your Claude account. Then try again here.",
    "codex": "Nobody is signed in to Codex on this computer. Open the ChatGPT app, or type codex in a terminal, and sign in with your ChatGPT account. Then try again here."}
_A_KEY = {
    "code": "Claude Code on this computer is signed in with a key, so every question would be paid for one by one. The desk stopped. Type claude in a terminal, then "
            "/login, and pick your Claude account with a plan.",
    "codex": "Codex on this computer is signed in with a key, so every question would be paid for one by one. The desk stopped. Type codex logout in a terminal, then "
             "codex login, and pick your ChatGPT account."}
_OLD = "{} did not understand the desk. It is probably an older version, so update it and try again."
_WHEN = re.compile(r"\bresets (?:at )?((?:[A-Z][a-z]{2} )?(?:[A-Z][a-z]{2} \d{1,2},? (?:at )?)?\d{1,2}(?::\d\d)? ?(?:[ap]m)?)\b")
# What the two say when they can't go on, from their public pages. The words are only looked for, and never shown.
_SIGNS = (
    ("nobody", re.compile(r"not logged in|not signed in|please run /login|run codex login|codex login|login (?:has )?expired|sign(?:ed)? in again|log ?in again|"
                          r"oauth (?:token|session)|refresh token|authentication_error|failed to authenticate|401 unauthorized", re.I)),
    ("key", re.compile(r"credit balance is too low|invalid api key|external api key", re.I)),
    ("money", re.compile(r"requires? (?:extra usage|usage credits)|usage credits (?:required|ran out)|out of (?:extra usage|usage credits)|credits_required|monthly spend limit", re.I)),
    ("busy", re.compile(r"not your usage limit|overloaded|temporarily|high demand|at capacity|\b5\d\d\b", re.I)),
    ("limit", re.compile(r"(?:hit|reached) your .{0,40}limit|usage limit|limit reached|rate limit", re.I)),
    ("model", re.compile(r"selected model|model .{0,80}(?:not (?:exist|found|supported|available)|does not exist|no access)", re.I)),
    ("old", re.compile(r"unknown (?:option|argument|command)|unexpected argument|unrecognized (?:option|argument|subcommand)", re.I)))


def _what_went_wrong(which: str, words: str, model: str = "") -> _Bad:
    """The program's own words, turned into one plain sentence of the desk."""
    title, sign = _LINES[which], next((name for name, pattern in _SIGNS if pattern.search(words)), "")
    when = _WHEN.search(words)
    name, again = ("JOBDESK_CLAUDE_MODEL" if which == "code" else "JOBDESK_CODEX_MODEL"), f" It opens again at {when[1].strip()}." if when else ""
    return {
        "nobody": lambda: _Bad(_NOBODY[which], True, (0, 0)),
        "key": lambda: _Bad(_A_KEY[which], True, None, model),
        "money": lambda: _Bad(f"{title} wants money on top of your plan for this, so the desk stopped.", True, None, model),
        "busy": lambda: _Bad(f"{title} could not answer just now, because too many people ask it.", used=None, model=model),
        "limit": lambda: _Bad(f"You have reached the limit of your plan in {title}.{again}", True, None, model),
        "model": lambda: _Bad(f"{title} does not know this model, or your plan does not have it. Look at {name} in .env.", True, (0, 0)),
        "old": lambda: _Bad(_OLD.format(title), True, (0, 0)),
    }.get(sign, lambda: _Bad(f"{title} stopped, and the desk does not know why. Try the same program in a terminal.", used=None, model=model))()


def _lines_of(out: str) -> list[dict]:
    """What a program printed: one JSON object, a list of them, or one on every line. Anything else between them does not count."""
    try:
        whole = json.loads(out)
        return [one for one in (whole if isinstance(whole, list) else [whole]) if isinstance(one, dict)]
    except (ValueError, RecursionError):
        found = []
    for line in out.splitlines():
        with contextlib.suppress(ValueError, RecursionError):
            one = json.loads(line)
            found += [one] if isinstance(one, dict) else []
    return found


def _program(which: str, words: Callable, question: str, files: dict, own: Callable | None, seconds: float, stop: Stop) -> programs.Ran:
    """Starts the program and says in plain words when that alone went wrong."""
    path = programs.find(_COMMAND[which])
    if not path:
        raise _Bad(_MISSING[which], True, (0, 0))
    try:
        ran = programs.run(lambda room: [path, *words(room)], question, files, _THEIRS[which], own, seconds, stop)
    except CantStart as problem:
        raise _Bad(f"{_LINES[which]} did not start, because {problem}.", True, (0, 0)) from None
    if ran.stopped:
        raise _Bad("You stopped it.")
    if ran.late:
        raise _Bad(f"{_LINES[which]} did not answer within {_minutes(seconds)}, so the desk ended it.")
    return ran


def _own_claude(room) -> dict:
    """What the desk tells Claude Code by itself: to look for no newer version, to write nothing down, to give up soon, and to look for a key nowhere."""
    return {"DISABLE_AUTOUPDATER": "1", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "CLAUDE_CODE_DISABLE_ARTIFACT": "1", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
            "CLAUDE_CODE_SKIP_PROMPT_HISTORY": "1", "CLAUDE_CODE_MAX_RETRIES": "2", "ANTHROPIC_CONFIG_DIR": str(room / "temp" / "no-keys")}


def _own_searcher(room) -> dict:
    return _own_claude(room) | {"CLAUDE_CODE_MAX_WEB_SEARCHES_PER_SESSION": str(SEARCHES)}


_SEARCH_TOOL = "WebSearch"   # it gives back titles and addresses. The tool that opens a page has another name, and nobody gets that one


def _claude_words(model: str, search: bool = False) -> Callable:
    """The form of the answer is not on the command line. Other programs could read it there, and a .cmd would change its quote marks. The fixed text asks for it in
    words instead. For a search there is one tool, and it is allowed beforehand, because nobody is there who could say yes to it."""
    return lambda room: [
        "-p", "--safe-mode", "--tools", *((_SEARCH_TOOL, "--allowedTools", _SEARCH_TOOL) if search else ("",)), "--disallowedTools", "mcp__*", "--strict-mcp-config", "--setting-sources", "project", "--no-session-persistence",
        "--disable-slash-commands", "--no-chrome", "--output-format", "stream-json", "--verbose", "--model", model, "--effort", "low",
        "--system-prompt-file", str(room / "fixed.txt")]


def _parts_of(lines: list[dict], who: str) -> list[dict]:
    """Every piece in the messages of one side, "assistant" or "user"."""
    messages = [one["message"] for one in lines if one.get("type") == who and isinstance(one.get("message"), dict)]
    return [part for one in messages if isinstance(one.get("content"), list) for part in one["content"] if isinstance(part, dict)]


def _of_all_models(some: dict) -> tuple[int, int] | None:
    """A search is a question of its own to a model, so what it took stands with every model that had a part in it."""
    each = [one for one in some.values() if isinstance(one, dict)]
    return (sum(_number(one, "inputTokens", "cacheReadInputTokens", "cacheCreationInputTokens") for one in each), sum(_number(one, "outputTokens") for one in each)) if each else None


def _claude_code(fixed: str, question: str, form: dict, seconds: float, stop: Stop, search: bool = False) -> Said:
    words = _claude_words(_model("JOBDESK_CLAUDE_MODEL", "opus"), search)
    ran = _program("code", words, question, {"fixed.txt": fixed}, _own_searcher if search else _own_claude, seconds, stop)
    lines = _lines_of(ran.out)
    first = next((one for one in lines if one.get("type") == "system" and one.get("subtype") == "init"), {})
    result = next((one for one in reversed(lines) if one.get("type") == "result"), {})
    messages = [one["message"] for one in lines if one.get("type") == "assistant" and isinstance(one.get("message"), dict)]
    of_all = result.get("modelUsage") if isinstance(result.get("modelUsage"), dict) else {}
    model = next((str(one["model"]) for one in reversed(messages) if str(one.get("model") or "<")[0] != "<"), "") or str(first.get("model") or "") or next(iter(of_all), "")
    if first.get("apiKeySource") not in (None, "", "none", "oauth"):   # none is for a plan, and oauth is an older word for it
        raise _Bad(_A_KEY["code"], True, None, model)
    if not result or result.get("is_error") or result.get("subtype", "success") != "success":
        raise _what_went_wrong("code", " ".join([str(result.get("result") or ""), str(result.get("errors") or ""), str(result.get("api_error_status") or ""), ran.err]
                                                if result else [ran.out[-4000:], ran.err]), model)
    tools = [part for part in _parts_of(lines, "assistant") if "tool_use" in str(part.get("type"))]
    if any(not search or (part.get("type"), part.get("name")) != ("tool_use", _SEARCH_TOOL) for part in tools):
        raise _Bad(_TOOL.format("Claude Code"), True, None, model)
    count = result.get("usage") if isinstance(result.get("usage"), dict) else None
    used = (_number(count, "input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"), _number(count, "output_tokens")) if count else None
    used, given = (_of_all_models(of_all) if search else None) or used, result.get("structured_output")
    said = _whole("Claude Code", json.dumps(given) if isinstance(given, dict) else str(result.get("result") or ""), model, used)
    if search:
        came = {part.get("tool_use_id") for part in _parts_of(lines, "user") if part.get("type") == "tool_result" and part.get("is_error") is not True}
        said = replace(said, searched=sum(part.get("id") in came for part in tools))
    near = [one["rate_limit_info"] for one in lines if one.get("type") == "rate_limit_event" and isinstance(one.get("rate_limit_info"), dict)]
    if any(one.get("overageEnabled") is True for one in near):
        return replace(said, over=True, problem="Your Claude plan is almost used up, and you let Claude Code go on with paid usage after that. The desk stopped before it "
                                                "costs you anything.")
    return said


_TOOL = "{} used a tool of its own, and the desk only wants an answer. So this answer does not count, and the desk stopped."
# Everything that Codex could do besides answering, turned off by the names on its public pages. No word here has a quote mark, because a .cmd would change it.
_CODEX_OFF = (
    "features.shell_tool=false", "web_search=disabled", "features.view_image=false", "features.apps=false", "features.hooks=false", "features.multi_agent=false",
    "features.goals=false", "features.memories=false", "features.remote_plugin=false", "features.shell_snapshot=false", "skills.bundled.enabled=false",
    "skills.include_instructions=false", "project_doc_max_bytes=0", "history.persistence=none", "analytics.enabled=false", "model_reasoning_effort=low")


def _codex(fixed: str, question: str, form: dict, seconds: float, stop: Stop, search: bool = False) -> Said:
    """The fixed text takes the place of the long instructions that Codex brings along. That saves a third of every question. The person's own AGENTS.md is still read. When
    it may search, it does that in the list of pages that OpenAI keeps, so nobody on the web hears of a question, and no address is opened that somebody has put in its way."""
    model = _model("JOBDESK_CODEX_MODEL", "-")
    named = [] if model == "-" else ["--model", model]
    off = [one.replace("web_search=disabled", "web_search=cached") for one in _CODEX_OFF] if search else _CODEX_OFF

    def words(room) -> list[str]:
        return ["exec", "-", "--ephemeral", "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check", "--sandbox", "read-only", "--json",
                "--output-schema", str(room / "form.json"), *named, *(word for one in (*off, f"model_instructions_file={room / 'fixed.txt'}") for word in ("-c", one))]

    ran = _program("codex", words, question, {"form.json": json.dumps(form), "fixed.txt": fixed}, None, seconds, stop)
    lines, model = _lines_of(ran.out), named[1] if named else ""
    items = [one["item"] for one in lines if one.get("type") == "item.completed" and isinstance(one.get("item"), dict)]
    wrong = [json.dumps(one) for one in lines if one.get("type") in ("turn.failed", "error")]
    done = next((one for one in reversed(lines) if one.get("type") == "turn.completed"), None)
    if done is None or ran.code:
        raise _what_went_wrong("codex", " ".join([*wrong, ran.err]), model)
    if any(one.get("type") not in ("agent_message", "reasoning", "error", None, *(("web_search",) if search else ())) for one in items):
        raise _Bad(_TOOL.format("Codex"), True, None, model)
    count = done.get("usage") if isinstance(done.get("usage"), dict) else None
    used = (_number(count, "input_tokens"), _number(count, "output_tokens")) if count else None
    said = _whole("Codex", next((str(one.get("text") or "") for one in reversed(items) if one.get("type") == "agent_message"), ""), model, used)
    return replace(said, searched=sum(one.get("type") == "web_search" for one in items))


def signed_in(which: str, stop: Stop | None = None) -> str:
    """Asks the program itself if somebody is signed in with a plan, in the same clean surroundings as every question. Empty when it is so, or when it only says
    something the desk does not know: the first question shows it then. The two do not ask their model anything for this."""
    if which not in _LINES:
        return ""
    words = {"code": ["auth", "status"], "codex": ["login", "status"]}[which]
    try:
        ran = _program(which, lambda room: words, "", {}, _own_claude if which == "code" else None, 60, stop or Stop())
    except _Bad as bad:
        return str(bad)
    if which == "codex":
        said = f"{ran.out} {ran.err}"
        return _NOBODY["codex"] if ran.code or "not logged in" in said.lower() else _A_KEY["codex"] if "api key" in said.lower() else ""
    said = next(iter(_lines_of(ran.out)), {})
    if said.get("loggedIn") is False or said.get("authMethod") == "none" or (ran.code and not _SIGNS[-1][1].search(ran.err)):
        return _NOBODY["code"]
    return _A_KEY["code"] if said.get("authMethod") in ("api_key", "api_key_helper", "third_party") else ""


# ---------------------------------------------------------------- all of them in one way
@dataclass(frozen=True)
class Kind:
    """`pays` is "plan", "use" when every question is paid for, or "" for free. `at_once` is how many questions it gets at the same time, and `seconds` how long it
    may take for one."""
    one: Callable
    pays: str
    at_once: int
    seconds: float
    alone: str = ""   # the name of the turn, when it can only work on one question at a time, whoever asks


KINDS = {
    "code": Kind(_claude_code, "plan", 3, 180),
    "codex": Kind(_codex, "plan", 1, 180, "codex"),   # it writes its sign-in anew while it works, so two at once could sign the person out
    "claude": Kind(_claude_key, "use", 4, 180),
    "other": Kind(_other_key, "use", 4, 180),
    "local": Kind(_on_this_computer, "", 1, 600, "a model on this computer")}


def lacks(which: str) -> str:
    try:
        if which in _LINES:
            return "" if programs.find(_COMMAND[which]) else _MISSING[which]
        if which == "claude":
            _key("ANTHROPIC_API_KEY", "Claude")
            _model("JOBDESK_MODEL", "claude-opus-5-6")
        if which == "other":
            _, title = _other()
            _key("JOBDESK_AI_KEY", title)
            if not _setting("JOBDESK_AI_MODEL"):
                raise _Bad("The desk does not know yet which model to ask for. Put its name into .env, behind JOBDESK_AI_MODEL=.")
            _model("JOBDESK_AI_MODEL", "")
        if which == "local":
            _local()
            _local_model()
    except _Bad as bad:
        return str(bad)
    return ""


def model(which: str) -> str:
    """The model that would be asked, as far as the desk knows that before the question."""
    names = {"claude": ("JOBDESK_MODEL", "claude-opus-5-6"), "other": ("JOBDESK_AI_MODEL", ""), "local": ("JOBDESK_LOCAL_MODEL", "local-model"),
             "code": ("JOBDESK_CLAUDE_MODEL", "opus"), "codex": ("JOBDESK_CODEX_MODEL", "")}
    return _setting(*names[which]) if which in names else ""


def price(which: str) -> tuple[float, float] | None:
    if which not in KINDS or KINDS[which].pays != "use":
        return 0.0, 0.0
    return PRICES.get(model("claude")) if which == "claude" else _dollars()


def in_the_file(which: str) -> bool:
    """Is everything this AI wants in .env itself? A key that was only typed into one window, or that is there for other programs, is none for a look with nobody there."""
    saved = desk.settings()
    return all((saved.get(name) or "").strip() for name in _WANTS.get(which, ()))


def usual(which: str, words: str) -> tuple[float, float]:
    """Roughly, the tokens one question takes, in and out. `words` is everything the desk sends. About four letters are a token in English."""
    return len(words) / 4 + ADDS.get(which, 0), ANSWERS.get(which, AN_ANSWER)


def usual_search(which: str, words: str) -> tuple[float, float]:
    """The same for a search. Every step of it takes along everything from the steps before."""
    steps = USUAL_SEARCHES + 1
    return SEARCHED.get(which) or ((len(words) / 4 + ADDS.get(which, 0)) * steps + FOUND_USUALLY * sum(range(steps)), 1_500)


def cost(rate: tuple[float, float], used: tuple[float, float]) -> float:
    return (used[0] * rate[0] + used[1] * rate[1]) / 1e6


def highest_search(rate: tuple[float, float], fixed: str, question: str) -> float:
    """The most a search can cost with a key, as far as anybody can say that: every search it may make, each with FOUND tokens, and all of them taken along to the steps after it.
    Anthropic names no limit for what one search brings back, so FOUND is well over anything that was measured. What it cost is written down afterwards, also if it was more."""
    sent, steps = len((fixed + question).encode()) + 1_200, SEARCHES + 1
    came = steps * sent + FOUND * sum(range(steps))
    return cost(rate, (came * KEPT_READY, LONGEST_FOUND)) * _times(model("claude"), came) + SEARCHES * A_SEARCH


def highest(rate: tuple[float, float], fixed: str, question: str, form: dict) -> float:
    """The most one question can cost: the longest answer that is allowed, and one token for every byte that is sent. A token is never smaller than a byte, so it
    can't be more. The 600 are for what the other side adds around it."""
    return cost(rate, (len((fixed + question + json.dumps(form)).encode()) + 600, LONGEST_REPLY))


def ask(which: str, fixed: str, question: str, form: dict, seconds: float | None = None, stop: Stop | None = None, search: bool = False) -> Said:
    """One question. It never raises for something the other side did, and it ends in time."""
    if which not in KINDS:
        return Said(problem="Nobody reads for you, so nobody was asked.", used=(0, 0), over=True)
    if search and which not in SEARCHERS:
        return Said(problem="This AI can't search the web for the desk, so nobody was asked.", used=(0, 0), over=True)
    kind, stop, may = KINDS[which], stop or Stop(), {"search": True} if search else {}
    seconds, begun, turn = seconds or (FOR_A_SEARCH if search else kind.seconds), time.monotonic(), None
    try:
        if kind.alone:
            turn = _in_turn(kind.alone, seconds, stop)
            begun = time.monotonic()   # the time in the queue is not the time it took
        said = kind.one(fixed, question, form, seconds, stop, **may)
    except _Bad as bad:
        said = Said(problem=str(bad), over=bad.over, used=bad.used, model=bad.model, extra=bad.extra)
    finally:
        if turn:
            turn.give()
    return replace(said, seconds=time.monotonic() - begun)


def _in_turn(name: str, seconds: float, stop: Stop) -> turns.Shared:
    """One question at a time, also when another program of the desk asks. Whoever waits hears a Stop."""
    turn, end = turns.shared(f"asking {WHOSE}{name}"), time.monotonic() + seconds
    while not turn.take(0.25):
        if stop.pressed.is_set():
            raise _Bad("You stopped it.", used=(0, 0))
        if time.monotonic() > end:
            raise _Bad(BUSY, True, (0, 0))
    return turn
