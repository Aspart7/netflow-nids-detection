"""Build the ENGLISH 1st pre-defense deck: docs/predefense1_en.pptx (10 slides).

Every number is read from committed artifacts in experiments/ (via load_data() of the audited
Russian builder, plus extra_data() below) or computed at build time (pytest count). Nothing numeric
is typed into slides, except literature facts (LIT, REFS) that come from docs/literature_matrix.csv,
the date of the pre-defense and the student IDs.

Design (v5, "Swiss academic editorial" on the Astana IT University template):
- structure and section titles of the university template ("1. Project Relevance, Goal, and Objectives"
  ... "6. Project Timeline", "References"), logo and school on the title slide;
- off-white paper (FAF9F6) with one deep graphite slide (14181F) for the transfer results;
- ink 161A20, secondary 5C6470, 0.75 pt hairlines D8DCE2; steel blue 235D8A = LR and structure,
  terracotta C84B31 = RF, alerts and the transfer failure;
- a 12-column grid: a narrow left column (big section number, kicker, the slide's thesis) and a wide right
  column (data); big editorial numbers on the plain page, journal (booktabs) tables, square markers,
  no cards, shadows, pills, icons or gradients; a quiet footer instead of a progress bar;
- Times New Roman for titles, theses and big numbers, Arial for body text, Consolas for the alert log.

Run from the repository root:
    .\\.venv\\Scripts\\python.exe scripts\\extract_aitu_logo.py "<Presentation template.pdf>"   # logo (once)
    .\\.venv\\Scripts\\python.exe scripts\\make_figures.py --lang en          # figures (once)
    .\\.venv\\Scripts\\python.exe scripts\\make_predefense_slides_en.py        # build + self-check
    .\\.venv\\Scripts\\python.exe scripts\\make_predefense_slides_en.py --check    # check an existing pptx
    .\\.venv\\Scripts\\python.exe scripts\\make_predefense_slides_en.py --no-pytest  # skip the test count ([TBD])
    .\\.venv\\Scripts\\python.exe scripts\\make_predefense_slides_en.py --out other.pptx  # write elsewhere

The self-check reopens the pptx and exits with code 1 on: shapes outside the slide, overlaps of text
shapes, estimated text overflow (real Arial / Times New Roman / Consolas metrics through PIL), body font
< 14 pt (footer excepted), a section title that wraps, pictures with a distorted aspect ratio, missing
speaker notes, and on any build warning. Shapes named decor_* (rules, markers, bars) are background art
and are exempt from the overlap check.
"""
from __future__ import annotations

import csv
import io
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lxml import etree  # noqa: E402
from PIL import Image, ImageFont  # noqa: E402
from pptx import Presentation  # noqa: E402
from pptx.dml.color import RGBColor  # noqa: E402
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE  # noqa: E402
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN  # noqa: E402
from pptx.oxml.ns import qn  # noqa: E402
from pptx.util import Emu, Inches, Pt  # noqa: E402

from make_predefense_slides import CIC, EXP, ROOT, UNSW, load_data  # noqa: E402

OUT = ROOT / "docs" / "predefense1_en.pptx"
FIG_DIR = EXP / "figures_en"
ART_DIR = ROOT / "docs" / "assets"
LOGO = ART_DIR / "aitu_logo.png"     # from the university template (scripts/extract_aitu_logo.py)
N_SLIDES = 10


# ------------------------------------------------------------------ design system
@dataclass(frozen=True)
class Pal:
    bg: str
    ink: str
    ink2: str
    rule: str
    strong: str     # heavy rule under the title
    lr: str
    rf: str


LIGHT = Pal(bg="FAF9F6", ink="161A20", ink2="5C6470", rule="D8DCE2", strong="161A20", lr="235D8A", rf="C84B31")
DARK = Pal(bg="14181F", ink="F2F0EB", ink2="9AA3AE", rule="3A414D", strong="F2F0EB", lr="6FA3D2", rf="E2694C")
INK, INK2, RULE, LR_C, RF_C = LIGHT.ink, LIGHT.ink2, LIGHT.rule, LIGHT.lr, LIGHT.rf
LOG_BG = "14181F"                    # engineering log block on slide 7

SANS, SERIF, MONO = "Arial", "Times New Roman", "Consolas"
SW, SH = 12192000, 6858000           # 13.333 x 7.5 in
MX = 0.6
CWID = 13.333 - 2 * MX               # 12.133 in
NCOL, G = 12, 0.2
COLW = (CWID - (NCOL - 1) * G) / NCOL


def colx(i: int) -> float:
    return MX + i * (COLW + G)


def span(n: int) -> float:
    return n * COLW + (n - 1) * G


RX = colx(4)                         # right (data) column: 8 of 12 columns
RW = MX + CWID - RX
LW = span(4) - 0.25                  # left column text width (4 of 12 columns)
TOP, BOT = 1.5, 6.75                 # content area
LH = 1.2                             # line-height factor used for estimates
HAIR = 0.75 / 72                     # 0.75 pt hairline, in inches
SMALL_OK = ("footer",)               # name prefixes allowed below 14 pt
TARGETS = (0.05, 0.01)               # protocol constants (docs/ARCHITECTURE.md D2)
BAND_LO, BAND_HI = 0.5 * TARGETS[0], 2 * TARGETS[0]

# section titles: the university template, with the part of a multi-slide section after the dash
SEC = {1: "1. Project Relevance, Goal, and Objectives", 2: "2. Literature Review", 3: "3. Research Methodology",
       4: "4. Initial Implementation Progress", 5: "5. Expected Results", 6: "6. Project Timeline",
       7: "References"}

# literature facts: docs/literature_matrix.csv rows [1] and [5]; docs/lit_review.md
LIT = {"n_pubs": 45, "cantone_in": "99.6%", "cantone_out": "40.24%",
       "jin_fpr": "0.189", "jin_rec": "0.108", "jin_rev_rec": "0.000", "jin_rev_fpr": "0.000"}
EVENT = "Dec 14–19, 2026"           # date window of the 1st pre-defense (docs/predefense_criteria.md)
STUDENTS = [("Petrova Anastassia Petrovna", "240958"), ("Rakhym Temirlan Zhalelovich", "241649"),
            ("Kurbanaliyev Asset Erbolovich", "257007")]  # (Surname Firstname Patronymic, student ID)
GROUP = "CS-2408"                    # all three students
SUPERVISOR = "Kuanysh Syzdykbayev"
SCHOOL = "School of Cybersecurity"
TOPIC = "Development of a Malicious Network Traffic Detection System Based on Artificial Intelligence"
SUBTITLE = "NetFlow v2 Detector Prototype and Cross-Network Transferability Evaluation"
FOOTER = "ASTANA IT UNIVERSITY · SCHOOL OF CYBERSECURITY"
ROLES = [("ML & Adaptation", "Rakhym T."), ("Detector Engine", "Kurbanaliyev A."),
         ("Live Network Testbed", "Petrova A.")]   # team roles to the final defense

# References slide (IEEE style): authors, title and year from docs/literature_matrix.csv; the venue only where
# the stored link shows it (MDPI ISSN in the URL, PLOS ONE, arXiv id). Otherwise the year alone.
# (number, authors, title, italic venue or "", venue details, year)
REFS = [
    (1, "M. Cantone, C. Marrocco, and A. Bria", "Machine Learning in Network Intrusion Detection: A Cross-Dataset "
        "Generalization Study", "", "", "2024"),
    (3, "M. Al Lail, A. Garcia, and S. Olivo", "Machine Learning for Network Intrusion Detection—A Comparative Study",
        "Future Internet", "vol. 15, no. 7, Art. no. 243", "2023"),
    (4, "D. H. Thanh", "A transfer-aware, deployment-oriented evaluation framework for NetFlow-based intrusion "
        "detection systems (TAN-IDS)", "PLOS ONE", "", "2026"),
    (5, "H. Jin and H. Lee", "Benchmark-Shift-Aware Intrusion Detection for Evolving Network Traffic: Cross-Dataset "
        "Generalization, Calibrated Alerting, and Score-Orientation Diagnostics", "Electronics",
        "vol. 15, no. 17, Art. no. 3761", "2026"),
    (7, "G. Apruzzese, L. Pajola, and M. Conti", "The Cross-Evaluation of Machine Learning-Based Network Intrusion "
        "Detection Systems", "", "", "2022"),
    (8, "L. Liu, G. Engelen, T. Lynar, D. Essam, and W. Joosen", "Error Prevalence in NIDS datasets: A Case Study "
        "on CIC-IDS-2017 and CSE-CIC-IDS-2018", "", "", "2022"),
    (14, "L. D’hooge, T. Wauters, B. Volckaert, and F. De Turck", "Investigating Generalized Performance of "
         "Data-Constrained Supervised Machine Learning Models on Novel, Related Samples in Intrusion Detection",
         "Sensors", "vol. 23, no. 4, Art. no. 1846", "2023"),
    (25, "R. Xu et al.", "Applying self-supervised learning to network intrusion detection for network flows with "
         "graph neural network", "", "arXiv:2403.01501", "2024"),
    (43, "M. Basak, D.-W. Kim, M.-M. Han, and G.-Y. Shin", "X-GANet: An Explainable Graph-Based Framework for "
         "Robust Network Intrusion Detection", "Applied Sciences", "vol. 15, no. 9, Art. no. 5002", "2025"),
    (45, "A. U. Khan", "Leakage-Aware IDS Evaluation under Unseen Attacks and Cross-Dataset Shift", "", "", "2026"),
]

WARN: list[str] = []

