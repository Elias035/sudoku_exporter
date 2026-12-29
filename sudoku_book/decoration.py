"""Light decoration behind the puzzles: flowing lines, and symbols, most of them from 1 Corinthians 13.

Everything is drawn as thin lines in light grey, to save ink and never compete with the digits.
`decorate` composes every page differently, at random but always the same for the same seed.
"""

from __future__ import annotations

import math
import random
import re
from dataclasses import dataclass
from functools import cache

from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas

from .layout import PAGE_H, PAGE_W, BlankPage, IntroPage, Page, PuzzlePage, TitlePage, content_box
from .symbols import EMBLEM, MAIN, OTHERS, SIZES, SYMBOLS

LINE_GREY, SYMBOL_GREY, MAIN_GREY = 0.77, 0.62, 0.52  # 0 = black, 1 = white
EDGE = 7 * mm  # symbols stay this far from the edge, which printers can't reach
BEND = 10 * mm  # smallest radius of the bends in the lines, their curls and ends aside

Point = tuple[float, float]


def _path(c: Canvas, d: str):
    p = c.beginPath()
    for cmd, numbers in re.findall(r"([MLCZ])([^MLCZ]*)", d):
        n = [float(v) for v in numbers.split()]
        if cmd == "M":
            p.moveTo(*n)
        elif cmd == "L":
            p.lineTo(*n)
        elif cmd == "C":
            p.curveTo(*n)
        else:
            p.close()
    return p


@cache
def _extent(name: str) -> tuple[float, float, float, float]:
    """(x0, y0, x1, y1) of what is drawn of a symbol, which may be off the middle of its square."""
    xs, ys = [], []
    for d, kind in SYMBOLS[name]:
        for path in [part for part, _ in d] if kind == "band" else [d]:
            for cmd, numbers in re.findall(r"([MLC])([^MLCZ]*)", path):
                n = [float(v) for v in numbers.split()]
                if cmd == "C":  # some points along the curve
                    start = xs[-1], ys[-1]
                    for t in (k / 8 for k in range(1, 9)):
                        for i, along in enumerate((xs, ys)):
                            along.append((1 - t) ** 3 * start[i] + 3 * t * (1 - t) ** 2 * n[i]
                                         + 3 * t * t * (1 - t) * n[i + 2] + t ** 3 * n[i + 4])
                else:
                    xs.append(n[0])
                    ys.append(n[1])
    return min(xs), min(ys), max(xs), max(ys)


@dataclass
class Symbol:
    name: str
    x: float  # centre
    y: float
    size: float
    grey: float = SYMBOL_GREY

    def draw(self, c: Canvas) -> None:
        c.saveState()
        c.translate(self.x, self.y)
        c.scale(self.size / 100, -self.size / 100)
        x0, y0, x1, y1 = _extent(self.name)
        c.translate(-(x0 + x1) / 2, -(y0 + y1) / 2)
        c.setLineJoin(1)
        c.setLineCap(1)
        w = 0.9 * 100 / self.size
        for halo in (True, False):  # first all in white and wider, to keep other lines at a distance
            ink, extra = (1, 7) if halo else (self.grey, 0)
            for d, kind in SYMBOLS[self.name]:
                parts = d if kind == "band" else [(d, 0)]
                thin = 0.6 if kind == "fine" else 1
                for grey, edge in ((ink, 2 * w + extra), (1, 0)) if kind == "band" else ((ink, w * thin + extra),):
                    c.setStrokeGray(grey)
                    c.setFillGray(grey if kind == "band" else 1)
                    for part, width in parts:
                        c.setLineWidth(width + edge)
                        c.drawPath(_path(c, part), stroke=int(width + edge > 0),
                                   fill=int(kind not in ("line", "fine") and width == 0))
        c.restoreState()


@dataclass
class Lines:
    """Smooth thin lines, each through its own points."""

    lines: list[list[Point]]
    grey: float = LINE_GREY

    def draw(self, c: Canvas) -> None:
        c.saveState()
        page = c.beginPath()
        page.rect(0, 0, PAGE_W, PAGE_H)
        c.clipPath(page, stroke=0)
        c.setStrokeGray(self.grey)
        c.setLineWidth(0.5)
        c.setLineCap(1)
        for line in self.lines:
            p = c.beginPath()
            p.moveTo(*line[0])
            for k in range(len(line) - 1):
                a, b, d, e = line[max(k - 1, 0)], line[k], line[k + 1], line[min(k + 2, len(line) - 1)]
                p.curveTo(b[0] + (d[0] - a[0]) / 6, b[1] + (d[1] - a[1]) / 6,
                          d[0] - (e[0] - b[0]) / 6, d[1] - (e[1] - b[1]) / 6, *d)
            c.drawPath(p, stroke=1, fill=0)
        c.restoreState()


