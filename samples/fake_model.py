"""A stand in for a real model, so everything can be tried and tested for free. It does not read. It looks its answers up
in fake_answers.json, so it tests the desk and never how well a model reads.

It is also the privacy check. It sees every request the desk sends, headers included. It takes out the posting's own words,
which anyone can read, and refuses the request when the rest holds the person's name, their lowest pay in any usual
spelling, a private answer, or a word about what an answer is for.

It answers in two formats, the one Claude uses and the one local model programs use."""
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SCRIPT = json.loads(Path(__file__).with_name("fake_answers.json").read_text(encoding="utf-8"))
SCRIPT.pop("_note")
POSTINGS = {j["id"]: j for f in sorted(Path(__file__).parent.glob("*/postings.json")) for j in json.loads(f.read_text(encoding="utf-8"))}
LOG: list[dict] = []        # every request: its path, all its text, and the private thing found in it, if any
WATCH: list[tuple] = []     # (what it is, the pattern that finds it)
_server = None

# Written out here on purpose, and not taken from the desk, so a mistake there can't hide itself.
_A_YEAR = {"year": 1, "month": 12, "week": 52, "day": 260, "hour": 2080}
_PRIVATE = {
    "degree": r"degree (?:I|you|they|he|she) (?:don't|do not|doesn't|does not) have|(?:no|without a|lacks a) degree",
    "licence": r"licen[cs]e (?:I|you|they|he|she) (?:don't|do not|doesn't|does not) have|(?:no|without a|lacks a) licen[cs]e",
    "permit": r"(?:your|my|their|needs? a|needs?) work permit|can't sponsor|cannot sponsor|needs? sponsorship"}
_PURPOSE = r"rules? (?:it )?out|ruled out|tells? (?:me|you)\b|deal.?breaker"


def reset() -> None:
    LOG.clear()
    WATCH.clear()


def watch(me: dict) -> None:
    """From now on, refuse any request that holds something private about this person."""
    WATCH[:] = [("what an answer is for", re.compile(_PURPOSE, re.I))]
    if me["name"]:
        WATCH.append(("the name", re.compile(rf"\b{re.escape(me['name'])}\b")))
    WATCH.extend((f"the answer about a {key}", re.compile(_PRIVATE[key], re.I)) for key in _PRIVATE if key in me["deal_breakers"])
    lowest = me["pay"]["lowest"]
    if lowest:
        ways = {f"{lowest:,}", f"{lowest}", f"{lowest:,}".replace(",", "."), f"{lowest:,}".replace(",", " "),
                f"{lowest / 1000:g}k", f"{lowest / 1000:g} k"}
        for times in _A_YEAR.values():   # the same pay by the year, month, week, day and hour
            same = lowest * _A_YEAR[me["pay"]["per"]] / times
            ways |= {form for form in (f"{same:,.0f}", f"{same:.0f}", f"{same:,.2f}", f"{same:.2f}")
                     if sum(c.isdigit() for c in form) > 3}
        WATCH.append(("the lowest pay", re.compile(r"(?<![\d.,])(?:" + "|".join(map(re.escape, sorted(ways, key=len, reverse=True)))
                                                   + r")(?!\d)", re.I)))


def added(text: str) -> str:
    """What the desk wrote itself: a request without the words of its posting."""
    job = re.search(r"^posting: (\S+)$", text, re.M)
    for words in sorted(POSTINGS.get(job[1], {}).values() if job else (), key=len, reverse=True):
        text = text.replace(words, " ") if words else text
    return text


def leak_in(text: str) -> str | None:
    """The first private thing in some words, or None."""
    return next((f"{what}: {found[0]}" for what, pattern in WATCH if (found := pattern.search(text))), None)


def _texts(value):
    """Every piece of text and every number anywhere inside a request."""
    if isinstance(value, dict):
        for name, inside in value.items():
            yield name
            yield from _texts(inside)
    elif isinstance(value, list):
        for inside in value:
            yield from _texts(inside)
    elif value is not None:
        yield str(value)


def answer(text: str) -> str:
    """The scripted reply: one entry for each question that was asked, and none for a question that was not."""
    job = re.search(r"^posting: (\S+)$", text, re.M)[1]
    script = SCRIPT.get(job, {})
    if isinstance(script, str):   # a test can put a broken reply here
        return script
    asked = re.findall(r"^(\w+): ", text[text.index("QUESTIONS"):text.index("THE POSTING")], re.M)
    return json.dumps({name: dict(zip(("answer", "quote"), script.get(name, ("not stated", "")))) for name in asked})


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        skip = ("host", "content-length", "x-api-key", "authorization")   # a port or a key is not about the person
        text = "\n".join([self.path, *(v for k, v in self.headers.items() if k.lower() not in skip), *_texts(body)])
        entry = {"path": self.path, "text": text, "leak": leak_in(added(text))}
        LOG.append(entry)
        claude = self.path.endswith("/messages")
        refused = [f"{p} is not supported" for p in ("temperature", "top_p", "top_k", "tool_choice") if claude and p in body]
        problem = f"private: {entry['leak']}" if entry["leak"] else refused[0] if refused else None
        if problem:
            return self._send(400, {"type": "error", "error": {"type": "invalid_request_error", "message": problem}})
        said, tokens = answer(text), len(text) // 4
        if claude:   # like the current models, it starts with an empty thinking block
            return self._send(200, {
                "id": f"msg_{len(LOG)}", "type": "message", "role": "assistant", "model": body["model"],
                "content": [{"type": "thinking", "thinking": "", "signature": "fake"}, {"type": "text", "text": said}],
                "stop_reason": "end_turn", "stop_sequence": None, "usage": {"input_tokens": tokens, "output_tokens": 200}})
        self._send(200, {
            "id": f"chat_{len(LOG)}", "object": "chat.completion", "created": 0, "model": body["model"],
            "choices": [{"index": 0, "message": {"role": "assistant", "content": said}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": tokens, "completion_tokens": 200, "total_tokens": tokens + 200}})

    def _send(self, code: int, reply: dict) -> None:
        raw = json.dumps(reply).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def serve() -> str:
    """Start it once, on this computer only, and give its address."""
    global _server
    if not _server:
        _server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        threading.Thread(target=_server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{_server.server_address[1]}"
