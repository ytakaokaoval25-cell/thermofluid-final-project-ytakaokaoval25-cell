# 最終発表（2026-12-18，9 分）のスライドを編集可能な pptx で作る．
#   python3 slides/make_pptx.py                     -> slides/final_presentation.pptx（動画はポスター画像のみ）
#   python3 slides/make_pptx.py --movie PATH.mp4    -> 付録の動画スライドに mp4 を埋め込む（mp4 入りの pptx は commit しない）
# 必要：python-pptx（1.0 系）．図は各手順の results/ から読む．数値は各 README / results の値を手で写した（出典は発表者ノート）．
# 見出しは名詞句，本文はである調，文字はすべて編集可能なテキスト．書体はテーマ（Arial / 游ゴシック）で一括変更できる．
import argparse
import os
import re
import subprocess
import tempfile

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAVY = RGBColor(0x1F, 0x3A, 0x5F)
ACCENT = RGBColor(0xC0, 0x39, 0x2B)
BLUE = RGBColor(0x2E, 0x5F, 0xB4)
GRAY = RGBColor(0x5F, 0x6B, 0x7A)
LIGHT = RGBColor(0xEE, 0xF2, 0xF7)
BLACK = RGBColor(0x1C, 0x1C, 0x1C)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
MATH_FONT = "Cambria Math"
TOTAL_MAIN = 13  # 本編の枚数（ページ番号の分母）

W, H = Inches(13.333), Inches(7.5)


def fig(path):
    return os.path.join(ROOT, path)


# ---------- テキスト（簡易記法：^{..} 上付き，_{..} 下付き，**..** 強調，$..$ 数式書体） ----------
TOKEN = re.compile(r"(\^\{[^}]*\}|_\{[^}]*\}|\*\*[^*]+\*\*|\$[^$]+\$)")


MATHSYM = set("∼≈⟨⟩")


def demath(ch):
    """数学用英数字（𝑏，𝐮 など）を ASCII に戻し，(文字, 斜体, 太字) を返す．どの書体でも文字化けしないようにする．"""
    o = ord(ch)
    if ch == "ℎ":
        return "h", True, False
    if 0x1D400 <= o <= 0x1D433:  # 太字
        k = o - 0x1D400
        return (chr(ord("A") + k) if k < 26 else chr(ord("a") + k - 26)), False, True
    if 0x1D434 <= o <= 0x1D467:  # 斜体
        k = o - 0x1D434
        return (chr(ord("A") + k) if k < 26 else chr(ord("a") + k - 26)), True, False
    if 0x1D6FC <= o <= 0x1D71B:  # 斜体ギリシャ小文字
        return chr(0x03B1 + o - 0x1D6FC), True, False
    return ch, False, False


def split_math(text):
    out, cur, cur_key = [], "", None
    for ch in text:
        c, it, bd = demath(ch)
        key = ("alpha", it, bd) if (it or bd) else ("sym",) if ch in MATHSYM else ("plain",)
        if key != cur_key and cur:
            out.append((cur, cur_key))
            cur = ""
        cur += c
        cur_key = key
    if cur:
        out.append((cur, cur_key))
    return out


def add_runs(p, text, size, color=BLACK, bold=False, math=False):
    for part in TOKEN.split(text):
        if not part:
            continue
        kind, body = None, part
        if part.startswith("^{"):
            kind, body = "sup", part[2:-1]
        elif part.startswith("_{"):
            kind, body = "sub", part[2:-1]
        elif part.startswith("**"):
            kind, body = "bold", part[2:-2]
        elif part.startswith("$"):
            kind, body = "math", part[1:-1]
        for seg, key in split_math(body):
            r = p.add_run()
            r.text = seg
            f = r.font
            f.size = Pt(size)
            f.color.rgb = ACCENT if kind == "bold" else color
            f.bold = bold or kind == "bold" or (key[0] == "alpha" and key[2])
            if key[0] == "alpha":
                f.italic = key[1]
                f.name = MATH_FONT
            elif key[0] == "sym" or ((math or kind == "math") and all(ord(c) < 0x3000 for c in seg)):
                f.name = MATH_FONT
            if kind in ("sup", "sub"):
                r._r.get_or_add_rPr().set("baseline", "30000" if kind == "sup" else "-25000")


def textbox(slide, x, y, w, h, lines, size=18, color=BLACK, bullet=False, spacing=1.15,
            align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, math=False, bold=False, space_after=6):
    tb = slide.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(0.05)
    tf.margin_top = tf.margin_bottom = Inches(0.03)
    if isinstance(lines, str):
        lines = [lines]
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = spacing
        p.space_after = Pt(space_after)
        lvl = 0
        if isinstance(line, tuple):  # (レベル, 文字列)
            lvl, line = line
        if bullet:
            set_bullet(p, lvl, size)
        add_runs(p, line, size - 2 * lvl, color=color, bold=bold, math=math)
    return tb


def set_bullet(p, level, size):
    pPr = p._p.get_or_add_pPr()
    indent = Emu(Inches(0.28 + 0.3 * level))
    pPr.set("marL", str(indent))
    pPr.set("indent", str(-Emu(Inches(0.25))))
    for tag in ("a:buNone", "a:buChar", "a:buAutoNum"):
        for e in pPr.findall(qn(tag)):
            pPr.remove(e)
    buClr = etree.SubElement(pPr, qn("a:buClr"))
    clr = etree.SubElement(buClr, qn("a:srgbClr"))
    clr.set("val", "1F3A5F")
    bu = etree.SubElement(pPr, qn("a:buChar"))
    bu.set("char", "•" if level == 0 else "–")


# ---------- 枠 ----------
def base_slide(prs, title, page, section=None, notes=None):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    # 見出し
    textbox(s, Inches(0.55), Inches(0.32), Inches(11.6), Inches(0.7), title, size=28, color=NAVY, bold=True,
            anchor=MSO_ANCHOR.MIDDLE)
    line = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(0.55), Inches(1.08), Inches(12.78), Inches(1.08))
    line.line.color.rgb = NAVY
    line.line.width = Pt(1.5)
    if section:
        textbox(s, Inches(10.4), Inches(0.12), Inches(2.4), Inches(0.3), section, size=11, color=GRAY,
                align=PP_ALIGN.RIGHT)
    # フッター
    textbox(s, Inches(0.55), Inches(7.05), Inches(9), Inches(0.3), "熱流体力学演習 2026 最終発表　水平対流における海底地形の影響",
            size=10, color=GRAY)
    if page is not None:
        label = f"{page} / {TOTAL_MAIN}" if isinstance(page, int) else page
        textbox(s, Inches(11.3), Inches(7.05), Inches(1.5), Inches(0.3), label, size=11, color=GRAY,
                align=PP_ALIGN.RIGHT)
    if notes:
        s.notes_slide.notes_text_frame.text = notes
    return s


