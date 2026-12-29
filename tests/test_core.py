import random

import pytest
from PIL import Image, ImageDraw
from reportlab.lib.units import mm

from sudoku_book import cli, colouring, layout
from sudoku_book.activities import load_activities
from sudoku_book.bank import Record
from sudoku_book.book import (Config, Picked, Section, build_pages, load_config,
                              puzzles_to_fill, spare_pages)
from sudoku_book.decoration import BEND, ROUTES, STYLES, Lines, Symbol, _extent, _flow, _tightest, decorate
from sudoku_book.grader import grade, technique_level
from sudoku_book.imposition import booklet_sides, padded_count
from sudoku_book.layout import (Activity, ActivityPage, BlankPage, IntroPage, Options, PuzzlePage,
                                SolutionsPage, TitlePage)
from sudoku_book.solver import solve, to_string, unique_solution
from sudoku_book.symbols import BRASS, CROSSES, EMBLEM, MAIN, OTHERS, SIZES, SYMBOLS

# Classic example puzzle (needs only singles) and its solution.
EASY = "530070000600195000098000060800060003400803001700020006060000280000419005000080079"
EASY_SOLUTION = "534678912672195348198342567859761423426853791713924856961537284287419635345286179"

# A hard puzzle that singles alone cannot finish ("Platinum Blonde" style).
HARD = "000000012000000003002300400001800005060070800000009000008500000900040500470006000"


def test_imposition_8_pages():
    assert booklet_sides(8) == [(8, 1), (2, 7), (6, 3), (4, 5)]


def test_imposition_covers_every_page_once():
    for n in (4, 12, 32, 48):
        sides = booklet_sides(n)
        assert len(sides) == n // 2
        assert sorted(p for side in sides for p in side) == list(range(1, n + 1))
        # each spread pair sums to n + 1 (pages facing across the fold)
        assert all(a + b == n + 1 for a, b in sides)


def test_imposition_rejects_bad_count():
    with pytest.raises(ValueError):
        booklet_sides(10)


@pytest.mark.parametrize("pages,expected", [(1, 4), (4, 4), (5, 8), (30, 32), (32, 32)])
def test_padded_count(pages, expected):
    assert padded_count(pages) == expected


def test_solver_unique():
    assert to_string(unique_solution(EASY)) == EASY_SOLUTION


def test_solver_detects_multiple_solutions():
    # remove givens until the puzzle is no longer unique
    assert unique_solution("0" * 81) is None
    assert len(solve("0" * 81, limit=2)) == 2


def test_solver_detects_contradiction():
    bad = "55" + "0" * 79
    assert solve(bad) == []


def test_grader_easy_needs_only_singles():
    g = grade(EASY)
    assert g.solved
    assert g.level <= technique_level("naked_single")


def test_grader_hard_needs_more_than_singles():
    g = grade(HARD)
    assert g.level > technique_level("naked_single")


# Real bank puzzles whose logical path uses the named technique.
TECHNIQUE_EXAMPLES = {
    "pointing": "406003109000700400570000006100492060000607000060835001600000047005008000207900508",
    "naked_pair": "080000070001000000000370540800037600120060083004180009018029000000000100060000020",
    "x_wing": "000000000207000805080103090601000908003070600070000030000000000004020300812030749",
    "xy_wing": "800070001070000020000901000400010009005080200790000035000602000910000084600000002",
    "swordfish": "050080009001000000400072500006200400590000081002004900009140003000000700600050020",
    "xyz_wing": "300000006010530070000006510009053002003000700500870900034600000090014020600000008",
    "hidden_triple": "041000070709000005000800069000573400000104000004928000350006000900000306010000580",
}


@pytest.mark.parametrize("technique,puzzle", TECHNIQUE_EXAMPLES.items())
def test_grader_uses_technique(technique, puzzle):
    g = grade(puzzle)
    assert g.counts.get(technique, 0) >= 1
    assert g.level >= technique_level(technique)


