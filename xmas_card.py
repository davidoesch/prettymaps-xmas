#!/usr/bin/env python
"""Personal Christmas postcard (A6 portrait, front + back) built around a prettymaps map.

Example:
    .venv-pm/bin/python xmas_card.py --name "Wilhelm Tell" \
        --address "Bundesplatz 2, 3000 Bern, Schweiz"

Outputs (in --out): karte_vorne.{pdf,png}, karte_hinten.{pdf,png}, karte_vorschau.png
All files include 3 mm bleed (111 x 154 mm); the trim size is A6 (105 x 148 mm).
"""
from __future__ import annotations

import argparse
import math
import warnings
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import osmnx as ox  # noqa: E402
import geopandas as gp  # noqa: E402
from matplotlib import font_manager as fm  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.patches import (  # noqa: E402
    Circle,
    FancyBboxPatch,
    Polygon as MplPolygon,
    Rectangle,
    PathPatch,
)
from matplotlib.path import Path as MplPath  # noqa: E402
from matplotlib.textpath import TextPath  # noqa: E402
from shapely.geometry import Point  # noqa: E402

import prettymaps  # noqa: E402

warnings.filterwarnings("ignore")

HERE = Path(__file__).resolve().parent
FONT_DIR = HERE / "fonts"

# ----------------------------------------------------------------------------
# Geometry of the card (millimetres)
# ----------------------------------------------------------------------------
BLEED = 3.0
TRIM_W, TRIM_H = 105.0, 148.0
W, H = TRIM_W + 2 * BLEED, TRIM_H + 2 * BLEED
MM = 1 / 25.4  # inch per mm
PT2MM = 25.4 / 72
DPI = 300

# ----------------------------------------------------------------------------
# Palette
# ----------------------------------------------------------------------------
NIGHT = "#0E2620"
NIGHT_LIGHT = "#1A3D33"
GOLD = "#C9A227"
GOLD_LIGHT = "#EBD38A"
GOLD_DARK = "#8C6D12"
SNOW = "#F7F3EA"
CREAM = "#EFE8D8"
INK = "#2B2B2B"
CRANBERRY = "#A4161A"
RED = "#C8102E"
PINE = "#2E6B4F"
FIR = "#1F4D3A"
ICE = "#BFD9E0"
HOLLY = "#1E5A3C"
HOLLY_LIGHT = "#2F7A52"


# ----------------------------------------------------------------------------
# Fonts
# ----------------------------------------------------------------------------
def load_fonts():
    files = {
        "script": "GreatVibes-Regular.ttf",
        "serif": "CormorantGaramond.ttf",
        "italic": "CormorantGaramond-Italic.ttf",
        "caps": "Cinzel.ttf",
    }
    props = {}
    for key, fname in files.items():
        path = FONT_DIR / fname
        fm.fontManager.addfont(str(path))
        props[key] = fm.FontProperties(fname=str(path))
    props["symbol"] = fm.FontProperties(family="DejaVu Sans")
    return props


# ----------------------------------------------------------------------------
# Map
# ----------------------------------------------------------------------------
def map_layers_and_style():
    k = 1.6  # street widths (metres) scaled up for a small print
    layers = {
        "perimeter": {},
        "streets": {
            "width": {
                "motorway": 6 * k,
                "trunk": 6 * k,
                "primary": 5 * k,
                "secondary": 4.5 * k,
                "tertiary": 4 * k,
                "residential": 3.2 * k,
                "living_street": 3 * k,
                "unclassified": 3 * k,
                "service": 2 * k,
                "track": 1.1 * k,
                "pedestrian": 2 * k,
                "cycleway": 1.0 * k,
                "footway": 0.8 * k,
                "path": 0.8 * k,
            }
        },
        "railway": {
            "tags": {"railway": ["rail", "light_rail"]},
            "width": {"rail": 2 * k, "light_rail": 2 * k},
        },
        "waterway": {
            "tags": {"waterway": ["river", "stream"]},
            "width": {"river": 18, "stream": 5},
        },
        "building": {"tags": {"building": True}},
        "water": {"tags": {"natural": ["water", "bay"]}},
        "forest": {"tags": {"landuse": "forest", "natural": "wood"}},
        "green": {
            "tags": {
                "landuse": ["grass", "meadow", "orchard", "village_green", "recreation_ground"],
                "leisure": ["park", "garden", "pitch", "playground", "sports_centre"],
            }
        },
        "farmland": {"tags": {"landuse": ["farmland", "farmyard"]}},
    }
    style = {
        "perimeter": {"fc": SNOW, "ec": "none", "lw": 0, "zorder": 0},
        "farmland": {"fc": "#F1EBDD", "ec": "#E3DACA", "lw": 0.25, "zorder": 1},
        "green": {"fc": "#DDE6D6", "ec": "#C9D4C1", "lw": 0.25, "zorder": 2},
        "forest": {
            "fc": FIR,
            "ec": "#163829",
            "hatch": "..",
            "hatch_c": "#2B6249",
            "lw": 0.3,
            "zorder": 3,
        },
        "water": {"fc": ICE, "ec": "#8DB5C0", "lw": 0.3, "zorder": 4},
        "waterway": {"fc": ICE, "ec": "#8DB5C0", "lw": 0.2, "zorder": 4},
        "streets": {"fc": INK, "ec": INK, "lw": 0, "zorder": 5},
        "railway": {"fc": "#6B6B6B", "ec": "#6B6B6B", "lw": 0, "zorder": 5},
        "building": {
            "palette": [CRANBERRY, RED, GOLD, PINE, CRANBERRY, RED],
            "ec": INK,
            "lw": 0.18,
            "zorder": 6,
        },
    }
    return layers, style