def box(slide, x, y, w, h, fill=LIGHT, line=None, shape=MSO_SHAPE.RECTANGLE):
    b = slide.shapes.add_shape(shape, x, y, w, h)
    b.fill.solid()
    b.fill.fore_color.rgb = fill
    if line is None:
        b.line.fill.background()
    else:
        b.line.color.rgb = line
        b.line.width = Pt(1.25)
    b.shadow.inherit = False
    return b


def arrow(slide, x1, y1, x2, y2, color=NAVY, width=2.25):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, x1, y1, x2, y2)
    c.line.color.rgb = color
    c.line.width = Pt(width)
    ln = c.line._get_or_add_ln()
    tail = etree.SubElement(ln, qn("a:tailEnd"))
    tail.set("type", "triangle")
    tail.set("w", "med")
    tail.set("len", "med")
    return c


def picture(slide, path, x, y, w=None, h=None):
    return slide.shapes.add_picture(path, x, y, w, h)


def caption(slide, x, y, w, text, h=Inches(0.5)):
    return textbox(slide, x, y, w, h, text, size=12, color=GRAY)


def table(slide, x, y, w, rows, col_w, size=14, row_h=Inches(0.36), header=True, first_col_bold=False):
    nr, nc = len(rows), len(rows[0])
    gt = slide.shapes.add_table(nr, nc, x, y, w, Emu(row_h * nr)).table
    for j, cw in enumerate(col_w):
        gt.columns[j].width = Emu(int(cw))
    for i, row in enumerate(rows):
        gt.rows[i].height = Emu(row_h)
        for j, val in enumerate(row):
            cell = gt.cell(i, j)
            cell.margin_left = cell.margin_right = Inches(0.06)
            cell.margin_top = cell.margin_bottom = Inches(0.02)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = cell.text_frame
            tf.paragraphs[0].text = ""
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if j == 0 else PP_ALIGN.CENTER
            is_head = header and i == 0
            add_runs(p, val, size, color=WHITE if is_head else BLACK, bold=is_head or (first_col_bold and j == 0))
            cell.fill.solid()
            cell.fill.fore_color.rgb = NAVY if is_head else (LIGHT if i % 2 == 0 else WHITE)
    # 表のスタイル（縞・太字見出し）を外して上の指定だけにする
    tblPr = gt._tbl.tblPr
    tblPr.set("firstRow", "0")
    tblPr.set("bandRow", "0")
    return gt


def set_theme_fonts(prs, latin="Arial", ea="Yu Gothic"):
    # テーマの見出し・本文の書体を変える（PowerPoint の［デザイン］→［バリエーション］→［フォント］で一括変更できる）
    master = prs.slide_masters[0]
    for rel in master.part.rels.values():
        if "theme" in rel.reltype:
            theme = rel.target_part
            root = etree.fromstring(theme.blob)
            ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
            for tag in ("a:majorFont", "a:minorFont"):
                f = root.find(f".//{tag}", ns)
                f.find("a:latin", ns).set("typeface", latin)
                f.find("a:ea", ns).set("typeface", ea)
            theme._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


