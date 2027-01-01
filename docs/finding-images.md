# Finding colouring images

How to find, fetch and prepare images for `colouring/`. The folder is git-ignored; its `SOURCES.md` lists where
each image came from and its licence.

## What to look for

- **Licence:** public domain or CC0. CC BY and CC BY-SA need a credit in the booklet, which it has no place for.
- **Content:** no religious, spiritual or occult symbols other than Christian ones. Leave out mandalas, zodiac
  signs, star polygons, crescents, sun and moon faces, mythical figures, sacred trees, lotus-like flowers, and
  any sign or lettering you can't identify. If in doubt, drop it. The program can't check this.
- **Shape:** an image wider than it is tall can also fill the half page of an odd section, except `detailed` ones.
- **Size:** at least 960 px wide, better 1280 px or more. A page is 121 mm wide inside the margins, so 1280 px
  gives about 270 dpi.
- **Shading:** skip pictures that are mostly black or densely hatched, because nothing is left to colour.

| level | looks like | examples in the starter set |
|---|---|---|
| `simple` | outlines, large empty areas | `dolphin`, `deer` |
| `medium` | many small but colourable areas, some hatching | `hydrangea`, `goldfish` |
| `detailed` | fine engraving, needs a full page | `swan`, `sea-turtle` |

These three are the subfolders of `nature/`, for animals and plants. Vehicles, instruments and scenes from daily life go
in `other/`. `biblical/` holds only images that aren't tied to any one church, in
subfolders named after what they show and how they are drawn:

| folder in `biblical/` | looks like | examples |
|---|---|---|
| `symbols_simple` | one plain symbol in bold outlines | `anchor`, `dove` |
| `story_cartoon` | bold outlines, funny figures | `jonah-in-the-fish`, `prodigal-son` |
| `story_picturebook` | thin even lines, childlike faces | `lost-sheep`, `walking-on-water` |
| `story_sketched` | realistic people, little background | `peter-by-the-fire`, `zacchaeus` |
| `story_engraved` | elaborate, full scenes; the upper limit of detail | `shepherds`, `centurion` |

A new kind gets a folder of its own.

Anything clearly Catholic, Orthodox, Anglican and so on goes in `church/`: buildings, clergy, choirs, saints, church
objects. Put finely engraved images in a subfolder called `detailed`, such as `church/detailed/`, so they never
fill half a page.

## Where to look

