"""Saddle-stitch booklet imposition (A4 sheets folded to A5 pages)."""

from __future__ import annotations


def padded_count(pages: int) -> int:
    """Page count rounded up to a multiple of 4 (one folded sheet = 4 pages)."""
    return max(4, -(-pages // 4) * 4)


def booklet_sides(pages: int) -> list[tuple[int, int]]:
    """Physical sheet sides in print order as (left, right) 1-based page numbers.

    For n pages (a multiple of 4), sheet i has front [n-2i | 2i+1] and back
    [2i+2 | n-2i-1]. Print duplex, flipping on the short edge, then fold the
    stack in half and staple on the fold.
    """
    if pages % 4:
        raise ValueError("page count must be a multiple of 4")
    sides = []
    for i in range(pages // 4):
        sides.append((pages - 2 * i, 2 * i + 1))
        sides.append((2 * i + 2, pages - 2 * i - 1))
    return sides