# ---------- 各スライド ----------
def s_title(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    box(s, 0, Inches(2.0), W, Inches(2.6), fill=NAVY)
    textbox(s, Inches(0.8), Inches(2.25), Inches(11.7), Inches(1.0), "水平対流における海底地形の影響",
            size=40, color=WHITE, bold=True)
    textbox(s, Inches(0.8), Inches(3.25), Inches(11.7), Inches(0.6), "海嶺の高さと深層循環の 2 次元数値実験",
            size=26, color=WHITE)
    textbox(s, Inches(0.8), Inches(3.9), Inches(11.7), Inches(0.5), "Oceananigans.jl による計算", size=18,
            color=RGBColor(0xC9, 0xD1, 0xDC))
    textbox(s, Inches(0.8), Inches(5.1), Inches(11.7), Inches(1.2),
            ["熱流体力学演習 2026　最終発表", "2026 年 12 月 18 日　　（氏名）"], size=20, color=BLACK)
    s.notes_slide.notes_text_frame.text = (
        "【0:15】\n"
        "海面だけを温めたり冷やしたりしてできる循環（水平対流）に，海底の山を置くと深層の流れがどう変わるかを，"
        "Oceananigans.jl で数値計算した，と一言で言う．")


def s_background(prs):
    s = base_slide(prs, "背景：海洋深層循環と海底地形", 2, "背景", notes=(
        "【0:40】\n"
        "・海の深層循環は，高緯度で冷えた重い水が沈み，深層を広がり，低緯度でゆっくり湧き上がる循環．\n"
        "・駆動の一つは海面の温度（浮力）の水平差．加熱も冷却も海面で起こる．これを最も単純にしたのが水平対流．\n"
        "・現実の海底には大西洋中央海嶺のような山脈がある．底を流れる重い水が山で止められるかは，平らな底の古典的な問題設定では扱えない．\n"
        "・本研究は，公式例（平らな底）を再現・検証したうえで，山を 1 つだけ足した．\n"
        "出典：Hughes & Griffiths (2008) の総説，Rossby (1965)．"))
    textbox(s, Inches(0.6), Inches(1.35), Inches(12.1), Inches(3.4), [
        "海洋深層循環：高緯度で冷却された重い海水が沈み込み，深層を広がり，低緯度で湧昇する循環",
        "駆動要因の一つは海面での浮力（温度）の水平差 → 最も単純化したモデルが**水平対流**",
        "実際の海底には海嶺・海山（例：大西洋中央海嶺）が存在し，深層の流れを妨げうる",
        "水平対流の古典的研究（Rossby 1965 など）の多くは平坦な底を仮定",
    ], size=20, bullet=True, spacing=1.2, space_after=10)
    # 本研究の位置づけ（流れ図）
    textbox(s, Inches(0.6), Inches(4.75), Inches(6), Inches(0.4), "本研究の位置づけ", size=16, color=NAVY, bold=True)
    labels = [("公式例の再現", "Ra = 10^{8}，平坦な底"), ("計算の検証", "発散・収支・純拡散"),
              ("Ra 依存性", "Ra = 10^{6}–10^{9}"), ("海嶺の追加", "高さ h/H = 0–0.75")]
    bw, gap, y = Inches(2.65), Inches(0.42), Inches(5.25)
    for i, (a, b) in enumerate(labels):
        x = Inches(0.6) + i * (bw + gap)
        bx = box(s, x, y, bw, Inches(1.2), fill=NAVY if i == 3 else LIGHT, line=NAVY)
        tf = bx.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        add_runs(p, a, 18, color=WHITE if i == 3 else NAVY, bold=True)
        p2 = tf.add_paragraph()
        p2.alignment = PP_ALIGN.CENTER
        add_runs(p2, b, 14, color=WHITE if i == 3 else BLACK)
        if i < 3:
            arrow(s, x + bw + Inches(0.05), y + Inches(0.6), x + bw + gap - Inches(0.05), y + Inches(0.6))


def s_purpose(prs):
    s = base_slide(prs, "研究目的", 3, "背景", notes=(
        "【0:30】\n"
        "・問い 1 は教科書的なスケーリング則の確認で，計算が正しく動いていることの確認も兼ねる．\n"
        "・問い 2 が本題．山の位置と幅は固定し，高さだけを変える（変える条件は 1 つ）．\n"
        "・仮説は計算前に README に書いたもの．結果のところで当たり外れを言う．"))
    items = [
        ("問い 1：Rayleigh 数依存性", ["浮力輸送（Nusselt 数）は Nu ∝ Ra^{1/5} に従うか", "計算の妥当性の確認を兼ねる"]),
        ("問い 2：海嶺の影響（本題）", ["海嶺の高さ h だけを変えたとき，深層循環の強さ・山越え流量・浮力輸送はどう変わるか"]),
        ("計算前の仮説", ["低い海嶺では循環はほぼ不変．ある高さを超えると深層が分断され，循環強度が急減",
                         "浮力輸送（Nu）は循環強度ほど変わらない"]),
    ]
    y = Inches(1.4)
    for head, lines in items:
        hgt = Inches(0.55 + 0.45 * len(lines))
        box(s, Inches(0.6), y, Inches(0.12), hgt, fill=NAVY)
        textbox(s, Inches(0.9), y, Inches(11.5), Inches(0.5), head, size=21, color=NAVY, bold=True)
        textbox(s, Inches(0.9), y + Inches(0.5), Inches(11.5), hgt - Inches(0.5), lines, size=19, bullet=True)
        y += hgt + Inches(0.35)


def s_mechanism(prs):
    s = base_slide(prs, "水平対流の機構", 4, "原理 (1/4)", notes=(
        "【0:50】\n"
        "図の見方：上の帯が海面の浮力（温度）．中央が最も冷たく重い，両端が暖かく軽い．\n"
        "・中央で冷やされた重い水が細い柱になって沈み込み，底に沿って左右に広がり，両端の下でゆっくり上がって，海面の近くを中央へ戻る．左右に 2 つの循環セルができる．\n"
        "・温度が大きく変わるのは海面直下の薄い熱境界層だけで，内部はほぼ一様な冷たい水で満たされ，安定に成層する．\n"
        "・Rayleigh–Bénard 対流（下から加熱，上から冷却）との違い：加熱と冷却が同じ高さ（海面）で起こるので，全体として不安定な成層にならない．"
        "Sandström の定理：加熱が冷却より高い位置にあると強い循環は維持されず，流れは拡散に支えられた弱いものになる．\n"
        "想定質問：なぜ中央で沈む？ → 境界条件 b = −b★cos(2πx/Lx) が x = 0 で最小（最も重い）だから．"))
    # 模式図（編集できる図形で描く）
    x0, y0, w, h = Inches(0.7), Inches(1.75), Inches(6.6), Inches(3.6)
    dom = box(s, x0, y0, w, h, fill=RGBColor(0xDD, 0xE6, 0xF2), line=BLACK)
    # 上面の浮力：両端が加熱（赤），中央が冷却（青）．グラデーション
    strip = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, x0, y0 - Inches(0.16), w, Inches(0.16))
    strip.line.fill.background()
    strip.fill.gradient()
    strip.fill.gradient_angle = 0
    stops = strip.fill.gradient_stops
    stops[0].color.rgb = ACCENT
    stops[0].position = 0.0
    stops[1].color.rgb = ACCENT
    stops[1].position = 1.0
    gs = stops._gsLst
    mid = etree.SubElement(gs, qn("a:gs"))
    mid.set("pos", "50000")
    c = etree.SubElement(mid, qn("a:srgbClr"))
    c.set("val", "2E5FB4")
    # 並べ替え（pos 順）
    items = sorted(gs.findall(qn("a:gs")), key=lambda e: int(e.get("pos")))
    for e in items:
        gs.remove(e)
        gs.append(e)
    textbox(s, x0 - Inches(0.1), y0 - Inches(0.62), Inches(1.6), Inches(0.4), "加熱（軽い）", size=14, color=ACCENT)
    textbox(s, x0 + w / 2 - Inches(0.8), y0 - Inches(0.62), Inches(1.6), Inches(0.4), "冷却（重い）", size=14,
            color=BLUE, align=PP_ALIGN.CENTER)
    textbox(s, x0 + w - Inches(1.5), y0 - Inches(0.62), Inches(1.6), Inches(0.4), "加熱（軽い）", size=14,
            color=ACCENT, align=PP_ALIGN.RIGHT)
    # 熱境界層（薄い帯）
    bl = box(s, x0, y0, w, Inches(0.28), fill=RGBColor(0xF6, 0xD5, 0xCF))
    # 沈み込み柱
    cx = x0 + w / 2
    plume = box(s, cx - Inches(0.12), y0 + Inches(0.28), Inches(0.24), h - Inches(0.6), fill=BLUE)
    # 循環の矢印（左右 2 セル）
    for sgn in (-1, 1):
        xa = cx + sgn * Inches(0.35)
        xb = cx + sgn * (w / 2 - Inches(0.35))
        arrow(s, xa, y0 + h - Inches(0.22), xb, y0 + h - Inches(0.22), color=BLUE)        # 底を広がる
        arrow(s, xb, y0 + h - Inches(0.45), xb, y0 + Inches(0.6), color=GRAY)             # 端で上昇
        arrow(s, xb - sgn * Inches(0.1), y0 + Inches(0.45), xa + sgn * Inches(0.1), y0 + Inches(0.45), color=ACCENT)  # 表層を戻る
    textbox(s, x0 + Inches(3.45), y0 + Inches(1.2), Inches(1.6), Inches(0.6), "沈み込み", size=14, color=BLUE)
    textbox(s, x0 + Inches(0.5), y0 + Inches(1.55), Inches(2.6), Inches(0.9), ["安定に成層した", "内部（ほぼ一様）"],
            size=14, color=BLACK, align=PP_ALIGN.CENTER)
    textbox(s, x0 + Inches(4.0), y0 + Inches(1.55), Inches(2.6), Inches(0.9), ["深層の戻り流れ", "（底に沿う）"],
            size=14, color=BLACK, align=PP_ALIGN.CENTER)
    textbox(s, x0 + Inches(0.1), y0 - Inches(0.03), Inches(2.0), Inches(0.3), "熱境界層（厚さ 𝛿）", size=11, color=ACCENT)
    textbox(s, x0, y0 + h + Inches(0.05), w, Inches(0.4), "x = −Lx/2　　　　　　　　x = 0　　　　　　　　x = Lx/2",
            size=12, color=GRAY, align=PP_ALIGN.CENTER)
    caption(s, x0, y0 + h + Inches(0.45), w, "図 1　水平対流の模式図（上面の浮力 b_{s} = −b★cos(2πx/L_{x})，深さ H，L_{x} = 2H）")
    textbox(s, Inches(8.0), Inches(1.45), Inches(4.9), Inches(5.3), [
        "上面だけで加熱・冷却（同じ高さ）",
        "冷却域で重い水が沈み込み，底に沿って広がり，加熱域の下で上昇",
        "温度変化は上面直下の薄い**熱境界層**に集中，内部は安定成層",
        "Rayleigh–Bénard 対流（下面加熱）と異なり，不安定な成層にならない",
        "→ 循環は弱く，浮力輸送の Ra 依存性も弱い（原理 4）",
    ], size=18, bullet=True, spacing=1.15, space_after=10)


