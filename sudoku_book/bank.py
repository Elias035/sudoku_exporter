"""Access to the Sudoku Exchange puzzle bank.

https://github.com/grantm/sudoku-exchange-puzzle-bank (public domain).
Each file holds fixed 100-byte records: ``<hash12> <81 digits> <rating>\\n``.
Files are sorted by hash, so any contiguous run of records is a random sample.
"""

from __future__ import annotations

import random
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

BASE_URL = "https://github.com/grantm/sudoku-exchange-puzzle-bank/raw/master/{}.txt"
RECORD = 100

# file name -> SE rating range [low, high) it covers
FILES: dict[str, tuple[float, float]] = {
    "easy": (0.0, 1.5),
    "medium": (1.5, 2.5),
    "hard": (2.5, 5.0),
    "diabolical": (5.0, 99.0),
}


@dataclass(frozen=True)
class Record:
    hash: str
    puzzle: str
    rating: float
    source: str


def download(data_dir: Path, names=None, force: bool = False) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    for name in names or FILES:
        target = data_dir / f"{name}.txt"
        if target.exists() and not force:
            print(f"  {target} already present ({target.stat().st_size // RECORD:,} puzzles)")
            continue
        url = BASE_URL.format(name)
        print(f"  downloading {url} ...", flush=True)
        tmp = target.with_suffix(".part")
        with urllib.request.urlopen(url) as resp, open(tmp, "wb") as out:
            while chunk := resp.read(1 << 20):
                out.write(chunk)
        tmp.replace(target)
        print(f"  saved {target} ({target.stat().st_size // RECORD:,} puzzles)")


def bank_path(data_dir: Path, name: str) -> Path:
    path = data_dir / f"{name}.txt"
    if not path.exists():
        raise FileNotFoundError(f"{path} is missing; run: python -m sudoku_book download")
    return path


def record_count(data_dir: Path, name: str) -> int:
    return bank_path(data_dir, name).stat().st_size // RECORD


def _parse(line: bytes, source: str) -> Record:
    h, puzzle, rating = line.split()
    return Record(h.decode(), puzzle.decode(), float(rating), source)


def iter_records(data_dir: Path, name: str, start: int = 0, chunk: int = 2000) -> Iterator[Record]:
    """Yield every record of a file once, beginning at record `start` and wrapping around."""
    path = bank_path(data_dir, name)
    total = path.stat().st_size // RECORD
    start %= max(total, 1)
    with open(path, "rb") as f:
        for lo, hi in ((start, total), (0, start)):
            pos = lo
            f.seek(pos * RECORD)
            while pos < hi:
                n = min(chunk, hi - pos)
                data = f.read(n * RECORD)
                for k in range(n):
                    yield _parse(data[k * RECORD:(k + 1) * RECORD], name)
                pos += n


def files_for_range(low: float, high: float) -> list[str]:
    """Bank files that may contain ratings in the inclusive range [low, high]."""
    return [n for n, (a, b) in FILES.items() if low < b and high >= a]


def candidates(data_dir: Path, low: float, high: float, seed: str) -> Iterator[Record]:
    """Yield records with low <= rating <= high in a seeded random order.

    Each file is read from a seeded random start; when the range spans several
    files their records are interleaved.
    """
    rng = random.Random(seed)
    names = files_for_range(low, high)
    iters = [iter_records(data_dir, n, rng.randrange(record_count(data_dir, n))) for n in names]
    while iters:
        for it in list(iters):
            for rec in it:
                if low - 1e-9 <= rec.rating <= high + 1e-9:
                    yield rec
                    break
            else:
                iters.remove(it)


# ---- register of used puzzles and activities ------------------------------

def load_used(path: Path) -> set[str]:
    if not path.exists():
        return set()
    used = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            used.add(line.split()[0])
    return used


def append_used(path: Path, lines: list[str], note: str) -> None:
    new = not path.exists()
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        if new:
            f.write("# Puzzles and images already printed; `build` skips these when exclude_used = true.\n")
        f.write(f"# {note}\n")
        for line in lines:
            f.write(line + "\n")
