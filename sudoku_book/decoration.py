"""Light decoration behind the puzzles: flowing lines, and symbols, most of them from 1 Corinthians 13.

Everything is drawn as thin lines in light grey, to save ink and never compete with the digits.
`decorate` composes every page differently, at random but always the same for the same seed.
"""

from __future__ import annotations

import math
import random
import re
from dataclasses import dataclass

from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas

from .layout import PAGE_H, PAGE_W, BlankPage, IntroPage, Page, PuzzlePage, TitlePage, content_box

LINE_GREY, SYMBOL_GREY, MAIN_GREY = 0.8, 0.66, 0.52  # 0 = black, 1 = white
EDGE = 7 * mm  # symbols stay this far from the edge, which printers can't reach

APART = 50 * mm  # at least this much between the centres of two symbols

Point = tuple[float, float]

EMBLEM = "faith, hope, love"
HEART = "M50 90C22 68 8 50 8 32C8 16 20 8 30 8C40 8 47 14 50 24C53 14 60 8 70 8C80 8 92 16 92 32C92 50 78 68 50 90Z"
SMALL_HEART = "M50 71C37 61 31 53 31 46C31 39 36 36 40 36C45 36 49 39 50 43C51 39 55 36 60 36C64 36 69 39 69 46C69 53 63 61 50 71Z"
FLUKES = "M8 72L13 50L29 66Z M92 72L87 50L71 66Z"
ARMS = "M16 63C19 80 33 90 50 91C67 90 81 80 84 63"

