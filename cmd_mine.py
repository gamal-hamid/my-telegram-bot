# -*- coding: utf-8 -*-
"""الأمر الرابع: مكان فاضي تكتب فيه أمرك انت.

ده الملف اللي هتشتغل فيه. مفيش فيه أي سحر:
دالة handle بتاخد (البوت، رقم الشات، نص الرسالة)
وترجع نص الرد — أو None لو مش عايز ترد.

جرّبه: اكتب للبوت /mine
"""


def handle(bot, chat_id, text):
    norm = text.strip().lower()

    # ★ خطوتك الأولى: عرّف الأمر بتاعك
    if norm in ("/mine", "/امري", "امري"):
        return "الأمر ده لسه فاضي — افتح ملف cmd_mine.py واكتب اللي انت عايزه."

    # ★ خطوتك التانية: مثال جاهز تشيل التعليق عنه وتجرّبه
    # لو كتبت «الوقت» البوت يرد بالتاريخ والوقت دلوقتي
    #
    # if "الوقت" in text:
    #     from datetime import datetime
    #     return "دلوقتي " + datetime.now().strftime("%Y-%m-%d %H:%M")

    # ★ خطوتك التالتة: تقدر تستخدم أي حاجة في المشروع
    # from datetime import datetime
    # import arabic
    # if "بكرة" in arabic.normalize(text):
    #     return "بكرة تاريخه " + (datetime.now() + timedelta(days=1)).strftime("%d/%m/%Y")

    # لو مش أمرك، ارجع None عشان البوت يكمّل لباقي الأوامر
    return None
