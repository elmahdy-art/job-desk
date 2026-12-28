"""Drives a real Chrome or Edge for the tests, with nothing installed. It speaks the browser's own debugging language over
a small websocket, and uses the page the way a person does: a mouse that goes down and up, and keys one by one."""
import base64
import json
import os
import shutil
import socket
import struct
import subprocess
import tempfile
import time
from pathlib import Path

KEYS = {"Enter": (13, "\r"), "Tab": (9, ""), "Backspace": (8, ""), "Delete": (46, ""), "Space": (32, " "),
        "ArrowLeft": (37, ""), "ArrowRight": (39, ""), "ArrowDown": (40, ""), "End": (35, "")}


def find() -> str | None:
    """The browser on this computer, or None. The setting CHROME can name another one."""
    places = [os.getenv("CHROME"), *map(shutil.which, ("google-chrome", "google-chrome-stable", "chromium", "chrome", "msedge")),
              "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
              "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"]
    for root in filter(None, map(os.getenv, ("ProgramFiles", "ProgramFiles(x86)", "LocalAppData"))):
        places += [Path(root, "Google/Chrome/Application/chrome.exe"), Path(root, "Microsoft/Edge/Application/msedge.exe")]
    return next((str(p) for p in places if p and Path(p).exists()), None)


class Wire:
    """One conversation with the browser. What it says without being asked is kept in `heard`."""

    def __init__(self, address: str):
        host, _, path = address.removeprefix("ws://").partition("/")
        self.sock = socket.create_connection(host.split(":"), timeout=60)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f"GET /{path} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                           f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        self.inbox, self.count, self.heard = self.sock.makefile("rb"), 0, []
        if b" 101 " not in self.inbox.readline():
            raise ConnectionError("the browser did not answer")
        while self.inbox.readline().strip():
            pass

    def _send(self, method: str, params: dict) -> int:
        self.count += 1
        words, mask = json.dumps({"id": self.count, "method": method, "params": params}).encode(), os.urandom(4)
        size = len(words)
        head = struct.pack(">BB", 0x81, 0x80 | size) if size < 126 else (
            struct.pack(">BBH", 0x81, 0xFE, size) if size < 65536 else struct.pack(">BBQ", 0x81, 0xFF, size))
        self.sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(words)))
        return self.count

    def _next(self) -> dict:
        words = b""
        while True:
            first, size = self.inbox.read(2)
            size &= 127
            if size > 125:
                size = int.from_bytes(self.inbox.read(2 if size == 126 else 8))
            words += self.inbox.read(size)
            if first & 0x80:
                return json.loads(words)

    def ask(self, method: str, **params) -> dict:
        mine = self._send(method, params)
        while True:
            got = self._next()
            if got.get("method") == "Page.javascriptDialogOpening":   # nothing goes on until somebody answers it
                self._send("Page.handleJavaScriptDialog", {"accept": True})
            if got.get("id") == mine:
                if "error" in got:
                    raise RuntimeError(f"{method}: {got['error']['message']}")
                return got["result"]
            if "method" in got:
                self.heard.append(got)

    def close(self) -> None:
        self.inbox.close()
        self.sock.close()


