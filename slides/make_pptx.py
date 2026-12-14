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
TOTAL_MAIN = 12  # 本編の枚数（ページ番号の分母）．--main-movie で 13
PAGE = [1]  # 表紙を 1 とする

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
        if isinstance(page, int):  # 本編の番号は作った順に振る（動画スライドを足してもずれない）
            PAGE[0] += 1
            page = PAGE[0]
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


def source(slide, text):
    """引用元（スライド下部に小さく）"""
    return textbox(slide, Inches(0.55), Inches(6.68), Inches(12.2), Inches(0.35), "出典：" + text, size=10, color=GRAY)


def keyline(slide, text, x=Inches(0.6), y=Inches(6.0), w=Inches(12.1), size=16):
    """本文側に置く要点の一行（見出しではない．小さめ・通常の太さ）"""
    return textbox(slide, x, y + Inches(0.1), w, Inches(0.5), "▸ " + text, size=size, color=BLACK,
                   anchor=MSO_ANCHOR.MIDDLE)


def crop(src, box_px, name):
    from PIL import Image
    out = os.path.join(tempfile.gettempdir(), name)
    Image.open(src).crop(box_px).save(out)
    return out


REPRO = "00_reproduce/results/horizontal_convection_fields_final.png"  # 1200 × 2200．公式例 horizontal_convection.jl の図を再現したもの


def s_background(prs):
    s = base_slide(prs, "海洋の深層循環", 2, "背景", notes=(
        "【0:30】\n"
        "図の見方：赤が表層の流れ，青が深層の流れ．北大西洋と南極の周りで冷えて重くなった海水が沈み（deep water formation），"
        "深層を通って世界の海に広がり，ゆっくり湧き上がって表層を戻る．\n"
        "・この循環を動かしているものの一つが，海面での温度（浮力）の水平方向の差．加熱も冷却も海面で起こる．\n"
        "・この『海面だけで温めたり冷やしたりしてできる循環』を最も単純にしたモデルが水平対流．\n"
        "出典：NASA Earth Observatory（Robert Simmon），Wikimedia Commons，パブリックドメイン．"))
    picture(s, fig("slides/figures/cited/nasa_thermohaline_circulation.png"), Inches(2.6), Inches(1.25), h=Inches(4.6))
    keyline(s, "高緯度で冷えた海水の沈み込みと深層の広がり．その最も単純なモデルが水平対流")
    source(s, "R. Simmon, NASA Earth Observatory「Thermohaline Circulation」（Wikimedia Commons: Thermohaline_Circulation_2.png，パブリックドメイン）")


def s_background2(prs):
    s = base_slide(prs, "海底地形と深層の流れ", 3, "背景", notes=(
        "【0:30】\n"
        "図の見方：茶色の地形は海水を取り除いた海底．大西洋の真ん中を南北に走る盛り上がりが大西洋中央海嶺．点線は深層循環の経路（NASA の可視化）．\n"
        "・深層の流れは海嶺や海山のある海底の上を流れる．\n"
        "・ところが水平対流の古典的な研究（Rossby 1965 など）や Oceananigans の公式例は，平らな底を仮定している．\n"
        "・そこで本研究では，公式例を再現・検証したうえで，海底に山（海嶺）を 1 つだけ足した．\n"
        "問い：(1) Nu ∝ Ra^(1/5) に従うか（計算の確認を兼ねる），(2) 海嶺の高さだけを変えたとき，深層循環・山越え流量・浮力輸送はどう変わるか．\n"
        "仮説（計算前）：低い海嶺では循環はほぼ不変，ある高さで急に弱まる．Nu は循環ほど変わらない．\n"
        "出典：NASA Goddard Space Flight Center Scientific Visualization Studio, ID 3881，パブリックドメイン．"))
    picture(s, fig("slides/figures/cited/nasa_svs3881_thermohaline_flatmap.jpg"), Inches(1.9), Inches(1.25),
            h=Inches(4.6))
    keyline(s, "本研究の問い：海嶺の高さに対する深層循環と浮力輸送の変化")
    source(s, "NASA Goddard Space Flight Center Scientific Visualization Studio「Thermohaline Circulation on a Flat Map」(ID 3881)，パブリックドメイン")


