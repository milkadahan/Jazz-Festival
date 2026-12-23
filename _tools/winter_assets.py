#!/usr/bin/env python3
"""
Winter-edition (2027) assets for the Jazz Festival site, built from the client's
artwork file (WINTER_JAZZ27_LAST02.ai, a PDF-compatible Illustrator file).

Outputs into winter/assets/:
  hero-lockup.svg       wordmark + date strip + "#16 winter edition" stamp (vector, from the .ai)
  hero-date-tag.svg     corner date flag (same shape as the summer one, winter colours, 18-20.2.27)
  hero-poster.jpg       static hero frame (= frame 0 of the video)
  hero-video.mp4        5 s seamless loop, 2560x1440, 24 fps
  banner-lineup.png     lineup page header (1392x600)
  footer-logo.png       footer wordmark recoloured
  corner-subtract.svg, icons/*.svg   recoloured copies

Needs: pymupdf, pillow, numpy, fonttools, brotli, and ffmpeg on PATH.
Usage:  python winter_assets.py <path/to/WINTER_JAZZ27_LAST02.ai> [--no-video]
"""
import io, math, os, re, subprocess, sys
import numpy as np
import pymupdf
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "winter", "assets")
SUMMER = os.path.join(ROOT, "Graphig assets")

# ── Winter palette (sampled from the client's artwork) ─────────────────────
VIOLET = (0x4D, 0x0C, 0xFE)   # sky / brand primary
LILAC = (0xF7, 0xDC, 0xF0)    # logo + type on violet
PLUM = (0x42, 0x25, 0x80)     # silhouettes, dark text
RED = (0xED, 0x1C, 0x24)
PINK = (0xE8, 0x73, 0xAE)
PEACH = (0xFE, 0xAA, 0x6B)

# ── Scene geometry (scene px; page = .ai points) ───────────────────────────
W, H = 2560, 1440
HORIZON = 1037            # same horizon height as the summer video (72%)
K = 1.25                  # px per page unit for silhouettes (uniform)
SX = W / 1080.0           # horizontal stretch for the smooth hill shapes
BASE = 1610.0             # page y of the poster's ground line
FPS, SECONDS = 24, 5


def rgb(c):
    return tuple(round(v * 255) for v in c)


def scene_y(page_y):
    return HORIZON - (BASE - page_y) * K


# ───────────────────────────────────────────────────────────────────────────
# Vector helpers
# ───────────────────────────────────────────────────────────────────────────
def draw_paths(paths, fill=None):
    """Redraw get_drawings() paths onto a fresh 1080x1920 page; returns the page."""
    doc = pymupdf.open()
    page = doc.new_page(width=1080, height=1920)
    shape = page.new_shape()
    for p in paths:
        for it in p["items"]:
            op = it[0]
            if op == "l":
                shape.draw_line(it[1], it[2])
            elif op == "c":
                shape.draw_bezier(it[1], it[2], it[3], it[4])
            elif op == "re":
                shape.draw_rect(it[1])
            elif op == "qu":
                shape.draw_quad(it[1])
        shape.finish(fill=fill if fill is not None else p.get("fill"), color=None,
                     even_odd=p.get("even_odd", False), closePath=True, width=0)
    shape.commit()
    return doc, page


def render(page, matrix, clip):
    pix = page.get_pixmap(matrix=matrix, clip=clip, alpha=True)
    return Image.frombytes("RGBA", (pix.width, pix.height), pix.samples)


def screen(a, b):
    a = a.astype(np.float32) / 255
    b = b.astype(np.float32) / 255
    return ((1 - (1 - a) * (1 - b)) * 255).astype(np.uint8)


