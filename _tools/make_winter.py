#!/usr/bin/env python3
"""
Creates the WINTER edition of the site (winter/) from the SUMMER site (repo root).

One-time generator. After it runs, winter/ is its own site and is edited directly —
re-running would overwrite those edits, so it refuses unless --force is given.

What it does, per file:
  1. paths: shared content (artist photos, gallery, fonts, sponsors…) stays in
     ../Graphig assets/; the winter-specific graphics come from ./assets/
     (built by _tools/winter_assets.py).
  2. colours: every summer palette colour → its winter counterpart (COLOR_MAP / RGB_MAP),
     in hex, %23-encoded hex (inline SVG data URLs) and rgb()/rgba() triplets.
  3. index.html: the "40" hero lockup → the client's winter lockup, countdown → 18.2.27,
     Pass / hotel-package banners → plain winter-colour rectangles (placeholders).
  4. a small <style id="winter-theme"> block for the few things a colour swap can't do.

Usage:  python3 _tools/make_winter.py [--force]
"""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "winter")

PAGES = ["index.html", "lineup.html", "show.html", "about.html", "faq.html", "contact.html",
         "merch.html", "plaza.html", "past-artists.html", "article.html", "article-hava.html",
         "article-port.html"]
OTHER = ["footer.js", "page-transitions.js", "page-transitions.css", "State=Vertical.svg",
         "site.webmanifest"]

# ── Palette: summer → winter ───────────────────────────────────────────────
# Winter brand (from the client's WINTER_JAZZ27 artwork):
#   violet #4D0CFE · plum #422580 · lilac #F7DCF0 · red #ED1C24 · pink #E873AE · peach #FEAA6B
COLOR_MAP = {
    # brand roles
    "FF0066": "4D0CFE",  # --primary / --orange / --red (magenta)  → electric violet
    "002D87": "422580",  # --text / --muted / ticker (navy)          → plum
    "892CA0": "E873AE",  # --pink (purple)                           → pink
    "FFCC00": "FEAA6B",  # --yellow                                  → peach
    "F6BD0B": "FEAA6B",  # gold sun icons                            → peach
    "0099FD": "ED1C24",  # --teal (sea blue)                         → red
    "E6D8D6": "F7DCF0",  # featuring tag / ticker text               → lilac
    # surfaces
    "FAF4E9": "F9F1FA",  # --bg       cream        → lilac white
    "F3E9D6": "F3E3F2",  # --bg2
    "FFFDF8": "FFFCFE",  # --card-bg / --on-accent
    "F8F4EE": "FAF3FA", "F3F1EA": "F5EEF5", "F2EBE8": "F4EAF3", "F5EFE6": "F7EEF6",
    "FFF7E7": "FDF0FA", "FFDCC0": "F3CFEA", "D5C9B0": "D9C8E8", "C5B09A": "C3B2DA",
    # text variants (contrast-checked on the light background)
    "CF4943": "4D0CFE",  # --orange-btn
    "C93C36": "3F0AD6",  # --orange-text
    "7A5C00": "9A4B14",  # --yellow-text
    "086665": "B8141B",  # --teal-text
    "A07A00": "A8521A", "B07A00": "C2621E", "FFB23F": "FEAA6B", "FF6F6F": "F0555B",
    "A0205A": "B8141B", "591D68": "422580", "2FD3D6": "E873AE",
    "006D6D": "B8141B", "006D6C": "B8141B",
    # warm browns / dark navies (photo overlays, dark panels) → violet darks
    "483F3B": "3E3466", "5A4636": "4A3A7A", "8A7256": "7E6AB0", "8F7152": "8370B5",
    "4A3626": "3A2475", "3A2A1E": "2B1863", "2D2219": "21124F", "1A1410": "140A33",
    "2D2726": "2A1F4A", "1A1030": "1A0F40", "1A1025": "1A0F3A", "0D1A2A": "160B3D",
    "0A1525": "120838",
    # summer-only legacy colours that some pages still carry
    "F3746F": "4D0CFE", "E0560B": "4D0CFE",
}
RGB_MAP = {
    "255,0,102": "77,12,254",
    "0,45,135": "66,37,128",
    "58,42,30": "66,37,128",
    "82,22,72": "66,37,128",
    "250,244,233": "249,241,250",
    "255,253,248": "255,252,254",
    "245,239,230": "247,238,246",
    "230,216,214": "247,220,240",
    "137,44,160": "232,115,174",
    "255,110,180": "232,115,174",
    "255,204,0": "254,170,107",
    "255,210,52": "254,170,107",
    "255,140,66": "254,170,107",
    "255,235,140": "254,200,160",
    "255,245,190": "255,236,246",
    "0,153,253": "237,28,36",
    "255,45,85": "237,28,36",
    "224,86,11": "237,28,36",
    "0,200,200": "232,115,174",
    "0,220,230": "247,220,240", "0,200,255": "247,220,240", "0,200,230": "247,220,240",
    "26,20,16": "20,10,51",
    "40,26,16": "33,18,79",
    "42,26,18": "33,18,79",
    "45,39,38": "42,31,74",
    "138,114,86": "126,106,176",
    "109,59,22": "110,40,140",
    "13,14,26": "16,10,40",
    "0,8,18": "14,6,40", "0,10,20": "14,6,40",
}