def s_mechanism(prs):
    img = crop(fig(REPRO), (0, 110, 1200, 1140), "repro_speed_b.png")
    s = base_slide(prs, "水平対流の機構", 4, "原理 (1/4)", notes=(
        "【0:50】\n"
        "図の見方：Oceananigans 公式例（horizontal_convection.jl，Ra = 10^8）の計算．上が流速，下が浮力（温度と思ってよい）．\n"
        "・上面の浮力は b = −b★cos(2πx/Lx)：中央（x = 0）が最も冷たく重い，両端が暖かく軽い．\n"
        "・中央で冷やされた重い水が細い柱になって沈み込み（上の図の縦の濃い線），底に沿って左右に広がり，両端で上がって表層を戻る．左右に 2 つの循環セル．\n"
        "・温度が大きく変わるのは上面直下の薄い熱境界層だけ（下の図の上端の黄色い薄い層）．内部はほぼ一様で安定に成層．\n"
        "・Rayleigh–Bénard 対流（下から加熱，上から冷却）と違い，加熱と冷却が同じ高さ（海面）にあるので全体として不安定にならない．"
        "Sandström の定理：強い循環は維持されず，拡散に支えられた弱い流れになる．\n"
        "出典：Oceananigans.jl v0.110.15 公式例（MIT License）の設定で本研究が再計算（00_reproduce）．"))
    picture(s, img, Inches(0.5), Inches(1.2), h=Inches(5.35))
    # 図に添える短い説明（3 項目）
    labels = [("沈み込み", "中央（冷却域）で重い水が沈む"), ("深層の流れ", "底に沿って左右に広がる"),
              ("熱境界層", "上面直下の薄い層に温度差が集中")]
    y = Inches(1.5)
    for head, body in labels:
        box(s, Inches(7.4), y, Inches(0.1), Inches(1.05), fill=NAVY)
        textbox(s, Inches(7.65), y, Inches(5.2), Inches(0.45), head, size=22, color=NAVY, bold=True)
        textbox(s, Inches(7.65), y + Inches(0.48), Inches(5.2), Inches(0.5), body, size=18)
        y += Inches(1.45)
    caption(s, Inches(7.4), Inches(5.9), Inches(5.4),
            "図　流速（上）と浮力 𝑏/𝑏★（下），𝑡* = 40．上面の浮力 𝑏 = −𝑏★cos(2π𝑥/𝐿_{𝑥})", h=Inches(0.6))
    source(s, "Oceananigans.jl 公式例 horizontal_convection.jl（v0.110.15，MIT License）の設定で再計算")