FONT_FILES = {"r": "C:/Windows/Fonts/arial.ttf", "sb": "C:/Windows/Fonts/arialbd.ttf",
              "ri": "C:/Windows/Fonts/ariali.ttf", "serif": "C:/Windows/Fonts/times.ttf",
              "serifb": "C:/Windows/Fonts/timesbd.ttf", "mono": "C:/Windows/Fonts/consola.ttf"}
FONT_NAME = {"r": SANS, "sb": SANS, "ri": SANS, "serif": SERIF, "serifb": SERIF, "mono": MONO}
_FONTS: dict = {}


# ------------------------------------------------------------------ number formatting (English)
def dec(x: float, nd: int) -> str:
    return f"{x:.{nd}f}"


def f3(x: float) -> str:
    return dec(x, 3)


def f4(x: float) -> str:
    return dec(x, 4)


def fpr(x: float) -> str:
    if x == 0:
        return "0"
    if x < 0.0005:
        m, e = f"{x:.1e}".split("e")
        sup = str(int(e)).translate(str.maketrans("-0123456789", "\u207b\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079"))
        return f"{m}\u00d710{sup}"
    return f4(x)


def n_fmt(x: float) -> str:
    return f"{int(round(x)):,}"


def short_m(x: float) -> str:
    return f"{x / 1e6:.1f}M"


def sgn(x: float, nd: int) -> str:
    return ("+" if x >= 0 else "\u2212") + dec(abs(x), nd)


def rng(lo: float, hi: float, nd: int, signed: bool = False) -> str:
    if signed:
        return f"{sgn(lo, nd)}\u2026{sgn(hi, nd)}"
    return f"{dec(lo, nd)}\u2013{dec(hi, nd)}"


def pct(v: float) -> str:
    """Plain-language percent for slides: ≈0% / 0.6% / 18% / ≈100% (same rule as the slide figure)."""
    if v < 0.0005:
        return "≈0%"
    if 0.995 <= v < 1.0:
        return "≈100%"
    return f"{v * 100:.1f}%" if v < 0.1 else f"{v * 100:.0f}%"


def times(x: float) -> str:
    """Speed-up factor: 5.5× below ten, 30× above."""
    return f"{x:.1f}×" if x < 10 else f"{x:.0f}×"


# ------------------------------------------------------------------ text measurement (real font metrics)
def _font(wt: str):
    if wt not in _FONTS:
        try:
            _FONTS[wt] = ImageFont.truetype(FONT_FILES[wt], 200)
        except OSError:
            _FONTS[wt] = None
            WARN.append(f"font file not found: {FONT_FILES[wt]} (width estimates fall back to 0.55 em)")
    return _FONTS[wt]


def measure(text: str, pt: float, wt: str = "r") -> float:
    """Width of text in inches at size pt."""
    text = text.replace("\u2060", "").replace("\u2011", "-")   # keep_together marks: zero width / hyphen
    f = _font(wt)
    if f is None:
        return len(text) * 0.55 * pt / 72.0
    return f.getlength(text) / 200.0 * pt / 72.0


def lines_for(runs: list, width: float) -> int:
    """Greedy word wrap of [(text, weight, pt), ...] into width inches; returns the line count."""
    width = width * 0.97  # PowerPoint wraps slightly earlier than ideal metrics
    lines, cur = 1, 0.0
    for text, wt, pt in runs:
        sp = measure(" ", pt, "r")
        for w in text.split(" "):
            if w == "":
                continue
            ww = measure(w, pt, wt)
            if cur == 0:
                cur = ww
            elif cur + sp + ww <= width:
                cur += sp + ww
            else:
                lines += 1
                cur = ww
            while cur > width:
                lines += 1
                cur -= width
    return lines


# ------------------------------------------------------------------ paragraph model
@dataclass
class P:
    runs: list = field(default_factory=list)   # [(text, weight, color)] or [(text, weight, color, size)]
    size: float = 15
    bullet: bool = False
    after: float = 4
    align: str = "l"
    bullet_color: str = INK2

    @staticmethod
    def t(text, size=15, wt="r", color=INK, bullet=False, after=4, align="l", bullet_color=INK2):
        return P([(text, wt, color)], size, bullet, after, align, bullet_color)


ALIGN = {"l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER, "r": PP_ALIGN.RIGHT}
BULLET_IND = 0.2


def put_text(tf, paras: list) -> None:
    for i, p in enumerate(paras):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = ALIGN[p.align]
        para.space_after = Pt(p.after)
        for run in p.runs:
            text, wt, color = run[:3]
            r = para.add_run()
            r.text = text
            r.font.size = Pt(run[3] if len(run) > 3 else p.size)
            r.font.bold = wt in ("sb", "serifb")
            r.font.italic = wt == "ri"
            r.font.name = FONT_NAME[wt]
            r.font.color.rgb = RGBColor.from_string(color)
        if p.bullet:
            pPr = para._p.get_or_add_pPr()
            ind = int(Inches(BULLET_IND))
            pPr.set("marL", str(ind))
            pPr.set("indent", str(-ind))
            clr = etree.SubElement(pPr, qn("a:buClr"))
            etree.SubElement(clr, qn("a:srgbClr")).set("val", p.bullet_color)
            bu = etree.SubElement(pPr, qn("a:buChar"))
            bu.set("char", "\u2013")


# ------------------------------------------------------------------ primitives
def rgb(h: str) -> RGBColor:
    return RGBColor.from_string(h)


def no_style_effect(sh) -> None:
    """Drop the theme effect reference (p:style/a:effectRef): LibreOffice draws it as a shadow otherwise."""
    st = sh._element.find(qn("p:style"))
    if st is not None:
        ref = st.find(qn("a:effectRef"))
        if ref is not None:
            ref.set("idx", "0")


def decor(slide, name, x, y, w, h, fill, line=None, shape=MSO_SHAPE.RECTANGLE, line_w=1.0):
    """Background art: a flat rectangle (rule, marker, bar) or an outline (fill=None)."""
    sh = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.name = name
    if fill is None:
        sh.fill.background()
    else:
        sh.fill.solid()
        sh.fill.fore_color.rgb = rgb(fill)
    if line:
        sh.line.color.rgb = rgb(line)
        sh.line.width = Pt(line_w)
    else:
        sh.line.fill.background()
    sh.shadow.inherit = False
    no_style_effect(sh)
    return sh


def hline(slide, name, x, y, w, color=RULE, pt=0.75):
    return decor(slide, f"decor_{name}", x, y, w, pt / 72, color)


def vline(slide, name, x, y, h, color=RULE, pt=0.75):
    return decor(slide, f"decor_{name}", x, y, pt / 72, h, color)


def square(slide, name, x, y, size, fill, line=None):
    return decor(slide, f"decor_{name}", x, y, size, size, fill, line=line, line_w=1.25)


def text(slide, name, x, y, w, h, paras, anchor="t"):
    """Plain text box, no autofit, no inner margins."""
    sh = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    sh.name = name
    tf = sh.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0)
    tf.vertical_anchor = {"t": MSO_ANCHOR.TOP, "m": MSO_ANCHOR.MIDDLE, "b": MSO_ANCHOR.BOTTOM}[anchor]
    put_text(tf, paras)
    return sh


def picture(slide, name, path: Path, x, y, w):
    """Picture at width w with its own aspect ratio; returns the height (inches)."""
    iw, ih = Image.open(path).size
    h = w * ih / iw
    pic = slide.shapes.add_picture(str(path), Inches(x), Inches(y), Inches(w), Inches(h))
    pic.name = name
    return h


def arrow(slide, name, x1, y1, x2, y2, color=INK2, width=1.25):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.name = name
    c.line.color.rgb = rgb(color)
    c.line.width = Pt(width)
    ln = c.line._get_or_add_ln()
    tail = etree.SubElement(ln, qn("a:tailEnd"))
    tail.set("type", "triangle")
    tail.set("w", "med")
    tail.set("len", "med")
    return c


def kicker(slide, name, x, y, w, label, color=INK2, align="l"):
    """Small caps-style label: Arial bold 14 pt, upper case."""
    return text(slide, name, x, y, w, 0.3, [P.t(label.upper(), 14, "sb", color, after=0, align=align)], anchor="m")


def big(slide, name, x, y, w, value, color=INK, size=50, align="l"):
    """Editorial number: Times New Roman on the plain page, no box."""
    h = size * LH / 72 + 0.02
    return text(slide, name, x, y, w, h, [P.t(value, size, "serif", color, after=0, align=align)], anchor="t")


# ------------------------------------------------------------------ deck scaffolding
class Deck:
    def __init__(self):
        self.prs = Presentation()
        self.prs.slide_width = Emu(SW)
        self.prs.slide_height = Emu(SH)
        self.n = 0

    def slide(self, section: int | None, part: str | None, notes: str, pal: Pal = LIGHT):
        """Template slide: section title (Times New Roman 30 pt bold) + heavy rule, quiet footer."""
        s = self.prs.slides.add_slide(self.prs.slide_layouts[6])
        self.n += 1
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = rgb(pal.bg)
        if section is not None:
            runs = [(SEC[section], "serifb", pal.ink, 30)]
            if part:
                runs.append((f"  —  {part}", "serif", pal.ink2, 22))
            text(s, "title", MX, 0.42, CWID, 0.62, [P(runs, 30, after=0)], anchor="b")
            hline(s, "title_rule", MX, 1.16, CWID, pal.strong, pt=1.25)
            hline(s, "footer_rule", MX, 6.93, CWID, pal.rule)
            text(s, "footer_left", MX, 7.0, 8.0, 0.26, [P.t(FOOTER, 11, "r", pal.ink2, after=0)], anchor="m")
            text(s, "footer_num", MX + CWID - 1.6, 7.0, 1.6, 0.26,
                 [P.t(f"{self.n:02d} / {N_SLIDES:02d}", 11, "r", pal.ink2, after=0, align="r")], anchor="m")
        s.notes_slide.notes_text_frame.text = notes
        return s