def draw_map(ax, latlon, radius, seed=7):
    np.random.seed(seed)  # building colours are drawn with np.random
    layers, style = map_layers_and_style()
    plot = prettymaps.plot(
        latlon,
        layers=layers,
        style=style,
        use_preset=False,
        circle=True,
        radius=radius,
        fig=ax.figure,
        ax=ax,
        credit=False,
        show=False,
    )
    return plot, project_point(latlon)


def project_point(latlon):
    """Project (lat, lon) into the same local UTM CRS prettymaps draws in."""
    g = gp.GeoDataFrame(geometry=[Point(latlon[1], latlon[0])], crs="EPSG:4326")
    p = ox.projection.project_gdf(g).geometry.iloc[0]
    return p.x, p.y


# ----------------------------------------------------------------------------
# Drawing helpers (all in mm, on an axes spanning the full card)
# ----------------------------------------------------------------------------
def card_axes(fig, zorder, facecolor="none"):
    ax = fig.add_axes([0, 0, 1, 1], zorder=zorder)
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.patch.set_alpha(0)
    if facecolor != "none":
        ax.add_patch(Rectangle((0, 0), W, H, fc=facecolor, ec="none", zorder=-10))
    return ax


def star_path(cx, cy, r_out, r_in=None, n=5, rot=90):
    r_in = r_in if r_in is not None else r_out * 0.42
    pts = []
    for i in range(2 * n):
        r = r_out if i % 2 == 0 else r_in
        a = math.radians(rot + i * 180 / n)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def holly_leaf(ax, base, angle_deg, length, width, fc=HOLLY, vein=HOLLY_LIGHT, zorder=20):
    """Spiky holly leaf whose stalk sits at `base`, pointing along `angle_deg`."""
    n_spikes = 4
    upper, lower = [], []
    for i in range(1, 2 * n_spikes + 1):
        t = i / (2 * n_spikes + 1)
        w = width * math.sin(math.pi * t) ** 0.75
        if i % 2 == 0:  # concave notch between spikes
            w *= 0.55
        upper.append((t * length, w))
        lower.append((t * length, -w))
    outline = [(0, 0)] + upper + [(length, 0)] + lower[::-1]
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)
    pts = [(base[0] + x * ca - y * sa, base[1] + x * sa + y * ca) for x, y in outline]
    ax.add_patch(MplPolygon(pts, closed=True, fc=fc, ec="#123a27", lw=0.35, joinstyle="miter", zorder=zorder))
    tip = (base[0] + length * 0.92 * ca, base[1] + length * 0.92 * sa)
    ax.plot([base[0], tip[0]], [base[1], tip[1]], color=vein, lw=0.45, zorder=zorder + 0.1, solid_capstyle="round")


def berry(ax, x, y, r, zorder=22):
    ax.add_patch(Circle((x, y), r, fc=RED, ec="#6E0B12", lw=0.3, zorder=zorder))
    ax.add_patch(Circle((x - r * 0.35, y + r * 0.35), r * 0.28, fc="white", ec="none", alpha=0.75, zorder=zorder + 0.1))