# ───────────────────────────────────────────────────────────────────────────
# 1. Lockup + date tag
# ───────────────────────────────────────────────────────────────────────────
def build_lockup(src):
    """Wordmark + date/tagline/stamp block, exactly as composed by the client,
    minus the production credits on the left. Background removed."""
    word = pymupdf.Rect(95, 445, 1020, 603)
    block = pymupdf.Rect(480, 603, 1020, 748)
    x0, y0, x1, y1 = 95, 445, 1020, 748
    # strip everything outside the lockup first (silhouettes, images, credits) — otherwise
    # show_pdf_page drags the whole artwork into the SVG (~4 MB) and only clips it visually
    src = pymupdf.open(stream=src.tobytes(), filetype="pdf")
    sp = src[0]
    for r in [(0, 0, 1080, y0), (0, y1, 1080, 1920), (0, block.y0, block.x0, y1),
              (0, y0, x0, block.y0), (x1, y0, 1080, y1)]:
        sp.add_redact_annot(pymupdf.Rect(r))
    sp.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_REMOVE,
                        graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED)
    doc = pymupdf.open()
    page = doc.new_page(width=x1 - x0, height=y1 - y0)
    for r in (word, block):
        page.show_pdf_page(pymupdf.Rect(r.x0 - x0, r.y0 - y0, r.x1 - x0, r.y1 - y0), src, 0, clip=r)
    svg = page.get_svg_image(text_as_path=True)
    # drop the violet artboard background (the only #4d0cfe fill that is a plain rectangle)
    svg, n = re.subn(r'<path[^>]*?d="M\s*-?[\d.]+\s+-?[\d.]+\s+H\s*-?[\d.]+\s+V\s*-?[\d.]+\s+H\s*-?[\d.]+\s+Z\s*"[^>]*fill="#4d0cfe"[^>]*/>', "", svg)
    if n == 0:  # fallback: any path whose fill is the background violet and that is a 4-point rect
        svg, n = re.subn(r'<path(?=[^>]*fill="#4d0cfe")(?=[^>]*d="M[^"]{0,120}Z")[^>]*/>', "", svg)
    print(f"  lockup: removed {n} background path(s)")
    open(os.path.join(OUT, "hero-lockup.svg"), "w").write(svg)
    return (x1 - x0, y1 - y0)


def glyph_path(text, size, weight=700):
    """SVG path data for `text` set in Google Sans (the site font) at `weight`."""
    from fontTools.ttLib import TTFont
    from fontTools.varLib.instancer import instantiateVariableFont
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.transformPen import TransformPen
    f = TTFont(os.path.join(SUMMER, "fonts", "GoogleSansLatin-Variable.woff2"))
    f = instantiateVariableFont(f, {"wght": weight})
    cmap, gs, hmtx = f.getBestCmap(), f.getGlyphSet(), f["hmtx"]
    upm = f["head"].unitsPerEm
    s = size / upm
    pen = SVGPathPen(gs)
    x = 0
    for ch in text:
        g = cmap[ord(ch)]
        gs[g].draw(TransformPen(pen, (s, 0, 0, -s, x, 0)))
        x += hmtx[g][0] * s
    return pen.getCommands(), x


def build_date_tag():
    """Same flag as the summer tag (Graphig assets/hero-date-tag.svg): skewed band,
    a burst icon on each side, date in the middle. Winter: lilac band, violet type
    and icons (= the date strip in the client's poster)."""
    summer = open(os.path.join(SUMMER, "hero-date-tag.svg")).read()
    paths = re.findall(r"<path[^>]*/>", summer)
    flag = [p for p in paths if 'fill="#002D87"' in p][0]
    icons = [p for p in paths if 'fill="#F6BD0B"' in p]
    flag = flag.replace('fill="#002D87"', 'fill="#F7DCF0"')
    icons = [p.replace('fill="#F6BD0B"', 'fill="#4D0CFE"') for p in icons]
    # summer digits sit between x≈66..272, baseline ≈ y 64 (in the translate(0,-3) group)
    d, width = glyph_path("18-20.2.27", 38, 700)
    cx, base = 172.0, 61.0
    rot = -1.0  # the flag is skewed ~1.6°, the summer digits follow it slightly
    digits = (f'<path transform="translate({cx - width / 2:.2f},{base}) rotate({rot})" '
              f'd="{d}" fill="#4D0CFE"/>')
    svg = ('<svg width="340" height="112" viewBox="0 0 340 112" fill="none" '
           'xmlns="http://www.w3.org/2000/svg">\n' + flag + '\n<g transform="translate(0,-3)">\n'
           + digits + "\n" + "\n".join(icons) + "\n</g>\n</svg>\n")
    open(os.path.join(OUT, "hero-date-tag.svg"), "w").write(svg)


# ───────────────────────────────────────────────────────────────────────────
# 2. Scene layers
# ───────────────────────────────────────────────────────────────────────────
GROUPS = {  # page-space boxes; a path belongs to the first box containing its centre
    "plane": pymupdf.Rect(165, 1525, 215, 1550),
    "palmsL": pymupdf.Rect(-12, 1260, 215, 1612),
    "hotels": pymupdf.Rect(210, 1540, 600, 1612),
    "birds": pymupdf.Rect(700, 1420, 880, 1510),
    "wheel": pymupdf.Rect(630, 1420, 745, 1612),
    "lighthouse": pymupdf.Rect(870, 1535, 930, 1612),
    "palmsR": pymupdf.Rect(912, 1360, 1085, 1612),
}