def s_equations(prs):
    s = base_slide(prs, "支配方程式と無次元数", 5, "原理 (2/4)", notes=(
        "【0:50】\n"
        "・Boussinesq 近似：密度の変化は小さいので，重力にかかる項（浮力 b）だけで考える．\n"
        "・式は 3 つ：運動量（加速度 = 圧力 + 浮力 + 粘性），非圧縮，浮力の移流拡散．\n"
        "・記号：u = (u, w) 速度，p 動圧（密度で割ったもの），b 浮力（温度に比例），ν 動粘性係数，κ 拡散係数．\n"
        "・境界条件：上面 b = −b★cos(2πx/Lx)，他の面は断熱．速度は不透過・free-slip（公式例と同じ）．\n"
        "・無次元化すると，解は Ra と Pr（と縦横比 Lx/H = 2）だけで決まる．Ra は『浮力で流れを起こす力』÷『粘性と拡散で止める力』．\n"
        "・Ra を変えるときは Pr = 1 を固定し，ν と κ を同時に変える：ν = √(Pr b★Lx³/Ra)，κ = √(b★Lx³/(Pr Ra))．\n"
        "出典：Oceananigans 公式例，Hughes & Griffiths (2008)．"))
    box(s, Inches(0.6), Inches(1.45), Inches(7.2), Inches(2.5), fill=LIGHT)
    textbox(s, Inches(0.9), Inches(1.6), Inches(6.8), Inches(2.3), [
        "∂𝐮/∂𝑡 + (𝐮·∇)𝐮 = −∇𝑝 + 𝑏𝐞_{𝑧} + 𝜈∇^{2}𝐮",
        "∇·𝐮 = 0",
        "∂𝑏/∂𝑡 + 𝐮·∇𝑏 = 𝜅∇^{2}𝑏",
    ], size=26, math=True, spacing=1.15, space_after=10, anchor=MSO_ANCHOR.MIDDLE)
    textbox(s, Inches(0.6), Inches(4.1), Inches(7.2), Inches(0.5), "2 次元・非回転・Boussinesq 近似．𝑏：浮力（温度に比例）",
            size=16, color=GRAY)
    box(s, Inches(8.3), Inches(1.45), Inches(4.4), Inches(2.5), fill=WHITE, line=NAVY)
    textbox(s, Inches(8.5), Inches(1.6), Inches(4.0), Inches(2.3), [
        "Ra = 𝑏★𝐿_{𝑥}^{3}/(𝜈𝜅)",
        "Pr = 𝜈/𝜅 = 1",
    ], size=26, math=True, spacing=1.3, space_after=14, anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.CENTER)
    textbox(s, Inches(8.3), Inches(4.1), Inches(4.4), Inches(0.9), "Ra：浮力による駆動 ／ 粘性と拡散による抑制",
            size=16, color=GRAY)
    keyline(s, "解を決める無次元数：Ra，Pr，縦横比 𝐿_{𝑥}/𝐻 = 2")
    source(s, "Oceananigans.jl 公式例 horizontal_convection.jl；Hughes & Griffiths (2008)")


def s_nusselt(prs):
    img = crop(fig(REPRO), (0, 1672, 1200, 2200), "repro_chi.png")
    s = base_slide(prs, "浮力の散逸と Nusselt 数", 6, "原理 (3/4)", notes=(
        "【0:40】\n"
        "・浮力の式に b を掛けて全体で積分すると『浮力のむら（b² の積分）』の収支になる：d/dt ∫½b² dA = B − χ．"
        "上面の境界条件がむらを作り（B），拡散がむらをならす（χ = ∫κ|∇b|² dA）．移流の項は閉じた箱では消える．定常では B = χ．\n"
        "・図の見方：散逸 κ|∇b|² は上面の熱境界層と沈み込みの柱に集中している．\n"
        "・Nu は χ を『流れがない（拡散だけ）定常状態』の値で割ったもの．流れがなければ 1，流れが混ぜるほど大きい．\n"
        "・海嶺があると拡散だけの解が解析的に書けないので，同じ地形で流れを止めた計算を別に回して分母を作った．"
        "上面は海嶺に触れないので，海嶺の比較には上面からの供給 B（Nu_B = B/B_diff）も使う．\n"
        "出典：公式例と同じ演算子で χ を計算（Oceananigans v0.110.15）．"))
    picture(s, img, Inches(0.5), Inches(1.25), w=Inches(6.6))
    caption(s, Inches(0.5), Inches(4.45), Inches(6.6), "図　浮力の散逸 𝜅|∇𝑏|^{2}（公式例の設定，Ra = 10^{8}，𝑡* = 40）")
    box(s, Inches(7.4), Inches(1.45), Inches(5.3), Inches(2.6), fill=LIGHT)
    textbox(s, Inches(7.5), Inches(1.55), Inches(5.1), Inches(2.4), [
        "Nu = ⟨𝜒⟩ / 𝜒_{diff}",
        "𝜒 = ∫ 𝜅|∇𝑏|^{2} 𝑑𝐴",
    ], size=28, math=True, spacing=1.3, space_after=14, anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.CENTER)
    textbox(s, Inches(7.4), Inches(4.2), Inches(5.3), Inches(1.0), "𝜒_{diff}：流れのない純拡散の定常状態での値",
            size=16, color=GRAY)
    keyline(s, "Nu：流れによる浮力輸送の倍率（流れなしで Nu = 1）")
    source(s, "Oceananigans.jl 公式例 horizontal_convection.jl（v0.110.15，MIT License）の Nu の定義")