# winter-specific graphics (built by winter_assets.py)
ASSET_SWAP = {
    "../Graphig assets/hero-video.mp4": "./assets/hero-video.mp4",
    "../Graphig assets/hero-poster.jpg": "./assets/hero-poster.jpg",
    "../Graphig assets/banner-lineup.png?v=2": "./assets/banner-lineup.png",
    "../Graphig assets/State=Horizontal.png?v=2": "./assets/footer-logo.png",
    "../Graphig assets/corner-subtract.svg": "./assets/corner-subtract.svg",
    "../Graphig assets/icons/check-circle.svg": "./assets/icons/check-circle.svg",
    "../Graphig assets/icons/outline-calendar.svg": "./assets/icons/outline-calendar.svg",
    # merch photos re-made in winter colours (Magnific, from the summer photos + the client poster)
    **{f"../Graphig assets/merch/merch-{k}.jpg": f"./assets/merch/merch-{k}.jpg"
       for k in ("shirt", "bottle", "cap", "hoodie", "poster", "tote")},
    "../Graphig assets/merch/merch-vinyl-home.png": "./assets/merch/merch-vinyl-home.png",
}

WINTER_STYLE = """
  <!-- ── WINTER EDITION 2027 ─────────────────────────────────────────────
       Generated by _tools/make_winter.py. Overrides that a colour swap can't express.
       Injected right before </body> so it wins over the page's own <style> blocks. -->
  <style id="winter-theme">
    /* buttons: one flat colour — pink — instead of a gradient (Milka, 23.12);
       plum type on pink (white on pink fails contrast) */
    :root { --btn-gradient: linear-gradient(#E873AE, #E873AE); }
    .nav-btn-primary, .btn-primary, .pill-btn.active, .merch-badge, .show-panel-headliner-badge,
    .show-panel-ticket-btn, .show-panel-ticket-btn:hover, .show-card-tickets-link, .show-drawer-cta,
    .vinyl-banner-badge, .vinyl-banner-buy, .show-perf-ticket-btn, .faq-cta-btn-primary { color: #422580; }
    /* ticker: electric violet bar with peach label, as the poster */
    /* no visible scrollbar anywhere — pages still scroll normally (Milka, 23.12) */
    * { scrollbar-width: none !important; -ms-overflow-style: none !important; }
    ::-webkit-scrollbar, *::-webkit-scrollbar { display: none !important; width: 0 !important; height: 0 !important; }
    /* some pages paint these with their own violet gradient — force the flat pink */
    .nav-btn-primary, .cta-btn, .contact-submit { background: #E873AE !important; color: #422580 !important; }
    .ticker-bar { background: #4D0CFE; }
    .ticker-label { color: #FEAA6B; }
    /* footer legal links: summer used --teal (now red) — unreadable on plum */
    .footer-bottom a { color: #FEAA6B; }
    /* artist tags: the client's four brand colours toned down to pastel, plum type
       (client via Milka, 23.12) — home line-up, past artists and anywhere else they appear */
    :root { --pastel-pink: #F4B9D6; --pastel-red: #F7999C; --pastel-peach: #FEC9A1; --pastel-violet: #B89EFF; }
    #artist-lineup-text {
      --day-1: var(--pastel-pink); --day-2: var(--pastel-red);
      --day-3: var(--pastel-peach); --day-4: var(--pastel-violet);
    }
    .alt-artist-btn[data-day], .alt-artist-btn[data-day]:hover { --pill-text: #422580 !important; }
  </style>
"""