# Symbols on a 100 x 100 square, y pointing down. Each part is a path and how to draw it:
# "shape" = outline, hiding what is behind it; "line" = just a line; a list of (path, width) =
# one outline around several thick strokes (width 0: a solid shape).
SYMBOLS: dict[str, list[tuple[str | list, str]]] = {
    "herald trumpet": [("M24 58L30 92L39 84L51 83L45 49Z", "shape"),
                       ("M4 66L62 41C74 36 80 27 84 16L98 50C87 46 77 45 66 50L7 73Z", "shape"),
                       ("M84 16C80 19 93 52 98 50", "line"), ("M4 62L9 75", "line"),
                       ("M38 66L40 80M34 72L44 70", "line")],
    "trumpet": [([("M8 42L66 42", 4), ("M60 42C80 42 80 66 60 66L28 66C12 66 12 42 28 42", 4)], "band"),
                ("M58 39C76 39 86 34 95 22L95 62C86 50 76 45 58 45Z", "shape"), ("M95 22C91 30 91 54 95 62", "line"),
                ("M31 32L38 32L38 74L31 74Z", "shape"), ("M41 32L48 32L48 74L41 74Z", "shape"), ("M51 32L58 32L58 74L51 74Z", "shape"),
                ("M34.5 32L34.5 25M44.5 32L44.5 25M54.5 32L54.5 25M31 25L38 25M41 25L48 25M51 25L58 25", "line"),
                ("M3 37L9 40L9 44L3 47Z", "shape")],
    "french horn": [([("M42 22C62 22 70 38 70 50C70 66 58 78 42 78C26 78 14 66 14 50C14 34 26 22 42 22Z", 6),
                      ("M42 22C56 22 68 18 82 10", 4)], "band"),
                    ([("M42 34C52 34 58 42 58 50C58 59 51 66 42 66C33 66 26 59 26 50C26 41 33 34 42 34Z", 4)], "band"),
                    ("M34 75C50 78 62 70 68 56L97 76C94 86 86 95 74 98C64 88 50 84 34 82Z", "shape"),
                    ("M97 76C88 78 76 88 74 98", "line"), ("M81 6L90 2L93 8L84 13Z", "shape"),
                    ("M35 44L35 56M42 43L42 57M49 44L49 56", "line")],
    "trombone": [([("M74 64L10 64C2 64 2 78 10 78L78 78C96 78 96 38 78 38L50 38", 4)], "band"),
                 ("M56 35C36 35 24 30 13 18L13 58C24 46 36 41 56 41Z", "shape"), ("M13 18C17 26 17 50 13 58", "line"),
                 ("M22 64L22 78M58 64L58 78M70 38L70 64", "line"), ("M73 60L81 57L81 71L73 68Z", "shape")],
    "tuba": [([("M48 44L48 68C48 94 88 94 88 68L88 46C88 32 70 32 70 46L70 66C70 74 60 74 60 66", 7)], "band"),
             ("M18 12C34 22 42 34 43 52L43 60L53 60L53 52C54 34 62 22 78 12Z", "shape"),
             ("M18 12C18 3 78 3 78 12C78 19 18 19 18 12Z", "shape"),
             ("M46 48L30 48", "line"), ("M22 43L30 46L30 50L22 53Z", "shape"),
             ("M76 50L82 50M76 57L82 57M76 64L82 64", "line")],
    "scroll": [("M22 18L78 18L78 82L22 82Z", "shape"),
               ("M16 10L84 10C90 10 90 22 84 22L16 22C10 22 10 10 16 10Z", "shape"),
               ("M16 78L84 78C90 78 90 90 84 90L16 90C10 90 10 78 16 78Z", "shape"),
               ("M50 30L50 48M43 36L57 36M32 56L68 56M32 63L68 63M32 70L56 70", "line")],
    "key": [([("M50 40L50 92", 7), ("M50 86L66 86M50 73L62 73", 7)], "band"),
            ("M50 6C34 6 28 18 34 26C28 34 36 46 50 44C64 46 72 34 66 26C72 18 66 6 50 6Z", "shape"),
            ("M50 14L50 36M42 22L58 22", "line")],
    "mountain": [("M46 86L72 40L98 86Z", "shape"), ("M2 86L36 22L70 86Z", "shape"),
                 ("M25 43L32 50L37 43L42 51L47 43M65 53L70 58L74 52L79 53", "line"),
                 ("M36 22L36 4M30 10L42 10", "line")],
    "bread": [("M8 72C2 44 24 28 50 28C76 28 98 44 92 72C90 80 10 80 8 72Z", "shape"),
              ("M24 58C26 48 32 42 38 40M44 58C46 46 52 40 58 38M64 58C66 48 72 44 77 43", "line")],
    "heart": [(HEART, "shape"), ("M22 32C22 25 27 21 32 21", "line")],
    "heart and cross": [(HEART, "shape"), ("M46 32L54 32L54 41L64 41L64 49L54 49L54 68L46 68L46 49L36 49L36 41L46 41Z", "line")],
    "dove": [("M66 48C78 48 88 51 98 58L88 60L92 66L81 63L80 69C72 65 66 60 62 54Z", "shape"),
             ("M40 38C37 28 38 16 47 5L50 14L58 8L57 18L64 16C63 25 57 34 50 41Z", "shape"),
             ("M13 42C14 34 21 30 28 33C32 35 37 38 44 39C54 40 64 43 71 50C66 58 56 64 44 63C32 61 25 54 23 48C21 45 17 44 13 42Z", "shape"),
             ("M37 47C40 35 51 25 70 22C79 20 87 21 95 24C93 27 90 29 88 31L92 34C88 37 85 38 82 39L85 43C81 45 77 46 73 46C66 53 53 57 44 54C38 52 36 50 37 47Z", "shape"),
             ("M88 31C77 30 68 32 60 36M82 39C74 38 67 40 60 42", "line"), ("M21 38L21.500 38", "line"),
             ("M13 42C9 49 7 55 8 64M11 46C6 42 3 44 2 47C6 49 9 48 11 46ZM9 51C13 48 17 50 18 53C14 55 11 54 9 51ZM8 57C4 53 1 55 0 58C4 60 6 59 8 57Z", "line")],
    "candle": [("M76 74C90 70 94 88 76 88", "line"),
               ("M14 72C18 88 30 94 50 94C70 94 82 88 86 72C72 78 28 78 14 72Z", "shape"),
               ("M38 34L62 34L62 74C56 77 44 77 38 74Z", "shape"), ("M50 34L50 28M50 46L50 64M44 52L56 52", "line"),
               ("M50 4C58 14 60 20 56 25C53 29 47 29 44 25C40 20 42 14 50 4Z", "shape")],
    "shield": [("M50 4C62 12 76 15 90 15C92 50 80 80 50 96C20 80 8 50 10 15C24 15 38 12 50 4Z", "shape"),
               ("M45 24L55 24L55 40L70 40L70 50L55 50L55 78L45 78L45 50L30 50L30 40L45 40Z", "line")],
    "sprout": [("M50 88C50 70 49 56 50 40", "line"),
               ("M50 58C34 58 20 48 16 28C36 28 50 38 50 58Z", "shape"), ("M50 42C50 24 64 12 86 10C86 32 72 44 50 42Z", "shape"),
               ("M50 58C42 48 34 40 26 35M50 42C58 32 66 24 76 18", "line"), ("M22 88C32 80 68 80 78 88Z", "shape")],
    "mirror": [([("M50 66L50 92", 8)], "band"),
               ("M50 4C70 4 80 18 80 36C80 54 68 68 50 68C32 68 20 54 20 36C20 18 30 4 50 4Z", "shape"),
               ("M50 11C65 11 73 22 73 36C73 50 64 61 50 61C36 61 27 50 27 36C27 22 35 11 50 11Z", "line"),
               ("M34 38L48 20M37 47L60 18M56 48L65 36", "line")],
    "cross": [("M41 4L59 4L59 27L82 27L82 45L59 45L59 96L41 96L41 45L18 45L18 27L41 27Z", "shape"),
              ("M46 9L54 9L54 32L77 32L77 40L54 40L54 91L46 91L46 40L23 40L23 32L46 32Z", "line")],
    "anchor": [([("M50 24L50 88M30 32L70 32", 7), (ARMS, 7), (FLUKES, 0),
                 ("M50 6C41 6 41 21 50 21C59 21 59 6 50 6Z", 4)], "band")],
    # the old emblem of 1 Cor 13:13 in one: a cross for faith, an anchor for hope, a heart for love
    EMBLEM: [([("M50 6L50 88M29 23L71 23", 7), (ARMS, 7), (FLUKES, 0)], "band"), (SMALL_HEART, "shape")],
    "rubber boot": [("M30 8L64 8L64 56C70 66 92 66 94 80L94 88L30 88C27 60 31 34 30 8Z", "shape"),
                    ("M28 86L96 86L96 95L64 95L62 91L50 91L48 95L28 95Z", "shape"),
                    ("M30 18L64 18M56 28L56 54C58 62 64 67 72 70", "line"), ("M78 70C74 74 73 80 74 86", "line")],
}

