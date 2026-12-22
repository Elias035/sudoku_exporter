"""Drawing of the A5 booklet pages with reportlab.

Every page is drawn in its own coordinate frame (origin at the page's
bottom-left corner), so the same code serves the reading-order A5 PDF and the
imposed A4 booklet.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas

from .imposition import booklet_sides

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

STAGGER_WIDTH = 1.5  # small squares between the pair's horizontal positions with stagger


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


# ---- helpers ----------------------------------------------------------------

def _content_box(number: int) -> tuple[float, float, float, float]:
    """(x0, y0, x1, y1) of the area inside the margins of page `number`."""
    recto = number % 2 == 1  # odd pages are on the right, fold on their left
    left = MARGIN_INNER if recto else MARGIN_OUTER
    right = MARGIN_OUTER if recto else MARGIN_INNER
    return left, MARGIN_BOTTOM, PAGE_W - right, PAGE_H - MARGIN_TOP


def _page_number(c: Canvas, number: int) -> None:
    x0, _, x1, _ = _content_box(number)
    c.setFont(FONT, 9)
    c.setFillColorRGB(*GREY)
    y = MARGIN_BOTTOM / 2 - 1
    if number % 2:
        c.drawRightString(x1, y, str(number))
    else:
        c.drawString(x0, y, str(number))


def _header(c: Canvas, number: int, text: str) -> float:
    """Draw a running header; return the y just below it."""
    x0, _, x1, y1 = _content_box(number)
    c.setFont(FONT_BOLD, 9)
    c.setFillColorRGB(*GREY)
    c.drawCentredString((x0 + x1) / 2, y1 - 9, text.upper())
    c.setStrokeColorRGB(*LIGHT)
    c.setLineWidth(0.5)
    c.line(x0, y1 - 13, x1, y1 - 13)
    return y1 - 13


def draw_grid(c: Canvas, x: float, y: float, size: float, givens: str,
              solution: str | None = None, bold_givens: bool = True) -> None:
    """Draw a sudoku grid with its lower-left corner at (x, y)."""
    cell = size / 9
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


# ---- pages -------------------------------------------------------------------

class Page:
    numbered = True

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
        x0, y0, x1, y1 = _content_box(number)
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
        parts = " · ".join(f"{n} {name}" for name, n in self.sections)
        c.drawCentredString(cx, PAGE_H * 0.30 - 18, f"{total} puzzles")
        c.setFont(FONT, 8.5)
        c.drawCentredString(cx, PAGE_H * 0.30 - 31, parts)
        if self.unmarked:
            self._draw_unmarked_warning(c, x0, x1, y1)

    @staticmethod
    def _draw_unmarked_warning(c, x0, x1, y1):
        top, height = y1 - 4 * mm, 17 * mm
        c.setStrokeColorRGB(*WARN)
        c.setLineWidth(1.5)
        c.rect(x0, top - height, x1 - x0, height, stroke=1, fill=0)
        c.setFillColorRGB(*WARN)
        cx = (x0 + x1) / 2
        c.setFont(FONT_BOLD, 12)
        c.drawCentredString(cx, top - 7 * mm, "DRAFT: PUZZLES NOT MARKED AS USED")
        c.setFont(FONT, 8.5)
        c.drawCentredString(cx, top - 12.5 * mm, "Build again with --mark-used before printing the real copy.")


class IntroPage(Page):
    def __init__(self, contents: list[tuple[str, str, int]], show_rating: bool):
        # contents: (title, detail, first page)
        self.contents, self.show_rating = contents, show_rating

    def draw(self, c, number):
        x0, y0, x1, y1 = _content_box(number)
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


class PuzzlePage(Page):
    """Two puzzles stacked vertically."""

    def __init__(self, section: str, puzzles: list[BookPuzzle], options: Options):
        self.section, self.puzzles, self.options = section, puzzles, options

    def label(self, p: BookPuzzle) -> tuple[str, str]:
        right = [p.section]
        if self.options.show_rating:
            right.append(f"SE {p.rating:.1f}")
        if self.options.show_technique:
            right.append(p.technique)
        return f"#{p.number}", " · ".join(right)

    def draw(self, c, number):
        x0, y0, x1, y1 = _content_box(number)
        top = _header(c, number, self.section)
        label_h, gap = 6 * mm, 7 * mm
        avail_h = top - y0 - 2 * label_h - gap - 3 * mm
        size = min(avail_h / 2, x1 - x0)
        cx = (x0 + x1) / 2 - size / 2
        # stagger: grids end up STAGGER_WIDTH small squares apart
        shift = STAGGER_WIDTH * size / 9 / 2 if self.options.stagger else 0
        y = top - 3 * mm
        for k, p in enumerate(self.puzzles):
            x = cx + (shift if k == 0 else -shift)
            y -= label_h
            left, right = self.label(p)
            c.setFillColorRGB(*INK)
            c.setFont(FONT_BOLD, 11)
            c.drawString(x, y + 1.6 * mm, left)
            c.setFont(FONT, 8.5)
            c.setFillColorRGB(*GREY)
            c.drawRightString(x + size, y + 1.6 * mm, right)
            y -= size
            draw_grid(c, x, y, size, p.givens)
            y -= gap


class SolutionsPage(Page):
    """Up to 8 small solution grids in a 2 x 4 layout."""

    PER_PAGE = 8

    def __init__(self, puzzles: list[BookPuzzle], heading: str):
        self.puzzles, self.heading = puzzles, heading

    def draw(self, c, number):
        x0, y0, x1, y1 = _content_box(number)
        top = _header(c, number, self.heading)
        cols, rows = 2, 4
        label_h = 4.5 * mm
        col_gap = 8 * mm
        cell_h = (top - 2 * mm - y0) / rows
        size = min(cell_h - label_h - 3 * mm, (x1 - x0 - col_gap) / cols)
        total_w = cols * size + (cols - 1) * col_gap
        gx = (x0 + x1) / 2 - total_w / 2
        for k, p in enumerate(self.puzzles):
            r, col = divmod(k, cols)
            x = gx + col * (size + col_gap)
            y = top - 2 * mm - r * cell_h - label_h
            c.setFont(FONT_BOLD, 8.5)
            c.setFillColorRGB(*INK)
            c.drawString(x, y + 1.2 * mm, f"#{p.number}")
            c.setFont(FONT, 7)
            c.setFillColorRGB(*GREY)
            c.drawRightString(x + size, y + 1.2 * mm, p.section)
            draw_grid(c, x, y - size, size, p.givens, p.solution)


# ---- rendering ------------------------------------------------------------------

def _draw_page(c: Canvas, page: Page, number: int, x_offset: float) -> None:
    c.saveState()
    c.translate(x_offset, 0)
    page.draw(c, number)
    if page.numbered:
        _page_number(c, number)
    c.restoreState()


def render_reading(pages: list[Page], path: Path, title: str) -> None:
    c = Canvas(str(path), pagesize=(PAGE_W, PAGE_H))
    c.setTitle(title)
    for n, page in enumerate(pages, start=1):
        _draw_page(c, page, n, 0)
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
