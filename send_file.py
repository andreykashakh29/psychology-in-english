"""Отправить файл из репозитория в канал (и при желании закрепить).

  python send_file.py --path promo/free-3-lessons.pdf --chat free --caption-file promo/welcome.txt --pin
"""
import argparse
import json
import os
from pathlib import Path

from autopost import upload, call

ap = argparse.ArgumentParser()
ap.add_argument("--path", required=True)
ap.add_argument("--chat", choices=["free", "pro"], default="free")
ap.add_argument("--caption-file", default="")
ap.add_argument("--pin", action="store_true")
a = ap.parse_args()

chat = os.environ["FREE_CHANNEL"] if a.chat == "free" else os.environ["PRO_CHANNEL"]
caption = Path(a.caption_file).read_text(encoding="utf-8").strip() if a.caption_file else ""
path = Path(a.path)
if not path.exists():  # платные файлы (книги) лежат в приватном репозитории
    path = Path(os.environ.get("COURSE_DIR") or ".") / a.path
res = upload("sendDocument", "document", chat, path, caption[:1000], "application/pdf")
print(json.dumps({"ok": res.get("ok")}))
if a.pin and res.get("ok"):
    print(call("pinChatMessage", {"chat_id": chat, "message_id": res["result"]["message_id"],
                                  "disable_notification": "true"}))
