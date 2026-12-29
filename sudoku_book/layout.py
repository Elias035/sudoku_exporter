"""Drawing of the A5 booklet pages with reportlab.

Every page is drawn in its own coordinate frame (origin at the page's
bottom-left corner), so the same code serves the reading-order A5 PDF and the
imposed A4 booklet.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from reportlab import rl_config
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas

from .imposition import booklet_sides

rl_config.useA85 = 0  # plain binary PDFs, a fifth smaller than ones encoded as text

SHEET_W, SHEET_H = landscape(A4)
PAGE_W, PAGE_H = SHEET_W / 2, SHEET_H  # 148.5 x 210 mm

MARGIN_INNER = 16 * mm  # fold side, a little wider
MARGIN_OUTER = 11 * mm
MARGIN_TOP = 11 * mm
MARGIN_BOTTOM = 13 * mm

FONT = "Helvetica"
FONT_BOLD = "Helvetica-Bold"
INK = (0, 0, 0)
GREY = (0.45, 0.45, 0.45)
LIGHT = (0.75, 0.75, 0.75)
WARN = (0.8, 0, 0)

STAGGER_WIDTH = 1  # small squares between the pair's horizontal positions with stagger


@dataclass
class BookPuzzle:
    number: int
    section: str
    givens: str
    solution: str
    rating: float
    technique: str  # human-readable hardest technique
    hash: str


@dataclass
class Options:
    show_rating: bool = True
    show_technique: bool = False
    stagger: bool = False  # top puzzle shifted right, bottom one left


HEADER_H = 13  # from the top margin to the line under the header


# ---- helpers ----------------------------------------------------------------

def content_box(number: int) -> tuple[float, float, float, float]:
    """(x0, y0, x1, y1) of the area inside the margins of page `number`."""
    recto = number % 2 == 1  # odd pages are on the right, fold on their left
    left = MARGIN_INNER if recto else MARGIN_OUTER
    right = MARGIN_OUTER if recto else MARGIN_INNER
    return left, MARGIN_BOTTOM, PAGE_W - right, PAGE_H - MARGIN_TOP


def _page_number(c: Canvas, number: int) -> None:
    x0, _, x1, _ = content_box(number)
    y = MARGIN_BOTTOM / 2 - 1
    w = c.stringWidth(str(number), FONT, 9)
    c.setFillGray(1)  # hides any decoration behind it
    c.rect((x1 - w if number % 2 else x0) - 2, y - 2, w + 4, 10.5, stroke=0, fill=1)
    c.setFont(FONT, 9)
    c.setFillColorRGB(*GREY)
    if number % 2:
        c.drawRightString(x1, y, str(number))
    else:
        c.drawString(x0, y, str(number))


def _header(c: Canvas, number: int, text: str) -> float:
    """Draw a running header; return the y just below it."""
    x0, _, x1, y1 = content_box(number)
    c.setFont(FONT_BOLD, 9)
    c.setFillColorRGB(*GREY)
    c.drawCentredString((x0 + x1) / 2, y1 - 9, text.upper())
    c.setStrokeColorRGB(*LIGHT)
    c.setLineWidth(0.5)
    c.line(x0, y1 - HEADER_H, x1, y1 - HEADER_H)
    return y1 - HEADER_H


def draw_grid(c: Canvas, x: float, y: float, size: float, givens: str,
              solution: str | None = None, bold_givens: bool = True) -> None:
    """Draw a sudoku grid with its lower-left corner at (x, y)."""
    cell = size / 9
    c.setFillGray(1)  # hides any decoration behind it
    c.rect(x, y, size, size, stroke=0, fill=1)
    c.setStrokeColorRGB(*INK)
    thin, thick = max(0.35, size / 400), max(1.0, size / 130)
    for k in range(10):
        if k % 3:
            c.setLineWidth(thin)
            c.line(x + k * cell, y, x + k * cell, y + size)
            c.line(x, y + k * cell, x + size, y + k * cell)
    c.setLineWidth(thick)
    for k in range(0, 10, 3):
        c.line(x + k * cell, y - thick / 2, x + k * cell, y + size + thick / 2)
        c.line(x - thick / 2, y + k * cell, x + size + thick / 2, y + k * cell)

    font_size = cell * 0.62
    for i in range(81):
        g = givens[i]
        digit = g if g != "0" else (solution[i] if solution else None)
        if not digit or digit == "0":
            continue
        is_given = g != "0"
        if is_given:
            c.setFont(FONT_BOLD if bold_givens else FONT, font_size)
            c.setFillColorRGB(*INK)
        else:
            c.setFont(FONT, font_size)
            c.setFillColorRGB(*GREY)
        r, col = divmod(i, 9)
        cx = x + (col + 0.5) * cell
        cy = y + size - (r + 0.5) * cell - font_size * 0.36
        c.drawCentredString(cx, cy, digit)


WARNING_H = 17 * mm


def _warning_box(c: Canvas, x0: float, x1: float, top: float, heading: str, detail: str) -> None:
    """Red box, WARNING_H tall, with a heading and one line of detail."""
    c.setStrokeColorRGB(*WARN)
    c.setLineWidth(1.5)
    c.rect(x0, top - WARNING_H, x1 - x0, WARNING_H, stroke=1, fill=0)
    c.setFillColorRGB(*WARN)
    cx = (x0 + x1) / 2
    c.setFont(FONT_BOLD, 12)
    c.drawCentredString(cx, top - 7 * mm, heading)
    c.setFont(FONT, 8.5)
    c.drawCentredString(cx, top - 12.5 * mm, detail)


def _pair_slots(center: float, top: float, size: float, label_h: float, gap: float,
                stagger: bool) -> list[tuple[float, float]]:
    """Lower-left corners of two grids stacked below `top`, each with a label above it."""
    # stagger: grids end up STAGGER_WIDTH small squares apart
    shift = STAGGER_WIDTH * size / 9 / 2 if stagger else 0
    x, y = center - size / 2, top - label_h - size
    return [(x + shift, y), (x - shift, y - gap - label_h - size)]


# ---- pages -------------------------------------------------------------------

class Decoration(Protocol):
    def draw(self, c: Canvas) -> None: ...


class Page:
    numbered = True
    decoration: Sequence[Decoration] = ()  # drawn first, so behind everything else

    def draw(self, c: Canvas, number: int) -> None:  # pragma: no cover - interface
        raise NotImplementedError


class BlankPage(Page):
    numbered = False

    def draw(self, c, number):
        pass


class TitlePage(Page):
    numbered = False

    def __init__(self, title: str, subtitle: str, sections: list[tuple[str, int]], unmarked: bool = False):
        self.title, self.subtitle, self.sections = title, subtitle, sections
        self.unmarked = unmarked  # built without --mark-used: say so on the page

    def draw(self, c, number):
        x0, y0, x1, y1 = content_box(number)
        cx = (x0 + x1) / 2
        c.setFillColorRGB(*INK)
        c.setFont(FONT_BOLD, 34)
        c.drawCentredString(cx, PAGE_H * 0.70, self.title)
        if self.subtitle:
            c.setFont(FONT, 15)
            c.setFillColorRGB(*GREY)
            c.drawCentredString(cx, PAGE_H * 0.70 - 26, self.subtitle)
        # decorative mini grid
        size = 46 * mm
        demo = "000010000000020000006435700000040000000050000000060000000070000000080000000090000"  # latin cross
        draw_grid(c, cx - size / 2, PAGE_H * 0.30, size, demo)
        total = sum(n for _, n in self.sections)
        c.setFont(FONT, 10)
        c.setFillColorRGB(*GREY)
        parts = " · ".join(f"{n} {name}".strip() for name, n in self.sections)
        c.drawCentredString(cx, PAGE_H * 0.30 - 18, f"{total} puzzles")
        if any(name for name, _ in self.sections):
            c.setFont(FONT, 8.5)
            c.drawCentredString(cx, PAGE_H * 0.30 - 31, parts)
        if self.unmarked:
            _warning_box(c, x0, x1, y1 - 4 * mm, "DRAFT: PUZZLES NOT MARKED AS USED",
                         "Build again with --mark-used before printing the real copy.")


class IntroPage(Page):
    def __init__(self, contents: list[tuple[str, str, int]], show_rating: bool):
        # contents: (title, detail, first page)
        self.contents, self.show_rating = contents, show_rating

    def draw(self, c, number):
        x0, y0, x1, y1 = content_box(number)
        y = y1 - 6 * mm
        c.setFillColorRGB(*INK)
        c.setFont(FONT_BOLD, 15)
        c.drawString(x0, y, "How to play")
        y -= 9 * mm
        rules = [
            "Fill every empty cell with a digit from 1 to 9 so that",
            "each row, each column and each 3×3 box contains every",
            "digit exactly once. Every puzzle has exactly one solution,",
            "and each can be solved by logic alone, without guessing.",
        ]
        c.setFont(FONT, 10)
        for line in rules:
            c.drawString(x0, y, line)
            y -= 5.2 * mm
        if self.show_rating:
            y -= 2 * mm
            c.setFillColorRGB(*GREY)
            c.setFont(FONT, 8.5)
            for line in [
                "SE numbers are Sukaku Explainer ratings from the Sudoku",
                "Exchange puzzle bank: the higher the number, the harder the",
                "hardest logical step the puzzle needs.",
            ]:
                c.drawString(x0, y, line)
                y -= 4.4 * mm
        y -= 8 * mm
        c.setFillColorRGB(*INK)
        c.setFont(FONT_BOLD, 15)
        c.drawString(x0, y, "Contents")
        y -= 9 * mm
        for title, detail, page in self.contents:
            c.setFont(FONT_BOLD, 10.5)
            c.setFillColorRGB(*INK)
            c.drawString(x0, y, title)
            c.drawRightString(x1, y, str(page))
            if detail:
                c.setFont(FONT, 8.5)
                c.setFillColorRGB(*GREY)
                c.drawString(x0, y - 4.4 * mm, detail)
                y -= 4.4 * mm
            y -= 8 * mm


class Activity:
    """Something to do other than a sudoku, drawn in whatever box it is given."""

    fits_half = False  # also works in the space of a single sudoku
    used_line = ""  # its line in the used register: an id, then a readable name; blank = not tracked

    def draw(self, c: Canvas, x: float, y: float, w: float, h: float) -> None:  # pragma: no cover - interface
        raise NotImplementedError


class ActivityPage(Page):
    """One activity filling the page."""

    def __init__(self, activity: Activity):
        self.activity = activity

    def draw(self, c, number):
        x0, y0, x1, y1 = content_box(number)
        self.activity.draw(c, x0, y0, x1 - x0, y1 - y0)


class PuzzlePage(Page):
    """Two puzzles stacked vertically, or one with room for an activity below it."""

    def __init__(self, section: str, puzzles: list[BookPuzzle], options: Options):
        self.section, self.puzzles, self.options = section, puzzles, options
        self.filler: Activity | None = None

    @property
    def half_empty(self) -> bool:
        return len(self.puzzles) == 1 and self.filler is None

    def label(self, p: BookPuzzle) -> tuple[str, str]:
        right = [p.section] if p.section else []
        if self.options.show_rating:
            right.append(f"SE {p.rating:.1f}")
        if self.options.show_technique:
            right.append(p.technique)
        return f"#{p.number}", " · ".join(right)

    LABEL_H = 6 * mm
    LABEL_POINTS = 7.5
    CAPITALS = 0.72 * LABEL_POINTS  # their height
    LABEL_GAP = 1.6 * mm  # between a grid and its label

    def _slots(self, number: int) -> tuple[float, list[tuple[float, float]]]:
        """Size of the grids, and the lower-left corners of the upper and the lower one."""
        x0, y0, x1, y1 = content_box(number)
        gap, top = 7 * mm, y1 - HEADER_H - 3 * mm
        size = min((top - y0 - 2 * self.LABEL_H - gap) / 2, x1 - x0)
        upper, (x, y) = _pair_slots((x0 + x1) / 2, top, size, self.LABEL_H, gap, self.options.stagger)
        return size, [upper, (x, y + self.LABEL_GAP + self.CAPITALS)]  # the lower one's label is below it

    def grids(self, number: int) -> list[tuple[float, float, float]]:
        """Lower-left corner and size of each grid on the page."""
        size, slots = self._slots(number)
        return [(x, y, size) for x, y in slots[:len(self.puzzles)]]

    def draw(self, c, number):
        x0, y0, x1, _ = content_box(number)
        _header(c, number, self.section)
        size, slots = self._slots(number)
        for p, (x, y), below in zip(self.puzzles, slots, (False, True)):  # labels away from the lines between the two
            left, right = self.label(p)
            baseline = y - self.LABEL_GAP - self.CAPITALS if below else y + size + self.LABEL_GAP
            for text, font, at_right in ((left, FONT_BOLD, False), (right, FONT, True)):
                w = c.stringWidth(text, font, self.LABEL_POINTS)
                text_x = x + size - w if at_right else x
                c.setFillGray(1)  # hides any decoration behind the text, and 1 point around it
                c.rect(text_x - 1, baseline - 1, w + 2, self.CAPITALS + 2, stroke=0, fill=bool(text))
                c.setFont(font, self.LABEL_POINTS)
                c.setFillColorRGB(*GREY)
                c.drawString(text_x, baseline, text)
            draw_grid(c, x, y, size, p.givens)
        if self.filler:
            self.filler.draw(c, x0, y0, x1 - x0, size)


class SolutionsPage(Page):
    """Four puzzle pages solved, each scaled down to a quarter page."""

    PUZZLE_PAGES = 4

    def __init__(self, puzzle_pages: list[PuzzlePage], heading: str):
        self.puzzle_pages, self.heading = puzzle_pages, heading

    def draw(self, c, number):
        x0, y0, x1, y1 = content_box(number)
        top = _header(c, number, self.heading) - 2 * mm
        label_h, gap, row_gap = 4.5 * mm, 3 * mm, 5 * mm
        quarter_w, quarter_h = (x1 - x0) / 2, (top - y0 - row_gap) / 2
        size = (quarter_h - 2 * label_h - gap) / 2
        self._draw_separators(c, x0, x1, top, quarter_h, row_gap)
        for k, page in enumerate(self.puzzle_pages):
            row, col = divmod(k, 2)
            slots = _pair_slots(x0 + (col + 0.5) * quarter_w, top - row * (quarter_h + row_gap),
                                size, label_h, gap, page.options.stagger)
            for p, (x, y) in zip(page.puzzles, slots):
                c.setFont(FONT_BOLD, 8.5)
                c.setFillColorRGB(*INK)
                c.drawString(x, y + size + 1.2 * mm, f"#{p.number}")
                c.setFont(FONT, 7)
                c.setFillColorRGB(*GREY)
                c.drawRightString(x + size, y + size + 1.2 * mm, p.section)
                draw_grid(c, x, y, size, p.givens, p.solution)

    def _draw_separators(self, c, x0, x1, top, quarter_h, row_gap):
        """Light dashed lines between the quarters that are in use."""
        count = len(self.puzzle_pages)
        c.saveState()
        c.setStrokeColorRGB(*LIGHT)
        c.setLineWidth(0.5)
        c.setDash(3, 3)
        if count > 1:
            bottom = top - quarter_h - (row_gap + quarter_h if count > 2 else 0)
            c.line((x0 + x1) / 2, top, (x0 + x1) / 2, bottom)
        if count > 2:
            y = top - quarter_h - row_gap / 2
            c.line(x0, y, x1, y)
        c.restoreState()


# ---- rendering ------------------------------------------------------------------

def _draw_page(c: Canvas, page: Page, number: int, x_offset: float) -> None:
    c.saveState()
    c.translate(x_offset, 0)
    for item in page.decoration:
        item.draw(c)
    page.draw(c, number)
    if page.numbered:
        _page_number(c, number)
    c.restoreState()


def render_reading(pages: list[Page], path: Path, title: str) -> None:
    c = Canvas(str(path), pagesize=(PAGE_W, PAGE_H))
    c.setTitle(title)
    for n, page in enumerate(pages, start=1):
        _draw_page(c, page, n, 0)
        if n == 1:  # at the bottom, clear of the draft warning at the top
            x0, y0, x1, _ = content_box(n)
            _warning_box(c, x0, x1, y0 + WARNING_H, "PREVIEW: NOT FOR PRINTING",
                         "This file won't come out as an A5 booklet. Print the print_ PDF instead.")
        c.showPage()
    c.save()


def render_booklet(pages: list[Page], path: Path, title: str, guides: bool = True) -> None:
    c = Canvas(str(path), pagesize=(SHEET_W, SHEET_H))
    c.setTitle(title)
    for left, right in booklet_sides(len(pages)):
        _draw_page(c, pages[left - 1], left, 0)
        _draw_page(c, pages[right - 1], right, PAGE_W)
        if guides:  # short fold marks at the top and bottom edge
            c.setStrokeColorRGB(*LIGHT)
            c.setLineWidth(0.4)
            c.line(PAGE_W, 0, PAGE_W, 4 * mm)
            c.line(PAGE_W, SHEET_H - 4 * mm, PAGE_W, SHEET_H)
        c.showPage()
    c.save()