@pytest.mark.parametrize("puzzle", [EASY, HARD, *TECHNIQUE_EXAMPLES.values()])
def test_grader_never_removes_the_solution(puzzle):
    from sudoku_book.grader import _Board, _ladder
    from sudoku_book.solver import parse

    sol = unique_solution(puzzle)
    board = _Board(parse(puzzle))
    ladder = _ladder(board)
    while not board.done():
        if not any(apply() for _, apply in ladder):
            break
        for i in range(81):
            if board.values[i]:
                assert board.values[i] == sol[i]
            else:
                assert board.cands[i] >> (sol[i] - 1) & 1


def test_technique_aliases():
    assert technique_level("singles") == technique_level("naked_single")
    with pytest.raises(ValueError):
        technique_level("magic")


# ---- page order --------------------------------------------------------------

def _book(counts, intro_page=True, solutions=False, marked=False, activities=(), seed=1, options=Options()):
    sections = [Section("Easy", 1.2, 1.2, n) for n in counts]
    cfg = Config("Sudoku", "", "t", seed, False, intro_page, solutions, options, sections)
    pick = Picked(Record("h", EASY, 1.2, "easy"), EASY_SOLUTION, 0, 0.0, "x")
    pages, _ = build_pages(cfg, [(s, [pick] * s.count) for s in sections], marked=marked,
                           activities=activities)
    return cfg, pages


def _pages(count, *args, **kwargs):
    return _book([count], *args, **kwargs)[1]


@pytest.mark.parametrize("marked", [True, False])
def test_title_warns_when_not_marked_used(marked):
    assert _pages(2, marked=marked)[0].unmarked == (not marked)


@pytest.mark.parametrize("intro_page", [True, False])
@pytest.mark.parametrize("count", [1, 2, 4, 5, 10, 12])
@pytest.mark.parametrize("solutions", [True, False])
def test_page_order(count, intro_page, solutions):
    pages = _pages(count, intro_page, solutions)
    assert len(pages) % 4 == 0
    assert isinstance(pages[0], TitlePage)
    assert isinstance(pages[1], IntroPage if intro_page else PuzzlePage)
    assert isinstance(pages[-1], BlankPage)
    content = pages[1:len(pages) - 1 - spare_pages(pages)]
    assert all(isinstance(p, (IntroPage, PuzzlePage, SolutionsPage)) for p in content)
    assert any(isinstance(p, SolutionsPage) for p in pages) == solutions


def test_solutions_mirror_puzzle_pages():
    _, pages = _book([3, 5, 7], solutions=True)
    puzzle_pages = [p for p in pages if isinstance(p, PuzzlePage)]
    solutions = [p for p in pages if isinstance(p, SolutionsPage)]
    assert [len(p.puzzle_pages) for p in solutions] == [4, 4, 1]
    assert [q for p in solutions for q in p.puzzle_pages] == puzzle_pages


def test_puzzles_fill_to_inside_back_cover():
    # title + 6 puzzle pages + back cover = 8: no spare pages
    pages = _pages(12, intro_page=False)
    assert len(pages) == 8 and spare_pages(pages) == 0
    assert isinstance(pages[-2], PuzzlePage)


@pytest.mark.parametrize("intro_page", [True, False])
@pytest.mark.parametrize("solutions", [True, False])
@pytest.mark.parametrize("counts", [[n] for n in range(1, 25)] +
                         [[3, 4], [4, 3], [5, 5], [3, 5, 7], [1, 1, 1], [20, 16], [6, 9, 2]])
def test_puzzles_to_fill(counts, intro_page, solutions):
    cfg, pages = _book(counts, intro_page, solutions)
    even = [n + n % 2 for n in counts]
    even[-1] += puzzles_to_fill(cfg, spare_pages(pages))
    _, filled = _book(even, intro_page, solutions)
    even[-1] += 1
    _, over = _book(even, intro_page, solutions)
    assert len(filled) == len(pages) < len(over)
    assert spare_pages(filled) <= (1 if solutions else 0)


