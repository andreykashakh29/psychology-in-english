"""Робот-автопостер. Запускается раз в день (GitHub Actions).

PRO-канал каждый день: картинка с заголовком -> урок на английском -> полный перевод
(в сворачиваемой цитате). Бесплатный канал по Пн/Ср/Пт: картинка + тизер.
Воскресенье: PDF-конспект недели в PRO. Когда уроки кончаются — предупреждение админу.

Переменные: BOT_TOKEN, FREE_CHANNEL, PRO_CHANNEL, ADMIN_CHAT_ID (необязательно),
для картинок — GEMINI_API_KEY или CF_ACCOUNT_ID + CF_API_TOKEN (необязательно).
"""
import html
import json
import os
import sys
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).parent
# Платные уроки лежат в отдельном приватном репозитории; Actions кладёт его в папку из COURSE_DIR
CONTENT = Path(os.environ.get("COURSE_DIR") or HERE)
IMAGES = HERE / "images"
ALMATY = timezone(timedelta(hours=5))
TOKEN = os.environ["BOT_TOKEN"]
FREE = os.environ["FREE_CHANNEL"]
PRO = os.environ["PRO_CHANNEL"]
ADMIN = os.environ.get("ADMIN_CHAT_ID", "")
PREVIEW = os.environ.get("PREVIEW") == "true" and ADMIN  # пробный пост только админу
if PREVIEW:
    PRO = FREE = ADMIN
API = f"https://api.telegram.org/bot{TOKEN}"
WARN_LEFT = 5
LIMIT = 3900       # лимит Telegram 4096 знаков, оставляем запас
CAPTION = 1000     # лимит подписи к фото 1024
e = html.escape


def call(method, data):
    body = urllib.parse.urlencode(data).encode()
    with urllib.request.urlopen(f"{API}/{method}", body, timeout=30) as r:
        return json.load(r)


def send_text(chat, text):
    return call("sendMessage", {"chat_id": chat, "text": text, "parse_mode": "HTML",
                                "disable_web_page_preview": "true"})


def upload(method, field, chat, path, caption, mime):
    boundary = uuid.uuid4().hex
    parts = []
    for name, value in (("chat_id", chat), ("caption", caption), ("parse_mode", "HTML")):
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
    parts.append(
        f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; filename="{path.name}"\r\n'
        f"Content-Type: {mime}\r\n\r\n".encode() + path.read_bytes() + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    req = urllib.request.Request(f"{API}/{method}", b"".join(parts),
                                 {"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def paras(text):
    return "\n\n".join(e(p.strip()) for p in text.split("\n\n") if p.strip())


def caption(l):
    hook = f"\n\n{e(l['hook'])}" if l.get("hook") else ""
    hook_ru = f"\n<i>{e(l['hook_ru'])}</i>" if l.get("hook_ru") else ""
    return (f"📘 <b>Lesson {l['id']}: {e(l['title'])}</b>\n<i>{e(l['title_ru'])}</i>"
            f"{hook}{hook_ru}\n\n👇 Урок и перевод — ниже")[:CAPTION]


def lesson_blocks(l):
    """Части урока по порядку; потом они плотно упаковываются в сообщения."""
    words = "\n".join(f"• <b>{e(en)}</b> — {e(ru)}" for en, ru in l["words"])
    blocks = [
        f"🇬🇧 <b>{e(l['title'])}</b>\n\n{paras(l['text'])}",
        f"🔑 <b>Key words</b>\n{words}",
        f"💬 <i>{e(l['example'])}</i>",
        f"❓ <b>Check yourself:</b> {e(l['question'])}\n<tg-spoiler>{e(l['answer'])}</tg-spoiler>",
    ]
    if l.get("text_ru"):
        ru = paras(l["text_ru"])
        extra = []
        if l.get("example_ru"):
            extra.append(f"💬 {e(l['example_ru'])}")
        if l.get("question_ru"):
            extra.append(f"❓ {e(l['question_ru'])}")
        if l.get("answer_ru"):
            extra.append(f"✅ {e(l['answer_ru'])}")
        tail = ("\n\n" + "\n".join(extra)) if extra else ""
        blocks.append(f"🇷🇺 <b>Перевод</b>\n<blockquote expandable>{ru}{tail}</blockquote>")
    return blocks


def pack(blocks):
    msgs, cur = [], ""
    for b in blocks:
        if cur and len(cur) + 2 + len(b) > LIMIT:
            msgs.append(cur)
            cur = b
        else:
            cur = f"{cur}\n\n{b}" if cur else b
    if cur:
        msgs.append(cur)
    return msgs


def main():
    lessons_path = CONTENT / "lessons.json"
    if not lessons_path.exists():
        if ADMIN:
            send_text(ADMIN, "⚠️ Не найден lessons.json: проверь приватный репозиторий с уроками и ключ CONTENT_DEPLOY_KEY")
        raise SystemExit(f"Нет файла {lessons_path}")
    lessons = json.loads(lessons_path.read_text(encoding="utf-8"))
    state_path = HERE / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    i = state["next"]

    if i >= len(lessons):
        if ADMIN:
            send_text(ADMIN, "⚠️ Очередь уроков пуста — добавь новые в lessons.json")
        print("Очередь пуста")
        return

    lesson = lessons[i]
    today = datetime.now(ALMATY)

    IMAGES.mkdir(exist_ok=True)
    img = IMAGES / f"lesson-{lesson['id']:03d}.jpg"
    if not img.exists():
        from images import make_image
        print("Картинка:", make_image(lesson, img))

    upload("sendPhoto", "photo", PRO, img, caption(lesson), "image/jpeg")
    for msg in pack(lesson_blocks(lesson)):
        send_text(PRO, msg)

    if today.weekday() in (0, 2, 4):  # Пн, Ср, Пт
        upload("sendPhoto", "photo", FREE, img, e(lesson["teaser"])[:CAPTION], "image/jpeg")

    if today.weekday() == 6:  # воскресенье — недельный PDF
        from build_pdf import build
        week = lessons[max(0, i - 6): i + 1]
        out = HERE / f"week-{week[0]['id']}-{week[-1]['id']}.pdf"
        build(week, f"Lessons {week[0]['id']}–{week[-1]['id']}", out)
        upload("sendDocument", "document", PRO, out, "📎 Конспект недели — сохрани или распечатай",
               "application/pdf")
        out.unlink()

    if PREVIEW:
        print(f"Предпросмотр урока {lesson['id']} отправлен админу")
        return

    state["next"] = i + 1
    state_path.write_text(json.dumps(state), encoding="utf-8")

    left = len(lessons) - state["next"]
    if ADMIN and left <= WARN_LEFT:
        send_text(ADMIN, f"⏳ В очереди осталось уроков: {left}. Пора сгенерировать следующие.")
    print(f"Опубликован урок {lesson['id']}, осталось {left}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        raise
