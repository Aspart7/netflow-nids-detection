"""Icons and decorative art for the English pre-defense deck (PNG, transparent background).

    python scripts/make_slide_icons.py   # -> docs/assets/icons/<name>_<color>.png (300 DPI),
                                         #    docs/assets/hero_network.png, h1_schematic.png, h2_schematic.png

The H1/H2 schematics are illustrations of the expected effect, not data: they carry no measured values.

One geometric style for all icons: 2.2 px-equivalent round strokes on a 1x1 canvas.
Each icon is rendered in a few deck colours, so the generator can pick the one that matches a card.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Arc, Circle, FancyBboxPatch, Polygon, Rectangle  # noqa: E402

plt.rcParams["font.family"] = ["Segoe UI", "DejaVu Sans"]  # the deck font, with a fallback

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "assets" / "icons"
COLORS = {"navy": "#1E3A8A", "teal": "#0D9488", "blue": "#2563EB", "orange": "#EA580C", "white": "#FFFFFF",
          "mint": "#5EEAD4"}
LW = 5.5  # stroke width in points at the 1 in render size
SCHEMATIC = (2.3, 1.5)  # inches = size on the slide, so font sizes are true points


def _canvas():
    fig = plt.figure(figsize=(1, 1), dpi=300)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_aspect("equal")
    ax.axis("off")
    return fig, ax


def _line(ax, xs, ys, c, lw=LW):
    ax.plot(xs, ys, color=c, lw=lw, solid_capstyle="round", solid_joinstyle="round")


def shield(ax, c):
    pts = [(0.5, 0.92), (0.82, 0.8), (0.8, 0.48), (0.5, 0.1), (0.2, 0.48), (0.18, 0.8)]
    ax.add_patch(Polygon(pts, closed=True, fill=False, ec=c, lw=LW, joinstyle="round"))
    _line(ax, [0.36, 0.47, 0.66], [0.5, 0.38, 0.62], c)


def network(ax, c):
    nodes = [(0.2, 0.75), (0.5, 0.86), (0.8, 0.7), (0.32, 0.3), (0.72, 0.24), (0.52, 0.52)]
    for a, b in [(0, 5), (1, 5), (2, 5), (3, 5), (4, 5), (0, 1), (3, 4)]:
        _line(ax, [nodes[a][0], nodes[b][0]], [nodes[a][1], nodes[b][1]], c, LW * 0.7)
    for i, (x, y) in enumerate(nodes):
        ax.add_patch(Circle((x, y), 0.085 if i == 5 else 0.065, fc="none" if i != 5 else c, ec=c, lw=LW * 0.8))


def lock(ax, c):
    ax.add_patch(FancyBboxPatch((0.22, 0.12), 0.56, 0.44, boxstyle="round,pad=0,rounding_size=0.08",
                                fill=False, ec=c, lw=LW))
    ax.add_patch(Arc((0.5, 0.56), 0.36, 0.5, theta1=0, theta2=180, ec=c, lw=LW))
    ax.add_patch(Circle((0.5, 0.36), 0.05, fc=c, ec=c))
    _line(ax, [0.5, 0.5], [0.33, 0.24], c)


def split(ax, c):
    _line(ax, [0.12, 0.42], [0.5, 0.5], c)
    _line(ax, [0.42, 0.62, 0.86], [0.5, 0.78, 0.78], c)
    _line(ax, [0.42, 0.86], [0.5, 0.5], c)
    _line(ax, [0.42, 0.62, 0.86], [0.5, 0.22, 0.22], c)
    for y in (0.78, 0.5, 0.22):
        ax.add_patch(Circle((0.86, y), 0.06, fc=c, ec=c))


def terminal(ax, c):
    ax.add_patch(FancyBboxPatch((0.1, 0.16), 0.8, 0.68, boxstyle="round,pad=0,rounding_size=0.08",
                                fill=False, ec=c, lw=LW))
    _line(ax, [0.24, 0.38, 0.24], [0.62, 0.5, 0.38], c)
    _line(ax, [0.46, 0.7], [0.36, 0.36], c)


def bolt(ax, c):
    pts = [(0.58, 0.92), (0.22, 0.46), (0.48, 0.46), (0.4, 0.08), (0.8, 0.56), (0.53, 0.56)]
    ax.add_patch(Polygon(pts, closed=True, fill=False, ec=c, lw=LW, joinstyle="round"))


def milestone(ax, c):
    _line(ax, [0.26, 0.26], [0.08, 0.92], c)
    ax.add_patch(Polygon([(0.26, 0.9), (0.8, 0.78), (0.26, 0.52)], closed=True, fill=False, ec=c, lw=LW,
                         joinstyle="round"))
    _line(ax, [0.12, 0.5], [0.08, 0.08], c)


def database(ax, c):
    from matplotlib.patches import Ellipse
    for y in (0.78, 0.22):
        ax.add_patch(Ellipse((0.5, y), 0.64, 0.2, fill=False, ec=c, lw=LW))
    _line(ax, [0.18, 0.18], [0.22, 0.78], c)
    _line(ax, [0.82, 0.82], [0.22, 0.78], c)
    ax.add_patch(Arc((0.5, 0.5), 0.64, 0.2, theta1=180, theta2=360, ec=c, lw=LW * 0.8))


def check(ax, c):
    ax.add_patch(Circle((0.5, 0.5), 0.4, fill=False, ec=c, lw=LW))
    _line(ax, [0.32, 0.45, 0.68], [0.5, 0.36, 0.64], c)


def chart(ax, c):
    _line(ax, [0.14, 0.14, 0.88], [0.88, 0.14, 0.14], c)
    for x, h in ((0.3, 0.3), (0.5, 0.55), (0.7, 0.42)):
        ax.add_patch(Rectangle((x - 0.07, 0.14), 0.14, h, fc=c, ec="none"))


def book(ax, c):
    _line(ax, [0.5, 0.5], [0.2, 0.82], c)
    ax.add_patch(Polygon([(0.5, 0.82), (0.12, 0.88), (0.12, 0.26), (0.5, 0.2)], closed=True, fill=False, ec=c,
                         lw=LW, joinstyle="round"))
    ax.add_patch(Polygon([(0.5, 0.82), (0.88, 0.88), (0.88, 0.26), (0.5, 0.2)], closed=True, fill=False, ec=c,
                         lw=LW, joinstyle="round"))


ICONS = {"shield": shield, "network": network, "lock": lock, "split": split, "terminal": terminal, "bolt": bolt,
         "milestone": milestone, "database": database, "check": check, "chart": chart, "book": book}


def hero_network(path: Path) -> None:
    """Faint network-graph pattern for the dark title slide (deterministic, transparent)."""
    import numpy as np
    rng = np.random.default_rng(7)
    n = 46
    pts = np.column_stack([rng.uniform(0.02, 0.98, n), rng.uniform(0.03, 0.97, n)])
    fig = plt.figure(figsize=(6.0, 5.4), dpi=200)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    d = np.linalg.norm(pts[:, None, :] - pts[None, :, :], axis=2)
    for i in range(n):
        for j in np.argsort(d[i])[1:4]:
            ax.plot(*zip(pts[i], pts[j]), color="#93C5FD", lw=0.9, alpha=0.22)
    hubs = rng.choice(n, 7, replace=False)
    for i, (x, y) in enumerate(pts):
        hub = i in hubs
        ax.add_patch(Circle((x, y), 0.013 if hub else 0.007, fc="#5EEAD4" if hub else "#93C5FD",
                            alpha=0.55 if hub else 0.35, ec="none"))
        if hub:
            ax.add_patch(Circle((x, y), 0.03, fc="none", ec="#5EEAD4", lw=0.8, alpha=0.3))
    fig.savefig(path, transparent=True)
    plt.close(fig)


def _schematic_axes(w, h):
    fig = plt.figure(figsize=(w, h), dpi=300)
    ax = fig.add_axes([0.02, 0.2, 0.96, 0.74])
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#94A3B8")
    ax.set_yticks([])
    return fig, ax


def h1_schematic(path: Path) -> None:
    """Expected effect of H1 (illustration, no data): RF > LR at home, lead gone in the new network."""
    fig, ax = _schematic_axes(*SCHEMATIC)
    xs = [0, 0.55, 1.6, 2.15]
    hs = [0.55, 0.92, 0.3, 0.22]
    cols = ["#2563EB", "#EA580C", "#2563EB", "#EA580C"]
    ax.bar(xs, hs, 0.45, color=cols, alpha=0.9)
    for x, lab in zip(xs, ["LR", "RF", "LR", "RF"]):
        ax.text(x, -0.13, lab, ha="center", va="top", fontsize=12, color="#334155")
    ax.text(0.27, 1.05, "home", ha="center", fontsize=13, color="#0F172A", fontweight="bold")
    ax.text(1.87, 1.05, "new network", ha="center", fontsize=13, color="#0F172A", fontweight="bold")
    ax.set_xlim(-0.4, 2.7)
    ax.set_ylim(0, 1.22)
    ax.set_xticks([])
    fig.savefig(path, transparent=True)
    plt.close(fig)


def h2_schematic(path: Path) -> None:
    """Expected effect of H2 (illustration): false alarms leave the 2.5-10% band, up or down."""
    from matplotlib.patches import FancyArrowPatch
    fig, ax = _schematic_axes(*SCHEMATIC)
    ax.axvspan(2.5, 10, color="#0D9488", alpha=0.16, lw=0)
    ax.axvline(5, color="#0F172A", ls=":", lw=1.4)
    ax.text(7.6, 0.82, "band", ha="center", fontsize=12, color="#0F766E", fontweight="bold")
    ax.add_patch(FancyArrowPatch((6.5, 0.45), (14.5, 0.45), arrowstyle="-|>", mutation_scale=14, lw=2.2,
                                 color="#EA580C"))
    ax.text(14.6, 0.62, "flood", ha="right", fontsize=12, color="#EA580C", fontweight="bold")
    ax.add_patch(FancyArrowPatch((4.0, 0.2), (0.2, 0.2), arrowstyle="-|>", mutation_scale=14, lw=2.2,
                                 color="#1E3A8A"))
    ax.text(-0.4, 0.32, "silence", ha="left", fontsize=12, color="#1E3A8A", fontweight="bold")
    ax.set_xlim(-0.6, 15.2)
    ax.set_ylim(0, 1.05)
    ax.set_xticks([0, 2.5, 5, 10])
    ax.set_xticklabels(["0", "2.5%", "5%", "10%"], fontsize=12, color="#334155")
    ax.tick_params(axis="x", length=3, color="#94A3B8")
    fig.savefig(path, transparent=True)
    plt.close(fig)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, fn in ICONS.items():
        for cname, col in COLORS.items():
            fig, ax = _canvas()
            fn(ax, col)
            fig.savefig(OUT / f"{name}_{cname}.png", transparent=True)
            plt.close(fig)
    art = OUT.parent
    hero_network(art / "hero_network.png")
    h1_schematic(art / "h1_schematic.png")
    h2_schematic(art / "h2_schematic.png")
    print(f"{len(ICONS) * len(COLORS)} icons -> {OUT}; hero and schematics -> {art}")


if __name__ == "__main__":
    main()