def holly_sprig(ax, x, y, scale=1.0, flip=False, zorder=20):
    s = scale
    m = -1 if flip else 1
    holly_leaf(ax, (x, y), 90 + m * 62, 13 * s, 3.6 * s, zorder=zorder)
    holly_leaf(ax, (x, y), 90 + m * 105, 11 * s, 3.2 * s, fc="#24694A", zorder=zorder - 0.5)
    for dx, dy in [(0.0, 0.6), (1.7 * m, -0.4), (-1.1 * m, -1.3)]:
        berry(ax, x + dx * s, y + dy * s, 1.25 * s, zorder=zorder + 2)


def snowflake_glyph(ax, x, y, size, alpha, fonts, zorder=2):
    ax.text(x, y, "❄", fontproperties=fonts["symbol"], fontsize=size, color="white",
            alpha=alpha, ha="center", va="center", zorder=zorder)


def text_width_mm(s, fontprops, size_pt, tracking=0.0):
    tp = TextPath((0, 0), s, size=size_pt, prop=fontprops)
    return tp.get_extents().width * PT2MM + tracking * max(len(s) - 1, 0)


def tracked_text(ax, x, y, s, fontprops, size_pt, color, tracking, zorder=30, alpha=1.0):
    """Centered text with manual letter spacing (mm between glyphs)."""
    widths = [TextPath((0, 0), c if c != " " else "n", size=size_pt, prop=fontprops).vertices
              for c in s]
    adv = []
    for c in s:
        if c == " ":
            adv.append(size_pt * 0.28 * PT2MM)
        else:
            tp = TextPath((0, 0), c, size=size_pt, prop=fontprops)
            adv.append(tp.get_extents().x1 * PT2MM)
    total = sum(adv) + tracking * (len(s) - 1)
    cx = x - total / 2
    for c, a in zip(s, adv):
        ax.text(cx, y, c, fontproperties=fontprops, fontsize=size_pt, color=color,
                ha="left", va="baseline", zorder=zorder, alpha=alpha)
        cx += a + tracking
    del widths


def glyph_advance_mm(c, fontprops, size_pt):
    """True horizontal advance of a glyph (mm), from the font's metrics."""
    from matplotlib.ft2font import FT2Font

    f = FT2Font(fontprops.get_file())
    f.set_size(size_pt, 72)
    return f.load_char(ord(c)).linearHoriAdvance / 65536 * PT2MM


def arc_text(ax, cx, cy, r, s, fontprops, size_pt, color, center_deg=-90, tracking=0.25,
             zorder=30):
    """Text along a circle (centred visually on radius r). Bottom arcs read left->right, upright."""
    adv = [glyph_advance_mm(c, fontprops, size_pt) + tracking for c in s]
    total = sum(adv) - tracking
    bottom = math.sin(math.radians(center_deg)) < 0
    cap = 0.68 * size_pt * PT2MM
    rb = r + cap / 2 if bottom else r - cap / 2  # baseline radius
    direction = 1 if bottom else -1
    ang = math.radians(center_deg) - direction * (total / 2) / rb
    for c, a in zip(s, adv):
        mid = ang + direction * ((a - tracking) / 2) / rb
        x, y = cx + rb * math.cos(mid), cy + rb * math.sin(mid)
        rot = math.degrees(mid) + (90 if bottom else -90)
        ax.text(x, y, c, fontproperties=fontprops, fontsize=size_pt, color=color, rotation=rot,
                rotation_mode="anchor", ha="center", va="baseline", zorder=zorder)
        ang += direction * a / rb


def gold_frame(ax, inset=6.0, color=GOLD, zorder=40):
    x0, y0 = BLEED + inset, BLEED + inset
    w, h = TRIM_W - 2 * inset, TRIM_H - 2 * inset
    ax.add_patch(Rectangle((x0, y0), w, h, fc="none", ec=color, lw=0.8, zorder=zorder))
    d = 1.3
    ax.add_patch(Rectangle((x0 + d, y0 + d), w - 2 * d, h - 2 * d, fc="none", ec=color, lw=0.3, zorder=zorder))
    # little diamonds at the corners
    for (px, py) in [(x0, y0), (x0 + w, y0), (x0, y0 + h), (x0 + w, y0 + h)]:
        r = 1.5
        ax.add_patch(MplPolygon([(px, py + r), (px + r, py), (px, py - r), (px - r, py)],
                                fc=color, ec="none", zorder=zorder + 1))
    return x0, y0, w, h


