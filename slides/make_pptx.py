# 最終発表（2026-12-18，9 分）のスライドを編集可能な pptx で作る．デザインは Canva のテンプレート
# 「研究発表スライドまとめ」（Yuta が指定，https://canva.link/jevww06lahidtkv）に合わせた．
#   python3 slides/make_pptx.py                     -> slides/final_presentation.pptx（動画はポスター画像のみ）
#   python3 slides/make_pptx.py --movie PATH.mp4    -> 付録の動画スライドに mp4 を埋め込む（mp4 入りの pptx は commit しない）
#   python3 slides/make_pptx.py --main-movie PATH.mp4 -> 本編に比較動画を入れる
# 必要：python-pptx（1.0 系），Pillow，pandoc（数式を Office の数式 OMML に変換），matplotlib（数式の代替画像）．
#
# テンプレートから写したもの（Canva の要素の数値を 1920 × 1080 px のまま使う．1 px = 6350 EMU，文字は px / 2 pt）
#   色：紺 #41628D，淡い青 #E7EDF4（丸い帯），淡い灰青 #F1F4F8（背景・枠），ぼかし #7297BD
#   見出し：上端中央に太字 23 pt，左右に紺の横線（y = 83 px）
#   表紙・区切り・終わりのページ：ぼかした円，細線の円，点の格子（テンプレートの配置をそのまま描いた透過 PNG）
#   区切りページ：大きな番号（紺）＋縦線＋章の名前，目次：紺の丸に番号
#   表：塗りなし，見出し行の下に黒い線，各行の下に細い灰色の線
# 数式：表示する数式は PowerPoint の数式（OMML，［挿入］→［数式］と同じもの）で入れる．LaTeX から pandoc で変換し，
#   数式に対応しないソフト（LibreOffice など）向けに同じ式の画像を代替として入れる（PowerPoint では数式が表示される）．
# 本文中の短い式（ℎ/𝐻 = 0.25 など）は Cambria Math の斜体の英字で書いた文字（編集・検索できる）．
import argparse
import copy
import functools
import math
import os
import re
import subprocess
import tempfile
import zipfile

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.oxml.ns import qn
from pptx.util import Emu, Pt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="hc_slides_")

NAVY = RGBColor(0x41, 0x62, 0x8D)
PILL = RGBColor(0xE7, 0xED, 0xF4)
PALE = RGBColor(0xF1, 0xF4, 0xF8)
GRAY = RGBColor(0x5F, 0x6B, 0x7A)
RULE = RGBColor(0xB8, 0xC0, 0xCA)
BLACK = RGBColor(0x00, 0x00, 0x00)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
MATH_FONT = "Cambria Math"
LATIN_FONT, EA_FONT = "Arial", "Yu Gothic"  # テーマの書体（PowerPoint の［デザイン］→［バリエーション］→［フォント］で一括変更できる）

W, H = Emu(1920 * 6350), Emu(1080 * 6350)
PAGES = []  # (text_frame, 通し番号)．最後に「n / 本編の枚数」を書き込む
COUNT = [0]


def px(v):
    return Emu(int(round(v * 6350)))


def fpt(v):
    """テンプレートの px の文字の大きさを pt にする"""
    return Pt(v / 2)


def fig(path):
    return os.path.join(ROOT, path)


# ---------- 文字（簡易記法：^{..} 上付き，_{..} 下付き，**..** 強調） ----------
TOKEN = re.compile(r"(\^\{[^}]*\}|_\{[^}]*\}|\*\*[^*]+\*\*)")
MATHSYM = set("∼≈⟨⟩⋆∝")


def demath(ch):
    """数学用英数字（𝑏，𝐮 など）を ASCII に戻し，(文字, 斜体, 太字) を返す．どの書体でも文字化けしないようにする．"""
    o = ord(ch)
    if ch == "ℎ":
        return "h", True, False
    if 0x1D400 <= o <= 0x1D433:
        k = o - 0x1D400
        return (chr(ord("A") + k) if k < 26 else chr(ord("a") + k - 26)), False, True
    if 0x1D434 <= o <= 0x1D467:
        k = o - 0x1D434
        return (chr(ord("A") + k) if k < 26 else chr(ord("a") + k - 26)), True, False
    if 0x1D6FC <= o <= 0x1D71B:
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


def add_runs(p, text, size, color=BLACK, bold=False):
    """size は pt"""
    text = text.replace("★", "^{*}")  # b* などの * は上付きにする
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
        for seg, key in split_math(body):
            r = p.add_run()
            r.text = seg
            f = r.font
            f.size = Pt(size)
            f.color.rgb = NAVY if kind == "bold" else color
            f.bold = bold or kind == "bold" or (key[0] == "alpha" and key[2])
            if key[0] == "alpha":
                f.italic = key[1]
                f.name = MATH_FONT
            elif key[0] == "sym":
                f.name = MATH_FONT
            if kind in ("sup", "sub"):
                r._r.get_or_add_rPr().set("baseline", "30000" if kind == "sup" else "-25000")


def text(slide, x, y, w, h, lines, fs=40, color=BLACK, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP,
         spacing=1.4, space_after=0, bullet=False):
    """テンプレートの座標（px）と文字の大きさ（px）で文字を置く"""
    tb = slide.shapes.add_textbox(px(x), px(y), px(w), px(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    if isinstance(lines, str):
        lines = [lines]
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = spacing
        p.space_after = Pt(space_after)
        if bullet:
            set_bullet(p)
        add_runs(p, line, fs / 2, color=color, bold=bold)
    return tb


def set_bullet(p):
    pPr = p._p.get_or_add_pPr()
    pPr.set("marL", str(px(34)))
    pPr.set("indent", str(-px(34)))
    bu = etree.SubElement(pPr, qn("a:buChar"))
    bu.set("char", "•")


def no_style(shape):
    """図形の既定のスタイル（影・テーマ色）を外し，塗りと線は明示した値だけにする"""
    st = shape._element.find(qn("p:style"))
    if st is not None:
        shape._element.remove(st)
    return shape


def rect(slide, x, y, w, h, fill=PILL, line=None, line_w=4, radius=None):
    """radius：角の丸み（高さに対する比，0.5 で両端が半円の帯）"""
    shape = MSO_SHAPE.RECTANGLE if radius is None else MSO_SHAPE.ROUNDED_RECTANGLE
    b = slide.shapes.add_shape(shape, px(x), px(y), px(w), px(h))
    if radius is not None:
        b.adjustments[0] = radius
    if fill is None:
        b.fill.background()
    else:
        b.fill.solid()
        b.fill.fore_color.rgb = fill
    if line is None:
        b.line.fill.background()
    else:
        b.line.color.rgb = line
        b.line.width = fpt(line_w)
    b.shadow.inherit = False
    b.text_frame.text = ""
    return no_style(b)


def hline(slide, x1, y, x2, color=NAVY, w=4):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, px(x1), px(y), px(x2), px(y))
    c.line.color.rgb = color
    c.line.width = fpt(w)
    return no_style(c)


def vline(slide, x, y1, y2, color=NAVY, w=4):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, px(x), px(y1), px(x), px(y2))
    c.line.color.rgb = color
    c.line.width = fpt(w)
    return no_style(c)


def picture(slide, path, x, y, w=None, h=None):
    return slide.shapes.add_picture(path, px(x), px(y), px(w) if w else None, px(h) if h else None)


def crop(src, box_px, name):
    from PIL import Image
    out = os.path.join(TMP, name)
    Image.open(src).crop(box_px).save(out)
    return out


def fit_picture(slide, path, x, y, w, h):
    """枠 (x, y, w, h) に縦横比を保って中央に置く"""
    from PIL import Image
    iw, ih = Image.open(path).size
    s = min(w / iw, h / ih)
    pw, ph = iw * s, ih * s
    return picture(slide, path, x + (w - pw) / 2, y + (h - ph) / 2, w=pw, h=ph), (x + (w - pw) / 2, y + (h - ph) / 2, pw, ph)


# ---------- テンプレートの装飾（透過 PNG） ----------
DECO_NAVY, DECO_GRAD = (0x41, 0x62, 0x8D), (0x72, 0x97, 0xBD)


def _deco_radial(img, top, left, size, rot, S):
    from PIL import Image
    w = size
    cx, cy = left + w / 2, top + w / 2
    a = math.radians(rot)
    gx = cx + (-w / 2) * math.cos(a) - (-w / 2) * math.sin(a)  # 円の外接正方形の左上の角（回転後）を中心にぼかす
    gy = cy + (-w / 2) * math.sin(a) + (-w / 2) * math.cos(a)
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    pix = lay.load()
    for yy in range(max(0, int((cy - w / 2) * S)), min(img.size[1], int((cy + w / 2) * S) + 1)):
        for xx in range(max(0, int((cx - w / 2) * S)), min(img.size[0], int((cx + w / 2) * S) + 1)):
            X, Y = xx / S, yy / S
            if (X - cx) ** 2 + (Y - cy) ** 2 > (w / 2) ** 2:
                continue
            al = max(0.0, 1 - math.hypot(X - gx, Y - gy) / w)
            pix[xx, yy] = DECO_GRAD + (int(255 * al),)
    img.alpha_composite(lay)


