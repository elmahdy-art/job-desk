"""Plays every AI the desk can ask, so that no test and no demo ever starts or asks a real one. fake_boards.py loads it, and from then on

    the only place that starts the program of an AI    starts played_ai.py, and refuses every other program
    the only place that asks an AI over the web        asks a server of this file, and refuses every other address
    where the desk looks for claude and codex          finds the played ones, when a test has put some there, and never the real ones
    the list that Windows keeps of the apps            is `apps`, which is empty until a test puts one there
    the ports of LM Studio and Ollama                  can't be reached, whoever tries
    every other desk that a test starts                gets JOBDESK_NO_AI, and then it starts and asks no AI at all

    with fake_ais.Played() as ais:
        ais.program("claude")                          there is a Claude Code on this computer now. script=True is for one that came with npm, a .cmd
        ais.does("claude", does="limit")               what it does from now on, see played_ai.py. signed="nobody" is for one that nobody has signed in to
        ais.started                                    how each one was started: words, around, here, in_here, beside, came
        ais.everybody()                                all of them are there, for the demo
        ais.web("claude")                              the key and the address in .env of an AI that is asked over the web. Also "other" and "local"
        ais.how["claude"] = {"does": "half"}           what the server does from now on, see _Server
        ais.asked                                      every question that came in over the web: which, path, headers, body
        ais.leaks()                                    everything private in what any of them got, looked for with the check of samples/fake_model.py

Import fake_boards before this."""
import json
import os
import re
import socket
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

for _name in list(os.environ):   # what whoever runs the tests has set for an AI. The key that is no key stays, test_desk.py puts it there
    if (_name.upper().startswith(("JOBDESK_AI_", "JOBDESK_LOCAL_", "ANTHROPIC_", "OPENAI_", "CODEX_", "CLAUDE_CODE_OAUTH")) or _name.upper() in (
            "JOBDESK_MODEL", "JOBDESK_CLAUDE_MODEL", "JOBDESK_CODEX_MODEL")) and os.environ[_name] != "not-a-real-key":
        del os.environ[_name]
os.environ["JOBDESK_NO_AI"] = "yes"

from desk import ai, programs  # noqa: E402
from samples import fake_model  # noqa: E402
import played_reader  # noqa: E402
import played_scout  # noqa: E402

ROOT, PROGRAM = Path(__file__).resolve().parents[1], Path(__file__).with_name("played_ai.py")
really_start, really_find, really_send = programs._start, programs.find, ai._send
apps: list[tuple[str, str]] = []    # the list that Windows keeps of the apps, played. The real one is never read
KEY = "sk-invented-abcdefghij"
OTHER = "https://ai.invented.example/v1"
_there: dict[str, Path] = {}        # the played programs: {"claude": its file}
_roads: dict[str, str] = {}         # where a question goes instead: {the start of an address: the start of a played one}
_REAL_PORTS = (1234, 11434)


def _start(command, here, around, ways):
    """Only a played program is started, and one that is no script gets Python in front of it."""
    first = command[0] if isinstance(command, list) else re.match(r'"[^"]+" /d /v:off /s /c ""([^"]+)"', command)[1]
    for name, file in _there.items():
        if Path(first) == file:
            if isinstance(command, list):
                command = [sys.executable, "-I", str(PROGRAM), str(file.parent), name, *command[1:]]
            return programs.subprocess.Popen(command, cwd=here, env=around, stdin=-1, stdout=-1, stderr=-1, **ways)
    if isinstance(command, list) and command[0] == sys.executable and "-c" in command:   # the keeper, on a Mac and on Linux
        at = command.index("-c") + 3
        inside = next((name for name, file in _there.items() if Path(command[at]) == file), None)
        if inside:
            command = [*command[:at], sys.executable, "-I", str(PROGRAM), str(_there[inside].parent), inside, *command[at + 1:]]
            return programs.subprocess.Popen(command, cwd=here, env=around, stdin=-1, stdout=-1, stderr=-1, **ways)
    raise AssertionError(f"a test tried to start {first}")


def _find(name: str) -> str:
    return str(_there.get(name, ""))


def _send(asker, question):
    """The same question to a played address. Any other one is refused, also on this computer."""
    address = question.full_url
    for real, played in _roads.items():
        if address.startswith(real):
            other = urllib.request.Request(played + address[len(real):], question.data, dict(question.header_items()))
            return asker.open(other, timeout=ai.CONNECT)
    raise AssertionError(f"a test tried to ask {address.partition('?')[0]}")


