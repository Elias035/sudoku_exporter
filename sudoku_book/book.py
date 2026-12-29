"""Build a booklet from a TOML config: select, grade, sort, lay out."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from math import ceil
from pathlib import Path

from . import bank
from .grader import LABEL, grade, technique_level
from .imposition import padded_count
from .layout import (
    BlankPage,
    BookPuzzle,
    IntroPage,
    Options,
    Page,
    PuzzlePage,
    SolutionsPage,
    TitlePage,
)
from .solver import to_string, unique_solution

MAX_SHEETS = 12  # a typical long-reach stapler handles about this many


@dataclass
class Section:
    name: str
    low: float
    high: float
    count: int
    min_level: int | None = None
    max_level: int | None = None


@dataclass
class Config:
    title: str
    subtitle: str
    output: str
    seed: int | str
    exclude_used: bool
    intro_page: bool
    solutions: bool
    options: Options
    sections: list[Section]


def load_config(path: Path) -> Config:
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    sections = []
    for s in raw.get("section", []):
        low, high = s["rating"]
        sections.append(
            Section(
                name=s["name"],
                low=float(low),
                high=float(high),
                count=int(s["count"]),
                min_level=technique_level(s["min_technique"]) if "min_technique" in s else None,
                max_level=technique_level(s["max_technique"]) if "max_technique" in s else None,
            )
        )
    if not sections:
        raise ValueError(f"{path}: no [[section]] entries")
    return Config(
        title=raw.get("title", "Sudoku"),
        subtitle=raw.get("subtitle", ""),
        output=raw.get("output", path.stem),
        seed=raw.get("seed", 1),
        exclude_used=raw.get("exclude_used", True),
        intro_page=raw.get("intro_page", True),
        solutions=raw.get("solutions", False),
        options=Options(
            show_rating=raw.get("show_rating", True),
            show_technique=raw.get("show_technique", False),
            stagger=raw.get("stagger", False),
        ),
        sections=sections,
    )


@dataclass
class Picked:
    record: bank.Record
    solution: str
    level: int
    score: float
    technique: str


def select_section(cfg: Config, sec: Section, data_dir: Path, skip: set[str],
                   max_scan: int = 200_000) -> list[Picked]:
    picked: list[Picked] = []
    scanned = 0
    for rec in bank.candidates(data_dir, sec.low, sec.high, f"{cfg.seed}:{sec.name}"):
        if rec.hash in skip:
            continue
        scanned += 1
        if scanned > max_scan:
            break
        g = grade(rec.puzzle)
        if sec.max_level is not None and g.level > sec.max_level:
            continue
        if sec.min_level is not None and g.level < sec.min_level:
            continue
        sol = unique_solution(rec.puzzle)
        if sol is None:
            continue
        skip.add(rec.hash)
        picked.append(Picked(rec, to_string(sol), g.level, g.score, LABEL[g.hardest]))
        if len(picked) == sec.count:
            break
    if len(picked) < sec.count:
        raise RuntimeError(
            f"section {sec.name!r}: found only {len(picked)} of {sec.count} puzzles "
            f"(rating {sec.low}-{sec.high}); widen the range or relax the technique filter"
        )
    # easiest first: bank SE rating, then our hardest technique, then step score
    picked.sort(key=lambda p: (p.record.rating, p.level, p.score))
    return picked


def build_pages(cfg: Config, chosen: list[tuple[Section, list[Picked]]],
                marked: bool = False) -> tuple[list[Page], list[BookPuzzle]]:
    puzzles_by_section: list[tuple[Section, list[BookPuzzle]]] = []
    number = 0
    for sec, picks in chosen:
        items = []
        for p in picks:
            number += 1
            items.append(BookPuzzle(number, sec.name, p.record.puzzle, p.solution,
                                    p.record.rating, p.technique, p.record.hash))
        puzzles_by_section.append((sec, items))
    all_puzzles = [p for _, items in puzzles_by_section for p in items]

    # page 1 = title; page 2 = contents if intro_page, else the first puzzles
    first_page = 3 if cfg.intro_page else 2
    body: list[Page] = []
    contents: list[tuple[str, str, int]] = []
    for sec, items in puzzles_by_section:
        start = first_page + len(body)
        detail = f"Puzzles {items[0].number}-{items[-1].number}"
        if cfg.options.show_rating:
            detail += f" · SE {items[0].rating:.1f}-{items[-1].rating:.1f}"
        contents.append((sec.name, detail, start))
        for k in range(0, len(items), 2):
            body.append(PuzzlePage(sec.name, items[k:k + 2], cfg.options))
    if cfg.solutions:
        sol_start = first_page + len(body)
        contents.append(("Solutions", "", sol_start))
        per = SolutionsPage.PUZZLE_PAGES
        body += [SolutionsPage(body[k:k + per], "Solutions") for k in range(0, len(body), per)]

    title = TitlePage(cfg.title, cfg.subtitle, [(s.name, s.count) for s, _ in chosen], unmarked=not marked)
    pages: list[Page] = [title]
    if cfg.intro_page:
        pages.append(IntroPage(contents, cfg.options.show_rating))
    pages += body
    # the outside back cover is always blank; any spare pages go just before it
    target = padded_count(len(pages) + 1)
    pages += [BlankPage() for _ in range(target - len(pages))]
    return pages, all_puzzles


def spare_pages(pages: list[Page]) -> int:
    """Blank pages before the back cover, left over from rounding to whole sheets."""
    n = 0
    for page in reversed(pages[:-1]):
        if not isinstance(page, BlankPage):
            break
        n += 1
    return n


def puzzles_to_fill(cfg: Config, spare: int) -> tuple[int, int]:
    """(puzzles that still fit without another sheet, pages blank even then).

    Assumes sections with an odd count, whose last page is half empty, are filled first.
    """
    puzzle_pages = sum(ceil(s.count / 2) for s in cfg.sections)
    odd = sum(s.count % 2 for s in cfg.sections)

    def added_pages(n: int) -> int:
        pages = max(0, n - odd + 1) // 2
        if cfg.solutions:
            per = SolutionsPage.PUZZLE_PAGES
            pages += ceil((puzzle_pages + pages) / per) - ceil(puzzle_pages / per)
        return pages

    n = 0
    while added_pages(n + 1) <= spare:
        n += 1
    return n, spare - added_pages(n)
