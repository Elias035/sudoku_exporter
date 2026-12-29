"""Activities other than sudokus, each chosen by its own table in the config.

To add one: write a module with an `Activity` subclass (see layout.py) and a load
function, then register the function here under its config key. Placing activities
in the book is the same for all of them (see book.py).
"""

from __future__ import annotations

import random
from collections.abc import Callable
from pathlib import Path

from . import colouring
from .layout import Activity

# config key -> load(entries, rng, root, skip): the activities asked for by all [[key]] entries,
# without those whose id is in skip
LOADERS: dict[str, Callable[[list[dict], random.Random, Path, set[str]], list[Activity]]] = {
    "colouring_images": colouring.load,
}


def load_activities(entries: dict[str, list[dict]], seed: int | str, root: Path,
                    skip: set[str]) -> list[Activity]:
    """All activities in the config, in the order they are to be placed."""
    rng = random.Random(f"{seed}:activities")
    found = [a for key, items in entries.items() for a in LOADERS[key](items, rng, root, skip)]
    rng.shuffle(found)
    return found