def s_equations(prs):
    s = base_slide(prs, "支配方程式と無次元数", 5, "原理 (2/4)", notes=(
        "【0:50】\n"
        "・Boussinesq 近似：密度の変化は小さいので，重力にかかる項（浮力 b）でだけ考え，慣性や連続の式では密度を一定とみなす．\n"
        "・浮力 b は「周りより軽い度合い」．温度と思ってよい（温度に比例）．\n"
        "・式は 3 つ：運動量（加速度 = 圧力 + 浮力 + 粘性），非圧縮，浮力の移流拡散．\n"
        "・無次元化すると，結果は Ra と Pr（と縦横比）だけで決まる．Ra は『浮力で流れを起こす力』÷『粘性と拡散で止める力』．\n"
        "・Ra を変えるときは Pr = 1 を固定して，ν と κ を同時に変える：ν = √(Pr b★Lx³/Ra)，κ = √(b★Lx³/(Pr Ra))．\n"
        "想定質問：なぜ free-slip？ → 公式例と同じ条件にして再現と比べるため．no-slip にすると底に摩擦の境界層が加わる．"))
    textbox(s, Inches(0.6), Inches(1.3), Inches(7), Inches(0.45), "Boussinesq 近似した 2 次元・非回転の方程式",
            size=18, color=NAVY, bold=True)
    eq = box(s, Inches(0.6), Inches(1.8), Inches(7.0), Inches(1.9), fill=LIGHT)
    textbox(s, Inches(0.8), Inches(1.9), Inches(6.7), Inches(1.75), [
        "∂𝐮/∂𝑡 + (𝐮·∇)𝐮 = −∇𝑝 + 𝑏𝐞_{𝑧} + 𝜈∇^{2}𝐮",
        "∇·𝐮 = 0",
        "∂𝑏/∂𝑡 + 𝐮·∇𝑏 = 𝜅∇^{2}𝑏",
    ], size=22, math=True, spacing=1.1, space_after=8)
    textbox(s, Inches(0.6), Inches(3.85), Inches(7.0), Inches(1.6), [
        "𝐮 = (𝑢, 𝑤)：速度，𝑝：動圧（密度で除したもの），𝑏：浮力（温度に比例）",
        "𝜈：動粘性係数，𝜅：浮力（熱）の拡散係数",
        "境界条件：上面 𝑏 = −𝑏★cos(2π𝑥/𝐿_{𝑥})，他の面は断熱．速度は不透過・free-slip",
    ], size=15, bullet=True, spacing=1.1)
    textbox(s, Inches(8.0), Inches(1.3), Inches(4.9), Inches(0.45), "無次元数", size=18, color=NAVY, bold=True)
    rows = [["記号", "定義", "意味"],
            ["Ra", "𝑏★𝐿_{𝑥}^{3}/(𝜈𝜅)", "浮力による駆動 ／ 粘性・拡散による抑制"],
            ["Pr", "𝜈/𝜅 = 1", "運動量と浮力の拡散の比"],
            ["𝐿_{𝑥}/𝐻", "2", "縦横比"]]
    table(s, Inches(8.0), Inches(1.8), Inches(4.9), rows, [Inches(0.8), Inches(1.6), Inches(2.5)], size=14,
          row_h=Inches(0.55))
    textbox(s, Inches(8.0), Inches(4.2), Inches(4.9), Inches(2.6), [
        "基準：長さ 𝐻，浮力 𝑏★，速度 𝑈★ = √(𝐿_{𝑥}𝑏★)",
        "解は Ra，Pr，縦横比で決まる",
        "Ra を変えるときは Pr = 1 に固定し 𝜈，𝜅 を同時に変更",
    ], size=16, bullet=True, spacing=1.15, space_after=8)


def s_nusselt(prs):
    s = base_slide(prs, "浮力分散の収支と Nusselt 数", 6, "原理 (3/4)", notes=(
        "【0:40】\n"
        "・浮力の式に b を掛けて全体で積分すると，『浮力のむら（b² の積分）』の収支になる．移流の項は閉じた箱では消える．\n"
        "・上面の境界条件がむらを作り（B），拡散がむらをならす（χ）．定常では B = χ．\n"
        "・Nu は χ を『流れがない（拡散だけ）定常状態』の値で割ったもの．流れがなければちょうど 1，流れが混ぜるほど大きい．\n"
        "・海嶺があると拡散だけの解が解析的に書けないので，同じ地形で流れを止めた計算を別に回して分母を作った．\n"
        "・上面は海嶺に触れないので，海嶺の比較には上面からの供給 B（Nu_B = B/B_diff）も使う．\n"
        "想定質問：Nu を 3 通り測ったのは？ → 公式例の式（セル中心の勾配），面の勾配（収支の χ），上面フラックス B．定常かつ格子が十分なら一致する．差が誤差の目安．"))
    eq = box(s, Inches(0.6), Inches(1.4), Inches(12.1), Inches(1.6), fill=LIGHT)
    textbox(s, Inches(0.8), Inches(1.5), Inches(11.7), Inches(0.7),
            "𝑑/𝑑𝑡 ∫ ½𝑏^{2} 𝑑𝐴  =  ∫_{上面} 𝜅𝑏 ∂𝑏/∂𝑧 𝑑𝑥  −  ∫ 𝜅|∇𝑏|^{2} 𝑑𝐴",
            size=24, math=True, align=PP_ALIGN.CENTER)
    textbox(s, Inches(0.8), Inches(2.25), Inches(11.7), Inches(0.6),
            "浮力分散の時間変化　　　　＝　　上面からの供給 𝐵　　　−　　拡散による散逸 𝜒",
            size=16, color=GRAY, align=PP_ALIGN.CENTER)
    textbox(s, Inches(0.6), Inches(3.3), Inches(6.3), Inches(3.5), [
        "移流項は閉じた領域で消える（流れは浮力を運ぶだけ）",
        "統計的定常では 𝐵 = 𝜒",
        "Nusselt 数：Nu = ⟨𝜒⟩ / 𝜒_{diff}",
        (1, "𝜒_{diff}：流れのない純拡散の定常状態での値"),
        (1, "流れがなければ Nu = 1．流れによる浮力輸送の倍率"),
    ], size=19, bullet=True, spacing=1.15, space_after=8)
    box(s, Inches(7.2), Inches(3.35), Inches(5.5), Inches(3.2), fill=WHITE, line=NAVY)
    textbox(s, Inches(7.4), Inches(3.45), Inches(5.1), Inches(0.45), "本研究での評価方法", size=17, color=NAVY, bold=True)
    textbox(s, Inches(7.4), Inches(3.95), Inches(5.1), Inches(2.5), [
        "𝜒 は Oceananigans の公式例と同じ演算子で計算",
        "海嶺あり：同じ地形で流れを止めた計算から 𝜒_{diff}，𝐵_{diff} を求める",
        "上面は海嶺に触れないため，海嶺の比較には上面供給 𝐵（Nu_{B} = 𝐵/𝐵_{diff}）も併用",
    ], size=16, bullet=True, spacing=1.1, space_after=8)


