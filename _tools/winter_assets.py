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
  hero-lockup-vertical.png   stacked lockup for phones (transparent, 3x)
  hero-video-mobile.mp4, hero-poster-mobile.jpg   portrait cut (1080x1920), with --mobile

Usage:  python winter_assets.py <path/to/WINTER_JAZZ27_LAST02.ai> [--mobile] [--no-video]
"""
import io, math, multiprocessing, os, re, subprocess, sys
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
FPS, SECONDS = 24, 10
WHEEL_SCALE = 1.35        # ferris wheel drawn 35% larger than in the poster (Milka, 23.12)
U = 1.0                   # size factor for screen-space motion (waves, birds, plane, sway)
PLANE_Y0, PLANE_DY, PLANE_LEN = 300, 250, 120   # plane path: start height, climb, sprite length
MOBILE = False
LAYOUT = {}               # sprite name -> (centre x, scale); overrides the poster position
HIDE = ()                 # sprites left out of the scene
MOON_AT = None            # moon centre (x, y) override
PINK_ZOOM = 1.0           # pink hill enlarged from its bottom-right corner


def use_mobile():
    """Portrait cut for phones (client: 'more of the elements inside, a bit of the mountains').
    The poster's own composition at uniform scale: the full 1080-unit width — left palms,
    hotels, wheel, moon, lighthouse, right palms and all three hills — in a 1080x1920 frame.
    The horizon sits low (76%) so the sky above holds the vertical lockup and the
    countdown card covers only water."""
    global W, H, HORIZON, K, SX, U, PLANE_Y0, PLANE_DY, PLANE_LEN, MOBILE
    global WHEEL_SCALE, LAYOUT, HIDE, MOON_AT, PINK_ZOOM
    W, H = 1080, 1920
    HORIZON = 1460
    K = SX = 1.0
    U = K / 1.25
    PLANE_Y0, PLANE_DY, PLANE_LEN = 1090, 50, 100   # between the lockup and the hills
    MOBILE = True
    # Milka, 24.12: the underwater observatory is Eilat's landmark - keep it clear
    # on the pink hill, about as tall as the hotels, and drop the left palms so the frame has air
    WHEEL_SCALE = 1.9
    LAYOUT = {"hotels": (235, 1.0), "wheel": (560, 1.9), "lighthouse": (868, 1.1)}
    HIDE = ("palmsL",)
    MOON_AT = (708, 1272)
    PINK_ZOOM = 1.9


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
    GAP = 34   # extra space between wordmark and date block (Milka, 23.12)
    page = doc.new_page(width=x1 - x0, height=y1 - y0 + GAP)
    for r, dy in ((word, 0), (block, GAP)):
        page.show_pdf_page(pymupdf.Rect(r.x0 - x0, r.y0 - y0 + dy, r.x1 - x0, r.y1 - y0 + dy), src, 0, clip=r)
    svg = page.get_svg_image(text_as_path=True)
    # drop the violet artboard background (the only #4d0cfe fill that is a plain rectangle)
    svg, n = re.subn(r'<path[^>]*?d="M\s*-?[\d.]+\s+-?[\d.]+\s+H\s*-?[\d.]+\s+V\s*-?[\d.]+\s+H\s*-?[\d.]+\s+Z\s*"[^>]*fill="#4d0cfe"[^>]*/>', "", svg)
    if n == 0:  # fallback: any path whose fill is the background violet and that is a 4-point rect
        svg, n = re.subn(r'<path(?=[^>]*fill="#4d0cfe")(?=[^>]*d="M[^"]{0,120}Z")[^>]*/>', "", svg)
    print(f"  lockup: removed {n} background path(s)")
    open(os.path.join(OUT, "hero-lockup.svg"), "w").write(svg)
    build_lockup_vertical(src)
    return (x1 - x0, y1 - y0 + GAP)


def _strip_bg(svg):
    svg, n = re.subn(r'<path[^>]*?d="M\s*-?[\d.]+\s+-?[\d.]+\s+H\s*-?[\d.]+\s+V\s*-?[\d.]+\s+H\s*-?[\d.]+\s+Z\s*"[^>]*fill="#4d0cfe"[^>]*/>', "", svg)
    if n == 0:
        svg, n = re.subn(r'<path(?=[^>]*fill="#4d0cfe")(?=[^>]*d="M[^"]{0,120}Z")[^>]*/>', "", svg)
    return svg, n


def build_lockup_vertical(src, scale=3):
    """Stacked lockup for phones (Milka, 23.12): RED SEA / JAZZ / FESTIVAL centred one
    above the other, the date strip + #16 stamp block centred below — the client's own
    vector pieces, composed in PDF space. Output is a transparent PNG at `scale`x:
    MuPDF's SVG export drops the per-piece clips and Chrome won't draw the artwork's
    luminance masks inside a cropped viewport, so SVG isn't reliable here.
    `src` is the lockup document build_lockup already stripped down."""
    words = [  # clip (page units), glyph top, glyph bottom
        (pymupdf.Rect(95, 492, 405, 578), 499, 571),     # RED SEA
        (pymupdf.Rect(425, 448, 700, 602), 452, 599),    # JAZZ
        (pymupdf.Rect(700, 485, 1020, 572), 489, 567),   # FESTIVAL
    ]
    block = pymupdf.Rect(488, 606, 1020, 748)            # date strip + tagline + stamp
    BS, GAP, BGAP, PAD = 0.64, 16, 24, 4
    wc = math.ceil(max(block.width * BS, max(r.width for r, _, _ in words)) + 2 * PAD)
    y, place = 0.0, []
    for r, gt, gb in words:
        top = y - (gt - r.y0)
        place.append((r, pymupdf.Rect((wc - r.width) / 2, top, (wc + r.width) / 2, top + r.height)))
        y = top + (gb - r.y0) + GAP
    y += BGAP - GAP
    place.append((block, pymupdf.Rect((wc - block.width * BS) / 2, y,
                                      (wc + block.width * BS) / 2, y + block.height * BS)))
    y0 = place[0][1].y0 - PAD
    doc = pymupdf.open()
    page = doc.new_page(width=wc, height=math.ceil(y + block.height * BS + PAD - y0))
    page.draw_rect(page.rect, color=None, fill=[c / 255 for c in VIOLET])
    keep = []   # piece documents must stay alive: show_pdf_page caches by document identity
    for i, (r, t) in enumerate(place):
        t = t + (0, -y0, 0, -y0)
        if i == len(place) - 1:      # nothing else sits around the date block
            page.show_pdf_page(t, src, 0, clip=r)
            continue
        piece = pymupdf.open(stream=src.tobytes(), filetype="pdf")   # words overlap: isolate each
        pp = piece[0]
        for o in [(-10, -10, 1090, r.y0), (-10, r.y1, 1090, 1930), (-10, r.y0, r.x0, r.y1), (r.x1, r.y0, 1090, r.y1)]:
            pp.add_redact_annot(pymupdf.Rect(o))
        pp.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_REMOVE,
                            graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED)
        keep.append(piece)
        page.show_pdf_page(t, piece, 0, clip=r)
    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
    a = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, 3).astype(np.float32)
    # lilac-on-violet → lilac with alpha. The words are lilac only, so all their violet
    # goes (letter counters too). In the date block only the open background goes: the
    # violet type on the lilac strips and the stamp's inner disc are enclosed, they stay.
    v, l = np.array(VIOLET, np.float32), np.array(LILAC, np.float32)
    tt = np.clip(((a - v) @ (l - v)) / ((l - v) @ (l - v)), 0, 1)
    m = Image.fromarray(np.where(tt < 0.5, 0, 255).astype(np.uint8), "L").copy()   # writable
    ImageDraw.floodfill(m, (0, 0), 128)
    open_bg = Image.fromarray(np.where(np.array(m) == 128, 255, 0).astype(np.uint8), "L")
    bg = np.array(open_bg.filter(ImageFilter.MaxFilter(5))) > 0   # + the antialiased rim
    bg[:int((place[-1][1].y0 - y0) * scale) - 6] = True
    rgba = np.dstack([a, np.full(a.shape[:2], 255, np.float32)])
    rgba[bg, :3] = l
    rgba[bg, 3] = tt[bg] * 255
    Image.fromarray(rgba.round().astype(np.uint8), "RGBA").save(
        os.path.join(OUT, "hero-lockup-vertical.png"), optimize=True)
    print(f"  vertical lockup {wc:.0f}x{page.rect.height:.0f} (png {pix.w}x{pix.h})")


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
    if PINK_ZOOM == 1:
        pink_l = stretched(pink)
    else:      # re-rendered from the vectors (stays sharp), cropped to the bottom-right corner
        z = PINK_ZOOM
        _, pg = draw_paths(pink)
        pink_l = render(pg, pymupdf.Matrix(SX * z, K * z),
                        pymupdf.Rect(1080 - 1080 / z, BASE + 1 - (BASE + 1 - 1150) / z, 1080, BASE + 1))
        pink_l = pink_l.resize(red_l.size, Image.LANCZOS) if pink_l.size != red_l.size else pink_l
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
    for k in ("plane", "palmsL", "hotels", "lighthouse", "palmsR"):
        sprites[k] = sprite(groups[k], LAYOUT.get(k, (0, K))[1])
    sprites["wheel"] = sprite(groups["wheel"], K * WHEEL_SCALE)   # a bit bigger so the turning reads
    birds = [sprite([p], K * 2) for p in groups["birds"]]          # hi-res: they grow as they fly off
    plane_big = sprite(groups["plane"], K * 2.3)
    moon_s = sprite(moon)
    return dict(top=top, red=red_l, peach=peach_l, pink=pink_l, ground=ground_l,
                sprites=sprites, birds=birds, moon=moon_s, plane_big=plane_big)


def place_x(r):
    """Scene x of a sprite's left edge: its centre follows the stretched hills."""
    cx = (r.x0 + r.x1) / 2 * SX
    return round(cx - r.width * K / 2)