def s_scaling(prs):
    s = base_slide(prs, "熱境界層のスケーリング", 7, "原理 (4/4)", notes=(
        "【0:50】\n"
        "・上面の熱境界層（厚さ δ，水平の長さ L）の中で 2 つのつり合いを考える．\n"
        "  (1) 浮力：横から運ばれる量（移流）と縦の拡散がつり合う → U ~ κL/δ²．\n"
        "  (2) 運動量：境界層内の浮力差が静水圧で水平の圧力差 b★δ を作り，それを粘性が止める → U ~ b★δ³/(νL)．\n"
        "  (3) 2 つの U を等しいとおくと δ⁵ ~ νκL²/b★，つまり δ/L ~ Ra^(−1/5)．Nu は勾配 1/δ に比例するので Nu ~ Ra^(1/5)．\n"
        "・Ra を 10 倍にすると境界層は 0.63 倍に薄く，Nu は約 1.6 倍．\n"
        "・Rayleigh–Bénard 対流では境界層の厚さがその場の不安定で決まり Nu ~ Ra^(1/3)．水平対流は境界層が水平の長さ L に縛られるので増え方が遅い．\n"
        "出典：Rossby (1965)；Hughes & Griffiths (2008) の総説．"))
    rows = [["つり合い", "スケール"],
            ["浮力：移流 ∼ 鉛直拡散", "𝑈/𝐿 ∼ 𝜅/𝛿^{2}"],
            ["運動量：水平圧力勾配 ∼ 粘性", "𝑏★𝛿/𝐿 ∼ 𝜈𝑈/𝛿^{2}"]]
    table(s, Inches(1.6), Inches(1.5), Inches(10.1), rows, [Inches(5.6), Inches(4.5)], size=20, row_h=Inches(0.6))
    arrow(s, Inches(6.65), Inches(3.4), Inches(6.65), Inches(3.85), width=3)
    box(s, Inches(1.6), Inches(4.0), Inches(10.1), Inches(1.3), fill=LIGHT)
    textbox(s, Inches(1.8), Inches(4.05), Inches(9.7), Inches(1.2),
            "𝛿/𝐿 ∼ Ra^{−1/5}　　⇒　　Nu ∼ 𝐿/𝛿 ∼ Ra^{1/5}", size=32, math=True, align=PP_ALIGN.CENTER,
            anchor=MSO_ANCHOR.MIDDLE)
    keyline(s, "Rayleigh–Bénard 対流（Nu ∼ Ra^{1/3}）より弱い Ra 依存性")
    source(s, "Rossby, H. T. (1965) Deep-Sea Res. 12, 9–16；Hughes & Griffiths (2008) Annu. Rev. Fluid Mech. 40, 185–208")