class Tab:
    """One page, as a person sees and uses it."""

    def __init__(self, wire: Wire, width: int, height: int):
        self.wire, self.ask = wire, wire.ask
        for part in ("Page", "Runtime", "Log", "Network"):
            self.ask(f"{part}.enable")
        self.size(width, height)
        self.look("light")

    def size(self, width: int, height: int = 900) -> None:
        self.ask("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=1, mobile=width < 700)

    def look(self, scheme: str) -> None:
        self.ask("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": scheme}])

    def go(self, address: str) -> None:
        self.ask("Page.navigate", url=address)
        self.until("document.readyState === 'complete'")

    def js(self, words: str):
        got = self.ask("Runtime.evaluate", expression=words, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in got:
            raise AssertionError(f"{words}\n{got['exceptionDetails'].get('exception', {}).get('description', '')[:300]}")
        return got["result"].get("value")

    def until(self, words: str, seconds: float = 15) -> None:
        """Waits for something to become true, which is quicker and surer than waiting a fixed time."""
        end = time.monotonic() + seconds
        while not self.js(words):
            if time.monotonic() > end:
                raise AssertionError(f"still not true after {seconds} seconds: {words}")
            time.sleep(0.02)

    def text(self, what: str) -> str:
        return self.js(f"document.querySelector({json.dumps(what)})?.innerText ?? ''")

    def value(self, what: str):
        return self.js(f"document.querySelector({json.dumps(what)}).value")

    def box(self, what: str) -> dict:
        """Where something is on the screen."""
        return self.js(f"document.querySelector({json.dumps(what)}).getBoundingClientRect().toJSON()")

    def checked(self, name: str, value: str) -> bool:
        return self.js(f"document.querySelector(`[name='{name}'][value='{value}']`).checked")

    def sideways(self) -> int:
        """How far the page can be pushed to the side. It should be nowhere."""
        return self.js("(e => e.scrollWidth - e.clientWidth)(document.documentElement)")

    def focus(self) -> str:
        """What the keyboard would act on now."""
        return self.js("(e => e.id || e.name && `${e.name}=${e.value}` || e.textContent.trim())(document.activeElement)")

    def _mouse(self, kind: str, x: float, y: float, held: bool) -> None:
        self.ask("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="none" if kind == "mouseMoved" else "left",
                 buttons=int(held), clickCount=1)

    def click(self, what: str, hold: float = 0, times: int = 1) -> None:
        """A real mouse, with some time between down and up when `hold` says so. It aims once, like a hand does, also for a
        double click."""
        self.js(f"document.querySelector({json.dumps(what)}).scrollIntoView({{block: 'center', behavior: 'instant'}})")
        at = self.box(what)
        x, y = at["left"] + at["width"] / 2, at["top"] + at["height"] / 2
        self._mouse("mouseMoved", x, y, False)
        for _ in range(times):
            self._mouse("mousePressed", x, y, True)
            time.sleep(hold)
            self._mouse("mouseReleased", x, y, False)
            time.sleep(0.12 if times > 1 else 0)

    def key(self, name: str, times: int = 1, shift: bool = False, ctrl: bool = False) -> None:
        code, text = KEYS.get(name) or (ord(name.upper()), "" if ctrl else name)
        for _ in range(times):
            say = {"key": " " if name == "Space" else name, "code": name, "windowsVirtualKeyCode": code,
                   "modifiers": 8 * shift + 2 * ctrl}
            self.ask("Input.dispatchKeyEvent", type="keyDown" if text else "rawKeyDown", text=text, **say)
            self.ask("Input.dispatchKeyEvent", type="keyUp", **say)

    def type(self, words: str) -> None:
        for letter in words:
            if letter.isascii():
                self.ask("Input.dispatchKeyEvent", type="keyDown", key=letter, text=letter)
                self.ask("Input.dispatchKeyEvent", type="keyUp", key=letter)
            else:
                self.ask("Input.insertText", text=letter)

    def write(self, what: str, words: str) -> None:
        """Clicks a field, takes out what was there and types."""
        self.click(what)
        self.js(f"document.querySelector({json.dumps(what)}).select()")
        self.type(words) if words else self.key("Delete")

    def choose(self, what: str, value: str) -> None:
        """An answer from a list, the way the browser reports it."""
        self.js(f"""(e => {{ e.focus(); e.value = {json.dumps(value)}; for (const kind of ['input', 'change'])
            e.dispatchEvent(new Event(kind, {{bubbles: true}})); }})(document.querySelector({json.dumps(what)}))""")

    def picture(self, path: Path) -> None:
        Path(path).write_bytes(base64.b64decode(self.ask("Page.captureScreenshot", format="png")["data"]))

    def heard(self, method: str) -> list[dict]:
        self.js("0")   # so that everything said before now has arrived
        return [one["params"] for one in self.wire.heard if one["method"] == method]


class Browser:
    """A browser nobody sees, with a history and settings that are thrown away."""

    def __init__(self, seconds: float = 60):
        self.home = tempfile.mkdtemp(prefix="jobdesk-chrome-")
        self.run = subprocess.Popen(
            [find(), "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={self.home}", "--no-first-run",
             "--no-default-browser-check", "--disable-gpu", "--disable-sync", "--disable-background-networking",
             "--disable-component-update", "--disable-popup-blocking", "--host-resolver-rules=MAP *.test 127.0.0.1, "
             "MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost",   # it can't go online either
             "about:blank"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.wire, self.tabs = None, []
        told, end = Path(self.home, "DevToolsActivePort"), time.monotonic() + seconds
        try:
            while not (words := self._read(told)).count("\n"):
                if time.monotonic() > end or self.run.poll() is not None:
                    raise RuntimeError("the browser did not start")
                time.sleep(0.03)
            self.port, path = words.split("\n")[:2]
            self.wire = Wire(f"ws://127.0.0.1:{self.port}{path}")
        except BaseException:
            self.close()   # one that is late would stay open for ever
            raise

    @staticmethod
    def _read(file: Path) -> str:
        """Nothing as long as the file is not there, or the browser is still writing it."""
        try:
            return file.read_text()
        except OSError:
            return ""

    def tab(self, width: int = 1280, height: int = 900) -> Tab:
        """A new tab that shares nothing with the others."""
        room = self.wire.ask("Target.createBrowserContext")["browserContextId"]
        one = self.wire.ask("Target.createTarget", url="about:blank", browserContextId=room)["targetId"]
        self.tabs.append(Wire(f"ws://127.0.0.1:{self.port}/devtools/page/{one}"))
        return Tab(self.tabs[-1], width, height)

    def close(self) -> None:
        for wire in self.tabs:
            wire.close()
        try:
            if self.wire:
                self.wire.ask("Browser.close")
                self.run.wait(10)
                self.wire.close()
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
        if self.run.poll() is None:
            self.run.kill()
            self.run.wait(60)   # on a busy computer it takes its time, and that says nothing about the desk
        for _ in range(600):   # on Windows its helpers hold on to a few files for a moment longer, and on a busy computer for longer than that
            shutil.rmtree(self.home, ignore_errors=True)
            if not Path(self.home).exists():
                break
            time.sleep(0.1)
