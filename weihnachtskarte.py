#!/usr/bin/env python
"""Folded Christmas card (landscape, 20 x 10 cm closed, 20 x 20 cm opened flat).

    .venv-pm/bin/python weihnachtskarte.py --name "Wilhelm Tell" \
        --address "Bundesplatz 2, 3000 Bern, Schweiz"

Outputs (in --out, sRGB, 300 dpi, PNG + JPG):
    vorderseite   200 x 100 mm  (2362 x 1181 px)  -> front of the folded card
    innenseite    200 x 200 mm  (2362 x 2362 px)  -> whole inside, opened flat (fold in the middle)
    vorschau.png  front + inside side by side
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import numpy as np  # noqa: E402
import osmnx as ox  # noqa: E402
import geopandas as gp  # noqa: E402
import shapely  # noqa: E402
from matplotlib.collections import LineCollection, PolyCollection  # noqa: E402
from matplotlib.colors import to_rgb  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.patches import Circle, Ellipse, PathPatch, Rectangle  # noqa: E402
from matplotlib.patches import Polygon as Poly  # noqa: E402
from matplotlib.path import Path as MPath  # noqa: E402
from scipy.ndimage import gaussian_filter  # noqa: E402

import prettymaps  # noqa: E402
import xmas_card as base  # fonts, star_path, text helpers, layers  # noqa: E402

HERE = Path(__file__).resolve().parent
MM = 1 / 25.4
PT = 72 / 25.4  # points per mm
DPI = 300

# ---------------------------------------------------------------------------
# Palette: teal winter night, parchment land, sage, rust, gold
# ---------------------------------------------------------------------------
TEAL = "#2B5B51"
TEAL_LIGHT = "#3B7365"
TEAL_DARK = "#18392F"
TEAL_INK = "#22443C"
PARCH = "#F3E7CB"
PARCH_DARK = "#E4D3AC"
SAGE = "#8DAE88"
SAGE_DARK = "#5D8865"
PINE = "#2E6650"
PINE2 = "#3E7C5B"
PINE3 = "#5A9068"
RUST = "#B5432F"
BRICK = "#8F2C24"
TAN = "#C9A26B"
APRICOT = "#D98E5F"
GOLD = "#D6B25E"
GOLD_LIGHT = "#F0DCA2"
GOLD_DARK = "#9C7A2C"
SNOW = "#F9F6EF"
SNOW_SHADE = "#D9E3E0"
WINDOW = "#F5D27A"
BARK = "#6B4A2E"
DEER = "#A8643A"
PAPER = "#FBF6EA"
PAPER_EDGE = "#EFE2C4"


# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------
def new_card(w, h):
    fig = Figure(figsize=(w * MM, h * MM), dpi=DPI)
    return fig, layer(fig, w, h, 0)


def layer(fig, w, h, z):
    ax = fig.add_axes([0, 0, 1, 1], zorder=z)
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.patch.set_alpha(0)
    return ax


def fit_tracked(s, fontprops, size, tracking, max_w):
    """Shrink size + tracking until the tracked string fits into max_w mm."""
    while size > 4.5:
        w = base.text_width_mm(s, fontprops, size) + tracking * (len(s) - 1)
        if w <= max_w:
            break
        size *= 0.96
        tracking *= 0.96
    return size, tracking


def lw_mm(mm):
    """line width given in mm -> points"""
    return mm * PT


def textured_bg(ax, w, h, c_center, c_edge, center=(0.5, 0.55), grain=0.03, seed=1, spread=0.8):
    ny = int(h * 5)
    nx = int(w * 5)
    yy, xx = np.mgrid[0:1:ny * 1j, 0:1:nx * 1j]
    d = np.sqrt(((xx - center[0]) * w) ** 2 + ((yy - center[1]) * h) ** 2) / (spread * max(w, h))
    t = np.clip(d, 0, 1)[..., None] ** 1.4
    img = np.array(to_rgb(c_center)) * (1 - t) + np.array(to_rgb(c_edge)) * t
    rng = np.random.default_rng(seed)
    n = gaussian_filter(rng.normal(size=(ny, nx)), 0.8) + 2.5 * gaussian_filter(rng.normal(size=(ny, nx)), 7)
    n = n / np.abs(n).max()
    img = np.clip(img + grain * n[..., None], 0, 1)
    ax.imshow(img, extent=(0, w, 0, h), origin="lower", interpolation="bicubic", zorder=-5, aspect="auto")


def catmull_rom(points, n=24, closed=False):
    p = np.asarray(points, float)
    if closed:
        p = np.vstack([p[-1], p, p[0], p[1]])
    else:
        p = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    out = []
    for i in range(1, len(p) - 2):
        p0, p1, p2, p3 = p[i - 1], p[i], p[i + 1], p[i + 2]
        for t in np.linspace(0, 1, n, endpoint=False):
            t2, t3 = t * t, t * t * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    out.append(p[-2])
    return np.array(out)


# ---------------------------------------------------------------------------
# Illustrated elements (all sizes in mm)
# ---------------------------------------------------------------------------
def snowflake(ax, x, y, r, color=GOLD, lw=0.45, rot=0, alpha=1.0, z=3):
    segs = []
    for k in range(6):
        a = math.radians(rot + 90 + 60 * k)
        ca, sa = math.cos(a), math.sin(a)
        segs.append([(x, y), (x + r * ca, y + r * sa)])
        for frac, bl in [(0.42, 0.34), (0.70, 0.22)]:
            bx, by = x + frac * r * ca, y + frac * r * sa
            for s in (-1, 1):
                b = a + s * math.radians(48)
                segs.append([(bx, by), (bx + bl * r * math.cos(b), by + bl * r * math.sin(b))])
    ax.add_collection(LineCollection(segs, colors=color, linewidths=lw, alpha=alpha, zorder=z,
                                     capstyle="round"))
    ax.add_patch(Circle((x, y), r * 0.13, fc=color, ec="none", alpha=alpha, zorder=z))
    for k in range(6):
        a = math.radians(rot + 90 + 60 * k)
        ax.add_patch(Circle((x + r * math.cos(a), y + r * math.sin(a)), r * 0.07, fc=color, ec="none",
                            alpha=alpha, zorder=z))


def sparkle(ax, x, y, r, color=GOLD_LIGHT, alpha=1.0, z=3):
    ax.add_patch(Poly(base.star_path(x, y, r, r * 0.22, n=4, rot=90), fc=color, ec="none", alpha=alpha,
                      zorder=z))


def xmas_tree(ax, x, y, h, color=PINE, tiers=3, star=True, ornaments=True, rng=None, z=20,
              snow=True):
    rng = rng or np.random.default_rng(int(x * 100 + h * 10))
    trunk_w, trunk_h = h * 0.10, h * 0.12
    ax.add_patch(Rectangle((x - trunk_w / 2, y), trunk_w, trunk_h * 1.3, fc=BARK, ec="none", zorder=z))
    body0 = y + trunk_h
    body_h = h * 0.84 - (h * 0.06 if star else 0)
    width = h * 0.62
    tier_h = body_h * (0.52 if tiers >= 4 else 0.58)
    step = (body_h - tier_h) / max(tiers - 1, 1)
    for i in range(tiers):
        yb = body0 + i * step
        yt = yb + tier_h
        w = width * (1 - 0.62 * i / tiers)
        pts = [(x, yt)]
        for u in np.linspace(1, -1, 17):
            # bottom edge: tips curl up slightly, gentle scallops in between
            py = yb + h * 0.03 * u * u - h * 0.012 * abs(math.sin(u * math.pi * 2.0))
            pts.append((x + u * w / 2, py))
        ax.add_patch(Poly(pts, closed=True, fc=color, ec="none", zorder=z + i * 0.1))
        # shaded right half
        ax.add_patch(Poly([(x, yt), (x + w / 2, yb), (x + w * 0.05, yb + h * 0.02)], closed=True,
                          fc="black", ec="none", alpha=0.12, zorder=z + i * 0.1 + 0.01))
        if snow:
            sx_ = [p[0] for p in pts[2:-1]]
            sy_ = [p[1] + h * 0.014 for p in pts[2:-1]]
            ax.plot(sx_, sy_, color=SNOW, lw=max(0.5, h * 0.055), solid_capstyle="round",
                    solid_joinstyle="round", zorder=z + i * 0.1 + 0.02, alpha=0.95)
        if ornaments:
            for _ in range(2 if h < 15 else 3):
                fy = rng.uniform(0.12, 0.45)
                oy = yb + fy * (yt - yb)
                half = (w / 2) * (1 - fy) * 0.75
                ox_ = x + rng.uniform(-half, half)
                c = rng.choice([RUST, GOLD, SNOW, RUST])
                ax.add_patch(Circle((ox_, oy), max(0.35, h * 0.028), fc=c, ec="none", zorder=z + i * 0.1 + 0.03))
    if star:
        sy = body0 + body_h + h * 0.035
        ax.add_patch(Poly(base.star_path(x, sy, h * 0.075, h * 0.032), fc=GOLD, ec=GOLD_DARK,
                          lw=0.2, zorder=z + 1))


def house(ax, x, y, w, h, wall=RUST, z=20, chimney=True, door=True):
    """x,y = bottom-left corner"""
    rh = h * 0.72
    ov = w * 0.12
    if chimney:
        ax.add_patch(Rectangle((x + w * 0.66, y + h + rh * 0.25), w * 0.13, rh * 0.6, fc=BRICK, ec="none",
                               zorder=z - 0.1))
        ax.add_patch(Rectangle((x + w * 0.64, y + h + rh * 0.8), w * 0.17, rh * 0.12, fc=SNOW, ec="none",
                               zorder=z - 0.05))
    ax.add_patch(Rectangle((x, y), w, h, fc=wall, ec="none", zorder=z))
    ax.add_patch(Rectangle((x + w * 0.55, y), w * 0.45, h, fc="black", alpha=0.10, ec="none", zorder=z + 0.01))
    ax.add_patch(Poly([(x - ov, y + h - h * 0.05), (x + w / 2, y + h + rh), (x + w + ov, y + h - h * 0.05)],
                      fc=SNOW, ec="none", zorder=z + 0.2))
    ax.add_patch(Poly([(x + w / 2, y + h + rh), (x + w + ov, y + h - h * 0.05), (x + w / 2, y + h - h * 0.05)],
                      fc=SNOW_SHADE, ec="none", zorder=z + 0.21))
    if door:
        ax.add_patch(Rectangle((x + w * 0.41, y), w * 0.18, h * 0.5, fc=TEAL_DARK, ec="none", zorder=z + 0.3))
    for wx in (x + w * 0.1, x + w * 0.69):
        ax.add_patch(Circle((wx + w * 0.1, y + h * 0.55), w * 0.2, fc=WINDOW, ec="none", alpha=0.18, zorder=z + 0.25))
        ax.add_patch(Rectangle((wx, y + h * 0.42), w * 0.2, h * 0.27, fc=WINDOW, ec="none", zorder=z + 0.3))
        ax.plot([wx + w * 0.1] * 2, [y + h * 0.42, y + h * 0.69], color=BRICK, lw=0.25, zorder=z + 0.31)
        ax.plot([wx, wx + w * 0.2], [y + h * 0.555] * 2, color=BRICK, lw=0.25, zorder=z + 0.31)


def church(ax, x, y, s, z=20):
    """x,y = bottom-left; s = overall scale (nave width)"""
    house(ax, x + s * 0.35, y, s * 0.75, s * 0.48, wall=PARCH_DARK, z=z, chimney=False)
    tw, th = s * 0.32, s * 0.95
    tx = x
    ax.add_patch(Rectangle((tx, y), tw, th, fc=PARCH, ec="none", zorder=z + 0.5))
    ax.add_patch(Rectangle((tx + tw * 0.55, y), tw * 0.45, th, fc="black", alpha=0.08, ec="none", zorder=z + 0.51))
    ax.add_patch(Poly([(tx - tw * 0.08, y + th), (tx + tw / 2, y + th + s * 0.55), (tx + tw * 1.08, y + th)],
                      fc=RUST, ec="none", zorder=z + 0.6))
    ax.add_patch(Poly([(tx + tw / 2, y + th + s * 0.55), (tx + tw * 1.08, y + th), (tx + tw / 2, y + th)],
                      fc=BRICK, ec="none", zorder=z + 0.61))
    ax.add_patch(Circle((tx + tw / 2, y + th * 0.72), tw * 0.22, fc=GOLD_LIGHT, ec=GOLD_DARK, lw=0.2, zorder=z + 0.7))
    ax.add_patch(Rectangle((tx + tw * 0.32, y + th * 0.3), tw * 0.36, th * 0.22, fc=WINDOW, ec="none",
                           zorder=z + 0.7))
    ax.add_patch(Rectangle((tx + tw * 0.3, y), tw * 0.4, th * 0.2, fc=TEAL_DARK, ec="none", zorder=z + 0.7))
    sy = y + th + s * 0.55 + s * 0.09
    ax.add_patch(Poly(base.star_path(tx + tw / 2, sy, s * 0.09, s * 0.04), fc=GOLD, ec="none", zorder=z + 0.8))


def deer(ax, x, y, s, facing=1, color=DEER, z=22):
    """x,y = hooves centre; s ~ body length (mm)"""
    f = facing

    def P(px, py):
        return (x + f * px * s, y + py * s)

    leg_lw = lw_mm(0.05 * s)
    for lx, knee in ((-0.34, -0.04), (-0.24, 0.03), (0.22, 0.03), (0.31, -0.02)):
        xs_ = [P(lx, 0.55)[0], P(lx + knee, 0.28)[0], P(lx, 0.0)[0]]
        ys_ = [P(lx, 0.55)[1], P(lx + knee, 0.28)[1], y]
        ax.plot(xs_, ys_, color=color, lw=leg_lw, solid_capstyle="round", solid_joinstyle="round", zorder=z)
    ax.add_patch(Ellipse(P(0, 0.66), s * 0.86, s * 0.36, fc=color, ec="none", zorder=z + 0.1))
    ax.add_patch(Ellipse(P(0.02, 0.56), s * 0.6, s * 0.16, fc=PARCH, ec="none", alpha=0.55, zorder=z + 0.11))
    ax.add_patch(Poly([P(0.24, 0.78), P(0.40, 0.66), P(0.58, 1.02), P(0.46, 1.10)], fc=color, ec="none",
                      zorder=z + 0.1))
    ax.add_patch(Ellipse(P(0.62, 1.03), s * 0.30, s * 0.15, angle=-22 * f, fc=color, ec="none", zorder=z + 0.2))
    ax.add_patch(Poly([P(0.50, 1.10), P(0.42, 1.20), P(0.54, 1.12)], fc=color, ec="none", zorder=z + 0.2))
    ax.add_patch(Circle(P(0.76, 0.99), s * 0.035, fc="#5A2E1A", ec="none", zorder=z + 0.3))
    ax.add_patch(Ellipse(P(-0.47, 0.76), s * 0.12, s * 0.08, fc=PARCH, ec="none", zorder=z + 0.05))
    alw = lw_mm(0.035 * s)
    antlers = [
        [(0.56, 1.10), (0.50, 1.30), (0.46, 1.48)], [(0.51, 1.28), (0.40, 1.36)], [(0.48, 1.40), (0.56, 1.52)],
        [(0.60, 1.10), (0.66, 1.30), (0.64, 1.46)], [(0.655, 1.27), (0.76, 1.34)],
    ]
    for line in antlers:
        pts = [P(*p) for p in line]
        ax.plot([p[0] for p in pts], [p[1] for p in pts], color=BARK, lw=alw, solid_capstyle="round",
                solid_joinstyle="round", zorder=z + 0.2)


def gift(ax, x, y, w, h, box=RUST, ribbon=GOLD, z=20):
    ax.add_patch(Rectangle((x, y), w, h, fc=box, ec="none", zorder=z))
    ax.add_patch(Rectangle((x + w * 0.55, y), w * 0.45, h, fc="black", alpha=0.1, ec="none", zorder=z + 0.01))
    ax.add_patch(Rectangle((x - w * 0.05, y + h * 0.78), w * 1.1, h * 0.22, fc=box, ec="none", zorder=z + 0.02))
    ax.add_patch(Rectangle((x + w * 0.43, y), w * 0.14, h, fc=ribbon, ec="none", zorder=z + 0.03))
    ax.add_patch(Rectangle((x - w * 0.05, y + h * 0.83), w * 1.1, h * 0.1, fc=ribbon, ec="none", zorder=z + 0.03))
    for s in (-1, 1):
        ax.add_patch(Ellipse((x + w / 2 + s * w * 0.16, y + h * 1.08), w * 0.32, h * 0.22, angle=s * 25,
                             fc="none", ec=ribbon, lw=lw_mm(w * 0.06), zorder=z + 0.04))


def snowman(ax, x, y, s, z=20):
    ax.add_patch(Circle((x, y + s * 0.32), s * 0.32, fc=SNOW, ec=SNOW_SHADE, lw=0.4, zorder=z))
    ax.add_patch(Circle((x, y + s * 0.82), s * 0.23, fc=SNOW, ec=SNOW_SHADE, lw=0.4, zorder=z + 0.1))
    ax.add_patch(Circle((x, y + s * 1.17), s * 0.16, fc=SNOW, ec=SNOW_SHADE, lw=0.4, zorder=z + 0.2))
    ax.add_patch(Rectangle((x - s * 0.2, y + s * 1.29), s * 0.4, s * 0.04, fc=TEAL_DARK, ec="none", zorder=z + 0.3))
    ax.add_patch(Rectangle((x - s * 0.13, y + s * 1.32), s * 0.26, s * 0.22, fc=TEAL_DARK, ec="none", zorder=z + 0.3))
    ax.add_patch(Rectangle((x - s * 0.13, y + s * 1.34), s * 0.26, s * 0.04, fc=RUST, ec="none", zorder=z + 0.31))
    ax.add_patch(Rectangle((x - s * 0.21, y + s * 0.98), s * 0.42, s * 0.07, fc=RUST, ec="none", zorder=z + 0.25))
    ax.add_patch(Rectangle((x + s * 0.08, y + s * 0.80), s * 0.07, s * 0.2, fc=RUST, ec="none", zorder=z + 0.25))
    ax.add_patch(Poly([(x, y + s * 1.17), (x + s * 0.2, y + s * 1.14), (x, y + s * 1.13)], fc=APRICOT, ec="none",
                      zorder=z + 0.3))
    for ex in (-0.06, 0.06):
        ax.add_patch(Circle((x + ex * s, y + s * 1.22), s * 0.022, fc=TEAL_DARK, ec="none", zorder=z + 0.3))
    for by in (0.72, 0.84):
        ax.add_patch(Circle((x, y + s * by), s * 0.025, fc=TEAL_DARK, ec="none", zorder=z + 0.3))
    for sgn in (-1, 1):
        ax.plot([x + sgn * s * 0.2, x + sgn * s * 0.48, x + sgn * s * 0.56],
                [y + s * 0.86, y + s * 1.0, y + s * 1.08], color=BARK, lw=lw_mm(0.035 * s), zorder=z - 0.1,
                solid_capstyle="round")


def mountains(ax, x, y, w, z=20):
    peaks = [(-0.32, 0.62, 0.55, SAGE_DARK), (0.12, 1.0, 0.62, TEAL_LIGHT), (0.38, 0.7, 0.5, SAGE)]
    for px, ph, pw, col in peaks:
        cx, top = x + px * w, y + ph * w * 0.8
        hw = pw * w * 0.6
        ax.add_patch(Poly([(cx - hw, y), (cx, top), (cx + hw, y)], fc=col, ec="none", zorder=z + ph))
        ax.add_patch(Poly([(cx, top), (cx + hw, y), (cx + hw * 0.15, y)], fc="black", alpha=0.10, ec="none",
                          zorder=z + ph + 0.01))
        cap = 0.32
        cy = top - (top - y) * cap
        chw = hw * cap
        ax.add_patch(Poly([(cx, top), (cx + chw, cy), (cx + chw * 0.45, cy + (top - y) * 0.06),
                           (cx, cy - (top - y) * 0.03), (cx - chw * 0.5, cy + (top - y) * 0.07), (cx - chw, cy)],
                          fc=SNOW, ec="none", zorder=z + ph + 0.02))


def compass(ax, x, y, r, fonts, z=20):
    ax.add_patch(Circle((x, y), r * 0.78, fc="none", ec=TEAL_INK, lw=0.5, zorder=z))
    ax.add_patch(Circle((x, y), r * 0.70, fc="none", ec=GOLD, lw=0.9, zorder=z))
    ticks = []
    for k in range(32):
        a = math.radians(k * 360 / 32)
        r0 = r * (0.70 if k % 4 else 0.64)
        ticks.append([(x + r0 * math.cos(a), y + r0 * math.sin(a)), (x + r * 0.78 * math.cos(a), y + r * 0.78 * math.sin(a))])
    ax.add_collection(LineCollection(ticks, colors=TEAL_INK, linewidths=0.3, zorder=z))
    for rot, rr, c1, c2 in [(45, 0.55, SAGE, SAGE_DARK), (0, 1.0, GOLD, GOLD_DARK)]:
        for k in range(4):
            a = math.radians(rot + 90 * k)
            tip = (x + rr * r * math.cos(a), y + rr * r * math.sin(a))
            side = r * 0.13
            l = (x + side * math.cos(a + math.pi / 2), y + side * math.sin(a + math.pi / 2))
            rgt = (x + side * math.cos(a - math.pi / 2), y + side * math.sin(a - math.pi / 2))
            ax.add_patch(Poly([(x, y), tip, l], fc=c1, ec=TEAL_INK, lw=0.25, zorder=z + 0.5 + rr))
            ax.add_patch(Poly([(x, y), tip, rgt], fc=c2, ec=TEAL_INK, lw=0.25, zorder=z + 0.5 + rr))
    ax.add_patch(Circle((x, y), r * 0.08, fc=RUST, ec=TEAL_INK, lw=0.25, zorder=z + 2))
    ax.text(x, y + r * 1.02, "N", fontproperties=fonts["caps"], fontsize=r * 0.42 * PT, color=TEAL_INK,
            ha="center", va="bottom", zorder=z + 2)


def signpost(ax, x, y, h, signs, fonts, z=20):
    ax.add_patch(Rectangle((x - h * 0.03, y), h * 0.06, h, fc=BARK, ec="none", zorder=z))
    for i, (txt, direction, col) in enumerate(signs):
        sy = y + h * (0.82 - i * 0.24)
        sh = h * 0.15
        size = sh * 0.48 * PT
        max_text = 30.0
        tw_text = base.text_width_mm(txt, fonts["caps"], size)
        if tw_text > max_text:
            size *= max_text / tw_text
            tw_text = max_text
        tw = tw_text + sh * 1.1
        if direction > 0:
            pts = [(x - h * 0.06, sy), (x - h * 0.06 + tw, sy), (x - h * 0.06 + tw + sh * 0.5, sy + sh / 2),
                   (x - h * 0.06 + tw, sy + sh), (x - h * 0.06, sy + sh)]
            tx = x - h * 0.06 + tw / 2 + sh * 0.05
        else:
            pts = [(x + h * 0.06, sy), (x + h * 0.06 - tw, sy), (x + h * 0.06 - tw - sh * 0.5, sy + sh / 2),
                   (x + h * 0.06 - tw, sy + sh), (x + h * 0.06, sy + sh)]
            tx = x + h * 0.06 - tw / 2 - sh * 0.05
        ax.add_patch(Poly(pts, fc=col, ec=TEAL_INK, lw=0.3, zorder=z + 1))
        ax.text(tx, sy + sh * 0.5, txt, fontproperties=fonts["caps"], fontsize=size, color=PARCH,
                ha="center", va="center_baseline", zorder=z + 2)
    ax.add_patch(Poly([(x - h * 0.1, y + h), (x, y + h * 1.06), (x + h * 0.1, y + h)], fc=SNOW, ec="none",
                      zorder=z + 3))


def bethlehem_star(ax, x, y, r, z=20):
    for k, alpha in [(1.9, 0.10), (1.4, 0.16)]:
        ax.add_patch(Circle((x, y), r * k * 0.5, fc=GOLD_LIGHT, ec="none", alpha=alpha, zorder=z))
    ax.add_patch(Poly(base.star_path(x, y, r, r * 0.16, n=4, rot=90), fc=GOLD, ec=GOLD_DARK, lw=0.3, zorder=z + 1))
    ax.add_patch(Poly(base.star_path(x, y, r * 0.55, r * 0.12, n=4, rot=45), fc=GOLD_LIGHT, ec="none", zorder=z + 1.1))


def flourish(ax, x, y, length, color=GOLD, lw=0.55, flip=False, angle=0.0, curl=1, z=15):
    """Scroll (Schnoerkel) starting at (x, y) running along `angle`, ending in a spiral."""
    t = np.linspace(0, 1, 120)
    lx = t * length * 0.72
    ly = curl * length * 0.06 * np.sin(np.pi * t * 1.5)
    th = np.linspace(0, 2.6 * np.pi, 140)
    r0 = length * 0.13
    r = r0 * np.exp(-th / (2.6 * np.pi) * 1.9)
    cxs, cys = lx[-1], ly[-1] + curl * r0
    sx = cxs + r * np.sin(th)
    sy = cys - curl * r * np.cos(th)
    X = np.concatenate([lx, sx])
    Y = np.concatenate([ly, sy])
    if flip:
        X = -X
    a = math.radians(angle)
    ca, sa = math.cos(a), math.sin(a)
    ax.plot(x + X * ca - Y * sa, y + X * sa + Y * ca, color=color, lw=lw, solid_capstyle="round", zorder=z)
    for tt, side in [(0.30, 1), (0.52, -1)]:
        i = int(tt * 119)
        px, py = (-lx[i] if flip else lx[i]), ly[i] + side * curl * length * 0.035
        ang = angle + (35 * side * curl) * (-1 if flip else 1)
        ax.add_patch(Ellipse((x + px * ca - py * sa, y + px * sa + py * ca), length * 0.085, length * 0.03,
                             angle=ang, fc=color, ec="none", zorder=z))
    ax.add_patch(Circle((x, y), length * 0.022, fc=color, ec="none", zorder=z))


def corner_flourish(ax, x, y, sx, sy, length=16, z=15):
    """Two scrolls leaving an inner frame corner (x, y); sx/sy = +-1 point into the card."""
    flourish(ax, x + sx * 1.5, y + sy * 1.5, length, flip=sx < 0, angle=0, curl=sy * (1 if sx > 0 else 1), z=z)
    flourish(ax, x + sx * 1.5, y + sy * 1.5, length, flip=sy < 0, angle=90, curl=-sx * (1 if sy > 0 else 1), z=z)
    ax.add_patch(Poly(base.star_path(x + sx * 4.2, y + sy * 4.2, 1.6, 0.55, n=4, rot=45), fc=RUST, ec="none",
                      zorder=z))


def snow_hills(ax, w, specs, z=10):
    x = np.linspace(-2, w + 2, 400)
    for base_y, amps, col, zz in specs:
        y = base_y + sum(a * np.sin(x / p + ph) for a, p, ph in amps)
        ax.fill_between(x, -2, y, color=col, lw=0, zorder=z + zz)
    return x


# ---------------------------------------------------------------------------
# Map (prettymaps) with "island" edge
# ---------------------------------------------------------------------------
def map_style():
    layers, _ = base.map_layers_and_style()
    style = {
        "perimeter": {"fc": PARCH, "ec": "none", "lw": 0, "zorder": 0},
        "farmland": {"fc": "#EEDFBD", "ec": "#E2CFA6", "lw": 0.25, "zorder": 1},
        "green": {"fc": "#D3DCB2", "ec": "#C2CC9E", "lw": 0.25, "zorder": 2},
        "forest": {"fc": SAGE, "ec": SAGE_DARK, "lw": 0.3, "zorder": 3},
        "water": {"fc": "#9CC5C0", "ec": "#6F9F99", "lw": 0.3, "zorder": 4},
        "waterway": {"fc": "#9CC5C0", "ec": "#6F9F99", "lw": 0.2, "zorder": 4},
        "streets": {"fc": TEAL_INK, "ec": TEAL_INK, "lw": 0, "zorder": 5},
        "railway": {"fc": "#6B6B6B", "ec": "#6B6B6B", "lw": 0, "zorder": 5},
        "building": {"palette": [RUST, BRICK, TAN, SAGE_DARK, APRICOT, RUST], "ec": TEAL_INK, "lw": 0.15,
                     "zorder": 6},
    }
    return layers, style


def island_radius(theta):
    """Relative radius (<= 1) of the wobbly island outline."""
    return (0.945 + 0.025 * np.sin(3 * theta + 0.7) + 0.018 * np.sin(5 * theta + 2.1)
            + 0.009 * np.sin(11 * theta + 0.3))


def draw_island_map(fig, card_w, card_h, cx, cy, r_mm, latlon, radius_m, seed=7):
    side = 2 * r_mm
    ax = fig.add_axes([(cx - r_mm) / card_w, (cy - r_mm) / card_h, side / card_w, side / card_h], zorder=5)
    np.random.seed(seed)
    layers, style = map_style()
    plot = prettymaps.plot(latlon, layers=layers, style=style, use_preset=False, circle=True,
                           radius=radius_m, fig=fig, ax=ax, credit=False, show=False)
    mx, my = base.project_point(latlon)
    ax.set_xlim(mx - radius_m, mx + radius_m)
    ax.set_ylim(my - radius_m, my + radius_m)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.patch.set_alpha(0)

    # little illustrated trees inside the forests
    m_per_mm = radius_m / r_mm
    forest = plot.geodataframes.get("forest")
    if forest is not None and len(forest):
        fg = ox.projection.project_gdf(forest)
        geom = shapely.union_all(fg.geometry[fg.geometry.type.isin(["Polygon", "MultiPolygon"])].values)
        geom = geom.intersection(shapely.Point(mx, my).buffer(radius_m * 0.97))
        step = 2.3 * m_per_mm
        rng = np.random.default_rng(3)
        gx, gy = np.meshgrid(np.arange(mx - radius_m, mx + radius_m, step),
                             np.arange(my - radius_m, my + radius_m, step * 0.85))
        gx = gx + rng.uniform(-0.35, 0.35, gx.shape) * step
        gy = gy + rng.uniform(-0.35, 0.35, gy.shape) * step
        inside = shapely.contains_xy(geom.buffer(-0.9 * m_per_mm), gx.ravel(), gy.ravel())
        px, py = gx.ravel()[inside], gy.ravel()[inside]
        order = np.argsort(-py)  # draw back to front
        tw, th = 1.25 * m_per_mm, 2.0 * m_per_mm
        tris, cols = [], []
        for x, y in zip(px[order], py[order]):
            tris.append([(x - tw / 2, y), (x, y + th), (x + tw / 2, y)])
            cols.append(rng.choice([PINE, PINE2, PINE3]))
        ax.add_collection(PolyCollection(tris, facecolors=cols, edgecolors="none", zorder=7))
        trunks = [[(x, y - 0.25 * m_per_mm), (x, y)] for x, y in zip(px, py)]
        ax.add_collection(LineCollection(trunks, colors=BARK, linewidths=0.4, zorder=6.9))

    # clip everything to the wobbly island outline
    th = np.linspace(0, 2 * np.pi, 720)
    rr = island_radius(th) * radius_m
    clip = PathPatch(MPath(np.c_[mx + rr * np.cos(th), my + rr * np.sin(th)], closed=True),
                     transform=ax.transData)
    for art in list(ax.patches) + list(ax.lines) + list(ax.collections):
        art.set_clip_path(clip)
    return ax, plot


def island_outline_mm(cx, cy, r_mm, offset=0.0):
    th = np.linspace(0, 2 * np.pi, 720)
    rr = island_radius(th) * r_mm + offset
    return cx + rr * np.cos(th), cy + rr * np.sin(th)


# ---------------------------------------------------------------------------
# Front 200 x 100 mm
# ---------------------------------------------------------------------------
def render_front(args, fonts, latlon):
    W, H = 200.0, 100.0
    fig, bg = new_card(W, H)
    textured_bg(bg, W, H, TEAL_LIGHT, TEAL_DARK, center=(0.42, 0.62), grain=0.035, spread=0.75)

    cx, cy, r_mm = 60.0, 55.0, 40.0
    text_x = 145.0

    # --- island shadow + ripple rings (behind the map)
    for off, a in [(1.4, 0.55), (3.1, 0.32), (5.0, 0.16)]:
        xs, ys = island_outline_mm(cx, cy, r_mm, off)
        bg.plot(xs, ys, color=PARCH, lw=0.5, alpha=a, zorder=2)
    xs, ys = island_outline_mm(cx + 0.9, cy - 1.1, r_mm)
    bg.fill(xs, ys, color=TEAL_DARK, alpha=0.55, lw=0, zorder=1)

    # --- background snow + gold snowflakes
    rng = np.random.default_rng(2026)

    def free(x, y, pad):
        if math.hypot(x - cx, y - cy) < r_mm + 6 + pad:
            return False
        if 102 < x < 192 and 20 < y < 92:
            return False
        if y < 42 and (x < 36 or x > 166):
            return False
        return y > 16

    flakes = []
    tries = 0
    while len(flakes) < 16 and tries < 5000:
        tries += 1
        x, y, r = rng.uniform(4, W - 4), rng.uniform(16, H - 3), rng.uniform(1.6, 4.2)
        if free(x, y, r) and all(math.hypot(x - a, y - b) > r + c + 6 for a, b, c in flakes):
            flakes.append((x, y, r))
    for x, y, r in flakes:
        snowflake(bg, x, y, r, color=GOLD, lw=0.45 if r > 2.5 else 0.35, rot=rng.uniform(0, 60),
                  alpha=rng.uniform(0.75, 1.0))
    for _ in range(22):
        x, y = rng.uniform(3, W - 3), rng.uniform(15, H - 3)
        if free(x, y, 0):
            sparkle(bg, x, y, rng.uniform(0.5, 1.2), alpha=rng.uniform(0.6, 1))
    dots = [(rng.uniform(0, W), rng.uniform(10, H)) for _ in range(900)]
    dots = np.array([d for d in dots if math.hypot(d[0] - cx, d[1] - cy) > r_mm + 2])
    bg.scatter(dots[:, 0], dots[:, 1], s=rng.uniform(0.15, 1.6, len(dots)), c=SNOW,
               alpha=0.55, linewidths=0, zorder=2)

    # --- the map island
    draw_island_map(fig, W, H, cx, cy, r_mm, latlon, args.radius)

    ov = layer(fig, W, H, 10)
    xs, ys = island_outline_mm(cx, cy, r_mm)
    ov.plot(xs, ys, color=TEAL_INK, lw=0.9, zorder=1)
    xs, ys = island_outline_mm(cx, cy, r_mm, -0.9)
    ov.plot(xs, ys, color=GOLD, lw=0.35, alpha=0.9, zorder=1)

    # home marker
    for rr_, a in [(3.6, 0.22), (2.4, 0.35)]:
        ov.add_patch(Circle((cx, cy), rr_, fc=GOLD_LIGHT, ec="none", alpha=a, zorder=3))
    ov.add_patch(Poly(base.star_path(cx, cy, 2.9, 1.15), fc=GOLD, ec=PARCH, lw=0.7, joinstyle="miter", zorder=4))

    # --- snowy foreground with village scene
    snow_hills(ov, W, [
        (14.5, [(2.6, 21, 1.0), (1.4, 8.5, 0.2)], SNOW_SHADE, 0),
        (9.0, [(3.0, 29, 2.4), (1.2, 10.5, 0.5)], SNOW, 2),
    ], z=10)

    def ground(x, layer_back=False):
        if layer_back:
            return 14.5 + 2.6 * math.sin(x / 21 + 1.0) + 1.4 * math.sin(x / 8.5 + 0.2)
        return 9.0 + 3.0 * math.sin(x / 29 + 2.4) + 1.2 * math.sin(x / 10.5 + 0.5)

    z_back, z_front = 10.5, 13
    # back row (on the shaded hill)
    for x, h, c in [(31, 11, PINE2), (47, 8, PINE3), (85, 9, PINE2), (118, 7, PINE3), (172, 8, PINE2)]:
        xmas_tree(ov, x, ground(x, True) - 1.2, h, color=c, z=z_back, tiers=3)
    house(ov, 58, ground(58, True) - 1.4, 7.5, 5.0, wall=RUST, z=z_back + 0.5)
    church(ov, 72, ground(72, True) - 1.6, 8.0, z=z_back + 0.6)
    house(ov, 131, ground(131, True) - 1.4, 6.5, 4.4, wall=APRICOT, z=z_back + 0.5)
    house(ov, 151, ground(151, True) - 1.4, 7.0, 4.8, wall=BRICK, z=z_back + 0.5)
    # front row
    for x, h, c in [(7, 30, PINE), (18, 21, PINE2), (27, 14, PINE3), (193, 27, PINE), (184, 16, PINE2),
                    (108, 12, PINE2)]:
        xmas_tree(ov, x, ground(x) - 1.5, h, color=c, z=z_front + (30 - h) * 0.01, tiers=3 if h < 20 else 4)
    house(ov, 38, ground(38) - 1.2, 9.5, 6.4, wall=RUST, z=z_front + 0.5)
    house(ov, 158, ground(158) - 1.2, 8.5, 5.8, wall=RUST, z=z_front + 0.5)
    deer(ov, 95, ground(95) - 0.3, 7.5, facing=-1, z=z_front + 1)
    deer(ov, 124, ground(124) - 0.3, 5.8, facing=1, z=z_front + 1)
    # snow sparkles on the ground
    for _ in range(40):
        x = rng.uniform(0, W)
        y = rng.uniform(1, ground(x) - 1.5)
        ov.add_patch(Circle((x, y), rng.uniform(0.15, 0.35), fc="white", ec="none", alpha=0.9, zorder=12))

    # --- text block
    lat, lon = latlon
    coord = f"{abs(lat):.4f}° {'N' if lat >= 0 else 'S'}  ·  {abs(lon):.4f}° {'E' if lon >= 0 else 'W'}"
    if args.stadt:
        # generic card: no recipient, greetings from the city
        words = args.greeting.rstrip(",").split(maxsplit=1)  # "Frohe" / "Weihnachten"
        size = min(58.0, 80.0 / max(base.text_width_mm(w, fonts["script"], 1.0) for w in words))
        line_h = size / PT * 0.62
        top_y = 74.0
        for i, w in enumerate(words):
            ov.text(text_x - (6 if i == 0 and len(words) > 1 else 0), top_y - i * line_h, w,
                    fontproperties=fonts["script"], fontsize=size, color=GOLD, ha="center", va="baseline",
                    zorder=30)
        y = top_y - (len(words) - 1) * line_h
        base.divider(ov, text_x, y - 8.0, 21, color=GOLD)
        line = f"Herzliche Grüsse aus {args.stadt}".upper()
        l_size, l_track = fit_tracked(line, fonts["caps"], 8.2, 0.75, 88.0)
        base.tracked_text(ov, text_x, y - 15.0, line, fonts["caps"], l_size, PARCH, tracking=l_track)
        base.tracked_text(ov, text_x, y - 20.4, coord, fonts["caps"], 6.0, GOLD_LIGHT, tracking=0.45)
        ov.text(text_x, y - 27.6, args.wish, fontproperties=fonts["italic"], fontsize=11, color=GOLD_LIGHT,
                ha="center", va="baseline", zorder=30)
        return fig

    ov.text(text_x, 79.0, args.greeting, fontproperties=fonts["italic"], fontsize=23, color=PARCH,
            ha="center", va="baseline", zorder=30)
    name_size = min(66.0, 74.0 / base.text_width_mm(args.name, fonts["script"], 1.0))
    ov.text(text_x, 56.5, args.name, fontproperties=fonts["script"], fontsize=name_size, color=GOLD,
            ha="center", va="baseline", zorder=30)
    base.divider(ov, text_x, 49.0, 21, color=GOLD)
    addr = f"{args.label} · {args.town}".upper()
    a_size, a_track = fit_tracked(addr, fonts["caps"], 8.6, 0.9, 88.0)
    base.tracked_text(ov, text_x, 42.2, addr, fonts["caps"], a_size, PARCH, tracking=a_track)
    base.tracked_text(ov, text_x, 37.0, coord, fonts["caps"], 6.0, GOLD_LIGHT, tracking=0.45)
    ov.text(text_x, 30.0, args.wish, fontproperties=fonts["italic"], fontsize=10.5, color=GOLD_LIGHT,
            ha="center", va="baseline", zorder=30)
    return fig


# ---------------------------------------------------------------------------
# Inside 200 x 200 mm (opened flat; fold at y = 100)
# ---------------------------------------------------------------------------
def dms(v, pos, neg):
    h = pos if v >= 0 else neg
    v = abs(v)
    d = int(v)
    m = int((v - d) * 60)
    s = round(((v - d) * 60 - m) * 60)
    return f"{d}°{m:02d}'{s:02d}\" {h}"


def north_pole_km(lat, lon):
    return (90 - lat) * 111.2


def map_frame(ax, w, h, fonts, latlon, inset=7.0, band=2.2, seg=7.5, z=40):
    x0, y0, x1, y1 = inset, inset, w - inset, h - inset
    # alternating neatline band (classic map border)
    for (ax0, ay0, ax1, ay1, horiz) in [(x0, y0, x1, y0 + band, True), (x0, y1 - band, x1, y1, True),
                                         (x0, y0, x0 + band, y1, False), (x1 - band, y0, x1, y1, False)]:
        L = (ax1 - ax0) if horiz else (ay1 - ay0)
        n = max(1, round(L / seg))
        sl = L / n
        for i in range(n):
            if i % 2 == 0:
                if horiz:
                    ax.add_patch(Rectangle((ax0 + i * sl, ay0), sl, band, fc=TEAL, ec="none", zorder=z))
                else:
                    ax.add_patch(Rectangle((ax0, ay0 + i * sl), band, sl, fc=TEAL, ec="none", zorder=z))
    ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc="none", ec=TEAL_INK, lw=0.7, zorder=z + 1))
    ax.add_patch(Rectangle((x0 + band, y0 + band), x1 - x0 - 2 * band, y1 - y0 - 2 * band, fc="none",
                           ec=TEAL_INK, lw=0.35, zorder=z + 1))
    g = band + 1.3
    ax.add_patch(Rectangle((x0 + g, y0 + g), x1 - x0 - 2 * g, y1 - y0 - 2 * g, fc="none", ec=GOLD, lw=0.5,
                           zorder=z + 1))
    for px, py in [(x0, y0), (x1 - band, y0), (x0, y1 - band), (x1 - band, y1 - band)]:
        ax.add_patch(Rectangle((px, py), band, band, fc=RUST, ec=TEAL_INK, lw=0.35, zorder=z + 2))
    # graticule labels with the real coordinates
    lat, lon = latlon
    kw = dict(fontproperties=fonts["caps"], fontsize=5.0, color=TEAL_INK, zorder=z + 3)
    for xx in (w * 0.5,):
        ax.text(xx, y1 + 1.2, dms(lon, "E", "W"), ha="center", va="bottom", **kw)
        ax.text(xx, y0 - 1.2, dms(lon, "E", "W"), ha="center", va="top", **kw)
    ax.text(x0 - 1.2, h * 0.5, dms(lat, "N", "S"), ha="right", va="center", rotation=90, **kw)
    ax.text(x1 + 1.2, h * 0.5, dms(lat, "N", "S"), ha="left", va="center", rotation=-90, **kw)
    return x0 + g, y0 + g, x1 - g, y1 - g


def render_inside(args, fonts, latlon):
    W, H = 200.0, 200.0
    fig, bg = new_card(W, H)
    textured_bg(bg, W, H, PAPER, PAPER_EDGE, center=(0.5, 0.5), grain=0.018, spread=0.85, seed=5)
    ax = layer(fig, W, H, 5)
    ix0, iy0, ix1, iy1 = map_frame(ax, W, H, fonts, latlon)

    # waypoints of the sleigh route (clockwise, close to the frame)
    stops = {
        "compass": (30, 168), "star": (100, 180), "mountains": (170, 172), "church": (181, 133),
        "sign": (180, 86), "home": (168, 30), "scale": (100, 20), "gifts": (32, 27), "snowman": (20, 70),
        "trees": (20, 122),
    }
    # route runs from snow patch to snow patch (the patches hide it under each symbol)
    route = [(52, 163.5), (64, 158), (82, 165), (100, 160), (118, 165), (138, 158), (158, 160),
             (171, 150), (178, 127), (170, 110), (172, 96), (178, 74), (172, 52), (168, 29.5),
             (150, 26), (128, 31), (112, 28), (100, 31), (86, 27), (66, 21.5), (48, 25), (32, 26.6),
             (22, 40), (20, 69.7), (26, 88), (20, 103), (21, 121.5), (26, 142), (30, 152)]
    pts = catmull_rom(route, n=30)
    ax.plot(pts[:, 0], pts[:, 1], color=RUST, lw=0.8, dashes=(2.2, 1.8), dash_capstyle="round", zorder=10,
            alpha=0.85)

    # --- symbols
    compass(ax, *stops["compass"], 10.5, fonts, z=20)
    bethlehem_star(ax, stops["star"][0], stops["star"][1] + 1, 6.0, z=20)
    flourish(ax, stops["star"][0] - 9, stops["star"][1] + 1, 30, flip=True)
    flourish(ax, stops["star"][0] + 9, stops["star"][1] + 1, 30, flip=False)

    mountains(ax, stops["mountains"][0], stops["mountains"][1] - 8, 22, z=20)
    for x, hh in [(158, 8), (163, 6), (182, 7)]:
        xmas_tree(ax, x, stops["mountains"][1] - 9, hh, color=PINE2, star=False, z=25, ornaments=False)

    church(ax, stops["church"][0] - 8, stops["church"][1] - 6, 10.5, z=20)
    for x, hh in [(172, 7), (190, 9)]:
        xmas_tree(ax, x, stops["church"][1] - 6.5, hh, color=PINE3, star=False, z=19, ornaments=False)
    ax.add_patch(Ellipse((stops["church"][0], stops["church"][1] - 6.5), 26, 3.2, fc=SNOW_SHADE, ec="none", zorder=18))

    km = north_pole_km(*latlon)
    signpost(ax, stops["sign"][0] + 2, stops["sign"][1] - 12, 22,
             [(f"NORDPOL {km:,.0f} KM".replace(",", "'"), -1, RUST),
              ("BETHLEHEM", -1, SAGE_DARK),
              (args.label.upper(), -1, TEAL)], fonts, z=20)
    ax.add_patch(Ellipse((stops["sign"][0] + 2, stops["sign"][1] - 12), 12, 2.2, fc=SNOW_SHADE, ec="none", zorder=18))

    hx, hy = stops["home"]
    ax.add_patch(Ellipse((hx, hy - 0.5), 30, 3.4, fc=SNOW_SHADE, ec="none", zorder=18))
    house(ax, hx - 6, hy, 12, 8, wall=RUST, z=20)
    xmas_tree(ax, hx + 11, hy - 1, 13, color=PINE, z=21)
    xmas_tree(ax, hx - 11, hy - 1, 9, color=PINE2, z=21)
    bethlehem_star(ax, hx, hy + 19, 2.8, z=22)
    home_size, _ = fit_tracked(args.label.upper(), fonts["caps"], 5.6, 0.0, 34.0)
    ax.text(hx, hy - 5.8, args.label.upper(), fontproperties=fonts["caps"], fontsize=home_size, color=TEAL_INK,
            ha="center", va="baseline", zorder=25)

    # scale bar
    sx0, sy0 = stops["scale"][0] - 18, stops["scale"][1]
    for i in range(6):
        ax.add_patch(Rectangle((sx0 + i * 6, sy0), 6, 1.4, fc=TEAL if i % 2 == 0 else PAPER, ec=TEAL_INK, lw=0.3,
                               zorder=20))
    for i, lbl in enumerate(["0", "1", "2", "3"]):
        ax.text(sx0 + i * 12, sy0 + 2.4, lbl, fontproperties=fonts["caps"], fontsize=4.6, color=TEAL_INK,
                ha="center", va="baseline", zorder=20)
    ax.text(stops["scale"][0], sy0 - 4.0, "MASSSTAB 1 : VORFREUDE", fontproperties=fonts["caps"], fontsize=5.0,
            color=TEAL_INK, ha="center", va="baseline", zorder=20)

    gx, gy = stops["gifts"]
    ax.add_patch(Ellipse((gx, gy - 0.4), 26, 3.0, fc=SNOW_SHADE, ec="none", zorder=18))
    gift(ax, gx - 10, gy, 9, 7.5, box=RUST, ribbon=GOLD, z=20)
    gift(ax, gx - 0.5, gy, 7, 5.2, box=TEAL, ribbon=GOLD_LIGHT, z=20.5)
    gift(ax, gx - 7, gy + 8.6, 5.5, 4.6, box=SAGE_DARK, ribbon=RUST, z=21)
    gift(ax, gx + 7, gy, 5, 9.5, box=GOLD, ribbon=RUST, z=20.2)

    sx, sy = stops["snowman"]
    ax.add_patch(Ellipse((sx, sy - 0.3), 18, 2.6, fc=SNOW_SHADE, ec="none", zorder=18))
    snowman(ax, sx, sy, 10, z=20)

    tx, ty = stops["trees"]
    ax.add_patch(Ellipse((tx + 1, ty - 0.5), 22, 3.0, fc=SNOW_SHADE, ec="none", zorder=18))
    for x, hh, c, zz in [(tx - 5, 12, PINE2, 20), (tx + 6, 15, PINE, 20.5), (tx + 0.5, 9, PINE3, 21)]:
        xmas_tree(ax, x, ty - 1, hh, color=c, z=zz)

    # deer near the route
    deer(ax, 66, 21.5, 7, facing=1, z=20)
    ax.add_patch(Ellipse((66, 21.3), 11, 1.6, fc=SNOW_SHADE, ec="none", zorder=18))
    deer(ax, 52, 163.5, 6, facing=1, z=20)
    ax.add_patch(Ellipse((52, 163.3), 10, 1.6, fc=SNOW_SHADE, ec="none", zorder=18))


    # flourishes in the corners of the writing field
    for (x, y, sx_, sy_) in [(ix0, iy0, 1, 1), (ix1, iy0, -1, 1), (ix0, iy1, 1, -1), (ix1, iy1, -1, -1)]:
        corner_flourish(ax, x, y, sx_, sy_, length=15)
    # flourishes on the side edges, at the fold
    for x, sx_ in [(ix0, 1), (ix1, -1)]:
        for sy_ in (1, -1):
            flourish(ax, x + sx_ * 2.0, 100, 13, flip=sy_ < 0, angle=90, curl=-sx_, z=15)
        ax.add_patch(Poly(base.star_path(x + sx_ * 2.0, 100, 1.8, 0.6, n=4, rot=90), fc=GOLD, ec="none", zorder=16))

    # scattered small gold snowflakes / sparkles in the border zone only
    rng = np.random.default_rng(11)
    placed = 0
    occupied = [(*v, 16) for v in stops.values()] + [(66, 25, 9), (52, 167, 9), (162, 163, 9), (100, 100, 6)]
    occupied += [(x, y, 12) for x in (ix0, ix1) for y in (iy0, iy1, 100)]
    while placed < 18:
        x, y = rng.uniform(ix0 + 3, ix1 - 3), rng.uniform(iy0 + 3, iy1 - 3)
        in_border = x < 36 or x > 164 or y < 36 or y > 166
        if not in_border or any(math.hypot(x - a, y - b) < r for a, b, r in occupied):
            continue
        r = rng.uniform(1.2, 2.6)
        snowflake(ax, x, y, r, color=GOLD, lw=0.35, rot=rng.uniform(0, 60), alpha=0.85, z=12)
        occupied.append((x, y, 7))
        placed += 1
    return fig


# ---------------------------------------------------------------------------
def save(fig, out: Path, stem: str):
    from PIL import Image

    png = out / f"{stem}.png"
    fig.savefig(png, dpi=DPI)
    Image.open(png).convert("RGB").save(out / f"{stem}.jpg", quality=95, subsampling=0, dpi=(DPI, DPI))


def preview(out: Path):
    from PIL import Image, ImageDraw

    front = Image.open(out / "vorderseite.png").convert("RGB")
    inside = Image.open(out / "innenseite.png").convert("RGB")
    gap = 80
    W = front.width + inside.width + 3 * gap
    H = inside.height + 2 * gap
    canvas = Image.new("RGB", (W, H), "#D9D3C5")
    canvas.paste(front, (gap, gap + (inside.height - front.height) // 2))
    canvas.paste(inside, (2 * gap + front.width, gap))
    d = ImageDraw.Draw(canvas)
    fy = gap + inside.height // 2
    for x in range(2 * gap + front.width, 2 * gap + front.width + inside.width, 24):
        d.line([(x, fy), (x + 12, fy)], fill="#B9AE95", width=2)  # fold line (preview only)
    canvas.save(out / "vorschau.png")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--name", default="Wilhelm Tell")
    p.add_argument("--address", help="default: Bundesplatz 2, 3000 Bern, Schweiz (or '<stadt>, Schweiz')")
    p.add_argument("--stadt", help="generic card without recipient: map centred on this city, "
                                   "'Frohe Weihnachten' + 'Herzliche Grüsse aus <stadt>' (e.g. --stadt Bern)")
    p.add_argument("--label")
    p.add_argument("--year", type=int, default=2026)
    p.add_argument("--radius", type=float, help="map radius in m (default 650; 1100 with --stadt)")
    p.add_argument("--greeting", default="Frohe Weihnachten,")
    p.add_argument("--wish")
    p.add_argument("--out", help="output folder (default out_card or out_card_<stadt>)")
    args = p.parse_args()

    if args.stadt:
        args.address = args.address or f"{args.stadt}, Schweiz"
        args.radius = args.radius or 1100
        args.label = args.label or args.stadt
        args.wish = args.wish or f"und ein glückliches neues Jahr {args.year + 1}"
        args.out = args.out or f"out_card_{args.stadt.lower()}"
    else:
        args.address = args.address or "Bundesplatz 2, 3000 Bern, Schweiz"
        args.radius = args.radius or 650
        args.out = args.out or "out_card"
    parts = [s.strip() for s in args.address.split(",")]
    args.label = args.label or parts[0]
    place = parts[1] if len(parts) > 1 else ""
    args.town = " ".join(t for t in place.split() if not t.isdigit())
    args.wish = args.wish or f"Herzliche Festtagsgrüsse & ein gutes neues Jahr {args.year + 1}"

    out = HERE / args.out
    out.mkdir(parents=True, exist_ok=True)
    fonts = base.load_fonts()
    latlon = ox.geocode(args.address)
    print(f"Geocoded {args.address!r} -> {latlon}")
    save(render_front(args, fonts, latlon), out, "vorderseite")
    save(render_inside(args, fonts, latlon), out, "innenseite")
    preview(out)
    print(f"Done: {out}")


if __name__ == "__main__":
    main()
