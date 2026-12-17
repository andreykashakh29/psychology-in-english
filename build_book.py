"""Сборка тетради для магазина: обложка, содержание, уроки с картинками, ответы.

  python build_book.py --from 6 --to 25 --title "Book 1" --subtitle "Foundations and methods" --out book-1.pdf

Недостающие картинки генерируются через images.make_image (Cloudflare/Gemini/обложка).
"""
import argparse
import json
import tempfile
from pathlib import Path

from PIL import Image as PILImage, ImageDraw
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, CondPageBreak, Flowable, Frame, Image,
                                KeepTogether, NextPageTemplate, PageBreak, PageTemplate,
                                Paragraph, Spacer, Table, TableStyle)
from reportlab.platypus.tableofcontents import TableOfContents

HERE = Path(__file__).parent
IMAGES = HERE / "images"
FONTS = HERE / "fonts"

# Палитра: глубокий синий, фиолетовый и тёплый коралл (под пастельные иллюстрации)
NAVY = colors.HexColor("#26335F")
VIOLET = colors.HexColor("#7A5CAA")
CORAL = colors.HexColor("#EE8A6A")
SOFT = colors.HexColor("#F3F0FA")
CREAM = colors.HexColor("#FBF6EF")
MINT = colors.HexColor("#EAF5F0")
INK = colors.HexColor("#22252E")
GREY = colors.HexColor("#6E6A78")
LINE = colors.HexColor("#D9D3E6")

