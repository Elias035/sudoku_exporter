"""Fast bitmask backtracking solver used for solutions and uniqueness checks."""

from __future__ import annotations

ROWS = [[r * 9 + c for c in range(9)] for r in range(9)]
COLS = [[r * 9 + c for r in range(9)] for c in range(9)]
BOXES = [
    [(br * 3 + r) * 9 + bc * 3 + c for r in range(3) for c in range(3)]
    for br in range(3)
    for bc in range(3)
]
UNITS = ROWS + COLS + BOXES
CELL_UNITS = [[u for u in UNITS if i in u] for i in range(81)]
PEERS = [sorted({p for u in CELL_UNITS[i] for p in u} - {i}) for i in range(81)]
ROW_OF = [i // 9 for i in range(81)]
COL_OF = [i % 9 for i in range(81)]
BOX_OF = [(i // 27) * 3 + (i % 9) // 3 for i in range(81)]

ALL = 0x1FF  # bits 0..8 represent digits 1..9


def parse(puzzle: str) -> list[int]:
    s = puzzle.strip().replace(".", "0")
    if len(s) != 81 or not s.isdigit():
        raise ValueError(f"not an 81-digit puzzle: {puzzle!r}")
    return [int(ch) for ch in s]


def to_string(grid: list[int]) -> str:
    return "".join(str(d) for d in grid)


def solve(puzzle: str | list[int], limit: int = 2) -> list[list[int]]:
    """Return up to `limit` solutions (each a list of 81 ints)."""
    grid = parse(puzzle) if isinstance(puzzle, str) else list(puzzle)
    rows = [0] * 9
    cols = [0] * 9
    boxes = [0] * 9
    empties = []
    for i, d in enumerate(grid):
        if d:
            bit = 1 << (d - 1)
            r, c, b = ROW_OF[i], COL_OF[i], BOX_OF[i]
            if (rows[r] | cols[c] | boxes[b]) & bit:
                return []  # contradictory givens
            rows[r] |= bit
            cols[c] |= bit
            boxes[b] |= bit
        else:
            empties.append(i)

    solutions: list[list[int]] = []

    def search() -> bool:
        # choose the empty cell with the fewest candidates
        best = -1
        best_mask = 0
        best_count = 10
        for i in empties:
            if grid[i]:
                continue
            mask = ALL & ~(rows[ROW_OF[i]] | cols[COL_OF[i]] | boxes[BOX_OF[i]])
            n = mask.bit_count()
            if n < best_count:
                best, best_mask, best_count = i, mask, n
                if n <= 1:
                    break
        if best < 0:
            solutions.append(list(grid))
            return len(solutions) >= limit
        if best_count == 0:
            return False
        r, c, b = ROW_OF[best], COL_OF[best], BOX_OF[best]
        mask = best_mask
        while mask:
            bit = mask & -mask
            mask ^= bit
            grid[best] = bit.bit_length()
            rows[r] |= bit
            cols[c] |= bit
            boxes[b] |= bit
            if search():
                return True
            rows[r] ^= bit
            cols[c] ^= bit
            boxes[b] ^= bit
        grid[best] = 0
        return False

    search()
    return solutions


def unique_solution(puzzle: str | list[int]) -> list[int] | None:
    """Return the solution if the puzzle has exactly one, else None."""
    sols = solve(puzzle, limit=2)
    return sols[0] if len(sols) == 1 else None
