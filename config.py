# -*- coding: utf-8 -*-
"""بيقرا الإعدادات من ملف settings.json اللي جنب البوت.

ليه الإعدادات في ملف لوحدها؟
- عشان التوكن (كلمة سر البوت) ميبقاش جوه الكود.
- عشان الملف ده مستثنى في .gitignore، فمش بيترفع على جيت هب بالغلط.

لو عايز تعرف أي إعداد بيعمل إيه، بص على settings.example.json،
كل خانة مكتوب جنبها شرح.
"""
import json
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SETTINGS_PATH = os.path.join(BASE_DIR, "settings.json")

# القيم الافتراضية: لو الخانة مش موجودة في settings.json بنستخدم دي
DEFAULTS = {
    "transport": "telegram",
    "token": "",
    "pos_db": "",
    "inventory_db": "",
    "data_dir": "data",
    "currency": "ج.م",
    "morning_report_time": "08:00",
    "allowed_user_ids": [],
}


def load(path=None, allow_missing=False):
    """بيرجع الإعدادات كقاموس (dict). بيوقف البوت لو الملف مش موجود."""
    path = path or SETTINGS_PATH
    if not os.path.exists(path) and allow_missing:
        # وضع التجربة: نقدر نجرّب من غير ما نعمل settings.json
        cfg = dict(DEFAULTS)
        cfg["settings_path"] = path
        cfg["data_dir"] = _full_path(cfg["data_dir"])
        os.makedirs(cfg["data_dir"], exist_ok=True)
        return cfg
    if not os.path.exists(path):
        raise SystemExit(
            "مش لاقي ملف settings.json جنب البوت.\n"
            "اعمل نسخة من settings.example.json وسميها settings.json، "
            "وحط فيها التوكن اللي جبته من BotFather."
        )

    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)

    cfg = dict(DEFAULTS)
    cfg.update({k: v for k, v in raw.items() if v is not None})
    cfg["settings_path"] = path

    cfg["data_dir"] = _full_path(cfg["data_dir"])
    for key in ("pos_db", "inventory_db"):
        if cfg.get(key):
            cfg[key] = _full_path(cfg[key])

    # مجلد البيانات: التذكيرات والملفات بتتحفظ هنا
    os.makedirs(cfg["data_dir"], exist_ok=True)
    return cfg


def _full_path(value):
    """المسارات النسبية بتتحسب من مكان البوت، و ~ بتتحول لمجلد المستخدم."""
    value = os.path.expanduser(str(value))
    if not os.path.isabs(value):
        value = os.path.join(BASE_DIR, value)
    return value
