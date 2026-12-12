# -*- coding: utf-8 -*-
"""حفظ البيانات في ملفات JSON.

ليه JSON مش قاعدة بيانات؟ عشان تقدر تفتح الملف بعينك وتشوف فيه إيه،
وتعدّله لو حبيت، وتفهمه من أول نظرة.

التذكيرات والملفات بتتحفظ في مجلد data، والفولدر ده مستثنى من جيت هب،
يعني بياناتك بتفضل على جهازك انت.
"""
import json
import os
import tempfile


def load(path, default):
    """بيقرا الملف، ولو مش موجود أو بايظ بيرجع القيمة الافتراضية."""
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (ValueError, OSError):
        # الملف بايظ؟ بنحتفظ بنسخة منه بدل ما نضيّع البيانات بصمت
        try:
            os.replace(path, path + ".broken")
        except OSError:
            pass
        return default


def save(path, data):
    """بيكتب الملف بأمان: بيكتب ملف مؤقت الأول وبعدين يستبدل الأصلي.

    كده لو الكهرباء قطعت في نص الكتابة، الملف القديم مبيضيعش.
    """
    folder = os.path.dirname(path) or "."
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".tmp-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