def divider(ax, cx, y, half, color=GOLD, zorder=30, lw=0.4):
    gap = 2.4
    ax.plot([cx - half, cx - gap], [y, y], color=color, lw=lw, zorder=zorder, solid_capstyle="round")
    ax.plot([cx + gap, cx + half], [y, y], color=color, lw=lw, zorder=zorder, solid_capstyle="round")
    ax.add_patch(MplPolygon(star_path(cx, y, 1.5, 0.55, n=4, rot=90), fc=color, ec="none", zorder=zorder))
    for sx in (-1, 1):
        ax.add_patch(Circle((cx + sx * (half + 0.9), y), 0.35, fc=color, ec="none", zorder=zorder))


# ----------------------------------------------------------------------------
# Front
# ----------------------------------------------------------------------------
def render_front(args, fonts, latlon):
    fig = Figure(figsize=(W * MM, H * MM), dpi=DPI)

    # --- background: night green with a soft radial glow + snowfall
    bg = card_axes(fig, zorder=0)
    yy, xx = np.mgrid[0:1:300j, 0:1:220j]
    cx_, cy_ = 0.5, 0.58
    d = np.sqrt(((xx - cx_) * W) ** 2 + ((yy - cy_) * H) ** 2) / (0.75 * H)
    c0 = np.array(matplotlib.colors.to_rgb(NIGHT_LIGHT))
    c1 = np.array(matplotlib.colors.to_rgb("#081A15"))
    t = np.clip(d, 0, 1)[..., None] ** 1.3
    img = c0 * (1 - t) + c1 * t
    bg.imshow(img, extent=(0, W, 0, H), origin="lower", interpolation="bicubic", zorder=-5, aspect="auto")

    # bauble geometry
    R_ring = 34.0  # outer gold ring radius (mm)
    bx, by = W / 2, 91.0

    rng = np.random.default_rng(2026)
    text_boxes = [(14, 9, W - 14, 52)]  # keep the lower text block calm

    def free(x, y):
        if (x - bx) ** 2 + (y - by) ** 2 < (R_ring + 8) ** 2:
            return False
        for x0, y0, x1, y1 in text_boxes:
            if x0 < x < x1 and y0 < y < y1:
                return False
        return True

    for n, smin, smax, amin, amax in [(260, 0.6, 1.2, 0.25, 0.5), (110, 1.4, 2.6, 0.35, 0.7), (40, 2.8, 4.2, 0.55, 0.9)]:
        pts = []
        while len(pts) < n:
            x, y = rng.uniform(0, W), rng.uniform(0, H)
            if free(x, y):
                pts.append((x, y))
        pts = np.array(pts)
        bg.scatter(pts[:, 0], pts[:, 1], s=rng.uniform(smin, smax, n), c="white",
                   alpha=float(rng.uniform(amin, amax)), linewidths=0, zorder=1)
    for x, y, s in [(19, 120, 9), (92, 132, 7), (87, 66, 8), (22, 72, 6), (95, 104, 5.5),
                    (16, 98, 5), (30, 136, 5), (78, 140, 4.5), (100, 80, 4.5), (13, 58, 4)]:
        snowflake_glyph(bg, x, y, s, 0.55, fonts)

    # --- map, inside the bauble
    map_r_mm = R_ring - 1.6  # map circle radius on the card
    side = 2 * R_ring
    max_ax = fig.add_axes([(bx - R_ring) / W, (by - R_ring) / H, side / W, side / H], zorder=5)
    plot, (mx, my) = draw_map(max_ax, latlon, args.radius)
    # scale so the map circle (args.radius metres) maps to map_r_mm
    half = args.radius * (R_ring / map_r_mm)
    max_ax.set_xlim(mx - half, mx + half)
    max_ax.set_ylim(my - half, my + half)
    max_ax.set_aspect("equal")
    max_ax.axis("off")
    max_ax.patch.set_alpha(0)

    # --- overlay: rings, cap, holly, house star, text, frame
    ov = card_axes(fig, zorder=10)

    # bauble rim: cream inner ring + gold ring + fine outer line
    ov.add_patch(Circle((bx, by), map_r_mm + 0.35, fc="none", ec=CREAM, lw=1.6, zorder=10))
    ov.add_patch(Circle((bx, by), R_ring - 0.2, fc="none", ec=GOLD, lw=2.6, zorder=11))
    ov.add_patch(Circle((bx, by), R_ring - 0.2, fc="none", ec=GOLD_LIGHT, lw=0.35, zorder=12))
    ov.add_patch(Circle((bx, by), R_ring + 1.6, fc="none", ec=GOLD, lw=0.3, zorder=11, alpha=0.8))
    # glossy highlight arc on the glass, upper left
    th = np.linspace(math.radians(115), math.radians(160), 40)
    rr = map_r_mm - 3.2
    ov.plot(bx + rr * np.cos(th), by + rr * np.sin(th), color="white", lw=2.2, alpha=0.35,
            solid_capstyle="round", zorder=9)
    th2 = np.linspace(math.radians(166), math.radians(174), 10)
    ov.plot(bx + rr * np.cos(th2), by + rr * np.sin(th2), color="white", lw=2.2, alpha=0.35,
            solid_capstyle="round", zorder=9)

    # house marker (map metres -> card mm)
    s = map_r_mm / args.radius
    hx = bx + (mx - mx) * s
    hy = by + (my - my) * s
    ov.add_patch(Circle((hx, hy), 3.2, fc=GOLD_LIGHT, ec="none", alpha=0.25, zorder=13))
    ov.add_patch(Circle((hx, hy), 2.1, fc=GOLD_LIGHT, ec="none", alpha=0.35, zorder=13))
    ov.add_patch(MplPolygon(star_path(hx, hy, 2.6, 1.05), fc=GOLD, ec="white", lw=0.6,
                            joinstyle="miter", zorder=14))

    # cap + thread
    cap_w, cap_h = 13.0, 6.0
    cap_y = by + R_ring - 0.8
    top_frame = BLEED + TRIM_H - 6.0
    loop_r = 2.1
    loop_cy = cap_y + cap_h + loop_r - 0.6
    ov.plot([bx, bx], [loop_cy + loop_r, top_frame], color=GOLD, lw=0.6, zorder=8)
    ov.add_patch(Circle((bx, loop_cy), loop_r, fc="none", ec=GOLD, lw=1.3, zorder=15))
    ov.add_patch(FancyBboxPatch((bx - cap_w / 2, cap_y), cap_w, cap_h,
                                boxstyle="round,pad=0,rounding_size=1.1",
                                fc=GOLD, ec=GOLD_DARK, lw=0.5, zorder=16))
    for i in range(1, 8):
        x = bx - cap_w / 2 + i * cap_w / 8
        ov.plot([x, x], [cap_y + 0.7, cap_y + cap_h - 0.7], color=GOLD_DARK, lw=0.35, zorder=17)
    ov.add_patch(Rectangle((bx - cap_w / 2, cap_y + cap_h - 1.6), cap_w, 0.5, fc=GOLD_LIGHT,
                           ec="none", alpha=0.7, zorder=17))
    # holly at the cap
    holly_sprig(ov, bx - 7.2, cap_y + 1.6, scale=0.95, flip=False, zorder=20)
    holly_sprig(ov, bx + 7.2, cap_y + 1.6, scale=0.95, flip=True, zorder=20)

    # coordinates along the lower arc of the ring
    lat, lon = latlon
    coord = f"{abs(lat):.4f}°{'N' if lat >= 0 else 'S'} · {abs(lon):.4f}°{'E' if lon >= 0 else 'W'}"
    arc_text(ov, bx, by, R_ring + 3.7, coord, fonts["caps"], 5.2, GOLD_LIGHT, center_deg=-90, tracking=0.55)

    # --- text block
    ov.text(W / 2, 47.0, args.greeting, fontproperties=fonts["italic"], fontsize=15.5,
            color=CREAM, ha="center", va="baseline", zorder=30)
    ov.text(W / 2, 31.5, args.name, fontproperties=fonts["script"], fontsize=50,
            color=GOLD, ha="center", va="baseline", zorder=30)
    divider(ov, W / 2, 25.6, 16)
    tracked_text(ov, W / 2, 19.6, f"{args.label} · {args.town}".upper(), fonts["caps"], 7.2, CREAM, tracking=0.75)
    ov.text(W / 2, 14.8, args.wish, fontproperties=fonts["italic"], fontsize=8.6,
            color=GOLD_LIGHT, ha="center", va="baseline", zorder=30)

    gold_frame(ov)
    ov.text(W / 2, BLEED + 6.0 + 2.2, "Karte: © OpenStreetMap-Mitwirkende · gestaltet mit prettymaps",
            fontproperties=fonts["serif"], fontsize=4.3, color="#9DB3A8", ha="center",
            va="baseline", zorder=45)
    return fig, plot