**Bible scenes:** [CommonToAll.com](https://www.commontoall.com/all-bible-illustrations) has over 400 line drawings
of Bible stories, all CC0, mostly landscape and with few symbols to worry about. About 60 are in the collection. The
"12 Stories" set is mostly realistic (`story_sketched`); the others suit `story_picturebook` or `story_cartoon`. The page shows
small versions: replace `-640w` in an image's address with `-1920w` for the print size. Skip scenes with crescent
moons, pyramids, altars or the snake on a pole.

**Everything else:** [Wikimedia Commons](https://commons.wikimedia.org). Licences differ from file to file within a
category.

| category | contents |
|---|---|
| [Coloring pages](https://commons.wikimedia.org/wiki/Category:Coloring_pages) | US National Park Service animals and fossils (public domain, mostly landscape); old woodcuts from the "Coloring Book BCT, 2017" set |
| [PD-ScottForesman](https://commons.wikimedia.org/wiki/Category:PD-ScottForesman) | thousands of public-domain textbook drawings, named `<Subject> (PSF).png`; the best source for `medium` |
| [Line art of flowers](https://commons.wikimedia.org/wiki/Category:Line_art_of_flowers), [mammals](https://commons.wikimedia.org/wiki/Category:Line_art_of_mammals), [birds](https://commons.wikimedia.org/wiki/Category:Line_art_of_birds), [fish](https://commons.wikimedia.org/wiki/Category:Line_art_of_fish), [insects](https://commons.wikimedia.org/wiki/Category:Line_art_of_insects), [plants](https://commons.wikimedia.org/wiki/Category:Line_art_of_plants) | the same kind of drawings by subject, mixed with scans of old books |
| [The Old Old Story](https://commons.wikimedia.org/wiki/Category:The_Old_Old_Story) | outline scenes from the Bible and daily life, 1866, about 740 px wide; for `story_engraved` |

**Simple animals:** the US Geological Survey has about 20
[colouring sheets](https://www.usgs.gov/centers/werc/outreach-coloring-sheets), each marked public domain on its page,
also as [one PDF](https://www.doi.gov/sites/doi.gov/files/usgs-animals-coloring-book.508.pdf). They suit `simple` once the
frame, logo and text are gone. Render a page with `pdftoppm -r 250 -png`. Eight are in the collection.

For `church/`, search the PD-ScottForesman category for church words such as Pulpit, Vestment or Cathedral.
Look closely at church ornament: both Font drawings there have a sun-like wheel. The 1860 Bible engravings by
Schnorr von Carolsfeld are free too, but nearly all are too dark to colour.

Good leftovers, already looked at but not used: Amaryllis 1, Azalea, Dandelion, Gladiolus, Hollyhock and Flying Fish
(`medium`, `<name> (PSF).png`); also Goose, Skunk, Seal, Moose and Hedgehog, the last four rather dark.

Good-looking but not free enough: the fox, chameleon, puppy and elephant colouring pages are CC BY-SA.
The National Park Service's "Swimming On Your Back" sea otter sheets name an outside illustrator and no licence.

## Fetching

This lists the free files of one category with a download link for each:

```python
import json, sys, urllib.parse, urllib.request

query = {
    "action": "query", "format": "json",
    "generator": "categorymembers", "gcmtype": "file", "gcmlimit": 50,
    "gcmtitle": "Category:" + sys.argv[1],
    "prop": "imageinfo", "iiprop": "url|size|extmetadata", "iiurlwidth": 1280,
    "iiextmetadatafilter": "LicenseShortName",
}
if len(sys.argv) > 2:  # where the previous list stopped
    query["gcmcontinue"] = sys.argv[2]
url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(query)
request = urllib.request.Request(url, headers={"User-Agent": "colouring-image-search/1.0"})
reply = json.load(urllib.request.urlopen(request, timeout=20))
sys.stdout.reconfigure(encoding="utf-8")
for page in reply["query"]["pages"].values():
    info = page["imageinfo"][0]
    licence = info["extmetadata"].get("LicenseShortName", {}).get("value", "?")
    if licence in ("Public domain", "CC0"):
        print(page["title"], licence, f'{info["width"]}x{info["height"]}', info["thumburl"], sep=" | ")
print("next:", reply.get("continue", {}).get("gcmcontinue", "none"))
```

Save it as `list_images.py` and run `python list_images.py "Line art of flowers"`. To look up files by name
instead, replace the three `gcm...` entries and `generator` with `"titles": "File:Tulip (PSF).png|File:Iris (PSF).png"`
(at most 50).

What to know about the site:

- **Error 429** means too many requests, or an image size that isn't allowed. Wait 10-15 seconds, then leave at
  least 1 second between downloads. Never download in parallel.
- **Image sizes:** request only the standard widths 500, 960, 1280 or 1920 px
  ([full list](https://w.wiki/GHai)). `iiurlwidth` takes care of this. Full-size originals, the only
  way to get images under 960 px in full, are refused after a few in a row: leave about 40 seconds between them.
- **Text search** (`list=search`) is often overloaded and gives `cirrussearch-too-busy-error` or no results.
  Listing categories is reliable.
- **User-Agent:** the site wants one. Use a generic name without personal details.
- **SVG and GIF** files: the program reads only PNG and JPG. The `thumburl` of an SVG is already a PNG; convert a
  GIF by hand.

## Preparing

1. Look at 500 px previews first, then download only the ones you want.
2. Crop off frames, captions, logos and signatures. National Park Service sheets often have a second,
   already cropped file in the same category.
3. Look at every finished image up close for leftover text and for symbols.
4. Save it as PNG in `colouring/<folder>/` under a short name, and add a line to `colouring/SOURCES.md`.
5. Shrink it to the size and the 16 greys that a book uses, which about halves the file and prints the same:
   `python -c "from pathlib import Path; from sudoku_book.colouring import shrink; shrink(Path('colouring/nature/medium/lion.png'))"`.
   Do this before the image is used in a book: `used.txt` recognises it by its contents.

`build` converts to greyscale, puts transparent images on white and trims white borders, so those need no work.