def place_sprite(k, img, r):
    """Top-left of a silhouette: poster position, or the LAYOUT override on the ground line."""
    if k not in LAYOUT:
        return place_x(r), place_y(r)
    cx, s = LAYOUT[k]
    return round(cx - img.width / 2), round(HORIZON - (BASE - r.y0) * s)


def place_y(r):
    return round(scene_y(r.y0))


# ───────────────────────────────────────────────────────────────────────────
# 3. Frame compositor
#    Everything that moves is periodic in the loop length (integer cycles), so the
#    video loops seamlessly: birds, moon halo, palms in the wind, the ferris wheel,
#    the plane crossing, and the sea (wavelets + moon path).
# ───────────────────────────────────────────────────────────────────────────
WATER_BOT = PLUM                      # poster footer band: violet → plum
WAVE_LIGHT = (0x7A, 0x52, 0xFF)       # wavelet highlight (violet, lifted)
WAVE_DARK = (0x35, 0x12, 0xA8)        # wavelet trough
MOON_PATH = (0xFF, 0xF1, 0xFA)        # moonlight on the water (lilac-white)


def make_water():
    """As the poster's footer band: flat violet under the horizon, then easing to plum."""
    h = H - HORIZON
    t = np.linspace(0, 1, h)[:, None]
    k = np.clip((t - 0.12) / 0.88, 0, 1) ** 1.25
    top, bot = np.array(VIOLET, np.float32), np.array(WATER_BOT, np.float32)
    col = (top * (1 - k) + bot * k).astype(np.uint8)
    arr = np.repeat(col[:, None, :], W, axis=1).reshape(h, W, 3)
    return Image.fromarray(arr, "RGB").convert("RGBA")


