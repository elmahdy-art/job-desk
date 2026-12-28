"""Names that mean the same work. A Staff Nurse may be called Registered Nurse in the next posting, and somebody who only typed the first name would
never see it.

    names(["Staff Nurse"])                          the names that are close to these titles
    called(["Staff Nurse"], "Registered Nurse")     the one a posting goes by, or nothing

The list is close.json, and anybody can change it there. It only holds names for the same work with the same licence. A job with a close name is kept
apart and says by which name it is close. It is never on Today, unless the person adds that name to their titles."""
import functools
import json
from pathlib import Path

from . import shape

GROUPS = [group for field in json.loads(Path(__file__).with_name("close.json").read_text(encoding="utf-8")).values() if isinstance(field, list) for group in field]


def names(titles) -> list[str]:
    """Every name that is close to one of these titles, each once. One with every word of a title in it fits already, so it is no close name."""
    return list(_names(tuple(titles)))


@functools.lru_cache(64)
def _names(titles: tuple) -> tuple:
    mine, found = [need for need in map(shape.needed, titles) if need], {}
    for need in mine:
        for group in GROUPS:
            if need in map(shape.needed, group):
                for name in group:
                    if not any(own <= shape.needed(name) for own in mine):
                        found.setdefault(shape.needed(name), name)
    return tuple(found.values())


def called(titles, title: str) -> str:
    """The first close name that stands in the title of a posting, word for word. For a title of the person's own the order makes no difference, but
    here an Assistant Head Teacher would become a Teacher Assistant, and a Registered Mental Health Nurse, who needs another licence, a Registered
    Nurse."""
    return next((name for name in _names(tuple(titles)) if shape.has_words(title, name, side_by_side=True)), "")