def build_layers(src_page):
    dr = src_page.get_drawings()
    ex = src_page.get_drawings(extended=True)

    def fill_is(p, c):
        return p.get("fill") and rgb(p["fill"]) == c

    band = [p for p in dr if p["rect"].y1 > 1150 and p["rect"].y0 < 1620]
    red = [p for p in band if fill_is(p, RED)]
    pink = [p for p in band if fill_is(p, PINK)]
    moon = [p for p in band if fill_is(p, (255, 255, 255)) and p["rect"].width < 300]
    sil = [p for p in band if fill_is(p, PLUM) and p["rect"].y0 > 1150]
    ground = [p for p in sil if p["rect"].x0 < 3 and p["rect"].width > 100]  # left hill + base line
    sil = [p for p in sil if p not in ground]
    peach_clip = [x for x in ex if x["type"] == "clip" and x.get("items")
                  and len(x["items"]) > 4 and abs(pymupdf.Rect(x["scissor"]).y0 - 1392) < 2]
    assert red and pink and moon and peach_clip, "artwork structure changed"

    groups = {k: [] for k in GROUPS}
    loose = []
    for p in sil:
        c = (p["rect"].tl + p["rect"].br) / 2
        for k, r in GROUPS.items():
            if c in r:
                groups[k].append(p)
                break
        else:
            loose.append(p)
    print("  silhouette groups:", {k: len(v) for k, v in groups.items()}, "unassigned:", len(loose))
    groups["palmsL"] += [p for p in loose if p["rect"].x1 < 230]
    groups["palmsR"] += [p for p in loose if p["rect"].x0 > 860 and p not in groups["palmsL"]]

    # stretched hill layers (non-uniform: SX horizontally, K vertically)
    clip = pymupdf.Rect(0, 1150, 1080, BASE + 1)
    Mw = pymupdf.Matrix(SX, K)
    top = round(scene_y(1150))

    def stretched(paths, fill=None):
        _, pg = draw_paths(paths, fill)
        return render(pg, Mw, clip)

    red_l = stretched(red)
    pink_l = stretched(pink)
    ground_l = stretched(ground)
    # peach hill = horizontal gradient (234,149,78)->(255,175,91) screened over the red, inside its clip
    pm = np.array(stretched([{"items": peach_clip[0]["items"], "even_odd": False}], (0, 0, 0)))[..., 3]
    pw = round(698 * SX)
    grad = np.zeros((pm.shape[0], pm.shape[1], 3), np.uint8)
    t = np.clip(np.arange(pm.shape[1]) / pw, 0, 1)[None, :, None]
    grad[:] = (np.array([234, 149, 78]) * (1 - t) + np.array([255, 175, 91]) * t).astype(np.uint8)
    peach_rgb = screen(grad, np.broadcast_to(np.array(RED, np.uint8), grad.shape))
    peach_l = Image.fromarray(np.dstack([peach_rgb, pm]), "RGBA")

    def sprite(paths, scale=K):
        r = pymupdf.Rect(paths[0]["rect"])
        for p in paths[1:]:
            r |= p["rect"]
        r = pymupdf.Rect(r.x0 - 1, r.y0 - 1, r.x1 + 1, r.y1 + 1)
        _, pg = draw_paths(paths)
        return render(pg, pymupdf.Matrix(scale, scale), r), r

    sprites = {}
    for k in ("plane", "palmsL", "hotels", "wheel", "lighthouse", "palmsR"):
        sprites[k] = sprite(groups[k])
    birds = [sprite([p]) for p in groups["birds"]]
    moon_s = sprite(moon)
    return dict(top=top, red=red_l, peach=peach_l, pink=pink_l, ground=ground_l,
                sprites=sprites, birds=birds, moon=moon_s)


def place_x(r):
    """Scene x of a sprite's left edge: its centre follows the stretched hills."""
    cx = (r.x0 + r.x1) / 2 * SX
    return round(cx - r.width * K / 2)


def place_y(r):
    return round(scene_y(r.y0))