def s_conditions(prs):
    s = base_slide(prs, "計算方法と計算条件", 8, "方法", notes=(
        "【1:00】\n"
        "・Oceananigans.jl v0.110.15（Julia 1.10）．NonhydrostaticModel ＋ BuoyancyTracer，5 次 WENO，3 段 Runge–Kutta，CFL 0.7 で時間刻みを自動調整．公式例をそのまま使い，自分のコードは最小限．\n"
        "・海嶺は ImmersedBoundaryGrid ＋ GridFittedBottom（公式例 internal_tide.jl と同じ書き方），形は z_b = −H + h exp[−(x−x0)²/2σ²]，σ = 0.1H．"
        "圧力は共役勾配法（FFT を前処理）．山なしで FFT と同じ Nu（8.1090）を確認．\n"
        "・海嶺の位置：中央は沈み込みの真下で左右対称のまま『塞ぐ』効果が測れないので，沈み込みと右の壁の中間 x0 = Lx/4 に置いた（計算前に決めた）．左セルは比較対象．\n"
        "・海嶺は拡散時間 H²/κ ≈ 3500 の 0.7 倍の t* = 2500 まで回し，最後の 500 で平均．Nu は定常，Ψ はまだ 2〜5 % 減少中（暫定）．\n"
        "・Ra = 10^6 は拡散の CFL を 0.2 に制限（制限なしでは発散）．\n"
        "・計算機：MacBook Air（Apple M2，8 コア，8 GB）の CPU．海嶺の長時間計算は Apple M5（16 GB）．実行時間：Ra スイープ 2〜3.5 分/本，海嶺 9〜17 分/本．\n"
        "出典：02_ra_sweep/README.md，03_ridge/README.md．"))
    rows = [["", "Ra スイープ", "海嶺"],
            ["Ra", "10^{6}，10^{7}，10^{8}，10^{9}", "10^{8}"],
            ["格子", "128 × 64 ※", "128 × 64"],
            ["海嶺の高さ ℎ/𝐻", "0", "0〜0.75（4 通り）"],
            ["終了時刻 𝑡*", "100", "2500"],
            ["平均区間 𝑡*", "50〜100", "2000〜2500"]]
    table(s, Inches(0.6), Inches(1.45), Inches(7.6), rows, [Inches(2.2), Inches(2.9), Inches(2.5)], size=16,
          row_h=Inches(0.52), first_col_bold=True)
    textbox(s, Inches(0.6), Inches(4.65), Inches(7.6), Inches(1.3), [
        "Oceananigans.jl v0.110.15，Pr = 1，𝐿_{𝑥} = 2𝐻",
        "MacBook Air（Apple M2）の CPU で計算",
        "※ Ra = 10^{9} は 256 × 128 も計算",
    ], size=16, bullet=True, spacing=1.1, space_after=6)
    # 海嶺の配置は実際の計算の図（h/H = 0.5）で示す
    img = crop(fig("03_ridge/results/ridge_fields.png"), (520, 975, 1215, 1320), "ridge_h050.png")
    picture(s, img, Inches(8.5), Inches(1.5), w=Inches(4.3))
    caption(s, Inches(8.5), Inches(3.7), Inches(4.3),
            "図　海嶺の配置（ℎ/𝐻 = 0.5 の計算結果）．ガウス型，中心 𝑥_{0} = 𝐿_{𝑥}/4，幅 𝜎 = 0.1𝐻", h=Inches(0.8))
    keyline(s, "公式例の再現・検証の後，Ra と海嶺の高さを個別に変更")
    source(s, "Oceananigans.jl 公式例 horizontal_convection.jl，internal_tide.jl（v0.110.15，MIT License）")


def s_result_ra(prs):
    s = base_slide(prs, "Nu–Ra 関係", 9, "結果 (1/3)", notes=(
        "【0:50】\n"
        "図の見方：両対数．青丸が Nu（公式例の式，128×64），黒線がその最小二乗直線，灰色の破線が傾き 1/5．赤の菱形が Ra = 10^9 を 256×128 で計算した値．\n"
        "・Nu = 3.42，5.08，7.09，12.0（Ra = 10^6〜10^9，128×64）．Ra = 10^9 は 256×128 で 17.2．\n"
        "・傾きはどの点を使うかで変わる：128×64 の 4 点で 0.178，Ra = 10^9 を 256×128 の値に替えると 0.225，Ra ≤ 10^8 の 3 点だけだと 0.158．\n"
        "・Ra = 10^9 は格子を 2 倍にすると Nu が 4 割増える → 128×64 では境界層を解像できていない．\n"
        "・t* = 100 は拡散時間の数 % で，完全な定常ではない（暫定値）．\n"
        "言い方：『1/5 と一致した』とは言わず，『1/5 前後．ただし解像度に敏感』と言う．\n"
        "出典：02_ra_sweep/results/ra_sweep/summary.csv（傾きは再計算して確認）．"))
    picture(s, fig("02_ra_sweep/results/ra_sweep/Nu_Ra.png"), Inches(0.6), Inches(1.2), h=Inches(4.7))
    rows = [["フィットに使った点", "傾き"],
            ["128 × 64 の 4 点", "0.178"],
            ["Ra = 10^{9} を 256 × 128 に置換", "0.225"],
            ["Ra ≤ 10^{8} の 3 点", "0.158"],
            ["理論（Rossby 1965）", "0.2"]]
    table(s, Inches(7.0), Inches(1.6), Inches(5.7), rows, [Inches(4.2), Inches(1.5)], size=17, row_h=Inches(0.55))
    keyline(s, "傾き 1/5 前後．用いる点と解像度に敏感（𝑡* = 100，暫定）")