# ----------------------------------------------------------------------------
# Back
# ----------------------------------------------------------------------------
def render_back(args, fonts, plot, latlon):
    fig = Figure(figsize=(W * MM, H * MM), dpi=DPI)
    card_axes(fig, zorder=0, facecolor=SNOW)
    ov = card_axes(fig, zorder=5)
    x0, y0, w, h = gold_frame(ov)
    top = y0 + h

    # --- header
    ov.text(W / 2, top - 14.0, args.back_title, fontproperties=fonts["script"], fontsize=26,
            color=CRANBERRY, ha="center", va="baseline", zorder=30)
    divider(ov, W / 2, top - 20.0, 18)

    # --- message lines + printed signature
    lx0, lx1 = x0 + 7, x0 + w - 7
    line_ys = [top - 30 - i * 7.5 for i in range(4)]
    for y in line_ys:
        ov.plot([lx0, lx1], [y, y], color="#CFC6B0", lw=0.35, zorder=10)
    ov.text(lx1, line_ys[-1] - 7.5, f"Von Herzen, {args.name}", fontproperties=fonts["script"],
            fontsize=15, color=FIR, ha="right", va="baseline", zorder=30)

    # --- holly divider between message and address half
    mid = line_ys[-1] - 14.5
    holly_sprig(ov, W / 2, mid - 0.6, scale=0.42, flip=False, zorder=20)
    holly_sprig(ov, W / 2, mid - 0.6, scale=0.42, flip=True, zorder=20)
    ov.plot([x0 + 7, W / 2 - 7], [mid, mid], color=GOLD, lw=0.4, zorder=10)
    ov.plot([W / 2 + 7, x0 + w - 7], [mid, mid], color=GOLD, lw=0.4, zorder=10)

    # --- stamp box
    sw, sh = 22, 26
    sx, sy = x0 + w - 6 - sw, mid - 6 - sh
    ov.add_patch(Rectangle((sx, sy), sw, sh, fc="none", ec=GOLD, lw=0.5, ls=(0, (2.2, 1.4)), zorder=20))
    ov.add_patch(MplPolygon(star_path(sx + sw / 2, sy + sh / 2 + 1.5, 4.0, 1.6), fc="none", ec=GOLD,
                            lw=0.4, zorder=20))
    ov.text(sx + sw / 2, sy + 4.5, "BRIEFMARKE", fontproperties=fonts["caps"], fontsize=3.8,
            color=GOLD, ha="center", va="baseline", zorder=20)

    # --- address lines
    ax0, ax1 = x0 + 40, x0 + w - 6
    addr_ys = [sy - 5 - i * 8.0 for i in range(4)]
    for y in addr_ys:
        ov.plot([ax0, ax1], [y, y], color="#B9AE95", lw=0.4, zorder=10)

    # --- postmark: faint map of the place inside a gold ring, text around it
    pr = 12.0
    pcx, pcy = x0 + 5 + pr + 5.2, addr_ys[1] + 1.0
    pm = fig.add_axes([(pcx - pr) / W, (pcy - pr) / H, 2 * pr / W, 2 * pr / H], zorder=3)
    pm.axis("off")
    pm.patch.set_alpha(0)
    cx0, cy0 = project_point(latlon)
    disc = Point(cx0, cy0).buffer(args.radius, 128)
    for layer, col, a, kind in [("forest", FIR, 0.22, "poly"), ("water", "#7FA9B6", 0.35, "poly"),
                                ("streets", INK, 0.30, "line"), ("building", CRANBERRY, 0.55, "poly")]:
        g = plot.geodataframes.get(layer)
        if g is None or not len(g):
            continue
        g = ox.projection.project_gdf(g)
        g = g[g.geometry.type.isin(["Polygon", "MultiPolygon"] if kind == "poly"
                                   else ["LineString", "MultiLineString"])]
        if not len(g):
            continue
        g = g.set_geometry(g.geometry.intersection(disc))
        g = g[~g.geometry.is_empty]
        if kind == "poly":
            g.plot(ax=pm, color=col, alpha=a, linewidth=0)
        else:
            g.plot(ax=pm, color=col, alpha=a, linewidth=0.25)
    pm.set_xlim(cx0 - args.radius, cx0 + args.radius)
    pm.set_ylim(cy0 - args.radius, cy0 + args.radius)
    pm.set_aspect("equal")
    pm.add_patch(MplPolygon(star_path(cx0, cy0, args.radius * 0.16, args.radius * 0.065),
                            fc=GOLD, ec="white", lw=0.4, zorder=20))
    ov.add_patch(Circle((pcx, pcy), pr + 0.4, fc="none", ec=GOLD, lw=0.9, zorder=20))
    ov.add_patch(Circle((pcx, pcy), pr + 5.4, fc="none", ec=GOLD, lw=0.4, zorder=20))
    arc_text(ov, pcx, pcy, pr + 2.8, args.label.upper(), fonts["caps"], 4.6, GOLD_DARK,
             center_deg=90, tracking=0.32)
    arc_text(ov, pcx, pcy, pr + 2.8, f"WEIHNACHTEN {args.year}", fonts["caps"], 4.6, GOLD_DARK,
             center_deg=-90, tracking=0.32)
    for side in (-1, 1):
        ov.add_patch(MplPolygon(star_path(pcx + side * (pr + 2.8), pcy, 0.9, 0.35, n=4),
                                fc=GOLD, ec="none", zorder=21))

    # --- footer: map credit
    ov.text(W / 2, y0 + 3.4, "Karte: © OpenStreetMap-Mitwirkende · gestaltet mit prettymaps",
            fontproperties=fonts["serif"], fontsize=4.3, color="#9C927E", ha="center",
            va="baseline", zorder=30)
    return fig