def s_scaling(prs):
    s = base_slide(prs, "熱境界層のスケーリング（Rossby 1965）", 7, "原理 (4/4)", notes=(
        "【0:50】\n"
        "・上面の熱境界層（厚さ δ，水平の長さ L）の中で 3 つのつり合いを考える．\n"
        "  (1) 浮力：横から運ばれてくる量（移流）と，縦に拡散する量がつり合う → U ~ κL/δ²．\n"
        "  (2) 運動量：境界層の中の浮力差が静水圧で水平の圧力差 b★δ を作り，それを粘性が止める → U ~ b★δ³/(νL)．\n"
        "  (3) 2 つの U を等しいとおくと δ⁵ ~ νκL²/b★，つまり δ/L ~ Ra^(−1/5)．\n"
        "・Nu は境界層の勾配 1/δ に比例するので Nu ~ Ra^(1/5)．Ra を 10 倍にすると Nu は 10^(1/5) ≈ 1.6 倍．\n"
        "・Rayleigh–Bénard 対流では境界層の厚さがその場の不安定で決まり Nu ~ Ra^(1/3)．水平対流は境界層が水平の長さ L に縛られるので増え方が遅い．\n"
        "想定質問：高 Ra ではどうなる？ → Rocha et al. (2020) などは，さらに高い Ra で 1/5 からずれる領域を議論している（本計算の範囲外）．"))
    rows = [["つり合い", "スケール", "帰結"],
            ["連続の式", "𝑊/𝛿 ∼ 𝑈/𝐿", "境界層内の鉛直流"],
            ["浮力：移流 ∼ 鉛直拡散", "𝑈𝑏★/𝐿 ∼ 𝜅𝑏★/𝛿^{2}", "𝑈 ∼ 𝜅𝐿/𝛿^{2}"],
            ["運動量：水平圧力勾配 ∼ 粘性（静水圧 𝑝 ∼ 𝑏★𝛿）", "𝑏★𝛿/𝐿 ∼ 𝜈𝑈/𝛿^{2}", "𝑈 ∼ 𝑏★𝛿^{3}/(𝜈𝐿)"]]
    table(s, Inches(0.6), Inches(1.4), Inches(12.1), rows, [Inches(5.3), Inches(3.6), Inches(3.2)], size=16,
          row_h=Inches(0.5))
    box(s, Inches(0.6), Inches(3.65), Inches(12.1), Inches(1.25), fill=LIGHT)
    textbox(s, Inches(0.8), Inches(3.75), Inches(11.7), Inches(1.1), [
        "𝛿/𝐿 ∼ (𝜈𝜅/𝑏★𝐿^{3})^{1/5} = Ra^{−1/5}　　⇒　　Nu ∼ 𝐿/𝛿 ∼ Ra^{1/5}",
    ], size=26, math=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    textbox(s, Inches(0.6), Inches(5.1), Inches(12.1), Inches(1.8), [
        "Ra を 10 倍 → 境界層は 10^{−1/5} ≈ 0.63 倍に薄く，Nu は約 1.6 倍",
        "Rayleigh–Bénard 対流は Nu ∼ Ra^{1/3}：境界層の厚さが局所的な不安定で決まる",
        "水平対流は境界層の厚さが水平スケール 𝐿 に支配されるため，増え方が遅い",
    ], size=18, bullet=True, spacing=1.15, space_after=6)


def s_method(prs):
    s = base_slide(prs, "数値計算法", 8, "方法", notes=(
        "【0:35】\n"
        "・自分で書いたコードは最小限にし，公式例と公式の演算子をできるだけ使った（出典はリポジトリの upstream/ と各ファイル冒頭）．\n"
        "・海嶺は『格子のセルを流体か固体かで塗り分ける』方式（GridFittedBottom）．公式例の Internal tide by a seamount と同じ書き方．\n"
        "・地形があると FFT の圧力ソルバは不正確と Oceananigans が警告するので，警告が示す公式の共役勾配ソルバを使った．山なしで FFT と同じ Nu（8.1090）を確認．\n"
        "・GPU は使わず Mac の CPU だけで計算した．"))
    textbox(s, Inches(0.6), Inches(1.4), Inches(7.2), Inches(5.3), [
        "Oceananigans.jl v0.110.15（Julia 1.10），公式例 horizontal_convection.jl を基に作成",
        "NonhydrostaticModel ＋ BuoyancyTracer",
        "有限体積法，移流は 5 次 WENO，時間積分は 3 段 Runge–Kutta",
        "時間刻みは CFL 数 0.7 で自動調整",
        "海嶺：ImmersedBoundaryGrid ＋ GridFittedBottom（公式例 internal_tide.jl と同じ方式）",
        "圧力：共役勾配法（FFT を前処理に使用）",
        "計算機：MacBook Air（Apple M2，8 コア，8 GB）の CPU",
    ], size=18, bullet=True, spacing=1.15, space_after=9)
    # 海嶺の形（模式）
    x0, y0, w, h = Inches(8.2), Inches(1.7), Inches(4.5), Inches(2.25)
    box(s, x0, y0, w, h, fill=RGBColor(0xDD, 0xE6, 0xF2), line=BLACK)
    hill = s.shapes.add_shape(MSO_SHAPE.ISOSCELES_TRIANGLE, int(x0 + w * 0.62), int(y0 + h * 0.45), int(w * 0.26), int(h * 0.55))
    hill.fill.solid()
    hill.fill.fore_color.rgb = RGBColor(0x77, 0x77, 0x77)
    hill.line.fill.background()
    arrow(s, x0 + w * 0.5, y0 + Inches(0.15), x0 + w * 0.5, y0 + h - Inches(0.35), color=BLUE, width=3)
    textbox(s, x0 + w * 0.5 - Inches(1.1), y0 + Inches(0.15), Inches(1.0), Inches(0.4), "沈み込み", size=12, color=BLUE)
    textbox(s, x0 + w * 0.75 - Inches(0.8), y0 + h * 0.2, Inches(1.6), Inches(0.4), "高さ ℎ", size=13, align=PP_ALIGN.CENTER)
    textbox(s, x0 + w * 0.5 - Inches(0.6), y0 + h + Inches(0.05), Inches(1.2), Inches(0.4), "𝑥 = 0", size=12,
            color=GRAY, align=PP_ALIGN.CENTER)
    textbox(s, x0 + w * 0.75 - Inches(0.7), y0 + h + Inches(0.05), Inches(1.4), Inches(0.4), "𝑥_{0} = 𝐿_{𝑥}/4",
            size=12, color=GRAY, align=PP_ALIGN.CENTER)
    textbox(s, x0, y0 + h + Inches(0.45), w, Inches(0.5),
            "𝑧_{𝑏}(𝑥) = −𝐻 + ℎ exp[−(𝑥 − 𝑥_{0})^{2}/2𝜎^{2}]", size=16, math=True, align=PP_ALIGN.CENTER)
    caption(s, x0, y0 + h + Inches(1.0), w, "図 2　海嶺の配置（ガウス型，幅 𝜎 = 0.1𝐻）．模式図で縮尺は正確でない")


def s_conditions(prs):
    s = base_slide(prs, "計算条件", 9, "方法", notes=(
        "【0:45】\n"
        "・Ra スイープは 4 本（Ra = 1e9 は格子を 2 倍にした確認も 1 本）．海嶺は Ra = 1e8 で高さ 4 通り．\n"
        "・時間は t* = t√(b★/Lx) で無次元化．海嶺は拡散時間 H²/κ ≈ 3500 の 0.7 倍の t* = 2500 まで回し，最後の 500 で平均した．Nu はこの窓で定常（変化 0.3 % 以下），Ψ はまだ 2〜5 % ゆっくり減少中．\n"
        "・海嶺の位置：中央は沈み込みの真下なので，置いても左右対称のまま『塞ぐ』効果が測れない．そこで沈み込みと右の壁の中間 x0 = Lx/4 に置いた（計算前に対称性から決めた）．\n"
        "・Ra = 1e6 は拡散の CFL を 0.2 に制限（制限なしでは t ≈ 15 で発散）．\n"
        "出典：02_ra_sweep/README.md，03_ridge/README.md，各 results/*_run.toml．"))
    rows = [["項目", "Ra スイープ", "海嶺"],
            ["Ra", "10^{6}，10^{7}，10^{8}，10^{9}", "10^{8}"],
            ["格子 (𝑁_{𝑥} × 𝑁_{𝑧})", "128 × 64（Ra = 10^{9} は 256 × 128 も）", "128 × 64"],
            ["海嶺の高さ ℎ/𝐻", "0", "0，0.25，0.5，0.75"],
            ["海嶺の位置・幅", "―", "𝑥_{0} = 𝐿_{𝑥}/4，𝜎 = 0.1𝐻（固定）"],
            ["終了時刻 𝑡*", "100", "2500"],
            ["平均区間 𝑡*", "[50, 100]", "[2000, 2500]"],
            ["実行時間（1 本）", "2〜3.5 分（256 × 128：8.4 分）", "9〜17 分（約 7 万ステップ）"]]
    table(s, Inches(0.6), Inches(1.4), Inches(12.1), rows, [Inches(3.0), Inches(5.0), Inches(4.1)], size=16,
          row_h=Inches(0.47), first_col_bold=True)
    textbox(s, Inches(0.6), Inches(5.35), Inches(12.1), Inches(1.6), [
        "共通：Pr = 1，𝐿_{𝑥} = 2𝐻，初期は静止・𝑏 = 0．時間は 𝑡* = 𝑡√(𝑏★/𝐿_{𝑥}) で無次元化",
        "海嶺は沈み込み（𝑥 = 0）と壁の中間に配置：右セルの深層の戻り流れだけが海嶺を越え，左セルは比較対象",
        "海嶺の計算は Apple M5（16 GB）で実施．Julia 1.10.14，Oceananigans 0.110.15",
    ], size=16, bullet=True, spacing=1.1, space_after=6)


def s_result_ra(prs):
    s = base_slide(prs, "Nusselt 数の Rayleigh 数依存性", 10, "結果 (1/3)", notes=(
        "【0:45】\n"
        "図の見方：両対数．青丸が Nu（公式例の式，128×64），黒線がその最小二乗直線，灰色の破線が傾き 1/5．赤の菱形が Ra = 1e9 を 256×128 で計算した値．\n"
        "・Nu は Ra とともに増え，傾きは 1/5 前後．\n"
        "・ただし傾きはどの点を使うかで 0.16〜0.23 と変わる：128×64 の 4 点で 0.178，Ra = 1e9 を 256×128 の値に替えると 0.225，Ra ≤ 1e8 の 3 点だけだと 0.158．\n"
        "・Ra = 1e9 は格子を 2 倍にすると Nu が 12.0 → 17.2 と 4 割増える．128×64 では境界層を解像できていない．\n"
        "・t* = 100 は拡散時間の数 % で，完全な定常ではない（暫定値）．\n"
        "言い方：『1/5 と一致した』とは言わず，『1/5 前後．ただし解像度に敏感』と言う．\n"
        "出典：02_ra_sweep/results/ra_sweep/summary.csv，fit.toml（傾きは summary.csv の Nu から再計算して確認）．"))
    picture(s, fig("02_ra_sweep/results/ra_sweep/Nu_Ra.png"), Inches(0.5), Inches(1.3), h=Inches(5.0))
    caption(s, Inches(0.5), Inches(6.35), Inches(6.3),
            "図 3　時間平均 Nu と Ra（平均区間 𝑡* = [50, 100]，両対数）")
    rows = [["Ra", "Nu（128 × 64）", "Nu（256 × 128）"],
            ["10^{6}", "3.42", "―"], ["10^{7}", "5.08", "―"], ["10^{8}", "7.09", "―"], ["10^{9}", "12.0", "17.2"]]
    table(s, Inches(7.0), Inches(1.4), Inches(5.8), rows, [Inches(1.4), Inches(2.2), Inches(2.2)], size=15,
          row_h=Inches(0.4))
    rows2 = [["フィットに使った点", "傾き"],
             ["128 × 64 の 4 点", "0.178"],
             ["Ra = 10^{9} を 256 × 128 に置換", "0.225"],
             ["Ra ≤ 10^{8} の 3 点", "0.158"],
             ["理論（Rossby 1965）", "0.2"]]
    table(s, Inches(7.0), Inches(3.65), Inches(5.8), rows2, [Inches(4.2), Inches(1.6)], size=15, row_h=Inches(0.4))
    textbox(s, Inches(7.0), Inches(5.8), Inches(5.8), Inches(1.2), [
        "傾きは 1/5 前後．ただし用いる点と解像度に敏感",
        "Ra = 10^{9} は 128 × 64 では解像度不足（暫定値，非定常）",
    ], size=16, bullet=True, spacing=1.1, space_after=4)


def s_result_fields(prs):
    s = base_slide(prs, "海嶺の高さと時間平均した流れ場", 11, "結果 (2/3)", notes=(
        "【0:50】\n"
        "図の見方：上から h/H = 0，0.25，0.5，0.75．色は浮力（暗いほど重い），白線は流線（実線は時計回り，破線は反時計回り，線が混むほど速い）．灰色が海嶺．\n"
        "・h = 0：中央の沈み込みを挟んで左右対称な 2 つのセル．\n"
        "・海嶺があると，右のセルは沈み込みと海嶺の間に閉じ込められ，流線がほとんど海嶺を越えない．海嶺の右側（下流側）はほとんど流れない．\n"
        "・予想と違った点：海嶺のない左のセルも変わり，沈み込みの下をくぐって海嶺のふもとまで広がる．左セルは『影響を受けない対照』ではない．\n"
        "想定質問：t* = 2500 で定常？ → 浮力輸送は定常（窓内の変化 0.3 % 以下）．循環強度は窓内でまだ 2〜5 % 減っているが，4 条件がほぼ同じ割合で減るので h = 0 との比はほとんど変わらない．\n"
        "（立ち上がりの動画は付録 A1）"))
    picture(s, fig("03_ridge/results/ridge_fields.png"), Inches(0.5), Inches(1.2), h=Inches(5.75))
    textbox(s, Inches(6.3), Inches(1.4), Inches(6.5), Inches(4.0), [
        "ℎ = 0：沈み込みを挟む左右対称な 2 セル",
        "ℎ > 0：右セルは沈み込みと海嶺の間に閉じ込められる",
        "海嶺の下流側（𝑥 > 0.7𝐻）はほとんど流れない",
        "海嶺のない左セルも変化し，海嶺のふもとまで拡大",
    ], size=18, bullet=True, spacing=1.15, space_after=10)
    caption(s, Inches(6.3), Inches(5.3), Inches(6.5),
            "図 4　時間平均した浮力 𝑏/𝑏★（色）と流れ関数 𝜓/(𝐿_{𝑥}𝑈★)（白線．実線：時計回り，破線：反時計回り）．"
            "上から ℎ/𝐻 = 0，0.25，0.5，0.75．Ra = 10^{8}，128 × 64，平均区間 𝑡* = [2000, 2500]（暫定）",
            h=Inches(1.4))


def s_result_metrics(prs):
    s = base_slide(prs, "海嶺の高さに対する循環強度と浮力輸送", 12, "結果 (3/3)", notes=(
        "【0:50】\n"
        "表の見方：すべて h = 0 の値で割った比．\n"
        "・山越え流量 Q（海嶺の頂上の真上の列での流れ関数の最大）は h/H = 0.25 で既に約 1/4 になり，それより高くしてもほとんど変わらない．\n"
        "・右セルの循環強度 Ψ は 0.73 → 0.60 → 0.61．左セル（海嶺なし）も 0.87〜0.92 に弱まる．\n"
        "・上面から入る浮力の量 B は 2 % しか変わらない．Nu_B が 8.84 → 9.98 と増えて見えるのは，分母（同じ地形の拡散だけの値）が海嶺で小さくなるため（h/H = 0.75 で 0.91 倍）．\n"
        "・海嶺の両側の深層の浮力差は高さとともに増えるが，最大でも b★ の 1 %．\n"
        "仮説との比較：『Nu は Ψ ほど変わらない』は支持．『ある高さで急に塞がる』は，急変が h/H < 0.25 にあるらしく今の 4 条件では見えていない．\n"
        "出典：03_ridge/README.md，03_ridge/results/ridge_summary.toml（Apple M5 での暫定計算）．"))
    rows = [["ℎ/𝐻", "山越え流量 𝑄", "Ψ（右）", "Ψ（左）", "上面供給 𝐵", "Nu_{B}"],
            ["0", "1", "1", "1", "1", "8.84"],
            ["0.25", "0.25", "0.73", "0.92", "1.02", "9.04"],
            ["0.50", "0.23", "0.60", "0.88", "1.02", "9.24"],
            ["0.75", "0.23", "0.61", "0.87", "1.02", "9.98"]]
    table(s, Inches(0.6), Inches(1.4), Inches(6.6), rows,
          [Inches(0.8), Inches(1.35), Inches(1.15), Inches(1.15), Inches(1.15), Inches(1.0)], size=14,
          row_h=Inches(0.42))
    caption(s, Inches(0.6), Inches(3.55), Inches(6.6),
            "表　ℎ = 0 の値で割った比（Nu_{B} は値）．Ra = 10^{8}，平均区間 𝑡* = [2000, 2500]，暫定値")
    textbox(s, Inches(0.6), Inches(4.1), Inches(6.6), Inches(2.9), [
        "山越え流量は ℎ/𝐻 = 0.25 で約 1/4，それ以上ではほぼ一定",
        "右セルの循環強度は 0.6〜0.7 倍",
        "上面からの浮力供給は 2 % しか変化しない",
        (1, "Nu_{B} の増加は主に分母（同じ地形の純拡散解）の減少による"),
        "深層の浮力差（下流 − 上流）は最大 0.01𝑏★",
    ], size=17, bullet=True, spacing=1.1, space_after=6)
    picture(s, fig("03_ridge/results/ridge_metrics.png"), Inches(7.45), Inches(1.35), w=Inches(5.4))
    caption(s, Inches(7.45), Inches(5.3), Inches(5.4),
            "図 5　海嶺の高さ ℎ/𝐻 に対する Nu（左上），循環強度 Ψ（右上），山越え流量 𝑄（左下），深層の浮力差（右下）．"
            "青：海嶺側（右），橙：海嶺なし側（左）", h=Inches(1.2))


def s_summary(prs):
    s = base_slide(prs, "まとめと今後の課題", 13, "まとめ", notes=(
        "【0:40】\n"
        "・数字は 3 つに絞って言う：傾き 1/5 前後，山越え流量 1/4，浮力供給 2 %．\n"
        "・解釈（推論，未検証）：沈み込んだ重い水は底に沿う薄い流れなので，その厚さより高い山で止まる．浮力輸送は上面の境界層で決まり，深層の流れの形にはあまりよらない．\n"
        "・限界：2 次元なので水は山を回り込めず，塞ぐ効果を強めに見ている可能性．回転もない．\n"
        "・最後に『ご清聴ありがとうございました』．"))
    textbox(s, Inches(0.6), Inches(1.3), Inches(6.0), Inches(0.45), "まとめ", size=20, color=NAVY, bold=True)
    textbox(s, Inches(0.6), Inches(1.8), Inches(6.1), Inches(4.9), [
        "公式例を CPU で再現・検証し，Nu の Ra 依存性は傾き 1/5 前後（解像度に敏感）",
        "海嶺は ℎ/𝐻 = 0.25 で山越え流量を約 1/4 に減らし，それ以上高くしても変化は小さい",
        "循環は弱まる一方，上面からの浮力供給は 2 % しか変わらない",
        "仮説との比較：Nu が Ψ ほど変わらない点は支持．急変する高さは ℎ/𝐻 < 0.25 にある可能性",
    ], size=18, bullet=True, spacing=1.15, space_after=10)
    box(s, Inches(7.0), Inches(1.3), Inches(5.8), Inches(5.4), fill=LIGHT)
    textbox(s, Inches(7.2), Inches(1.4), Inches(5.4), Inches(0.45), "今後の課題", size=20, color=NAVY, bold=True)
    textbox(s, Inches(7.2), Inches(1.9), Inches(5.4), Inches(4.7), [
        "低い海嶺（ℎ/𝐻 = 0.05〜0.2）の追加計算",
        "解像度（256 × 128）と定常性（𝑡* = 6000 程度）の確認",
        "Ra スイープを定常値で再評価",
        "3 次元化・回転（コリオリ力）・加熱分布の変更",
    ], size=18, bullet=True, spacing=1.15, space_after=10)


def s_refs(prs):
    s = base_slide(prs, "参考文献", None, None, notes="（読み上げない．質問時に出典を示す）")
    textbox(s, Inches(0.6), Inches(1.4), Inches(12.1), Inches(5.4), [
        "Rossby, H. T. (1965). On thermal convection driven by non-uniform heating from below: an experimental study. Deep-Sea Research 12, 9–16.",
        "Hughes, G. O. & Griffiths, R. W. (2008). Horizontal convection. Annual Review of Fluid Mechanics 40, 185–208.",
        "Paparella, F. & Young, W. R. (2002). Horizontal convection is non-turbulent. Journal of Fluid Mechanics 466, 205–214.",
        "Rocha, C. B. et al. (2020). Journal of Fluid Mechanics. doi:10.1017/jfm.2020.269",
        "Ramadhan, A. et al. (2020). Oceananigans.jl: Fast and friendly geophysical fluid dynamics on GPUs. JOSS 5(53), 2018. doi:10.21105/joss.02018",
        "Oceananigans.jl 公式例 horizontal_convection.jl，internal_tide.jl（v0.110.15，MIT License）",
        "熱流体力学演習 2026 課題ページ：t2lab-it.github.io/thermofluid-exercise-2026",
    ], size=15, bullet=True, spacing=1.1, space_after=10)
    textbox(s, Inches(0.6), Inches(6.5), Inches(12.1), Inches(0.4),
            "計算コードと結果：github.com/ytakaokaoval25-cell/thermofluid-final-project-ytakaokaoval25-cell", size=13,
            color=GRAY)


def s_movie(prs, movie):
    s = base_slide(prs, "付録 A1　海嶺ありの流れの発達（動画）", "A1", "付録", notes=(
        "立ち上がり（t* = 0〜300）．中央で沈んだ重い水が底を広がり，海嶺のふもとで止められて折り返す．"
        "立ち上がりは渦が多いが，t* ≈ 1500 以降は渦が消えて滑らかな定常の循環になる．\n"
        "動画：scripts/movie_ridge.jl（128×64，保存間隔 Δt* = 2，151 コマ，15 fps）．"))
    poster = os.path.join(tempfile.gettempdir(), "ridge_poster.png")
    have_poster = False
    if movie and os.path.exists(movie):
        try:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "8", "-i", movie, "-frames:v", "1",
                            "-vf", "scale=1390:-1", poster], check=True)
            have_poster = True
        except Exception:
            pass
    x, y, w = Inches(1.67), Inches(1.25), Inches(10.0)
    hh = Emu(int(w * 1460 / 2780))
    if movie and os.path.exists(movie):
        s.shapes.add_movie(movie, x, y, w, hh, poster_frame_image=poster if have_poster else None,
                           mime_type="video/mp4")
    else:
        b = box(s, x, y, w, hh, fill=LIGHT, line=GRAY)
        tf = b.text_frame
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        add_runs(p, "動画 ridge_spinup.mp4 をここに挿入（［挿入］→［ビデオ］）", 18, color=GRAY)
    caption(s, x, y + hh + Inches(0.05), w,
            "図 A1　浮力 𝑏/𝑏★（色）と流線（白線），𝑡* = 0〜300．Ra = 10^{8}，ℎ/𝐻 = 0，0.25，0.5，0.75")


