"""The free keys that three of the job sites want. Each person gets their own from the site and puts it into the file .env in the desk's folder.

    there("adzuna")      is everything there that this site wants? That is all that anybody else gets to know
    missing("adzuna")    the names of what is not there yet, and begun("adzuna") says if anything is
    of("adzuna")         the keys themselves. Only sites.py asks for them, in the moment it asks the site

The file is read again every time, so a key that is put there or changed while the desk runs counts at once. What is in the file wins over the
environment, because the page tells people to put it there. Nothing in here is ever shown, printed or written down. The page and the errors only
name the settings, and a site that sends a key back is not believed, see repeats()."""
import base64
import html
import re
from urllib.parse import quote

import desk

NEEDED = {"adzuna": ("ADZUNA_APP_ID", "ADZUNA_APP_KEY"), "usajobs": ("USAJOBS_KEY", "USAJOBS_EMAIL"), "reed": ("REED_KEY",)}
# Adzuna writes the application id into every link it sends, for all to see. Without the key nobody can do anything with it.
OPEN = ("ADZUNA_APP_ID",)
_CAN_BE_ONE = re.compile(r"[!-~]{1,300}")            # letters, digits and signs, with no space between them. Everything else breaks a question
_MAIL = re.compile(r"[^@\s]+@[^@\s]+")


def _written() -> dict:
    saved = desk.settings()
    return {name: value for name in desk.SITE_KEYS if (value := (saved.get(name) or desk.GIVEN.get(name) or "").strip())}


def _there() -> dict:
    return {name: value for name, value in _written().items() if _CAN_BE_ONE.fullmatch(value) and (name != "USAJOBS_EMAIL" or _MAIL.fullmatch(value))}


def missing(site: str) -> list[str]:
    """What this site still wants, by the names in .env. Empty for a site that wants no key."""
    names = NEEDED.get(site, ())
    now = _there() if names else {}
    return [name for name in names if name not in now]


def begun(site: str) -> bool:
    """Has somebody put anything there for this site, also when it is not everything or can't be a key?"""
    return bool(set(NEEDED.get(site, ())) & set(_written()))


def misnamed() -> bool:
    """Windows can hide that a file is called .env.txt, and then nothing in it counts."""
    return desk.SETTINGS.with_name(".env.txt").exists()


def there(site: str) -> bool:
    return not missing(site)


def in_the_file(site: str) -> bool:
    """Is everything this site wants in .env itself? A key that was only typed into one window is not known to a program that is started somewhere else."""
    saved = desk.settings()
    return all(_CAN_BE_ONE.fullmatch((saved.get(name) or "").strip()) for name in NEEDED.get(site, ()))


def of(site: str) -> dict:
    now = _there()
    return {name: now[name] for name in NEEDED[site] if name in now}


def as_a_name(key: str) -> str:
    """The way a key goes out when a site wants it as the name of a user with no password."""
    return base64.b64encode(f"{key}:".encode()).decode()


def repeats(said, mine: dict) -> bool:
    """Is one of these keys somewhere in what a site has sent, also the way an address or a page writes it, or the way it goes out to Reed?"""
    if isinstance(said, dict):
        return any(repeats(one, mine) for one in said.values())
    if isinstance(said, (list, tuple)):
        return any(repeats(one, mine) for one in said)
    if not isinstance(said, str):
        return False
    words = said.casefold()
    return any(way.casefold() in words for name, key in mine.items() if name not in OPEN for way in (key, quote(key, safe=""), html.escape(key), as_a_name(key)))