def s_result_fields(prs):
    s = base_slide(prs, "海嶺の高さと時間平均場", 10, "結果 (2/3)", notes=(
        "【0:50】\n"
        "図の見方：上から h/H = 0，0.25，0.5，0.75．色は浮力（暗いほど重い），白線は流線（実線は時計回り，破線は反時計回り，線が混むほど速い）．灰色が海嶺．\n"
        "・h = 0：中央の沈み込みを挟んで左右対称な 2 つのセル．\n"
        "・海嶺があると，右のセルは沈み込みと海嶺の間に閉じ込められ，流線がほとんど海嶺を越えない．海嶺の右側（下流側）はほとんど流れない．\n"
        "・予想と違った点：海嶺のない左のセルも変わり，海嶺のふもとまで広がる．\n"
        "想定質問：t* = 2500 で定常？ → 浮力輸送は定常（窓内の変化 0.3 % 以下）．循環強度は窓内でまだ 2〜5 % 減っているが，4 条件がほぼ同じ割合で減るので h = 0 との比はほとんど変わらない．\n"
        "（立ち上がりの動画は付録 A1）"))
    # 4 枚の場を 2 × 2 に並べる（元の図は縦 4 段．軸の内側だけを切り出す）
    rows_px = [(74, 401), (528, 855), (982, 1309), (1434, 1761)]
    w = Inches(4.4)
    for k, (y0, y1) in enumerate(rows_px):
        img = crop(fig("03_ridge/results/ridge_fields.png"), (541, y0, 1201, y1), f"ridge_f{k}.png")
        x = Inches(1.95) + (k % 2) * Inches(4.75)
        y = Inches(1.3) + (k // 2) * Inches(2.3)
        picture(s, img, x, y, w=w)
        textbox(s, x + Inches(0.08), y + Inches(0.05), Inches(2.0), Inches(0.35),
                ["ℎ/𝐻 = 0", "ℎ/𝐻 = 0.25", "ℎ/𝐻 = 0.5", "ℎ/𝐻 = 0.75"][k], size=15, color=WHITE, bold=True)
    keyline(s, "海嶺あり：右側の循環が沈み込みと海嶺の間に限定", y=Inches(6.05))
    caption(s, Inches(0.6), Inches(6.66), Inches(12.2),
            "図　時間平均した浮力 𝑏/𝑏★（色）と流れ関数（白線）．Ra = 10^{8}，平均区間 𝑡* = 2000〜2500（暫定）", h=Inches(0.4))


def s_result_metrics(prs):
    s = base_slide(prs, "海嶺の高さと循環・浮力輸送", 11, "結果 (3/3)", notes=(
        "【0:50】\n"
        "図の見方：横軸が海嶺の高さ．青が海嶺のある右側，橙が海嶺のない左側．\n"
        "・山越え流量 Q（左下）は h/H = 0.25 で既に h = 0 の約 1/4（0.25，0.23，0.23）になり，それより高くしてもほとんど変わらない．\n"
        "・右セルの循環強度 Ψ（右上）は 0.73 → 0.60 → 0.61 倍．左セルも 0.87〜0.92 倍に弱まる．\n"
        "・上面から入る浮力の量 B は 2 % しか変わらない．Nu（左上）が増えて見えるのは，分母（同じ地形の拡散だけの値）が海嶺で小さくなるため（h/H = 0.75 で 0.91 倍）．\n"
        "・海嶺の両側の深層の浮力差（右下）は高さとともに増えるが，最大でも b★ の 1 %．\n"
        "仮説との比較：『Nu は Ψ ほど変わらない』は支持．『ある高さで急に塞がる』は，急変が h/H < 0.25 にあるらしく今の 4 条件では見えていない．\n"
        "出典：03_ridge/README.md，03_ridge/results/ridge_summary.toml（Apple M5 での暫定計算）．"))
    picture(s, fig("03_ridge/results/ridge_metrics.png"), Inches(0.6), Inches(1.2), h=Inches(4.7))
    rows = [["ℎ/𝐻", "山越え流量", "上面の供給"],
            ["0", "1", "1"],
            ["0.25", "0.25", "1.02"],
            ["0.50", "0.23", "1.02"],
            ["0.75", "0.23", "1.02"]]
    table(s, Inches(7.8), Inches(1.6), Inches(4.9), rows, [Inches(1.3), Inches(1.8), Inches(1.8)], size=17,
          row_h=Inches(0.55))
    caption(s, Inches(7.8), Inches(4.4), Inches(4.9), "表　ℎ = 0 の値に対する比（暫定）")
    keyline(s, "山越え流量：ℎ/𝐻 = 0.25 で約 1/4．浮力の供給：変化 2 %")


def s_summary(prs):
    s = base_slide(prs, "まとめと今後の課題", 12, "まとめ", notes=(
        "【0:40】\n"
        "・数字は 3 つに絞って言う：傾き 1/5 前後，山越え流量 1/4，浮力供給 2 %．\n"
        "・仮説との比較：Nu が Ψ ほど変わらない点は支持．急変する高さは h/H < 0.25 にある可能性．\n"
        "・解釈（推論，未検証）：沈み込んだ重い水は底に沿う薄い流れなので，その厚さより高い山で止まる．浮力輸送は上面の境界層で決まる．\n"
        "・限界：2 次元なので水は山を回り込めず，塞ぐ効果を強めに見ている可能性．回転もない．\n"
        "・今後：低い海嶺（h/H = 0.05〜0.2），解像度 256×128 と t* = 6000 までの定常確認，Ra スイープの定常値，3 次元化・回転・加熱分布．\n"
        "・最後に『ご清聴ありがとうございました』．"))
    items = [("1", "Nu ∝ Ra^{1/5} 前後", "傾きの解像度依存性あり"),
             ("2", "ℎ/𝐻 = 0.25 で山越え流量 約 1/4", "それ以上の高さでほぼ一定"),
             ("3", "上面からの浮力供給の変化 2 %", "循環の弱化に対し浮力輸送はほぼ不変")]
    y = Inches(1.45)
    for num, head, body in items:
        c = box(s, Inches(0.8), y, Inches(0.8), Inches(0.8), fill=NAVY, shape=MSO_SHAPE.OVAL)
        tf = c.text_frame
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf.paragraphs[0].alignment = PP_ALIGN.CENTER
        add_runs(tf.paragraphs[0], num, 24, color=WHITE, bold=True)
        textbox(s, Inches(1.9), y - Inches(0.05), Inches(10.5), Inches(0.5), head, size=24, color=NAVY, bold=True)
        textbox(s, Inches(1.9), y + Inches(0.45), Inches(10.5), Inches(0.45), body, size=18, color=GRAY)
        y += Inches(1.25)
    keyline(s, "今後の課題：低い海嶺（ℎ/𝐻 < 0.25），解像度と定常性の確認，3 次元化・回転", y=Inches(5.5), size=18)


def s_refs(prs):
    s = base_slide(prs, "参考文献・図の出典", None, None, notes="（読み上げない．質問時に出典を示す）")
    textbox(s, Inches(0.6), Inches(1.35), Inches(12.1), Inches(5.6), [
        "Rossby, H. T. (1965). On thermal convection driven by non-uniform heating from below: an experimental study. Deep-Sea Research 12, 9–16.",
        "Hughes, G. O. & Griffiths, R. W. (2008). Horizontal convection. Annual Review of Fluid Mechanics 40, 185–208.",
        "Paparella, F. & Young, W. R. (2002). Horizontal convection is non-turbulent. Journal of Fluid Mechanics 466, 205–214.",
        "Ramadhan, A. et al. (2020). Oceananigans.jl: Fast and friendly geophysical fluid dynamics on GPUs. JOSS 5(53), 2018.",
        "Oceananigans.jl 公式例 horizontal_convection.jl，internal_tide.jl（v0.110.15，MIT License）",
        "図：R. Simmon, NASA Earth Observatory, Thermohaline Circulation（Wikimedia Commons，パブリックドメイン）",
        "図：NASA GSFC Scientific Visualization Studio, Thermohaline Circulation on a Flat Map, ID 3881（パブリックドメイン）",
    ], size=15, bullet=True, spacing=1.1, space_after=10)
    textbox(s, Inches(0.6), Inches(6.4), Inches(12.1), Inches(0.4),
            "計算コードと結果：github.com/ytakaokaoval25-cell/thermofluid-final-project-ytakaokaoval25-cell", size=13,
            color=GRAY)


def movie_aspect(movie, default=1460 / 2780):
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                              "stream=width,height", "-of", "csv=p=0", movie], capture_output=True, text=True,
                             check=True).stdout.strip().split(",")
        return int(out[1]) / int(out[0])
    except Exception:
        return default


