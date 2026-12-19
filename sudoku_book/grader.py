"""Human-style grader: solves a puzzle with a ladder of logical techniques.

At every step the easiest technique that makes progress is applied, then the
search restarts from the easiest technique again. The result records the
hardest technique that was needed and a weighted step score, which gives a
finer ordering than the hardest technique alone.

Technique ratings roughly follow the Sukaku Explainer (SE) scale, so the
numbers can be compared with the bank's own ratings.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations

from .solver import BOXES, BOX_OF, COLS, PEERS, ROWS, parse

# (name, SE-like rating, label) in ladder order.
TECHNIQUES: list[tuple[str, float, str]] = [
    ("hidden_single_box", 1.2, "Hidden single (box)"),
    ("hidden_single", 1.5, "Hidden single"),
    ("naked_single", 2.3, "Naked single"),
    ("pointing", 2.6, "Pointing"),
    ("claiming", 2.8, "Claiming"),
    ("naked_pair", 3.0, "Naked pair"),
    ("x_wing", 3.2, "X-Wing"),
    ("hidden_pair", 3.4, "Hidden pair"),
    ("naked_triple", 3.6, "Naked triple"),
    ("swordfish", 3.8, "Swordfish"),
    ("hidden_triple", 4.0, "Hidden triple"),
    ("xy_wing", 4.2, "XY-Wing"),
    ("xyz_wing", 4.4, "XYZ-Wing"),
    ("naked_quad", 5.0, "Naked quad"),
    ("jellyfish", 5.2, "Jellyfish"),
    ("hidden_quad", 5.4, "Hidden quad"),
]
BEYOND = ("beyond", 6.0, "Beyond basic techniques")

LEVEL = {name: i for i, (name, _, _) in enumerate(TECHNIQUES)}
LEVEL[BEYOND[0]] = len(TECHNIQUES)
RATING = {name: r for name, r, _ in TECHNIQUES} | {BEYOND[0]: BEYOND[1]}
LABEL = {name: lbl for name, _, lbl in TECHNIQUES} | {BEYOND[0]: BEYOND[2]}

# Friendly aliases accepted in config files.
ALIASES = {
    "singles": "naked_single",
    "hidden_singles": "hidden_single",
    "locked_candidates": "claiming",
    "pairs": "hidden_pair",
    "triples": "hidden_triple",
    "wings": "xyz_wing",
    "quads": "hidden_quad",
    "any": "beyond",
}


def technique_level(name: str) -> int:
    key = ALIASES.get(name, name)
    if key not in LEVEL:
        known = ", ".join(list(LEVEL) + list(ALIASES))
        raise ValueError(f"unknown technique {name!r}; known: {known}")
    return LEVEL[key]


@dataclass
class Grade:
    solved: bool
    hardest: str
    steps: int
    score: float
    counts: dict[str, int] = field(default_factory=dict)

    @property
    def level(self) -> int:
        return LEVEL[self.hardest]

    @property
    def rating(self) -> float:
        return RATING[self.hardest]

    @property
    def label(self) -> str:
        return LABEL[self.hardest]


PEER_SETS = [frozenset(p) for p in PEERS]
LINES = ROWS + COLS
ALL_UNITS = BOXES + LINES  # boxes first so box singles are found first


class _Board:
    def __init__(self, grid: list[int]):
        self.values = list(grid)
        self.cands = [0] * 81
        for i in range(81):
            if not grid[i]:
                used = 0
                for p in PEERS[i]:
                    if grid[p]:
                        used |= 1 << (grid[p] - 1)
                self.cands[i] = 0x1FF & ~used

    def place(self, i: int, d: int) -> None:
        self.values[i] = d
        self.cands[i] = 0
        mask = ~(1 << (d - 1))
        for p in PEERS[i]:
            self.cands[p] &= mask

    def remove(self, cells, bits: int) -> bool:
        changed = False
        for i in cells:
            if self.cands[i] & bits:
                self.cands[i] &= ~bits
                changed = True
        return changed

    def done(self) -> bool:
        return all(self.values)

    def broken(self) -> bool:
        return any(not v and not c for v, c in zip(self.values, self.cands))

    # ---- singles -------------------------------------------------------
    def hidden_single(self, units) -> bool:
        cands = self.cands
        for unit in units:
            for b in range(9):
                bit = 1 << b
                where = -1
                for i in unit:
                    if cands[i] & bit:
                        if where >= 0:
                            break
                        where = i
                else:
                    if where >= 0:
                        self.place(where, b + 1)
                        return True
        return False

    def naked_single(self) -> bool:
        for i, c in enumerate(self.cands):
            if c and c & (c - 1) == 0:
                self.place(i, c.bit_length())
                return True
        return False

    # ---- intersections -------------------------------------------------
    def pointing(self) -> bool:
        for box in BOXES:
            for b in range(9):
                bit = 1 << b
                cells = [i for i in box if self.cands[i] & bit]
                if len(cells) < 2:
                    continue
                for line_of, lines in ((lambda i: i // 9, ROWS), (lambda i: i % 9, COLS)):
                    if len({line_of(i) for i in cells}) == 1:
                        line = lines[line_of(cells[0])]
                        if self.remove((i for i in line if i not in box), bit):
                            return True
        return False

    def claiming(self) -> bool:
        for line in LINES:
            for b in range(9):
                bit = 1 << b
                cells = [i for i in line if self.cands[i] & bit]
                if len(cells) < 2:
                    continue
                boxes = {BOX_OF[i] for i in cells}
                if len(boxes) == 1:
                    box = BOXES[boxes.pop()]
                    if self.remove((i for i in box if i not in line), bit):
                        return True
        return False

    # ---- subsets -------------------------------------------------------
    def naked_subset(self, n: int) -> bool:
        cands = self.cands
        for unit in ALL_UNITS:
            empty = [i for i in unit if cands[i]]
            if len(empty) <= n:
                continue
            small = [i for i in empty if cands[i].bit_count() <= n]
            for combo in combinations(small, n):
                union = 0
                for i in combo:
                    union |= cands[i]
                if union.bit_count() == n:
                    others = (i for i in empty if i not in combo)
                    if self.remove(others, union):
                        return True
        return False

    def hidden_subset(self, n: int) -> bool:
        cands = self.cands
        for unit in ALL_UNITS:
            empty = [i for i in unit if cands[i]]
            if len(empty) <= n:
                continue
            pos = {}
            for b in range(9):
                cells = frozenset(i for i in empty if cands[i] & (1 << b))
                if 2 <= len(cells) <= n:
                    pos[b] = cells
            for digits in combinations(pos, n):
                cells = frozenset().union(*(pos[b] for b in digits))
                if len(cells) == n:
                    keep = sum(1 << b for b in digits)
                    changed = False
                    for i in cells:
                        if cands[i] & ~keep:
                            cands[i] &= keep
                            changed = True
                    if changed:
                        return True
        return False

    # ---- fish ----------------------------------------------------------
    def fish(self, n: int) -> bool:
        cands = self.cands
        for b in range(9):
            bit = 1 << b
            for base, cover in ((ROWS, COLS), (COLS, ROWS)):
                spots = {}
                for bi, line in enumerate(base):
                    idx = frozenset(k for k, i in enumerate(line) if cands[i] & bit)
                    if 2 <= len(idx) <= n:
                        spots[bi] = idx
                for combo in combinations(spots, n):
                    covers = frozenset().union(*(spots[k] for k in combo))
                    if len(covers) == n:
                        targets = (
                            i
                            for ci in covers
                            for k, i in enumerate(cover[ci])
                            if k not in combo
                        )
                        if self.remove(targets, bit):
                            return True
        return False

    # ---- wings ---------------------------------------------------------
    def xy_wing(self) -> bool:
        cands = self.cands
        bivalue = [i for i in range(81) if cands[i].bit_count() == 2]
        for pivot in bivalue:
            pc = cands[pivot]
            wings = [i for i in bivalue if i in PEER_SETS[pivot] and cands[i] != pc and (cands[i] & pc).bit_count() == 1]
            for a, b in combinations(wings, 2):
                ca, cb = cands[a], cands[b]
                z = ca & cb
                if z.bit_count() != 1 or z & pc:
                    continue
                if (ca | cb) & pc != pc:
                    continue
                if self.remove(PEER_SETS[a] & PEER_SETS[b], z):
                    return True
        return False

    def xyz_wing(self) -> bool:
        cands = self.cands
        bivalue = [i for i in range(81) if cands[i].bit_count() == 2]
        for pivot in range(81):
            pc = cands[pivot]
            if pc.bit_count() != 3:
                continue
            wings = [i for i in bivalue if i in PEER_SETS[pivot] and cands[i] & pc == cands[i]]
            for a, b in combinations(wings, 2):
                ca, cb = cands[a], cands[b]
                if ca == cb or ca | cb != pc:
                    continue
                z = ca & cb
                targets = PEER_SETS[a] & PEER_SETS[b] & PEER_SETS[pivot]
                if self.remove(targets, z):
                    return True
        return False


def _ladder(board: _Board):
    return [
        ("hidden_single_box", lambda: board.hidden_single(BOXES)),
        ("hidden_single", lambda: board.hidden_single(LINES)),
        ("naked_single", board.naked_single),
        ("pointing", board.pointing),
        ("claiming", board.claiming),
        ("naked_pair", lambda: board.naked_subset(2)),
        ("x_wing", lambda: board.fish(2)),
        ("hidden_pair", lambda: board.hidden_subset(2)),
        ("naked_triple", lambda: board.naked_subset(3)),
        ("swordfish", lambda: board.fish(3)),
        ("hidden_triple", lambda: board.hidden_subset(3)),
        ("xy_wing", board.xy_wing),
        ("xyz_wing", board.xyz_wing),
        ("naked_quad", lambda: board.naked_subset(4)),
        ("jellyfish", lambda: board.fish(4)),
        ("hidden_quad", lambda: board.hidden_subset(4)),
    ]


def grade(puzzle: str | list[int]) -> Grade:
    grid = parse(puzzle) if isinstance(puzzle, str) else list(puzzle)
    board = _Board(grid)
    ladder = _ladder(board)
    counts: dict[str, int] = {}
    hardest_level = 0
    score = 0.0
    steps = 0
    while not board.done():
        for name, apply in ladder:
            if apply():
                counts[name] = counts.get(name, 0) + 1
                hardest_level = max(hardest_level, LEVEL[name])
                score += RATING[name]
                steps += 1
                break
        else:
            counts[BEYOND[0]] = 1
            return Grade(False, BEYOND[0], steps, score, counts)
        if board.broken():
            raise ValueError("puzzle became contradictory; it has no solution")
    return Grade(True, TECHNIQUES[hardest_level][0], steps, score, counts)
