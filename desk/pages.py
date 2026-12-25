"""Plain text pages that a person can read, fix or delete, and how the desk writes one without losing what somebody else wrote there.

    read(file)                       its lines, or None when there is no page
    write(file, lines)               the whole page or nothing
    write_again(file, lines, when)   the desk's own lines, and only as long as nobody changed them
    Changes().make(file, lines, "said")   a change that can be taken back

A page that is not there is no error. A page the desk can't read is said, and left alone."""
import datetime
import hashlib
import re
from pathlib import Path

from . import boards, day, profile

LONGEST = 2000   # letters of one line. A person may write long ones
_SIGNED = re.compile(r"Job desk wrote the lines above on .*\(mark ([0-9a-f]{12})\)\. .*")


def read(file: Path) -> list[str] | None:
    """The lines of a page, still with everything in them."""
    saved = profile.read(file)
    try:
        return None if saved is None else saved.decode("utf-8-sig").splitlines()
    except UnicodeDecodeError:
        raise profile.BadAnswer(f"I can't read {file.name} because it is not saved as plain UTF-8 text.") from None


def _bytes(lines: list[str], before: bytes | None = None) -> bytes:
    """The file. It keeps the way its lines end."""
    end = "\r\n" if before and b"\r\n" in before else "\n"
    return "".join(line + end for line in lines).encode("utf-8", "replace")


def write(file: Path, lines: list[str]) -> bytes:
    words = _bytes(lines, profile.read(file))
    profile.put(words, file)
    return words


# ---------------------------------------------------------------- words from somewhere else
# Some programs show a page like this one with pictures and links. The words of a posting must stay words there too.
def kept(words: str) -> str:
    return boards.line(words, LONGEST).replace("<", "\\<").replace("](", "]\\(")


def shown(words: str) -> str:
    """The words as they were before kept()."""
    return boards.line(words, LONGEST).replace("\\<", "<").replace("]\\(", "](")


def heading(line: str) -> str:
    """The words of a heading. Only the first signs go, because an employer can be called #1 Cars."""
    return shown(re.sub(r"^#+\s*", "", line))


# ---------------------------------------------------------------- pages the desk writes again and again
def _mark(lines: list[str]) -> str:
    return hashlib.sha256("\n".join(line.rstrip() for line in lines).strip().encode("utf-8", "replace")).hexdigest()[:12]


def _parts(lines: list[str]) -> tuple[list, str, list]:
    """The desk's own lines, the mark under them, and what a person wrote below that."""
    for n, line in enumerate(lines):
        if signed := _SIGNED.fullmatch(line.strip()):
            return lines[:n], signed[1], lines[n + 1:]
    return lines, "", []


def is_the_desks(lines: list[str]) -> bool:
    """Did nobody change the desk's own lines? What is written below them does not count."""
    above, signed, _ = _parts(lines)
    return bool(signed) and signed == _mark(above)


def own_and_yours(lines: list[str]) -> tuple[list, list]:
    """The words of such a page, without the line about the mark: the desk's own ones, and the ones below."""
    above, _, below = _parts(lines)
    return [line for line in above if line.strip()], [line for line in below if line.strip()]


def write_again(file: Path, lines: list[str], when: datetime.datetime) -> bool:
    """Writes the desk's own lines, and keeps what a person wrote below them. False when somebody changed the desk's lines. Then
    the page is theirs, and it stays as it is."""
    there, below = read(file), []
    if there is not None:
        if not is_the_desks(there):
            return False
        above, _, below = _parts(there)
        if _mark(above) == _mark(lines):
            return True
    write(file, [*lines, "", f"Job desk wrote the lines above on {day.at(when.isoformat())} and writes them again as long as nobody changes "
                             f"them (mark {_mark(lines)}). What you write below this line stays.", *below])
    return True


# ---------------------------------------------------------------- taking a change back
class Changes:
    """What each press made of a page. The last one can be taken back as long as nobody changed that page after it."""

    def __init__(self):
        self.past = []   # the file, what the press made of it, what was there before, and the change in words

    def make(self, file: Path, lines: list[str], said: str) -> str:
        before = profile.read(file)
        self.past.append((file, write(file, lines), before, said))
        return said

    def last(self) -> str:
        """The last change in words, when it can still be taken back."""
        try:
            return self.past[-1][3] if self.past and profile.read(self.past[-1][0]) == self.past[-1][1] else ""
        except profile.BadAnswer:
            return ""

    def undo(self) -> str:
        """Takes it back and says what it was. Empty when there is nothing to take back any more."""
        if not self.last():
            return ""
        file, _, before, said = self.past[-1]
        if before is None:   # the press started this page
            file.unlink()
        else:
            profile.put(before, file)
        self.past.pop()
        return said
