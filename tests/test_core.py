import pytest

from sudoku_book import cli
from sudoku_book.bank import Record
from sudoku_book.book import (Config, Picked, Section, build_pages, load_config,
                              puzzles_to_fill, spare_pages)
from sudoku_book.grader import grade, technique_level
from sudoku_book.imposition import booklet_sides, padded_count
from sudoku_book.layout import (BlankPage, IntroPage, Options, PuzzlePage,
                                SolutionsPage, TitlePage)
from sudoku_book.solver import solve, to_string, unique_solution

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

def _book(counts, intro_page=True, solutions=False, marked=False):
    sections = [Section("Easy", 1.2, 1.2, n) for n in counts]
    cfg = Config("Sudoku", "", "t", 1, False, intro_page, solutions, Options(), sections)
    pick = Picked(Record("h", EASY, 1.2, "easy"), EASY_SOLUTION, 0, 0.0, "x")
    pages, _ = build_pages(cfg, [(s, [pick] * s.count) for s in sections], marked=marked)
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

def _build(counts, tmp_path, monkeypatch, capsys, *flags):
    """Run `build` on fake puzzles; return what it prints after the progress lines."""
    pick = Picked(Record("h", EASY, 1.2, "easy"), EASY_SOLUTION, 0, 0.0, "x")
    monkeypatch.setattr(cli, "select_section", lambda cfg, sec, data, skip: [pick] * sec.count)
    config = tmp_path / "book.toml"
    config.write_text('output = "vol1"\nintro_page = false\n' + "".join(
        f'[[section]]\nname = "Easy"\nrating = [1.2, 1.2]\ncount = {n}\n' for n in counts))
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
           "    add 1 to each odd section\n"),
    ([45, 60], "105 puzzles, 56 A5 pages = 14 A4 sheets, printed double-sided\n"
               "  hint: blank space left\n"
               "    add 1 to each odd section\n"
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
