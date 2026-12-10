"""Сборка презентации 1-й предзащиты: docs/predefense1.pptx (русская версия v1, устарела).

С 07.12.2026 актуальна только английская колода docs/predefense1_en.pptx
(scripts/make_predefense_slides_en.py); русский pptx удалён из репозитория.
Этот модуль оставлен как общий загрузчик: английский генератор импортирует из него
load_data() и константы (ROOT, EXP, UNSW, CIC). Его запуск снова создаст русский pptx.

Все числа читаются из закоммиченных артефактов experiments/ (не из */output/):
  stage1_data_audit.json, stage2_internal/results/summary.csv,
  stage3_transfer/results/{summary.csv, robustness_seeds.csv},
  stage4_bench/{bench_lr,bench_rf}.json, demo_detector/summary.json,
  figures/fig2_internal_vs_external.png.

Запуск (из корня репозитория):
    .\\.venv\\Scripts\\python.exe scripts\\make_predefense_slides.py
    .\\.venv\\Scripts\\python.exe scripts\\make_predefense_slides.py --check   # только проверка готового pptx

После сохранения скрипт открывает pptx и проверяет границы 13,333 x 7,5 дюйма,
пересечения фигур и минимальные кегли; код возврата 1, если есть нарушения.
"""
from __future__ import annotations

import csv
import json
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

from lxml import etree
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
EXP = ROOT / "experiments"
OUT = ROOT / "docs" / "predefense1.pptx"

UNSW = "NF-UNSW-NB15-v2"
CIC = "NF-CSE-CIC-IDS2018-v2"
SHORT = {UNSW: "UNSW", CIC: "CIC"}
NBSP = " "
MINUS = "−"

# ------------------------------------------------------------------ стиль
FONT = "Calibri"
INK = "1F2937"
ACC = "0B5FA5"
ACC_L = "EAF2FB"
GREY = "6B7280"
LINE = "B7C9DD"
WHITE = "FFFFFF"
BG = "F8FAFC"
SW, SH = 12192000, 6858000  # 13,333 x 7,5 дюйма
MX = 0.6                    # левое/правое поле, дюймы
CW = 12.133                 # ширина контента, дюймы

WARN: list[str] = []


# ------------------------------------------------------------------ форматирование чисел
def dec(x: float, nd: int) -> str:
    return f"{x:.{nd}f}".replace(".", ",")


def f3(x: float) -> str:
    return dec(x, 3)


def f4(x: float) -> str:
    return dec(x, 4)