@pytest.mark.parametrize("line", ["", 'name = " "\n'])
def test_section_name_is_optional(line, tmp_path):
    config = tmp_path / "book.toml"
    config.write_text(f"[[section]]\n{line}rating = [1.2, 1.2]\ncount = 2\n")
    cfg = load_config(config)
    pick = Picked(Record("h", EASY, 1.2, "easy"), EASY_SOLUTION, 0, 0.0, "x")
    pages, puzzles = build_pages(cfg, [(cfg.sections[0], [pick] * 2)])
    assert pages[1].contents == [("Puzzles 1-2", "SE 1.2-1.2", 3)]
    assert pages[2].label(puzzles[0]) == ("#1", "SE 1.2")


# ---- build output --------------------------------------------------------------

def _build(counts, tmp_path, monkeypatch, capsys, *flags, extra=""):
    """Run `build` on fake puzzles; return what it prints after the progress lines."""
    pick = Picked(Record("h", EASY, 1.2, "easy"), EASY_SOLUTION, 0, 0.0, "x")
    monkeypatch.setattr(cli, "select_section", lambda cfg, sec, data, skip: [pick] * sec.count)
    config = tmp_path / "book.toml"
    config.write_text('output = "vol1"\nintro_page = false\n' + "".join(
        f'[[section]]\nname = "Easy"\nrating = [1.2, 1.2]\ncount = {n}\n' for n in counts) + extra)
    assert cli.main(["build", str(config), "--out", str(tmp_path / "out"),
                     "--used", str(tmp_path / "used.txt"), *flags]) == 0
    return capsys.readouterr().out.split("\n\n", 1)[1]


@pytest.mark.parametrize("counts,numbers", [
    ([12], "12 puzzles, 8 A5 pages = 2 A4 sheets, printed double-sided\n"),
    ([8], "8 puzzles, 8 A5 pages = 2 A4 sheets, printed double-sided\n"
          "  hint: blank space left\n"
          "    add 4 puzzles\n"),
    ([11], "11 puzzles, 8 A5 pages = 2 A4 sheets, printed double-sided\n"
           "  hint: blank space left\n"
           "    add 1 to each section that ends half empty\n"),
    ([45, 60], "105 puzzles, 56 A5 pages = 14 A4 sheets, printed double-sided\n"
               "  hint: blank space left\n"
               "    add 1 to each section that ends half empty\n"
               "    and add 2 puzzles\n"
               "  warning: 14 sheets may be too thick to fold and staple neatly; "
               "consider splitting into volumes of max 12 sheets\n"),
])
def test_build_output(counts, numbers, tmp_path, monkeypatch, capsys):
    assert _build(counts, tmp_path, monkeypatch, capsys) == (
        numbers + "\npuzzles not marked as used (run again with --mark-used once you print it, "
        "so later books skip them)\n\nprint double-sided, flip on short edge\n")
    assert not (tmp_path / "used.txt").exists()
    assert {p.name for p in (tmp_path / "out").iterdir()} == {"print_vol1.pdf", "preview_vol1.pdf"}