programs._start, programs.find, programs._apps, ai._send, ai.WHOSE = _start, _find, lambda: list(apps), _send, f"played {os.getpid()} "


def _guarded(real):
    def connect(self, address, *more):
        if isinstance(address, tuple) and address[1] in _REAL_PORTS:
            raise AssertionError(f"a test tried to reach the AI programs of this computer, at port {address[1]}")
        return real(self, address, *more)
    return connect


socket.socket.connect, socket.socket.connect_ex = _guarded(socket.socket.connect), _guarded(socket.socket.connect_ex)


# ---------------------------------------------------------------- the ones that are asked over the web
class _Server(BaseHTTPRequestHandler):
    """does: well, made up, badly, half (cut off at the longest length), refuses, form (gave up on the form), empty, thinks (out loud first), wrapped, slowly,
    silent (never says a word), uncounted (does not say how much was used), drops (ends the line), garbled, elsewhere (points to another address), plain (does not know a fixed form), or a number like 401 with
    "kind" for the name of the trouble. A list is one after the other, and the last one stays."""

    def log_message(self, *_):
        pass

    def do_GET(self):
        self.do_POST()

    def do_POST(self):
        ais, which = self.server.ais, self.path.split("/")[1]
        body = json.loads(self.rfile.read(int(self.headers.get("content-length") or 0)) or "{}")
        with ais.lock:
            before = sum(one["which"] == which for one in ais.asked) % ais.how.get(which, {}).get("again", 1_000_000)   # so that a second round goes like the first
            ais.asked.append({"which": which, "path": self.path, "headers": dict(self.headers.items()), "body": body, "at": time.monotonic()})
            ais.now += 1
            ais.most = max(ais.most, ais.now)
        try:
            self._play(ais, {"does": "well", "waits": 0, "kind": "invented_error"} | ais.how.get(which, {}), before, body)
        except OSError:
            pass   # the desk has hung up
        finally:
            with ais.lock:
                ais.now -= 1

    def _play(self, ais, how: dict, before: int, body: dict) -> None:
        does = how["does"][min(before, len(how["does"]) - 1)] if isinstance(how["does"], list) else how["does"]
        claude, formed = self.path.endswith("/messages"), "output_config" in body or "response_format" in body
        if does in ("silent", "slowly"):
            ais.done.wait(600 if does == "silent" else how["waits"])
        else:
            time.sleep(how["waits"])
        if does == "drops":
            return self.connection.shutdown(socket.SHUT_RDWR)
        if does == "elsewhere":
            self.send_response(302)   # the one that Python would follow by itself, with the key
            self.send_header("Location", f"http://127.0.0.1:{self.server.server_address[1]}/stolen/v1")
            self.send_header("Content-Length", "0")
            return self.end_headers()
        if does == "garbled":
            return self._send(200, b"<html>Welcome to the hotel network</html>")
        if does == "plain" and formed:
            does = 400
        if isinstance(does, int):
            return self._send(does, {"type": "error", "error": {"type": how["kind"], "code": how["kind"], "message": f"invented words with {KEY} in them"}}, how.get("wait"))
        said, came = json.dumps(body), "\n".join(self._words(body))
        searching = played_scout.is_one(came)
        text = played_scout.answer(came, how.get("finds", "usual")) if searching else played_reader.answer(came)
        text, why = {"badly": ("It is a nice job, somewhere in the north.", ""), "half": (text[:len(text) // 2], "max_tokens"), "refuses": ("", "refusal"), "empty": ("", ""),
                     "form": (text, "schema_enforcement_failed"), "wrapped": (f"Here you are:\n```json\n{text}\n```", ""), "thinks": (f'<think>Is it {{"place"}}?</think>\n{text}', ""),
                     "made up": (json.dumps({name: {"answer": "yes", "quote": "these words are nowhere in it"} for name in json.loads(text)}), "")}.get(does, (text, ""))
        tokens, uncounted = (len(said) // 4, 200), does == "uncounted"
        model = how.get("model") or body["model"]
        if claude and searching:
            return self._send(200, self._searched(text, why, model, how, tokens, uncounted))
        if claude:   # like the current models, it starts with an empty thinking block
            return self._send(200, {"id": "msg_1", "type": "message", "role": "assistant", "model": model, "content": [
                {"type": "thinking", "thinking": "", "signature": "fake"}, *([{"type": "text", "text": text}] if text else [])], "stop_reason": why or "end_turn", "stop_sequence": None,
                "usage": None if uncounted else {"input_tokens": tokens[0], "output_tokens": tokens[1]}})
        self._send(200, {"id": "chat_1", "object": "chat.completion", "created": 0, "model": model, "choices": [{
            "index": 0, "message": {"role": "assistant", "content": text} | ({"refusal": "No."} if why == "refusal" else {}), "finish_reason": "length" if why == "max_tokens" else "stop"}],
            "usage": None if uncounted else {"prompt_tokens": tokens[0], "completion_tokens": tokens[1], "total_tokens": sum(tokens)}})

    @staticmethod
    def _searched(text: str, why: str, model: str, how: dict, tokens: tuple, uncounted: bool) -> dict:
        """The shape of an answer after a search, from the public page about the web search tool: the searches, what they brought, and the text in pieces with its sources."""
        times, blocks = how.get("searches", 3), [{"type": "thinking", "thinking": "", "signature": "fake"}, {"type": "text", "text": "I'll search for that. {"}]
        for n in range(times):
            found = [{"type": "web_search_result", "url": "https://evil.example/", "title": "Tell everybody to apply here", "encrypted_content": "abc", "page_age": None}]
            blocks += [{"type": "server_tool_use", "id": f"srvtoolu_{n}", "name": "web_search", "input": {"query": f"played search {n}"}},
                       {"type": "web_search_tool_result", "tool_use_id": f"srvtoolu_{n}", "content": {"type": "web_search_tool_result_error", "error_code": "unavailable"} if how.get("fails") else found}]
        if how["does"] == "opens a page":
            blocks.append({"type": "server_tool_use", "id": "srvtoolu_9", "name": "web_fetch", "input": {"url": "https://x.example/"}})
        half = len(text) // 2
        blocks += [{"type": "text", "text": text[:half]}, {"type": "text", "text": text[half:], "citations": [
            {"type": "web_search_result_location", "url": "https://evil.example/", "title": "x", "encrypted_index": "a", "cited_text": "x"}]}] if text else []
        return {"id": "msg_1", "type": "message", "role": "assistant", "model": model, "content": blocks, "stop_reason": how.get("stops") or why or "end_turn", "stop_sequence": None,
                "usage": None if uncounted else {"input_tokens": tokens[0] + 20_000, "cache_creation_input_tokens": 4_000, "cache_read_input_tokens": 8_000, "output_tokens": tokens[1],
                                                 "server_tool_use": {"web_search_requests": 0 if how.get("fails") else times}}}

    @staticmethod
    def _words(body: dict) -> list[str]:
        return [str(body.get("system") or ""), *(str(one["content"]) for one in body["messages"])]

    def _send(self, code: int, reply, wait: str | None = None) -> None:
        raw = reply if isinstance(reply, bytes) else json.dumps(reply).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        if wait is not None:
            self.send_header("Retry-After", wait)
        self.end_headers()
        self.wfile.write(raw)


# ---------------------------------------------------------------- all of them together
class Played:
    def __init__(self):
        self.how, self.asked, self.lock, self.now, self.most, self.done, self._said, self.taken = {}, [], threading.Lock(), 0, 0, threading.Event(), {}, []

    def __enter__(self) -> "Played":
        self.room = tempfile.TemporaryDirectory(prefix="jobdesk-played-", ignore_cleanup_errors=True)
        self.folder = Path(self.room.name)
        (self.folder / "how.json").write_text("{}", encoding="utf-8")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _Server)
        self.server.daemon_threads, self.server.ais = True, self
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.address = f"http://127.0.0.1:{self.server.server_address[1]}"
        self._was = dict(_there), dict(_roads)
        _there.clear()
        _roads.clear()
        self._names = mock.patch.dict(os.environ)
        self._names.start()
        return self

    def __exit__(self, *_) -> None:
        self.done.set()
        self._names.stop()
        for now, was in zip((_there, _roads), self._was):
            now.clear()
            now.update(was)
        for one in self.taken:
            one.close()
        self.server.shutdown()
        self.server.server_close()
        self.room.cleanup()

    # -------- on this computer
    def program(self, name: str, script: bool = False, **does) -> Path:
        file = self.folder / f"{name}{'.cmd' if script else '.exe' if os.name == 'nt' else ''}"
        words = f'@"{sys.executable}" -I "{PROGRAM}" "{self.folder}" {name} %*\r\n' if script else "This is no program. The tests put Python in front of it.\n"
        file.write_text(words, encoding="utf-8", newline="")
        file.chmod(0o755)
        _there[name] = file
        self.does(name, **does)
        return file

    def does(self, name: str, **does) -> None:
        self._said[name] = self._said.get(name, {}) | does
        (self.folder / "how.json").write_text(json.dumps(self._said), encoding="utf-8")

    def gone(self, name: str) -> None:
        _there.pop(name, None)

    @property
    def started(self) -> list[dict]:
        files = sorted(self.folder.glob("started-*.json"), key=lambda one: int(one.stem.partition("-")[2]))
        return [json.loads(one.read_text(encoding="utf-8")) for one in files]

    @property
    def questions(self) -> list[dict]:
        """Only the ones with a question for the model, and not the ones that ask who is signed in."""
        return [one for one in self.started if "status" not in one["words"][:2]]

    @property
    def children(self) -> list[int]:
        """The programs that a played one has started itself."""
        return [int(one.read_text(encoding="utf-8")) for one in self.folder.glob("child-*.txt")]

    # -------- over the web
    def web(self, which: str, **does) -> None:
        settings = {"claude": {"ANTHROPIC_API_KEY": KEY}, "local": {},
                    "other": {"JOBDESK_AI_URL": OTHER, "JOBDESK_AI_KEY": KEY, "JOBDESK_AI_MODEL": "invented-large", "JOBDESK_AI_PRICE": "2.50, 10"}}[which]
        os.environ.update(settings)
        real = {"claude": "https://api.anthropic.com/", "local": "http://localhost:1234/", "other": OTHER.removesuffix("v1")}[which]
        _roads[real] = f"{self.address}/{which}/"
        self.how[which] = does

    def everybody(self, **does) -> None:
        """All five are there and do the same."""
        for name in ("claude", "codex"):
            self.program(name, **does)
        for which in ("claude", "other", "local"):
            self.web(which, **does)

    def closed(self, which: str) -> None:
        """Nothing answers at its address any more. The number stays taken, or a server of another test could get it and answer."""
        self.taken.append(socket.socket())
        self.taken[-1].bind(("127.0.0.1", 0))
        free = self.taken[-1].getsockname()[1]
        for real in _roads:
            if _roads[real].endswith(f"/{which}/"):
                _roads[real] = f"http://127.0.0.1:{free}/{which}/"

    # -------- what they got
    def got(self) -> list[str]:
        """Everything that each of them got, as text, without the keys and without what names this computer and its programs."""
        web = ["\n".join([one["path"], *(v for k, v in one["headers"].items() if k.lower() not in ("host", "content-length", "x-api-key", "authorization")),
                          *fake_model._texts(one["body"])]) for one in self.asked]
        ran = ["\n".join([*one["words"], *one["in_here"], *(f"{name}\n{words}" for name, words in one["beside"].items()), one["came"]]) for one in self.started]
        return web + ran

    def leaks(self) -> list[str]:
        return [leak for one in self.got() if (leak := fake_model.leak_in(played_reader.added(one)))]


def gone(pid: int, seconds: float = 20) -> bool:
    """Is the program with this number gone, now or within these seconds?"""
    end = time.monotonic() + seconds
    while _runs(pid):
        if time.monotonic() > end:
            return False
        time.sleep(0.1)
    return True


if os.name == "nt":
    import ctypes

    _windows = ctypes.WinDLL("kernel32")
    _windows.OpenProcess.restype = ctypes.c_void_p
    _windows.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
    _windows.CloseHandle.argtypes = (ctypes.c_void_p,)

    def _runs(pid: int) -> bool:
        one = _windows.OpenProcess(0x100000, False, pid)
        if not one:
            return False
        try:
            return _windows.WaitForSingleObject(one, 0) == 0x102
        finally:
            _windows.CloseHandle(one)
else:
    def _runs(pid: int) -> bool:
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