def s_movie(prs, movie, title="付録 A1　流れの発達（動画）", page="A1", section="付録",
            cap="図 A1　浮力 𝑏/𝑏★（色）と流線（白線），𝑡* = 0〜300．Ra = 10^{8}，ℎ/𝐻 = 0，0.25，0.5，0.75",
            notes=("立ち上がり（t* = 0〜300）．中央で沈んだ重い水が底を広がり，海嶺のふもとで止められて折り返す．"
                   "立ち上がりは渦が多いが，t* ≈ 1500 以降は渦が消えて滑らかな定常の循環になる．\n"
                   "動画：scripts/movie_ridge.jl（128×64，保存間隔 Δt* = 2，151 コマ，15 fps）．")):
    s = base_slide(prs, title, page, section, notes=notes)
    poster = os.path.join(tempfile.gettempdir(), "ridge_poster.png")
    have_poster = False
    if movie and os.path.exists(movie):
        try:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "8", "-i", movie, "-frames:v", "1",
                            "-vf", "scale=1390:-1", poster], check=True)
            have_poster = True
        except Exception:
            pass
    asp = movie_aspect(movie) if movie and os.path.exists(movie) else 1460 / 2780
    w = Emu(min(int(Inches(11.5)), int(Inches(5.2) / asp)))
    x, y = Emu(int((W - w) / 2)), Inches(1.25)
    hh = Emu(int(w * asp))
    if movie and os.path.exists(movie):
        s.shapes.add_movie(movie, x, y, w, hh, poster_frame_image=poster if have_poster else None,
                           mime_type="video/mp4")
    else:
        b = box(s, x, y, w, hh, fill=LIGHT, line=GRAY)
        tf = b.text_frame
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        add_runs(p, "動画 ridge_spinup.mp4 をここに挿入（［挿入］→［ビデオ］）", 18, color=GRAY)
    caption(s, x, y + hh + Inches(0.05), w, cap)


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
    ap.add_argument("--main-movie", default=None, help="本編（海嶺の時間平均場の前）に入れる比較動画の mp4")
    ap.add_argument("--out", default=os.path.join(ROOT, "slides", "final_presentation.pptx"))
    a = ap.parse_args()
    global TOTAL_MAIN
    if a.main_movie:
        TOTAL_MAIN += 1
    prs = Presentation()
    prs.slide_width, prs.slide_height = W, H
    set_theme_fonts(prs)
    s_title(prs)
    s_background(prs)
    s_background2(prs)
    s_mechanism(prs)
    s_equations(prs)
    s_nusselt(prs)
    s_scaling(prs)
    s_conditions(prs)
    s_result_ra(prs)
    if a.main_movie:
        s_movie(prs, a.main_movie, title="海嶺の有無による流れの比較（動画）", page=10, section="結果 (2/4)",
                cap="動画　平らな底と海嶺ありの比較．浮力 𝑏/𝑏★（色）と流線（白線），Ra = 10^{8}",
                notes="【0:20】\n左右（または上下）で平らな底と海嶺ありを比べる．中央で沈んだ重い水が底を広がり，海嶺のふもとで止められて折り返す点を見る．\n"
                      "動画の作成条件は slides/README.md に記録．")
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
