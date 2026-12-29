# Sudoku Book Exporter

Makes print-ready sudoku booklets from the
[Sudoku Exchange puzzle bank](https://github.com/grantm/sudoku-exchange-puzzle-bank)
(about 895,000 puzzles, public domain).

- Choose puzzles by human-style difficulty: the bank's Sukaku Explainer (SE) rating,
  plus a built-in technique grader (singles → pointing/claiming → subsets → X-Wing/Swordfish → XY/XYZ-Wing).
- A4 sheets folded in half into an A5 booklet, 2 puzzles per page, sections grouped by level.
- Cover page, optional rules and contents page on its back, numbered puzzles with labels, optional solutions,
  page numbers, and a back cover without text.
- Optional colouring images, mixed in at random places among the puzzles.
- Pages are arranged in saddle-stitch order: print, fold, staple.
- `used.txt` records printed puzzles and colouring images, so later volumes never repeat them. It is git-ignored: each user keeps their own.

## Setup

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m sudoku_book download     # ~90 MB into data/ (git-ignored)
copy book.example.toml book.toml   # your own config (git-ignored)
```

## Usage

```powershell
python -m sudoku_book stats                     # rating distribution of each bank file
python -m sudoku_book stats hard --sample 500   # also the hardest technique for a sample
python -m sudoku_book grade 8000700010700...    # grade one puzzle (81 digits, 0 = empty)
python -m sudoku_book build book.toml           # writes the PDFs to out/
python -m sudoku_book build book.toml --mark-used   # also add the puzzles and images to used.txt
python -m sudoku_book build book.toml --used D:\sudoku\used.txt --mark-used   # list kept outside the repo
```

`build` writes two files to `out/` in the current folder, or to the folder given with `--out`
(`<output>` is set in the config):

- `print_<output>.pdf`: the booklet to print
- `preview_<output>.pdf`: the same pages in reading order, for checking on screen; its title page has a red
  "PREVIEW: NOT FOR PRINTING" box, because it won't come out as an A5 booklet

The same config and seed always give the same book, as long as `used.txt` hasn't changed. After you
print a book, run it once with `--mark-used` so the next volume picks new puzzles and images. Change `seed` for a
different selection. A book built without `--mark-used` has a red "DRAFT: puzzles not marked as used"
box on its title page, so a draft print is easy to tell apart from the real copy.

If there is blank space left, `build` hints how to fill it without using more paper: add 1 to the `count`
of each section that ends with a half-empty page, then add the given number of puzzles to any section, in steps of 2.

Rebuilding a volume after marking it picks different puzzles, because it now skips its own. To get it
back exactly, rebuild with the register as it was before that volume was marked: for the first volume,
set `exclude_used = false`; for a later one, use a copy of `used.txt` cut off at that volume's `#` header.

To keep the register outside the repo, pass `--used <path>` to every `build`, not only the
`--mark-used` one. The default is `used.txt` in the current folder. The file is created if missing,
but its folder must exist.

## Config (`book.toml`)

Start from `book.example.toml`, which lists every option and the technique names. Your `book.toml` is
git-ignored, so keep a copy of the config for each volume you print if you want to rebuild it later.

| key | meaning |
|---|---|
| `title`, `subtitle` | text on the title page |
| `output` | name used in the file names: `print_<output>.pdf`, `preview_<output>.pdf` |
| `seed` | selection seed |
| `exclude_used` | skip puzzles and images listed in `used.txt` |
| `intro_page` | rules and contents on page 2; if `false`, puzzles start on page 2 |
| `solutions` | solution grids at the back, each puzzle page scaled down to a quarter page (default `false`) |
| `show_rating`, `show_technique` | what is printed next to each puzzle |
| `stagger` | stagger each page's pair, top grid to the right and bottom grid to the left, 1 square apart; solutions follow |
| `decoration` | light grey lines, and symbols mostly from 1 Corinthians 13, around the puzzles (default `false`, see below) |
| `[[section]]` `rating = [min, max]`, `count` | one difficulty level, SE range inclusive |
| `name` | optional section name, printed on its pages |
| `max_technique` / `min_technique` | optional filter by the grader's hardest technique |
| `[[colouring_images]]` `folder`, `count` | optional: this many images from one folder (see below) |

SE ratings in the bank: easy = 1.2, medium = 1.5–2.3, hard = 2.5–4.8, diabolical = 5.0–9.3.
Above about 6.6, puzzles need chains and forcing techniques.

## Colouring images

Put black-and-white PNG or JPG line art in these folders. They are git-ignored, so a fresh clone has none.
[docs/finding-images.md](docs/finding-images.md) explains where to find free images and how to fetch them.

| folder | suits |
|---|---|
| `colouring/nature/simple/` | young children: bold outlines, large areas |
| `colouring/nature/medium/` | older children and relaxed adults: many small but colourable areas |
| `colouring/nature/detailed/` | adults: fine line art |
| `colouring/other/` | older children and adults: vehicles, instruments and scenes from daily life |
| `colouring/biblical/symbols_simple/` | young children: crosses, an anchor, a dove and the like in bold outlines |
| `colouring/biblical/story_cartoon/` | young children: Bible stories in bold, funny outlines |
| `colouring/biblical/story_picturebook/` | children: Bible stories in thin, friendly lines |
| `colouring/biblical/story_sketched/` | older children and adults: realistic but open drawings of Bible stories |
| `colouring/biblical/story_engraved/` | adults: elaborate old illustrations, mostly of Bible stories |
| `colouring/church/` | churches, clergy, saints and church objects, of every level |

You can add folders of your own, for any subject: `folder` takes the name of any folder in `colouring/`.
A folder includes its subfolders: `folder = "biblical"` picks from all the Bible images,
`folder = "biblical/story_cartoon"` only from the cartoons.
Then ask for images in the config, with one entry per folder:

```toml
[[colouring_images]]
folder = "nature/medium"
count = 4
```

To choose the images yourself, list them instead, as folder and file name. You can use both kinds of entry
in one book:

```toml
[[colouring_images]]
files = ["nature/medium/lion", "biblical/story_engraved/shepherds"]
```

- `build` picks the images, unless you list them, and their places at random. The same `seed` always gives the
  same ones.
- When a section has an odd `count`, an image wider than it is tall fills the empty half page. Tall
  images, any left over, and those in a folder called `detailed` (such as `colouring/church/detailed/`)
  get a page of their own.
- `--mark-used` records the images in `used.txt`, so later volumes skip them, except images
  you list in `files`: those are always used. An image is recognised by its
  contents, so renaming or moving the file makes no difference.
- When too few unused images are left, `build` stops and says so. Add images, lower the `count`, or delete
  `image:` lines from `used.txt` to allow those images again.

## Decoration

With `decoration = true` every puzzle page gets light grey lines flowing down the page and two symbols, one beside
the middle of each puzzle. Both keep to the side with more room. The symbols and the kind and shape of the lines are
random, but the same `seed` always gives the same pages.

- **Lines:** silky ribbons, veils, braids, gusts of wind with curls, and now and then water.
- **Symbols from 1 Corinthians 13:** crosses, anchor, heart, heart with cross, and one that joins all three stand for
  faith, hope and love (v. 13). One of these is on every page, a little darker, and half of the time it is a
  cross. Others are brass instruments (v. 1), scroll, key and mountain (v. 2), bread and fish (v. 3), dove (v. 4),
  candle (v. 6), and shield and sprouts (v. 7).
- **Other biblical symbols:** lamb, open Bible, fish, boat, lighthouse, palm branch, Jesus on a donkey, basin and towel,
  bread and cup, crown of thorns, Jesus carrying the cross, three crosses and empty tomb.
- **Personal symbols:** a rubber boot, with or without a herring in it.

The title page and the back cover have the joined symbol, large, and a ribbon. The contents page and blank pages have
only lines; colouring and solution pages stay plain.

It is all thin grey lines, to save ink. To add a symbol, draw it in `SYMBOLS` in `sudoku_book/symbols.py` and put its name
in one of the lists below them and its size in `SIZES`. A name listed twice comes twice as often.

## Printing

1. Print `out/print_<output>.pdf` on A4, **double-sided, flip on short edge**, at 100 % scale (not "fit to page").
2. Keep the sheets in order, fold the stack in half and staple on the fold. The small marks at the
   top and bottom edges show where the fold goes.
3. `out/preview_<output>.pdf` holds the same pages as single A5 pages in reading order, for checking on screen.

Up to about 12 sheets (48 pages) fold and staple neatly; `build` warns above that.

## Development

```powershell
pytest
```

To add another kind of activity (mazes, word searches, ...), write a module like `colouring.py` and add its
config key to `LOADERS` in `activities.py`. Placing it in the book then works the same way.

Code lives in `sudoku_book/`:

| file | contents |
|---|---|
| `bank.py` | bank access |
| `solver.py` | backtracking solver |
| `grader.py` | technique grader |
| `activities.py` | list of activities other than sudokus |
| `colouring.py` | colouring images |
| `layout.py` | page drawing |
| `decoration.py` | lines and symbols around the puzzles |
| `symbols.py` | drawings of the symbols, and how often each comes |
| `imposition.py` | booklet page order |
| `book.py` | config and selection |
| `cli.py` | command line |
