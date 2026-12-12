# -*- coding: utf-8 -*-
"""الأمر الأول: تذكيرات.

إزاي بيشتغل؟
1. بتكتب: «فكرني بكرة 10 أشوف نتايج التحاليل».
2. البوت بيفهم الوقت (arabic.parse_when) وبيحفظ التذكير في data/reminders.json.
3. فيه خيط (thread) في الخلفية بيمر كل 20 ثانية يشوف: فيه تذكير وقته جه؟
   لو أيوه، بيبعته وبيعلّمه إنه خلص.

ليه ملف مش ذاكرة؟ عشان التذكيرات تفضل موجودة لو البوت قفل أو اللابتوب اتقفل.
"""
import os
import re
import uuid
from datetime import datetime

import arabic
import storage

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"

TRIGGERS = ("فكرني", "فكرنى", "ذكرني", "ذكرنى", "افتكرني", "افتكرنى")

HELP = (
    "اكتب: فكرني <الوقت> <اللي عايز أفتكرك بيه>\n"
    "أمثلة:\n"
    "• فكرني بكرة 10\n"
    "• فكرني بعد ساعتين أشوف المخزون\n"
    "• فكرني الساعة 5 العصر\n"
    "• فكرني الجمعة الجاية\n"
    "• فكرني بعد نص ساعة\n\n"
    "تذكيراتي: /reminders\n"
    "تلغي واحد: /cancel 2"
)


def path(cfg):
    return os.path.join(cfg["data_dir"], "reminders.json")


def load(cfg):
    return storage.load(path(cfg), [])


def save(cfg, items):
    storage.save(path(cfg), items)


def is_reminder(text_norm):
    return any(t in text_norm for t in TRIGGERS)


# كلمات الوقت: بنستخدمها عشان نشيل الوقت من نص التذكير
# («فكرني بكرة 10» تبقى مجرد تذكير، مش «بكرة 10»)
_TIME_WORDS = {
    "بكره", "النهارده", "امبارح", "بعد", "الساعه", "الصبح", "صباحا", "صباحًا",
    "العصر", "بالليل", "مساء", "مساءً", "الليل", "بليل", "الظهر", "الضهر",
    "الجمعه", "السبت", "الاحد", "الاتنين", "الثلاثاء", "الاربعاء", "الخميس",
    "الجاي", "الجيه", "الجاية", "ونص", "نص", "ربع", "الا", "الا",
    "ساعه", "ساعتين", "ساعات", "دقيقه", "دقايق", "يوم", "يومين", "ايام",
    "اسبوع", "اسبوعين", "اسابيع", "شهر", "شهرين", "شهور", "من", "الساعة",
}


def _is_time_word(token):
    if token.isdigit():
        return True
    if re.fullmatch(r"\d{1,2}:\d{1,2}", token):
        return True
    return arabic.normalize(token) in _TIME_WORDS


def clean_body(text):
    """بيشيل كلمة «فكرني» والوقت، ويسيب اللي عايز يفتكرك بيه بس.

    «فكرني بكرة 10 أجيب الشيك» ← «أجيب الشيك»
    «فكرني بكرة 10» ← فاضي (يعني تذكير من غير نص)
    """
    body = text
    for trigger in TRIGGERS:
        body = re.sub(trigger, " ", body, count=1)
    body = re.sub(r"[^\w\s:]", " ", body)
    tokens = body.split()
    for index, token in enumerate(tokens):
        if not _is_time_word(token):
            return " ".join(tokens[index:]).strip()
    return ""


def add(cfg, chat_id, text, now=None):
    """بيضيف تذكير جديد. بيرجع (التذكير، رسالة الرد)."""
    now = now or datetime.now()
    when, why = arabic.parse_when(text, now, cfg.get("default_reminder_hour", 9))
    if when is None:
        return None, "مش فاهم الوقت في الرسالة.\n\n" + HELP

    items = load(cfg)
    item = {
        "id": uuid.uuid4().hex[:8],
        "chat_id": chat_id,
        "text": clean_body(text),
        "due": when.strftime(TIME_FORMAT),
        "created": now.strftime(TIME_FORMAT),
        "done": False,
    }
    items.append(item)
    save(cfg, items)

    reply = f"تمام ✅ هفكرك {arabic.format_when(when, now)}"
    if item["text"]:
        reply += f"\n«{item['text']}»"
    reply += f"\n(رقمه في القايمة: {len(pending(cfg, chat_id))})"
    return item, reply


def pending(cfg, chat_id=None):
    items = [i for i in load(cfg) if not i.get("done")]
    if chat_id is not None:
        items = [i for i in items if str(i.get("chat_id")) == str(chat_id)]
    return sorted(items, key=lambda i: i["due"])


def list_text(cfg, chat_id=None, now=None):
    now = now or datetime.now()
    items = pending(cfg, chat_id)
    if not items:
        return "مفيش تذكيرات. اكتب: فكرني بكرة 10"
    lines = [f"تذكيراتك ({len(items)}):"]
    for number, item in enumerate(items, start=1):
        due = datetime.strptime(item["due"], TIME_FORMAT)
        lines.append(
            f"{number}. {arabic.format_when(due, now)} — {item['text'] or 'تذكير'}"
        )
    lines.append("\nتلغي واحد: /cancel رقمه")
    return "\n".join(lines)


def cancel(cfg, chat_id, number):
    items = pending(cfg, chat_id)
    try:
        number = int(str(number).strip())
    except (TypeError, ValueError):
        return "اكتب رقم التذكير، مثال: /cancel 2"
    if not 1 <= number <= len(items):
        return f"مفيش تذكير بالرقم ده. عندك {len(items)} تذكير."

    target = items[number - 1]
    all_items = load(cfg)
    for item in all_items:
        if item["id"] == target["id"]:
            item["done"] = True
            item["cancelled"] = True
    save(cfg, all_items)
    return f"شلت التذكير: {target['text'] or 'تذكير'}"


def fire_due(bot, now=None):
    """بيبعت كل التذكيرات اللي وقتها جه، وبيرجع اللي اتبعت."""
    now = now or datetime.now()
    cfg = bot.cfg
    items = load(cfg)
    sent = []
    changed = False

    for item in items:
        if item.get("done"):
            continue
        due = datetime.strptime(item["due"], TIME_FORMAT)
        if due > now:
            continue

        text = "⏰ تذكير"
        if item["text"]:
            text += f": {item['text']}"
        late_minutes = (now - due).total_seconds() / 60
        if late_minutes >= 2:
            # البوت كان مقفول وقت التذكير — نقولها بصراحة بدل ما نسكت
            text += (
                f"\n(كان المفروض {arabic.format_when(due, now)} — "
                "البوت كان مقفول أو النت كان واقع)"
            )
        bot.transport.send_text(item["chat_id"], text)
        item["done"] = True
        item["sent_at"] = now.strftime(TIME_FORMAT)
        sent.append(item)
        changed = True

    if changed:
        save(cfg, items)
    return sent


def handle(bot, chat_id, text):
    """بيتنادى من bot.py مع كل رسالة نصية. بيرجع الرد أو None."""
    norm = arabic.normalize(text)
    if not is_reminder(norm):
        return None
    _, reply = add(bot.cfg, chat_id, text)
    return reply