def lead(s, num: str, kick: str, thesis: str, pal: Pal = LIGHT, th_h: float = 1.25) -> float:
    """Left column: big section number, accent bar, kicker, the slide's thesis; column rule.
    Returns the y where the left column is free again."""
    big(s, "lead_num", MX, TOP - 0.12, LW, num, pal.lr, size=60)
    decor(s, "decor_lead_bar", MX + 0.03, TOP + 0.93, 0.42, 0.05, pal.rf)
    kicker(s, "lead_kicker", MX, TOP + 1.08, LW, kick, pal.ink2)
    text(s, "lead_thesis", MX, TOP + 1.47, LW, th_h, [P.t(thesis, 21, "serif", pal.ink, after=0)])
    vline(s, "col_rule", RX - 0.27, TOP, BOT - TOP, pal.rule)
    return TOP + 1.47 + th_h


def run_pytest():
    """Return (passed, total) from `python -m pytest -q`, or None (shown as [TBD])."""
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=str(ROOT), capture_output=True,
                           text=True, timeout=900)
    except Exception as e:  # noqa: BLE001
        WARN.append(f"pytest could not be run: {e}")
        return None
    out = (r.stdout or "") + (r.stderr or "")

    def g(pat):
        m = re.search(pat, out)
        return int(m.group(1)) if m else 0

    passed, failed, err, skipped = g(r"(\d+) passed"), g(r"(\d+) failed"), g(r"(\d+) errors?"), g(r"(\d+) skipped")
    total = passed + failed + err + skipped
    if total == 0:
        WARN.append("pytest output could not be parsed; test KPI shows [TBD]")
        return None
    if failed or err:
        print(f"WARNING: pytest reports {failed} failed / {err} errors; KPI shows {passed}/{total}")
    return passed, total


# ------------------------------------------------------------------ slides
PORT_NAME = {20: "FTP data", 21: "FTP", 22: "SSH", 25: "SMTP", 53: "DNS", 80: "HTTP", 443: "HTTPS"}


def first_alert() -> dict | None:
    p = EXP / "demo_detector" / "alerts.jsonl"
    if not p.exists():
        WARN.append(f"missing {p}")
        return None
    with open(p, encoding="utf-8") as f:
        return json.loads(f.readline())