INDEX_STYLE = """
  <style id="winter-theme-home">
    /* winter hero lockup (client artwork) is wide ~3:1 instead of the 1.34:1 "40" mark */
    .hero-main-logo { width: min(820px, 62vw, 150vh); }
    /* no "scroll down" cue in the hero (Milka, 23.12) */
    .hero-scroll-cue { display: none !important; }
    /* corner date tag removed — the date sits in the lockup; logo moves up */
    .hero-main-content { top: 33%; }
    /* the <picture> wrappers (phone vs desktop art) must not change the desktop layout:
       its <source> renders as a block here, which would add a flex gap above the logo */
    .hero-bg-pic { display: contents; }
    .hero-logo-pic { display: flex; width: 100%; justify-content: center; align-items: center; }
    @media (max-width: 768px) {
      /* phones: own portrait video (the whole poster scene) + the stacked lockup, centred
         in the sky above the hills — the hills start at ~55% of the banner (Milka, 23.12) */
      /* short/wide phones crop the portrait video top+bottom: crop the sky, not the
         town, so the skyline stays above the countdown card */
      .hero-bg-video, .hero-bg-fallback { object-position: center bottom !important; }
      .hero-main-content {
        top: auto; flex: 0 0 auto; height: 52%;
        padding: 30px 12px 0; justify-content: center;
      }
      .hero-logo-pic { height: 100%; min-height: 0; }
      .hero-main-logo {
        width: min(260px, 70%); height: auto; max-height: 90%;
        object-fit: contain;
      }
    }
    @media (max-width: 768px) and (max-aspect-ratio: 3/5) {
      /* tall phones (no vertical crop): the hills start lower, give the lockup more room */
      .hero-main-content { height: 55%; }
    }
    @media (max-width: 768px) and (min-aspect-ratio: 2/3) {
      /* short phones (iPhone SE…): the hills sit higher once the sky is cropped */
      .hero-main-content { height: 46%; padding-top: 24px; }
    }
    /* Free-entry Pass + hotel-package banners: plain winter rectangles until the
       client sends winter artwork for them */
    .pass-bg, .hotel-banner { background-image: none !important; }
    .pass-bg { background-color: #4D0CFE !important; }
    .pass-title-line1, .pass-title-line2 { color: #F7DCF0; }
    .pass-badge { background: #FEAA6B; color: #422580; }
    .hotel-banner { background-color: #422580 !important; }
    .hotel-banner-title .title-line1, .hotel-banner-title .title-line2,
    .hotel-banner-sub { color: #F7DCF0; }
  </style>
"""


PAGE_STYLE = {
    "past-artists.html": """
  <style id="winter-theme-past">
    /* past-artist pills: the four pastel tints in turn, as the home line-up cloud */
    .past-artists-grid .alt-artist-btn:nth-child(4n+2) { --pill-bg: var(--pastel-pink) !important; }
    .past-artists-grid .alt-artist-btn:nth-child(4n+3) { --pill-bg: var(--pastel-peach) !important; }
    .past-artists-grid .alt-artist-btn:nth-child(4n+4) { --pill-bg: var(--pastel-red) !important; }
  </style>
""",
    "lineup.html": """
  <style id="winter-theme-lineup">
    /* header art: winter scene — shift so the moon + hills (not the water) sit in view */
    .page-hero-bg-img { top: calc(var(--ticker-h) + var(--nav-h) - 346px); }
    @media (max-width: 700px) {   /* = lineup.html's own mobile breakpoint */
      .page-hero-bg-img { top: calc(var(--ticker-h) + var(--nav-h) - 272px); }
    }
  </style>
""",
}


def recolor(s):
    def hex_sub(m):
        pre, h = m.group(1), m.group(2).upper()
        if len(h) == 3:
            return m.group(0)
        new = COLOR_MAP.get(h)
        return pre + new if new else m.group(0)
    s = re.sub(r"(#|%23)([0-9A-Fa-f]{6})(?![0-9A-Fa-f])", hex_sub, s)

    def rgb_sub(m):
        key = ",".join(x.strip() for x in m.group(2).split(","))
        new = RGB_MAP.get(key)
        return m.group(1) + new if new else m.group(0)
    s = re.sub(r"(rgba?\(\s*)(\d+\s*,\s*\d+\s*,\s*\d+)", rgb_sub, s, flags=re.I)
    # --*-rgb: r,g,b custom properties
    s = re.sub(r"(--[\w-]*rgb\s*:\s*)(\d+\s*,\s*\d+\s*,\s*\d+)",
               lambda m: m.group(1) + RGB_MAP.get(",".join(x.strip() for x in m.group(2).split(",")), m.group(2)), s)
    return s


def repath(s):
    s = s.replace("./Graphig assets/", "../Graphig assets/")
    for f in ("favicon", "apple-touch-icon", "android-chrome"):
        s = s.replace(f'"./{f}', f'"../{f}')
    for a, b in ASSET_SWAP.items():
        s = s.replace(a, b)
    return s


def one(s, old, new, label):
    n = s.count(old)
    if n != 1:
        raise SystemExit(f"index.html: expected exactly one '{label}', found {n}")
    return s.replace(old, new)


