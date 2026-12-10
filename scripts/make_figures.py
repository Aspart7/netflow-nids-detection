"""Publication figures for Stage 3 (zero-shot transfer) from experiments/ artifacts only.

    python scripts/make_figures.py                       # -> experiments/figures/*.png      (Russian, 200 dpi)
    python scripts/make_figures.py --lang en             # -> experiments/figures_en/*.png   (English, 300 dpi,
                                                         #    deck palette, plus fig2_slide.png / fig2_slide_dark.png for the slide)

All values are volume-weighted (primary unit, team decision 03.12.2026) unless a figure
says otherwise; thresholds come from source validation and are never re-tuned.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.colors as mcolors  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import Patch, Rectangle  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SHORT = {"NF-UNSW-NB15-v2": "UNSW", "NF-CSE-CIC-IDS2018-v2": "CIC"}
DIRECTIONS = [("NF-UNSW-NB15-v2", "NF-CSE-CIC-IDS2018-v2"),
              ("NF-CSE-CIC-IDS2018-v2", "NF-UNSW-NB15-v2")]
MODELS = ["lr", "rf"]
MODEL_NAME = {"lr": "LR", "rf": "RF"}

# ---------------------------------------------------------------- per-language configuration
# ru: reference palette, exactly as in the original Russian figures (do not change)
# en: deck palette (LR blue, RF orange, teal accent, navy ink)
PALETTE = {
    "ru": dict(BLUE="#257de0", ORANGE="#f47230", AQUA="#00b894", INK="#191919", INK2="#666666",
               GRID="#e7e7e7", AXIS="#c2c2c2", BASE="#257de0", PORTS="#00b894"),
    "en": dict(BLUE="#235D8A", ORANGE="#C84B31", AQUA="#235D8A", INK="#161A20", INK2="#5C6470",
               GRID="#D8DCE2", AXIS="#9AA3AE", BASE="#235D8A", PORTS="#235D8A"),   # editorial deck palette
}
# font sizes: ann = bar value labels, tick = category tick labels, tgt = "target" caption,
# leg = legend (None = matplotlib default), sup = suptitle, t3 = fig3 panel titles
FONTS = {
    "ru": dict(base=9, title=10, ann=6.5, tick=7.5, tgt=7, leg_pr=8, leg=None, sup=11, t3=9.5,
               dpi=200, k=1.0, lw_target=1.0),
    "en": dict(base=12, title=12.5, ann=9.5, tick=11, tgt=10.5, leg_pr=11, leg=11.5, sup=15, t3=12,
               dpi=300, k=1.3, lw_target=1.5),
}
TEXT = {
    "ru": dict(
        internal="внутренний тест (источник)", external="внешний датасет (zero-shot)",
        pr_label="{m}, {w}",
        pr_point="рабочая точка: порог из val источника, целевой FPR 0.05",
        pr_sup="PR-кривые: внутренний тест и zero-shot перенос (по объёму трафика)",
        recall="Recall", precision="Precision",
        f2_recall="Recall, целевой FPR = {t}", f2_fpr="FPR (лог. шкала), целевой FPR = {t}",
        f2_ap_vw="AP (PR-AUC), по объёму трафика", f2_ap_u="AP (PR-AUC), по уникальным векторам",
        target="цель {t}",
        f2_sup="Внутренний тест против zero-shot переноса при пороге из val источника "
               "(по объёму трафика)",
        f3_x="Recall по семейству (по объёму трафика)",
        f3_title="{s} → {t}: семейства атак {t}\nпри этом FPR: LR {lr}, RF {rf}",
        f3_sup="Recall по семействам атак при zero-shot переносе (целевой FPR = {t})",
        f4_base="32 признака (D3: без портов)", f4_ports="+ L4_SRC_PORT, L4_DST_PORT",
        f4_int="AP, внутренний тест", f4_ext="AP, внешний датасет",
        f4_fpr="FPR, внешний датасет (цель {t}, лог.)",
        f4_sup="Абляция портов (D3): вклад L4_SRC_PORT / L4_DST_PORT",
        f5_y="FPR по объёму трафика (0 показан как 1e-5)", f5_title="целевой FPR = {t}",
        f5_sup="Устойчивость к разбиению: фактический FPR при {n} seed сплита (точка = один seed)",
        thousands=" "),
    "en": dict(
        internal="internal test (source)", external="external (zero-shot)",
        pr_label="{m}, {w}",
        pr_point="operating point: threshold from source validation, target FPR 0.05",
        pr_sup="Precision-recall curves: internal test vs zero-shot transfer (volume-weighted)",
        recall="Recall", precision="Precision",
        f2_recall="Recall at target FPR = {t}", f2_fpr="FPR (log scale), target FPR = {t}",
        f2_ap_vw="AP (PR-AUC), traffic-volume weighted", f2_ap_u="AP (PR-AUC), unique vectors",
        target="target {t}",
        f2_sup="Internal test vs zero-shot transfer with the threshold fixed on source validation "
               "(volume-weighted unless marked)",
        f3_x="Per-family recall (volume-weighted)",
        f3_title="{s} → {t}: {t} attack families\nFPR: LR {lr}, RF {rf}",
        f3_sup="Per-family attack recall under zero-shot transfer (target FPR = {t})",
        f4_base="32 features (D3: no ports)", f4_ports="+ L4_SRC_PORT, L4_DST_PORT",
        f4_int="AP, internal test", f4_ext="AP, external dataset",
        f4_fpr="FPR, external dataset (target {t}, log)",
        f4_sup="Port ablation (D3): contribution of L4_SRC_PORT / L4_DST_PORT",
        f5_y="Volume-weighted FPR (0 plotted as 1e-5)", f5_title="target FPR = {t}",
        f5_sup="Robustness to the split: realised FPR over {n} split seeds (one marker = one seed)",
        thousands=","),
}

# module-level state, rebound by configure()
LANG = "ru"
BLUE = ORANGE = AQUA = INK = INK2 = GRID = AXIS = ""
MODEL_COLOR: dict = {}
EVAL_COLOR: dict = {}
EVAL_NAME: dict = {}
FS: dict = {}
T: dict = {}


def configure(lang: str) -> None:
    global LANG, BLUE, ORANGE, AQUA, INK, INK2, GRID, AXIS, MODEL_COLOR, EVAL_COLOR, EVAL_NAME, FS, T
    LANG = lang
    p = PALETTE[lang]
    BLUE, ORANGE, AQUA, INK, INK2, GRID, AXIS = (p[k] for k in
                                                 ("BLUE", "ORANGE", "AQUA", "INK", "INK2", "GRID", "AXIS"))
    FS = FONTS[lang]
    T = TEXT[lang]
    MODEL_COLOR = {"lr": BLUE, "rf": ORANGE}
    EVAL_COLOR = {"internal_test": BLUE, "external": ORANGE}
    EVAL_NAME = {"internal_test": T["internal"], "external": T["external"]}
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": FS["base"], "axes.edgecolor": AXIS,
        "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
        "axes.titlesize": FS["title"], "axes.titlecolor": INK, "axes.grid": True,
        "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
        "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False,
        "savefig.dpi": FS["dpi"], "figure.facecolor": "white",
    })
    if lang == "en":  # ru keeps matplotlib's default text colour, exactly as before
        plt.rcParams["text.color"] = INK


def fsz(w: float, h: float) -> tuple[float, float]:
    k = FS["k"]
    return (w * k, h * k)


def tint(color: str, a: float = 0.62) -> str:
    r, g, b = mcolors.to_rgb(color)
    return mcolors.to_hex((r + (1 - r) * a, g + (1 - g) * a, b + (1 - b) * a))


def bar_kw(which: str, groups) -> dict:
    """ru: colour by evaluation (as before). en: colour by model, internal = light tint, external = solid."""
    if LANG == "ru":
        return dict(color=EVAL_COLOR[which], label=EVAL_NAME[which])
    faces = [tint(MODEL_COLOR[k]) if which == "internal_test" else MODEL_COLOR[k] for _, _, k in groups]
    return dict(color=faces, edgecolor=[MODEL_COLOR[k] for _, _, k in groups], linewidth=1.4)


def en_eval_legend() -> tuple[list, list]:
    """Legend for en figures coloured by model: model colours + light/solid meaning."""
    h = [Patch(facecolor=MODEL_COLOR["lr"], label="LR"), Patch(facecolor=MODEL_COLOR["rf"], label="RF"),
         Patch(facecolor=tint("#475569", 0.7), edgecolor="#475569", linewidth=1.4,
               label="light = " + T["internal"]),
         Patch(facecolor="#475569", edgecolor="#475569", label="solid = " + T["external"])]
    return h, [x.get_label() for x in h]


def load_runs(results: Path) -> dict[str, dict]:
    runs = {}
    for p in sorted(results.glob("*__to__*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        runs[d["run"]["run_id"]] = d
    return runs


def run_id(src: str, tgt: str, kind: str, target: float, variant: str = "base",
           seed: int = 42) -> str:
    tag = "" if variant == "base" else f"__{variant}"
    return f"{src}__to__{tgt}__{kind}{tag}__fpr{target}__seed{seed}"


def fmt_val(key: str, v: float) -> str:
    """FPR spans 1e-5..1: small values keep two significant digits instead of 0.000."""
    if key == "fpr":
        return "0" if v == 0 else (f"{v:.2g}" if v < 0.01 else f"{v:.3f}")
    return f"{v:.2f}"


def fmt_val_en(key: str, v: float) -> str:
    """Compact labels for the large English figures (<= 5 characters where possible)."""
    if key == "fpr":
        if v == 0:
            return "0"
        if v < 0.01:
            return f"{v:.1e}".replace("e-0", "e-")
        return f"{v:.2g}" if v < 0.1 else f"{v:.2f}"
    return f"{v:.2f}"


def fv(key: str, v: float) -> str:
    return fmt_val(key, v) if LANG == "ru" else fmt_val_en(key, v)


def fig_pr_curves(runs, curves: Path, out: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=fsz(9.2, 4.0), sharey=True)
    for ax, (src, tgt) in zip(axes, DIRECTIONS):
        for kind in MODELS:
            for which, ls in (("internal_test", "-"), ("external", "--")):
                c = pd.read_csv(curves / f"{src}__to__{tgt}__{kind}__{which}.csv")
                c = c.dropna(subset=["precision_vw"]).sort_values("recall_vw")
                ax.plot(c["recall_vw"], c["precision_vw"], ls=ls, lw=2,
                        color=MODEL_COLOR[kind], drawstyle="steps-post",
                        label=T["pr_label"].format(m=MODEL_NAME[kind], w=EVAL_NAME[which]))
                m = runs[run_id(src, tgt, kind, 0.05)][which]["volume_weighted"]
                if m["precision"] is not None:
                    ax.plot(m["recall"], m["precision"], marker="o", ms=8,
                            color=MODEL_COLOR[kind], mec="white", mew=2, ls="none",
                            zorder=5)
        ax.set_title(f"{SHORT[src]} → {SHORT[tgt]}")
        ax.set_xlabel(T["recall"])
        ax.set_xlim(0, 1.01)
        ax.set_ylim(0, 1.02)
    axes[0].set_ylabel(T["precision"])
    h, lab = axes[0].get_legend_handles_labels()
    h.append(plt.Line2D([], [], marker="o", ms=8, color=INK2, mec="white", mew=2, ls="none"))
    lab.append(T["pr_point"])
    fig.legend(h, lab, loc="lower center", ncol=3, fontsize=FS["leg_pr"], bbox_to_anchor=(0.5, -0.02))
    fig.suptitle(T["pr_sup"], color=INK, fontsize=FS["sup"])
    fig.tight_layout(rect=(0, 0.12 if LANG == "ru" else 0.17, 1, 1))
    fig.savefig(out / "fig1_pr_curves.png", bbox_inches="tight")
    plt.close(fig)


def fig_internal_vs_external(runs, out: Path) -> None:
    # rows: target FPR 0.05 / 0.01 for the threshold metrics; AP does not depend on the
    # threshold, so the right column shows it once per unit (volume / unique vectors)
    targets = [0.05, 0.01]
    panels = [[("recall", 0.05, "volume_weighted", T["f2_recall"].format(t=0.05)),
               ("fpr", 0.05, "volume_weighted", T["f2_fpr"].format(t=0.05)),
               ("ap", 0.05, "volume_weighted", T["f2_ap_vw"])],
              [("recall", 0.01, "volume_weighted", T["f2_recall"].format(t=0.01)),
               ("fpr", 0.01, "volume_weighted", T["f2_fpr"].format(t=0.01)),
               ("ap", 0.05, "unique_vectors", T["f2_ap_u"])]]
    groups = [(s, t, k) for s, t in DIRECTIONS for k in MODELS]
    xl = [f"{SHORT[s]}→{SHORT[t]}\n{MODEL_NAME[k]}" for s, t, k in groups]
    fig, axes = plt.subplots(len(targets), 3, figsize=fsz(11, 6.4))
    x = np.arange(len(groups))
    wd = 0.38
    for r in range(len(targets)):
        for c, (key, target, unit, title) in enumerate(panels[r]):
            ax = axes[r, c]
            for j, which in enumerate(("internal_test", "external")):
                vals = [runs[run_id(s, t, k, target)][which][unit][key] or 0.0
                        for s, t, k in groups]
                plot_vals = np.maximum(vals, 1e-5) if key == "fpr" else vals
                bars = ax.bar(x + (j - 0.5) * wd, plot_vals, wd - 0.03, **bar_kw(which, groups))
                # en labels are larger: nudge internal/external labels apart so neighbours never touch
                dx = 0 if LANG == "ru" else (j - 0.5) * 8
                for b, v in zip(bars, vals):
                    ax.annotate(fv(key, v),
                                (b.get_x() + b.get_width() / 2, b.get_height()),
                                xytext=(dx, 2), textcoords="offset points", ha="center",
                                va="bottom", fontsize=FS["ann"], color=INK2)
            if key == "fpr":
                ax.set_yscale("log")
                ax.set_ylim(1e-5, 2)
                ax.axhline(target, color=INK, lw=FS["lw_target"], ls=":")
                ax.annotate(T["target"].format(t=target), (x[0] - 0.5, target), xytext=(1, 3),
                            textcoords="offset points", ha="left", fontsize=FS["tgt"], color=INK)
            else:
                ax.set_ylim(0, 1.12)
            ax.set_xticks(x, xl, fontsize=FS["tick"])
            ax.set_title(title)
    if LANG == "ru":
        h, lab = axes[0, 0].get_legend_handles_labels()
        fig.legend(h, lab, loc="lower center", ncol=2, bbox_to_anchor=(0.5, -0.01))
    else:
        h, lab = en_eval_legend()
        fig.legend(h, lab, loc="lower center", ncol=4, fontsize=FS["leg"], bbox_to_anchor=(0.5, -0.01))
    fig.suptitle(T["f2_sup"], color=INK, fontsize=FS["sup"])
    fig.tight_layout(rect=(0, 0.04 if LANG == "ru" else 0.06, 1, 1))
    fig.savefig(out / "fig2_internal_vs_external.png", bbox_inches="tight")
    plt.close(fig)


def fig_family_recall(runs, out: Path, target: float = 0.05) -> None:
    fig, axes = plt.subplots(1, 2, figsize=fsz(10, 4.6))
    for ax, (src, tgt) in zip(axes, DIRECTIONS):
        per = {k: runs[run_id(src, tgt, k, target)]["external"]["volume_weighted"]
               ["per_family_recall"] for k in MODELS}
        fams = sorted(per["lr"], key=lambda f: per["lr"][f]["n"])  # largest on top
        y = np.arange(len(fams))
        h = 0.38
        for j, kind in enumerate(MODELS):
            vals = [per[kind][f]["recall"] for f in fams]
            yy = y + (0.5 - j) * h
            ax.barh(yy, vals, h - 0.04, color=MODEL_COLOR[kind], label=MODEL_NAME[kind])
            for yi, v in zip(yy, vals):
                if v == 0:  # an empty bar must still read as an explicit zero
                    ax.annotate(f"0 ({MODEL_NAME[kind]})", (0, yi), xytext=(2, 0),
                                textcoords="offset points", va="center", fontsize=FS["ann"],
                                color=INK2)
        ylabels = [f"{f} (n={per['lr'][f]['n']:,})".replace(",", T["thousands"]) for f in fams]
        ax.set_yticks(y, ylabels, fontsize=FS["tick"])
        ax.set_xlim(0, 1.0)
        ax.set_xlabel(T["f3_x"])
        fprs = {k: runs[run_id(src, tgt, k, target)]["external"]["volume_weighted"]["fpr"]
                for k in MODELS}  # recall alone is misleading when nearly everything alerts
        ax.set_title(T["f3_title"].format(s=SHORT[src], t=SHORT[tgt], lr=fv("fpr", fprs["lr"]),
                                          rf=fv("fpr", fprs["rf"])), fontsize=FS["t3"])
        ax.grid(axis="y", visible=False)
    h_, l_ = axes[0].get_legend_handles_labels()
    fig.legend(h_, l_, loc="lower center", ncol=2, fontsize=FS["leg"], bbox_to_anchor=(0.5, -0.01))
    fig.suptitle(T["f3_sup"].format(t=target), color=INK, fontsize=FS["sup"])
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(out / "fig3_family_recall_external.png", bbox_inches="tight")
    plt.close(fig)


def fig_port_ablation(runs, out: Path, target: float = 0.05) -> None:
    groups = [(s, t, k) for s, t in DIRECTIONS for k in MODELS]
    xl = [f"{SHORT[s]}→{SHORT[t]}\n{MODEL_NAME[k]}" for s, t, k in groups]
    panels = [("internal_test", "ap", T["f4_int"]),
              ("external", "ap", T["f4_ext"]),
              ("external", "fpr", T["f4_fpr"].format(t=target))]
    fig, axes = plt.subplots(1, 3, figsize=fsz(11, 3.6))
    x = np.arange(len(groups))
    wd = 0.38
    pal = PALETTE[LANG]
    for ax, (which, key, title) in zip(axes, panels):
        for j, (variant, color, name) in enumerate(
                (("base", pal["BASE"], T["f4_base"]),
                 ("ports", pal["PORTS"], T["f4_ports"]))):
            vals = [runs[run_id(s, t, k, target, variant)][which]["volume_weighted"][key] or 0.0
                    for s, t, k in groups]
            pv = np.maximum(vals, 1e-5) if key == "fpr" else vals
            bars = ax.bar(x + (j - 0.5) * wd, pv, wd - 0.03, color=color, label=name)
            for b, v in zip(bars, vals):
                ax.annotate(fv(key, v),
                            (b.get_x() + b.get_width() / 2, b.get_height()), xytext=(0, 2),
                            textcoords="offset points", ha="center", va="bottom",
                            fontsize=FS["ann"], color=INK2)
        if key == "fpr":
            ax.set_yscale("log")
            ax.set_ylim(1e-5, 2)
            ax.axhline(target, color=INK, lw=FS["lw_target"], ls=":")
        else:
            ax.set_ylim(0, 1.12)
        ax.set_xticks(x, xl, fontsize=FS["tick"])
        ax.set_title(title)
    h, lab = axes[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="lower center", ncol=2, fontsize=FS["leg"], bbox_to_anchor=(0.5, -0.04))
    fig.suptitle(T["f4_sup"], color=INK, fontsize=FS["sup"])
    fig.tight_layout(rect=(0, 0.06 if LANG == "ru" else 0.09, 1, 1))
    fig.savefig(out / "fig4_port_ablation.png", bbox_inches="tight")
    plt.close(fig)


def fig_robustness(results: Path, out: Path) -> None:
    """Volume-weighted FPR across split seeds (main seed + robustness seeds) vs target."""
    r = pd.read_csv(results / "robustness_seeds.csv")
    groups = [(s, t, k) for s, t in DIRECTIONS for k in MODELS]
    xl = [f"{SHORT[s]}→{SHORT[t]}\n{MODEL_NAME[k]}" for s, t, k in groups]
    fig, axes = plt.subplots(1, 2, figsize=fsz(10, 3.8), sharey=True)
    for ax, target in zip(axes, (0.05, 0.01)):
        for j, (which, mk) in enumerate((("internal_test", "o"), ("external", "D"))):
            for i, (s, t, k) in enumerate(groups):
                v = r[(r.dataset_src == s) & (r.model == k) & (r.target_fpr == target)
                      & (r.split == which)]["fpr_vw"].to_numpy()
                xs = np.full(len(v), i + (j - 0.5) * 0.36)
                if LANG == "ru":
                    ax.scatter(xs, np.maximum(v, 1e-5), s=40, marker=mk, color=EVAL_COLOR[which],
                               edgecolor="white", linewidth=1.5, zorder=3,
                               label=EVAL_NAME[which] if i == 0 else None)
                else:
                    face = tint(MODEL_COLOR[k]) if which == "internal_test" else MODEL_COLOR[k]
                    ax.scatter(xs, np.maximum(v, 1e-5), s=75, marker=mk, color=face,
                               edgecolor=MODEL_COLOR[k], linewidth=1.5, zorder=3)
        ax.axhline(target, color=INK, lw=FS["lw_target"], ls=":")
        ax.annotate(T["target"].format(t=target), (-0.5, target), xytext=(1, 3),
                    textcoords="offset points", fontsize=FS["tgt"], color=INK)
        ax.set_yscale("log")
        ax.set_ylim(5e-6, 2)
        ax.set_xticks(np.arange(len(groups)), xl, fontsize=FS["tick"])
        ax.set_title(T["f5_title"].format(t=target))
    axes[0].set_ylabel(T["f5_y"])
    if LANG == "ru":
        h, lab = axes[0].get_legend_handles_labels()
        fig.legend(h, lab, loc="lower center", ncol=2, bbox_to_anchor=(0.5, -0.03))
    else:
        grey = "#475569"
        h = [Patch(facecolor=MODEL_COLOR["lr"], label="LR"), Patch(facecolor=MODEL_COLOR["rf"], label="RF"),
             plt.Line2D([], [], marker="o", ms=9, ls="none", mfc=tint(grey, 0.7), mec=grey, mew=1.5,
                        label="circle = " + T["internal"]),
             plt.Line2D([], [], marker="D", ms=9, ls="none", mfc=grey, mec=grey, mew=1.5,
                        label="diamond = " + T["external"])]
        fig.legend(h, [x.get_label() for x in h], loc="lower center", ncol=4, fontsize=FS["leg"],
                   bbox_to_anchor=(0.5, -0.03))
    n_seeds = r["seed"].nunique()
    fig.suptitle(T["f5_sup"].format(n=n_seeds), color=INK, fontsize=FS["sup"])
    fig.tight_layout(rect=(0, 0.07 if LANG == "ru" else 0.1, 1, 1))
    fig.savefig(out / "fig5_robustness_seeds.png", bbox_inches="tight")
    plt.close(fig)


def sci(v: float) -> str:
    """5.0x10^-6 style label for tiny FPR values."""
    m, e = f"{v:.1e}".split("e")
    sup = str(int(e)).translate(str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹"))
    return f"{m}×10{sup}"


def ext_attack_rates(results: Path) -> dict[str, float]:
    """Volume-weighted attack rate of the EXTERNAL dataset, keyed by source dataset (stage3 summary.csv)."""
    df = pd.read_csv(results / "summary.csv")
    rates = {}
    for s, _t in DIRECTIONS:
        sub = df[(df.dataset_src == s) & (df.dataset_eval != s)]
        if sub.empty:
            sub = df[(df.dataset_src == s) & (df.split == "external")]
        if sub.empty:
            raise SystemExit(f"summary.csv: no external rows for {s}")
        rates[s] = float(sub["attack_rate_vw"].iloc[0])
    return rates


SLIDE_FIG_SIZE = (8.02, 5.2)  # inches = the picture's size on the slide, so font sizes are true points
# editorial slide themes: paper (light) and graphite (dark slide of the deck)
SLIDE_THEMES = {
    "light": dict(bg="#FAF9F6", ink="#161A20", ink2="#5C6470", grid="#D8DCE2", lr="#235D8A", rf="#C84B31",
                  name="fig2_slide.png"),
    "dark": dict(bg="#14181F", ink="#F2F0EB", ink2="#9AA3AE", grid="#2E3541", lr="#6FA3D2", rf="#E2694C",
                 name="fig2_slide_dark.png"),
}


def blend(color: str, bg: str, a: float) -> str:
    """Mix color toward the background by a (0 = color, 1 = background)."""
    c, b = np.array(mcolors.to_rgb(color)), np.array(mcolors.to_rgb(bg))
    return mcolors.to_hex(c + (b - c) * a)


def pct_label(v: float) -> str:
    """Plain-language percent label: ~0% / 0.6% / 16% / ~100%."""
    if v < 0.0005:
        return "≈0%"
    if v >= 0.995 and v < 1.0:
        return "≈100%"
    return f"{v * 100:.1f}%" if v < 0.1 else f"{v * 100:.0f}%"


def fig_slide(runs, results: Path, out: Path, target: float = 0.05, theme: str = "light") -> None:
    """Slide figure (2x2), editorial style: attacks caught | false alarms on top, ranking quality + key below.

    Seed 42, target FPR 0.05, volume-weighted; light bars = internal test (home network),
    solid bars = external dataset (new network, zero-shot). Values are written directly on the solid bars;
    no frames, no left spine, a hairline baseline. theme: "light" (paper) or "dark" (graphite slide).
    """
    th = SLIDE_THEMES[theme]
    bg, ink, ink2, grid = th["bg"], th["ink"], th["ink2"], th["grid"]
    mcol = {"lr": th["lr"], "rf": th["rf"]}
    rates = ext_attack_rates(results)
    groups = [(s, t, k) for s, t in DIRECTIONS for k in MODELS]
    names = [MODEL_NAME[k] for _, _, k in groups]
    rc = {"font.family": ["Arial", "DejaVu Sans"], "axes.grid": True, "figure.facecolor": bg,
          "axes.facecolor": bg, "savefig.facecolor": bg, "text.color": ink, "axes.labelcolor": ink2,
          "xtick.color": ink2, "ytick.color": ink2, "axes.edgecolor": ink2}
    with plt.rc_context(rc):
        fig = plt.figure(figsize=SLIDE_FIG_SIZE)
        gs = fig.add_gridspec(2, 2, left=0.075, right=0.985, top=0.885, bottom=0.11, wspace=0.26, hspace=0.95)
        axes = [fig.add_subplot(gs[0, 0]), fig.add_subplot(gs[0, 1]), fig.add_subplot(gs[1, 0])]
        key_ax = fig.add_subplot(gs[1, 1])
        tk, an, ti, sub = 12, 12, 14, 11.5
        panels = [("recall", "Attacks caught", "share of attack traffic detected", True),
                  ("fpr", "False alarms", f"normal traffic flagged · target {target:.0%}", True),
                  ("ap", "Ranking quality (AP)", "new network only", False)]
        bw = 0.42
        for ax, (key, title, subtitle, is_pct) in zip(axes, panels):
            pair = key != "ap"            # AP panel: new network only, against the random-guess line
            pos = np.array([0.0, 1.15, 2.85, 4.0]) if pair else np.array([0.0, 0.92, 2.3, 3.22])
            for i, (s, t, k) in enumerate(groups):
                vals = {w: runs[run_id(s, t, k, target)][w]["volume_weighted"][key] or 0.0
                        for w in ("internal_test", "external")}
                if pair:
                    for j, which in enumerate(("internal_test", "external")):
                        face = blend(mcol[k], bg, 0.62) if which == "internal_test" else mcol[k]
                        ax.bar(pos[i] + (j - 0.5) * bw, vals[which], bw * 0.94, color=face, linewidth=0, zorder=3)
                    x_lab = pos[i] + 0.5 * bw
                    y_lab = max(*vals.values(), target if key == "fpr" else 0.0)  # label clears the target line
                    lab = pct_label(vals["external"])
                else:
                    ax.bar(pos[i], vals["external"], 0.62, color=mcol[k], linewidth=0, zorder=3)
                    # on the bar, unless the label would sit on the random-guess line: then above the line
                    near = rates[s] - vals["external"] < 0.025
                    x_lab, y_lab = pos[i], rates[s] if near else vals["external"]
                    lab = f"{vals['external']:.3f}"
                ax.annotate(lab, (x_lab, y_lab), xytext=(0, 3), textcoords="offset points", ha="center",
                            va="bottom", fontsize=an, color=ink, fontweight="bold", zorder=5,
                            bbox=dict(boxstyle="square,pad=0.06", fc=bg, ec="none", alpha=0.92))
            if key == "fpr":
                ax.axhline(target, color=ink, lw=1.3, ls=":", zorder=4)
            if pair:
                ax.set_ylim(0, 1.22)
                ax.set_yticks([0, 0.5, 1.0])
                ax.set_yticklabels(["0", "50%", "100%"])
                ax.set_xlim(-0.6, 4.6)
            else:
                for d, (s, _t) in enumerate(DIRECTIONS):
                    ax.hlines(rates[s], pos[2 * d] - 0.45, pos[2 * d + 1] + 0.45, colors=ink, linestyles="--",
                              linewidth=1.4, zorder=4)
                ax.set_ylim(0, 0.16)
                ax.set_yticks([0, 0.05, 0.10, 0.15])
                ax.set_yticklabels(["0", "0.05", "0.10", "0.15"])
                ax.set_xlim(-0.55, 3.77)
            ax.tick_params(axis="y", labelsize=tk - 1, length=0, colors=ink2)
            ax.tick_params(axis="x", length=0, pad=3, colors=ink2)
            ax.set_xticks(pos, names, fontsize=tk - 0.5)
            ax.grid(axis="x", visible=False)
            ax.grid(axis="y", color=grid, lw=0.6)
            for side in ("left", "top", "right"):
                ax.spines[side].set_visible(False)
            ax.spines["bottom"].set_color(ink2)
            ax.spines["bottom"].set_linewidth(0.8)
            ax.set_title(title, fontsize=ti, loc="left", fontweight="bold", pad=19, x=-0.09, color=ink)
            ax.annotate(subtitle, xy=(-0.09, 1), xycoords="axes fraction", xytext=(0, 4),
                        textcoords="offset points", ha="left", va="bottom", fontsize=sub, color=ink2)
            for d, (s, t) in enumerate(DIRECTIONS):
                mid = (pos[2 * d] + pos[2 * d + 1]) / 2
                ax.annotate(f"{SHORT[s]} → {SHORT[t]}", xy=(mid, 0), xycoords=("data", "axes fraction"),
                            xytext=(0, -19), textcoords="offset points", ha="center", va="top",
                            fontsize=tk, fontweight="bold", color=ink)

        # key panel: what the marks mean (no data)
        key_ax.axis("off")
        key_ax.set_xlim(0, 1)
        key_ax.set_ylim(0, 1)
        rows = [("sw", mcol["lr"], "LR · linear baseline"),
                ("sw", mcol["rf"], "RF · random forest"),
                ("sw", blend(ink2, bg, 0.55), ("muted" if theme == "dark" else "light") + ": home network"),
                ("sw", ink2, ("bright" if theme == "dark" else "solid") + ": new network, no retraining"),
                ("ln", ":", f"target {target:.0%} false alarms"),
                ("ln", "--", "random guess = share of attacks"),
                ("tx", None, "one split (seed 42) · by traffic volume")]
        top, step = 1.04, 0.178
        for r, (kind, a, label) in enumerate(rows):
            y = top - r * step
            if kind == "sw":
                key_ax.add_patch(Rectangle((0.0, y - 0.055), 0.07, 0.11, fc=a, ec="none",
                                           transform=key_ax.transAxes, clip_on=False))
            elif kind == "ln":
                key_ax.plot([0.0, 0.07], [y, y], ls=a, color=ink, lw=1.4, transform=key_ax.transAxes,
                            clip_on=False)
            key_ax.text(0.0 if kind == "tx" else 0.105, y, label, va="center", ha="left", fontsize=11.5,
                        color=ink2 if kind == "tx" else ink, transform=key_ax.transAxes)
        fig.savefig(out / th["name"])  # fixed size, no bbox trimming
        plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", choices=("ru", "en"), default="ru")
    ap.add_argument("--results", type=Path,
                    default=ROOT / "experiments" / "stage3_transfer" / "results")
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    configure(args.lang)
    if args.out is None:
        args.out = ROOT / "experiments" / ("figures" if args.lang == "ru" else "figures_en")
    args.out.mkdir(parents=True, exist_ok=True)
    runs = load_runs(args.results)
    fig_pr_curves(runs, args.results / "curves", args.out)
    fig_internal_vs_external(runs, args.out)
    fig_family_recall(runs, args.out)
    fig_port_ablation(runs, args.out)
    if (args.results / "robustness_seeds.csv").exists():
        fig_robustness(args.results, args.out)
    if args.lang == "en":
        for theme in SLIDE_THEMES:
            fig_slide(runs, args.results, args.out, theme=theme)
    print(f"{len(runs)} runs -> {sorted(p.name for p in args.out.glob('*.png'))}")


if __name__ == "__main__":
    main()