def build(D: dict, tests) -> Deck:
    k = Deck()
    A, I = D["audit"], D["internal"]
    nf = D["n_features"]
    n_cand = D["n_candidates"]
    total_rows = A[UNSW]["n_rows"] + A[CIC]["n_rows"]
    bl, br = D["bench"]["lr"], D["bench"]["rf"]
    e2e_rf = br["end_to_end_per_record"]["p50_ms"]
    e2e_lr = bl["end_to_end_per_record"]["p50_ms"]
    rps_rf = br["throughput_streaming"]["records_per_sec_median"]
    speedup = {m: b["inference_batch"]["records_per_sec_median"] / b["throughput_streaming"]["records_per_sec_median"]
               for m, b in (("lr", bl), ("rf", br))}
    tests_val = f"{tests[0]}/{tests[1]}" if tests else "[TBD]"
    h1, up, dn_f, dn_r = D["h1"], D["h2_up"], D["h2_down_fpr"], D["h2_down_rec"]
    nseed = len(D["seeds"])
    ar = D["ext_attack_rate"]          # keyed by SOURCE dataset: attack rate of the EXTERNAL dataset
    X = D["ext42"]                     # seed 42, target 0.05, external, volume-weighted
    band_pct = f"{BAND_LO * 100:.1f}–{BAND_HI * 100:.0f}%"
    tgt_pct = f"{TARGETS[0]:.0%}"
    conflict_share = A[CIC]["conflict_rows"] / A[CIC]["n_rows"]
    leak = D["split_overlap"]

    # ================================================================ 1. Title (university template fields)
    s = k.slide(None, None,
                "Open with the thesis of the talk: this is not yet another accurate model. We ask what happens to a "
                "detector and its alert threshold when it is moved to a different network, and we built a working "
                "prototype detector. Then name the team, the group and the supervisor.")
    if LOGO.exists():
        picture(s, "decor_logo", LOGO, 0.0, 0.0, 254.25 / 72)   # template geometry: 254 pt wide at (0, 0)
    else:
        WARN.append(f"missing {LOGO}; run scripts/extract_aitu_logo.py")
    text(s, "school", 8.0, 0.5, 13.333 - 8.0 - MX, 0.5, [P.t(SCHOOL, 24, "serif", INK, after=0, align="r")],
         anchor="m")
    hline(s, "t_rule1", MX, 2.0, CWID, INK, pt=1.25)
    kicker(s, "t_over", MX, 2.17, CWID, f"1st pre-defense · diploma project · {EVENT}", RF_C)
    text(s, "title_main", MX, 2.55, CWID, 1.5, [P.t(TOPIC, 36, "serif", INK, after=0)])
    text(s, "subtitle", MX, 4.2, CWID, 0.4, [P.t(SUBTITLE, 20, "r", INK2, after=0)], anchor="m")
    hline(s, "t_rule2", MX, 5.2, CWID, RULE)
    fy = 5.36
    text(s, "f_name", MX, fy, 6.7, 1.4,
         [P.t("Full Name:", 14, "sb", INK2, after=3)]
         + [P([(nm, "serif", INK, 19), (f"  ({sid})", "serif", INK2, 17)], 19, after=1) for nm, sid in STUDENTS])
    text(s, "f_group", colx(7) - 0.1, fy, 1.75, 1.4,
         [P.t("Group:", 14, "sb", INK2, after=3), P.t(GROUP, 19, "serif", INK, after=0)])
    text(s, "f_super", colx(9) - 0.1, fy, MX + CWID - colx(9) + 0.1, 1.4,
         [P.t("Scientific Supervisor:", 14, "sb", INK2, after=3), P.t(SUPERVISOR, 19, "serif", INK, after=0)])
    vline(s, "f_div1", colx(7) - 0.3, fy + 0.05, 1.2)
    vline(s, "f_div2", colx(9) - 0.3, fy + 0.05, 1.2)

    # ================================================================ 2. Relevance, goal, objectives
    s = k.slide(1, None,
                "Intrusion detectors are usually tested on the same network they were trained on, and there they "
                f"look almost perfect. Cantone et al. [1] report MCC above {LIT['cantone_in']} in 9 of 16 internal runs, "
                f"but a mean MCC of {LIT['cantone_out']} when the model trained on CSE-CIC-IDS2018 is tested on "
                "CIC-IDS2017 (MCC: 1 = perfect, 0 = random guessing). So the question is not 'how accurate at home' but "
                "'what survives the move'. Our goal: build a detector on NetFlow flow records and measure, in both "
                "directions, how its model and its alert threshold transfer between NF-UNSW-NB15-v2 and "
                "NF-CSE-CIC-IDS2018-v2 without retraining. Three objectives: the data audit, the two-way transfer "
                "experiment, the prototype.")
    yl = lead(s, "01", "Relevance", "A detector that excels at home can fail in a new network.")
    text(s, "question", MX, yl + 0.3, LW, 0.7, [P.t("The question: what survives the move?", 17, "sb", INK, after=0)])
    kicker(s, "k_problem", RX, TOP, RW, "The problem · Cantone et al. [1]")
    big(s, "c_in", RX, TOP + 0.38, 3.1, f">{LIT['cantone_in']}", LR_C, size=60)
    text(s, "c_arrow", RX + 3.15, TOP + 0.5, 0.75, 0.8, [P.t("→", 40, "serif", INK2, after=0, align="c")])
    big(s, "c_out", RX + 4.0, TOP + 0.38, 3.6, LIT["cantone_out"], RF_C, size=60)
    text(s, "c_in_lab", RX, TOP + 1.42, 3.1, 0.3, [P.t("MCC at home · 9 of 16 runs", 14, "r", INK2, after=0)],
         anchor="m")
    text(s, "c_out_lab", RX + 4.0, TOP + 1.42, 3.6, 0.3, [P.t("mean MCC on another dataset", 14, "r", INK2, after=0)],
         anchor="m")
    text(s, "c_src", RX, TOP + 1.8, RW, 0.3,
         [P.t("Trained on CSE-CIC-IDS2018, tested on CIC-IDS2017. MCC: 1 = perfect, 0 = random.", 14, "r", INK2,
              after=0)], anchor="m")
    hline(s, "r1", RX, TOP + 2.3, RW)
    kicker(s, "k_goal", RX, TOP + 2.48, 1.7, "Goal", LR_C)
    text(s, "goal", RX + 1.9, TOP + 2.43, RW - 1.9, 1.0,
         [P.t("Build an ML detector for NetFlow traffic and measure how its model and alert threshold transfer to "
              "a new network, both ways, without retraining.", 19, "serif", INK, after=0)])
    hline(s, "r2", RX, TOP + 3.55, RW)
    kicker(s, "k_obj", RX, TOP + 3.73, 1.7, "Objectives", LR_C)
    objs = [f"Audit {short_m(total_rows)} flows → {nf} clean, leak-free features",
            "Two-way transfer of LR and RF, threshold frozen",
            "Build a working detector and measure its speed"]
    for i, t in enumerate(objs):
        y = TOP + 3.68 + i * 0.52
        text(s, f"obj_n{i + 1}", RX + 1.9, y, 0.4, 0.42, [P.t(str(i + 1), 24, "serif", RF_C, after=0)], anchor="m")
        text(s, f"obj{i + 1}", RX + 2.35, y, RW - 2.35, 0.42, [P.t(t, 16, "r", INK, after=0)], anchor="m")
        if i < 2:
            hline(s, f"obj_r{i + 1}", RX + 1.9, y + 0.47, RW - 1.9)

    # ================================================================ 3. Literature review
    s = k.slide(2, None,
                f"{LIT['n_pubs']} publications in five method families. We choose the tabular family: Logistic Regression "
                "as a linear baseline and Random Forest as a nonlinear model. They run fast on a CPU and let us control "
                "leakage and the threshold transparently. Sequence models need a sequence that one flow record does "
                "not have and cost more to train; graph models need host IP addresses, which we deliberately exclude; "
                "multi-stage pipelines blur the effect of the network change; adaptive and federated methods need "
                "labels from the new network, so they are the next phase. Closest work: Jin and Lee [5], XGBoost on "
                f"Rich-64 features: with the threshold fixed at a 5% target, FPR {LIT['jin_fpr']} at Recall "
                f"{LIT['jin_rec']} for CIC-IDS2017 to HIKARI-2021, and Recall {LIT['jin_rev_rec']} at FPR "
                f"{LIT['jin_rev_fpr']} in reverse. [5] also evaluates Transformers; we cite its XGBoost row. Gap: to our "
                "knowledge no study compares LR and RF in both zero-shot directions between these two NetFlow datasets "
                "with the threshold fixed on source validation.")
    yl = lead(s, "02", f"Literature · {LIT['n_pubs']} sources", "Simple tabular models give the cleanest transfer test.")
    hline(s, "gap_rule", MX, yl + 0.12, LW)
    kicker(s, "k_gap", MX, yl + 0.27, LW, "Research gap", RF_C)
    text(s, "gap", MX, yl + 0.65, LW, 1.6,
         [P.t("To our knowledge, no study compares LR and RF in both directions between NF-UNSW-NB15-v2 and "
              "NF-CSE-CIC-IDS2018-v2 with a frozen alert threshold.", 15, "r", INK, after=0)])
    cols = [("fam", RX, 2.6), ("str", RX + 2.7, 1.9), ("dec", RX + 4.7, 1.45), ("why", RX + 6.25, RW - 6.25)]
    heads = {"fam": "Method family", "str": "Strength", "dec": "Our decision", "why": "Why"}
    hline(s, "tb_top", RX, TOP, RW, INK, pt=1.25)
    for key, x, w in cols:
        text(s, f"th_{key}", x, TOP + 0.08, w, 0.32, [P.t(heads[key], 14, "sb", INK2, after=0)], anchor="m")
    hline(s, "tb_mid", RX, TOP + 0.47, RW, INK)
    lit = [("Tabular: LR, RF, boosting", "[1, 3, 4, 17, 19, 30]", "Fast on CPU; clear threshold", "Selected",
            "LR vs RF: linear vs nonlinear"),
           ("Sequence: CNN–LSTM", "[2, 10–13]", "High accuracy at home", "High cost",
            "A flow record has no sequence"),
           ("Transformers, two-stage", "[4, 5, 18, 22–24]", "Flexible representations", "Too complex",
            "Blurs the transfer effect"),
           ("Graph neural networks", "[25, 26, 33, 43]", "Relations between hosts", "Needs IPs",
            "We exclude IP addresses"),
           ("Adaptive and federated", "[27–29, 31, 37–39, 41]", "Drift, privacy, explanations", "Next phase",
            "Needs target labels")]
    rh = 0.64
    for i, (fam, cites, strength, decision, why) in enumerate(lit):
        y = TOP + 0.55 + i * rh
        sel = i == 0
        text(s, f"lit_fam{i + 1}", cols[0][1], y, cols[0][2], rh,
             [P.t(fam, 14, "sb", INK, after=0), P.t(cites, 14, "r", INK2, after=0)], anchor="m")
        text(s, f"lit_str{i + 1}", cols[1][1], y, cols[1][2], rh, [P.t(strength, 14, "r", INK, after=0)], anchor="m")
        square(s, f"lit_mark{i + 1}", cols[2][1], y + rh / 2 - 0.06, 0.12, LR_C if sel else None,
               line=None if sel else INK2)
        text(s, f"lit_dec{i + 1}", cols[2][1] + 0.22, y, cols[2][2] - 0.22, rh,
             [P.t(decision, 14, "sb" if sel else "r", LR_C if sel else INK2, after=0)], anchor="m")
        text(s, f"lit_why{i + 1}", cols[3][1], y, cols[3][2], rh, [P.t(why, 14, "r", INK if sel else INK2, after=0)],
             anchor="m")
    hline(s, "tb_bot", RX, TOP + 0.6 + 5 * rh, RW, INK, pt=1.25)
    cy = TOP + 0.6 + 5 * rh + 0.3
    decor(s, "decor_callout_bar", RX, cy + 0.03, 0.05, BOT - cy - 0.06, RF_C)
    kicker(s, "k_jin", RX + 0.25, cy, 4.3, "Closest work · Jin & Lee [5]", RF_C)
    text(s, "jin", RX + 0.25, cy + 0.36, 4.2, BOT - cy - 0.36,
         [P.t("XGBoost, threshold fixed at 5% false alarms: CIC-IDS2017 → HIKARI-2021, and back.", 15, "r", INK,
              after=0)])
    big(s, "jin_fpr", RX + 4.65, cy - 0.05, 1.7, f"{float(LIT['jin_fpr']) * 100:.1f}%", RF_C, size=40)
    text(s, "jin_fpr_lab", RX + 4.65, cy + 0.66, 1.7, BOT - cy - 0.66,
         [P.t("false alarms at a 5% target", 14, "r", INK2, after=0)])
    big(s, "jin_rec", RX + 6.45, cy - 0.05, RW - 6.45, f"{float(LIT['jin_rev_rec']) * 100:.0f}%", RF_C, size=40)
    text(s, "jin_rec_lab", RX + 6.45, cy + 0.66, RW - 6.45, BOT - cy - 0.66,
         [P.t("attacks caught, reverse", 14, "r", INK2, after=0)])

    # ================================================================ 4. Research methodology
    s = k.slide(3, None,
                f"UNSW = NF-UNSW-NB15-v2, {n_fmt(A[UNSW]['n_rows'])} flows; CIC = NF-CSE-CIC-IDS2018-v2, "
                f"{n_fmt(A[CIC]['n_rows'])} flows. Of {n_cand} shared candidate features we removed six unreliable fields "
                "(TTL fingerprints the testbed; the others are mismatched, constant or overflowing: MIN_TTL, MAX_TTL, "
                "ICMP_TYPE, ICMP_IPV4_TYPE, FTP_COMMAND_RET_CODE, FLOW_DURATION_MILLISECONDS) and "
                f"kept {nf}; IP addresses (absent from the files) and ports are not used. The split is 60/20/20 by "
                "unique feature vector and happens before any fitting, so no feature vector of validation or test "
                f"occurs in train (overlap {leak:.0%} in the split files); imputer, scaler and model see train only. "
                f"The threshold is the one with the highest Recall at FPR at most {TARGETS[0]} (and {TARGETS[1]}) on "
                "source validation. Then the whole bundle moves unchanged. Rates are weighted by traffic volume (the "
                f"primary unit: what an analyst would see); unique-vector metrics are stored too. {nseed} split "
                "seeds, two targets. Metrics: Recall, FPR, AP (ranking quality, independent of the threshold), "
                "precision, F1, the error matrix, per-family recall, attack share, latency and throughput.")
    yl = lead(s, "03", "Methodology", "Leak-free protocol: freeze everything, then move it.")
    hline(s, "m_rule", MX, yl + 0.12, LW)
    kicker(s, "k_measure", MX, yl + 0.27, LW, "What we measure")
    text(s, "measure", MX, yl + 0.65, LW, BOT - yl - 0.65,
         [P.t("Attacks caught (Recall), false alarms (FPR) and ranking quality (AP); also precision, F1, "
              "per-family recall and ms per flow. Rates weighted by traffic volume.", 15, "r", INK, after=0)])
    steps = [("Split first", "60/20/20 before any fitting; duplicates stay together"),
             ("Fit on train only", "Cleaning, scaling and the model never see test data"),
             ("Set threshold", f"Most attacks caught at ≤\u00a0{tgt_pct} false alarms on validation"),
             ("Freeze and move", "Same model and threshold on the other dataset, both ways")]
    sw4 = RW / 4
    hline(s, "steps_axis", RX, TOP + 0.11, RW - sw4 + 0.14, INK2)
    for i, (t_, d_) in enumerate(steps):
        x = RX + i * sw4
        square(s, f"step_sq{i + 1}", x, TOP + 0.04, 0.14, RF_C if i == 3 else LR_C)
        big(s, f"step_n{i + 1}", x, TOP + 0.3, sw4 - 0.2, f"{i + 1:02d}", RF_C if i == 3 else LR_C, size=34)
        text(s, f"step_t{i + 1}", x, TOP + 0.95, sw4 - 0.12, 0.34, [P.t(t_, 15, "sb", INK, after=0)], anchor="m")
        text(s, f"step_d{i + 1}", x, TOP + 1.33, sw4 - 0.25, 0.97, [P.t(d_, 14, "r", INK2, after=0)])
    hline(s, "m_mid", RX, TOP + 2.48, RW)
    cells = [("UNSW", short_m(A[UNSW]["n_rows"]), INK,
              f"flows; {pct(A[UNSW]['attack_rate'])} attacks, {A[UNSW]['n_families']} attack families"),
             ("CIC", short_m(A[CIC]["n_rows"]), INK,
              f"flows; {pct(A[CIC]['attack_rate'])} attacks, {A[CIC]['n_families']} attack families"),
             ("Features", str(nf), INK, f"of {n_cand} shared kept: no IPs, no ports, {n_cand - nf} unreliable removed"),
             ("Leakage", f"{leak:.0%}", LR_C, "train/test overlap: the split comes before any fitting")]
    for i, (lab, val, col, meta) in enumerate(cells):
        x = RX + i * sw4
        kicker(s, f"d_k{i + 1}", x, TOP + 2.68, sw4 - 0.2, lab)
        big(s, f"d_v{i + 1}", x, TOP + 3.02, sw4 - 0.2, val, col, size=42)
        text(s, f"d_m{i + 1}", x, TOP + 3.9, sw4 - 0.25, 1.0, [P.t(meta, 14, "r", INK2, after=0)])
        if i:
            vline(s, f"d_div{i}", x - 0.14, TOP + 2.7, 2.15)

    # ================================================================ 5. Implementation: architecture
    s = k.slide(4, "Architecture",
                "Left, offline on Kaggle (30 GB RAM): audit, split, training and the threshold; the same bundle "
                "(preprocessor, model, threshold) is used for the internal evaluation and, unchanged, for the transfer. "
                "The bundle is exported as portable.npz: plain arrays of the model and the threshold, no pickle. Right, "
                "on a laptop (8 GB RAM): the detector takes ready NetFlow v2 records and replays recorded flows; live "
                "packet capture and flow aggregation are out of scope for now (they are the live test bench in the "
                f"plan). In the demo all {D['demo']['injected_corrupt_records']} injected corrupt records were rejected "
                "and processing continued; rejects go to rejects.jsonl with a counter. Code lives in src/nids/ "
                "(schema, split, models, threshold, portable export, detector) and "
                f"is covered by {tests_val} automated tests.")
    yl = lead(s, "04", "Architecture", "One frozen bundle drives both the experiments and the detector.")
    hline(s, "a_rule", MX, yl + 0.1, LW)
    kicker(s, "k_code", MX, yl + 0.2, LW, "Code · src/nids/")
    text(s, "modules", MX, yl + 0.55, LW, 0.78,
         [P.t(t, 14, "mono", INK, after=0) for t in ("schema.py · split.py", "models.py · threshold.py",
                                                     "portable.py · detector/")])
    big(s, "tests", MX, yl + 1.4, LW, tests_val, LR_C, size=40)
    text(s, "tests_lab", MX, yl + 2.12, LW, 0.3, [P.t("automated tests pass", 14, "r", INK2, after=0)], anchor="m")
    za, zw = RX, 3.1
    bx, bw = RX + 3.4, 1.3
    zb = RX + RW - zw
    zones = [(za, "Offline · Kaggle · 30 GB", LR_C,
              ["Source dataset (Parquet)", f"Audit → {nf} features", "Split before any fitting",
               "Fit on train; threshold on val", "Evaluate: home + new network"]),
             (zb, "Online · laptop · 8 GB", RF_C,
              ["NetFlow record (replayed)", "Validate; bad records rejected", "Preprocess → model → score",
               "Score ≥ frozen threshold?", "Alert log: alerts.jsonl"])]
    for j, (zx, head, col, items) in enumerate(zones):
        kicker(s, f"z{j + 1}_head", zx, TOP, zw, head, col)
        hline(s, f"z{j + 1}_rule", zx, TOP + 0.4, zw, col, pt=1.5)
        for i, t in enumerate(items):
            y = TOP + 0.55 + i * 0.62
            last = j == 1 and i == 4
            text(s, f"z{j + 1}_n{i + 1}", zx, y - 0.04, 0.3, 0.5, [P.t(str(i + 1), 14, "sb", col, after=0)], anchor="m")
            text(s, f"z{j + 1}_t{i + 1}", zx + 0.32, y - 0.04, zw - 0.32, 0.5,
                 [P.t(t, 15, "sb" if last else "r", RF_C if last else INK, after=0)], anchor="m")
            if i < 4:
                hline(s, f"z{j + 1}_r{i + 1}", zx, y + 0.52, zw)
    kicker(s, "b_head", bx - 0.15, TOP + 1.15, bw + 0.3, "Frozen once", INK2, align="c")
    decor(s, "decor_bundle", bx, TOP + 1.55, bw, 1.35, None, line=INK, line_w=1.25)
    text(s, "b_file", bx + 0.05, TOP + 1.68, bw - 0.1, 0.4, [P.t(".npz", 18, "mono", INK, after=0, align="c")],
         anchor="m")
    text(s, "b_text", bx + 0.05, TOP + 2.12, bw - 0.1, 0.62,
         [P.t("model + threshold", 14, "r", INK2, after=0, align="c")], anchor="m")
    arrow(s, "b_in", za + zw + 0.04, TOP + 2.22, bx - 0.04, TOP + 2.22, INK)
    arrow(s, "b_out", bx + bw + 0.04, TOP + 2.22, zb - 0.04, TOP + 2.22, INK)
    hline(s, "a_bottom", RX, TOP + 3.85, RW)
    text(s, "a_caption", RX, TOP + 4.0, RW, 1.1,
         [P.t("The same bundle is evaluated at home and, unchanged, on the other dataset. The detector replays ready "
              "NetFlow v2 records; corrupt records are rejected and counted, and every alert carries score, threshold "
              "and model version. Every number on these slides is read from experiments/.", 14, "r", INK2, after=0)])

    # ================================================================ 6. Implementation: audit + home baselines
    hf = D["rf_home_fpr"]
    over = {x: sum(v > TARGETS[0] for v in hf[x]) for x in (UNSW, CIC)}
    n_over, n_runs = over[UNSW] + over[CIC], len(hf[UNSW]) + len(hf[CIC])
    hr = {x: f"{pct(min(hf[x]))}\u2013{pct(max(hf[x]))}" for x in (UNSW, CIC)}
    rf_u, rf_c = float(I[(UNSW, "rf")]["fpr_vw"]), float(I[(CIC, "rf")]["fpr_vw"])
    s = k.slide(4, "Audit & Home Baselines",
                f"Stage 1 ran on Kaggle in {n_fmt(D['audit_seconds'])} seconds with {dec(D['audit_ram_mb'] / 1000, 1)} GB "
                f"peak RAM; the {nf}-feature schema is frozen (hash {D['feature_hash']}). "
                f"{n_fmt(A[CIC]['conflict_vectors'])} CIC feature vectors carry both labels; they cover "
                f"{n_fmt(A[CIC]['conflict_rows'])} flows, {conflict_share:.0%} of CIC. The bars are the internal test, "
                f"seed 42, target {TARGETS[0]}, volume-weighted (vw). Inside each dataset RF beats LR on AP in every "
                f"seed. In this split RF's FPR vw is above the target: {fpr(rf_u)} on UNSW and {fpr(rf_c)} on CIC. Over "
                f"{nseed} seeds RF overshoots on CIC in {over[CIC]} of {nseed} (FPR vw {f4(min(hf[CIC]))}-"
                f"{f4(max(hf[CIC]))}) but on UNSW only in {over[UNSW]} of {nseed} ({f4(min(hf[UNSW]))}-"
                f"{f4(max(hf[UNSW]))}): the operating point depends on the split. Likely cause: heavy duplicate "
                "vectors fall whole into one part of the grouped split, so the threshold is coarse. The test count is "
                "read from pytest at build time.")
    yl = lead(s, "04", "Audit & home baselines", "Random Forest ranks best at home, but its false alarms overshoot.")
    hline(s, "h_rule", MX, yl + 0.1, LW)
    big(s, "h_big", MX, yl + 0.18, LW, f"{n_over} of {n_runs}", RF_C, size=48)
    text(s, "h_lab", MX, yl + 1.02, LW, 0.52,
         [P.t(f"home runs where RF's false alarms top the {tgt_pct} target", 14, "r", INK, after=0)])
    text(s, "h_rows", MX, yl + 1.6, LW, BOT - yl - 1.6,
         [P([("CIC  ", "sb", INK), (f"{over[CIC]} of {nseed} · {hr[CIC]}", "r", INK2)], 15, after=2),
          P([("UNSW  ", "sb", INK), (f"{over[UNSW]} of {nseed} · {hr[UNSW]}", "r", INK2)], 15, after=0)])
    sw4 = RW / 4
    kpis = [(short_m(total_rows), "flows audited, both datasets", INK),
            (str(nf), f"clean features of {n_cand} shared", INK),
            (f"{conflict_share:.0%}", "of CIC flows sit in vectors with both labels", INK),
            (tests_val, "automated tests pass", LR_C)]
    for i, (val, lab, col) in enumerate(kpis):
        x = RX + i * sw4
        big(s, f"kpi{i + 1}", x, TOP - 0.1, sw4 - 0.2, val, col, size=40)
        text(s, f"kpi{i + 1}_lab", x, TOP + 0.66, sw4 - 0.22, 0.75, [P.t(lab, 14, "r", INK2, after=0)])
        if i:
            vline(s, f"kpi_div{i}", x - 0.14, TOP, 1.25)
    hline(s, "b_top", RX, TOP + 1.55, RW, INK, pt=1.25)
    text(s, "bars_head", RX, TOP + 1.65, RW, 0.34,
         [P.t("Home-network test · one split (seed 42) · by traffic volume", 15, "sb", INK, after=0)], anchor="m")
    lab_w = 1.35
    ccw = (RW - lab_w) / 3
    trk = 1.45
    cols6 = [("recall_vw", "Attacks caught", 1.0), ("fpr_vw", "False alarms", 0.10), ("ap_vw", "Ranking (AP)", 1.0)]
    for c, (_key, lab, _sc) in enumerate(cols6):
        text(s, f"bars_col{c + 1}", RX + lab_w + c * ccw, TOP + 2.07, ccw - 0.1, 0.3,
             [P.t(lab, 14, "sb", INK2, after=0)], anchor="m")
    hline(s, "b_mid", RX, TOP + 2.43, RW, INK)
    offs = [0.0, 0.44, 0.98, 1.42]
    rows6 = [(UNSW, "UNSW", "lr"), (UNSW, "UNSW", "rf"), (CIC, "CIC", "lr"), (CIC, "CIC", "rf")]
    for r, (ds, dsn, m) in enumerate(rows6):
        ry = TOP + 2.55 + offs[r]
        mc = LR_C if m == "lr" else RF_C
        text(s, f"bars_row{r + 1}", RX, ry, lab_w, 0.4, [P([(f"{dsn}  ", "r", INK), (m.upper(), "sb", mc)], 15,
                                                           after=0)], anchor="m")
        for c, (key, _lab, scale) in enumerate(cols6):
            v = float(I[(ds, m)][key])
            cx = RX + lab_w + c * ccw
            col = mc if key != "fpr_vw" else (RF_C if v > TARGETS[0] else INK2)
            hline(s, f"trk{r}{c}", cx, ry + 0.2, trk, RULE)
            decor(s, f"decor_bar{r}{c}", cx, ry + 0.13, max(0.035, trk * min(v / scale, 1.0)), 0.15, col)
            if key == "fpr_vw":
                decor(s, f"decor_tgt{r}", cx + trk * TARGETS[0] / scale - 0.01, ry + 0.05, 0.02, 0.31, INK)
            lab_v = pct(v) if key != "ap_vw" else f3(v)
            text(s, f"bars_v{r + 1}{c + 1}", cx + trk + 0.08, ry, ccw - trk - 0.12, 0.4,
                 [P.t(lab_v, 14, "sb", INK, after=0)], anchor="m")
    hline(s, "b_bot", RX, TOP + 4.47, RW, INK, pt=1.25)
    text(s, "bars_key", RX, TOP + 4.57, RW, 0.6,
         [P.t(f"Black tick = {tgt_pct} false-alarm target; red = above it. Scales: attacks caught and AP 0 to 1, "
              "false alarms 0 to 10%.", 14, "r", INK2, after=0)])

    # ================================================================ 7. Implementation: prototype + speed
    dm = D["demo"]
    c = dm["counters"]
    hw_ = br["hardware"]
    env = br["meta"]["env"]
    cpu = (hw_["cpu"].replace("11th Gen Intel(R) ", "Intel ").replace("(R)", "").replace("(TM)", "")
           .replace(" @ 3.10GHz", ""))
    agree = int(round(dm["alert_agreement_with_offline_batch_scoring"] * 100))
    s = k.slide(4, "Detector Prototype & Speed",
                "The detector works end to end: it validates each record, scores it, compares the score with the "
                "frozen threshold and writes an alert with score, threshold and model version. The log block shows "
                "the first real line of alerts.jsonl from the demo run (score and threshold rounded to 4 decimals; the "
                "fields model_kind and schema_hash are left out). Ports are logged only as context; the model never "
                f"sees them. Benchmark on one laptop: RF end-to-end p50 {f3(e2e_rf)} ms, p99 "
                f"{f3(br['end_to_end_per_record']['p99_ms'])} ms; LR p50 {f3(e2e_lr)} ms; RF streaming "
                f"{n_fmt(rps_rf)} records/s. End to end = validate, score, threshold, log write. Excluded: record "
                f"parsing, packet capture, fsync. Batch scoring of {n_fmt(br['inference_batch']['batch_size'])} records at "
                "once (scoring only, without validation and logging) is "
                f"{times(speedup['rf'])} faster than streaming for RF and {times(speedup['lr'])} for LR. The demo (a "
                f"separate run) replayed {n_fmt(c['processed'])} held-out UNSW records and wrote {n_fmt(c['alerts'])} "
                f"alerts; {agree}% of them match offline batch scoring. Software: Python "
                f"{'.'.join(env['python'].split('.')[:2])}, scikit-learn {env['packages']['sklearn']}.")
    yl = lead(s, "04", "Detector prototype & speed", f"It scores a flow in {dec(e2e_rf, 2)} ms and logs every alert.")
    hline(s, "p_rule", MX, yl + 0.1, LW)
    big(s, "p_rej", MX, yl + 0.18, LW, f"{c['rejected']}/{dm['injected_corrupt_records']}", RF_C, size=44)
    text(s, "p_rej_lab", MX, yl + 0.95, LW, 0.3, [P.t("corrupt records rejected", 14, "r", INK2, after=0)],
         anchor="m")
    big(s, "p_agree", MX, yl + 1.35, LW, f"{agree}%", LR_C, size=44)
    text(s, "p_agree_lab", MX, yl + 2.12, LW, 0.3, [P.t("alerts match offline scoring", 14, "r", INK2, after=0)],
         anchor="m")
    lh = 2.45
    decor(s, "decor_log", RX, TOP, RW, lh, LOG_BG)
    decor(s, "decor_log_bar", RX, TOP, 0.06, lh, RF_C)
    text(s, "log_head", RX + 0.3, TOP + 0.12, RW - 0.5, 0.28,
         [P.t("alerts.jsonl · line 1 · demo run", 14, "mono", DARK.ink2, after=0)], anchor="m")
    al = first_alert()
    if al:
        Kc, V, Nn, U = "8C96A3", DARK.ink, DARK.rf, "8C96A3"
        lines = [[("{", U)],
                 [('  "ts"', Kc), (": ", U), (f'"{al["ts"]}"', V), (",", U)],
                 [('  "record_id"', Kc), (": ", U), (f'"{al["record_id"]}"', V), (",", U)],
                 [('  "score"', Kc), (": ", U), (f"{al['score']:.4f}", Nn), (",", U)],
                 [('  "threshold"', Kc), (": ", U), (f"{al['threshold']:.4f}", Nn), (",", U)],
                 [('  "model_version"', Kc), (": ", U), (f'"{al["model_version"]}"', V), (",", U)],
                 [('  "meta"', Kc), (": {", U), ('"L4_SRC_PORT"', Kc), (": ", U), (str(al["meta"]["L4_SRC_PORT"]), V),
                  (", ", U), ('"L4_DST_PORT"', Kc), (": ", U), (str(al["meta"]["L4_DST_PORT"]), V), ("}", U)],
                 [("}", U)]]
        text(s, "log_json", RX + 0.3, TOP + 0.48, RW - 0.5, lh - 0.58,
             [P([(t_, "mono", c_) for t_, c_ in ln], 14, after=0) for ln in lines], anchor="t")
    dport = int(al["meta"]["L4_DST_PORT"]) if al else 0
    svc = f" (port {dport} = {PORT_NAME[dport]})" if dport in PORT_NAME else ""
    text(s, "log_caption", RX, TOP + 2.57, RW, 0.55,
         [P.t(f"Ports are context only{svc}; the model never sees them. Demo: {n_fmt(c['processed'])} held-out UNSW "
              f"flows replayed → {n_fmt(c['alerts'])} alerts.", 14, "r", INK2, after=0)])
    hline(s, "s_top", RX, TOP + 3.22, RW, INK, pt=1.25)
    kicker(s, "k_speed", RX, TOP + 3.32, RW, "Time per flow · median, incl. validation and logging")
    sw3 = RW / 3
    speed = [(f"{dec(e2e_lr, 2)} ms", "LR · linear baseline", LR_C),
             (f"{dec(e2e_rf, 2)} ms", "RF · random forest", RF_C),
             (n_fmt(rps_rf), "RF flows/s, one by one", INK)]
    for i, (val, lab, col) in enumerate(speed):
        x = RX + i * sw3
        big(s, f"sp{i + 1}", x, TOP + 3.62, sw3 - 0.2, val, col, size=44)
        text(s, f"sp{i + 1}_lab", x, TOP + 4.4, sw3 - 0.2, 0.3, [P.t(lab, 14, "r", INK2, after=0)], anchor="m")
        if i:
            vline(s, f"sp_div{i}", x - 0.14, TOP + 3.65, 1.05)
    text(s, "batch", RX, TOP + 4.75, RW, 0.5,
         [P.t(f"Batch scoring: {times(speedup['rf'])} (RF), {times(speedup['lr'])} (LR) faster than one by one · "
              f"{cpu} · {dec(hw_['ram_total_gb'], 1)} GB RAM", 14, "r", INK2, after=0)])

    # ================================================================ 8. Expected results (dark slide)
    flip_all = all(h1[x]["flip"] for x in (UNSW, CIC))
    up_out = up[0] > BAND_HI
    dn_out = dn_f[1] < BAND_LO
    below_rand = all(X[(src, m)]["ap_vw"] < ar[src] for src in (UNSW, CIC) for m in ("lr", "rf"))
    s = k.slide(5, "Hypotheses & Early Transfer Findings",
                "Expected result: a measured answer, for both models and both directions, to what survives the move "
                "to a new network. H1 is about the model ranking, H2 about the threshold. The criterion for "
                "'significant' was fixed before the runs: volume-weighted FPR outside half to double the target, i.e. "
                f"outside [{BAND_LO:.3f}, {BAND_HI:.2f}] for target {TARGETS[0]}; sensitivity at {TARGETS[1]}. "
                "Bars: seed 42, target 0.05, volume-weighted; light bars are the home test, solid bars the new network "
                f"with nothing re-trained. UNSW to CIC, RF: Recall vw {f3(X[(UNSW, 'rf')]['recall_vw'])} at FPR vw "
                f"{f4(X[(UNSW, 'rf')]['fpr_vw'])}: an alarm flood. CIC to UNSW, RF: Recall vw "
                f"{fpr(X[(CIC, 'rf')]['recall_vw'])} at FPR vw {fpr(X[(CIC, 'rf')]['fpr_vw'])}: a silent detector. "
                f"Over {nseed} seeds and both targets: UNSW to CIC RF FPR vw {rng(*up, 3)}; CIC to UNSW RF FPR vw at most "
                f"{fpr(dn_f[1])} and Recall vw at most {f4(dn_r[1])}. H1: RF minus LR in AP vw is "
                f"{rng(*h1[UNSW]['int'], 2, True)} (UNSW) and {rng(*h1[CIC]['int'], 2, True)} (CIC) at home, and "
                f"{rng(*h1[UNSW]['ext'], 3, True)} (UNSW to CIC) and {rng(*h1[CIC]['ext'], 3, True)} (CIC to UNSW) after "
                "transfer. Caveat: external AP of both models is below the attack share "
                f"({f3(ar[UNSW])} in CIC, {f3(ar[CIC])} in UNSW), so LR's 'win' is a shared failure of ranking, not a "
                "success. H1 is judged on AP vw; on unique vectors the UNSW to CIC sign of RF minus LR depends on the "
                "seed (Q3 in the script). Both models also have external ROC-AUC vw of "
                f"{rng(*D['ext_roc'], 2)} over the seeds, below 0.5: worse than random ordering. 'Supported' means the "
                "pre-registered criterion holds in every split; the wording of the conclusions in the thesis is to be "
                "agreed with the supervisor. Per-family recall and the port ablation exist for seed 42; extending them "
                "to all seeds is planned for the 2nd pre-defense.", pal=DARK)
    big(s, "lead_num", MX, TOP - 0.12, LW, "05", DARK.lr, size=60)
    decor(s, "decor_lead_bar", MX + 0.03, TOP + 0.93, 0.42, 0.05, DARK.rf)
    kicker(s, "lead_kicker", MX, TOP + 1.08, LW, "Expected results", DARK.ink2)
    text(s, "lead_thesis", MX, TOP + 1.47, LW, 0.72,
         [P.t("Moving the detector breaks its ranking and its threshold.", 20, "serif", DARK.ink, after=0)])
    vline(s, "col_rule", RX - 0.27, TOP, BOT - TOP, DARK.rule)
    h1_ok, h2_ok = flip_all, up_out and dn_out
    hyps = [("h1", "H1 · model ranking", DARK.lr, TOP + 2.3,
             [f"RF's home lead flips in the new network" + ("; both rank below random." if below_rand else ".")],
             h1_ok, 0.55),
            ("h2", "H2 · alert threshold", DARK.rf, TOP + 3.72,
             [f"UNSW → CIC: {pct(X[(UNSW, 'rf')]['fpr_vw'])} false alarms",
              f"CIC → UNSW: {pct(X[(CIC, 'rf')]['recall_vw'])} attacks caught",
              f"both outside the {band_pct} band"], h2_ok, 0.78)]
    for key, lab, col, y, stmt, ok, th in hyps:
        hline(s, f"{key}_rule", MX, y, LW, DARK.rule)
        kicker(s, f"{key}_k", MX, y + 0.08, LW, lab, col)
        text(s, f"{key}_t", MX, y + 0.42, LW, th, [P.t(t, 15, "r", DARK.ink, after=0) for t in stmt])
        square(s, f"{key}_sq", MX, y + 0.42 + th + 0.12, 0.12, col)
        text(s, f"{key}_v", MX + 0.22, y + 0.42 + th + 0.02, LW - 0.22, 0.3,
             [P.t((f"Supported · {nseed}/{nseed} splits" if ok else "[TBD: check seeds]").upper(), 14, "sb",
                  DARK.ink, after=0)], anchor="m")
    fig_path = FIG_DIR / "fig2_slide_dark.png"
    if fig_path.exists():
        picture(s, "fig2_slide_dark", fig_path, RX, TOP - 0.05, RW)
    else:
        WARN.append(f"missing figure {fig_path}; run scripts/make_figures.py --lang en")

    # ================================================================ 9. Project timeline
    s = k.slide(6, None,
                "Stages 1 to 4 (audit, baselines, transfer, benchmark) were finished in December 2026. For the 2nd "
                "pre-defense we plan to treat the failure we found: add LightGBM, then few-shot adaptation on a small "
                "labelled sample (1 to 5%) of the new network's traffic plus threshold recalibration, and run the "
                "prototype on a live test bench: a NetFlow collector feeding our detector, which writes the alert log. "
                "We will also extend per-family recall and the port ablation (now seed 42 only) to all seeds. By the "
                "final defense: the thesis manuscript (by 10 April 2027) with every number checked against "
                "experiments/, and a reproducible repository. Practical value: a team can check a model and its "
                "threshold before deployment and choose them by the risk in the new network. Team roles: Rakhym T. "
                "(ML & Adaptation), Kurbanaliyev A. (Detector Engine), Petrova A. (Live Network Testbed). These "
                "are plans; dates are to be agreed with the supervisor.")
    yl = lead(s, "06", "Timeline", "Next: fix the transfer failure and test on a live network.")
    hline(s, "aim_rule", MX, yl + 0.1, LW)
    kicker(s, "k_aim", MX, yl + 0.22, LW, "Aim & practical value", LR_C)
    text(s, "aim", MX, yl + 0.6, LW, 1.25,
         [P.t("A detector that keeps its false-alarm target on a new network; model and threshold chosen by the "
              "risk there.", 17, "serif", INK, after=0)])
    text(s, "aim_note", MX, BOT - 0.32, LW, 0.3, [P.t("Dates to be agreed with the supervisor.", 14, "r", INK2,
                                                     after=0)], anchor="m")
    sw4 = RW / 4
    ms = [("Dec 2026", "Completed", "Done",
           [f"{short_m(total_rows)} flows audited, {nf} features", "LR and RF baselines",
            f"Two-way transfer, {nseed} splits", "Prototype + speed benchmark"]),
          (EVENT, "1st pre-defense", "Now",
           ["Problem, method, first results", "Prototype demo", "Feedback shapes stage 2"]),
          ("Mar–Apr 2027", "2nd pre-defense", "Planned",
           ["LightGBM; few-shot adaptation (1–5% target labels) + threshold recalibration",
            "Live testbed: collector → detector → alerts", "Families, ports: all splits"]),
          ("May–Jun 2027", "Final defense", "Planned",
           ["Thesis manuscript by 10\u00a0Apr\u00a02027", "Every number checked against experiments/",
            "Reproducible repository"])]
    ay = TOP + 0.5
    hline(s, "tl_axis", RX, ay + 0.07, 3 * sw4 + 0.16, INK2)
    decor(s, "decor_tl_done", RX, ay + 0.05, sw4, 0.045, LR_C)
    for i, (date, ttl, status, items) in enumerate(ms):
        x = RX + i * sw4
        col = LR_C if i == 0 else (RF_C if i == 1 else INK2)
        text(s, f"tl_date{i + 1}", x, TOP, sw4 - 0.15, 0.3, [P.t(date.upper(), 14, "sb", col, after=0)], anchor="m")
        square(s, f"tl_sq{i + 1}", x, ay, 0.16, col if i <= 1 else LIGHT.bg, line=None if i <= 1 else INK2)
        text(s, f"tl_title{i + 1}", x, ay + 0.3, sw4 - 0.12, 0.38, [P.t(ttl, 18, "serifb", INK, after=0)], anchor="m")
        text(s, f"tl_status{i + 1}", x, ay + 0.68, sw4 - 0.15, 0.3,
             [P.t(status, 14, "sb" if i == 1 else "r", RF_C if i == 1 else INK2, after=0)], anchor="m")
        paras = [P.t(t, 14, "r", INK, bullet=True, after=4) for t in items]
        paras[-1].after = 0
        text(s, f"tl_items{i + 1}", x, ay + 1.05, sw4 - 0.18, 2.68, paras)
        if i:
            vline(s, f"tl_div{i}", x - 0.12, ay + 0.3, 3.4)
    hline(s, "roles_rule", RX, TOP + 4.33, RW, INK, pt=1.25)
    kicker(s, "k_roles", RX, TOP + 4.40, RW, "Team roles to the final defense")
    for i, ((role, owner), col) in enumerate(zip(ROLES, (LR_C, RF_C, INK))):
        x = RX + i * (RW / 3)
        square(s, f"role_sq{i + 1}", x, TOP + 4.80, 0.12, col)
        text(s, f"role{i + 1}", x + 0.22, TOP + 4.72, RW / 3 - 0.3, 0.52,
             [P.t(role, 15, "sb", INK, after=1), P.t(owner, 14, "r", INK2, after=0)], anchor="t")

    # ================================================================ 10. References
    s = k.slide(7, None,
                "Key sources behind the problem statement, the choice of models and the gap, in IEEE style. Numbers in "
                "brackets are the numbers of the literature matrix (docs/literature_matrix.csv, "
                f"{LIT['n_pubs']} publications). A venue is given only where the stored link shows it. The datasets "
                "are the NetFlow v2 versions published on Kaggle by dhoogla. Leave this slide up during the questions.")
    half = (CWID - 0.5) / 2
    for j, part in enumerate((REFS[:5], REFS[5:])):
        paras = []
        for n, au, ti, ven, det, yr in part:
            runs = [(f"[{n}]  ", "sb", LR_C), (f"{au}, ", "r", INK), (f"“{ti},” ", "r", INK)]
            if ven:
                runs.append((ven, "ri", INK2))
                runs.append((f", {det}, {yr}." if det else f", {yr}.", "r", INK2))
            else:
                runs.append((f"{det}, {yr}." if det else f"{yr}.", "r", INK2))
            paras.append(P(runs, 14, after=9))
        paras[-1].after = 0
        text(s, f"refs{j + 1}", MX + j * (half + 0.5), TOP, half, BOT - TOP - 0.75, paras)
    vline(s, "refs_div", MX + half + 0.25, TOP, BOT - TOP - 0.8)
    hline(s, "refs_rule", MX, BOT - 0.62, CWID)
    text(s, "refs_note", MX, BOT - 0.5, CWID, 0.5,
         [P([("Full review: ", "sb", INK), (f"{LIT['n_pubs']} sources in docs/literature_matrix.csv.   ", "r", INK2),
             ("Datasets: ", "sb", INK), ("NF-UNSW-NB15-v2 and NF-CSE-CIC-IDS2018-v2, Kaggle dhoogla/nfunswnb15v2, "
                                         "dhoogla/nfcsecicids2018v2.", "r", INK2)], 14, after=0)], anchor="m")
    return k


