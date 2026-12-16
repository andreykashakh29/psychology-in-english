"""Сборщик PDF из lessons.json.

Примеры:
  python build_pdf.py --from 1 --to 7 --title "Week 1" --out week-1.pdf
  python build_pdf.py --from 1 --to 30 --title "30 Cognitive Biases" --out biases.pdf
"""
import argparse
import json
import os
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image, PageBreak, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

HERE = Path(__file__).parent
CONTENT = Path(os.environ.get("COURSE_DIR") or HERE)  # приватные уроки
FONTS = HERE / "fonts"
ACCENT = colors.HexColor("#3B5BA9")
SOFT = colors.HexColor("#EEF2FA")

pdfmetrics.registerFont(TTFont("Body", str(FONTS / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("Body-Bold", str(FONTS / "DejaVuSans-Bold.ttf")))

S = {
    "cover": ParagraphStyle("cover", fontName="Body-Bold", fontSize=30, leading=36,
                            alignment=TA_CENTER, textColor=ACCENT),
    "sub": ParagraphStyle("sub", fontName="Body", fontSize=14, leading=20,
                          alignment=TA_CENTER, textColor=colors.HexColor("#555555")),
    "h1": ParagraphStyle("h1", fontName="Body-Bold", fontSize=20, leading=26, textColor=ACCENT),
    "h2": ParagraphStyle("h2", fontName="Body-Bold", fontSize=12.5, leading=18,
                         spaceBefore=10, spaceAfter=4),
    "ru": ParagraphStyle("ru", fontName="Body", fontSize=12, leading=16,
                         textColor=colors.HexColor("#666666")),
    "body": ParagraphStyle("body", fontName="Body", fontSize=11.5, leading=17),
    "ru_body": ParagraphStyle("ru_body", fontName="Body", fontSize=10, leading=14.5,
                              textColor=colors.HexColor("#444444")),
    "small": ParagraphStyle("small", fontName="Body", fontSize=10, leading=14,
                            textColor=colors.HexColor("#777777")),
}


def esc(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def lesson_page(lesson):
    story = [
        Paragraph(f"Lesson {lesson['id']} · {esc(lesson['topic'])}", S["small"]),
        Spacer(1, 2 * mm),
        Paragraph(esc(lesson["title"]), S["h1"]),
        Paragraph(esc(lesson["title_ru"]), S["ru"]),
        Spacer(1, 5 * mm),
    ]
    img = HERE / "images" / f"lesson-{lesson['id']:03d}.jpg"
    if img.exists():
        story += [Image(str(img), width=55 * mm, height=55 * mm), Spacer(1, 4 * mm)]
    for p in lesson["text"].split("\n\n"):
        story += [Paragraph(esc(p.strip()), S["body"]), Spacer(1, 2 * mm)]
    story.append(Paragraph("Key words", S["h2"]))
    rows = [[Paragraph(f"<b>{esc(en)}</b>", S["body"]), Paragraph(esc(ru), S["body"])]
            for en, ru in lesson["words"]]
    table = Table(rows, colWidths=[60 * mm, 100 * mm])
    table.setStyle(TableStyle([
        ("ROWBACKGROUNDS", (0, 0), (-1, -1), [SOFT, colors.white]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story += [
        table,
        Paragraph("Example", S["h2"]),
        Paragraph(f"<i>{esc(lesson['example'])}</i>", S["body"]),
        Paragraph("Check yourself", S["h2"]),
        Paragraph(esc(lesson["question"]), S["body"]),
        Spacer(1, 4 * mm),
        Paragraph("_" * 70, S["small"]),
        Spacer(1, 4 * mm),
        Paragraph("_" * 70, S["small"]),
    ]
    if lesson.get("text_ru"):
        story.append(Paragraph("Перевод", S["h2"]))
        for p in lesson["text_ru"].split("\n\n"):
            story += [Paragraph(esc(p.strip()), S["ru_body"]), Spacer(1, 1.5 * mm)]
    story.append(PageBreak())
    return story


def build(lessons, title, out_path):
    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Body", 8.5)
        canvas.setFillColor(colors.HexColor("#999999"))
        canvas.drawString(20 * mm, 12 * mm, "Psychology in English")
        canvas.drawRightString(190 * mm, 12 * mm, str(doc.page))
        canvas.restoreState()

    story = [
        Spacer(1, 70 * mm),
        Paragraph("Psychology in English", S["sub"]),
        Spacer(1, 6 * mm),
        Paragraph(esc(title), S["cover"]),
        Spacer(1, 8 * mm),
        Paragraph(f"{len(lessons)} уроков · B1–B2 · английский + русский словарь", S["sub"]),
        PageBreak(),
    ]
    for lesson in lessons:
        story += lesson_page(lesson)
    story.append(Paragraph("Answers", S["h1"]))
    story.append(Spacer(1, 4 * mm))
    for lesson in lessons:
        story.append(Paragraph(
            f"<b>{lesson['id']}. {esc(lesson['title'])}</b> — {esc(lesson['answer'])}", S["body"]))
        story.append(Spacer(1, 2 * mm))

    doc = SimpleDocTemplate(str(out_path), pagesize=A4, title=title,
                            leftMargin=20 * mm, rightMargin=20 * mm,
                            topMargin=20 * mm, bottomMargin=20 * mm)
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return out_path


def main():
    parser = argparse.ArgumentParser(description="Собрать PDF из lessons.json")
    parser.add_argument("--from", dest="first", type=int, default=1)
    parser.add_argument("--to", dest="last", type=int, default=7)
    parser.add_argument("--title", default="Weekly notes")
    parser.add_argument("--out", default="lessons.pdf")
    args = parser.parse_args()

    lessons = json.loads((CONTENT / "lessons.json").read_text(encoding="utf-8"))
    chosen = [l for l in lessons if args.first <= l["id"] <= args.last]
    if not chosen:
        raise SystemExit("Нет уроков в этом диапазоне")
    build(chosen, args.title, args.out)
    print(f"Готово: {args.out} ({len(chosen)} уроков)")


if __name__ == "__main__":
    main()
