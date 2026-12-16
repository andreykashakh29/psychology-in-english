"""Сборка тетради для магазина: обложка, содержание, уроки с картинками, ответы.

  python build_book.py --from 6 --to 25 --title "Book 1" --subtitle "Foundations and methods" --out book-1.pdf

Недостающие картинки генерируются через images.make_image (Cloudflare/Gemini/обложка).
"""
import argparse
import json
import os
from pathlib import Path

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (CondPageBreak, Image, KeepTogether, NextPageTemplate,
                                PageBreak, PageTemplate, Paragraph, Spacer, Table,
                                TableStyle, BaseDocTemplate, Frame)

HERE = Path(__file__).parent
CONTENT = Path(os.environ.get("COURSE_DIR") or HERE)  # приватные уроки
IMAGES = HERE / "images"
FONTS = HERE / "fonts"
NAVY = colors.HexColor("#2E3F78")
ACCENT = colors.HexColor("#7A5CAA")
SOFT = colors.HexColor("#F1EEF8")
GREY = colors.HexColor("#666666")

pdfmetrics.registerFont(TTFont("Body", str(FONTS / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("Body-Bold", str(FONTS / "DejaVuSans-Bold.ttf")))
from reportlab.pdfbase.pdfmetrics import registerFontFamily
registerFontFamily("Body", normal="Body", bold="Body-Bold", italic="Body", boldItalic="Body-Bold")

P = lambda name, **kw: ParagraphStyle(name, fontName=kw.pop("font", "Body"), **kw)
S = {
    "h1": P("h1", font="Body-Bold", fontSize=20, leading=25, textColor=NAVY),
    "ru": P("ru", fontSize=12, leading=16, textColor=GREY),
    "tag": P("tag", fontSize=9, leading=12, textColor=ACCENT),
    "h2": P("h2", font="Body-Bold", fontSize=11.5, leading=16, textColor=NAVY, spaceBefore=8, spaceAfter=3),
    "body": P("body", fontSize=10.5, leading=15.5),
    "rubody": P("rubody", fontSize=9.5, leading=13.5, textColor=colors.HexColor("#444444")),
    "small": P("small", fontSize=9, leading=12, textColor=GREY),
    "toc": P("toc", fontSize=10.5, leading=17),
    "center": P("center", fontSize=11, leading=16, alignment=TA_CENTER, textColor=GREY),
}


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def ensure_images(lessons):
    from images import make_image
    IMAGES.mkdir(exist_ok=True)
    for l in lessons:
        p = IMAGES / f"lesson-{l['id']:03d}.jpg"
        if not p.exists():
            print(l["id"], make_image(l, p))


def cover(lessons, out):
    """Обложка 1240×1754 (A4 при 150 dpi): мозаика 2×2 из иллюстраций."""
    W, H = 1240, 1754
    img = PILImage.new("RGB", (W, H), (46, 63, 120))
    pics = [IMAGES / f"lesson-{l['id']:03d}.jpg" for l in lessons]
    pics = [p for p in pics if p.exists()][:4]
    s = W // 2
    for i, p in enumerate(pics):
        tile = PILImage.open(p).convert("RGB").resize((s, s))
        img.paste(tile, ((i % 2) * s, (i // 2) * s))
    img.save(out, "JPEG", quality=90)


def build(lessons, title, subtitle, out_path):
    tmp_cover = HERE / "_cover.jpg"
    cover(lessons, tmp_cover)

    def on_cover(c, doc):
        w, h = A4
        c.drawImage(str(tmp_cover), 0, h - w * (1240 / 1240), width=w, height=w)
        c.setFillColor(NAVY)
        c.rect(0, 0, w, h - w, fill=1, stroke=0)
        c.setFillColor(colors.white)
        c.setFont("Body-Bold", 34)
        c.drawString(20 * mm, (h - w) - 30 * mm, "Psychology in English")
        c.setFont("Body-Bold", 22)
        c.drawString(20 * mm, (h - w) - 45 * mm, title)
        c.setFont("Body", 13)
        c.drawString(20 * mm, (h - w) - 56 * mm, subtitle)
        c.setFont("Body", 11)
        c.drawString(20 * mm, 18 * mm,
                     f"{len(lessons)} lessons · B1–B2 · English + Russian translation · answers")

    def on_page(c, doc):
        w, h = A4
        c.setStrokeColor(NAVY)
        c.setLineWidth(1.2)
        c.line(18 * mm, h - 13 * mm, w - 18 * mm, h - 13 * mm)
        c.setFont("Body", 8.5)
        c.setFillColor(GREY)
        c.drawString(18 * mm, 10 * mm, f"Psychology in English · {title}")
        c.drawRightString(w - 18 * mm, 10 * mm, str(doc.page))

    doc = BaseDocTemplate(str(out_path), pagesize=A4, title=f"Psychology in English — {title}",
                          leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=16 * mm)
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="f")
    doc.addPageTemplates([PageTemplate(id="cover", frames=[frame], onPage=on_cover),
                          PageTemplate(id="page", frames=[frame], onPage=on_page)])

    story = [NextPageTemplate("page"), PageBreak()]
    # Как пользоваться
    story += [Paragraph("How to use this book · Как работать с тетрадью", S["h1"]), Spacer(1, 4 * mm)]
    for line in [
        "1. Read the lesson in English first. Underline words you don't know.",
        "2. Study the key words, then read the text again.",
        "3. Answer the question in writing — in English.",
        "4. Only now read the Russian translation and check yourself.",
        "5. Check your answer at the end of the book.",
        "",
        "1. Сначала прочитайте урок на английском и подчеркните незнакомые слова.",
        "2. Изучите ключевые слова и перечитайте текст.",
        "3. Письменно ответьте на вопрос — по‑английски.",
        "4. Только потом прочитайте перевод и проверьте себя.",
        "5. Сверьтесь с ответами в конце тетради.",
    ]:
        story.append(Paragraph(esc(line) or "&nbsp;", S["body"]))
    story += [PageBreak(), Paragraph("Contents · Содержание", S["h1"]), Spacer(1, 3 * mm)]
    for i, l in enumerate(lessons, 1):
        story.append(Paragraph(f"<b>{i:02d}.</b> {esc(l['title'])} — <font color='#666666'>{esc(l['title_ru'])}</font>", S["toc"]))

    for i, l in enumerate(lessons, 1):
        story += [PageBreak(),
                  Paragraph(f"LESSON {i:02d} · {esc(l.get('topic', '')).upper()}", S["tag"]),
                  Spacer(1, 1.5 * mm), Paragraph(esc(l["title"]), S["h1"]),
                  Paragraph(esc(l["title_ru"]), S["ru"]), Spacer(1, 4 * mm)]
        img = IMAGES / f"lesson-{l['id']:03d}.jpg"
        hook = Paragraph(f"<i>{esc(l.get('hook', ''))}</i>", S["body"])
        if img.exists():
            t = Table([[Image(str(img), 62 * mm, 62 * mm), hook]], colWidths=[66 * mm, None])
            t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
            story.append(t)
        story.append(Spacer(1, 3 * mm))
        for p in l["text"].split("\n\n"):
            story += [Paragraph(esc(p.strip()), S["body"]), Spacer(1, 2 * mm)]
        rows = [[Paragraph(f"<b>{esc(en)}</b>", S["body"]), Paragraph(esc(ru), S["body"])] for en, ru in l["words"]]
        wt = Table(rows, colWidths=[62 * mm, None])
        wt.setStyle(TableStyle([("ROWBACKGROUNDS", (0, 0), (-1, -1), [SOFT, colors.white]),
                                ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
        story += [KeepTogether([Paragraph("Key words", S["h2"]), wt]),
                  Paragraph("Example", S["h2"]), Paragraph(f"<i>{esc(l['example'])}</i>", S["body"]),
                  KeepTogether([Paragraph("Your turn", S["h2"]), Paragraph(esc(l["question"]), S["body"]),
                                Spacer(1, 6 * mm), Paragraph("_" * 86, S["small"]), Spacer(1, 6 * mm),
                                Paragraph("_" * 86, S["small"])])]
        story += [CondPageBreak(40 * mm), Paragraph("Перевод", S["h2"])]
        for p in l["text_ru"].split("\n\n"):
            story += [Paragraph(esc(p.strip()), S["rubody"]), Spacer(1, 1.5 * mm)]
        story.append(Paragraph(f"<i>{esc(l.get('example_ru', ''))}</i>", S["rubody"]))

    story += [PageBreak(), Paragraph("Answers · Ответы", S["h1"]), Spacer(1, 4 * mm)]
    for i, l in enumerate(lessons, 1):
        story += [Paragraph(f"<b>{i:02d}. {esc(l['title'])}</b>", S["body"]),
                  Paragraph(f"{esc(l['answer'])} <font color='#666666'>— {esc(l.get('answer_ru', ''))}</font>", S["body"]),
                  Spacer(1, 2.5 * mm)]
    story += [PageBreak(), Paragraph("My new words · Мои новые слова", S["h1"]), Spacer(1, 4 * mm)]
    story += [Paragraph("_" * 86, S["small"]) for _ in range(28)]

    doc.build(story)
    tmp_cover.unlink(missing_ok=True)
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
    lessons = [l for l in json.loads((CONTENT / "lessons.json").read_text(encoding="utf-8"))
               if a.first <= l["id"] <= a.last]
    if not a.no_gen:
        ensure_images(lessons)
    build(lessons, a.title, a.subtitle, a.out)
    print("Готово:", a.out)


if __name__ == "__main__":
    main()
