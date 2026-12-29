"""Command line interface: python -m sudoku_book <command>."""

from __future__ import annotations

import argparse
import collections
import datetime
import sys
from pathlib import Path

from . import bank
from .activities import load_activities
from .book import (MAX_SHEETS, build_pages, load_config, puzzles_to_fill,
                   select_section, spare_pages)
from .grader import LABEL, TECHNIQUES, grade
from .layout import PuzzlePage, render_booklet, render_reading
from .solver import unique_solution

ROOT = Path.cwd()


def cmd_download(args) -> int:
    bank.download(args.data, args.files or None, force=args.force)
    return 0


def cmd_stats(args) -> int:
    for name in args.files or bank.FILES:
        hist: collections.Counter[float] = collections.Counter()
        total = 0
        for rec in bank.iter_records(args.data, name):
            hist[rec.rating] += 1
            total += 1
        print(f"\n{name}.txt: {total:,} puzzles")
        width = max(hist.values())
        for rating in sorted(hist):
            n = hist[rating]
            bar = "#" * max(1, round(40 * n / width))
            print(f"  SE {rating:4.1f} {n:9,}  {bar}")
        if args.sample:
            techs: collections.Counter[str] = collections.Counter()
            for k, rec in enumerate(bank.iter_records(args.data, name)):
                if k >= args.sample:
                    break
                techs[grade(rec.puzzle).hardest] += 1
            print(f"  hardest technique in the first {args.sample} puzzles:")
            order = [t for t, _, _ in TECHNIQUES] + ["beyond"]
            for t in order:
                if techs[t]:
                    print(f"    {LABEL[t]:<26} {techs[t]:6}")
    return 0


def cmd_grade(args) -> int:
    g = grade(args.puzzle)
    sol = unique_solution(args.puzzle)
    print(f"unique solution: {'yes' if sol else 'no'}")
    print(f"hardest technique: {g.label} (~SE {g.rating:.1f})")
    print(f"solved by the ladder: {'yes' if g.solved else 'no'}, steps: {g.steps}, score: {g.score:.1f}")
    for t, n in g.counts.items():
        print(f"  {LABEL[t]:<26} {n}")
    return 0


def cmd_build(args) -> int:
    cfg = load_config(args.config)
    used_path = args.used
    skip = bank.load_used(used_path) if cfg.exclude_used else set()
    if skip:
        print(f"skipping {len(skip):,} puzzles and images already listed in {used_path.name}")
    activities = load_activities(cfg.activities, cfg.seed, ROOT, skip)

    chosen = []
    for sec in cfg.sections:
        what = f"x {sec.name}" if sec.name.strip() else "puzzles"
        print(f"selecting {sec.count} {what} (SE {sec.low}-{sec.high}) ...", flush=True)
        chosen.append((sec, select_section(cfg, sec, args.data, skip)))

    pages, puzzles = build_pages(cfg, chosen, marked=args.mark_used, activities=activities)
    args.out.mkdir(parents=True, exist_ok=True)
    render_booklet(pages, args.out / f"print_{cfg.output}.pdf", cfg.title, guides=not args.no_fold_marks)
    render_reading(pages, args.out / f"preview_{cfg.output}.pdf", cfg.title)

    sheets = len(pages) // 4
    extras = f" + {len(activities)} other activit{'y' if len(activities) == 1 else 'ies'}" if activities else ""
    print(f"\n{len(puzzles)} puzzles{extras}, {len(pages)} A5 pages = {sheets} A4 sheets, printed double-sided")
    odd = any(isinstance(p, PuzzlePage) and p.half_empty for p in pages)
    extra = puzzles_to_fill(cfg, spare_pages(pages))
    if odd or extra:
        print("  hint: blank space left")
    if odd:
        print("    add 1 to each section that ends half empty")
    if extra:
        print(f"    {'and ' if odd else ''}add {extra} puzzles")
    if sheets > MAX_SHEETS:
        print(f"  warning: {sheets} sheets may be too thick to fold and staple neatly; "
              f"consider splitting into volumes of max {MAX_SHEETS} sheets")

    if args.mark_used:
        tracked = [a.used_line for a in activities if a.used_line]
        note = f"{cfg.title} {cfg.subtitle} ({args.config.name}, {datetime.date.today()})".replace("  ", " ")
        bank.append_used(used_path, [p.hash for p in puzzles] + tracked, note)
        images = f" and {len(tracked)} images" if tracked else ""
        print(f"\n{len(puzzles)} puzzles{images} marked as used in {used_path.name}")
    else:
        print("\npuzzles not marked as used (run again with --mark-used once you print it, "
              "so later books skip them)")

    print("\nprint double-sided, flip on short edge")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m sudoku_book",
                                description="Make printable A5 sudoku booklets from the Sudoku Exchange puzzle bank.")
    p.add_argument("--data", type=Path, default=ROOT / "data", help="bank folder (default: ./data)")
    sub = p.add_subparsers(dest="command", required=True)

    d = sub.add_parser("download", help="download the puzzle bank files")
    d.add_argument("files", nargs="*", help=f"files to fetch: {', '.join(bank.FILES)} (default: all)")
    d.add_argument("--force", action="store_true", help="download again even if present")
    d.set_defaults(func=cmd_download)

    s = sub.add_parser("stats", help="show the rating distribution of the bank")
    s.add_argument("files", nargs="*", help="bank files to show (default: all)")
    s.add_argument("--sample", type=int, default=0, help="also grade N puzzles per file by technique")
    s.set_defaults(func=cmd_stats)

    g = sub.add_parser("grade", help="grade a single 81-digit puzzle (0 or . for empty)")
    g.add_argument("puzzle")
    g.set_defaults(func=cmd_grade)

    b = sub.add_parser("build", help="build a booklet from a TOML config")
    b.add_argument("config", type=Path)
    b.add_argument("--out", type=Path, default=ROOT / "out", help="output folder (default: ./out)")
    b.add_argument("--used", type=Path, default=ROOT / "used.txt", help="register of printed puzzles and images")
    b.add_argument("--mark-used", action="store_true", help="add this book's puzzles and images to the used register")
    b.add_argument("--no-fold-marks", action="store_true", help="omit the small fold marks")
    b.set_defaults(func=cmd_build)

    args = p.parse_args(argv)
    bad = [f for f in getattr(args, "files", []) if f not in bank.FILES]
    if bad:
        p.error(f"unknown bank file(s): {', '.join(bad)}; choose from {', '.join(bank.FILES)}")
    try:
        return args.func(args)
    except (FileNotFoundError, ValueError, RuntimeError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