def winter_index(s):
    # hero lockup: inline "40" SVG → winter lockup image
    a = s.index('<svg class="hero-main-logo"')
    b = s.index("</svg>", a) + len("</svg>")
    assert "<svg" not in s[a + 4:b - 6], "nested svg inside hero logo"
    s = s[:a] + ('<picture class="hero-logo-pic">'
                 '<source media="(max-width: 768px)" srcset="./assets/hero-lockup-vertical.png?v=2" width="1047" height="1377">'
                 '<img class="hero-main-logo" src="./assets/hero-lockup.svg" '
                 'alt="Red Sea Jazz Festival — מהדורת חורף #16 · 18–20.2.27 · סופשבוע של ג׳אז באילת" '
                 'width="925" height="303" fetchpriority="high"></picture>') + s[b:]
    # phones get their own portrait cut of the video (and its first frame as poster/fallback)
    s = one(s, '<source src="./assets/hero-video.mp4" type="video/mp4">',
            '<source src="./assets/hero-video-mobile.mp4?v=3" type="video/mp4" media="(max-width: 768px)">\n'
            '        <source src="./assets/hero-video.mp4" type="video/mp4">', "hero video source")
    a = s.index('<img class="hero-bg-fallback"')
    b = s.index(">", a) + 1
    s = s[:a] + ('<picture class="hero-bg-pic"><source media="(max-width: 768px)" '
                 'srcset="./assets/hero-poster-mobile.jpg?v=3" width="720" height="1280">'
                 + s[a:b] + '</picture>') + s[b:]
    a = s.index("</video>", s.index('<video class="hero-bg-video"')) + len("</video>")
    s = s[:a] + '''
      <script>
        /* phones: portrait poster frame too. <source media> is only read at load, so when the
           width crosses 768px (resized window, rotated tablet) reload the matching cut */
        (function (video) {
          var mq = matchMedia('(max-width: 768px)');
          function poster() { video.poster = mq.matches ? './assets/hero-poster-mobile.jpg?v=3' : './assets/hero-poster.jpg'; }
          poster();
          mq.addEventListener('change', function () { poster(); video.load(); video.play().catch(function () {}); });
        })(document.currentScript.previousElementSibling);
      </script>''' + s[a:]
    # corner date tag: removed (Milka, 23.12) — the date is in the client's lockup
    s, n = re.subn(r'\n\s*<img class="hero-date-badge"[^>]*>', "", s)
    assert n == 1, "hero date badge not found"
    s = one(s, "new Date('2026-11-11T18:00:00')", "new Date('2027-02-18T18:00:00')", "countdown target")
    # Pass + hotel banners → flat colour (placeholders)
    s = s.replace("background-image: url('../Graphig assets/pass-banner-bg-v2.png');",
                  "background-image: none; background-color: #422580;")
    s = s.replace("background-image: url('../Graphig assets/hotel-banner-bg-v2.png');",
                  "background-image: none; background-color: #4D0CFE;")
    s = s.replace("background-image: url('../Graphig assets/hotel-banner-bg-mobile.png');",
                  "background-image: none; background-color: #4D0CFE;")
    s = one(s, "</body>", INDEX_STYLE + "</body>", "</body>")
    return s


def main():
    force = "--force" in sys.argv
    if os.path.exists(os.path.join(OUT, "index.html")) and not force:
        sys.exit("winter/ already exists and may contain manual edits. Use --force to overwrite.")
    os.makedirs(OUT, exist_ok=True)
    for name in PAGES + OTHER:
        s = open(os.path.join(ROOT, name), encoding="utf-8").read()
        s = recolor(repath(s))
        if name.endswith(".html"):
            if name == "index.html":
                s = winter_index(s)
            # edition label: the artist line-up heading/CTA/nav say 2027 (Milka, 23.12)
            s = s.replace("2026 Artists", "2027 Artists")
            if name == "past-artists.html":
                # past-artist pills: violet bg — lilac type (as the poster) instead of plum
                s = one(s, "--pill-bg:var(--primary);--pill-text:#422580;",
                        "--pill-bg:var(--pastel-violet);--pill-text:#422580;", "past-artist pill colours")
            if name in PAGE_STYLE:
                s = one(s, "</body>", PAGE_STYLE[name] + "</body>", f"</body> in {name}")
            s = one(s, "</body>", WINTER_STYLE + "</body>", f"</body> in {name}")
        open(os.path.join(OUT, name), "w", encoding="utf-8").write(s)
        print("  winter/" + name)
    # leftovers check: summer palette colours that survived
    left = {}
    for name in PAGES + OTHER:
        s = open(os.path.join(OUT, name), encoding="utf-8").read()
        for h in ("FF0066", "002D87", "892CA0", "FFCC00", "0099FD", "FAF4E9", "F6BD0B"):
            n = len(re.findall("#" + h, s, flags=re.I))
            if n:
                left[f"{name}:{h}"] = n
    print("summer colours left:", left or "none")


if __name__ == "__main__":
    main()