def _deco_ring(img, top, left, size, op, fill_white, S):
    from PIL import Image, ImageDraw
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    c = DECO_NAVY + (int(255 * op),)
    if fill_white:
        d.ellipse([left * S, top * S, (left + size) * S, (top + size) * S], fill=(255, 255, 255, int(255 * op)))
    d.ellipse([left * S, top * S, (left + size) * S, (top + size) * S], outline=c, width=2 * S)
    cx, cy, L = left + size / 2, top + size / 2, 259
    for (x1, y1, x2, y2) in [(cx, cy - size / 2, cx, cy - size / 2 + L), (cx, cy + size / 2 - L, cx, cy + size / 2),
                             (cx - size / 2, cy, cx - size / 2 + L, cy), (cx + size / 2 - L, cy, cx + size / 2, cy)]:
        d.line([(x1 * S, y1 * S), (x2 * S, y2 * S)], fill=c, width=2 * S)
    r = 7
    d.ellipse([(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S], outline=c, width=2 * S)
    img.alpha_composite(lay)


def _deco_dots(img, top, left, color, op, S, skip_corner=False):
    from PIL import Image, ImageDraw
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    step = (162 - 8.2) / 9
    for i in range(10):
        for j in range(10):
            if skip_corner and i < 5 and j < 5:
                continue
            yy, xx = top + i * step, left + j * step
            d.ellipse([xx * S, yy * S, (xx + 8.2) * S, (yy + 8.2) * S], fill=color + (int(255 * op),))
    img.alpha_composite(lay)


@functools.lru_cache(None)
def deco(kind):
    """テンプレートの表紙（title）・区切り（section）・目次の右下（corner）の飾りを描く"""
    from PIL import Image
    S = 2
    img = Image.new("RGBA", (1920 * S, 1080 * S), (0, 0, 0, 0))
    WH = (255, 255, 255)
    if kind in ("title", "section"):
        y2 = 271 if kind == "title" else 49
        _deco_ring(img, 644, -160, 587, 0.3, False, S)
        _deco_ring(img, y2, 1589, 587, 0.3, True, S)
        _deco_radial(img, 701, -61, 532, -107, S)
        _deco_radial(img, y2 - 30, 1617, 532, -176, S)
        _deco_dots(img, y2 + 480, 1670, DECO_NAVY, 0.5, S)
        _deco_dots(img, y2 + 566, 1758, DECO_NAVY, 0.5, S, skip_corner=True)
        _deco_dots(img, 937, 0, WH, 1, S)
        _deco_dots(img, y2 + 156, 1812, WH, 1, S)
        _deco_radial(img, -355, -190, 646, 14, S)
        if kind == "title":
            _deco_dots(img, -37, 0, DECO_NAVY, 0.5, S)
        _deco_dots(img, 795, 161, WH, 1, S)
        _deco_dots(img, 562, -2, DECO_NAVY, 0.3, S)
        if kind == "section":
            _deco_radial(img, 731, 1597, 646, 172, S)
    else:
        _deco_radial(img, 520, 1230, 800, 200, S)
    out = os.path.join(TMP, f"deco_{kind}.png")
    img.resize((1920, 1080), Image.LANCZOS).save(out)
    return out


def background(slide, color):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


# ---------- 数式（Office の数式 OMML） ----------
NS_M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS_A14 = "http://schemas.microsoft.com/office/drawing/2010/main"
NS_MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
NS_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


@functools.lru_cache(None)
def latex_to_omml(latex):
    """LaTeX を pandoc で docx にし，その中の m:oMath を取り出す"""
    md = os.path.join(TMP, "eq.md")
    docx = os.path.join(TMP, "eq.docx")
    with open(md, "w") as f:
        f.write("$$" + latex + "$$\n")
    subprocess.run(["pandoc", md, "-o", docx], check=True)
    with zipfile.ZipFile(docx) as z:
        root = etree.fromstring(z.read("word/document.xml"))
    om = root.find(f".//{{{NS_M}}}oMath")
    if om is None:
        raise RuntimeError("pandoc が数式を変換できなかった: " + latex)
    return etree.tostring(om)


def _math_rpr(size_pt, color):
    rpr = etree.Element(f"{{{NS_A}}}rPr", nsmap={"a": NS_A})
    rpr.set("lang", "en-US")
    rpr.set("sz", str(int(size_pt * 100)))
    sf = etree.SubElement(rpr, f"{{{NS_A}}}solidFill")
    etree.SubElement(sf, f"{{{NS_A}}}srgbClr").set("val", str(color))
    lat = etree.SubElement(rpr, f"{{{NS_A}}}latin")
    lat.set("typeface", MATH_FONT)
    lat.set("panose", "02040503050406030204")
    lat.set("pitchFamily", "18")
    lat.set("charset", "0")
    return rpr


def omml(latex, size_pt, color):
    om = etree.fromstring(latex_to_omml(latex))
    for r in om.iter(f"{{{NS_M}}}r"):
        rpr = _math_rpr(size_pt, color)
        mrpr = r.find(f"{{{NS_M}}}rPr")
        if mrpr is not None:
            mrpr.addnext(rpr)
        else:
            r.insert(0, rpr)
    return om


def math_png(latex, size_pt, color):
    """PowerPoint 以外で開いたときの代替画像（matplotlib の mathtext）"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    matplotlib.rcParams["mathtext.fontset"] = "stix"
    tex = latex.replace(r"\,", r"\ ").replace(r"\quad", r"\quad ").replace(r"\frac", r"\dfrac")
    figm = plt.figure(figsize=(0.01, 0.01))
    figm.text(0, 0, f"${tex}$", fontsize=size_pt, color="#" + str(color))
    out = os.path.join(TMP, f"eq_{abs(hash((latex, size_pt, str(color))))}.png")
    figm.savefig(out, dpi=300, transparent=True, bbox_inches="tight", pad_inches=0.02)
    plt.close(figm)
    return out


def equation(slide, x, y, w, h, latexes, fs=52, color=BLACK, align="center", gap=0.35):
    """表示する数式（1 行に 1 式）．PowerPoint では編集できる数式，他のソフトでは代替の画像になる．fs は px"""
    from PIL import Image
    if isinstance(latexes, str):
        latexes = [latexes]
    size_pt = fs / 2
    # 1) 数式の入ったテキストボックス（PowerPoint 2010 以降が読む側）
    tb = slide.shapes.add_textbox(px(x), px(y), px(w), px(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tb.name = "数式"
    for i, lx in enumerate(latexes):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = PP_ALIGN.CENTER if align == "center" else PP_ALIGN.LEFT
        p.space_after = Pt(size_pt * gap)
        m = etree.SubElement(p._p, f"{{{NS_A14}}}m", nsmap={"a14": NS_A14})
        para = etree.SubElement(m, f"{{{NS_M}}}oMathPara", nsmap={"m": NS_M})
        ppr = etree.SubElement(para, f"{{{NS_M}}}oMathParaPr")
        etree.SubElement(ppr, f"{{{NS_M}}}jc").set(f"{{{NS_M}}}val", "centerGroup" if align == "center" else "left")
        om = omml(lx, size_pt, color)
        para.append(om)
        etree.cleanup_namespaces(para)
        end = etree.SubElement(p._p, f"{{{NS_A}}}endParaRPr")
        end.set("lang", "en-US")
        end.set("sz", str(int(size_pt * 100)))
    sp = tb._element
    # 2) 代替の画像（1 枚にまとめる）
    pngs = [math_png(lx, size_pt, color) for lx in latexes]
    ims = [Image.open(p_) for p_ in pngs]
    gap_px = int(300 / 72 * size_pt * gap)
    cw, ch = max(im.width for im in ims), sum(im.height for im in ims) + gap_px * (len(ims) - 1)
    canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    yy = 0
    for im in ims:
        canvas.paste(im, ((cw - im.width) // 2 if align == "center" else 0, yy))
        yy += im.height + gap_px
    fb_png = os.path.join(TMP, f"eqfb_{abs(hash(tuple(latexes)))}_{int(size_pt)}.png")
    canvas.save(fb_png)
    ew, eh = cw / 300 * 72 * 2, ch / 300 * 72 * 2  # pt → px（1 px = 0.5 pt）
    s = min(1.0, w / ew, h / eh)
    ew, eh = ew * s, eh * s
    fx = x + (w - ew) / 2 if align == "center" else x
    pic = slide.shapes.add_picture(fb_png, px(fx), px(y + (h - eh) / 2), px(ew), px(eh))
    pic_el = pic._element
    pic_el.getparent().remove(pic_el)
    # 3) mc:AlternateContent で包む（PowerPoint が数式を挿入したときと同じ形）
    parent = sp.getparent()
    idx = parent.index(sp)
    parent.remove(sp)
    ac = etree.Element(f"{{{NS_MC}}}AlternateContent", nsmap={"mc": NS_MC})
    choice = etree.SubElement(ac, f"{{{NS_MC}}}Choice", nsmap={"a14": NS_A14})
    choice.set("Requires", "a14")
    choice.append(sp)
    fb = etree.SubElement(ac, f"{{{NS_MC}}}Fallback")
    fb.append(pic_el)
    parent.insert(idx, ac)
    return tb


# ---------- ページの型 ----------
def new_slide(prs, notes=None):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    COUNT[0] += 1
    if notes:
        s.notes_slide.notes_text_frame.text = notes
    return s


def page_number(s, number=True, label=None):
    tb = text(s, 1640, 1022, 240, 36, label or "", fs=24, color=GRAY, align=PP_ALIGN.RIGHT)
    if number:
        PAGES.append((tb.text_frame, COUNT[0]))
    return tb


def content_slide(prs, title, notes=None, number=True, label=None, bg=None):
    """テンプレートの本文ページ：上端中央の見出しと左右の紺の線"""
    s = new_slide(prs, notes)
    if bg is not None:
        background(s, bg)
    hline(s, 0, 83, 536)
    hline(s, 1384, 83, 1920)
    text(s, 572, 55, 776, 56, title, fs=46.67, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    page_number(s, number, label)
    return s


def keyline(s, body, y=868, x=108, w=1704):
    """要点の一行：テンプレートの淡い青の丸い帯（太字にしない）"""
    rect(s, x, y, w, 76, fill=PILL, radius=0.5)
    text(s, x + 50, y, w - 100, 76, body, fs=33.3, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, spacing=1.2)


def source(s, body, y=962):
    text(s, 108, y, 1520, 50, "出典：" + body, fs=20, color=GRAY, spacing=1.15)


def caption(s, x, y, w, body, h=44, align=PP_ALIGN.LEFT):
    return text(s, x, y, w, h, body, fs=24, color=GRAY, spacing=1.2, align=align)


def label_box(s, x, y, w, h, body, fs=40):
    """テンプレートの「研究課題」「仮説」の枠：白地に紺の線，角丸，太字のラベル"""
    rect(s, x, y, w, h, fill=WHITE, line=NAVY, line_w=4, radius=20 / min(w, h))
    text(s, x + 20, y, w - 40, h, body, fs=fs, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE,
         spacing=1.3)


def check_item(s, x, y, head, body, w=1500):
    """見出しと説明（v18：チェックマークなし，紺の縦線）"""
    if NO_CHECK:
        rect(s, x, y + 4, 10, 110, fill=NAVY)
        text(s, x + 32, y - 6, w, 64, head, fs=40, bold=True, color=NAVY, anchor=MSO_ANCHOR.MIDDLE, spacing=1.2)
        text(s, x + 32, y + 58, w, 50, body, fs=30, spacing=1.3)
        return
    c = s.shapes.add_shape(MSO_SHAPE.OVAL, px(x), px(y + 4), px(56), px(56))
    c.fill.solid()
    c.fill.fore_color.rgb = NAVY
    c.line.fill.background()
    c.shadow.inherit = False
    no_style(c)
    ff = s.shapes.build_freeform(px(x + 15), px(y + 33), scale=1.0)
    ff.add_line_segments([(px(x + 25), px(y + 43)), (px(x + 42), px(y + 22))], close=False)
    chk = ff.convert_to_shape()
    chk.fill.background()
    chk.line.color.rgb = WHITE
    chk.line.width = Pt(3)
    chk.shadow.inherit = False
    no_style(chk)
    text(s, x + 82, y - 6, w, 70, head, fs=53.3, bold=True, anchor=MSO_ANCHOR.MIDDLE, spacing=1.2)
    text(s, x + 82, y + 66, w, 50, body, fs=33.3, spacing=1.3)


def table(s, x, y, rows, col_w, fs=33.3, row_h=72, first_col_bold=True, align_first=PP_ALIGN.LEFT):
    """テンプレートの表：塗りなし，見出し行は太字で下に黒い線，各行の下に灰色の細線"""
    nr, nc = len(rows), len(rows[0])
    gt = s.shapes.add_table(nr, nc, px(x), px(y), px(sum(col_w)), px(row_h * nr)).table
    for j, cw in enumerate(col_w):
        gt.columns[j].width = px(cw)
    for i, row in enumerate(rows):
        gt.rows[i].height = px(row_h)
        for j, val in enumerate(row):
            cell = gt.cell(i, j)
            cell.margin_left = cell.margin_right = px(12)
            cell.margin_top = cell.margin_bottom = px(4)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]
            p.alignment = align_first if j == 0 else PP_ALIGN.CENTER
            add_runs(p, val, fs / 2, bold=(i == 0) or (first_col_bold and j == 0))
            cell.fill.background()
            tcPr = cell._tc.get_or_add_tcPr()
            for tag in ("a:lnL", "a:lnR", "a:lnT", "a:lnB"):
                ln = etree.SubElement(tcPr, qn(tag))
                if (tag == "a:lnB") or (tag == "a:lnT" and i == 0):
                    heavy = (i == 0) or (tag == "a:lnT")
                    ln.set("w", str(int(Pt(1.5 if heavy else 0.75))))
                    sf = etree.SubElement(ln, qn("a:solidFill"))
                    etree.SubElement(sf, qn("a:srgbClr")).set("val", "000000" if heavy else str(RULE))
                else:
                    ln.set("w", "0")
                    etree.SubElement(ln, qn("a:noFill"))
            # 線の要素は塗りより前に置く決まりなので並べ替える
            fills = [e for e in tcPr if e.tag in (qn("a:noFill"), qn("a:solidFill"))]
            for e in fills:
                tcPr.remove(e)
                tcPr.append(e)
    tblPr = gt._tbl.tblPr
    tblPr.set("firstRow", "0")
    tblPr.set("bandRow", "0")
    # 表のスタイルを「スタイルなし，表のグリッドなし」にする
    sid = tblPr.find(qn("a:tableStyleId"))
    if sid is None:
        sid = etree.SubElement(tblPr, qn("a:tableStyleId"))
    sid.text = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"
    return gt


def set_theme_fonts(prs, latin=LATIN_FONT, ea=EA_FONT):
    master = prs.slide_masters[0]
    for rel in master.part.rels.values():
        if "theme" in rel.reltype:
            theme = rel.target_part
            root = etree.fromstring(theme.blob)
            ns = {"a": NS_A}
            for tag in ("a:majorFont", "a:minorFont"):
                f = root.find(f".//{tag}", ns)
                f.find("a:latin", ns).set("typeface", latin)
                f.find("a:ea", ns).set("typeface", ea)
            theme._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


# ---------- 表紙・目次・区切り・終わり ----------
def s_title(prs):
    s = new_slide(prs, NOTES["title"])
    picture(s, deco("title"), 0, 0, 1920, 1080)
    rect(s, 38, 0, 12, 197, fill=NAVY)
    text(s, 81, 110, 700, 56, "熱流体力学演習 2026", fs=46.67, bold=True)
    text(s, 1345, 77, 489, 95, ["最終発表", "2026 年 12 月 18 日"], fs=33.3, align=PP_ALIGN.RIGHT)
    text(s, 160, 290, 1600, 300, ["Oceananigans.jl を用いた", "水平対流における海底地形の影響"], fs=84, bold=True,
         align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, spacing=1.2)
    hline(s, 485, 708, 1435, w=2)
    text(s, 385, 776, 1151, 56, AUTHOR[0], fs=46.67, bold=True, align=PP_ALIGN.CENTER)


SECTIONS = [("01", "背景", "Oceananigans.jl / 公式例 / 深層循環と海嶺"),
            ("02", "原理", "水平対流 / 支配方程式 / Nu / 1/5 乗則"),
            ("03", "方法", "計算領域 / コードの構成 / 海嶺のモデル化 / 計算の手順"),
            ("04", "結果", "Nu–Ra 関係 / 海嶺の影響"),
            ("05", "まとめと考察", "考察 / まとめ / 今後の課題")]


def s_toc(prs):
    s = content_slide(prs, "目次", notes="【0:05】\n「背景，原理，方法，結果，まとめと考察の順に話します．」とだけ言う．")
    picture(s, deco("corner"), 0, 0, 1920, 1080)
    y = 165
    for num, head, sub in SECTIONS:
        c = s.shapes.add_shape(MSO_SHAPE.OVAL, px(160), px(y + 8), px(96), px(96))
        c.fill.solid()
        c.fill.fore_color.rgb = NAVY
        c.line.fill.background()
        c.shadow.inherit = False
        no_style(c)
        tf = c.text_frame
        tf.margin_left = tf.margin_right = 0
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf.paragraphs[0].alignment = PP_ALIGN.CENTER
        add_runs(tf.paragraphs[0], num, 20, color=WHITE, bold=True)
        text(s, 300, y + 4, 1100, 96, head, fs=64, bold=True, anchor=MSO_ANCHOR.MIDDLE, spacing=1.1)
        y += 160


def s_section(prs, k, notes="（区切り．読み上げずに次へ）"):
    num, head, sub = SECTIONS[k]
    s = new_slide(prs, notes)
    picture(s, deco("section"), 0, 0, 1920, 1080)
    text(s, 300, 359, 487, 351, num, fs=293.3, bold=True, color=NAVY, align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE,
         spacing=1.0)
    vline(s, 831, 436, 635)
    text(s, 875, 434, 900, 128, head, fs=106.67, bold=True, anchor=MSO_ANCHOR.MIDDLE, spacing=1.1)
    text(s, 875, 591, 760, 80, sub, fs=33.3, spacing=1.3)


def s_thanks(prs):
    s = new_slide(prs, "（質問を受ける．付録 A1 は動画，A2 は計算の検証の表）")
    picture(s, deco("title"), 0, 0, 1920, 1080)
    text(s, 485, 270, 951, 70, "Thank you!", fs=53.3, bold=True, color=NAVY, align=PP_ALIGN.CENTER)
    text(s, 160, 380, 1600, 260, "ご清聴ありがとうございました", fs=88, bold=True, align=PP_ALIGN.CENTER,
         anchor=MSO_ANCHOR.MIDDLE)
    hline(s, 485, 670, 1435, w=2)
    text(s, 485, 740, 951, 56, "（氏名）", fs=46.67, bold=True, align=PP_ALIGN.CENTER)


def s_appendix(prs):
    s = new_slide(prs, "（付録．質問に応じて開く）")
    background(s, PALE)
    picture(s, deco("section"), 0, 0, 1920, 1080)
    text(s, 460, 430, 1000, 140, "付録", fs=106.67, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    text(s, 360, 590, 1200, 110, ["A2 検証 / A3 解像度 / A4 数値計算法", "A5 コード / A6 1/5 乗則 / A7 無次元時間"], fs=33.3, align=PP_ALIGN.CENTER)


# ---------- 背景と原理 ----------
REPRO = "00_reproduce/results/horizontal_convection_fields_final.png"  # 1200 × 2200．公式例 horizontal_convection.jl の図を再現したもの


def s_background(prs):
    s = content_slide(prs, "海洋の深層循環", NOTES["background"])
    fit_picture(s, fig("slides/figures/cited/nasa_thermohaline_circulation.png"), 160, 150, 1600, 690)
    keyline(s, "高緯度で冷えた海水の沈み込みと深層の広がり．その最も単純なモデルが水平対流")
    source(s, "R. Simmon, NASA Earth Observatory「Thermohaline Circulation」（Wikimedia Commons: Thermohaline_Circulation_2.png，パブリックドメイン）")


def s_background2(prs):
    s = content_slide(prs, "海底地形と深層の流れ", NOTES["background2"])
    fit_picture(s, fig("slides/figures/cited/nasa_svs3881_thermohaline_flatmap.jpg"), 160, 150, 1600, 690)
    keyline(s, "本研究の問い：海嶺の高さに対する深層循環と浮力輸送の変化")
    source(s, "NASA Goddard Space Flight Center Scientific Visualization Studio「Thermohaline Circulation on a Flat Map」(ID 3881)，パブリックドメイン")


def s_mechanism(prs):
    img = crop(fig(REPRO), (0, 110, 1200, 1140), "repro_speed_b.png")
    s = content_slide(prs, "水平対流の機構", NOTES["mechanism"])
    fit_picture(s, img, 108, 150, 820, 790)
    items = [("沈み込み", "中央の冷却域で高密度水が沈降"), ("深層流", "底面に沿って両側へ広がる"),
             ("熱境界層", "上面直下に温度勾配が集中")]
    y = 200
    for head, body in items:
        check_item(s, 1010, y, head, body, w=800)
        y += 190
    text(s, 1010, 790, 120, 60, "上面：", fs=33.3, color=GRAY, anchor=MSO_ANCHOR.MIDDLE)
    equation(s, 1110, 790, 600, 60, r"b = -b^{*}\cos(2\pi x/L_x)", fs=40, color=GRAY, align="left")
    caption(s, 1010, 860, 800, "図　流速（上）と浮力 𝑏/𝑏★（下），𝑡* = 40", h=40)
    source(s, "Oceananigans.jl 公式例 horizontal_convection.jl（v0.110.15，MIT License）の設定で再計算")


def s_equations(prs):
    s = content_slide(prs, "支配方程式と無次元数", NOTES["equations"])
    rows = [("運動量", r"\frac{\partial \mathbf{u}}{\partial t} + (\mathbf{u}\cdot\nabla)\mathbf{u} = -\nabla p + b\,\mathbf{e}_z + \nu\nabla^2\mathbf{u}"),
            ("質量", r"\nabla\cdot\mathbf{u} = 0"),
            ("浮力", r"\frac{\partial b}{\partial t} + \mathbf{u}\cdot\nabla b = \kappa\nabla^2 b")]
    y = 160
    for lab, eq in rows:
        label_box(s, 108, y, 250, 150, lab)
        equation(s, 390, y, 820, 150, eq, fs=52, align="left")
        y += 180
    rect(s, 1290, 160, 522, 510, fill=PALE, radius=0.06)
    equation(s, 1310, 190, 482, 330, [r"\mathrm{Ra} = \frac{b^{*} L_x^3}{\nu\kappa}", r"\mathrm{Pr} = \frac{\nu}{\kappa} = 1"],
             fs=56, gap=0.9)
    text(s, 1320, 540, 462, 110, ["Ra 大 → 流れが強い"], fs=30, color=GRAY,
         align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, spacing=1.3)
    text(s, 108, 715, 1704, 50, "𝑏：浮力（温度に比例），𝜈：粘性，𝜅：熱の拡散",
         fs=30, color=GRAY)
    keyline(s, "Ra：浮力による駆動と粘性・拡散による散逸の比．Pr = 1（公式例と同じ）")
    source(s, "Oceananigans.jl 公式例 horizontal_convection.jl；Hughes & Griffiths (2008)")


def s_nusselt(prs):
    img = crop(fig(REPRO), (0, 1672, 1200, 2200), "repro_chi.png")
    s = content_slide(prs, "浮力の散逸と Nusselt 数", NOTES["nusselt"])
    fit_picture(s, img, 108, 190, 900, 420)
    caption(s, 108, 640, 900, "図　浮力の散逸 𝜅|∇𝑏|^{2}（公式例の設定，Ra = 10^{8}，𝑡* = 40）")
    rect(s, 1080, 170, 732, 450, fill=PALE, radius=0.06)
    equation(s, 1110, 200, 672, 390, [r"\mathrm{Nu} = \frac{\langle\chi\rangle}{\chi_{\mathrm{diff}}}",
                                      r"\chi = \int \kappa\,|\nabla b|^2\,dA"], fs=58, gap=0.8)
    text(s, 1080, 640, 732, 90, "𝜒_{diff}：流れのない純拡散の定常状態での値", fs=30, color=GRAY, align=PP_ALIGN.CENTER)
    keyline(s, "Nu：流れによる浮力輸送の倍率（流れなしで Nu = 1）")
    source(s, "Oceananigans.jl 公式例 horizontal_convection.jl（v0.110.15，MIT License）の Nu の定義")


def s_scaling(prs, title="熱境界層のスケーリング", number=True, label=None):
    s = content_slide(prs, title, NOTES["scaling"], number=number, label=label)
    rows = [(["浮力", "移流 ∼ 鉛直拡散"], r"\frac{U}{L} \sim \frac{\kappa}{\delta^2}"),
            (["運動量", "水平圧力勾配 ∼ 粘性"], r"\frac{b^{*}\,\delta}{L} \sim \frac{\nu U}{\delta^2}")]
    y = 150
    for lab, eq in rows:
        rect(s, 260, y, 560, 160, fill=WHITE, line=NAVY, line_w=4, radius=20 / 160)
        text(s, 280, y + 18, 520, 60, lab[0], fs=40, bold=True, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        text(s, 280, y + 84, 520, 56, lab[1], fs=33.3, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        equation(s, 880, y, 780, 160, eq, fs=56, align="left")
        y += 190
    tri = s.shapes.add_shape(MSO_SHAPE.ISOSCELES_TRIANGLE, px(930), px(545), px(60), px(36))
    tri.rotation = 180
    tri.fill.solid()
    tri.fill.fore_color.rgb = NAVY
    tri.line.fill.background()
    tri.shadow.inherit = False
    no_style(tri)
    rect(s, 260, 605, 1400, 200, fill=PALE, radius=0.12)
    equation(s, 280, 615, 1360, 180, r"\frac{\delta}{L} \sim \mathrm{Ra}^{-1/5} \quad\Rightarrow\quad \mathrm{Nu} \sim \frac{L}{\delta} \sim \mathrm{Ra}^{1/5}",
             fs=64)
    keyline(s, "Rayleigh–Bénard 対流（Nu ∼ Ra^{1/3}）より弱い Ra 依存性")
    source(s, "Rossby, H. T. (1965) Deep-Sea Res. 12, 9–16；Hughes & Griffiths (2008) Annu. Rev. Fluid Mech. 40, 185–208")


# ---------- 方法と結果 ----------
def s_conditions(prs):
    s = content_slide(prs, "計算方法と計算条件", NOTES["conditions"])
    rows = [["", "Ra スイープ", "海嶺"],
            ["Ra", "10^{6}，10^{7}，10^{8}，10^{9}", "10^{8}"],
            ["格子", "128 × 64 ※", "128 × 64"],
            ["海嶺の高さ ℎ/𝐻", "0", "0〜0.75（4 通り）"],
            ["終了時刻 𝑡*", "100", "2500"],
            ["平均区間 𝑡*", "50〜100", "2000〜2500"]]
    table(s, 108, 160, rows, [300, 430, 340], fs=30, row_h=70)
    text(s, 108, 610, 1070, 200, [
        "Oceananigans.jl v0.110.15，Pr = 1，𝐿_{𝑥} = 2𝐻",
        "MacBook Air（Apple M2）の CPU で計算",
        "※ Ra = 10^{9} は 256 × 128 も計算",
    ], fs=30, bullet=True, spacing=1.35)
    img = crop(fig("03_ridge/results/ridge_fields.png"), (520, 975, 1215, 1320), "ridge_h050.png")
    _, (ix, iy, iw, ih) = fit_picture(s, img, 1240, 170, 572, 420)
    caption(s, 1240, iy + ih + 14, 572, "図　海嶺の配置（ℎ/𝐻 = 0.5 の計算結果）．ガウス型，中心 𝑥_{0} = 𝐿_{𝑥}/4，幅 𝜎 = 0.1𝐻",
            h=110)
    keyline(s, "公式例の再現・検証の後，Ra と海嶺の高さを個別に変更")
    source(s, "Oceananigans.jl 公式例 horizontal_convection.jl，internal_tide.jl（v0.110.15，MIT License）")


def s_result_ra(prs):
    s = content_slide(prs, "Nu–Ra 関係", NOTES["result_ra"])
    fit_picture(s, fig("02_ra_sweep/results/ra_sweep/Nu_Ra.png"), 360, 140, 1200, 700)
    keyline(s, "傾き約 0.18（点の選び方で 0.16〜0.23）：理論の 1/5 前後")


def s_result_fields(prs):
    s = content_slide(prs, "海嶺の高さと時間平均場", NOTES["result_fields"])
    rows_px = [(74, 401), (528, 855), (982, 1309), (1434, 1761)]
    w = 660
    for k, (y0, y1) in enumerate(rows_px):
        img = crop(fig("03_ridge/results/ridge_fields.png"), (541, y0, 1201, y1), f"ridge_f{k}.png")
        x = 270 + (k % 2) * 720
        y = 140 + (k // 2) * 345
        picture(s, img, x, y, w=w)
        text(s, x + 12, y + 8, 300, 44, ["ℎ/𝐻 = 0", "ℎ/𝐻 = 0.25", "ℎ/𝐻 = 0.5", "ℎ/𝐻 = 0.75"][k], fs=30, color=WHITE,
             bold=True)
    caption(s, 108, 818, 1704, "図　時間平均した浮力 𝑏/𝑏★（色）と流れ関数（白線）．Ra = 10^{8}，平均区間 𝑡* = 2000〜2500",
            align=PP_ALIGN.CENTER)
    keyline(s, "海嶺あり：右側の循環が沈み込みと海嶺の間に限定")


def s_result_metrics(prs):
    s = content_slide(prs, "海嶺の高さと循環・浮力輸送", NOTES["result_metrics"])
    fit_picture(s, fig("03_ridge/results/ridge_metrics.png"), 108, 150, 960, 690)
    rows = [["ℎ/𝐻", "山越え流量", "上面の供給"],
            ["0", "1", "1"],
            ["0.25", "0.25", "1.02"],
            ["0.50", "0.23", "1.02"],
            ["0.75", "0.23", "1.02"]]
    table(s, 1130, 250, rows, [190, 260, 260], fs=30, row_h=76, align_first=PP_ALIGN.CENTER)
    caption(s, 1130, 650, 710, "表　ℎ = 0 の値に対する比（暫定）")
    keyline(s, "山越え流量：ℎ/𝐻 = 0.25 で約 1/4．浮力の供給：変化 2 %")


# ---------- まとめ ----------
def s_summary(prs):
    s = content_slide(prs, "まとめと今後の課題", NOTES["summary"])
    items = [("Nu ∝ Ra^{1/5} 前後", "傾きの解像度依存性あり"),
             ("ℎ/𝐻 = 0.25 で山越え流量 約 1/4", "それ以上の高さでほぼ一定"),
             ("上面からの浮力供給の変化 2 %", "循環の弱化に対し浮力輸送はほぼ不変")]
    y = 170
    for head, body in items:
        check_item(s, 160, y, head, body)
        y += 170
    text(s, 160, 700, 600, 56, "今後の課題", fs=40, bold=True)
    for k, body in enumerate(["低い海嶺（ℎ/𝐻 < 0.25）", "解像度と定常性の確認", "3 次元化・回転"]):
        x = 160 + k * 543
        rect(s, x, 780, 511, 91, fill=PILL, radius=0.5)
        text(s, x + 29, 780, 454, 91, body, fs=36, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, spacing=1.2)


def s_refs(prs):
    s = content_slide(prs, "参考文献・図の出典", NOTES["refs"], number=False, bg=PALE)
    left = [("Rossby (1965)", "Deep-Sea Research 12, 9–16"),
            ("Hughes & Griffiths (2008)", "Annual Review of Fluid Mechanics 40, 185–208"),
            ("Rocha et al. (2020)", "The Nusselt numbers of horizontal convection, J. Fluid Mech. 894, A24"),
            ("Ramadhan et al. (2020)", "Oceananigans.jl, JOSS 5(53), 2018")]
    right = [("Oceananigans.jl 公式例・文書", "horizontal_convection.jl，internal_tide.jl（v0.110.15，MIT），clima.github.io/OceananigansDocumentation"),
             ("図：NASA Earth Observatory", "R. Simmon, Thermohaline Circulation（Wikimedia Commons，パブリックドメイン）"),
             ("図：NASA GSFC SVS", "Thermohaline Circulation on a Flat Map, ID 3881（パブリックドメイン）"),
             ("計算コードと結果", "github.com/ytakaokaoval25-cell/thermofluid-final-project-ytakaokaoval25-cell")]
    for col, items in ((0, left), (1, right)):
        y = 200
        for head, body in items:
            x = 128 + col * 860
            text(s, x, y, 800, 60, head, fs=46.67, bold=True, spacing=1.2)
            text(s, x, y + 64, 800, 80, body, fs=28, spacing=1.25)
            y += 190


def movie_aspect(movie, default=1460 / 2780):
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                              "stream=width,height", "-of", "csv=p=0", movie], capture_output=True, text=True,
                             check=True).stdout.strip().split(",")
        return int(out[1]) / int(out[0])
    except Exception:
        return default


def s_movie(prs, movie, title="付録 A1　流れの発達（動画）", number=False, label="A1",
            cap="図 A1　浮力 𝑏/𝑏★（色）と流線（白線：実線 ψ > 0 は右の渦で反時計回り，点線は左の渦で時計回り），動画は 𝑡* = 0〜300．Ra = 10^{8}，ℎ/𝐻 = 0，0.25，0.5，0.75",
            notes=None, maxw=1660, maxh=720):
    notes = NOTES["movie"] if notes is None else notes
    s = content_slide(prs, title, notes, number=number, label=label)
    have = movie and os.path.exists(movie)
    poster = os.path.join(TMP, "ridge_poster.png")
    have_poster = False
    if have:
        try:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "8", "-i", movie, "-frames:v", "1",
                            "-vf", "scale=1390:-1", poster], check=True)
            have_poster = True
        except Exception:
            pass
    asp = movie_aspect(movie) if have else 1460 / 2780
    w = min(maxw, maxh / asp)
    hh = w * asp
    x, y = (1920 - w) / 2, 150
    if have:
        s.shapes.add_movie(movie, px(x), px(y), px(w), px(hh), poster_frame_image=poster if have_poster else None,
                           mime_type="video/mp4")
    else:
        b = rect(s, x, y, w, hh, fill=PALE, line=RULE, line_w=2)
        p = b.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        add_runs(p, "動画 ridge_spinup.mp4 をここに挿入（［挿入］→［ビデオ］）", 18, color=GRAY)
    caption(s, x, y + hh + 10, w, cap)


def s_validation(prs):
    s = content_slide(prs, "付録 A2　計算の検証", NOTES["validation"], number=False, label="A2")
    rows = [["確認項目", "期待値", "結果"],
            ["公式例の再現（Ra = 10^{8}，𝑡* = 40）", "公式例と同じ場", "一致（Mac CPU で 1 分 51 秒）"],
            ["離散発散 max|∇·𝐮|（𝑈★/𝐿_{𝑥} で規格化）", "0", "5 × 10^{−6}"],
            ["流れを止めた計算の Nu", "1", "0.99998（128 × 64）"],
            ["浮力分散の収支の残差（数値散逸）", "小さい", "1.8 %（Ra = 10^{8}），7.3 %（Ra = 10^{9}）"],
            ["山なしで CG 経路と FFT 経路の Nu", "一致", "どちらも 8.1090（𝑡* = 20〜40）"],
            ["山なしの左右セルの Ψ", "対称", "0.00730 と 0.00730"]]
    table(s, 108, 180, rows, [760, 300, 644], fs=30, row_h=80)


# ---------- 新しい流れ（2026-12-17）：背景に Oceananigans，方法にモデリング ----------
MODEL = "slides/figures/model/"
NO_CHECK = True
V5 = True  # v5：聞き手の質問を受けた引き算（計算手順の表，海嶺のコードを省く）
MONO = "Consolas"


def code_box(s, x, y, w, h, lines, fs=24):
    rect(s, x, y, w, h, fill=PALE, radius=0.03)
    tb = s.shapes.add_textbox(px(x + 24), px(y + 18), px(w - 48), px(h - 36))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.line_spacing = 1.15
        r = p.add_run()
        r.text = line
        r.font.size = Pt(fs / 2)
        r.font.name = MONO
        r.font.color.rgb = GRAY if line.lstrip().startswith("#") else BLACK
    return tb


def s_oceananigans(prs):
    s = content_slide(prs, "Oceananigans.jl", NOTES["oceananigans"])
    check_item(s, 160, 160, "Julia のオープンソース流体ソルバ", "有限体積法・CPU／GPU 対応・MIT License．CliMA（MIT・Caltech ほか）が開発", w=1600)
    photo = OCEANANIGANS_PHOTO[0]
    if photo and os.path.exists(photo):
        fit_picture(s, photo, 160, 330, 1600, 540)
    else:
        b = rect(s, 160, 330, 1600, 540, fill=PALE, line=RULE, line_w=2)
        p = b.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        add_runs(p, "写真をここに挿入", 18, color=GRAY)
    source(s, "Ramadhan et al. (2020) JOSS 5(53), 2018；Oceananigans Documentation（clima.github.io/OceananigansDocumentation），v0.110.15 を使用", y=900)


def s_gallery(prs):
    s = content_slide(prs, "Oceananigans の公式例", NOTES["gallery"])
    ex = ["1 次元拡散", "2 次元乱流", "内部波", "海山による内部潮汐", "プランクトンと対流", "風による混合と対流",
          "ラングミュア乱流", "傾圧調節", "Kelvin–Helmholtz 不安定", "ロック交換流", "浅水ジェット", "水平対流",
          "傾いた海底の境界層", "球面の傾圧不安定", "極渦の結晶", "全球の風成循環"]
    hi = {"水平対流": "出発点", "海山による内部潮汐": "地形の書き方", "1 次元拡散": "授業の拡散方程式"}
    cw, ch = 330, 80
    for k, name in enumerate(ex):
        x = 108 + (k % 2) * (cw + 16)
        y = 140 + (k // 2) * (ch + 10)
        on = name in hi
        rect(s, x, y, cw, ch, fill=NAVY if on else PALE, radius=0.2)
        lab = name
        text(s, x + 8, y, cw - 16, ch, lab, fs=24 if on else 26, bold=on, color=WHITE if on else BLACK,
             align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, spacing=1.1)
    for k, (f, cap) in enumerate(GALLERY):
        x0 = 820 + k * 510
        mv = GALLERY_MOVIES[k] if k < len(GALLERY_MOVIES) else None
        if mv and os.path.exists(mv) and os.path.exists(fig(f)):
            # 公式例のページの動画を埋め込む（ポスターは最後のコマの切り出し）
            ar = movie_aspect(mv, 1.0)
            w = min(480, 600 / ar)
            hh = w * ar
            poster = os.path.join(TMP, f"gallery_poster{k}.png")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-sseof", "-0.5", "-i", mv, "-frames:v", "1", poster],
                           check=True)
            s.shapes.add_movie(mv, px(x0 + (480 - w) / 2), px(150 + (600 - hh) / 2), px(w), px(hh),
                               poster_frame_image=poster, mime_type="video/mp4")
        elif os.path.exists(fig(f)):
            _, (ix, iy, iw, ih) = fit_picture(s, fig(f), x0, 150, 480, 600)
        else:
            rect(s, x0, 150, 480, 600, fill=PALE, line=RULE, line_w=2)
        caption(s, x0, 760, 480, cap, h=80, align=PP_ALIGN.CENTER)
    keyline(s, "「水平対流」を出発点に，「海山」の例の地形の機能を組み合わせて発展")
    source(s, "Oceananigans Documentation，Examples（v0.110 系，MIT License）．名前は和訳．図は公式例のページの動画の 1 コマ")


OCEANANIGANS_PHOTO = [None]  # --photo で指定
AUTHOR = ["（氏名）"]  # --author で指定（公開リポジトリの pptx には入れない）
GALLERY_MOVIES = []  # --gallery-movies で指定（mp4 は commit しない）
GALLERY = [("slides/figures/gallery/horizontal_convection.png", "公式例「水平対流」：上から流速，浮力，渦度，浮力散逸率（横 𝑥/𝐻，縦 𝑧/𝐻）"),
           ("slides/figures/gallery/internal_tide.png", "公式例「海山による内部潮汐」：上から水平流速，鉛直流速，成層 𝑁^{2}（横 𝑥，縦 𝑧 [m]）")]


def s_problem(prs):
    s = content_slide(prs, "深層循環と海嶺", NOTES["problem"])
    fit_picture(s, fig("slides/figures/cited/nasa_thermohaline_circulation.png"), 108, 150, 840, 470)
    fit_picture(s, fig("slides/figures/cited/nasa_svs3881_thermohaline_flatmap.jpg"), 972, 150, 840, 470)
    caption(s, 108, 630, 840, "高緯度で冷えた水が沈み，深層を広がる", align=PP_ALIGN.CENTER)
    caption(s, 972, 630, 840, "深層の流れの下には海嶺（大西洋中央海嶺など）", align=PP_ALIGN.CENTER)
    label_box(s, 108, 700, 1704, 140, ["問い：海底の山（海嶺）の高さを変えると，", "深層の循環と海面での熱の出入りはどう変わるか"], fs=36)
    source(s, "左：R. Simmon, NASA Earth Observatory（Wikimedia Commons，パブリックドメイン）．右：NASA GSFC SVS ID 3881（パブリックドメイン）", y=900)


def s_domain(prs):
    s = content_slide(prs, "計算領域と境界条件", NOTES["domain"])
    fit_picture(s, fig(MODEL + "domain.png"), 90, 140, 1060, 720)
    rows = [["項目", "設定"],
            ["次元", "2 次元，非回転"],
            ["大きさ", "𝐿_{𝑥} × 𝐻 = 2 × 1（無次元）"],
            ["格子", "128 × 64（8192 セル）"],
            ["初期", "静止，𝑏 = 0"]]
    table(s, 1180, 170, rows, [200, 450], fs=28, row_h=74)
    keyline(s, "長さは深さ 𝐻，浮力は上面の振幅 𝑏★ で無次元化")


def s_build(prs, title="Oceananigans でのコードの構成", number=True, label=None):
    s = content_slide(prs, title, NOTES["build"], number=number, label=label)
    blocks = [("① 格子", "箱の大きさと分割数"), ("② 境界条件", "上面の cos 分布"), ("③ 定数", "Ra から 𝜈，𝜅"),
              ("④ モデル", "方程式と解き方"), ("⑤ 時間積分", "Δ𝑡 と終了時刻"), ("⑥ 出力", "𝑏，𝐮，Nu 用の 𝜒")]
    y = 150
    for head, body in blocks:
        rect(s, 108, y, 560, 100, fill=WHITE, line=NAVY, line_w=3, radius=0.2)
        text(s, 128, y, 220, 100, head, fs=32, bold=True, color=NAVY, anchor=MSO_ANCHOR.MIDDLE)
        text(s, 340, y, 320, 100, body, fs=28, anchor=MSO_ANCHOR.MIDDLE)
        y += 116
    code_box(s, 710, 150, 1102, 680, [
        "grid = RectilinearGrid(size=(128, 64), x=(-1, 1), z=(-1, 0),",
        "                       topology=(Bounded, Flat, Bounded))",
        "bˢ(x, t, p) = -p.b★ * cos(2π * x / p.Lx)",
        "b_bcs = FieldBoundaryConditions(top=ValueBoundaryCondition(bˢ, ...))",
        "ν = sqrt(Pr * b★ * Lx^3 / Ra);  κ = ν / Pr",
        "model = NonhydrostaticModel(grid; advection=WENO(),",
        "            timestepper=:RungeKutta3, tracers=:b,",
        "            buoyancy=BuoyancyTracer(),",
        "            closure=ScalarDiffusivity(; ν, κ),",
        "            boundary_conditions=(; b=b_bcs))",
        "simulation = Simulation(model, Δt=1e-2, stop_time=2500)  # 公式例は 40",
        "conjure_time_step_wizard!(simulation, cfl=0.7)",
        "χ = κ * (∂x(b)^2 + ∂z(b)^2)      # Nu の計算に使う",
        "run!(simulation)",
    ], fs=25)
    keyline(s, "自分で決めたのは格子・境界条件・Ra・地形．解く部分は Oceananigans の部品")
    source(s, "Oceananigans.jl 公式例 horizontal_convection.jl（v0.110.15，MIT License）を簡略化．全体は scripts/run_horizontal_convection.jl")


def s_ridge_model(prs):
    s = content_slide(prs, "海嶺のモデル化", NOTES["ridge_model"])
    fit_picture(s, fig(MODEL + "ridge_model.png"), 90, 150, 1000, 700)
    if V5:
        pass
    else:
        code_box(s, 90, 720, 1000, 130, [
            "grid = ImmersedBoundaryGrid(grid, GridFittedBottom(z_b))",
            "# 圧力：ConjugateGradientPoissonSolver（山があると FFT は不正確）"], fs=24)
    rows = [["項目", "設定"],
            ["方法", "埋め込み境界法"],
            ["形", "ガウス型，𝜎 = 0.1𝐻"],
            ["位置", "𝑥_{0} = 𝐿_{𝑥}/4"],
            ["高さ ℎ/𝐻", "0，0.25，0.5，0.75"],
            ["Ra，格子", "10^{8}，128 × 64"],
            ["計算時間", "𝑡* = 2500（無次元）"]]
    table(s, 1130, 170, rows, [250, 430], fs=28, row_h=74)
    caption(s, 1130, 720, 690, "山は右の底の流れの通り道に置く．左が比較の目安", h=60)
    source(s, "Oceananigans.jl 公式例 internal_tide.jl（v0.110.15，MIT License）と同じ書き方", y=900)


def s_workflow(prs):
    s = content_slide(prs, "計算の手順", NOTES["workflow"])
    steps = [("公式例の再現", "Ra = 10^{8}"), ("検証", "発散・収支・Nu = 1"), ("Ra スイープ", "Ra = 10^{6}〜10^{9}"),
             ("海嶺", "ℎ/𝐻 = 0〜0.75")]
    x = 108
    for k, (head, body) in enumerate(steps):
        rect(s, x, 170, 380, 170, fill=NAVY if k == 3 else PILL, radius=0.15)
        text(s, x, 190, 380, 70, head, fs=40, bold=True, color=WHITE if k == 3 else BLACK, align=PP_ALIGN.CENTER,
             anchor=MSO_ANCHOR.MIDDLE)
        text(s, x, 260, 380, 60, body, fs=28, color=WHITE if k == 3 else BLACK, align=PP_ALIGN.CENTER,
             anchor=MSO_ANCHOR.MIDDLE)
        if k < 3:
            tri = s.shapes.add_shape(MSO_SHAPE.ISOSCELES_TRIANGLE, px(x + 392), px(236), px(40), px(36))
            tri.rotation = 90
            tri.fill.solid()
            tri.fill.fore_color.rgb = NAVY
            tri.line.fill.background()
            tri.shadow.inherit = False
            no_style(tri)
        x += 440
    text(s, 108, 360, 1270, 50, "道具の確認（ここまでで 1/5 乗則を再現できるか）", fs=28, color=GRAY, align=PP_ALIGN.CENTER)
    text(s, 1428, 360, 380, 50, "本題", fs=28, color=NAVY, bold=True, align=PP_ALIGN.CENTER)
    rows = [["", "Ra スイープ", "海嶺"],
            ["Ra", "10^{6}，10^{7}，10^{8}，10^{9}", "10^{8}"],
            ["格子", "128 × 64（10^{9} は 256 × 128 も）", "128 × 64"],
            ["終了時刻 / 平均区間 𝑡*", "100 / 50〜100", "2500 / 2000〜2500"],
            ["計算機・時間", "M2 CPU，各 2〜3.5 分", "CPU，各 9〜17 分"]]
    if not V5:
        table(s, 108, 440, rows, [470, 700, 534], fs=28, row_h=74)
    source(s, "Oceananigans.jl v0.110.15，Julia 1.10.13．02_ra_sweep/README.md，03_ridge/README.md")


def s_discussion(prs):
    s = content_slide(prs, "考察", NOTES["discussion"])
    items = [("流れは止まるが熱の出入りはほぼ不変", "熱の出入りは上面の薄い境界層で決まり，海底の山から遠い"),
             ("急変は ℎ/𝐻 < 0.25 にある可能性", "底を這う重い水の層が薄く，低い山でも止まる（推論）"),
             ("2 次元の限界", "山を回り込めない → 塞ぐ効果を強めに評価．実海洋では海嶺の隙間を通る")]
    y = 180
    for head, body in items:
        check_item(s, 160, y, head, body)
        y += 200
    keyline(s, "仮説「Nu は循環ほど変わらない」は支持．「ある高さで急に塞がる」は未確認")


def s_boundary_layer(prs):
    s = content_slide(prs, "付録 A3　解像度と熱境界層", NOTES["bl"], number=False, label="A3")
    fit_picture(s, fig(MODEL + "boundary_layer.png"), 108, 150, 1100, 560)
    caption(s, 108, 720, 1100, "図　上面付近の浮力の鉛直分布（模式図．厚さ 𝛿 は測定値 𝛿_{χ}）と 128 × 64 の格子線", align=PP_ALIGN.CENTER)
    rows = [["Ra = 10^{9}", "Nu"], ["128 × 64", "12.0"], ["256 × 128", "17.2"]]
    table(s, 1280, 220, rows, [300, 200], fs=30, row_h=80)
    text(s, 1280, 500, 540, 300, ["理論は 𝛿 ∝ Ra^{−1/5}．測定 𝛿 は 𝑡* = 50〜100 の途中の値", "128 × 64 のセル数：10^{6} 約 4，10^{8} 約 3，10^{9} 約 2",
                                  "10^{9} は格子 2 倍で Nu が 4 割増 → 未収束"], fs=28, bullet=True, spacing=1.35)


def s_numerics(prs):
    s = content_slide(prs, "付録 A4　数値計算法", NOTES["numerics"], number=False, label="A4")
    rows = [["項目", "方法", "意味"],
            ["離散化", "有限体積法", "セルを箱とみなし，境目の流束の出入りで更新（保存性）"],
            ["モデル", "非静水圧", "鉛直の運動方程式も近似せずに解く（沈み込みが主役）"],
            ["時間積分", "3 段 Runge–Kutta", "1 ステップを 3 段に分けて進める"],
            ["時間刻み", "CFL 0.7 で自動調整", "1 ステップで流れがセル幅の 0.7 倍以上進まない"],
            ["移流", "5 次 WENO", "急な勾配でも振動しにくい高精度の補間"],
            ["圧力", "FFT／共役勾配法", "∇·𝐮 = 0 を毎ステップ満たす．山ありは共役勾配法"]]
    table(s, 108, 170, rows, [260, 400, 1044], fs=28, row_h=86)


# ---------- v4（2026-12-17 夜）：引き算の構成．本編 14 枚 ----------
def s_intro(prs):
    """Oceananigans の紹介と公式例を 1 枚に：左右に公式例の動画（図）"""
    s = content_slide(prs, "Oceananigans.jl と公式例", NOTES["v4_intro"])
    text(s, 108, 130, 1704, 60, "Julia で書かれたオープンソースの流体ソルバ（MIT License）",
         fs=30, align=PP_ALIGN.CENTER)
    for k, (f, cap) in enumerate(GALLERY):
        x0 = 160 + k * 820
        mv = GALLERY_MOVIES[k] if k < len(GALLERY_MOVIES) else None
        if mv and os.path.exists(mv):
            ar = movie_aspect(mv, 1.0)
            w = min(780, 640 / ar)
            hh = w * ar
            poster = os.path.join(TMP, f"v4_poster{k}.png")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-sseof", "-0.5", "-i", mv, "-frames:v", "1", poster], check=True)
            s.shapes.add_movie(mv, px(x0 + (780 - w) / 2), px(200 + (640 - hh) / 2), px(w), px(hh),
                               poster_frame_image=poster, mime_type="video/mp4")
        else:
            fit_picture(s, fig(f), x0, 200, 780, 640)
        caption(s, x0, 840, 780, cap, h=80, align=PP_ALIGN.CENTER)
    source(s, "Oceananigans Documentation，Examples（v0.110 系，MIT License）．Ramadhan et al. (2020) JOSS", y=920)


def s_nu_rule(prs):
    s = content_slide(prs, "Nusselt 数と 1/5 乗則", NOTES["v4_nu"])
    rect(s, 108, 160, 830, 560, fill=PALE, radius=0.05)
    text(s, 140, 180, 770, 60, "Nusselt 数", fs=40, bold=True, color=NAVY, align=PP_ALIGN.CENTER)
    text(s, 140, 270, 120, 150, "Nu =", fs=44, anchor=MSO_ANCHOR.MIDDLE)
    text(s, 270, 270, 640, 70, "流れがあるときの熱輸送", fs=38, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    hline(s, 290, 345, 890, color=BLACK, w=3)
    text(s, 270, 350, 640, 70, "同じ箱で流れを止めたときの熱輸送", fs=38, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    equation(s, 140, 440, 770, 150, r"\mathrm{Nu} = \frac{\langle \chi \rangle}{\chi_{\mathrm{diff}}},\quad \chi = \kappa \int |\nabla b|^{2}\, dA", fs=40)
    text(s, 140, 610, 770, 90, ["𝜒：浮力分散の散逸率（定常では上面からの供給と釣り合う）", "流れなしで Nu = 1"], fs=26,
         bullet=True, spacing=1.3)
    rect(s, 982, 160, 830, 560, fill=PALE, radius=0.05)
    text(s, 1014, 180, 770, 60, "理論（Rossby 1965）", fs=40, bold=True, color=NAVY, align=PP_ALIGN.CENTER)
    equation(s, 1014, 260, 770, 170, r"\mathrm{Nu} \propto \mathrm{Ra}^{1/5}", fs=64)
    text(s, 1014, 470, 770, 200, ["Ra↑ → 流れ↑ → 熱境界層が薄い → Nu↑", "Ra を 10 倍 → Nu は約 1.6 倍"], fs=32,
         bullet=True, spacing=1.4)
    keyline(s, "Ra を変えてこの関係が再現できるか → 計算の確認（Ra スイープ）")
    source(s, "Rossby (1965) Deep-Sea Res. 12；Hughes & Griffiths (2008) Annu. Rev. Fluid Mech. 40．Nu の定義は公式例と同じ（付録 A6）")


def s_ridge_numbers(prs):
    s = content_slide(prs, "海嶺の高さと流れ・熱", NOTES["v4_numbers"])
    rows = [["ℎ/𝐻", "山頂を越える水の量", "右の渦の強さ", "上面から入る熱"],
            ["0", "1", "1", "1"],
            ["0.25", "0.25", "0.73", "1.02"],
            ["0.5", "0.23", "0.60", "1.02"],
            ["0.75", "0.23", "0.61", "1.02"]]
    table(s, 210, 160, rows, [200, 500, 400, 400], fs=34, row_h=92, align_first=PP_ALIGN.CENTER)
    caption(s, 210, 640, 1500, "表　山なし（ℎ = 0）に対する比．上面から入る熱 = 真ん中で出る熱．Ra = 10^{8}，平均区間 𝑡* = 2000〜2500", h=44)
    keyline(s, "山越えの流量は約 1/4，上面から入る熱は山なしの 1.02 倍", y=720)
    source(s, "03_ridge/results/ridge_summary.toml（128 × 64）．上面から入る熱の時間変化 0.3 % 以下．図は 03_ridge/results/ridge_metrics.png", y=840)

def s_conclusion(prs):
    s = content_slide(prs, "まとめ", NOTES["v4_conclusion"])
    label_box(s, 108, 160, 1704, 170, ["海嶺は深層の流れを大きく止めるが，", "海面での熱の出入りはほとんど変えない"], fs=44)
    items = [("理由（考察）", "熱を決めるのは海面近くの薄い境界層．\n山を高くしてもこの層はほぼ同じ（右図）"),
             ("限界と今後", "2 次元で山を回り込めない\n→ 格子の確認，低い山，3 次元")]
    y = 400
    for head, body in items:
        check_item(s, 130, y, head, body, w=980)
        y += 210
    prof = crop(fig("03_ridge/results/ridge_profiles.png"), (900, 70, 1800, 900), "v12_prof.png")
    fit_picture(s, prof, 1150, 350, 620, 500)
    caption(s, 1120, 845, 700, "山の向こう側の浮力 𝑏/𝑏★ の高さ分布．上面から 𝑧/𝐻 ≈ −0.1 までの層で 4 本がほぼ重なる", h=80, align=PP_ALIGN.CENTER)



def s_time(prs):
    s = content_slide(prs, "付録 A7　無次元時間と計算時間", "想定質問：t* は秒？ → 無次元時間．t* = t/√(Lx/b*)．\n例：Lx = 1 m，b* = 0.01 m/s² なら基準時間 10 s，t* = 100 は 1000 s．", number=False, label="A7")
    equation(s, 108, 150, 800, 150, r"t^{*} = \frac{t}{\sqrt{L_x / b^{*}}}", fs=56, align="left")
    text(s, 108, 320, 800, 220, ["秒ではなく，単位のない時間", "基準時間 √(𝐿_{𝑥}/𝑏★)：浮力で流れが立ち上がる時間の目安",
                                 "拡散時間 𝐻^{2}/𝜅 ≈ 3500（Ra = 10^{8}）"], fs=30, bullet=True, spacing=1.4)
    rows = [["計算", "終了 𝑡*", "平均区間 𝑡*"],
            ["公式例の再現", "40", "20〜40"],
            ["Ra スイープ", "100", "50〜100"],
            ["海嶺（4 条件）", "2500", "2000〜2500"],
            ["流れなし（Nu の分母）", "3000", "最終値"]]
    table(s, 960, 170, rows, [380, 200, 270], fs=30, row_h=80)
    text(s, 960, 600, 850, 120, ["海嶺：拡散時間の約 0.7 倍．熱輸送は最後の 500 で変化 0.3 % 以下",
                                 "Ra スイープは短く，途中の値（暫定）"], fs=28, bullet=True, spacing=1.35)
    keyline(s, "例：𝐿_{𝑥} = 1 m，𝑏★ = 0.01 m/s² なら基準時間 10 s，𝑡* = 100 は 1000 s", y=760)

def main_v4(prs, a):
    s_title(prs)
    s_problem(prs)
    s_intro(prs)
    s_mechanism(prs)
    s_equations(prs)
    s_nu_rule(prs)
    s_domain(prs)
    s_ridge_model(prs)
    s_result_ra(prs)
    if a.movie:
        s_movie(prs, a.movie, title="海嶺の高さと流れの発達", number=True, label=None,
                cap="動画　左上 ℎ/𝐻 = 0，右上 0.25，左下 0.5，右下 0.75．浮力 𝑏/𝑏★（色）と流線（白線），𝑡* = 0〜300，Ra = 10^{8}",
                notes=NOTES["main_movie"], maxw=1100, maxh=560)
    s_result_fields(prs)
    s_ridge_numbers(prs)
    s_conclusion(prs)
    total = COUNT[0]
    s_refs(prs)
    s_appendix(prs)
    s_validation(prs)
    s_boundary_layer(prs)
    s_numerics(prs)
    s_build(prs, title="付録 A5　コードの構成", number=False, label="A5")
    s_scaling(prs, title="付録 A6　1/5 乗則の導出", number=False, label="A6")
    s_time(prs)
    return total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--movie", default=None, help="付録 A1 に埋め込む mp4")
    ap.add_argument("--main-movie", default=None, help="本編（海嶺の時間平均場の前）に入れる比較動画の mp4")
    ap.add_argument("--gallery-movies", nargs=2, default=None, help="公式例の動画（水平対流，内部潮汐）の mp4")
    ap.add_argument("--photo", default=None, help="Oceananigans.jl のページの写真")
    ap.add_argument("--author", default=None, help="表紙の氏名")
    ap.add_argument("--out", default=os.path.join(ROOT, "slides", "final_presentation.pptx"))
    a = ap.parse_args()
    if a.photo:
        OCEANANIGANS_PHOTO[0] = a.photo
    if a.author:
        AUTHOR[0] = a.author
    if a.gallery_movies:
        GALLERY_MOVIES[:] = a.gallery_movies
    prs = Presentation()
    prs.slide_width, prs.slide_height = W, H
    set_theme_fonts(prs)
    total = main_v4(prs, a)
    for tf, n in PAGES:
        add_runs(tf.paragraphs[0], f"{n} / {total}", 12, color=GRAY)
    prs.save(a.out)
    print("wrote", a.out)


# ---------- 発表者ノート（話す要点・時間の目安・想定質問・出典） ----------
NOTES = {
    'title': (
        '【0:15】\n'
        '台本：「Oceananigans という流体ソルバの公式例『水平対流』を出発点に，海底に山（海嶺）を置くと深層の流れと熱の出入りがどう変わるかを数値計算しました．」'
    ),
    'background': (
        '【0:30】\n'
        '図の見方：赤が表層の流れ，青が深層の流れ．北大西洋と南極の周りで冷えて重くなった海水が沈み（deep water formation），深層を通って世界の海に広がり，ゆっくり湧き上がって表層を戻る．\n'
        '・この循環を動かしているものの一つが，海面での温度（浮力）の水平方向の差．加熱も冷却も海面で起こる．\n'
        '・この『海面だけで温めたり冷やしたりしてできる循環』を最も単純にしたモデルが水平対流．\n'
        '出典：NASA Earth Observatory（Robert Simmon），Wikimedia Commons，パブリックドメイン．'
    ),
    'background2': (
        '【0:30】\n'
        '図の見方：茶色の地形は海水を取り除いた海底．大西洋の真ん中を南北に走る盛り上がりが大西洋中央海嶺．点線は深層循環の経路（NASA の可視化）．\n'
        '・深層の流れは海嶺や海山のある海底の上を流れる．\n'
        '・ところが水平対流の古典的な研究（Rossby 1965 など）や Oceananigans の公式例は，平らな底を仮定している．\n'
        '・そこで本研究では，公式例を再現・検証したうえで，海底に山（海嶺）を 1 つだけ足した．\n'
        '問い：(1) Nu ∝ Ra^(1/5) に従うか（計算の確認を兼ねる），(2) 海嶺の高さだけを変えたとき，深層循環・山越え流量・浮力輸送はどう変わるか．\n'
        '仮説（計算前）：低い海嶺では循環はほぼ不変，ある高さで急に弱まる．Nu は循環ほど変わらない．\n'
        '出典：NASA Goddard Space Flight Center Scientific Visualization Studio, ID 3881，パブリックドメイン．'
    ),
    'mechanism': (
        '【0:50】\n'
        '図の見方：Oceananigans 公式例（horizontal_convection.jl，Ra = 10^8）の計算．上が流速，下が浮力（温度と思ってよい）．\n'
        '・上面の浮力は b = −b*cos(2πx/Lx)：中央（x = 0）が最も冷たく重い，両端が暖かく軽い．\n'
        '・中央で冷やされた重い水が細い柱になって沈み込み（上の図の縦の濃い線），底に沿って左右に広がり，両端で上がって表層を戻る．左右に 2 つの循環セル．\n'
        '・温度が大きく変わるのは上面直下の薄い熱境界層だけ（下の図の上端の黄色い薄い層）．内部はほぼ一様で安定に成層．\n'
        '・Rayleigh–Bénard 対流（下から加熱，上から冷却）と違い，加熱と冷却が同じ高さ（海面）にあるので全体として不安定にならない．Sandström の定理：強い循環は維持されず，拡散に支えられた弱い流れになる．\n'
        '出典：Oceananigans.jl v0.110.15 公式例（MIT License）の設定で本研究が再計算（00_reproduce）．'
    ),
    'equations': (
        '【0:50】\n'
        '・Boussinesq 近似：密度の変化は小さいので，重力にかかる項（浮力 b）だけで考える．\n'
        '・式は 3 つ：運動量（加速度 = 圧力 + 浮力 + 粘性），非圧縮，浮力の移流拡散．\n'
        '・記号：u = (u, w) 速度，p 動圧（密度で割ったもの），b 浮力（温度に比例），ν 動粘性係数，κ 拡散係数．\n'
        '・境界条件：上面 b = −b*cos(2πx/Lx)，他の面は断熱．速度は不透過・free-slip（公式例と同じ）．\n'
        '・無次元化すると，解は Ra と Pr（と縦横比 Lx/H = 2）だけで決まる．Ra は『浮力で流れを起こす力』÷『粘性と拡散で止める力』．\n'
        '・Ra を変えるときは Pr = 1 を固定し，ν と κ を同時に変える：ν = √(Pr b*Lx³/Ra)，κ = √(b*Lx³/(Pr Ra))．\n'
        '出典：Oceananigans 公式例，Hughes & Griffiths (2008)．'
    ),
    'nusselt': (
        '【0:40】\n'
        '・浮力の式に b を掛けて全体で積分すると『浮力のむら（b² の積分）』の収支になる：d/dt ∫½b² dA = B − χ．上面の境界条件がむらを作り（B），拡散がむらをならす（χ = ∫κ|∇b|² dA）．移流の項は閉じた箱では消える．定常では B = χ．\n'
        '・図の見方：散逸 κ|∇b|² は上面の熱境界層と沈み込みの柱に集中している．\n'
        '・Nu は χ を『流れがない（拡散だけ）定常状態』の値で割ったもの．流れがなければ 1，流れが混ぜるほど大きい．\n'
        '・海嶺があると拡散だけの解が解析的に書けないので，同じ地形で流れを止めた計算を別に回して分母を作った．上面は海嶺に触れないので，海嶺の比較には上面からの供給 B（Nu_B = B/B_diff）も使う．\n'
        '出典：公式例と同じ演算子で χ を計算（Oceananigans v0.110.15）．'
    ),
    'scaling': (
        '【0:50】\n'
        '・上面の熱境界層（厚さ δ，水平の長さ L）の中で 2 つのつり合いを考える．\n'
        '  (1) 浮力：横から運ばれる量（移流）と縦の拡散がつり合う → U ~ κL/δ²．\n'
        '  (2) 運動量：境界層内の浮力差が静水圧で水平の圧力差 b*δ を作り，それを粘性が止める → U ~ b*δ³/(νL)．\n'
        '  (3) 2 つの U を等しいとおくと δ⁵ ~ νκL²/b*，つまり δ/L ~ Ra^(−1/5)．Nu は勾配 1/δ に比例するので Nu ~ Ra^(1/5)．\n'
        '・Ra を 10 倍にすると境界層は 0.63 倍に薄く，Nu は約 1.6 倍．\n'
        '・Rayleigh–Bénard 対流では境界層の厚さがその場の不安定で決まり Nu ~ Ra^(1/3)．水平対流は境界層が水平の長さ L に縛られるので増え方が遅い．\n'
        '出典：Rossby (1965)；Hughes & Griffiths (2008) の総説．'
    ),
    'conditions': (
        '【1:00】\n'
        '・Oceananigans.jl v0.110.15（Julia 1.10）．NonhydrostaticModel ＋ BuoyancyTracer，5 次 WENO，3 段 Runge–Kutta，CFL 0.7 で時間刻みを自動調整．公式例をそのまま使い，自分のコードは最小限．\n'
        '・海嶺は ImmersedBoundaryGrid ＋ GridFittedBottom（公式例 internal_tide.jl と同じ書き方），形は z_b = −H + h exp[−(x−x0)²/2σ²]，σ = 0.1H．圧力は共役勾配法（FFT を前処理）．山なしで FFT と同じ Nu（8.1090）を確認．\n'
        '・海嶺の位置：中央は沈み込みの真下で左右対称のまま『塞ぐ』効果が測れないので，沈み込みと右の壁の中間 x0 = Lx/4 に置いた（計算前に決めた）．左セルは比較対象．\n'
        '・海嶺は拡散時間 H²/κ ≈ 3500 の 0.7 倍の t* = 2500 まで回し，最後の 500 で平均．Nu は定常，Ψ はまだ 2〜5 % 減少中（暫定）．\n'
        '・Ra = 10^6 は拡散の CFL を 0.2 に制限（制限なしでは発散）．\n'
        '・計算機：MacBook Air（Apple M2，8 コア，8 GB）の CPU．海嶺の長時間計算は Apple M5（16 GB）．実行時間：Ra スイープ 2〜3.5 分/本，海嶺 9〜17 分/本．\n'
        '出典：02_ra_sweep/README.md，03_ridge/README.md．'
    ),
    'result_ra': (
        '【0:50】\n'
        '図の見方：両対数．青丸が Nu（公式例の式，128×64），黒線がその最小二乗直線，灰色の破線が傾き 1/5．赤の菱形が Ra = 10^9 を 256×128 で計算した値．\n'
        '・Nu = 3.42，5.08，7.09，12.0（Ra = 10^6〜10^9，128×64）．Ra = 10^9 は 256×128 で 17.2．\n'
        '・傾きはどの点を使うかで変わる：128×64 の 4 点で 0.178，Ra = 10^9 を 256×128 の値に替えると 0.225，Ra ≤ 10^8 の 3 点だけだと 0.158．\n'
        '・Ra = 10^9 は格子を 2 倍にすると Nu が 4 割増える → 128×64 では境界層を解像できていない．\n'
        '・t* = 100 は拡散時間の数 % で，完全な定常ではない（暫定値）．\n'
        '言い方：『1/5 と一致した』とは言わず，『1/5 前後．ただし解像度に敏感』と言う．\n'
        '出典：02_ra_sweep/results/ra_sweep/summary.csv（傾きは再計算して確認）．'
    ),
    'result_fields': (
        '【0:50】\n'
        '図の見方：上から h/H = 0，0.25，0.5，0.75．色は浮力（暗いほど重い），白線は流線（実線は右の渦で反時計回り，破線は左の渦で時計回り，線が混むほど速い）．灰色が海嶺．\n'
        '・h = 0：中央の沈み込みを挟んで左右対称な 2 つのセル．\n'
        '・海嶺があると，右のセルは沈み込みと海嶺の間に閉じ込められ，流線がほとんど海嶺を越えない．海嶺の右側（下流側）はほとんど流れない．\n'
        '・予想と違った点：海嶺のない左のセルも変わり，海嶺のふもとまで広がる．\n'
        '想定質問：t* = 2500 で定常？ → 浮力輸送は定常（窓内の変化 0.3 % 以下）．循環強度は窓内でまだ 2〜5 % 減っているが，4 条件がほぼ同じ割合で減るので h = 0 との比はほとんど変わらない．\n'
        '（立ち上がりの動画は付録 A1）'
    ),
    'result_metrics': (
        '【0:50】\n'
        '図の見方：横軸が海嶺の高さ．青が海嶺のある右側，橙が海嶺のない左側．\n'
        '・山越え流量 Q（左下）は h/H = 0.25 で既に h = 0 の約 1/4（0.25，0.23，0.23）になり，それより高くしてもほとんど変わらない．\n'
        '・右セルの循環強度 Ψ（右上）は 0.73 → 0.60 → 0.61 倍．左セルも 0.87〜0.92 倍に弱まる．\n'
        '・上面から入る浮力の量 B は 2 % しか変わらない．Nu（左上）が増えて見えるのは，分母（同じ地形の拡散だけの値）が海嶺で小さくなるため（h/H = 0.75 で 0.91 倍）．\n'
        '・海嶺の両側の深層の浮力差（右下）は高さとともに増えるが，最大でも b* の 1 %．\n'
        '仮説との比較：『Nu は Ψ ほど変わらない』は支持．『ある高さで急に塞がる』は，急変が h/H < 0.25 にあるらしく今の 4 条件では見えていない．\n'
        '出典：03_ridge/README.md，03_ridge/results/ridge_summary.toml（Apple M5 での暫定計算）．'
    ),
    'summary': (
        '【0:40】\n'
        '・数字は 3 つに絞って言う：傾き 1/5 前後，山越え流量 1/4，浮力供給 2 %．\n'
        '・仮説との比較：Nu が Ψ ほど変わらない点は支持．急変する高さは h/H < 0.25 にある可能性．\n'
        '・解釈（推論，未検証）：沈み込んだ重い水は底に沿う薄い流れなので，その厚さより高い山で止まる．浮力輸送は上面の境界層で決まる．\n'
        '・限界：2 次元なので水は山を回り込めず，塞ぐ効果を強めに見ている可能性．回転もない．\n'
        '・今後：低い海嶺（h/H = 0.05〜0.2），解像度 256×128 と t* = 6000 までの定常確認，Ra スイープの定常値，3 次元化・回転・加熱分布．\n'
        '台本：「まとめです．Nu は Ra の 1/5 乗前後で増え，道具が正しく使えていることを確認しました．海嶺は高さ 0.25 で山越えの流量を約 1/4 にしますが，海面からの熱の供給は 2 % しか変わりません．今後は低い山，解像度，3 次元化を調べます．ご清聴ありがとうございました．」'
    ),
    'refs': (
        '（読み上げない．質問時に出典を示す）'
    ),
    'validation': (
        '出典：00_reproduce/results/*_checks.toml，01_validation/，03_ridge/README.md，03_ridge/results/ridge_summary.toml．'
    ),
    'movie': (
        '立ち上がり（t* = 0〜300）．中央で沈んだ重い水が底を広がり，海嶺のふもとで止められて折り返す．'
        '立ち上がりは渦が多いが，t* ≈ 1500 以降は渦が消えて滑らかな定常の循環になる．\n'
        '動画：scripts/movie_ridge.jl（128×64，保存間隔 Δt* = 2，151 コマ，15 fps）．'
    ),
    'main_movie': (
        '【0:20】\n左右（または上下）で平らな底と海嶺ありを比べる．中央で沈んだ重い水が底を広がり，海嶺のふもとで止められて折り返す点を見る．\n'
        '動画の作成条件は slides/README.md に記録．'
    ),
    'oceananigans': (
        '【0:30】\n'
        '台本：「今回は Julia のオープンソースの流体ソルバ Oceananigans を使いました．海洋の流れを有限体積法で計算するコードで，CPU でも GPU でも動きます．格子，境界条件，モデルを部品として組み立てて使います．地形を格子に埋め込む機能もあり，今回の海嶺はこれで作りました．」\n'
        '想定質問：なぜ Oceananigans？ → 課題のテーマで，公式例が検証済み．自分のコードを最小限にでき，地形の機能もそろっている．\n'
        '想定質問：有限体積法とは？ → 領域を小さな箱に分け，箱の境目を通る量（流束）の出入りで中身を更新する方法．出た分は必ず隣に入るので熱や質量が保存される．差分法・有限要素法と並ぶ代表的な離散化手法で，流体ではよく使われる（付録 A4）．'
    ),
    'gallery': (
        '【0:30】\n'
        '台本：「Oceananigans には，1 次元の拡散から全球の循環まで多くの公式例があります．1 次元拡散は授業で扱った拡散方程式そのものです．今回はこの中の『水平対流』を出発点にし，『海山による内部潮汐』の例にある地形の書き方を組み合わせて，海底に山を置いた水平対流に発展させました．」\n'
        '出典：Oceananigans Documentation の Examples（名前は和訳）．'
    ),
    'problem': (
        '【0:40】\n'
        '台本：「現実の海では，高緯度で冷えた重い水が沈み，深層を通って世界中に広がります（左）．この流れを動かしているのは海面での温度差で，その一番単純なモデルが水平対流です．一方，深層の流れの下には大西洋中央海嶺のような海底の山があります（右）．公式例を含め，水平対流の古典的な研究は平らな底を仮定しています．そこで，海嶺の高さを変えると，深層の循環と海面での熱の出入りがどう変わるかを調べました．」\n'
        '仮説（計算前）：低い山では循環はほぼ不変，ある高さを超えると急に弱まる．熱の出入り（Nu）は循環ほど変わらない．\n'
        '出典：NASA Earth Observatory（R. Simmon），NASA GSFC SVS ID 3881，ともにパブリックドメイン．'
    ),
    'domain': (
        '【0:40】\n'
        '台本：「計算領域は横 2，深さ 1 の 2 次元の箱です．長さは深さ H，浮力は上面の振れ幅 b* を基準にした無次元の量です．上面に cos 型の浮力分布を固定し，中央を冷たく，両端を暖かくしました．熱が出入りするのは上面だけで，他の面は断熱です．この箱を 128 × 64 の格子に分けて計算しました．」\n'
        '想定質問：単位は？ → 無次元．Ra が同じなら大きさによらず同じ形の流れ（相似則）．実際の海なら b* ≈ gαΔT ≈ 0.04 m/s² 程度．\n'
        '想定質問：値を固定とは？ → ディリクレ条件．上面の b は計算の最初から最後まで cos の形のまま．その下の水の温度は流れで変わる．\n'
        '想定質問：free-slip？ → 壁を通り抜けないが壁に沿っては滑ってよい条件（公式例と同じ）．'
    ),
    'build': (
        '【0:30】\n'
        '台本：「コードは 6 つの部品の組み立てです．格子，境界条件，Ra から決まる粘性と拡散，モデル，時間の進め方，出力です．自分で決めたのは格子・境界条件・Ra・地形だけで，方程式を解く部分は Oceananigans が用意しています．」\n'
        '想定質問：NonhydrostaticModel とは？ → 鉛直の運動方程式も近似せずに解くモデル．大規模な海洋では圧力を上の水の重さで済ませる静水圧近似を使うが，今回は中央で沈む細い流れ（沈み込み）が主役なので近似しない．\n'
        '想定質問：WENO，RK3，CFL？ → 付録 A4．\n'
        '出典：公式例 horizontal_convection.jl（MIT）．'
    ),
    'ridge_model': (
        '【0:40】\n'
        '台本：「海嶺は，Oceananigans の ImmersedBoundaryGrid という機能で作りました．格子にガウス型の山を埋め込み，山より下のセルを固体として扱います．固体のセルは速度が 0 で，山の表面は断熱です．山は中央ではなく，右の底を這う流れの通り道 x0 = Lx/4 に置きました．中央だと沈み込みの真下で左右対称になり，塞ぐ効果が見えないためです．山のない左側が同じ計算の中の比較対象になります．変えたのは山の高さだけです．」\n'
        '想定質問：階段状でよいか？ → GridFittedBottom はセル単位で固体にするので階段状．斜面は約 6 セルで表せる．PartialCellBottom（セルの一部を固体）との比較は今後．\n'
        '想定質問：CG とは？ → 圧力の方程式を解く反復法（共役勾配法）．FFT は長方形専用で山があると不正確なので，公式に用意された CG を使った．山なしで FFT と同じ Nu を確認（付録 A2）．\n'
        '想定質問：位置は結果を見て決めた？ → 計算前に対称性から決めた．'
    ),
    'workflow': (
        '【0:30】\n'
        '台本：「計算は 4 段階で進めました．まず公式例を再現し，計算が正しいかを検証しました．次に Ra を 10^6 から 10^9 まで変えて，理論の 1/5 乗則が再現できるかを確かめました．ここまでが道具の確認で，その上で本題の海嶺の計算を行いました．」\n'
        '想定質問：Ra スイープの意味は？ → この道具と設定で教科書の法則が再現できるかの確認．再現できれば，その上に足した海嶺の結果も信用できる．\n'
        '想定質問：t* = 2500 で定常？ → 拡散時間 H²/κ ≈ 3500 の 0.7 倍．Nu は窓内の変化 0.3 % 以下で定常．循環はまだ 2〜5 % 減少中だが 4 条件で同じ割合なので比はほぼ不変．'
    ),
    'discussion': (
        '【0:40】\n'
        '台本：「1 つ目，海嶺は深層の流れを大きく止めますが，海面での熱の出入りはほとんど変えません．熱の出入りは上面の薄い境界層で決まり，海底の山はそこから遠いためと考えられます．2 つ目，仮説の『ある高さで急に塞がる』は，0 から 0.25 の間にあるらしく，今回の 4 条件では見えませんでした．底を這う重い水の層が薄いので低い山でも止まる，と推論しています．3 つ目，2 次元なので水が山を回り込めず，塞ぐ効果を強めに見ている可能性があります．」\n'
        '想定質問：海嶺は意味がない？ → 深層水の通り道は大きく変わる．変わらないのは海面での熱の出入り．実海洋では南極の底層水が大西洋中央海嶺の隙間（断裂帯）を通って東側へ流れる．\n'
        '想定質問：山を上面まで高くしたら？（未計算・推論）→ 右側は仕切られた別の箱になり，暖かい上面しかないので循環はほぼ止まる．'
    ),
    'bl': (
        '境界層：上面のすぐ下で温度が急に変わる薄い水の層（セルの境目や壁のことではない）．厚さは Ra^(−1/5) で薄くなる．\n'
        '128 × 64 では Ra = 10^9 の境界層（δ/H ≈ 0.03）の中にセルが約 2 個しか入らず，急な勾配を表せない．256 × 128 にすると約 4 個．size=(128, 64) を (256, 128) に変えるだけだが，計算時間は数倍．\n'
        '図の曲線は模式図（厚さ δ は 02_ra_sweep の測定値）．'
    ),
    'numerics': (
        '質問に応じて開く．本編では「有限体積法・非静水圧モデル」とだけ言う．\n'
        'CFL 数：1 ステップで流れがセル何個分進むか．1 を超えると計算が壊れるので 0.7 に抑えた．Ra = 10^6 は拡散の CFL も 0.2 に制限．'
    ),
}

# ---------- 台本（v4，約 8 分 30 秒）．NOTES の先頭に入れる ----------
SCRIPT = [
    ("title", "0:15", "Oceananigans.jl を用いた水平対流における海底地形の影響について発表します。"),
    ("problem", "0:35", "深層循環は、高緯度の海域で冷却され高密度となった海水が沈み込むことで駆動されます（左）。この海面での加熱と冷却による循環を最も単純化した系が、水平対流です。一方、深層流の経路には大西洋中央海嶺などの海底地形が存在します（右）。本発表では、海底地形の高さを変えたときに、深層の循環と海面を通した熱輸送がどう変わるかを調べました。"),
    ("v4_intro", "0:40", "計算には、Julia で実装されたオープンソースの流体ソルバ Oceananigans.jl を用いました。左は公式例の水平対流で、横軸が水平位置、縦軸が深さです。上から流速、浮力、渦度、浮力の散逸率で、中央での沈み込みと、上面直下に集中する温度勾配が再現されています。この設定を出発点としました。右は海山上の内部潮汐の例で、ここから海底地形を与える手法を借用しました。"),
    ("mechanism", "0:45", "水平対流は、上面のみに水平方向に変化する温度を与えたときに生じる対流です。本計算では上面の浮力を、中央が低温、両端が高温となる余弦分布に固定しました。浮力 b は温度に比例し、低温の水ほど密度が大きく重くなります。その結果、中央で高密度水が沈み込み、底面に沿って両側へ広がり、側壁付近で上昇する、左右一対の循環が形成されます。加熱と冷却がともに上面で行われるため、温度勾配は上面直下の薄い層、すなわち熱境界層に集中します。"),
    ("equations", "0:40", "支配方程式は、ブシネスク近似を用いた非圧縮性流体の運動量保存式、質量保存式、および浮力の移流拡散方程式です。運動量保存式には浮力が鉛直方向の体積力として入り、浮力は流れで移流され、拡散係数 κ で拡散します。この系を支配するのがレイリー数 Ra とプラントル数 Pr です。レイリー数は、浮力による駆動と、粘性および熱拡散による散逸の比です。プラントル数は動粘性係数と熱拡散係数の比で、公式例と同じく Pr=1 としました。"),
    ("v4_nu", "0:40", "結果の比較にはヌッセルト数 Nu を用います。流れがある場合の熱輸送を、同じ領域で流れがない純粋な拡散の場合の熱輸送で割った量で、本計算では熱輸送の指標として浮力分散の散逸率 χ を用いました。流れがなければ Nu は1です。Ra が大きいほど熱境界層が薄くなり、理論的には Nu は Ra の5分の1乗に比例します。この関係の再現を、計算の検証に用いました。"),
    ("domain", "0:40", "計算領域は、横が深さの2倍の2次元領域で、長さを深さ H、浮力を b スターで無次元化しています。上面に先ほどの浮力分布を与え、側面と底面は断熱、かつフリースリップ条件としました。フリースリップは、壁を貫く速度をゼロとし、壁に沿う方向の摩擦応力をゼロとする条件です。格子は 128 × 64 です。"),
    ("ridge_model", "0:40", "海底地形は、Oceananigans の埋め込み境界法で導入しました。ガウス型の地形を与え、その下にある格子セルを固体として扱います。地形は中央ではなく、右側の深層流の経路上に置きました。中央に置くと左右対称となり、流れを遮る効果を評価できないためです。Ra は公式例と同じ10の8乗とし、地形の高さを水深の 0、0.25、0.5、0.75 倍の4通りに変えました。"),
    ("result_ra", "0:35", "地形の結果の前に、計算の妥当性を確認しました。公式例を再現した後、Ra のみを変えた計算を行いました。両対数で求めた傾きは約 0.18 で、用いる点により 0.16 から 0.23 となり、理論値 0.2 と整合します。ただし10の9乗では格子解像度が不足しており、細かい格子で Nu が変化しました。本題の計算は10の8乗で行っています。"),
    ("main_movie", "0:35", "ここから地形の効果です。流れが発達していく様子で、左上が地形なし、右上、左下、右下の順に地形が高くなります。地形がない場合は、中央で沈み込んだ高密度水が底面に沿って広がり、左右対称な一対の循環が形成されます。地形がある場合は、高密度水が地形の手前で遮られて折り返し、右側の循環が地形との間に閉じ込められていきます。"),
    ("result_fields", "0:25", "時間平均した場です。色は浮力、白線は流線で、実線と点線は循環の向きの違いを表します。地形の下流側では、ほとんど流れが生じていません。"),
    ("v4_numbers", "0:45", "定量的に比較します。表の値は、すべて地形なしの場合に対する比です。地形の頂上を越える流量は、高さ 0.25 ですでに約4分の1まで減少し、それ以上高くしてもほとんど変化しませんでした。右側の循環の強さも約 0.6 倍に弱まります。一方、上面を通した熱輸送は 1.02 倍で、ほとんど変化しませんでした。"),
    ("v4_conclusion", "0:50", "まとめです。海嶺は深層の流れを大きく遮りますが、海面を通した熱輸送はほとんど変えません。右図は地形の下流側における浮力の鉛直分布で、地形の高さによらず、上面直下の熱境界層の分布はほぼ一致しています。地形が遮ったのは深層の流れであり、熱境界層はほとんど影響を受けなかったと考えられます。ただし2次元計算では流体が地形を回り込めないため、遮る効果は過大評価の可能性があります。今後は、格子解像度の確認、より低い地形、3次元計算での検証を行いたいと考えています。以上です。"),
]
_extra = {
    "equations": "想定質問：(u·∇)u と各項 → 左から速度の時間変化，流れが自分の勢いを運ぶ項（慣性），圧力（p は圧力/ρ0），浮力，粘性．\n想定質問：Ra の長さは？ → 公式例の定義に合わせ横幅 Lx．\n想定質問：なぜ長さが 3 乗？ → b* [m/s²]×L³ / (ν κ [m⁴/s²]) で単位が消える組み合わせが L³．深さ H で定義すると Lx=2H なので 1/8 倍（1.25×10^7）．\n想定質問：(u·∇)u は？ → 流れが自分の勢いを運ぶ項（慣性）．Ra が大きいと効いてくる．\n想定質問：p は？ → 圧力を基準密度 ρ0 で割ったもの．\n",
    "result_fields": "想定質問：白線は？ → 流れ関数 ψ の等値線．線に沿って水が流れ，線の間隔が狭いほど速い．循環の強さ = ψ の最大値．\n",
    "result_ra": "想定質問：青以外の点は？ → 黄色の四角は自前の定義で計算した Nu（確認用，約 1 割高い），赤は 256×128．",
    "v4_intro": "想定質問：なぜ Ra = 10^8？ → 公式例の値．ここから地形だけを変えた．\n想定質問：なぜ Oceananigans？ → 課題のテーマ．公式例が検証済みで，自分のコードを最小限にでき，地形の機能もある．",
    "v4_nu": "想定質問：流れを止めた熱輸送はどう出した？ → 平らな底は解析解．山ありは流れが起きない設定（浮力の効果を切る）で拡散だけの計算を t=3000 まで回した．山なしで試すと解析解の 0.999 倍．\n想定質問：Nu の正確な定義 → 浮力の散逸 χ = ∫κ|∇b|²dA を，同じ形で流れを止めた計算の値で割ったもの（公式例と同じ）．定常では上面から入る量と等しい．導出は付録 A6．",
    "v4_numbers": "想定質問：1.02 は Nu と同じ？ → 上面から入る熱の量そのもの（＝Nu の分子）．Nu はそれを流れなしの値で割ったもので，山があると分母が変わるので，分子そのものを山なしと比べた．\n想定質問：グラフの Nu が増えて見えるのは？ → 分母（同じ地形で流れを止めた値）が山で小さくなるため．だから熱は上面から入る量そのもので比べた（1.02 倍）．\n想定質問：海嶺は気候に関係ない？ → 深層水の通り道と，深い所の冷たい水の溜まり方は変わる．変わらないのは海面での熱の出入りだけ．\n想定質問：なぜ 0.25 で下げ止まる？（推論）→ 沈んだ水は底に沿った薄い層で流れるので，その層より高い山ならほぼ止まり，それ以上高くしても変わらない．2 次元で回り込めないことも効く．h=0.25 の流量は平均区間内でまだ減少中．\n想定質問：定常？ → t* = 2500（拡散時間の約 0.7 倍）．熱は 0.3 % 以内で定常．循環はまだ 2〜5 % 減少中だが 4 条件とも同じ割合なので比はほぼ不変．",
    "v4_conclusion": "想定質問：急に塞がる高さは？ → 0〜0.25 の間にあるらしいが，4 条件では見えない．低い山（0.05〜0.2）の計算が次の一手．",
}
for _k, _t, _body in SCRIPT:
    _old = NOTES.get(_k, "")
    _old = "\n".join(l for l in _old.split("\n") if not l.startswith("台本：") and not l.startswith("【"))
    NOTES[_k] = f"【台本 {_t}】\n{_body}\n\n" + (_extra.get(_k, "") + "\n" if _k in _extra else "") + _old


if __name__ == "__main__":
    main()