def fpr(x: float) -> str:
    """FPR: 4 знака; совсем малые значения — в научной записи."""
    if x == 0:
        return "0"
    if x < 0.0005:
        m, e = f"{x:.1e}".split("e")
        sup = str(int(e)).translate(str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹"))
        return m.replace(".", ",") + "·10" + sup
    return f4(x)


def n_fmt(x: float) -> str:
    return f"{int(round(x)):,}".replace(",", NBSP)


def sgn(x: float, nd: int) -> str:
    return ("+" if x >= 0 else MINUS) + dec(abs(x), nd)


def rng(lo: float, hi: float, nd: int, signed: bool = False) -> str:
    if signed:
        return f"{sgn(lo, nd)}…{sgn(hi, nd)}"
    return f"{dec(lo, nd)}–{dec(hi, nd)}"


# ------------------------------------------------------------------ чтение артефактов
def read_json(p: Path) -> dict:
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def read_csv(p: Path) -> list[dict]:
    with open(p, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def find_key(obj, key):
    """Первое значение по ключу в произвольной вложенности (None, если нет)."""
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        for v in obj.values():
            r = find_key(v, key)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = find_key(v, key)
            if r is not None:
                return r
    return None


def load_data() -> dict:
    D: dict = {}
    # --- Этап 1
    a = read_json(EXP / "stage1_data_audit.json")
    ds = {}
    for name in (UNSW, CIC):
        d = a["datasets"][name]
        dup = d["duplicates_final_features"]
        fam = d["labels"]["family_counts"]
        ds[name] = {
            "n_rows": d["n_rows"],
            "attack_rate": d["labels"]["attack_rate"],
            "n_families": len([k for k in fam if k.lower() != "benign"]),
            "unique": dup["unique_feature_vectors"],
            "conflict_vectors": dup["label_conflict_vectors"],
            "conflict_rows": dup["label_conflict_rows"],
        }
    D["audit"] = ds
    D["n_features"] = len(find_key(a, "final_features"))
    D["feature_hash"] = find_key(a, "feature_hash")
    D["audit_seconds"] = find_key(a, "total_seconds")
    D["audit_ram_mb"] = find_key(a, "peak_rss_mb")
    # --- Этап 2: внутренний тест seed 42, цель 0.05
    s2 = read_csv(EXP / "stage2_internal" / "results" / "summary.csv")
    inter = {}
    for r in s2:
        if r["split"] == "test" and abs(float(r["target_fpr"]) - 0.05) < 1e-9:
            inter[(r["dataset_src"], r["model"])] = r
    D["internal"] = inter
    # --- Этап 3: устойчивость по seed
    rb = [r for r in read_csv(EXP / "stage3_transfer" / "results" / "robustness_seeds.csv")
          if r.get("variant", "base") == "base"]
    idx = {}
    for r in rb:
        idx[(r["dataset_src"], r["split"], r["model"], round(float(r["target_fpr"]), 4), int(r["seed"]))] = r
    seeds = sorted({int(r["seed"]) for r in rb})
    D["seeds"] = seeds

    def val(src, split, model, tgt, seed, col):
        return float(idx[(src, split, model, tgt, seed)][col])

    h1 = {}
    for src in (UNSW, CIC):
        di = [val(src, "internal_test", "rf", 0.05, s, "ap_vw") - val(src, "internal_test", "lr", 0.05, s, "ap_vw") for s in seeds]
        de = [val(src, "external", "rf", 0.05, s, "ap_vw") - val(src, "external", "lr", 0.05, s, "ap_vw") for s in seeds]
        h1[src] = {"int": (min(di), max(di)), "ext": (min(de), max(de)),
                   "flip": all(x > 0 for x in di) and all(x < 0 for x in de)}
    D["h1"] = h1

    def ext_range(src, model, col):
        v = [val(src, "external", model, t, s, col) for t in (0.05, 0.01) for s in seeds]
        return min(v), max(v)

    D["h2_up"] = ext_range(UNSW, "rf", "fpr_vw")            # UNSW->CIC, RF
    D["h2_down_fpr"] = ext_range(CIC, "rf", "fpr_vw")       # CIC->UNSW, RF
    D["h2_down_rec"] = ext_range(CIC, "rf", "recall_vw")
    # доля атак по объёму во внешнем датасете (= AP случайного ранжирования); ключ — источник
    D["ext_attack_rate"] = {src: val(src, "external", "lr", 0.05, seeds[0], "attack_rate_vw") for src in (UNSW, CIC)}
    # --- Этап 4
    bench = {}
    for m in ("lr", "rf"):
        bench[m] = read_json(EXP / "stage4_bench" / f"bench_{m}.json")
    D["bench"] = bench
    # --- демо
    D["demo"] = read_json(EXP / "demo_detector" / "summary.json")
    D["fig2"] = EXP / "figures" / "fig2_internal_vs_external.png"
    return D


# ------------------------------------------------------------------ оценка размера текста
def wrap_lines(text: str, width_in: float, pt: float, bold: bool = False) -> int:
    cw = pt * (0.58 if bold else 0.55) / 72.0
    maxc = max(1, int(width_in / cw))
    total = 0
    for para in text.split("\n"):
        cur, n = 0, 1
        for w in para.split(" "):
            L = len(w)
            if cur == 0:
                cur = L
            elif cur + 1 + L <= maxc:
                cur += 1 + L
            else:
                n += 1
                cur = L
            while cur > maxc:
                n += 1
                cur -= maxc
        total += n
    return total


@dataclass
class P:
    runs: list = field(default_factory=list)   # [(text, bold, color)]
    size: float = 16
    bullet: bool = False
    after: float = 4
    align: str = "l"

    @staticmethod
    def t(text, size=16, bold=False, color=INK, bullet=False, after=4, align="l"):
        return P([(text, bold, color)], size, bullet, after, align)

    @property
    def text(self):
        return "".join(r[0] for r in self.runs)

    @property
    def any_bold(self):
        return any(r[1] for r in self.runs)


ALIGN = {"l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER, "r": PP_ALIGN.RIGHT}


def put_text(tf, paras: list[P], inner_w: float) -> float:
    """Заполняет text_frame, возвращает оценку высоты текста в дюймах."""
    total = 0.0
    for i, p in enumerate(paras):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = ALIGN[p.align]
        para.space_after = Pt(p.after)
        for text, bold, color in p.runs:
            r = para.add_run()
            r.text = text
            r.font.size = Pt(p.size)
            r.font.bold = bool(bold)
            r.font.name = FONT
            r.font.color.rgb = RGBColor.from_string(color)
        w = inner_w
        if p.bullet:
            pPr = para._p.get_or_add_pPr()
            ind = int(Inches(0.28))
            pPr.set("marL", str(ind))
            pPr.set("indent", str(-ind))
            bu = etree.SubElement(pPr, qn("a:buChar"))
            bu.set("char", "•")
            w -= 0.28
        total += wrap_lines(p.text, w, p.size, p.any_bold) * p.size * 1.2 / 72.0 + p.after / 72.0
    return total


# ------------------------------------------------------------------ примитивы слайда
class Deck:
    def __init__(self):
        self.prs = Presentation()
        self.prs.slide_width = Emu(SW)
        self.prs.slide_height = Emu(SH)
        self.n = 0

    def slide(self, title: str | None, notes: str):
        s = self.prs.slides.add_slide(self.prs.slide_layouts[6])
        self.n += 1
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = RGBColor.from_string(BG)
        if title is not None:
            lines = wrap_lines(title, CW - 0.2, 28, True)
            if lines > 1:
                WARN.append(f"slide {self.n}: заголовок в {lines} строки")
            box(s, "title", MX, 0.3, CW, 0.75, [P.t(title, 28, True, INK, after=0)], anchor="m", margin=0.1)
            rect(s, "decor_underline", MX + 0.1, 1.08, 1.4, 0.06, ACC)
        box(s, "slide_number", 12.2, 6.95, 0.9, 0.4, [P.t(str(self.n), 14, False, GREY, after=0, align="r")],
            anchor="m", margin=0.05)
        s.notes_slide.notes_text_frame.text = notes
        return s


def rect(slide, name, x, y, w, h, fill, line=None, shape=MSO_SHAPE.RECTANGLE):
    sh = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.name = name
    sh.fill.solid()
    sh.fill.fore_color.rgb = RGBColor.from_string(fill)
    if line:
        sh.line.color.rgb = RGBColor.from_string(line)
        sh.line.width = Pt(1.25)
    else:
        sh.line.fill.background()
    sh.shadow.inherit = False
    return sh


def box(slide, name, x, y, w, h, paras, fill=None, line=None, anchor="t", margin=0.12,
        rounded=False, vmargin=None):
    """Текстовый блок (textbox без заливки или автофигура с заливкой)."""
    vm = margin * 0.6 if vmargin is None else vmargin
    if fill is None and line is None:
        sh = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    else:
        sh = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE,
                                    Inches(x), Inches(y), Inches(w), Inches(h))
        if rounded:
            sh.adjustments[0] = 0.08
        if fill is None:
            sh.fill.background()
        else:
            sh.fill.solid()
            sh.fill.fore_color.rgb = RGBColor.from_string(fill)
        if line:
            sh.line.color.rgb = RGBColor.from_string(line)
            sh.line.width = Pt(1.25)
        else:
            sh.line.fill.background()
        sh.shadow.inherit = False
    sh.name = name
    tf = sh.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.margin_left = tf.margin_right = Inches(margin)
    tf.margin_top = tf.margin_bottom = Inches(vm)
    tf.vertical_anchor = {"t": MSO_ANCHOR.TOP, "m": MSO_ANCHOR.MIDDLE, "b": MSO_ANCHOR.BOTTOM}[anchor]
    est = put_text(tf, paras, w - 2 * margin)
    if est + 2 * vm > h + 1e-6:
        WARN.append(f"'{name}': оценка высоты текста {est + 2 * vm:.2f} дюйма > блока {h:.2f}")
    return sh


def takeaway(slide, text):
    return box(slide, "takeaway", MX, 6.35, 11.4, 0.7, [P.t(text, 16, True, WHITE, after=0)],
               fill=ACC, anchor="m", margin=0.15, vmargin=0.05)


def node(slide, name, x, y, w, h, text, accent=False, size=14):
    return box(slide, name, x, y, w, h,
               [P.t(text, size, accent, WHITE if accent else INK, after=0, align="c")],
               fill=ACC if accent else ACC_L, line=ACC, anchor="m", margin=0.08, rounded=True, vmargin=0.05)


def arrow(slide, name, x1, y1, x2, y2):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.name = name
    c.line.color.rgb = RGBColor.from_string(ACC)
    c.line.width = Pt(2.25)
    ln = c.line._get_or_add_ln()
    tail = etree.SubElement(ln, qn("a:tailEnd"))
    tail.set("type", "triangle")
    tail.set("w", "med")
    tail.set("len", "med")
    return c


def table(slide, name, x, y, col_w, rows, size=13, min_h=0.42, aligns=None, bold_first_col=False,
          max_bottom=6.3):
    """Таблица с высотой строк по оценке переноса текста. Возвращает нижнюю границу (дюймы)."""
    nr, nc = len(rows), len(col_w)
    heights = []
    for i, row in enumerate(rows):
        lines = 1
        for j, txt in enumerate(row):
            b = (i == 0) or (bold_first_col and j == 0)
            lines = max(lines, wrap_lines(txt, col_w[j] - 0.18, size, b))
        heights.append(max(min_h, lines * size * 1.2 / 72.0 + 0.14))
    gs = slide.shapes.add_table(nr, nc, Inches(x), Inches(y), Inches(sum(col_w)), Inches(sum(heights)))
    gs.name = name
    tbl = gs.table
    tbl.first_row = True
    tbl.horz_banding = False
    for j, w in enumerate(col_w):
        tbl.columns[j].width = Inches(w)
    for i in range(nr):
        tbl.rows[i].height = Inches(heights[i])
        for j in range(nc):
            cell = tbl.cell(i, j)
            head = i == 0
            cell.fill.solid()
            cell.fill.fore_color.rgb = RGBColor.from_string(ACC if head else (WHITE if i % 2 else ACC_L))
            cell.margin_left = cell.margin_right = Inches(0.09)
            cell.margin_top = cell.margin_bottom = Inches(0.05)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = cell.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            al = (aligns[j] if aligns else "l")
            p.alignment = ALIGN[al]
            r = p.add_run()
            r.text = rows[i][j]
            r.font.size = Pt(size)
            r.font.name = FONT
            r.font.bold = head or (bold_first_col and j == 0)
            r.font.color.rgb = RGBColor.from_string(WHITE if head else INK)
    bottom = y + sum(heights)
    if bottom > max_bottom + 1e-6:
        WARN.append(f"'{name}': низ таблицы {bottom:.2f} > {max_bottom}")
    return bottom


# ------------------------------------------------------------------ слайды
def build(D: dict) -> Deck:
    k = Deck()
    A = D["audit"]
    I = D["internal"]
    nf = D["n_features"]

    # ---- 1. Титул
    s = k.slide(None,
                "Тезис: диплом не про ещё одну модель с высокой точностью, а про то, что происходит с детектором "
                "и его порогом при смене источника трафика. Назвать тему, коллектив, руководителя.")
    rect(s, "decor_side", 0, 0, 0.35, 7.5, ACC)
    box(s, "title_main", 1.0, 1.2, 11.7, 2.6,
        [P.t("Прототип бинарной NIDS на метаданных NetFlow v2 и двусторонняя оценка "
             "междатасетной переносимости моделей", 32, True, INK, after=0)], anchor="m", margin=0.1)
    rect(s, "decor_rule", 1.1, 3.9, 1.8, 0.07, ACC)
    box(s, "subtitle", 1.0, 4.1, 11.7, 0.6,
        [P.t("1-я предзащита дипломного проекта, 14–19 декабря 2026", 22, False, ACC, after=0)],
        anchor="m", margin=0.1)
    box(s, "team", 1.0, 4.9, 11.7, 1.7,
        [P.t("Студенты: [ФИО студентов]", 20, False, INK, after=6),
         P.t("Научный руководитель: [ФИО научного руководителя]", 20, False, INK, after=6),
         P.t("[Вуз / кафедра]", 20, False, INK, after=0)], margin=0.1)

    # ---- 2. Актуальность, цель, задачи
    s = k.slide("Актуальность, цель и задачи",
                "Тезис: высокий результат на внутреннем тесте не говорит, как детектор поведёт себя в другой сети. "
                "Цель: протокол оценки и прототип NIDS; шесть задач идут от аудита данных до бенчмарка.")
    box(s, "relevance", MX, 1.4, CW, 1.05,
        [P([("Актуальность. ", True, ACC),
            ("Высокие метрики внутреннего теста не показывают поведение детектора в другой сети: "
             "при смене источника трафика меняется ранжирование и смещается рабочий порог [1, 5].", False, INK)],
           17, after=0)], fill=WHITE, line=LINE, anchor="m")
    box(s, "goal", MX, 2.6, CW, 1.3,
        [P([("Цель. ", True, ACC),
            ("Построить воспроизводимый протокол оценки и прототип бинарной NIDS на потоковых метаданных "
             "NetFlow v2 и количественно оценить двусторонний zero-shot перенос Logistic Regression и "
             "Random Forest между NF-UNSW-NB15-v2 и NF-CSE-CIC-IDS2018-v2.", False, INK)], 17, after=0)],
        fill=WHITE, line=LINE, anchor="m")
    tasks = [
        f"Аудит датасетов и согласованная схема из {nf} признаков",
        "Протокол без утечек: сплит до обучения, порог на val",
        "Внутренние baseline LR и RF на обоих датасетах",
        "Двусторонний zero-shot перенос, проверка H1 и H2",
        "Прототип: валидация, скор, порог, журнал тревог",
        "Бенчмарк задержки и records/sec, записка",
    ]
    cwid = (CW - 2 * 0.2) / 3
    for i, t in enumerate(tasks):
        r_, c_ = divmod(i, 3)
        box(s, f"task{i + 1}", MX + c_ * (cwid + 0.2), 4.1 + r_ * 1.15, cwid, 1.0,
            [P([(f"{i + 1}. ", True, ACC), (t, False, INK)], 15, after=0)],
            fill=ACC_L, line=ACC, anchor="m", rounded=True)

    # ---- 3. Литобзор
    s = k.slide("Литературный обзор: пять классов методов",
                "Тезис: по 45 публикациям выбран табличный класс: LR как линейный baseline и RF как нелинейная "
                "модель. Остальные классы усложняют изоляцию эффекта сдвига домена. "
                "Jin и Lee [5]: перенос порога даёт и рост FPR, и пропуск атак.")
    rows = [
        ["Класс методов", "Преимущества", "Ограничения", "Решение для проекта"],
        ["Классические табличные (LR, RF, бустинг) [1, 3, 4, 17, 19, 30]", "Быстрый инференс на CPU; прозрачный контроль утечек и порога",
         "Чувствительны к сдвигу признаков между сетями", "Основной выбор: LR vs RF"],
        ["CNN–LSTM / Attention [2, 10–13]", "Высокая точность на внутренних тестах",
         "Нет последовательности в одной записи; дороже инференс", "Не выбран"],
        ["Transformer / 2-stage [4, 5, 18, 22–24]", "Гибкие представления признаков",
         "Много стадий; без целевой разметки деградируют при сдвиге", "Не выбран: мешает изолировать эффект"],
        ["Графовые (GNN) [25, 26, 33, 43]", "Учитывают связи между хостами",
         "Нужны граф и IP-узлы; много RAM/GPU", "Не выбран: нет stateless-обработки"],
        ["Адаптивные / FL / XAI [27–29, 31, 37–39, 41]", "Дрейф, приватность, интерпретация",
         "Нужны новые метки и обратная связь", "Вне скоупа: развитие после оценки"],
    ]
    bottom = table(s, "lit_table", MX, 1.4, [2.45, 3.25, 3.4, 3.033], rows, size=13, bold_first_col=True,
                   max_bottom=5.75)
    box(s, "lit_caption", MX, bottom + 0.08, CW, 0.4,
        [P.t("45 публикаций [1–45], docs/literature_matrix.csv; сводка из docs/lit_review.md", 14, False, GREY,
             after=0)], anchor="m", margin=0.1)
    takeaway(s, "Jin и Lee [5], XGBoost: порог при целевом FPR 5% после переноса даёт FPR 0,189 "
                "в одном направлении и Recall 0 в обратном")

    # ---- 4. Пробел и гипотезы
    s = k.slide("Пробел, гипотезы и планируемые метрики",
                "Тезис: нет сравнения LR и RF в обоих направлениях zero-shot переноса при пороге, зафиксированном "
                "на val источника. Две гипотезы проверяются раздельно по направлениям. «Существенно» для H2: "
                "FPR по объёму вне полосы от 0,5 до 2 целевых значений.")
    box(s, "gap", MX, 1.4, CW, 0.8,
        [P([("Пробел. ", True, ACC),
            ("Нет сравнения LR и RF в обоих направлениях zero-shot переноса при пороге, "
             "зафиксированном на val источника.", False, INK)], 16, after=0)], anchor="m")
    box(s, "h1", MX, 2.35, 7.6, 1.3,
        [P.t("H1", 18, True, ACC, after=2),
         P.t("Преимущество RF над LR на внутреннем тесте может не сохраниться при переносе на внешний "
             "источник.", 16, after=0)], fill=WHITE, line=LINE, anchor="m")
    box(s, "h2", MX, 3.8, 7.6, 2.1,
        [P.t("H2", 18, True, ACC, after=2),
         P.t("Внешний FPR при перенесённом пороге может существенно выйти за цель: вверх (поток тревог) "
             "или вниз (пропуск атак).", 16, after=6),
         P.t("«Существенно»: FPR vw вне [0,5·цель; 2·цель]", 15, True, ACC, after=0)],
        fill=WHITE, line=LINE, anchor="m")
    box(s, "metrics", 8.45, 2.35, 4.283, 3.55,
        [P.t("Планируемые метрики", 18, True, ACC, after=6),
         P.t("Confusion Matrix, Precision, Recall, F1", 15, bullet=True, after=4),
         P.t("FPR и AP: порог и ранжирование отдельно", 15, bullet=True, after=4),
         P.t("attack_rate выборки", 15, bullet=True, after=4),
         P.t("Recall по семействам атак", 15, bullet=True, after=4),
         P.t("Задержка и records/sec", 15, bullet=True, after=0)], fill=ACC_L, line=ACC, anchor="m")
    takeaway(s, "Ценность: выбор модели и порога по риску во внешней сети, а не по внутреннему тесту")

    # ---- 5. Методология и стек
    s = k.slide("Методология и стек",
                "Тезис: протокол исключает утечки: сплит по группам идентичных векторов до любых преобразований, "
                "порог только на val источника, перенос без дообучения в обе стороны. AP отделяет качество "
                "ранжирования от смещения порога. FPR храним в двух единицах, основная единица: объём трафика.")
    box(s, "protocol", MX, 1.4, 7.55, 4.8,
        [P.t("Протокол", 18, True, ACC, after=6),
         P.t(f"Данные: NF-UNSW-NB15-v2 ({n_fmt(A[UNSW]['n_rows'])} потоков) ↔ "
             f"NF-CSE-CIC-IDS2018-v2 ({n_fmt(A[CIC]['n_rows'])})", 16, bullet=True, after=6),
         P.t(f"{nf} признака: без IP, портов и артефактов стенда", 16, bullet=True, after=6),
         P.t("Групповой сплит 60/20/20 по вектору признаков до любых преобразований", 16, bullet=True, after=6),
         P.t("Порог: max Recall при FPR ≤ 0,05 (и 0,01) на val источника; перенос без дообучения "
             "в обе стороны", 16, bullet=True, after=6),
         P.t("AP отдельно от порога; FPR в двух единицах: объём трафика (основная) и уникальные векторы",
             16, bullet=True, after=0)], fill=WHITE, line=LINE, anchor="m")
    box(s, "stack", 8.4, 1.4, 4.333, 4.8,
        [P.t("Стек", 18, True, ACC, after=6),
         P.t("Python, scikit-learn: единый Pipeline для LR и RF", 15, bullet=True, after=6),
         P.t("Parquet, float32 и компактные целые типы: CIC-2018 помещается в память", 15, bullet=True, after=6),
         P.t("Kaggle, 30 ГБ RAM: аудит, обучение, перенос", 15, bullet=True, after=6),
         P.t("Локальный ноутбук 8 ГБ: прототип и бенчмарк", 15, bullet=True, after=6),
         P.t("JSON/CSV в experiments/: все числа из артефактов", 15, bullet=True, after=0)],
        fill=ACC_L, line=ACC, anchor="m")
    takeaway(s, "Утечки исключены: сплит до обучения, порог только на val источника")

    # ---- 6. Архитектура
    s = k.slide("Архитектура: эксперименты и прототип",
                "Тезис: один и тот же bundle (препроцессор, модель, порог) используется и для внутренней оценки, "
                "и для переноса без изменений. Прототип принимает готовые записи NetFlow v2; живой захват трафика "
                "вне рамок работы. Структура кода: src/nids/.")
    w, gap = 2.05, 0.47
    cx = [MX + i * (w + gap) for i in range(5)]
    box(s, "h_exp", MX, 1.3, CW, 0.4,
        [P.t("Конвейер экспериментов: LR и RF, оба направления", 16, True, ACC, after=0)], anchor="m", margin=0.05)
    r1 = [f"Parquet источника", f"Аудит и схема: {nf} признака", "Сплит train / val / test до преобразований",
          "fit: препроцессор + модель (train)", "Порог на val: max Recall при FPR ≤ цели"]
    for i, t in enumerate(r1):
        node(s, f"exp_n{i + 1}", cx[i], 1.75, w, 0.95, t)
        if i < 4:
            arrow(s, f"exp_a{i + 1}", cx[i] + w, 2.225, cx[i + 1], 2.225)
    arrow(s, "exp_a_down", cx[4] + w / 2, 2.7, cx[4] + w / 2, 3.1)
    node(s, "exp_bundle", cx[4], 3.1, w, 0.9, "Bundle: препроцессор + модель + порог", accent=True)
    wide = 2 * w + gap
    node(s, "exp_eval", cx[2], 3.1, wide, 0.9, "Оценка: test источника и весь внешний датасет без изменений")
    node(s, "exp_out", cx[0], 3.1, wide, 0.9, "experiments/: JSON, CSV, графики")
    arrow(s, "exp_a_b2e", cx[4], 3.55, cx[2] + wide, 3.55)
    arrow(s, "exp_a_e2o", cx[2], 3.55, cx[0] + wide, 3.55)
    box(s, "h_proto", MX, 4.2, CW, 0.4,
        [P.t("Конвейер прототипа: воспроизведение записанных потоков", 16, True, ACC, after=0)],
        anchor="m", margin=0.05)
    r3 = ["Запись потока (dict / строка CSV)", "validate_record: поля, типы, знак",
          "Препроцессор → модель → score", "score ≥ порог?", "alerts.jsonl: score, порог, версия модели"]
    for i, t in enumerate(r3):
        node(s, f"proto_n{i + 1}", cx[i], 4.65, w, 0.95, t, accent=(i == 4))
        if i < 4:
            arrow(s, f"proto_a{i + 1}", cx[i] + w, 5.125, cx[i + 1], 5.125)
    arrow(s, "proto_a_rej", cx[1] + w / 2, 5.6, cx[1] + w / 2, 5.85)
    node(s, "proto_rej", cx[1], 5.85, w, 0.65, "rejects.jsonl + счётчик")
    box(s, "src_struct", cx[2], 5.85, 3 * w + 2 * gap, 0.65,
        [P([("src/nids/: ", True, ACC),
            ("schema · data · split · audit · models · threshold · metrics · experiment "
             "· portable · runinfo · detector/", False, INK)], 14, after=0)], fill=WHITE, line=LINE, anchor="m", margin=0.1)

    # ---- 7. Реализовано: аудит и baseline
    s = k.slide("Реализовано: аудит данных и внутренние baseline",
                f"Тезис: Этап 1 выполнен на Kaggle за {n_fmt(D['audit_seconds'])} с; схема из {nf} признаков "
                "зафиксирована. Внутри домена RF сильнее LR по AP, но объёмный FPR RF уже выходит за цель 0,05; "
                "вероятная причина: тяжёлые векторы целиком попадают в одну часть группового сплита. "
                "Здесь seed 42; разброс по 5 seed на слайде 8.")
    rows = [["Датасет", "Потоков", "attack_rate", "Семейств", "Уникальных векторов", "Векторов с обеими метками"]]
    for nm in (UNSW, CIC):
        a = A[nm]
        rows.append([nm, n_fmt(a["n_rows"]), f3(a["attack_rate"]), str(a["n_families"]),
                     n_fmt(a["unique"]), n_fmt(a["conflict_vectors"])])
    b1 = table(s, "audit_table", MX, 1.4, [3.0, 1.75, 1.45, 1.3, 2.0, 2.633], rows, size=14,
               aligns=["l", "r", "c", "c", "r", "r"], max_bottom=3.2)
    box(s, "audit_caption", MX, b1 + 0.05, CW, 0.4,
        [P.t(f"Этап 1: Kaggle, {n_fmt(D['audit_seconds'])} с, пик RAM {dec(D['audit_ram_mb'] / 1000, 1)} ГБ; "
             f"{nf} признака, feature_hash {D['feature_hash']}", 14, False, GREY, after=0)], anchor="m", margin=0.1)
    box(s, "int_heading", MX, b1 + 0.55, CW, 0.4,
        [P.t("Внутренний тест (seed 42), цель FPR 0,05; vw = по объёму трафика", 16, True, ACC, after=0)],
        anchor="m", margin=0.1)
    rows = [["Датасет", "Модель", "Доля атак (тест)", "Recall vw", "FPR vw", "AP vw"]]
    for nm in (UNSW, CIC):
        for m in ("lr", "rf"):
            r = I[(nm, m)]
            rows.append([SHORT[nm], m.upper(), f3(float(r["attack_rate_vw"])), f3(float(r["recall_vw"])), fpr(float(r["fpr_vw"])),
                         f3(float(r["ap_vw"]))])
    table(s, "internal_table", MX, b1 + 0.98, [2.6, 1.5, 2.2, 1.95, 1.95, 1.933], rows, size=14,
          aligns=["l", "c", "c", "c", "c", "c"], min_h=0.4, max_bottom=6.3)
    takeaway(s, f"Внутри домена RF сильнее LR по AP, но FPR RF уже выше цели 0,05 "
                f"({fpr(float(I[(UNSW, 'rf')]['fpr_vw']))} и {fpr(float(I[(CIC, 'rf')]['fpr_vw']))})")

    # ---- 8. Задел: перенос
    h1, up, dn_f, dn_r = D["h1"], D["h2_up"], D["h2_down_fpr"], D["h2_down_rec"]
    nseed = len(D["seeds"])
    s = k.slide("Задел: zero-shot перенос UNSW ↔ CIC",
                "Тезис: при переносе с фиксированным порогом внешний FPR уходит и вверх (UNSW→CIC, RF), и вниз "
                "(CIC→UNSW, RF, пропуск атак). Знак преимущества RF над LR по AP меняется. Оговорка: AP обеих "
                "моделей ниже доли атак, «преимущество LR» вне домена, это общий провал ранжирования. "
                "Полный анализ, Recall по семействам и порты, на 2-й предзащите.")
    iw, ih = Image.open(D["fig2"]).size
    bw, bh = 8.3, 4.85
    sc = min(bw / iw, bh / ih)
    pw, ph = iw * sc, ih * sc
    pic = s.shapes.add_picture(str(D["fig2"]), Inches(MX), Inches(1.4), Inches(pw), Inches(ph))
    pic.name = "fig2"
    flip_all = all(h1[x]["flip"] for x in (UNSW, CIC))
    box(s, "verdicts", 9.1, 1.4, 3.633, 4.85,
        [P.t(f"Этап 3, {nseed} seed; vw = по объёму трафика", 14, False, GREY, after=4),
         P.t("H1: " + ("знак RF−LR по AP vw меняется" if flip_all else "знак RF−LR меняется не во всех seed"),
             15, True, ACC, after=3),
         P.t(f"внутри: {rng(*h1[UNSW]['int'], 2, True)} (UNSW), {rng(*h1[CIC]['int'], 2, True)} (CIC)", 14,
             bullet=True, after=3),
         P.t(f"перенос: {rng(*h1[UNSW]['ext'], 3, True)} (UNSW→CIC), {rng(*h1[CIC]['ext'], 3, True)} (CIC→UNSW)",
             14, bullet=True, after=8),
         P.t("H2: FPR vw вне полосы вверх и вниз (цели 0,05 и 0,01)", 15, True, ACC, after=3),
         P.t(f"вверх: UNSW→CIC, RF: {rng(*up, 3)}", 14, bullet=True, after=3),
         P.t(f"вниз: CIC→UNSW, RF: ≤ {fpr(dn_f[1])} при Recall vw ≤ {f4(dn_r[1])}", 14,
             bullet=True, after=0)], fill=WHITE, line=LINE, anchor="m")
    ar = D["ext_attack_rate"]
    takeaway(s, f"Вне домена AP ниже доли атак ({f3(ar[UNSW])} в CIC, {f3(ar[CIC])} в UNSW): "
                "«преимущество LR» есть общий провал ранжирования")

    # ---- 9. Прототип и бенчмарк
    dm, bl, br = D["demo"], D["bench"]["lr"], D["bench"]["rf"]
    c = dm["counters"]
    hw = br["hardware"]
    env = br["meta"]["env"]
    s = k.slide("Прототип детектора и локальный бенчмарк",
                "Тезис: скелет прототипа работает: испорченные записи отклоняются, тревоги пишутся в журнал и "
                "совпадают с офлайн-оценкой. Бенчмарк: три раздельных замера на одном ноутбуке. "
                "Ограничения: replay уникальных тестовых векторов, без разбора записей и захвата трафика.")
    box(s, "demo", MX, 1.45, 4.4, 4.75,
        [P.t("Демо детектора", 18, True, ACC, after=6),
         P.t(f"{n_fmt(c['processed'])} отложенных записей UNSW; RF, порог при FPR 0,05", 16, bullet=True, after=6),
         P.t(f"Испорченных отклонено: {c['rejected']} из {dm['injected_corrupt_records']}", 16, bullet=True,
             after=6),
         P.t(f"Тревог: {n_fmt(c['alerts'])}", 16, bullet=True, after=6),
         P.t(f"Совпадение с офлайн-батчем: {int(round(dm['alert_agreement_with_offline_batch_scoring'] * 100))}%",
             16, bullet=True, after=6),
         P.t(f"Сквозная p50 в демо: {dec(dm['timing_demo']['end_to_end']['p50_ms'], 2)} мс", 16, bullet=True,
             after=0)], fill=ACC_L, line=ACC, anchor="m")
    rows = [["Модель", "Инференс p50, мс", "Сквозная p50, мс", "Сквозная p99, мс", "records/sec, поток",
             "records/sec, батч"]]
    for m, b in (("LR", bl), ("RF", br)):
        rows.append([m, f3(b["inference_single_record"]["p50_ms"]), f3(b["end_to_end_per_record"]["p50_ms"]),
                     f3(b["end_to_end_per_record"]["p99_ms"]),
                     n_fmt(b["throughput_streaming"]["records_per_sec_median"]),
                     n_fmt(b["inference_batch"]["records_per_sec_median"])])
    b2 = table(s, "bench_table", 5.25, 1.45, [0.8, 1.2, 1.2, 1.2, 1.54, 1.543], rows, size=13,
               aligns=["l", "c", "c", "c", "r", "r"], min_h=0.45, max_bottom=3.6)
    rep = br["consistency"]
    box(s, "bench_cond", 5.25, 3.2, 7.483, 3.0,
        [P.t("Условия замера", 16, True, ACC, after=4),
         P.t(f"{hw['cpu'].replace('11th Gen Intel(R) ', 'Intel ').replace('(R)', '').replace('(TM)', '').replace(' @ 3.10GHz', '')}, "
             f"{hw['physical_cores']} ядра / {hw['logical_cpus']} потоков, {dec(hw['ram_total_gb'], 1)} ГБ RAM, "
             f"Windows 10", 14, bullet=True, after=3),
         P.t(f"Python {env['python'].split('.')[0]}.{env['python'].split('.')[1]}, "
             f"scikit-learn {env['packages']['sklearn']}, numpy {env['packages']['numpy']}", 14, bullet=True,
             after=3),
         P.t(f"{n_fmt(br['n_records'])} записей × {br['repeats']} повтора, один процесс, по одной записи",
             14, bullet=True, after=3),
         P.t(f"Bundle UNSW; решения совпали с офлайн-батчем во всех повторах (тревог: RF {n_fmt(rep['offline_batch_alerts'])}, "
             f"LR {n_fmt(bl['consistency']['offline_batch_alerts'])} из {n_fmt(br['n_records'])})",
             14, bullet=True, after=3),
         P.t("Не входят: разбор записей, захват трафика; flush без fsync", 14, bullet=True, after=0)],
        fill=WHITE, line=LINE, anchor="m")
    takeaway(s, f"Сквозная p50: LR {f3(bl['end_to_end_per_record']['p50_ms'])} мс, "
                f"RF {f3(br['end_to_end_per_record']['p50_ms'])} мс; "
                f"поток {n_fmt(bl['throughput_streaming']['records_per_sec_median'])} и "
                f"{n_fmt(br['throughput_streaming']['records_per_sec_median'])} записей/с")

    # ---- 10. Таймлайн
    s = k.slide("Таймлайн до финальной защиты",
                "Тезис: технический минимум (Этапы 1–4) выполнен досрочно. Дальше: текст записки со сверкой "
                "чисел и ссылок, 2-я предзащита и финальная защита. Даты 2-й предзащиты и защиты "
                "согласовать с научным руководителем.")
    items = [
        ("Дек 2026", "Этапы 1–4 выполнены: аудит, baseline, перенос, бенчмарк", True),
        ("14–19.12.2026", "1-я предзащита (офлайн)", False),
        ("Янв – 10.04.2027", "Текст записки: главы, сверка чисел и ссылок", False),
        ("Март–апрель 2027", "2-я предзащита: результаты и демо прототипа", False),
        ("Май–июнь 2027", "Финальная защита: записка, презентация, репозиторий", False),
    ]
    cw5 = (CW - 4 * 0.22) / 5
    rect(s, "decor_timeline", MX, 3.27, CW, 0.06, ACC)
    for i, (d, t, done) in enumerate(items):
        x = MX + i * (cw5 + 0.22)
        box(s, f"tl_date{i + 1}", x, 2.0, cw5, 0.95,
            [P.t(d, 16, True, ACC, after=0, align="c")], anchor="b", margin=0.05)
        m = rect(s, f"decor_marker{i + 1}", x + cw5 / 2 - 0.18, 3.12, 0.36, 0.36,
                 ACC if done else WHITE, ACC, MSO_SHAPE.OVAL)
        box(s, f"tl_card{i + 1}", x, 3.75, cw5, 1.95,
            [P.t(t, 14, False, INK, after=0, align="c")], fill=WHITE, line=LINE, anchor="m", rounded=True)
    takeaway(s, "Даты 2-й предзащиты и финальной защиты согласовать с научным руководителем")
    return k


# ------------------------------------------------------------------ самопроверка
def self_check(path: Path) -> int:
    prs = Presentation(str(path))
    W, H = prs.slide_width, prs.slide_height
    print(f"Файл: {path}\nСлайдов: {len(prs.slides)}; размер {W / 914400:.3f} x {H / 914400:.3f} дюйма")
    bad = 0
    tol = 4572  # 0,005 дюйма
    for i, sl in enumerate(prs.slides, 1):
        print(f"--- слайд {i} (фигур: {len(sl.shapes)}), заметки: {'да' if sl.has_notes_slide and sl.notes_slide.notes_text_frame.text.strip() else 'НЕТ'}")
        if not (sl.has_notes_slide and sl.notes_slide.notes_text_frame.text.strip()):
            bad += 1
        boxes = []
        for sh in sl.shapes:
            l, t, w, h = sh.left, sh.top, sh.width, sh.height
            r_, b_ = l + w, t + h
            inside = l >= 0 and t >= 0 and r_ <= W and b_ <= H
            print(f"   {sh.name:<18} x={l / 914400:6.3f} y={t / 914400:6.3f} w={w / 914400:6.3f} h={h / 914400:6.3f} "
                  f"-> r={r_ / 914400:6.3f} b={b_ / 914400:6.3f} {'OK' if inside else 'ВНЕ СЛАЙДА'}")
            if not inside:
                bad += 1
            is_conn = sh.__class__.__name__ == "Connector"
            if not is_conn and not sh.name.startswith("decor"):
                boxes.append((sh.name, l, t, r_, b_))
            # кегли
            in_table = getattr(sh, "has_table", False) and sh.has_table
            if in_table:
                for row in sh.table.rows:
                    for cell in row.cells:
                        for p in cell.text_frame.paragraphs:
                            for rn in p.runs:
                                if rn.font.size is not None and rn.font.size < Pt(12):
                                    print(f"   !! кегль таблицы < 12 pt: {sh.name}")
                                    bad += 1
            elif sh.has_text_frame:
                for p in sh.text_frame.paragraphs:
                    for rn in p.runs:
                        if rn.font.size is not None and rn.font.size < Pt(14):
                            print(f"   !! кегль < 14 pt: {sh.name} ({rn.font.size.pt})")
                            bad += 1
        for a in range(len(boxes)):
            for b in range(a + 1, len(boxes)):
                n1, l1, t1, r1, b1 = boxes[a]
                n2, l2, t2, r2, b2 = boxes[b]
                if min(r1, r2) - max(l1, l2) > tol and min(b1, b2) - max(t1, t2) > tol:
                    print(f"   !! пересечение: {n1} x {n2}")
                    bad += 1
    print("\nПредупреждения оценки текста:" if WARN else "\nПредупреждений оценки текста нет.")
    for w_ in WARN:
        print("  -", w_)
    print(f"Нарушений: {bad}")
    return 1 if (bad or WARN) else 0


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if "--check" in sys.argv:
        return self_check(OUT)
    D = load_data()
    deck = build(D)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    deck.prs.save(str(OUT))
    print(f"Сохранено: {OUT}")
    return self_check(OUT)


if __name__ == "__main__":
    sys.exit(main())
