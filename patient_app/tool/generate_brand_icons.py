"""Rasterize the existing Netra-Screen SVG geometry for Android and Flutter.

The paths and colors below mirror assets/brand/netra-symbol.svg. Pillow is
already a backend dependency; this script is only needed when regenerating
the icon files.
"""
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
COLORS = {
    "top": "#62B7A4", "bottom": "#358D82", "iris": "#358D82",
    "shine": "#EAF9F2", "background": "#F5F9F7",
}


def cubic(p0, p1, p2, p3, steps=80):
    return [tuple((1 - t) ** 3 * p0[i] + 3 * (1 - t) ** 2 * t * p1[i]
                  + 3 * (1 - t) * t * t * p2[i] + t ** 3 * p3[i]
                  for i in (0, 1)) for t in (n / steps for n in range(steps + 1))]


TOP = cubic((6, 32), (13, 21), (22, 15), (32, 15)) + cubic(
    (32, 15), (40, 15), (47, 18), (53, 25))
BOTTOM = cubic((58, 32), (51, 43), (42, 49), (32, 49)) + cubic(
    (32, 49), (24, 49), (17, 46), (11, 39))


def render_symbol(canvas_size, symbol_size, background=None):
    scale_factor = 4
    size = canvas_size * scale_factor
    symbol_px = symbol_size * scale_factor
    image = Image.new("RGBA", (size, size), background or (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    factor = symbol_px / 64
    offset = (size - symbol_px) / 2

    def point(xy):
        return (round(offset + xy[0] * factor), round(offset + xy[1] * factor))

    def circle(center, radius, fill, outline=None, width=0):
        x, y = point(center)
        r = radius * factor
        draw.ellipse((round(x-r), round(y-r), round(x+r), round(y+r)),
                     fill=fill, outline=outline, width=round(width * factor))

    def path(points, color):
        transformed = [point(p) for p in points]
        width = round(4.5 * factor)
        draw.line(transformed, fill=color, width=width, joint="curve")
        for endpoint in (transformed[0], transformed[-1]):
            r = width / 2
            draw.ellipse((round(endpoint[0]-r), round(endpoint[1]-r),
                          round(endpoint[0]+r), round(endpoint[1]+r)), fill=color)

    path(TOP, COLORS["top"])
    path(BOTTOM, COLORS["bottom"])
    circle((32, 32), 10.5, COLORS["iris"], COLORS["top"], 4)
    circle((35, 29), 2.5, COLORS["shine"])
    circle((57, 20), 3, COLORS["top"])
    return image.resize((canvas_size, canvas_size), Image.Resampling.LANCZOS)


def main():
    assets = ROOT / "assets" / "brand"
    assets.mkdir(parents=True, exist_ok=True)
    render_symbol(256, 256).save(assets / "netra-symbol.png")

    res = ROOT / "android" / "app" / "src" / "main" / "res"
    for density, side in (("mdpi", 48), ("hdpi", 72), ("xhdpi", 96),
                          ("xxhdpi", 144), ("xxxhdpi", 192)):
        folder = res / f"mipmap-{density}"
        folder.mkdir(parents=True, exist_ok=True)
        render_symbol(side, round(side * .69), COLORS["background"]).save(
            folder / "ic_launcher.png")

    drawable = res / "drawable-nodpi"
    drawable.mkdir(parents=True, exist_ok=True)
    render_symbol(432, 260).save(drawable / "ic_launcher_foreground.png")
    render_symbol(256, 150).save(drawable / "launch_image.png")


if __name__ == "__main__":
    main()
