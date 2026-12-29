"""Colouring images, picked from the folders colouring/simple, medium and detailed."""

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
DETAILS = ("simple", "medium", "detailed")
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
    def __init__(self, path: Path, detail: str):
        self.path, self.image = path, _read(path)
        self.used_line = f"{_image_id(path)} {detail}/{path.name}"
        w, h = self.image.size
        self.fits_half = w > h and detail != "detailed"  # fine detail needs the full page

    def draw(self, c: Canvas, x: float, y: float, w: float, h: float) -> None:
        c.drawImage(ImageReader(self.image), x, y, w, h, preserveAspectRatio=True, anchor="c")


def load(entries: list[dict], rng: random.Random, root: Path, skip: set[str]) -> list[Activity]:
    """Pick the images for all [[colouring_images]] entries, never the same one twice."""
    counts: collections.Counter[str] = collections.Counter()
    for entry in entries:
        detail = entry.get("detail")
        if detail not in DETAILS:
            raise ValueError(f"colouring_images: detail is {detail!r}; choose from {', '.join(DETAILS)}")
        counts[detail] += int(entry["count"])
    images: list[Activity] = []
    for detail, count in counts.items():
        folder = root / FOLDER / detail
        files = sorted(p for p in folder.glob("*") if p.suffix.lower() in SUFFIXES)
        unused = [p for p in files if _image_id(p) not in skip]
        if len(unused) < count:
            message = f"colouring_images: {count} {detail} images wanted, but {folder} has {len(unused)}"
            if len(unused) < len(files):
                message += (f" unused ({len(files) - len(unused)} already used); add images, lower the count, "
                            "or delete image lines from the used register to allow them again")
            raise ValueError(message)
        images += [ColouringImage(p, detail) for p in rng.sample(unused, count)]
    return images