@pytest.mark.parametrize("flags", [[], ["--mark-used"]])
def test_only_preview_warns_against_printing(flags, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("reportlab.rl_config.pageCompression", 0)  # keep the text searchable
    _build([12], tmp_path, monkeypatch, capsys, *flags)
    warning = b"PREVIEW: NOT FOR PRINTING"
    assert (tmp_path / "out" / "preview_vol1.pdf").read_bytes().count(warning) == 1
    assert warning not in (tmp_path / "out" / "print_vol1.pdf").read_bytes()


def test_build_output_mark_used(tmp_path, monkeypatch, capsys):
    out = _build([12], tmp_path, monkeypatch, capsys, "--mark-used")
    assert "\n\n12 puzzles marked as used in used.txt\n\nprint double-sided" in out
    assert (tmp_path / "used.txt").exists()


# ---- activities ----------------------------------------------------------------

class _Fake(Activity):
    def __init__(self, fits_half=False):
        self.fits_half = fits_half


def _placed(pages):
    """All activities in the book, in page order."""
    found = [getattr(p, "filler", None) or getattr(p, "activity", None) for p in pages]
    return [a for a in found if a]


@pytest.mark.parametrize("counts", [[12], [5, 7], [3, 4, 9]])
@pytest.mark.parametrize("number", [1, 3, 6, 20])
@pytest.mark.parametrize("fits_half", [True, False])
def test_every_activity_is_placed_once(counts, number, fits_half):
    activities = [_Fake(fits_half) for _ in range(number)]
    _, pages = _book(counts, solutions=True, activities=activities)
    assert len(pages) % 4 == 0
    assert sorted(map(id, _placed(pages))) == sorted(map(id, activities))


def test_only_fitting_activities_fill_half_pages():
    big, small = _Fake(), _Fake(fits_half=True)
    _, pages = _book([3, 5], activities=[big, small])
    first, second = [p for p in pages if isinstance(p, PuzzlePage) and len(p.puzzles) == 1]
    assert first.filler is small and not first.half_empty
    assert second.filler is None and second.half_empty
    assert [p.activity for p in pages if isinstance(p, ActivityPage)] == [big]


@pytest.mark.parametrize("seed", range(20))
def test_activity_pages_are_not_adjacent(seed):
    _, pages = _book([12], intro_page=False, activities=[_Fake() for _ in range(6)], seed=seed)
    kinds = [isinstance(p, ActivityPage) for p in pages]
    assert sum(kinds) == 6
    assert not any(a and b for a, b in zip(kinds, kinds[1:]))


def test_activity_places_depend_only_on_seed():
    def places(seed):
        _, pages = _book([40], activities=[_Fake() for _ in range(4)], seed=seed)
        return [n for n, p in enumerate(pages) if isinstance(p, ActivityPage)]

    assert places(1) == places(1)
    assert len({tuple(places(seed)) for seed in range(10)}) > 1


@pytest.mark.parametrize("seed", range(5))
def test_contents_and_solutions_with_activities(seed):
    _, pages = _book([5, 8, 6], solutions=True, seed=seed,
                     activities=[_Fake(fits_half=k % 2 == 0) for k in range(6)])
    puzzle_pages = [p for p in pages if isinstance(p, PuzzlePage)]
    solutions = [p for p in pages if isinstance(p, SolutionsPage)]
    assert [q for p in solutions for q in p.puzzle_pages] == puzzle_pages
    starts = [start for _, _, start in pages[1].contents]
    assert [pages[n - 1].puzzles[0].number for n in starts[:3]] == [1, 6, 14]
    assert pages[starts[3] - 1] is solutions[0]


def _decorated(counts, seed=1, **kwargs):
    pages = _book(counts, seed=seed, **kwargs)[1]
    decorate(pages, seed)
    return pages


def test_decoration_draws_every_symbol_and_style(tmp_path):
    assert set(MAIN + OTHERS) == set(SYMBOLS)
    pages = _decorated([120])
    names = [item.name for page in pages for item in page.decoration if isinstance(item, Symbol)]
    assert set(names) == set(SYMBOLS)
    crosses, hearts, brass = (sum(n in kind for n in names) for kind in (CROSSES, ("heart", "heart and cross"), BRASS))
    assert crosses > hearts > brass
    layout.render_reading(pages, tmp_path / "a.pdf", "")
    layout.render_booklet(pages, tmp_path / "b.pdf", "")


def test_symbols_take_up_about_as_much_room_as_the_crucifix():
    assert set(SIZES) == set(SYMBOLS)
    drawn = {name: ((x1 - x0) * SIZES[name] / 100, (y1 - y0) * SIZES[name] / 100)  # in mm
             for name in SYMBOLS for x0, y0, x1, y1 in [_extent(name)]}
    wide, tall = drawn["wooden cross"]
    for name, (w, h) in drawn.items():
        assert w < wide + 3 and h < tall + 0.2, name
        assert w > wide - 3 or h > tall - 7, name
    assert all(abs(drawn[name][1] - tall) < 0.2 for name in CROSSES)


@pytest.mark.parametrize("seed", range(5))
@pytest.mark.parametrize("stagger", [True, False])
def test_two_symbols_beside_the_middle_of_a_puzzle_on_the_side_with_more_room(seed, stagger):
    for number, page in enumerate(_decorated([21, 40], seed, options=Options(stagger=stagger)), start=1):
        if not isinstance(page, PuzzlePage):
            continue
        a, b = symbols = [item for item in page.decoration if isinstance(item, Symbol)]
        assert (a.name in MAIN) != (b.name in MAIN)
        # half the width and height of what is drawn
        half = [[(high - low) * s.size / 200 for low, high in zip(_extent(s.name)[:2], _extent(s.name)[2:])] for s in symbols]
        assert a.y - half[0][1] >= b.y + half[1][1]  # apart, the first one higher
        grids = page.grids(number)
        heights = (0.5, 0.5) if len(grids) == 2 else (0.75, 0.25)
        for s, (r, up), height, (x, y, side) in zip(symbols, half, heights, grids if len(grids) == 2 else grids * 2):
            assert y <= s.y - up and s.y + up <= y + side
            assert s.y == pytest.approx(y + side * height)
            left = x > layout.PAGE_W - x - side
            assert r < s.x < x - r if left else x + side + r < s.x < layout.PAGE_W - r


@pytest.mark.parametrize("seed", range(5))
def test_decoration_lines_stay_off_the_fold(seed):
    for page in _decorated([40], seed):
        for item in page.decoration:
            if isinstance(item, Lines):
                assert all(4 * mm < x < layout.PAGE_W - 4 * mm for line in item.lines for x, _ in line)


def test_both_covers_have_the_emblem_inside_the_page():
    pages = _decorated([20])
    assert not any(isinstance(item, Symbol) for page in pages[1:-1] if isinstance(page, BlankPage) for item in page.decoration)
    for page in (pages[0], pages[-1]):
        symbol, = [item for item in page.decoration if isinstance(item, Symbol)]
        assert symbol.name == EMBLEM
        assert symbol.size / 2 < symbol.x < layout.PAGE_W - symbol.size / 2
        assert symbol.size / 2 < symbol.y < layout.PAGE_H - symbol.size / 2


def test_decoration_depends_only_on_seed():
    def look(seed):
        return [page.decoration for page in _decorated([20], seed)]

    assert look(1) == look(1) != look(2)
    pages = _decorated([20], solutions=True, activities=[Activity()])
    assert not any(p.decoration for p in pages if isinstance(p, (ActivityPage, SolutionsPage)))


@pytest.mark.parametrize("style", sorted(set(STYLES), key=lambda s: s.__name__))
def test_decoration_lines_pass_the_roomy_sides_without_sharp_corners(style, monkeypatch):
    monkeypatch.setattr("sudoku_book.decoration._curl", lambda rng, line: [line])  # curls are meant to be tight
    rng = random.Random(1)
    for route in ROUTES * 10:
        lines = _flow(rng, style, route, turn=rng.random() < 0.5).lines
        assert min(map(_tightest, lines)) >= BEND
        for x, y in (point for line in lines for point in line):
            if not 0.35 < y / layout.PAGE_H < 0.62:  # beside a puzzle: left of the upper one, right of the lower one
                assert (x < layout.PAGE_W / 2) == (y > layout.PAGE_H / 2)


@pytest.mark.parametrize("line,expected", [("", False), ("decoration = true\n", True)])
def test_decoration_is_off_by_default(line, expected, tmp_path):
    path = tmp_path / "t.toml"
    path.write_text(line + "[[section]]\nrating = [1.2, 1.2]\ncount = 2\n")
    assert load_config(path).decoration is expected


def _image(path, size=(300, 200), box=(50, 50, 249, 149)):
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGBA", size, (0, 0, 0, 0))  # transparent, with one black outline
    ImageDraw.Draw(img).rectangle(box, outline="black", width=3)
    img.save(path)


def test_colouring_image_is_trimmed_on_white(tmp_path):
    _image(tmp_path / "a.png")
    img = colouring.ColouringImage(tmp_path / "a.png").image
    assert (img.mode, img.size) == ("L", (200, 100))
    assert (img.getpixel((0, 0)), img.getpixel((100, 50))) == (0, 255)


@pytest.mark.parametrize("folder,box,fits", [
    ("simple", (0, 0, 250, 100), True),
    ("medium", (0, 0, 250, 100), True),
    ("detailed", (0, 0, 250, 100), False),
    ("biblical", (0, 0, 250, 100), True),
    ("biblical/detailed", (0, 0, 250, 100), False),
    ("medium", (0, 0, 100, 190), False),
])
def test_which_images_fit_half_a_page(folder, box, fits, tmp_path):
    path = tmp_path / folder / "a.png"
    _image(path, box=box)
    assert colouring.ColouringImage(path).fits_half == fits


def test_folder_includes_its_subfolders(tmp_path):
    _image(tmp_path / "colouring" / "nature" / "a.png")
    _image(tmp_path / "colouring" / "nature" / "medium" / "b.png", box=(0, 0, 90, 90))
    _image(tmp_path / "colouring" / "nature" / "detailed" / "c.png", box=(0, 0, 80, 80))
    _image(tmp_path / "colouring" / "church" / "d.png", box=(0, 0, 70, 70))

    def names(*wanted):
        entries = [{"folder": folder, "count": count} for folder, count in wanted]
        return sorted(a.path.name for a in colouring.load(entries, random.Random(1), tmp_path, set()))

    assert names(("nature", 3)) == ["a.png", "b.png", "c.png"]
    assert names(("nature/detailed", 1)) == ["c.png"]
    # the subfolder gets its image first, whatever the order, and none comes twice
    assert names(("nature", 2), ("nature/medium", 1)) == ["a.png", "b.png", "c.png"]
    with pytest.raises(ValueError, match="3 nature images wanted besides those already chosen, but .* has 2"):
        names(("nature", 3), ("nature/medium", 1))
    with pytest.raises(ValueError, match="folders in .* are: church, nature, nature/detailed, nature/medium$"):
        names(("medium", 1))


def test_shrinking_an_image_keeps_what_is_printed(tmp_path):
    path = tmp_path / "a.png"
    Image.effect_noise((400, 300), 80).save(path)
    size, printed = path.stat().st_size, colouring.ColouringImage(path).image
    colouring.shrink(path)
    assert path.stat().st_size < size * 0.6
    assert colouring.ColouringImage(path).image.tobytes() == printed.tobytes()
    small = path.read_bytes()
    colouring.shrink(path)  # nothing left to gain
    assert path.read_bytes() == small


def test_colouring_images_are_picked_by_seed_without_repeats(tmp_path):
    for k in range(6):
        _image(tmp_path / "colouring" / "simple" / f"{k}.png", box=(0, 0, 200 + k, 100))
    entries = {"colouring_images": [{"folder": "simple", "count": 2}, {"folder": "simple", "count": 2}]}

    def names(seed):
        return [a.path.name for a in load_activities(entries, seed, tmp_path, set())]

    assert len(set(names(1))) == 4
    assert names(1) == names(1)
    assert len({tuple(names(seed)) for seed in range(10)}) > 1


def test_colouring_images_can_be_named(tmp_path):
    folder = tmp_path / "colouring" / "simple"
    for k in range(4):
        _image(folder / f"{k}.png", box=(0, 0, 200 + k, 100))
    named = {"files": ["simple/2", "simple/0.png", "simple/2.png"]}
    skip = {colouring._image_id(folder / "0.png")}  # used before, but asked for by name

    def names(*entries):
        return [a.path.name for a in colouring.load(list(entries), random.Random(1), tmp_path, skip)]

    assert names(named) == ["2.png", "0.png"]
    assert sorted(names({"folder": "simple", "count": 2}, named)) == ["0.png", "1.png", "2.png", "3.png"]
    with pytest.raises(ValueError, match="3 simple images wanted besides those already chosen, but .* has 2"):
        names(named, {"folder": "simple", "count": 3})


@pytest.mark.parametrize("entry,message", [
    ({"folder": "tiny", "count": 1}, "folder is 'tiny', but the folders in .* are: medium, simple"),
    ({"count": 1}, "each entry needs either files = .* or both folder and count"),
    ({"files": ["simple/a"], "count": 1}, "each entry needs either"),
    ({"files": "simple/a"}, "each entry needs either"),
    ({"files": ["simple/b"]}, "there is no image 'simple/b' in "),
    ({"folder": "simple", "count": 3}, "3 simple images wanted, but .* has 1"),
    ({"folder": "medium", "count": 1}, "1 medium images wanted, but .* has 0"),
])
def test_colouring_errors(entry, message, tmp_path):
    (tmp_path / "colouring" / "medium").mkdir(parents=True)
    _image(tmp_path / "colouring" / "simple" / "a.png")
    with pytest.raises(ValueError, match=message):
        colouring.load([entry], random.Random(1), tmp_path, set())


def test_unreadable_image_is_reported(tmp_path):
    (tmp_path / "a.png").write_text("not an image")
    with pytest.raises(ValueError, match="cannot read this image"):
        colouring.ColouringImage(tmp_path / "a.png")


def test_build_with_colouring_images(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    for k in range(3):
        _image(tmp_path / "colouring" / "simple" / f"{k}.png", box=(0, 0, 200 + k, 100))
    # 11 puzzles: one image fills the odd half page, two get their own; no hint about it
    out = _build([11], tmp_path, monkeypatch, capsys,
                 extra='[[colouring_images]]\nfolder = "simple"\ncount = 3\n')
    assert out.startswith("11 puzzles + 3 other activities, 12 A5 pages = 3 A4 sheets, printed double-sided\n"
                          "  hint: blank space left\n    add 4 puzzles\n\n")


def test_used_images_are_skipped(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    folder = tmp_path / "colouring" / "simple"
    for k in range(4):  # different contents, and names with spaces
        _image(folder / f"my image {k}.png", box=(0, 0, 200 + k, 100))
    extra = '[[colouring_images]]\nfolder = "simple"\ncount = 2\n'
    used = tmp_path / "used.txt"

    def images():
        return [line for line in used.read_text().splitlines() if line.startswith("image:")]

    _build([2], tmp_path, monkeypatch, capsys, extra=extra)
    assert not used.exists()  # a draft records nothing
    out = _build([2], tmp_path, monkeypatch, capsys, "--mark-used", extra=extra)
    assert "2 puzzles and 2 images marked as used in used.txt" in out
    first = images()
    assert len(first) == 2 and all("simple/my image " in line for line in first)

    # renaming does not make an image new again
    for p in list(folder.iterdir()):
        p.rename(p.with_name("renamed " + p.name))
    _build([2], tmp_path, monkeypatch, capsys, "--mark-used", extra=extra)
    assert len({line.split()[0] for line in images()}) == 4

    # all four used: stop, unless used ones are allowed
    config = tmp_path / "book.toml"
    args = ["build", str(config), "--out", str(tmp_path / "out"), "--used", str(used)]
    assert cli.main(args) == 1
    assert "2 simple images wanted" in (err := capsys.readouterr().err) and "4 already used" in err
    config.write_text("exclude_used = false\n" + config.read_text())
    assert cli.main(args) == 0