# ───────────────────────────────────────────────────────────────────────────
# 3. Frame compositor
# ───────────────────────────────────────────────────────────────────────────
def make_water():
    """Violet water under the horizon, darkening toward the bottom (as the poster's footer band)."""
    h = H - HORIZON
    t = np.linspace(0, 1, h)[:, None]
    top, bot = np.array(VIOLET, np.float32), np.array((0x3E, 0x16, 0xB8), np.float32)
    col = (top * (1 - t ** 1.4) + bot * t ** 1.4).astype(np.uint8)
    arr = np.repeat(col[:, None, :], W, axis=1).reshape(h, W, 3)
    return Image.fromarray(arr, "RGB").convert("RGBA")


def glow_sprite(radius):
    """Soft moon halo (screen-blended in the poster): white core fading out."""
    size = radius * 2
    y, x = np.mgrid[0:size, 0:size]
    d = np.sqrt((x - radius) ** 2 + (y - radius) ** 2) / radius
    a = np.clip(1 - d, 0, 1) ** 2.2
    img = np.zeros((size, size, 4), np.uint8)
    img[..., :3] = 255
    img[..., 3] = (a * 255).astype(np.uint8)
    return Image.fromarray(img, "RGBA")


class Scene:
    def __init__(self, L):
        self.L = L
        self.water = make_water()
        mi, mr = L["moon"]
        self.moon_img, self.moon_r = mi, mr
        self.moon_x = place_x(mr)
        self.moon_y = place_y(mr)
        self.moon_c = (self.moon_x + mi.width / 2, self.moon_y + mi.height / 2)
        self.moon_rad = mi.width / 2
        self.glow = glow_sprite(int(self.moon_rad * 1.9))
        # static back layers: sky + hills + silhouettes (birds / glow / water animate)
        back = Image.new("RGBA", (W, H), VIOLET + (255,))
        self.sky_only = back.copy()
        fg = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        for k in ("red", "peach", "pink"):
            fg.alpha_composite(L[k], (0, L["top"]))
        for k in ("plane", "palmsL", "hotels", "wheel", "lighthouse", "palmsR"):
            img, r = L["sprites"][k]
            fg.alpha_composite(img, (place_x(r), place_y(r)))
        fg.alpha_composite(L["ground"], (0, L["top"]))
        self.fg = fg
        # birds keep their position relative to the moon (uniform scale)
        self.birds = []
        mcx, mcy = (mr.x0 + mr.x1) / 2, (mr.y0 + mr.y1) / 2
        for i, (img, r) in enumerate(L["birds"]):
            bx = self.moon_c[0] + ((r.x0 + r.x1) / 2 - mcx) * K
            by = self.moon_c[1] + ((r.y0 + r.y1) / 2 - mcy) * K
            self.birds.append((img, bx, by, (i * 0.137) % 1.0))
        rng = np.random.default_rng(7)
        # reflection dashes under the moon
        self.dashes = []
        y = HORIZON + 22
        i = 0
        while y < H - 30:
            depth = (y - HORIZON) / (H - HORIZON)
            w = self.moon_rad * (1.5 - 0.6 * depth) * rng.uniform(0.45, 1.0)
            self.dashes.append((y, w, rng.uniform(0, 1), 5 + 9 * depth))
            y += 18 + 34 * depth
            i += 1
        # long faint wave lines drifting sideways
        self.waves = [(HORIZON + 60 + j * 70 + rng.uniform(-15, 15), rng.uniform(0, 1), rng.uniform(0.25, 0.6))
                      for j in range(6)]

    def frame(self, t):
        two_pi = 2 * math.pi
        img = self.sky_only.copy()
        # halo breathes
        g = 1 + 0.05 * math.sin(two_pi * t)
        gs = int(self.glow.width * g)
        glow = self.glow.resize((gs, gs), Image.BILINEAR)
        a = np.array(glow)
        a[..., 3] = (a[..., 3] * (0.72 + 0.12 * math.sin(two_pi * t))).astype(np.uint8)
        img.alpha_composite(Image.fromarray(a), (int(self.moon_c[0] - gs / 2), int(self.moon_c[1] - gs / 2)))
        img.alpha_composite(self.moon_img, (self.moon_x, self.moon_y))
        # hills + silhouettes in front of the moon
        img.alpha_composite(self.fg)
        # birds: drift on a small loop around their spot + wing flap (3 beats per loop)
        for bimg, bx, by, ph in self.birds:
            dx = 10 * math.sin(two_pi * (t + ph))
            dy = 6 * math.cos(two_pi * (t + ph))
            flap = 0.55 + 0.45 * abs(math.cos(two_pi * (3 * t + ph)))
            bh = max(2, round(bimg.height * flap))
            b = bimg.resize((bimg.width, bh), Image.BILINEAR)
            img.alpha_composite(b, (round(bx - b.width / 2 + dx), round(by - bh / 2 + dy)))
        # water
        img.alpha_composite(self.water, (0, HORIZON))
        over = Image.new("RGBA", (W, H), (0, 0, 0, 0))   # translucent strokes: draw on a layer, then blend
        d = ImageDraw.Draw(over)
        for (y, ph, alpha) in self.waves:
            off = (t + ph) % 1.0
            for k in range(-1, 3):
                x0 = (k + off) * W * 0.5 - W * 0.25
                d.rounded_rectangle([x0, y, x0 + W * 0.22, y + 4], 2, fill=LILAC + (int(70 * alpha),))
        cx = self.moon_c[0]
        for (y, w, ph, hgt) in self.dashes:
            s = 0.5 + 0.5 * math.sin(two_pi * (t + ph))
            ww = w * (0.75 + 0.35 * s)
            sh = 14 * math.sin(two_pi * (t + ph * 1.7))
            d.rounded_rectangle([cx - ww + sh, y, cx + ww + sh, y + hgt], hgt / 2,
                                fill=(255, 246, 252, int(70 + 120 * s)))
        img.alpha_composite(over)
        # ground line on top of the water edge
        ImageDraw.Draw(img).rectangle([0, HORIZON - 2, W, HORIZON + 8], fill=PLUM + (255,))
        return img.convert("RGB")


