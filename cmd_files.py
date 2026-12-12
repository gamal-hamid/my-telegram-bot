# -*- coding: utf-8 -*-
"""الأمر التالت: الملفات.

تبعت صورة أو مستند ← البوت بينزّله على جهازك ويحفظ اسمه في data/files.json.
بعدين تطلبه تاني بالاسم، وهو يبعتهولك.

لاحظ: البوت بيتعامل مع `bot.transport` (الوصلة)، مش مع تليجرام على طول.
كده نفس الكود هيشتغل على واتساب كمان من غير أي تعديل.
"""
import os
import re
from datetime import datetime

import storage

HELP = (
    "ابعتلي صورة أو ملف وأنا هحفظه.\n"
    "/files  تشوف اللي محفوظ\n"
    "/send <الاسم>  أبعتهولك تاني"
)


def index_path(cfg):
    return os.path.join(cfg["data_dir"], "files.json")


def folder(cfg):
    path = os.path.join(cfg["data_dir"], "files")
    os.makedirs(path, exist_ok=True)
    return path


def load(cfg):
    return storage.load(index_path(cfg), [])


def save(cfg, items):
    storage.save(index_path(cfg), items)


def safe_name(name):
    """بينضّف الاسم من الحروف اللي مش مسموحة في أسماء الملفات."""
    name = os.path.basename(str(name or "")).strip()
    name = re.sub(r'[\\/:*?"<>|]+', "_", name)
    name = name.replace(" ", "_")
    return name or "ملف"


def unique_name(cfg, name):
    existing = {item["name"] for item in load(cfg)}
    if name not in existing:
        return name
    base, ext = os.path.splitext(name)
    number = 2
    while f"{base}-{number}{ext}" in existing:
        number += 1
    return f"{base}-{number}{ext}"


def save_incoming(bot, chat_id, file_id, suggested_name, kind="document", content=None):
    """بينزّل الملف ويحفظه. بيرجع الاسم اللي اتحفظ بيه."""
    cfg = bot.cfg
    name = unique_name(cfg, safe_name(suggested_name))
    dest = os.path.join(folder(cfg), name)

    if content is not None:
        # في الاختبارات بنبعت المحتوى جاهز بدل ما ننزّل من المنصة
        with open(dest, "wb") as f:
            f.write(content)
    else:
        bot.transport.download(file_id, dest)

    size = os.path.getsize(dest) if os.path.exists(dest) else 0
    items = load(cfg)
    items.append(
        {
            "name": name,
            "kind": kind,
            "file_id": file_id,
            "size": size,
            "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "chat_id": chat_id,
        }
    )
    save(cfg, items)
    return name


def list_text(cfg, limit=20):
    items = load(cfg)
    if not items:
        return "مفيش ملفات محفوظة لسه. ابعتلي صورة أو ملف."
    lines = [f"الملفات المحفوظة ({len(items)}):"]
    for item in items[-limit:][::-1]:
        lines.append(f"• {item['name']} — {item['saved_at']}")
    lines.append("\nتطلب واحد: /send جزء من الاسم")
    return "\n".join(lines)


def find(cfg, query):
    query = str(query or "").strip()
    if not query:
        return None
    matches = [item for item in load(cfg) if query in item["name"]]
    if not matches:
        return None
    return matches[-1]  # أحدث واحد


def send_back(bot, chat_id, query):
    item = find(bot.cfg, query)
    if not item:
        return "مفيش ملف بالاسم ده. اكتب /files تشوف اللي عندي."

    local = os.path.join(folder(bot.cfg), item["name"])
    if os.path.exists(local):
        if item.get("kind") == "photo":
            bot.transport.send_photo(chat_id, local)
        else:
            bot.transport.send_document(chat_id, local)
        return None  # اتبعت خلاص، مش محتاج رد نصي

    # الملف نفسه مش موجود على الجهاز، بس لسه عندنا رقمه عند المنصة
    try:
        bot.transport.resend(chat_id, item["file_id"], item.get("kind", "document"))
        return None
    except Exception:
        return f"الملف «{item['name']}» مش موجود على الجهاز، ومقدرتش أرجّعه من المنصة."


def handle_media(bot, incoming):
    """بيتنادى لما حد يبعت صورة أو مستند."""
    if incoming.kind == "photo":
        stamp = datetime.now().strftime("%Y-%m-%d-%H%M")
        name = save_incoming(bot, incoming.chat_id, incoming.file_id, f"صورة-{stamp}.jpg", kind="photo")
        return f"حفظت الصورة: {name}\nتطلبها بـ /send {name}"

    if incoming.kind == "document":
        suggested = incoming.file_name or f"ملف-{datetime.now():%Y-%m-%d-%H%M}"
        name = save_incoming(bot, incoming.chat_id, incoming.file_id, suggested, kind="document")
        return f"حفظت الملف: {name}\nتطلبه بـ /send {name}"

    return None


def handle(bot, chat_id, text):
    """الملفات مش بتيجي كنص، فالدالة دي بترجع None دايمًا.

    سايبينها موجودة عشان bot.py بينادي handle في كل الأوامر بنفس الطريقة.
    """
    return None
