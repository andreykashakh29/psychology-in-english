"""Картинка к уроку.

Порядок: Gemini (если есть GEMINI_API_KEY) -> Cloudflare Workers AI (если есть
CF_ACCOUNT_ID и CF_API_TOKEN) -> красивая обложка-карточка, нарисованная локально.
Карточка работает всегда и бесплатно, поэтому пост без картинки не останется.
"""
import base64
import json
import os
import random
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).parent
FONTS = HERE / "fonts"
STYLE = ("flat editorial illustration, soft warm pastel palette, minimal shapes, "
         "gentle grain texture, calm and thoughtful mood, square composition, "
         "absolutely no text, no letters, no words, no logos")


def _post_json(url, payload, headers):
    req = urllib.request.Request(url, json.dumps(payload).encode(),
                                 {"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def gemini(prompt):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None
    model = os.environ.get("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    data = _post_json(url, {"contents": [{"parts": [{"text": f"{prompt}. {STYLE}"}]}]},
                      {"x-goog-api-key": key})
    for part in data["candidates"][0]["content"]["parts"]:
        inline = part.get("inlineData") or part.get("inline_data")
        if inline:
            return base64.b64decode(inline["data"])
    raise RuntimeError("Gemini не вернул картинку")


def cloudflare(prompt):
    acc, tok = os.environ.get("CF_ACCOUNT_ID"), os.environ.get("CF_API_TOKEN")
    if not (acc and tok):
        return None
    url = f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/@cf/black-forest-labs/flux-1-schnell"
    data = _post_json(url, {"prompt": f"{prompt}. {STYLE}", "steps": 8},
                      {"Authorization": f"Bearer {tok}"})
    return base64.b64decode(data["result"]["image"])


def _wrap(draw, text, font, width):
    words, lines, line = text.split(), [], ""
    for w in words:
        test = f"{line} {w}".strip()
        if draw.textlength(test, font=font) <= width:
            line = test
        else:
            lines.append(line)
            line = w
    lines.append(line)
    return lines


PALETTES = [((46, 64, 120), (122, 92, 170)), ((22, 98, 112), (78, 160, 140)),
            ((150, 70, 80), (220, 140, 100)), ((40, 60, 90), (60, 130, 170)),
            ((90, 60, 120), (200, 110, 150))]


def card(lesson):
    """Обложка 1080×1080: градиент, круги, номер урока, заголовок EN и RU."""
    S = 1080
    rnd = random.Random(lesson["id"])
    top, bottom = PALETTES[lesson["id"] % len(PALETTES)]
    img = Image.new("RGB", (S, S))
    px = img.load()
    for y in range(S):
        t = y / S
        c = tuple(int(top[i] * (1 - t) + bottom[i] * t) for i in range(3))
        for x in range(S):
            px[x, y] = c
    glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    g = ImageDraw.Draw(glow)
    for _ in range(6):
        r = rnd.randint(120, 320)
        cx, cy = rnd.randint(0, S), rnd.randint(0, S)
        g.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255, rnd.randint(18, 40)))
    img = Image.alpha_composite(img.convert("RGBA"), glow.filter(ImageFilter.GaussianBlur(30))).convert("RGB")

    d = ImageDraw.Draw(img)
    bold = lambda s: ImageFont.truetype(str(FONTS / "DejaVuSans-Bold.ttf"), s)
    reg = lambda s: ImageFont.truetype(str(FONTS / "DejaVuSans.ttf"), s)
    white, soft = (255, 255, 255), (235, 235, 245)
    m = 90
    d.text((m, 110), f"LESSON {lesson['id']:02d}", font=bold(34), fill=soft)
    d.text((m, 160), lesson.get("topic", "").upper(), font=reg(28), fill=soft)
    size = 92
    lines = _wrap(d, lesson["title"], bold(size), S - 2 * m)
    while len(lines) > 3:
        size -= 8
        lines = _wrap(d, lesson["title"], bold(size), S - 2 * m)
    y = 400
    for ln in lines:
        d.text((m, y), ln, font=bold(size), fill=white)
        y += int(size * 1.15)
    d.rectangle([m, y + 30, m + 120, y + 38], fill=white)
    for ln in _wrap(d, lesson.get("title_ru", ""), reg(44), S - 2 * m):
        d.text((m, y + 70), ln, font=reg(44), fill=soft)
        y += 56
    d.text((m, S - 130), "Psychology in English", font=bold(32), fill=white)
    d.text((m, S - 85), "психология + английский · 5 минут в день", font=reg(26), fill=soft)
    return img


def make_image(lesson, out_path):
    """Сохраняет картинку в out_path и возвращает название источника."""
    prompt = lesson.get("image_prompt") or lesson["title"]
    for name, fn in (("gemini", gemini), ("cloudflare", cloudflare)):
        try:
            data = fn(prompt)
            if data:
                out_path.write_bytes(data)
                Image.open(out_path).convert("RGB").save(out_path, "JPEG", quality=90)
                return name
        except Exception as exc:  # следующий источник
            print(f"{name}: не получилось ({exc})")
    card(lesson).save(out_path, "JPEG", quality=92)
    return "card"
