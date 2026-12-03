"""Rasterize Feather SVG icons to white-on-transparent PNG masks.

Run once at mod-build time (needs svglib, reportlab, Pillow); the mod itself
ships only the resulting PNGs. The masks are pure white with the icon shape in
the alpha channel, so the mod tints them at runtime to each row's rarity colour
with a single BLEND_RGBA_MULT.

    python build/render_icons.py
"""
import re
from pathlib import Path

from PIL import Image
from reportlab.graphics import renderPM
from svglib.svglib import svg2rlg

HERE = Path(__file__).parent
SVG_DIR = HERE / "svg"
OUT_DIR = HERE.parent / "source" / "icons"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# Large enough that the runtime smooth-downscale to ~13-20 px stays crisp.
SIZE = 64

for svg_path in sorted(SVG_DIR.glob("*.svg")):
    raw = svg_path.read_text(encoding="utf-8").replace("currentColor", "#ffffff")
    tmp_path = OUT_DIR / f"_tmp_{svg_path.name}"
    tmp_path.write_text(raw, encoding="utf-8")
    drawing = svg2rlg(str(tmp_path))
    scale = SIZE / max(drawing.width, drawing.height)
    drawing.width *= scale
    drawing.height *= scale
    drawing.scale(scale, scale)

    out_name = re.sub(r"[^a-z0-9]+", "_", svg_path.stem.lower()) + ".png"
    raw_png = OUT_DIR / f"_raw_{out_name}"
    renderPM.drawToFile(drawing, str(raw_png), fmt="PNG", bg=0x000000)
    tmp_path.unlink()

    # Rendered white on black: anti-aliased stroke brightness == coverage, so
    # use it directly as alpha over a flat white RGB.
    alpha = Image.open(raw_png).convert("L")
    out = Image.new("RGBA", alpha.size, (255, 255, 255, 0))
    out.putalpha(alpha)
    out.save(OUT_DIR / out_name, optimize=True)
    raw_png.unlink()
    print("wrote", out_name)