def glow_sprite(radius, power=2.2, color=(255, 255, 255)):
    size = radius * 2
    y, x = np.mgrid[0:size, 0:size]
    d = np.sqrt((x - radius) ** 2 + (y - radius) ** 2) / radius
    a = np.clip(1 - d, 0, 1) ** power
    img = np.zeros((size, size, 4), np.uint8)
    img[..., :3] = color
    img[..., 3] = (a * 255).astype(np.uint8)
    return Image.fromarray(img, "RGBA")


def airliner(length):
    """Side-view airliner silhouette in plum, nose to the right, `length` px long."""
    ss = 4
    u = length * ss / 100.0
    w, h = int(110 * u), int(50 * u)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    def P(pts):
        return [(w / 2 + x * u, h / 2 + y * u) for x, y in pts]
    c = PLUM + (255,)
    d.polygon(P([(6, -3), (-6, -12), (-1, -12), (15, -4)]), fill=c)                # far wing
    d.polygon(P([(-48, -2), (-40, -4.5), (30, -5), (42, -4), (48.5, -1.5), (50, 0.5),
                 (47, 3.5), (30, 5), (-40, 4), (-48, 2)]), fill=c)                    # fuselage
    d.polygon(P([(-46, -2), (-50, -19), (-44, -19), (-33, -4)]), fill=c)             # tail fin
    d.polygon(P([(-43, 1), (-50, 6.5), (-45, 6.5), (-35, 2)]), fill=c)              # stabiliser
    d.polygon(P([(8, 2), (-13, 19), (-6, 19), (18, 3)]), fill=c)                     # near wing
    d.ellipse(P([(-4, 7.5), (6, 11.5)]), fill=c)                                       # engine
    return im.resize((w // ss, h // ss), Image.LANCZOS)


def sway(img, t, amp, phase, pad):
    """Bend a palm sprite in the wind: the crown moves most, the trunk base stays put
    (row shift ∝ height²), plus a faster flutter in the fronds. Bilinear, sub-pixel."""
    a = np.asarray(img).astype(np.float32)
    h, w = a.shape[:2]
    a = np.pad(a, ((0, 0), (pad, pad), (0, 0)))
    W2 = w + 2 * pad
    y = np.arange(h, dtype=np.float32)
    f = ((h - 1 - y) / (h - 1)) ** 2.2
    tau = 2 * math.pi
    s = (amp * f * math.sin(tau * 2 * t + phase)
         + amp * 0.28 * f ** 3 * math.sin(tau * 7 * t + phase * 1.7))
    X = np.arange(W2, dtype=np.float32)[None, :] - s[:, None]
    i0 = np.floor(X).astype(np.int32)
    fr = (X - i0)[..., None]
    i0c = np.clip(i0, 0, W2 - 1)
    i1c = np.clip(i0 + 1, 0, W2 - 1)
    rows = np.arange(h)[:, None]
    out = a[rows, i0c] * (1 - fr) + a[rows, i1c] * fr
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")


class Wheel:
    """The ferris wheel, rebuilt so only the rotor turns. Geometry measured on the
    client's drawing (page units, from the hub): rim r=30.6, inner ring 18.1,
    hub ring 8.5, 24 spokes + 24 gondolas that hang upright; A-frame legs and
    the booths/base stay still (taken from the original artwork)."""
    N = 24
    SS = 4  # supersampling

    def __init__(self, sprite_img, rect):
        self.rect = rect
        self.hub = (rect.x0 + 1 + 34.6, rect.y0 + 1 + 30.9)    # page units
        self.w, self.h = sprite_img.size
        S = self.px = K * WHEEL_SCALE                          # sprite px per unit
        hx, hy = (self.hub[0] - rect.x0) * S, (self.hub[1] - rect.y0) * S
        self.hc = (hx, hy)
        # static: original pixels outside the turning disk (base, booths, leg feet)
        a = np.array(sprite_img)
        yy, xx = np.mgrid[0:self.h, 0:self.w]
        d = np.sqrt((xx - hx) ** 2 + (yy - hy) ** 2) / S
        keep = (d > 34.8) | ((yy - hy) / S > 33.0)
        a[..., 3] = np.where(keep, a[..., 3], 0)
        self.static = Image.fromarray(a, "RGBA")
        self.legs = self._legs()

    def _u(self, x, y):
        s = self.px * self.SS
        return (self.hc[0] * self.SS + x * s, self.hc[1] * self.SS + y * s)

    def _legs(self):
        im = Image.new("RGBA", (self.w * self.SS, self.h * self.SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        s = self.px * self.SS
        for fx, fy, wd in ((-23.6, 40.4, 1.7), (23.4, 40.4, 1.7), (-17.0, 39.6, 1.1), (16.4, 39.6, 1.1)):
            d.line([self._u(0, 0), self._u(fx, fy)], fill=PLUM + (255,), width=max(1, round(wd * s)))
        d.line([self._u(-11.3, 19.0), self._u(11.0, 19.0)], fill=PLUM + (255,), width=max(1, round(0.35 * s)))
        r = 2.7 * s
        c = self._u(0, 0)
        d.ellipse([c[0] - r, c[1] - r, c[0] + r, c[1] + r], fill=PLUM + (255,))
        return im.resize((self.w, self.h), Image.LANCZOS)

    def frame(self, angle):
        im = Image.new("RGBA", (self.w * self.SS, self.h * self.SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        s = self.px * self.SS
        c = self._u(0, 0)
        col = PLUM + (255,)

        def ring(r, wd):
            R = r * s
            d.ellipse([c[0] - R, c[1] - R, c[0] + R, c[1] + R], outline=col, width=max(1, round(wd * s)))
        ring(30.6, 0.85)
        ring(18.1, 0.4)
        ring(8.5, 0.25)
        for i in range(self.N):
            a = angle + i * 2 * math.pi / self.N
            ca, sa = math.cos(a), math.sin(a)
            d.line([self._u(2.0 * ca, 2.0 * sa), self._u(30.4 * ca, 30.4 * sa)], fill=col, width=max(1, round(0.4 * s)))
            # hub ticks
            d.line([self._u(6.0 * ca, 6.0 * sa), self._u(8.5 * ca, 8.5 * sa)], fill=col, width=max(1, round(0.3 * s)))
        for i in range(self.N):
            a = angle + (i + 0.5) * 2 * math.pi / self.N
            px, py = 30.6 * math.cos(a), 30.6 * math.sin(a)
            x0, y0 = self._u(px - 1.75, py - 1.6)
            x1, y1 = self._u(px + 1.75, py + 2.2)
            d.rounded_rectangle([x0, y0, x1, y1], radius=0.5 * s, outline=col, width=max(1, round(0.38 * s)))
            d.rectangle([x0, (y0 + y1) / 2 + 0.2 * s, x1, y1], fill=col)
        rot = im.resize((self.w, self.h), Image.LANCZOS)
        rot.alpha_composite(self.legs)
        rot.alpha_composite(self.static)
        return rot


class Scene:
    def __init__(self, L, seconds):
        self.L = L
        self.seconds = seconds
        self.water = make_water()
        mi, mr = L["moon"]
        self.moon_img, self.moon_r = mi, mr
        self.moon_x, self.moon_y = place_x(mr), place_y(mr)
        if MOON_AT:
            self.moon_x, self.moon_y = round(MOON_AT[0] - mi.width / 2), round(MOON_AT[1] - mi.height / 2)
        self.moon_c = (self.moon_x + mi.width / 2, self.moon_y + mi.height / 2)
        self.moon_rad = mi.width / 2
        self.glow = glow_sprite(int(self.moon_rad * 1.9))
        self.sky = Image.new("RGBA", (W, H), VIOLET + (255,))
        hills = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        for k in (("pink", "red", "peach") if PINK_ZOOM != 1 else ("red", "peach", "pink")):
            hills.alpha_composite(L[k], (0, L["top"]))
        self.hills = hills
        static = Image.new("RGBA", (W, H), (0, 0, 0, 0))     # silhouettes that don't move
        for k in ("hotels", "lighthouse"):
            img, r = L["sprites"][k]
            static.alpha_composite(img, place_sprite(k, img, r))
        static.alpha_composite(L["ground"], (0, L["top"]))
        self.static = static
        self.palms = []
        for k, ph in (("palmsL", 0.0), ("palmsR", 0.9)):
            if k in HIDE:
                continue
            img, r = L["sprites"][k]
            self.palms.append((img, place_x(r), place_y(r), ph))
        wimg, wr = L["sprites"]["wheel"]
        self.wheel = Wheel(wimg, wr)
        # same centre as in the poster, standing on the ground line
        self.wheel_xy = (round((wr.x0 + wr.x1) / 2 * SX - wimg.width / 2),
                         round(HORIZON - (BASE - wr.y0) * K * WHEEL_SCALE))
        if "wheel" in LAYOUT:
            self.wheel_xy = place_sprite("wheel", wimg, wr)
        # plane: a clean side-view airliner, nose pointing +x (rotated to the heading per frame)
        self.plane = airliner(PLANE_LEN)
        # birds: lift off from around the moon, then spread out and climb across the sky.
        # Each bird runs its own 5 s life (2 per loop), staggered, so the flock is continuous.
        rng = np.random.default_rng(5)
        mcx, mcy = (mr.x0 + mr.x1) / 2, (mr.y0 + mr.y1) / 2
        src = L["birds"]
        self.birds = []
        for i in range(26):
            img, r = src[i % len(src)]
            sx = self.moon_c[0] + ((r.x0 + r.x1) / 2 - mcx) * K + rng.normal(0, 18)
            sy = self.moon_c[1] + ((r.y0 + r.y1) / 2 - mcy) * K + rng.normal(0, 12)
            ang = math.radians(rng.uniform(-168, -40))      # mostly up-and-left, some up-right
            dist = rng.uniform(450, 1000) * (0.62 if MOBILE else 1.0)
            self.birds.append(dict(img=img, sx=sx, sy=sy, ang=ang, dist=dist,
                                   off=i / 26.0, ph=rng.uniform(0, 1), curl=rng.uniform(-0.25, 0.25)))
        self._make_waves()

    def _make_waves(self):
        rng = np.random.default_rng(11)
        span = H - HORIZON - 16
        waves = []
        for _ in range(round(150 * W / K / 2048)):           # wavelets across the whole sea, denser toward the horizon
            d = rng.uniform(0, 1) ** 1.5
            waves.append(dict(d=d, x=rng.uniform(-100, W + 100), y=HORIZON + 14 + span * d,
                              L=(26 + 230 * d) * U * rng.uniform(0.45, 1.0), th=(1.5 + 5.5 * d) * U,
                              amp=(10 + 46 * d) * U, k=int(rng.integers(1, 3)), ph=rng.uniform(0, 1),
                              fk=int(rng.integers(1, 4)), fph=rng.uniform(0, 1), moon=False))
        mx = self.moon_c[0]
        for _ in range(round(70 * W / K / 2048)):            # the moon path: more, brighter wavelets under the moon
            d = rng.uniform(0, 1) ** 1.2
            spread = self.moon_rad * (0.55 + 1.4 * d)
            waves.append(dict(d=d, x=mx + rng.normal(0, 0.55) * spread, y=HORIZON + 12 + span * d,
                              L=(30 + 120 * d) * U * rng.uniform(0.5, 1.0), th=(1.5 + 5 * d) * U,
                              amp=(4 + 14 * d) * U, k=int(rng.integers(1, 3)), ph=rng.uniform(0, 1),
                              fk=int(rng.integers(2, 5)), fph=rng.uniform(0, 1), moon=True))
        self.waves = sorted(waves, key=lambda w: w["y"])
        self.water_glow = glow_sprite(int(self.moon_rad * 2.6), power=1.6, color=(0xC9, 0xB0, 0xFF))

    def _sea(self, img, t):
        tau = 2 * math.pi
        img.alpha_composite(self.water, (0, HORIZON))
        # soft light pool under the moon, breathing with the halo
        g = self.water_glow
        gw, gh = g.width, int(g.height * 1.35)
        gg = np.array(g.resize((gw, gh), Image.BILINEAR))
        gg[..., 3] = (gg[..., 3] * (0.30 + 0.06 * math.sin(tau * 2 * t))).astype(np.uint8)
        img.alpha_composite(Image.fromarray(gg), (int(self.moon_c[0] - gw / 2), HORIZON - gh // 5))
        over = Image.new("RGBA", (W, H - HORIZON + 20), (0, 0, 0, 0))
        dr = ImageDraw.Draw(over)
        mx = self.moon_c[0]
        for w in self.waves:
            x = w["x"] + w["amp"] * math.sin(tau * (w["k"] * t + w["ph"]))
            life = math.sin(math.pi * ((w["fk"] * t + w["fph"]) % 1.0))     # fades in and out
            ln = w["L"] * (0.65 + 0.35 * life)
            y = w["y"] - HORIZON
            # how much this wavelet catches the moonlight
            ref = math.exp(-(((x - mx) / (self.moon_rad * (0.7 + 1.6 * w["d"]))) ** 2))
            if w["moon"]:
                ref = max(ref, 0.65)
            c = tuple(int(WAVE_LIGHT[i] * (1 - ref) + MOON_PATH[i] * ref) for i in range(3))
            a_hi = int((70 + 150 * ref) * life * (0.55 + 0.45 * w["d"]))
            a_lo = int(90 * life * (0.4 + 0.6 * w["d"]) * (1 - 0.6 * ref))
            th = w["th"]
            # trough under the crest gives the wavelet some body
            dr.rounded_rectangle([x - ln / 2, y + th * 0.6, x + ln / 2, y + th * 1.7], th / 2,
                                 fill=WAVE_DARK + (a_lo,))
            dr.rounded_rectangle([x - ln / 2, y, x + ln / 2, y + th], th / 2, fill=c + (a_hi,))
        over = over.filter(ImageFilter.GaussianBlur(0.8))
        img.alpha_composite(over, (0, HORIZON))

    def _plane(self, img, t):
        """Cruises left → right above the logo, climbing slightly; nose aligned with the
        path, blinking light, fading contrail. Off-screen for the last 10% of the loop."""
        u = t / 0.9
        if u >= 1:
            return
        pw, ph = self.plane.size
        x0, x1 = -pw - 60, W + pw + 60
        def pos(v):
            return x0 + (x1 - x0) * v, PLANE_Y0 - PLANE_DY * v - 40 * U * math.sin(math.pi * v)
        x, y = pos(u)
        xa, ya = pos(min(u + 0.002, 1))
        heading = math.degrees(math.atan2(ya - y, xa - x))          # screen angle of travel
        # nose follows the direction of travel (PIL rotates counter-clockwise)
        pl = self.plane.rotate(-heading, resample=Image.BICUBIC, expand=True)
        hr = math.radians(heading)
        tail = (x - math.cos(hr) * pw * 0.42, y - math.sin(hr) * pw * 0.42)
        over = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(over)
        # contrail: soft vapour puffs that widen, drift and fade out behind the tail
        n = 26
        for i in range(n):
            v = u - 0.006 * (i + 1)
            if v <= 0:
                break
            px, py = pos(v)
            f = i / n
            r = 2.0 + 9.0 * f
            a = int(80 * (1 - f) ** 2.2)
            cx, cy = px - (x - tail[0]), py - (y - tail[1]) + 5 * f
            d.ellipse([cx - r, cy - r * 0.6, cx + r, cy + r * 0.6], fill=LILAC + (a,))
        img.alpha_composite(over.filter(ImageFilter.GaussianBlur(5)))
        img.alpha_composite(pl, (int(x - pl.width / 2), int(y - pl.height / 2)))
        if (t * 10) % 1.0 < 0.18:                                     # strobe light, 1 Hz
            ImageDraw.Draw(img).ellipse([x - 2.5, y - 1.5, x + 2.5, y + 3.5], fill=(255, 255, 255, 255))

    def _birds(self, img, t):
        tau = 2 * math.pi
        for b in self.birds:
            p = (t + b["off"]) % 1.0
            e = p ** 1.15
            a = b["ang"] + b["curl"] * e
            x = b["sx"] + b["dist"] * e * math.cos(a) + 6 * math.sin(tau * (2 * t + b["ph"]))
            y = b["sy"] + b["dist"] * e * math.sin(a) - 80 * U * e
            alpha = min(1.0, p / 0.08) * min(1.0, (1 - p) / 0.25)
            scale = 0.6 + 0.9 * e                                      # sprite is 2× — 1.2×…3× poster size
            flap = 0.5 + 0.5 * abs(math.cos(tau * (7 * t + b["ph"])))
            im = b["img"]
            bw = max(2, round(im.width * scale))
            bh = max(2, round(im.height * scale * flap))
            s = np.array(im.resize((bw, bh), Image.BILINEAR))
            s[..., 3] = (s[..., 3] * alpha).astype(np.uint8)
            img.alpha_composite(Image.fromarray(s), (round(x - bw / 2), round(y - bh / 2)))

    def frame(self, t):
        tau = 2 * math.pi
        img = self.sky.copy()
        # moon + breathing halo
        gm = 1 + 0.05 * math.sin(tau * 2 * t)
        gs = int(self.glow.width * gm)
        a = np.array(self.glow.resize((gs, gs), Image.BILINEAR))
        a[..., 3] = (a[..., 3] * (0.72 + 0.12 * math.sin(tau * 2 * t))).astype(np.uint8)
        img.alpha_composite(Image.fromarray(a), (int(self.moon_c[0] - gs / 2), int(self.moon_c[1] - gs / 2)))
        img.alpha_composite(self.moon_img, (self.moon_x, self.moon_y))
        img.alpha_composite(self.hills)
        self._plane(img, t)
        img.alpha_composite(self.static)
        wi = self.wheel.frame(-tau * t * (6 / Wheel.N))   # 6 gondola-steps (90°) per loop → seamless
        img.alpha_composite(wi, self.wheel_xy)
        for pimg, px, py, ph in self.palms:
            pad = 16
            img.alpha_composite(sway(pimg, t, 13.0 * U, ph, pad), (px - pad, py))
        self._birds(img, t)
        self._sea(img, t)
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
    # (corner date tag removed 23.12 — the date lives in the lockup)

    print("recolours")
    recolor_png(os.path.join(SUMMER, "State=Horizontal.png"), os.path.join(OUT, "footer-logo.png"), PLUM)
    recolor_svg(os.path.join(SUMMER, "corner-subtract.svg"), os.path.join(OUT, "corner-subtract.svg"), {"#FAF4E9": "#F9F1FA"})
    recolor_svg(os.path.join(SUMMER, "icons", "check-circle.svg"), os.path.join(OUT, "icons", "check-circle.svg"), {"#F3746F": "#4D0CFE"})
    recolor_svg(os.path.join(SUMMER, "icons", "outline-calendar.svg"), os.path.join(OUT, "icons", "outline-calendar.svg"), {"#483F3B": "#422580"})

    if "--mobile" in sys.argv:
        use_mobile()
        print("scene (mobile, portrait)")
        scene = Scene(build_layers(src[0]), SECONDS)
        scene.frame(0.0).resize((720, 1280), Image.LANCZOS).save(
            os.path.join(OUT, "hero-poster-mobile.jpg"), quality=86, optimize=True, progressive=True)
        if "--no-video" not in sys.argv:
            encode(scene, os.path.join(OUT, "hero-video-mobile.mp4"))
        return

    print("scene")
    scene = Scene(build_layers(src[0]), SECONDS)
    f0 = scene.frame(0.0)
    f0.resize((1920, 1080), Image.LANCZOS).save(os.path.join(OUT, "hero-poster.jpg"), quality=88, optimize=True, progressive=True)
    # lineup header: same scene, 2.32:1 crop keeping hills + some water (like the summer banner)
    ch = round(W / (1392 / 600))
    y0 = H - ch
    f0.crop((0, y0, W, H)).resize((1392, 600), Image.LANCZOS).save(os.path.join(OUT, "banner-lineup.png"), optimize=True)
    f0.save(os.path.join(os.path.dirname(OUT), "..", "_tools", "preview-frame0.png"))

    if "--no-video" in sys.argv:
        return
    encode(scene, os.path.join(OUT, "hero-video.mp4"))


_SCENE = None


def _frame_bytes(t):
    return _SCENE.frame(t).tobytes()


def encode(scene, out):
    print("video", os.path.basename(out))
    n = FPS * SECONDS
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "20",
           "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-pix_fmt", "yuv420p",
           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-movflags", "+faststart", "-an", out]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    # frames are independent: render them on several cores (fork shares the prepared scene)
    global _SCENE
    _SCENE = scene
    with multiprocessing.get_context("fork").Pool(max(1, (os.cpu_count() or 2) - 2)) as pool:
        for i, data in enumerate(pool.imap(_frame_bytes, [i / n for i in range(n)])):
            proc.stdin.write(data)
            if i % 48 == 0:
                print(f"  frame {i}/{n}")
    proc.stdin.close()
    proc.wait()
    print("  ->", out, os.path.getsize(out) // 1024, "KB")


if __name__ == "__main__":
    main()