# ------------------------------------------------------------------ self-check
def run_weight(r) -> str:
    if r.font.name == MONO:
        return "mono"
    if r.font.name == SERIF:
        return "serifb" if r.font.bold else "serif"
    if r.font.italic:
        return "ri"
    return "sb" if r.font.bold else "r"


def frame_height(tf, inner_w: float) -> tuple[float, int]:
    """Estimated text height (inches) and max line count of a pptx text frame."""
    total, maxl = 0.0, 0
    for p in tf.paragraphs:
        runs, size = [], 0.0
        for r in p.runs:
            pt = r.font.size.pt if r.font.size else 14.0
            size = max(size, pt)
            runs.append((r.text, run_weight(r), pt))
        if not runs:
            continue
        w = inner_w
        pPr = p._p.pPr
        if pPr is not None and pPr.get("marL"):
            w -= int(pPr.get("marL")) / 914400.0
        n = lines_for(runs, w)
        maxl = max(maxl, n)
        after = p.space_after.pt if p.space_after is not None else 0.0
        total += n * size * LH / 72.0 + after / 72.0
    return total, maxl


def self_check(path: Path) -> int:
    prs = Presentation(str(path))
    W, H = prs.slide_width, prs.slide_height
    print(f"File: {path}\nSlides: {len(prs.slides)}; size {W / 914400:.3f} x {H / 914400:.3f} in")
    bad = 0
    tol = 4572  # 0.005 in
    if len(prs.slides) != N_SLIDES:
        print(f"!! expected {N_SLIDES} slides")
        bad += 1
    for i, sl in enumerate(prs.slides, 1):
        has_notes = sl.has_notes_slide and sl.notes_slide.notes_text_frame.text.strip() != ""
        print(f"--- slide {i} (shapes: {len(sl.shapes)}), notes: {'yes' if has_notes else 'MISSING'}")
        if not has_notes:
            bad += 1
        boxes = []
        for sh in sl.shapes:
            l, t, w, h = sh.left, sh.top, sh.width, sh.height
            r_, b_ = l + w, t + h
            inside = l >= 0 and t >= 0 and r_ <= W and b_ <= H
            if not inside:
                print(f"   !! outside the slide: {sh.name}")
                bad += 1
            is_conn = sh.__class__.__name__ == "Connector"
            if not is_conn and not sh.name.startswith("decor"):
                boxes.append((sh.name, l, t, r_, b_))
            if sh.has_text_frame and sh.text_frame.text.strip():
                tf = sh.text_frame
                inner_w = (w - tf.margin_left - tf.margin_right) / 914400.0
                hh, maxl = frame_height(tf, inner_w)
                hh += (tf.margin_top + tf.margin_bottom) / 914400.0
                if hh > h / 914400.0 + 0.02:
                    print(f"   !! text overflow: {sh.name} needs {hh:.2f} in > {h / 914400.0:.2f}")
                    bad += 1
                if sh.name == "title" and maxl > 1:
                    print(f"   !! title wraps to {maxl} lines")
                    bad += 1
                bp = tf._txBody.find(qn("a:bodyPr"))
                if bp is not None and (bp.find(qn("a:normAutofit")) is not None or bp.find(qn("a:spAutoFit")) is not None):
                    print(f"   !! autofit enabled: {sh.name}")
                    bad += 1
                small_ok = sh.name.startswith(SMALL_OK)
                for p in tf.paragraphs:
                    for rn in p.runs:
                        if rn.font.size is not None and rn.font.size < Pt(14) and not small_ok:
                            print(f"   !! font < 14 pt: {sh.name} ({rn.font.size.pt})")
                            bad += 1
            if sh.__class__.__name__ == "Picture":
                iw, ih = Image.open(io.BytesIO(sh.image.blob)).size
                if abs((w / h) - (iw / ih)) / (iw / ih) > 0.01:
                    print(f"   !! picture aspect ratio distorted: {sh.name}")
                    bad += 1
        for a in range(len(boxes)):
            for b in range(a + 1, len(boxes)):
                n1, l1, t1, r1, b1 = boxes[a]
                n2, l2, t2, r2, b2 = boxes[b]
                if min(r1, r2) - max(l1, l2) > tol and min(b1, b2) - max(t1, t2) > tol:
                    print(f"   !! overlap: {n1} x {n2}")
                    bad += 1
    print("\nBuild warnings:" if WARN else "\nNo build warnings.")
    for w_ in WARN:
        print("  -", w_)
    print(f"Violations: {bad}")
    return 1 if (bad or WARN) else 0


