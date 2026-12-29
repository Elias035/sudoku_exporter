"""Colouring images, picked from the folders inside colouring/: nature/medium, biblical, ..."""

from __future__ import annotations

import collections
import hashlib
import io
import random
from pathlib import Path

from PIL import Image, ImageOps
from reportlab.lib.units import inch
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from .layout import PAGE_H, PAGE_W, Activity

FOLDER = "colouring"
FINE = "detailed"  # images directly in a folder of this name need a full page
SUFFIXES = {".png", ".jpg", ".jpeg"}
DPI = 300
STEP = 17  # between greys: 16 of them are plenty for line art, and take half the space of 256
WHITE = 230  # lighter greys than this count as empty border


def _read(path: Path) -> Image.Image:
    """The image in greyscale on white, without its empty borders."""
    try:
        with Image.open(path) as source:
            img = ImageOps.exif_transpose(source).convert("RGBA")
    except OSError as e:
        raise ValueError(f"{path}: cannot read this image ({e})") from e
    paper = Image.new("RGBA", img.size, "white")
    img = Image.alpha_composite(paper, img).convert("L")
    img = img.crop(img.point(lambda v: 255 if v < WHITE else 0).getbbox())
    img.thumbnail((round(PAGE_W / inch * DPI), round(PAGE_H / inch * DPI)))
    return img.point(lambda v: round(v / STEP) * STEP)


def shrink(path: Path) -> None:
    """Save a PNG again at the size and in the greys that a book uses, if that makes it smaller."""
    small = _read(path).point(lambda v: v // STEP).convert("P")
    small.putpalette([grey for grey in range(0, 256, STEP) for _ in "rgb"])
    data = io.BytesIO()
    small.save(data, "PNG", bits=4, optimize=True)
    if len(data.getvalue()) < path.stat().st_size:
        path.write_bytes(data.getvalue())


def _image_id(path: Path) -> str:
    """Id in the used register, from the file's contents: renaming or moving it changes nothing."""
    return "image:" + hashlib.sha256(path.read_bytes()).hexdigest()[:16]


class ColouringImage(Activity):
    def __init__(self, path: Path):
        self.path, self.image = path, _read(path)
        self.used_line = f"{_image_id(path)} {path.parent.name}/{path.name}"
        w, h = self.image.size
        self.fits_half = w > h and path.parent.name != FINE

    def draw(self, c: Canvas, x: float, y: float, w: float, h: float) -> None:
        c.drawImage(ImageReader(self.image), x, y, w, h, preserveAspectRatio=True, anchor="c")


def _named(name: str, root: Path) -> Path:
    """The image called e.g. "nature/medium/lion" or "nature/medium/lion.png" in the colouring folder."""
    for path in sorted((root / FOLDER).rglob("*")):
        relative = path.relative_to(root / FOLDER)
        if path.suffix.lower() in SUFFIXES and name in (relative.as_posix(), relative.with_suffix("").as_posix()):
            return path
    raise ValueError(f"colouring_images: there is no image {name!r} in {root / FOLDER}")


def load(entries: list[dict], rng: random.Random, root: Path, skip: set[str]) -> list[Activity]:
    """The images for all [[colouring_images]] entries, never the same one twice.

    An entry either names its images (`files`), which are then used even if they are in skip,
    or asks for a number of random ones from a folder and its subfolders (`folder` and `count`).
    """
    chosen: dict[str, Path] = {}  # by id
    for entry in entries:
        if set(entry) not in ({"files"}, {"folder", "count"}) or not isinstance(entry.get("files", []), list):
            raise ValueError('colouring_images: each entry needs either files = ["folder/name", ...] '
                             "or both folder and count")
        for name in entry.get("files", []):
            path = _named(name, root)
            chosen[_image_id(path)] = path
    top = root / FOLDER
    folders = {p.relative_to(top).as_posix(): p for p in sorted(top.rglob("*")) if p.is_dir()}
    counts: collections.Counter[str] = collections.Counter()
    for entry in entries:
        if "files" in entry:
            continue
        name = entry["folder"]
        if name not in folders:
            raise ValueError(f"colouring_images: folder is {name!r}, but the folders in "
                             f"{top} are: {', '.join(folders) or 'none'}")
        counts[name] += int(entry["count"])
    images: list[Activity] = [ColouringImage(p) for p in chosen.values()]
    # a folder includes its subfolders, so pick from the subfolders first: they have less choice
    for name, count in sorted(counts.items(), key=lambda item: -item[0].count("/")):
        folder = folders[name]
        files = {_image_id(p): p for p in sorted(folder.rglob("*")) if p.suffix.lower() in SUFFIXES}
        files = {key: p for key, p in files.items() if key not in chosen}
        unused = [key for key in files if key not in skip]
        if len(unused) < count:
            wanted = f"{count} {name} images wanted" + (" besides those already chosen" if chosen else "")
            message = f"colouring_images: {wanted}, but {folder} has {len(unused)}"
            if len(unused) < len(files):
                message += (f" unused ({len(files) - len(unused)} already used); add images, lower the count, "
                            "or delete image lines from the used register to allow them again")
            raise ValueError(message)
        picked = {key: files[key] for key in rng.sample(unused, count)}
        chosen |= picked
        images += [ColouringImage(p) for p in picked.values()]
    return images