def s_validation(prs):
    s = base_slide(prs, "付録 A2　計算の検証", "A2", "付録", notes=(
        "出典：00_reproduce/results/*_checks.toml，01_validation/，03_ridge/README.md，03_ridge/results/ridge_summary.toml．"))
    rows = [["確認項目", "期待値", "結果"],
            ["公式例の再現（Ra = 10^{8}，𝑡* = 40）", "公式例と同じ場", "一致（Mac CPU で 1 分 51 秒）"],
            ["離散発散 max|∇·𝐮|（𝑈★/𝐿_{𝑥} で規格化）", "0", "5 × 10^{−6}"],
            ["流れを止めた計算の Nu", "1", "0.99998（128 × 64）"],
            ["浮力分散の収支の残差（数値散逸）", "小さい", "1.8 %（Ra = 10^{8}），7.3 %（Ra = 10^{9}）"],
            ["山なしで CG 経路と FFT 経路の Nu", "一致", "どちらも 8.1090"],
            ["山なしの左右セルの Ψ", "対称", "0.00730 と 0.00730"]]
    table(s, Inches(0.6), Inches(1.4), Inches(12.1), rows, [Inches(5.2), Inches(2.2), Inches(4.7)], size=16,
          row_h=Inches(0.55))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--movie", default=None, help="付録 A1 に埋め込む mp4")
    ap.add_argument("--out", default=os.path.join(ROOT, "slides", "final_presentation.pptx"))
    a = ap.parse_args()
    prs = Presentation()
    prs.slide_width, prs.slide_height = W, H
    set_theme_fonts(prs)
    s_title(prs)
    s_background(prs)
    s_purpose(prs)
    s_mechanism(prs)
    s_equations(prs)
    s_nusselt(prs)
    s_scaling(prs)
    s_method(prs)
    s_conditions(prs)
    s_result_ra(prs)
    s_result_fields(prs)
    s_result_metrics(prs)
    s_summary(prs)
    s_refs(prs)
    s_movie(prs, a.movie)
    s_validation(prs)
    prs.save(a.out)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