NB_TERMS = ("Learning-Based", "NF-UNSW-NB15-v2", "NF-CSE-CIC-IDS2018-v2", "CSE-CIC-IDS2018", "CIC-IDS2017", "HIKARI-2021",
            "CIC-IDS-2017", "CSE-CIC-IDS-2018", "Two-Way", "Cross-Dataset", "end-to-end", "pre-defense", "CS-2408", "few-shot")
WJ = "⁠"  # word joiner: forbids a line break next to a range dash / ellipsis


def keep_together(prs) -> None:
    """Stop renderers from breaking dataset names and numeric ranges across lines (display only)."""
    def fix(t: str) -> str:
        for term in NB_TERMS:
            t = t.replace(term, term.replace("-", "‑"))
        t = re.sub(r"(?<=[\d)])\s?([–…])\s?(?=[\d+−\-(])", lambda m: WJ + m.group(1) + WJ, t)
        return t

    for slide in prs.slides:
        for sh in slide.shapes:
            if sh.has_text_frame:
                for p in sh.text_frame.paragraphs:
                    for r in p.runs:
                        if r.text and r.font.name != MONO:
                            r.text = fix(r.text)


def extra_data(D: dict) -> None:
    """Numbers the English deck needs beyond load_data(): external seed-42 rows, the candidate count,
    RF home FPR over seeds and the train/test feature-vector overlap of the split."""
    a = json.loads((EXP / "stage1_data_audit.json").read_text(encoding="utf-8"))
    D["n_candidates"] = len(a["alignment"]["common_candidate_features"])
    rows = list(csv.DictReader(open(EXP / "stage3_transfer" / "results" / "robustness_seeds.csv", newline="",
                                    encoding="utf-8")))
    home = {}
    for r in rows:   # internal test, RF, every seed, primary target: is the home FPR above target?
        if (r.get("variant", "base") == "base" and r["split"] == "internal_test" and r["model"] == "rf"
                and abs(float(r["target_fpr"]) - TARGETS[0]) < 1e-9):
            home.setdefault(r["dataset_src"], []).append(float(r["fpr_vw"]))
    D["rf_home_fpr"] = home
    ext = {}
    for r in rows:
        if (r.get("variant", "base") == "base" and r["split"] == "external" and int(r["seed"]) == 42
                and abs(float(r["target_fpr"]) - TARGETS[0]) < 1e-9):
            ext[(r["dataset_src"], r["model"])] = {c: float(r[c]) for c in ("recall_vw", "fpr_vw", "ap_vw")}
    if len(ext) != 4:
        raise SystemExit(f"robustness_seeds.csv: expected 4 external seed-42 rows, got {len(ext)}")
    D["ext42"] = ext
    ov = []
    for ds in (UNSW, CIC):   # share of val/test feature vectors also present in train (grouped split)
        sp_ = json.loads((EXP / "stage2_internal" / "results" / f"{ds}__split.json").read_text(encoding="utf-8"))
        ov += list(sp_["feature_vector_overlap_with_train"].values())
    D["split_overlap"] = max(ov)
    roc = [float(r["roc_auc_vw"]) for r in rows if r.get("variant", "base") == "base" and r["split"] == "external"]
    D["ext_roc"] = (min(roc), max(roc))


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    out = OUT
    if "--out" in sys.argv:   # build elsewhere, e.g. while the deck is open in PowerPoint
        out = Path(sys.argv[sys.argv.index("--out") + 1]).resolve()
    if "--check" in sys.argv:
        return self_check(out)
    D = load_data()
    extra_data(D)
    tests = None if "--no-pytest" in sys.argv else run_pytest()
    if tests is None and "--no-pytest" in sys.argv:
        WARN.append("pytest skipped (--no-pytest): test KPI shows [TBD]")
    deck = build(D, tests)
    out.parent.mkdir(parents=True, exist_ok=True)
    keep_together(deck.prs)
    deck.prs.save(str(out))
    print(f"Saved: {out}")
    return self_check(out)


if __name__ == "__main__":
    sys.exit(main())