# ───────────────────────────────────────────────────────────────────────────
# 4. Small recolours
# ───────────────────────────────────────────────────────────────────────────
def recolor_png(src, dst, color):
    im = Image.open(src).convert("RGBA")
    a = np.array(im)
    a[..., :3] = color
    Image.fromarray(a, "RGBA").save(dst, optimize=True)


def recolor_svg(src, dst, mapping):
    s = open(src).read()
    for k, v in mapping.items():
        s = re.sub(re.escape(k), v, s, flags=re.I)
    open(dst, "w").write(s)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    os.makedirs(os.path.join(OUT, "icons"), exist_ok=True)
    src = pymupdf.open(sys.argv[1])
    print("lockup + date tag")
    print("  lockup size:", build_lockup(src))
    build_date_tag()

    print("recolours")
    recolor_png(os.path.join(SUMMER, "State=Horizontal.png"), os.path.join(OUT, "footer-logo.png"), PLUM)
    recolor_svg(os.path.join(SUMMER, "corner-subtract.svg"), os.path.join(OUT, "corner-subtract.svg"), {"#FAF4E9": "#F9F1FA"})
    recolor_svg(os.path.join(SUMMER, "icons", "check-circle.svg"), os.path.join(OUT, "icons", "check-circle.svg"), {"#F3746F": "#4D0CFE"})
    recolor_svg(os.path.join(SUMMER, "icons", "outline-calendar.svg"), os.path.join(OUT, "icons", "outline-calendar.svg"), {"#483F3B": "#422580"})

    print("scene")
    scene = Scene(build_layers(src[0]))
    f0 = scene.frame(0.0)
    f0.resize((1920, 1080), Image.LANCZOS).save(os.path.join(OUT, "hero-poster.jpg"), quality=88, optimize=True, progressive=True)
    # lineup header: same scene, 2.32:1 crop keeping hills + some water (like the summer banner)
    ch = round(W / (1392 / 600))
    y0 = H - ch
    f0.crop((0, y0, W, H)).resize((1392, 600), Image.LANCZOS).save(os.path.join(OUT, "banner-lineup.png"), optimize=True)
    f0.save(os.path.join(os.path.dirname(OUT), "..", "_tools", "preview-frame0.png"))

    if "--no-video" in sys.argv:
        return
    print("video")
    n = FPS * SECONDS
    out = os.path.join(OUT, "hero-video.mp4")
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "20",
           "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-pix_fmt", "yuv420p",
           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-movflags", "+faststart", "-an", out]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(n):
        proc.stdin.write(scene.frame(i / n).tobytes())
        if i % 24 == 0:
            print(f"  frame {i}/{n}")
    proc.stdin.close()
    proc.wait()
    print("  ->", out, os.path.getsize(out) // 1024, "KB")


if __name__ == "__main__":
    main()