# ----------------------------------------------------------------------------
def save(fig, out: Path, stem: str):
    fig.savefig(out / f"{stem}.png", dpi=DPI)
    fig.savefig(out / f"{stem}.pdf")


def preview(out: Path):
    from PIL import Image

    b = int(round(BLEED * MM * DPI))
    imgs = [Image.open(out / f"karte_{s}.png").convert("RGB") for s in ("vorne", "hinten")]
    imgs = [im.crop((b, b, im.width - b, im.height - b)) for im in imgs]
    gap = 60
    canvas = Image.new("RGB", (imgs[0].width * 2 + gap * 3, imgs[0].height + gap * 2), "#D8D2C4")
    for i, im in enumerate(imgs):
        canvas.paste(im, (gap + i * (im.width + gap), gap))
    canvas.save(out / "karte_vorschau.png")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--name", default="Wilhelm Tell", help="first name / nickname used as the title")
    p.add_argument("--address", default="Bundesplatz 2, 3000 Bern, Schweiz")
    p.add_argument("--label", help="street line shown on the card (default: first part of --address)")
    p.add_argument("--place", help="place shown on the back (default: second part of --address)")
    p.add_argument("--year", type=int, default=2026)
    p.add_argument("--radius", type=float, default=650, help="map radius in metres")
    p.add_argument("--greeting", default="Frohe Weihnachten,")
    p.add_argument("--wish", help="small line at the bottom of the front")
    p.add_argument("--back-title", default="Frohe Festtage")
    p.add_argument("--out", default="out")
    args = p.parse_args()

    parts = [s.strip() for s in args.address.split(",")]
    args.label = args.label or parts[0]
    args.place = args.place or (parts[1] if len(parts) > 1 else "")
    # town without postcode, e.g. "3000 Bern" -> "Bern"
    args.town = " ".join(t for t in args.place.split() if not t.isdigit())
    args.wish = args.wish or f"Herzliche Festtagsgrüsse & ein gutes neues Jahr {args.year + 1}"

    out = HERE / args.out
    out.mkdir(parents=True, exist_ok=True)
    fonts = load_fonts()
    latlon = ox.geocode(args.address)
    print(f"Geocoded {args.address!r} -> {latlon}")

    front, plot = render_front(args, fonts, latlon)
    save(front, out, "karte_vorne")
    back = render_back(args, fonts, plot, latlon)
    save(back, out, "karte_hinten")
    preview(out)
    print(f"Done: {out}")


if __name__ == "__main__":
    main()