# ---- flowing lines ----------------------------------------------------------------

# Where lines run, as fractions of the page: down past the upper puzzle, between the two, and down past
# the lower one, on the sides where a staggered pair leaves the most room.
ROUTES = [
    [(0.10, 0.94), (0.12, 0.76), (0.16, 0.57), (0.50, 0.475), (0.84, 0.38), (0.88, 0.22), (0.90, 0.05)],
    [(0.22, 0.98), (0.07, 0.82), (0.16, 0.62), (0.40, 0.49), (0.66, 0.46), (0.92, 0.33), (0.82, 0.16), (0.93, 0.03)],
    [(0.04, 0.88), (0.18, 0.75), (0.13, 0.58), (0.50, 0.475), (0.87, 0.37), (0.82, 0.20), (0.96, 0.07)],
    [(0.15, 1.02), (0.16, 0.82), (0.10, 0.62), (0.37, 0.48), (0.63, 0.47), (0.90, 0.33), (0.84, 0.16), (0.85, -0.02)],
]


def _spine(points: list[Point], per_leg: int = 9) -> list[Point]:
    """Points along a smooth curve (Catmull-Rom) through the given ones."""
    ends = [points[0], *points, points[-1]]
    spine = []
    for i in range(len(points) - 1):
        a, b, d, e = ends[i:i + 4]
        for u in (k / per_leg for k in range(per_leg)):
            spine.append(tuple(0.5 * (2 * b[j] + (d[j] - a[j]) * u + (2 * a[j] - 5 * b[j] + 4 * d[j] - e[j]) * u ** 2
                                      + (3 * b[j] - a[j] - 3 * d[j] + e[j]) * u ** 3) for j in (0, 1)))
    return [*spine, points[-1]]


def _beside(spine: list[Point], offset, ease: int = 6) -> list[Point]:
    """The spine shifted sideways by offset(t), with t running from 0 to 1.

    `ease` looks that many points ahead and back for the direction, which keeps wide ribbons smooth in bends.
    """
    last, line = len(spine) - 1, []
    for k, (x, y) in enumerate(spine):
        (x0, y0), (x1, y1) = spine[max(k - ease, 0)], spine[min(k + ease, last)]
        length = math.hypot(x1 - x0, y1 - y0) or 1
        off = offset(k / last)
        line.append((x - (y1 - y0) / length * off, y + (x1 - x0) / length * off))
    return line


def _swell(t: float, pinch: float = 0) -> float:
    """Width along a line: tapering at both ends, and narrower in the middle, between the puzzles."""
    return math.sin(math.pi * t) ** 0.6 * (1 - pinch * math.exp(-((t - 0.5) / 0.13) ** 2))


def _silk(rng: random.Random, spine: list[Point]) -> list[list[Point]]:
    """A ribbon that seems to twist."""
    n, width, phase, pinch = rng.randint(11, 17), rng.uniform(22, 32) * mm, rng.uniform(0, 6.3), rng.uniform(0.2, 0.6)
    twist, sway, fold = rng.uniform(3, 9), rng.uniform(3, 9), rng.uniform(0.8, 2.2)
    return [_beside(spine, lambda t, a=2 * s / (n - 1) - 1: width / 2 * _swell(t, pinch) * (
        a * math.cos(phase + twist * t) + 0.45 * math.sin(phase + sway * t + fold * a))) for s in range(n)]


