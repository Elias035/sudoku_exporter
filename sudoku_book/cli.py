"""Command line interface: python -m sudoku_book <command>."""

from __future__ import annotations

import argparse
import collections
import datetime
import sys
from pathlib import Path

from . import bank
from .book import (MAX_SHEETS, build_pages, load_config, puzzles_to_fill,
                   select_section, spare_pages)
from .grader import LABEL, TECHNIQUES, grade
from .layout import render_booklet, render_reading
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
        print(f"skipping {len(skip):,} puzzles already listed in {used_path.name}")

    chosen = []
    for sec in cfg.sections:
        print(f"selecting {sec.count} x {sec.name} (SE {sec.low}-{sec.high}) ...", flush=True)
        chosen.append((sec, select_section(cfg, sec, args.data, skip)))

    pages, puzzles = build_pages(cfg, chosen, marked=args.mark_used)
    args.out.mkdir(parents=True, exist_ok=True)
    booklet = args.out / f"{cfg.output}_booklet.pdf"
    reading = args.out / f"{cfg.output}_reading.pdf"
    render_booklet(pages, booklet, cfg.title, guides=not args.no_fold_marks)
    render_reading(pages, reading, cfg.title)

    sheets = len(pages) // 4
    print(f"\n{len(puzzles)} puzzles, {len(pages)} A5 pages = {sheets} A4 sheets")
    print(f"  booklet (print this): {booklet}")
    print(f"  reading order preview: {reading}")
    print("  print double-sided, 'flip on short edge', fold the stack in half and staple on the fold")
    extra, still_blank = puzzles_to_fill(cfg, spare_pages(pages))
    if extra:
        odd_first = " (odd-count sections first)" if any(s.count % 2 for s in cfg.sections) else ""
        print(f"  note: blank space left, add {extra} more puzzle{'s' if extra > 1 else ''} to fill them{odd_first}")
    if still_blank:  # only with solutions, where a puzzle page may also need a solutions page
        print(f"  note: {still_blank} page before the back cover stays blank")
    if sheets > MAX_SHEETS:
        print(f"  warning: {sheets} sheets may be too thick to fold and staple neatly; "
              f"consider splitting into volumes of <= {MAX_SHEETS} sheets")

    if args.mark_used:
        note = f"{cfg.title} {cfg.subtitle} ({args.config.name}, {datetime.date.today()})".replace("  ", " ")
        bank.append_used(used_path, [p.hash for p in puzzles], note)
        print(f"  recorded {len(puzzles)} puzzles in {used_path}")
    else:
        print("  (run again with --mark-used once you print it, so later books skip these puzzles)")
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
    b.add_argument("--used", type=Path, default=ROOT / "used.txt", help="register of printed puzzles")
    b.add_argument("--mark-used", action="store_true", help="add this book's puzzles to the used register")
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
