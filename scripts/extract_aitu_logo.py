"""Extract the Astana IT University logo from the university presentation template (PDF, page 1).

    .\\.venv\\Scripts\\python.exe scripts\\extract_aitu_logo.py "C:\\path\\to\\Presentation template.pdf"

Writes docs/assets/aitu_logo.png: the embedded raster logo with its white background turned into
transparency ("colour to alpha" against white), so the logo sits cleanly on the off-white slide paper.
The template PDF itself is not copied into the repository.
"""
from __future__ import annotations

import io
import sys
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image

OUT = Path(__file__).resolve().parents[1] / "docs" / "assets" / "aitu_logo.png"


def white_to_alpha(img: Image.Image) -> Image.Image:
    """Un-blend from white: alpha = 1 - min(r, g, b), colour = (c - (1 - alpha)) / alpha."""
    a = np.asarray(img.convert("RGB")).astype(np.float64) / 255.0
    alpha = 1.0 - a.min(axis=2)
    alpha[alpha < 0.02] = 0.0                      # paper noise of the JPEG -> fully transparent
    safe = np.where(alpha > 0, alpha, 1.0)[..., None]
    rgb = np.clip((a - (1.0 - alpha[..., None])) / safe, 0.0, 1.0)
    out = np.dstack([rgb, alpha[..., None]])
    return Image.fromarray((out * 255).round().astype(np.uint8), "RGBA")


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    doc = pymupdf.open(sys.argv[1])
    page = doc[0]
    imgs = page.get_images(full=True)
    if not imgs:
        print("no raster image on page 1")
        return 1
    # the logo is the largest image on the title page
    xref = max(imgs, key=lambda t: t[2] * t[3])[0]
    raw = doc.extract_image(xref)
    img = Image.open(io.BytesIO(raw["image"]))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    white_to_alpha(img).save(OUT)
    print(f"{img.size[0]}x{img.size[1]} {raw['ext']} -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