MAIN = ["cross", "anchor", "heart", EMBLEM, "heart and cross"]  # verse 13: more often, larger and darker
CHAPTER = ["herald trumpet", "french horn", "trombone", "trumpet", "tuba",  # v. 1, sounding brass
           "scroll", "key", "mountain", "bread", "dove", "candle", "shield", "sprout", "mirror"]
PERSONAL = ["rubber boot"]  # not from the chapter, just for fun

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


@dataclass
class Symbol:
    name: str
    x: float  # centre
    y: float
    size: float
    tilt: float = 0  # degrees
    grey: float = SYMBOL_GREY

    def draw(self, c: Canvas) -> None:
        c.saveState()
        c.translate(self.x, self.y)
        c.rotate(self.tilt)
        c.scale(self.size / 100, -self.size / 100)
        c.translate(-50, -50)
        c.setLineJoin(1)
        c.setLineCap(1)
        w = 0.9 * 100 / self.size
        for halo in (True, False):  # first all in white and wider, to keep other lines at a distance
            ink, extra = (1, 7) if halo else (self.grey, 0)
            for d, kind in SYMBOLS[self.name]:
                parts = d if kind == "band" else [(d, 0)]
                for grey, edge in ((ink, 2 * w + extra), (1, 0)) if kind == "band" else ((ink, w + extra),):
                    c.setStrokeGray(grey)
                    c.setFillGray(grey if kind == "band" else 1)
                    for part, width in parts:
                        c.setLineWidth(width + edge)
                        c.drawPath(_path(c, part), stroke=int(width + edge > 0),
                                   fill=int(kind != "line" and width == 0))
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
        c.setLineWidth(0.4)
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