pdfmetrics.registerFont(TTFont("Body", str(FONTS / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("Body-Bold", str(FONTS / "DejaVuSans-Bold.ttf")))
registerFontFamily("Body", normal="Body", bold="Body-Bold", italic="Body", boldItalic="Body-Bold")

P = lambda name, **kw: ParagraphStyle(name, fontName=kw.pop("font", "Body"), textColor=kw.pop("textColor", INK), **kw)
S = {
    "h1": P("h1", font="Body-Bold", fontSize=21, leading=26, textColor=NAVY),
    "lead": P("lead", fontSize=10.5, leading=15, textColor=GREY),
    "h2": P("h2", font="Body-Bold", fontSize=9, leading=12, textColor=VIOLET, spaceBefore=9, spaceAfter=4),
    "body": P("body", fontSize=10.5, leading=16),
    "hook": P("hook", font="Body-Bold", fontSize=12.5, leading=18, textColor=NAVY),
    "hookru": P("hookru", fontSize=9.5, leading=13.5, textColor=GREY),
    "quote": P("quote", fontSize=10.5, leading=15.5, textColor=NAVY),
    "rubody": P("rubody", fontSize=9.3, leading=13.6, textColor=colors.HexColor("#4A4655")),
    "small": P("small", fontSize=8.8, leading=12, textColor=GREY),
    "word": P("word", font="Body-Bold", fontSize=10, leading=13, textColor=NAVY),
    "wordru": P("wordru", fontSize=9, leading=12, textColor=GREY),
    "step": P("step", fontSize=10.5, leading=15),
    "center": P("center", fontSize=11, leading=16, alignment=TA_CENTER, textColor=GREY),
    "toc": P("toc", fontSize=10.5, leading=19, textColor=INK),
}

TMP = Path(tempfile.mkdtemp(prefix="book-"))


def esc(t):
    return str(t or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def ensure_images(lessons):
    from images import make_image
    IMAGES.mkdir(exist_ok=True)
    for l in lessons:
        p = IMAGES / f"lesson-{l['id']:03d}.jpg"
        if not p.exists():
            print(l["id"], make_image(l, p))


def rounded(src, radius=0.08, size=900):
    """Картинка со скруглёнными углами (PNG с прозрачностью)."""
    out = TMP / (Path(src).stem + f"-r{size}.png")
    if not out.exists():
        im = PILImage.open(src).convert("RGB")
        side = min(im.size)
        im = im.crop(((im.width - side) // 2, (im.height - side) // 2,
                      (im.width + side) // 2, (im.height + side) // 2)).resize((size, size))
        mask = PILImage.new("L", (size, size), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, size - 1, size - 1), int(size * radius), fill=255)
        im.putalpha(mask)
        im.save(out)
    return str(out)


def grad_rect(c, x, y, w, h, r, c1, c2, horizontal=True):
    c.saveState()
    p = c.beginPath()
    p.roundRect(x, y, w, h, r)
    c.clipPath(p, stroke=0, fill=0)
    if horizontal:
        c.linearGradient(x, y, x + w, y, (c1, c2), extend=True)
    else:
        c.linearGradient(x, y + h, x, y, (c1, c2), extend=True)
    c.restoreState()


class Band(Flowable):
    """Шапка урока: градиентная плашка с номером, темой и названием."""

    def __init__(self, no, topic, title, title_ru):
        super().__init__()
        self.no, self.topic, self.title, self.title_ru = no, topic, title, title_ru
        self.key = f"lesson-{no}"

    def wrap(self, aw, ah):
        self.w = aw
        self.pt = Paragraph(esc(self.title), P("bt", font="Body-Bold", fontSize=19, leading=23, textColor=colors.white))
        self.pr = Paragraph(esc(self.title_ru), P("br", fontSize=10.5, leading=14, textColor=colors.HexColor("#E7E1F5")))
        tw = aw - 44 * mm
        self.ht = self.pt.wrap(tw, ah)[1]
        self.hr = self.pr.wrap(tw, ah)[1]
        self.h = max(34 * mm, self.ht + self.hr + 20 * mm)
        return aw, self.h

    def draw(self):
        c = self.canv
        grad_rect(c, 0, 0, self.w, self.h, 5 * mm, NAVY, VIOLET)
        c.saveState()
        c.setFillColor(colors.Color(1, 1, 1, alpha=0.07))
        c.circle(self.w - 8 * mm, self.h - 2 * mm, 22 * mm, fill=1, stroke=0)
        c.circle(self.w - 30 * mm, -6 * mm, 14 * mm, fill=1, stroke=0)
        # номер урока
        c.setFillAlpha(1)
        c.setFillColor(colors.white)
        c.setFont("Body-Bold", 30)
        c.drawCentredString(17 * mm, self.h - 19 * mm, f"{self.no:02d}")
        c.setFont("Body", 7)
        c.drawCentredString(17 * mm, self.h - 24 * mm, "LESSON")
        c.setStrokeColor(colors.Color(1, 1, 1, alpha=0.35))
        c.line(33 * mm, 6 * mm, 33 * mm, self.h - 6 * mm)
        # тема-чип
        topic = self.topic.upper()[:48]
        c.setFont("Body-Bold", 7.2)
        tw = c.stringWidth(topic, "Body-Bold", 7.2) + 6 * mm
        c.setFillColor(CORAL)
        c.roundRect(38 * mm, self.h - 10.5 * mm, tw, 5.2 * mm, 2.6 * mm, fill=1, stroke=0)
        c.setFillColor(colors.white)
        c.drawString(41 * mm, self.h - 8.9 * mm, topic)
        c.restoreState()
        self.pt.drawOn(c, 38 * mm, self.h - 13 * mm - self.ht)
        self.pr.drawOn(c, 38 * mm, self.h - 14.5 * mm - self.ht - self.hr)


class Lines(Flowable):
    """Линейки для письменного ответа."""

    def __init__(self, n=3, gap=8 * mm):
        super().__init__()
        self.n, self.gap = n, gap

    def wrap(self, aw, ah):
        self.w = aw
        return aw, self.n * self.gap

    def draw(self):
        c = self.canv
        c.setStrokeColor(LINE)
        c.setDash(1, 2)
        for i in range(self.n):
            c.line(0, i * self.gap + 1, self.w, i * self.gap + 1)


class Dot(Flowable):
    """Номер в цветном кружке."""

    def __init__(self, text, color=VIOLET, d=8 * mm):
        super().__init__()
        self.text, self.color, self.d = text, color, d

    def wrap(self, aw, ah):
        return self.d, self.d

    def draw(self):
        c = self.canv
        c.setFillColor(self.color)
        c.circle(self.d / 2, self.d / 2, self.d / 2, fill=1, stroke=0)
        c.setFillColor(colors.white)
        c.setFont("Body-Bold", self.d * 0.42)
        c.drawCentredString(self.d / 2, self.d / 2 - self.d * 0.15, self.text)


def panel(rows, bg, stripe=None, widths=None, pad=9):
    t = Table(rows, colWidths=widths, cornerRadii=[3 * mm] * 4)
    st = [("BACKGROUND", (0, 0), (-1, -1), bg), ("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("LEFTPADDING", (0, 0), (-1, -1), pad), ("RIGHTPADDING", (0, 0), (-1, -1), pad),
          ("TOPPADDING", (0, 0), (-1, -1), pad - 2), ("BOTTOMPADDING", (0, 0), (-1, -1), pad - 1)]
    if stripe is not None:
        st.append(("LINEBEFORE", (0, 0), (0, -1), 3, stripe))
    t.setStyle(TableStyle(st))
    return t


def word_grid(words, width):
    cells = [[Paragraph(esc(en), S["word"]), Paragraph(esc(ru), S["wordru"])] for en, ru in words]
    rows = []
    for i in range(0, len(cells), 2):
        pair = cells[i:i + 2]
        rows.append(pair + [[""]] * (2 - len(pair)))
    t = Table(rows, colWidths=[width / 2] * 2, cornerRadii=[3 * mm] * 4)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), SOFT),
                           ("INNERGRID", (0, 0), (-1, -1), 2.5, colors.white),
                           ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("LEFTPADDING", (0, 0), (-1, -1), 9), ("TOPPADDING", (0, 0), (-1, -1), 6),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    return t


class Doc(BaseDocTemplate):
    def afterFlowable(self, f):
        if isinstance(f, Band):
            self.canv.bookmarkPage(f.key)
            self.canv.addOutlineEntry(f"{f.no:02d}. {f.title}", f.key, 0)
            self.notify("TOCEntry", (0, f"<b>{f.no:02d}</b>&nbsp;&nbsp;{esc(f.title)} "
                                        f"<font color='#6E6A78'>· {esc(f.title_ru)}</font>", self.page, f.key))


def cover_art(lessons):
    pics = [IMAGES / f"lesson-{l['id']:03d}.jpg" for l in lessons]
    return [p for p in pics if p.exists()]


def build(lessons, title, subtitle, out_path):
    pics = cover_art(lessons)

    def on_cover(c, doc):
        w, h = A4
        grad_rect(c, 0, 0, w, h, 0, NAVY, VIOLET, horizontal=False)
        c.saveState()
        c.setFillColor(colors.Color(1, 1, 1, alpha=0.06))
        c.circle(w * 0.92, h * 0.86, 70 * mm, fill=1, stroke=0)
        c.circle(w * 0.05, h * 0.30, 45 * mm, fill=1, stroke=0)
        c.setFillColor(colors.Color(0.93, 0.54, 0.42, alpha=0.9))
        c.circle(w * 0.80, h * 0.47, 9 * mm, fill=1, stroke=0)
        c.restoreState()
        if pics:
            s = 118 * mm
            x, y = (w - s) / 2, h - s - 30 * mm
            c.setFillColor(colors.Color(1, 1, 1, alpha=0.18))
            c.roundRect(x - 3 * mm, y - 3 * mm, s + 6 * mm, s + 6 * mm, 9 * mm, fill=1, stroke=0)
            c.setFillAlpha(1)
            c.drawImage(rounded(pics[0], 0.07), x, y, s, s, mask="auto")
            ts = 30 * mm
            for i, p in enumerate(pics[1:4]):
                tx = w / 2 - 1.5 * ts - 5 * mm + i * (ts + 5 * mm)
                c.drawImage(rounded(p, 0.12, 400), tx, 26 * mm, ts, ts, mask="auto")
        c.setFillColor(CORAL)
        c.setFont("Body-Bold", 10)
        c.drawString(22 * mm, 112 * mm, "P S Y C H O L O G Y   I N   E N G L I S H")
        c.setFillColor(colors.white)
        c.setFont("Body-Bold", 40)
        c.drawString(21 * mm, 95 * mm, title)
        c.setFont("Body", 14)
        c.setFillColor(colors.HexColor("#E3DDF3"))
        c.drawString(22 * mm, 84 * mm, subtitle)
        chips = [f"{len(lessons)} lessons", "B1–B2", "English + перевод", "answers"]
        x = 22 * mm
        c.setFont("Body-Bold", 8.5)
        for t in chips:
            tw = c.stringWidth(t, "Body-Bold", 8.5) + 8 * mm
            c.setFillColor(colors.Color(1, 1, 1, alpha=0.16))
            c.roundRect(x, 68 * mm, tw, 7 * mm, 3.5 * mm, fill=1, stroke=0)
            c.setFillColor(colors.white)
            c.drawString(x + 4 * mm, 70.4 * mm, t)
            x += tw + 3 * mm

    def on_page(c, doc):
        w, h = A4
        grad_rect(c, 0, h - 5 * mm, w, 5 * mm, 0, NAVY, CORAL)
        c.setFont("Body", 8)
        c.setFillColor(GREY)
        c.drawString(18 * mm, 10.5 * mm, f"Psychology in English · {title}")
        c.setFillColor(SOFT)
        c.circle(w - 21 * mm, 11.5 * mm, 4.2 * mm, fill=1, stroke=0)
        c.setFillColor(VIOLET)
        c.setFont("Body-Bold", 8.5)
        c.drawCentredString(w - 21 * mm, 10.4 * mm, str(doc.page))

    doc = Doc(str(out_path), pagesize=A4, title=f"Psychology in English — {title}",
              author="Psychology in English",
              leftMargin=18 * mm, rightMargin=18 * mm, topMargin=17 * mm, bottomMargin=20 * mm)
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="f")
    doc.addPageTemplates([PageTemplate(id="cover", frames=[frame], onPage=on_cover),
                          PageTemplate(id="page", frames=[frame], onPage=on_page)])
    W = doc.width

    story = [NextPageTemplate("page"), PageBreak()]
    # Как работать с тетрадью
    story += [Paragraph("How to use this book", S["h1"]),
              Paragraph("Как работать с тетрадью", S["lead"]), Spacer(1, 7 * mm)]
    steps = [("Read the lesson in English first. Underline words you don't know.",
              "Сначала прочитайте урок на английском и подчеркните незнакомые слова."),
             ("Study the key words, then read the text again.", "Изучите ключевые слова и перечитайте текст."),
             ("Answer the question in writing — in English.", "Письменно ответьте на вопрос по‑английски."),
             ("Only now read the Russian translation and check yourself.",
              "Только потом прочитайте перевод и проверьте себя."),
             ("Check your answer at the end of the book.", "Сверьтесь с ответами в конце тетради.")]
    rows = [[Dot(str(i), [VIOLET, CORAL][i % 2]),
             [Paragraph(esc(en), S["step"]), Paragraph(esc(ru), S["small"])]] for i, (en, ru) in enumerate(steps, 1)]
    t = Table(rows, colWidths=[13 * mm, None])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
                           ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    story += [t, Spacer(1, 6 * mm),
              panel([[Paragraph("<b>Tip.</b> One lesson a day takes 20–30 minutes. "
                                "Say the key words out loud: you remember them faster.<br/>"
                                "<font color='#6E6A78'>Один урок в день — 20–30 минут. "
                                "Проговаривайте ключевые слова вслух: так они запоминаются быстрее.</font>",
                                S["body"])]], CREAM, CORAL)]

    toc = TableOfContents(dotsMinLevel=0)
    toc.levelStyles = [P("toc0", fontSize=9.6, leading=12.5, leftIndent=0, firstLineIndent=0,
                         rightIndent=10 * mm, spaceBefore=2, textColor=INK)]
    story += [PageBreak(), Paragraph("Contents", S["h1"]), Paragraph("Содержание", S["lead"]),
              Spacer(1, 5 * mm), toc]

    for i, l in enumerate(lessons, 1):
        story += [PageBreak(), Band(i, l.get("topic", ""), l["title"], l["title_ru"]), Spacer(1, 5 * mm)]
        img = IMAGES / f"lesson-{l['id']:03d}.jpg"
        hook = [Paragraph(esc(l.get("hook", "")), S["hook"])]
        if l.get("hook_ru"):
            hook += [Spacer(1, 2 * mm), Paragraph(esc(l["hook_ru"]), S["hookru"])]
        if img.exists():
            ht = Table([[Image(rounded(img), 52 * mm, 52 * mm), hook]], colWidths=[57 * mm, None])
            ht.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
            story.append(ht)
        else:
            story += hook
        story.append(Spacer(1, 4 * mm))
        for p in l["text"].split("\n\n"):
            story += [Paragraph(esc(p.strip()), S["body"]), Spacer(1, 2.2 * mm)]
        story += [KeepTogether([Paragraph("KEY WORDS · КЛЮЧЕВЫЕ СЛОВА", S["h2"]), word_grid(l["words"], W)])]
        ex = [Paragraph(f"“{esc(l['example'])}”", S["quote"])]
        if l.get("example_ru"):
            ex.append(Paragraph(esc(l["example_ru"]), S["small"]))
        story += [KeepTogether([Paragraph("EXAMPLE · ПРИМЕР", S["h2"]), panel([[ex]], SOFT, VIOLET)])]
        q = [Paragraph(f"<b>{esc(l['question'])}</b>", S["body"])]
        if l.get("question_ru"):
            q.append(Paragraph(esc(l["question_ru"]), S["small"]))
        q += [Spacer(1, 4 * mm), Lines(3)]
        story += [KeepTogether([Paragraph("YOUR TURN · ВАШ ОТВЕТ", S["h2"]), panel([[q]], CREAM, CORAL)])]
        story += [CondPageBreak(45 * mm), Paragraph("ПЕРЕВОД", S["h2"])]
        tr = []
        for p in l["text_ru"].split("\n\n"):
            tr += [Paragraph(esc(p.strip()), S["rubody"]), Spacer(1, 1.5 * mm)]
        story.append(panel([[tr]], colors.HexColor("#F7F6F9"), None, pad=10))

    story += [PageBreak(), Paragraph("Answers", S["h1"]), Paragraph("Ответы", S["lead"]), Spacer(1, 5 * mm)]
    for i, l in enumerate(lessons, 1):
        body = [Paragraph(f"<b>{esc(l['title'])}</b>", S["body"]),
                Paragraph(esc(l["answer"]), S["body"])]
        if l.get("answer_ru"):
            body.append(Paragraph(esc(l["answer_ru"]), S["small"]))
        row = Table([[Dot(f"{i:02d}", [VIOLET, CORAL][i % 2], 9 * mm), body]], colWidths=[14 * mm, None])
        row.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                 ("BOTTOMPADDING", (0, 0), (-1, -1), 7), ("LINEBELOW", (1, 0), (1, 0), 0.5, LINE)]))
        story.append(KeepTogether(row))

    story += [PageBreak(), Paragraph("My new words", S["h1"]), Paragraph("Мои новые слова", S["lead"]),
              Spacer(1, 6 * mm)]
    rows = [[Paragraph("<b>English</b>", S["small"]), Paragraph("<b>Русский</b>", S["small"])]] + [["", ""]] * 24
    t = Table(rows, colWidths=[W / 2] * 2, rowHeights=[7 * mm] + [9 * mm] * 24)
    t.setStyle(TableStyle([("LINEBELOW", (0, 1), (-1, -1), 0.6, LINE), ("LINEBEFORE", (1, 0), (1, -1), 0.6, LINE),
                           ("BACKGROUND", (0, 0), (-1, 0), SOFT)]))
    story.append(t)

    doc.multiBuild(story)
    return out_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="first", type=int, required=True)
    ap.add_argument("--to", dest="last", type=int, required=True)
    ap.add_argument("--title", default="Book 1")
    ap.add_argument("--subtitle", default="")
    ap.add_argument("--out", default="book.pdf")
    ap.add_argument("--no-gen", action="store_true", help="не генерировать недостающие картинки")
    a = ap.parse_args()
    lessons = [l for l in json.loads((HERE / "lessons.json").read_text(encoding="utf-8"))
               if a.first <= l["id"] <= a.last]
    if not a.no_gen:
        ensure_images(lessons)
    build(lessons, a.title, a.subtitle, a.out)
    print("Готово:", a.out)


if __name__ == "__main__":
    main()
