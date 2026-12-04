"""Робот-автопостер. Запускается раз в день (GitHub Actions).

- Каждый день: полный урок -> PRO-канал.
- Пн, Ср, Пт: тизер -> бесплатный канал.
- Воскресенье: PDF-конспект последних 7 уроков -> PRO-канал.
- Если уроки в очереди кончаются: предупреждение админу.

Переменные окружения: BOT_TOKEN, FREE_CHANNEL, PRO_CHANNEL, ADMIN_CHAT_ID (необязательно).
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
ALMATY = timezone(timedelta(hours=5))
TOKEN = os.environ["BOT_TOKEN"]
FREE = os.environ["FREE_CHANNEL"]
PRO = os.environ["PRO_CHANNEL"]
ADMIN = os.environ.get("ADMIN_CHAT_ID", "")
API = f"https://api.telegram.org/bot{TOKEN}"
WARN_LEFT = 5  # предупредить, когда уроков осталось столько


def call(method, data):
    body = urllib.parse.urlencode(data).encode()
    with urllib.request.urlopen(f"{API}/{method}", body, timeout=30) as r:
        return json.load(r)


def send_text(chat, text):
    return call("sendMessage", {"chat_id": chat, "text": text, "parse_mode": "HTML",
                                "disable_web_page_preview": "true"})


def send_file(chat, path, caption):
    boundary = uuid.uuid4().hex
    parts = []
    for name, value in (("chat_id", chat), ("caption", caption)):
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
    parts.append(
        f'--{boundary}\r\nContent-Disposition: form-data; name="document"; filename="{path.name}"\r\n'
        f"Content-Type: application/pdf\r\n\r\n".encode() + path.read_bytes() + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    req = urllib.request.Request(f"{API}/sendDocument", b"".join(parts),
                                 {"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def format_lesson(l):
    e = html.escape
    words = "\n".join(f"• <b>{e(en)}</b> — {e(ru)}" for en, ru in l["words"])
    return (
        f"📘 <b>Lesson {l['id']}: {e(l['title'])}</b>\n<i>{e(l['title_ru'])}</i>\n\n"
        f"{e(l['text'])}\n\n🔑 <b>Key words</b>\n{words}\n\n"
        f"💬 <i>{e(l['example'])}</i>\n\n"
        f"❓ <b>Check yourself:</b> {e(l['question'])}\n\n"
        f"<tg-spoiler>{e(l['answer'])}</tg-spoiler>"
    )


def main():
    lessons = json.loads((HERE / "lessons.json").read_text(encoding="utf-8"))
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

    send_text(PRO, format_lesson(lesson))
    if today.weekday() in (0, 2, 4):  # Пн, Ср, Пт
        send_text(FREE, html.escape(lesson["teaser"]))

    if today.weekday() == 6:  # воскресенье — недельный PDF
        from build_pdf import build
        week = lessons[max(0, i - 6): i + 1]
        out = HERE / f"week-{week[0]['id']}-{week[-1]['id']}.pdf"
        build(week, f"Lessons {week[0]['id']}–{week[-1]['id']}", out)
        send_file(PRO, out, "📎 Конспект недели — сохрани или распечатай")
        out.unlink()

    state["next"] = i + 1
    state_path.write_text(json.dumps(state), encoding="utf-8")

    left = len(lessons) - state["next"]
    if ADMIN and left <= WARN_LEFT:
        send_text(ADMIN, f"⏳ В очереди осталось уроков: {left}. Пора сгенерировать следующие.")
    print(f"Опубликован урок {lesson['id']}, осталось {left}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # чтобы ошибка была видна в логах Actions
        print(f"Ошибка: {exc}", file=sys.stderr)
        raise
