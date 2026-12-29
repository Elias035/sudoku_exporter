"""Build a booklet from a TOML config: select, grade, sort, lay out."""

from __future__ import annotations

import random
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass, field
from math import ceil
from pathlib import Path

from . import bank
from .activities import LOADERS
from .decoration import decorate
from .grader import LABEL, grade, technique_level
from .imposition import padded_count
from .layout import (
    Activity,
    ActivityPage,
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
    name: str  # may be blank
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
    activities: dict[str, list[dict]] = field(default_factory=dict)  # config key -> its entries
    decoration: bool = False


def load_config(path: Path) -> Config:
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    sections = []
    for s in raw.get("section", []):
        low, high = s["rating"]
        sections.append(
            Section(
                name=s.get("name", ""),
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
        activities={key: raw[key] for key in LOADERS if key in raw},
        decoration=raw.get("decoration", False),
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
        label = f"section {sec.name!r}" if sec.name.strip() else "unnamed section"
        raise RuntimeError(
            f"{label}: found only {len(picked)} of {sec.count} puzzles "
            f"(rating {sec.low}-{sec.high}); widen the range or relax the technique filter"
        )
    # easiest first: bank SE rating, then our hardest technique, then step score
    picked.sort(key=lambda p: (p.record.rating, p.level, p.score))
    return picked


def place_activities(puzzle_pages: list[PuzzlePage], activities: list[Activity],
                     seed: int | str) -> list[Page]:
    """Fill half-empty puzzle pages with activities, and spread the rest as pages of their own."""
    rest = list(activities)
    for page in puzzle_pages:
        if page.half_empty:
            page.filler = next((a for a in rest if a.fits_half), None)
            if page.filler:
                rest.remove(page.filler)
    # each goes after a random puzzle page; none gets a second one until all have one
    rng = random.Random(f"{seed}:places")
    after: list[list[Page]] = [[] for _ in puzzle_pages]
    while rest:
        for k in rng.sample(range(len(after)), min(len(rest), len(after))):
            after[k].append(ActivityPage(rest.pop(0)))
    return [p for page, extra in zip(puzzle_pages, after) for p in (page, *extra)]


def build_pages(cfg: Config, chosen: list[tuple[Section, list[Picked]]], marked: bool = False,
                activities: Sequence[Activity] = ()) -> tuple[list[Page], list[BookPuzzle]]:
    puzzles_by_section: list[tuple[Section, list[BookPuzzle]]] = []
    number = 0
    for sec, picks in chosen:
        items = []
        for p in picks:
            number += 1
            items.append(BookPuzzle(number, sec.name.strip(), p.record.puzzle, p.solution,
                                    p.record.rating, p.technique, p.record.hash))
        puzzles_by_section.append((sec, items))
    all_puzzles = [p for _, items in puzzles_by_section for p in items]

    # page 1 = title; page 2 = contents if intro_page, else the first puzzles
    first_page = 3 if cfg.intro_page else 2
    section_pages = [[PuzzlePage(sec.name.strip(), items[k:k + 2], cfg.options)
                      for k in range(0, len(items), 2)] for sec, items in puzzles_by_section]
    puzzle_pages = [p for group in section_pages for p in group]
    body = place_activities(puzzle_pages, activities, cfg.seed)
    contents: list[tuple[str, str, int]] = []
    for (sec, items), group in zip(puzzles_by_section, section_pages):
        start = first_page + body.index(group[0])
        name = sec.name.strip()
        entry = [name] if name else []
        entry.append(f"Puzzles {items[0].number}-{items[-1].number}")
        if cfg.options.show_rating:
            entry.append(f"SE {items[0].rating:.1f}-{items[-1].rating:.1f}")
        contents.append((entry[0], " · ".join(entry[1:]), start))
    if cfg.solutions:
        sol_start = first_page + len(body)
        contents.append(("Solutions", "", sol_start))
        per = SolutionsPage.PUZZLE_PAGES
        body += [SolutionsPage(puzzle_pages[k:k + per], "Solutions")
                 for k in range(0, len(puzzle_pages), per)]

    title = TitlePage(cfg.title, cfg.subtitle, [(s.name.strip(), s.count) for s, _ in chosen],
                      unmarked=not marked)
    pages: list[Page] = [title]
    if cfg.intro_page:
        pages.append(IntroPage(contents, cfg.options.show_rating))
    pages += body
    # the outside back cover is always blank; any spare pages go just before it
    target = padded_count(len(pages) + 1)
    pages += [BlankPage() for _ in range(target - len(pages))]
    if cfg.decoration:
        decorate(pages, cfg.seed)
    return pages, all_puzzles


def spare_pages(pages: list[Page]) -> int:
    """Blank pages before the back cover, left over from rounding to whole sheets."""
    n = 0
    for page in reversed(pages[:-1]):
        if not isinstance(page, BlankPage):
            break
        n += 1
    return n


def puzzles_to_fill(cfg: Config, spare: int) -> int:
    """Puzzles that fit in the spare pages once every half-empty page is filled."""
    puzzle_pages = sum(ceil(s.count / 2) for s in cfg.sections)
    per = SolutionsPage.PUZZLE_PAGES

    def added_pages(n: int) -> int:
        extra_solutions = ceil((puzzle_pages + n) / per) - ceil(puzzle_pages / per)
        return n + (extra_solutions if cfg.solutions else 0)

    n = 0
    while added_pages(n + 1) <= spare:
        n += 1
    return 2 * n