def _veil(rng: random.Random, spine: list[Point]) -> list[list[Point]]:
    """Lines fanning out from one point, like hair or cloth in the wind."""
    n, width, phase = rng.randint(10, 15), rng.uniform(22, 30) * mm, rng.uniform(0, 6.3)
    waves, lag, grow = rng.uniform(5, 9), rng.uniform(0.8, 2), rng.uniform(0.6, 1.1)
    lines = [_beside(spine, lambda t, a=2 * s / (n - 1) - 1: width / 2 * t ** grow * (
        a * (0.75 + 0.25 * math.cos(phase + waves * t)) + 0.35 * math.sin(phase + waves * t + lag * a))) for s in range(n)]
    return [line[:len(line) - rng.randint(0, len(line) // 7)] for line in lines]


def _braid(rng: random.Random, spine: list[Point]) -> list[list[Point]]:
    """Two or three bands winding around each other, swelling and thinning."""
    bands, width, phase, turns = rng.choice((2, 2, 3)), rng.uniform(13, 20) * mm, rng.uniform(0, 6.3), rng.uniform(8, 13)
    strands, gap = rng.randint(5, 7), rng.uniform(1, 1.5) * mm
    return [_beside(spine, lambda t, b=2 * math.pi * b / bands, a=s - (strands - 1) / 2: _swell(t, 0.4) * (
        width / 2 * math.sin(phase + turns * t + b) + a * gap * (0.7 + 0.5 * math.cos(phase + turns * t + b))))
        for b in range(bands) for s in range(strands)]


def _water(rng: random.Random, spine: list[Point]) -> list[list[Point]]:
    """Waves side by side, each a little behind the last, starting and ending unevenly."""
    n, gap, phase = rng.randint(7, 9), rng.uniform(2.2, 3) * mm, rng.uniform(0, 6.3)
    height, count, lag = rng.uniform(1.5, 2.5) * mm, rng.uniform(22, 32), rng.uniform(0.4, 0.9)
    lines = []
    for s in range(n):
        line = _beside(spine, lambda t, s=s: (s - (n - 1) / 2) * gap + height * math.sin(phase + count * t + lag * s))
        lines.append(line[rng.randint(0, len(line) // 5):len(line) - rng.randint(0, len(line) // 5)])
    return lines


def _wind(rng: random.Random, spine: list[Point]) -> list[list[Point]]:
    """Gusts blowing both ways; `_curl` finishes them."""
    lines, count = [], rng.randint(3, 4)
    for s in range(count):
        shift = (s - (count - 1) / 2) * rng.uniform(4, 5.5) * mm
        line = _beside(spine, lambda t: shift * (0.35 + 0.65 * abs(2 * t - 1)))
        if s % 2:
            line.reverse()
        # the second gust the same way ends well before the first, so the curls stay apart
        lines.append(line[rng.randint(2, len(line) // 5):round(len(line) * (0.97 - 0.18 * (s // 2) - rng.uniform(0, 0.08)))])
    return lines


def _curl(rng: random.Random, line: list[Point]) -> list[list[Point]]:
    """The line three times side by side, curling up at its end."""
    (x0, y0), (x1, y1) = line[-2:]
    heading, radius, turns = math.atan2(y1 - y0, x1 - x0), rng.uniform(3.5, 7.5) * mm, rng.uniform(1.1, 1.7)
    strip = PAGE_W * (0.13 if x1 < PAGE_W / 2 else 0.87)  # curl towards the middle of the free strip
    side = 1 if (strip - x1) * -math.sin(heading) > 0 else -1
    cx, cy = x1 - side * radius * math.sin(heading), y1 + side * radius * math.cos(heading)
    line = list(line)
    for k in range(1, 25):
        a, r = heading - side * math.pi / 2 + side * turns * 2 * math.pi * k / 24, radius * (1 - 0.8 * k / 24)
        line.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return [_beside(line, lambda t: b * 1.1 * mm * math.sin(math.pi * t) ** 0.5, ease=1) for b in (-1, 0, 1)]


STYLES = [_silk, _silk, _silk, _veil, _veil, _braid, _braid, _braid, _wind, _wind, _water]


def _inside(x: float) -> float:
    """x, eased off before the sides of the page, so that nothing is cut off at the fold."""
    edge, soft = 5 * mm, 1.5 * mm
    for sign, limit in ((1, edge), (-1, edge - PAGE_W)):
        x = sign * (limit + soft * math.log1p(math.exp(min((sign * x - limit) / soft, 500))))
    return x


def _radius(a: Point, b: Point, c: Point) -> float:
    """Radius of the circle through three points: small in a sharp bend."""
    area = abs((b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])) / 2
    return math.dist(a, b) * math.dist(b, c) * math.dist(a, c) / (4 * area) if area > 1e-6 else math.inf


def _tightest(line: list[Point]) -> float:
    """Radius of the sharpest bend in a line, its ends aside."""
    return min((_radius(line[k - 2], line[k], line[k + 2]) for k in range(5, len(line) - 5)), default=math.inf)


def _flow(rng: random.Random, style, route: list[Point], turn: bool = False) -> Lines:
    """Lines in the given style along the route, never twice the same; turn = upside down."""
    points = [(x + rng.uniform(-0.03, 0.03), y + rng.uniform(-0.015, 0.015)) for x, y in route]
    if turn:
        points = [(1 - x, 0.95 - y) for x, y in points]  # the space between the puzzles is a bit below the middle
    lines = style(rng, _spine([(x * PAGE_W, y * PAGE_H) for x, y in points]))
    lines = [[(_inside(x), y) for x, y in line] for line in lines]
    for _ in range(200):  # round off all the lines together until no bend is too sharp
        if min(map(_tightest, lines)) >= BEND:
            break
        lines = [[line[0], *(((a[0] + 2 * b[0] + c[0]) / 4, (a[1] + 2 * b[1] + c[1]) / 4)
                             for a, b, c in zip(line, line[1:], line[2:])), line[-1]] for line in lines]
    if style is _wind:
        lines = [[(_inside(x), y) for x, y in curled] for line in lines for curled in _curl(rng, line)]
    return Lines(lines)


# ---- composing the pages ------------------------------------------------------------

class _Deck:
    """Deals its cards in random order, all of them before any comes again, and equal ones not too soon."""

    def __init__(self, cards: list, rng: random.Random, apart: int = 1):
        self.cards, self.rng, self.apart = cards, rng, apart
        self.left, self.last = [], []

    def deal(self):
        if not self.left:
            self.left = self.rng.sample(self.cards, len(self.cards))
        card = next((c for c in self.left if c not in self.last), self.left[0])
        self.left.remove(card)
        self.last = [*self.last, card][-self.apart:]
        return card


def _spots(page: PuzzlePage, number: int) -> list[Point]:
    """Where the two symbols go: next to the middle of a puzzle each, on the side with more room."""
    grids = page.grids(number)
    heights = (0.5,) if len(grids) == 2 else (0.75, 0.25)  # both next to a puzzle that is alone
    spots = []
    for x, y, side in grids:
        x0, x1 = (EDGE, x) if x > PAGE_W - x - side else (x + side, PAGE_W - EDGE)
        spots += [((x0 + x1) / 2, y + side * height) for height in heights]
    return spots


def decorate(pages: list[Page], seed: int | str) -> None:
    """Give the pages their decoration. Colouring and solution pages stay plain."""
    rng = random.Random(f"{seed}:decoration")
    main, other = _Deck(MAIN, rng, 2), _Deck(OTHERS, rng, 6)
    styles, routes = _Deck(STYLES, rng), _Deck(ROUTES, rng)
    low = [(0.06, 0.12), (0.35, 0.17), (0.7, 0.07), (0.94, 0.13)]
    for number, page in enumerate(pages, start=1):
        x0, _, x1, _ = content_box(number)
        if isinstance(page, TitlePage):
            page.decoration = [_flow(rng, _silk, [(0.06, 0.40), (0.33, 0.46), (0.67, 0.36), (0.94, 0.43)]),
                               Symbol(EMBLEM, (x0 + x1) / 2, 29 * mm, 40 * mm, grey=MAIN_GREY)]
        elif isinstance(page, (IntroPage, BlankPage)):
            page.decoration = [_flow(rng, rng.choice((_silk, _braid)), low)]
            if number == len(pages):  # the back cover
                page.decoration.append(Symbol(EMBLEM, (x0 + x1) / 2, PAGE_H * 0.53, 80 * mm, grey=MAIN_GREY))
        elif isinstance(page, PuzzlePage):
            names = [(main.deal(), MAIN_GREY), (other.deal(), SYMBOL_GREY)]
            rng.shuffle(names)
            symbols = [Symbol(name, *spot, SIZES[name] * mm, grey)
                       for (name, grey), spot in zip(names, _spots(page, number))]
            page.decoration = [_flow(rng, styles.deal(), routes.deal(), turn=rng.random() < 0.5), *symbols]
