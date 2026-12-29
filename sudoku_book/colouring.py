"""Colouring images, picked from the folders inside colouring/: simple, medium, biblical, ..."""

from __future__ import annotations

import collections
import hashlib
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
    return img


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
    """The image called e.g. "medium/lion" or "medium/lion.png" in the colouring folder."""
    for path in sorted((root / FOLDER).rglob("*")):
        relative = path.relative_to(root / FOLDER)
        if path.suffix.lower() in SUFFIXES and name in (relative.as_posix(), relative.with_suffix("").as_posix()):
            return path
    raise ValueError(f"colouring_images: there is no image {name!r} in {root / FOLDER}")


def load(entries: list[dict], rng: random.Random, root: Path, skip: set[str]) -> list[Activity]:
    """The images for all [[colouring_images]] entries, never the same one twice.

    An entry either names its images (`files`), which are then used even if they are in skip,
    or asks for a number of random ones from a folder (`folder` and `count`).
    """
    chosen: dict[str, Path] = {}  # named images by id
    for entry in entries:
        if set(entry) not in ({"files"}, {"folder", "count"}) or not isinstance(entry.get("files", []), list):
            raise ValueError('colouring_images: each entry needs either files = ["folder/name", ...] '
                             "or both folder and count")
        for name in entry.get("files", []):
            path = _named(name, root)
            chosen[_image_id(path)] = path
    # a folder's own "detailed" subfolder belongs to it; any other subfolder is chosen separately
    top = root / FOLDER
    folders = {p.relative_to(top).as_posix(): p for p in sorted(top.rglob("*"))
               if p.is_dir() and (p.name != FINE or p.parent == top)}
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
    for name, count in counts.items():
        folder = folders[name]
        files = sorted(p for p in (*folder.glob("*"), *folder.glob(f"{FINE}/*"))
                       if p.suffix.lower() in SUFFIXES and _image_id(p) not in chosen)
        unused = [p for p in files if _image_id(p) not in skip]
        if len(unused) < count:
            wanted = f"{count} {name} images wanted" + (" besides those in files" if chosen else "")
            message = f"colouring_images: {wanted}, but {folder} has {len(unused)}"
            if len(unused) < len(files):
                message += (f" unused ({len(files) - len(unused)} already used); add images, lower the count, "
                            "or delete image lines from the used register to allow them again")
            raise ValueError(message)
        images += [ColouringImage(p) for p in rng.sample(unused, count)]
    return images