# where lines can run, as fractions of the page; also used mirrored and upside down
ROUTES = [
    [(0.12, 0.92), (0.14, 0.72), (0.30, 0.52), (0.70, 0.47), (0.86, 0.28), (0.88, 0.07)],  # winding past both puzzles
    [(0.10, 0.90), (0.17, 0.70), (0.09, 0.50), (0.17, 0.30), (0.10, 0.08)],  # down one side
    [(0.06, 0.62), (0.18, 0.47), (0.50, 0.50), (0.82, 0.45), (0.94, 0.60)],  # through the middle
    [(0.12, 0.60), (0.10, 0.30), (0.25, 0.06), (0.60, 0.05), (0.92, 0.12)],  # around a lower corner
    [(0.07, 0.20), (0.15, 0.42), (0.45, 0.50), (0.80, 0.60), (0.90, 0.88)],  # rising across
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


def _beside(spine: list[Point], offset) -> list[Point]:
    """The spine shifted sideways by offset(t), with t running from 0 to 1."""
    last, line = len(spine) - 1, []
    for k, (x, y) in enumerate(spine):
        (x0, y0), (x1, y1) = spine[max(k - 1, 0)], spine[min(k + 1, last)]
        length = math.hypot(x1 - x0, y1 - y0) or 1
        off = offset(k / last)
        line.append((x - (y1 - y0) / length * off, y + (x1 - x0) / length * off))
    return line


def _silk(rng: random.Random, spine: list[Point]) -> list[list[Point]]:
    """A ribbon that seems to twist, tapering at both ends."""
    n, width, phase = rng.randint(7, 11), rng.uniform(15, 27) * mm, rng.uniform(0, 6.3)
    twist, sway, fold = rng.uniform(2, 8), rng.uniform(3, 9), rng.uniform(0.8, 2.2)
    return [_beside(spine, lambda t, a=2 * s / (n - 1) - 1: width / 2 * math.sin(math.pi * t) ** 0.6 * (
        a * math.cos(phase + twist * t) + 0.45 * math.sin(phase + sway * t + fold * a))) for s in range(n)]


def _braid(rng: random.Random, spine: list[Point]) -> list[list[Point]]:
    """Two or three narrow bands winding around each other."""
    bands, width, phase, turns = rng.choice((2, 3)), rng.uniform(8, 13) * mm, rng.uniform(0, 6.3), rng.uniform(9, 15)
    return [_beside(spine, lambda t, b=b, s=s: math.sin(math.pi * t) ** 0.5 * (
        width / 2 * math.sin(phase + turns * t + 2 * math.pi * b / bands) + s * 0.9 * mm))
        for b in range(bands) for s in (-1, 0, 1)]


def _water(rng: random.Random, spine: list[Point]) -> list[list[Point]]:
    """Waves side by side, each a little behind the last, starting and ending unevenly."""
    n, gap, phase = rng.randint(4, 7), rng.uniform(2.2, 3.4) * mm, rng.uniform(0, 6.3)
    height, count, lag = rng.uniform(1.5, 3) * mm, rng.uniform(22, 36), rng.uniform(0.4, 1.1)
    lines = []
    for s in range(n):
        line = _beside(spine, lambda t, s=s: (s - (n - 1) / 2) * gap + height * math.sin(phase + count * t + lag * s))
        lines.append(line[rng.randint(0, len(line) // 4):len(line) - rng.randint(0, len(line) // 4)])
    return lines


def _wind(rng: random.Random, spine: list[Point]) -> list[list[Point]]:
    """A few gusts along the way, each curling up at its end."""
    lines, count = [], rng.randint(3, 4)
    for s, stop in enumerate(rng.sample(range(count), count)):  # spread the ends, so the curls stay apart
        shift, start = (s - 1.5) * rng.uniform(3, 5) * mm, rng.randint(0, len(spine) // 3)
        line = _beside(spine, lambda t: shift * (0.4 + t))[start:len(spine) - 1 - stop * len(spine) // 8]
        (x0, y0), (x1, y1) = line[-2:]
        heading, side = math.atan2(y1 - y0, x1 - x0), rng.choice((-1, 1))
        radius, turns = rng.uniform(3.5, 5.5) * mm, rng.uniform(1.1, 1.6)
        cx, cy = x1 - side * radius * math.sin(heading), y1 + side * radius * math.cos(heading)
        for k in range(1, 17):
            a, r = heading - side * math.pi / 2 + side * turns * 2 * math.pi * k / 16, radius * (1 - 0.75 * k / 16)
            line.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        lines.append(line)
    return lines


def _ripples(rng: random.Random, spine: list[Point]) -> list[list[Point]]:
    """Rings spreading from one point, like sound or a drop in water, each of them open somewhere."""
    cx, cy = rng.choice((spine[len(spine) // 6], spine[-len(spine) // 6]))
    lines, r = [], rng.uniform(5, 9) * mm
    for s in range(rng.randint(6, 9)):
        start, turn, phase = rng.uniform(0, 6.3), rng.uniform(3.2, 5.9), rng.uniform(0, 6.3)
        lines.append([(cx + (r + 0.6 * mm * math.sin(3 * a + phase)) * math.cos(a),
                       cy + (r + 0.6 * mm * math.sin(3 * a + phase)) * math.sin(a))
                      for a in (start + turn * k / 24 for k in range(25))])
        r += (3 + 0.6 * s) * mm
    return lines


STYLES = [_silk, _braid, _water, _wind, _ripples]


def _flow(rng: random.Random, style, route: list[Point], number: int) -> Lines:
    """Lines in the given style along the route, mirrored or not and never twice the same."""
    flip_x, flip_y = rng.random() < 0.5, route in ROUTES and rng.random() < 0.5
    points = []
    for x, y in route:
        x, y = x + rng.uniform(-0.03, 0.03), y + rng.uniform(-0.03, 0.03)
        points.append(((1 - x if flip_x else x) * PAGE_W, (1 - y if flip_y else y) * PAGE_H))
    lines = style(rng, _spine(points))
    beyond_fold = (lambda x: x < 0) if number % 2 else (lambda x: x > PAGE_W)
    if any(beyond_fold(x) for line in lines for x, _ in line):  # run off the outer edge instead
        lines = [[(PAGE_W - x, y) for x, y in line] for line in lines]
    return Lines(lines)


# ---- composing the pages ------------------------------------------------------------

class _Deck:
    """Deals its cards in random order, all of them before any comes again."""

    def __init__(self, cards: list, rng: random.Random):
        self.cards, self.rng, self.left = cards, rng, []

    def deal(self):
        if not self.left:
            self.left = self.rng.sample(self.cards, len(self.cards))
        return self.left.pop()


def _place(rng: random.Random, size: float, taken: list[tuple[float, float, float, float]],
           others: list[Symbol]) -> Point | None:
    """A free spot for a symbol, away from the others; None if there is no room."""
    spots = []
    for _ in range(300):
        x, y = (rng.uniform(EDGE + size / 2, side - EDGE - size / 2) for side in (PAGE_W, PAGE_H))
        r = size / 2 + 1.5 * mm
        if (all(x + r < x0 or x - r > x1 or y + r < y0 or y - r > y1 for x0, y0, x1, y1 in taken)
                and all(math.dist((x, y), (o.x, o.y)) > APART for o in others)):
            spots.append((x, y))
            if len(spots) == 6:
                break
    return max(spots, key=lambda s: min((math.dist(s, (o.x, o.y)) for o in others), default=0), default=None)


def decorate(pages: list[Page], seed: int | str) -> None:
    """Give the pages their decoration. Colouring and solution pages stay plain."""
    rng = random.Random(f"{seed}:decoration")
    main, other = _Deck(MAIN, rng), _Deck(CHAPTER + PERSONAL, rng)
    styles, routes = _Deck(STYLES, rng), _Deck(ROUTES, rng)
    low = [(0.06, 0.12), (0.35, 0.17), (0.7, 0.07), (0.94, 0.13)]
    for number, page in enumerate(pages, start=1):
        if isinstance(page, TitlePage):
            x0, _, x1, _ = content_box(number)
            page.decoration = [_flow(rng, _silk, [(0.06, 0.40), (0.33, 0.46), (0.67, 0.36), (0.94, 0.43)], number),
                               Symbol(EMBLEM, (x0 + x1) / 2, PAGE_H * 0.797, 18 * mm, grey=MAIN_GREY)]
        elif isinstance(page, (IntroPage, BlankPage)):
            page.decoration = [_flow(rng, rng.choice((_silk, _braid)), low, number)]
        elif isinstance(page, PuzzlePage):
            symbols: list[Symbol] = []
            for k in range(rng.choice((1, 1, 2, 2, 2, 3))):
                important = rng.random() < 0.45
                size = (rng.uniform(17, 24) if important else rng.uniform(13, 18)) * mm
                spot = _place(rng, size, page.taken(number), symbols)
                if spot:
                    symbols.append(Symbol((main if important else other).deal(), *spot, size,
                                          rng.uniform(-8, 8) if important else rng.uniform(-20, 20),
                                          MAIN_GREY if important else SYMBOL_GREY))
            page.decoration = [_flow(rng, styles.deal(), routes.deal(), number)] if rng.random() < 0.85 else []
            page.decoration += symbols
