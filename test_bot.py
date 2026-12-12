# -*- coding: utf-8 -*-
"""اختبار البوت كله من غير توكن ومن غير إنترنت.

شغّله كده:
    python test_bot.py

الاختبار بيشتغل على مجلدات مؤقتة، فمش بيلمس بياناتك الحقيقية.
كل سطر بيطلع بـ ✓ معناه الاختبار نجح، و✗ معناه فيه مشكلة.
"""
import os
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

import arabic
import bot as bot_module
import cmd_files
import cmd_lab
import cmd_mine
import cmd_reminders
from transport import ConsoleTransport, Incoming

PASSED = 0
FAILED = []

# وقت ثابت للاختبار: السبت 12/12/2026 الساعة 11 الصبح
NOW = datetime(2026, 12, 12, 11, 0)
TODAY = NOW.strftime("%Y-%m-%d")


def check(name, condition, detail=""):
    global PASSED
    if condition:
        PASSED += 1
        print(f"  ✓ {name}")
    else:
        FAILED.append(name)
        print(f"  ✗ {name}")
        if detail:
            print(f"      {detail}")


def eq(name, got, want):
    check(name, got == want, f"المتوقع: {want!r} — اللي طلع: {got!r}")


def fresh_cfg():
    """إعدادات على مجلد مؤقت جديد."""
    tmp = tempfile.mkdtemp(prefix="bot-test-")
    data_dir = os.path.join(tmp, "data")
    os.makedirs(data_dir, exist_ok=True)
    return {
        "token": "",
        "data_dir": data_dir,
        "currency": "ج.م",
        "default_reminder_hour": 9,
        "pos_db": os.path.join(tmp, "lab_pos.db"),
        "inventory_db": os.path.join(tmp, "inventory.db"),
        "allowed_user_ids": [],
    }


def make_bot(cfg):
    """بوت في وضع التجربة: الردود بتتجمع في ليستة بدل ما تتبعت."""
    captured = []
    transport = ConsoleTransport(log=captured.append)
    return bot_module.Bot(cfg, transport), captured


# ------------------------------------------------------------------ قواعد بيانات
POS_SCHEMA = """
CREATE TABLE invoices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_no TEXT, patient_name TEXT,
    subtotal REAL, discount REAL, total REAL,
    created_at TEXT, day TEXT
);
CREATE TABLE invoice_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id INTEGER, test_id INTEGER, test_name TEXT, category TEXT,
    unit_price REAL, qty INTEGER, line_total REAL
);
CREATE TABLE tests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT, name TEXT, category_id INTEGER, price REAL,
    active INTEGER DEFAULT 1, sort INTEGER DEFAULT 0
);
"""

INVENTORY_SCHEMA = """
CREATE TABLE items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL, category TEXT,
    qty REAL NOT NULL DEFAULT 0, unit TEXT NOT NULL DEFAULT 'قطعة',
    min_qty REAL NOT NULL DEFAULT 0, expiry TEXT, note TEXT,
    updated_at TEXT NOT NULL
);
"""


def build_pos_db(path, day=TODAY):
    con = sqlite3.connect(path)
    con.executescript(POS_SCHEMA)
    con.execute(
        "INSERT INTO invoices(invoice_no, patient_name, subtotal, discount, total, created_at, day) "
        "VALUES ('LAB-1','محمد',250,0,250,?,?)",
        (day + " 09:10:00", day),
    )
    con.execute(
        "INSERT INTO invoices(invoice_no, patient_name, subtotal, discount, total, created_at, day) "
        "VALUES ('LAB-2','سارة',150,0,150,?,?)",
        (day + " 10:20:00", day),
    )
    con.execute("INSERT INTO invoice_items(invoice_id, test_name, unit_price, qty, line_total) VALUES (1,'صورة دم كاملة',100,2,200)")
    con.execute("INSERT INTO invoice_items(invoice_id, test_name, unit_price, qty, line_total) VALUES (2,'صورة دم كاملة',100,1,100)")
    con.execute("INSERT INTO invoice_items(invoice_id, test_name, unit_price, qty, line_total) VALUES (2,'سكر صائم',60,1,60)")
    con.execute("INSERT INTO tests(code, name, price, active) VALUES ('CBC','صورة دم كاملة',100,1)")
    con.execute("INSERT INTO tests(code, name, price, active) VALUES ('FBS','سكر صائم',60,1)")
    con.commit()
    con.close()


def build_inventory_db(path):
    con = sqlite3.connect(path)
    con.executescript(INVENTORY_SCHEMA)
    con.execute(
        "INSERT INTO items(name, category, qty, unit, min_qty, expiry, updated_at) "
        "VALUES ('محلول CBC','محاليل',1,'علبة',5,'2027-01-10','2026-12-01')"
    )
    con.execute(
        "INSERT INTO items(name, category, qty, unit, min_qty, expiry, updated_at) "
        "VALUES ('أنابيب سحب','مستلزمات',40,'علبة',10,'2028-05-01','2026-12-01')"
    )
    con.commit()
    con.close()


# ------------------------------------------------------------------ الاختبارات
def test_numbers():
    print("\n1) الأرقام والنص العربي")
    eq("الأرقام العربية بتتحول", arabic.normalize("١٠"), "10")
    eq("الهمزة والتاء المربوطة بيتوحدوا", arabic.normalize("صورة دم كاملة"), "صوره دم كامله")
    eq("فلوس بصيغة مفهومة", arabic.format_money(1234.5), "1,234.50 ج.م")
    eq("فلوس من غير كسور", arabic.format_money(400), "400 ج.م")


def test_time_parsing():
    print("\n2) فهم الوقت من الكلام")

    cases = [
        ("فكرني بكرة 10", datetime(2026, 12, 13, 10, 0)),
        ("فكرني بكرة", datetime(2026, 12, 13, 9, 0)),
        ("فكرني بعد ساعتين", datetime(2026, 12, 12, 13, 0)),
        ("فكرني بعد نص ساعة", datetime(2026, 12, 12, 11, 30)),
        ("فكرني بعد ٣٠ دقيقة", datetime(2026, 12, 12, 11, 30)),
        ("فكرني بعد ساعة ونص", datetime(2026, 12, 12, 12, 30)),
        ("فكرني الساعة 5 العصر", datetime(2026, 12, 12, 17, 0)),
        ("فكرني الساعة 5", datetime(2026, 12, 12, 17, 0)),
        ("فكرني الساعة 9 الصبح", datetime(2026, 12, 13, 9, 0)),
        ("فكرني الجمعة الجاية", datetime(2026, 12, 18, 9, 0)),
        ("فكرني بعد بكرة الساعة 8 بالليل", datetime(2026, 12, 14, 20, 0)),
        ("فكرني الساعة 5 ونص", datetime(2026, 12, 12, 17, 30)),
    ]
    for text, want in cases:
        got, _ = arabic.parse_when(text, NOW)
        eq(text, got, want)

    got, why = arabic.parse_when("فكرني بقى", NOW)
    check("من غير وقت بيرجع سبب", got is None and why, f"got={got} why={why}")
    eq("الوقت بيتكتب بالعربي", arabic.format_when(datetime(2026, 12, 13, 10, 0), NOW), "بكرة الساعة 10:00 صباحًا")


def test_reminders():
    print("\n3) التذكيرات (وبتقعد موجودة بعد ما البوت يقفل)")
    cfg = fresh_cfg()
    bot, captured = make_bot(cfg)

    item, reply = cmd_reminders.add(cfg, 0, "فكرني بعد ساعتين أشوف المخزون", now=NOW)
    check("التذكير اتضاف", item is not None and "هفكرك" in reply, reply)
    check("اتحفظ في ملف على القرص", os.path.exists(cmd_reminders.path(cfg)))

    # قراءة جديدة من الملف = نفس اللي بيحصل لما البوت يقفل ويفتح
    reloaded = cmd_reminders.load(cfg)
    check("لسه موجود بعد إعادة القراءة (زي إعادة تشغيل البوت)", len(reloaded) == 1)
    eq("وقت التذكير اتحفظ صح", reloaded[0]["due"], "2026-12-12 13:00:00")

    check("قبل وقته مش بيتبعت", cmd_reminders.fire_due(bot, now=NOW) == [])
    sent = cmd_reminders.fire_due(bot, now=NOW + timedelta(minutes=121))
    check("لما وقته يجي بيتبعت مرة واحدة", len(sent) == 1)
    check("الرسالة فيها نص التذكير", "أشوف المخزون" in captured[-1], captured[-1])
    check("مش بيتبعت مرتين", cmd_reminders.fire_due(bot, now=NOW + timedelta(hours=6)) == [])

    # تذكير فايت والبوت كان مقفول
    cmd_reminders.add(cfg, 0, "فكرني بعد ساعة", now=NOW)
    late = cmd_reminders.fire_due(bot, now=NOW + timedelta(hours=4))
    check("التذكير الفايت بيتبعت مع تنبيه", len(late) == 1 and "كان المفروض" in captured[-1])

    # الإلغاء
    cfg2 = fresh_cfg()
    cmd_reminders.add(cfg2, 0, "فكرني بكرة 10", now=NOW)
    cmd_reminders.add(cfg2, 0, "فكرني بعد ساعتين", now=NOW)
    eq("عدد التذكيرات", len(cmd_reminders.pending(cfg2, 0)), 2)
    cancel_reply = cmd_reminders.cancel(cfg2, 0, "1")
    check("الإلغاء شغال", "شلت التذكير" in cancel_reply, cancel_reply)
    eq("بعد الإلغاء فضل واحد", len(cmd_reminders.pending(cfg2, 0)), 1)
    check("قايمة التذكيرات بتتعرض", "بكرة الساعة 10:00 صباحًا" in cmd_reminders.list_text(cfg2, 0, NOW))


def test_lab():
    print("\n4) أسئلة عن المعمل (من قاعدة بيانات الكاشير)")
    cfg = fresh_cfg()
    build_pos_db(cfg["pos_db"])

    reply = cmd_lab.answer(cfg, "كام فاتورة النهاردة؟", now=NOW)
    check("عدد فواتير النهاردة", "2 فاتورة" in reply, reply)
    check("وإجماليها", "400 ج.م" in reply, reply)

    reply = cmd_lab.answer(cfg, "مبيعات النهاردة؟", now=NOW)
    check("مبيعات النهاردة", "400 ج.م" in reply, reply)

    reply = cmd_lab.answer(cfg, "كام صورة دم كاملة اتباعت النهاردة؟", now=NOW)
    check("كام اتباع من تحليل معين", "3 مرة" in reply, reply)
    check("وقيمته", "300 ج.م" in reply, reply)

    reply = cmd_lab.answer(cfg, "سعر صورة دم كاملة؟", now=NOW)
    check("سعر التحليل", "100 ج.م" in reply, reply)

    reply = cmd_lab.answer(cfg, "/lab", now=NOW)
    check("ملخص اليوم", "ملخص" in reply and "متوسط الفاتورة" in reply, reply)

    reply = cmd_lab.answer(cfg, "مبيعات امبارح؟", now=NOW)
    check("امبارح مفيش مبيعات", "مفيش مبيعات" in reply, reply)

    check("رسالة مش سؤال عن المعمل بترجع None", cmd_lab.answer(cfg, "إزاي حالك؟", now=NOW) is None)

    empty = fresh_cfg()
    reply = cmd_lab.answer(empty, "كام فاتورة النهاردة؟", now=NOW)
    check("رسالة عربي واضحة لو المسار مش متظبط", "settings.json" in reply, reply)

    missing = fresh_cfg()
    missing["pos_db"] = os.path.join(missing["data_dir"], "مش-موجود.db")
    reply = cmd_lab.answer(missing, "كام فاتورة النهاردة؟", now=NOW)
    check("رسالة عربي واضحة لو الملف مش موجود", "مش لاقي قاعدة بيانات المعمل" in reply, reply)


def test_stock():
    print("\n5) المخزون (من مشروع lab-inventory)")
    cfg = fresh_cfg()
    build_inventory_db(cfg["inventory_db"])

    reply = cmd_lab.answer(cfg, "إيه اللي ناقص في المخزون؟", now=NOW)
    check("بيقول الناقص", "محلول CBC" in reply, reply)
    check("ومش بيقول اللي تمام", "أنابيب سحب" not in reply, reply)

    cfg2 = fresh_cfg()
    reply = cmd_lab.answer(cfg2, "المخزون؟", now=NOW)
    check("لو المسار مش متظبط بيشرح", "inventory_db" in reply, reply)


def test_files():
    print("\n6) الملفات")
    cfg = fresh_cfg()
    bot, captured = make_bot(cfg)

    name = cmd_files.save_incoming(bot, 0, "FILE-1", "تقرير-المعمل.pdf", content=b"%PDF-1.4 test")
    path = os.path.join(cmd_files.folder(cfg), name)
    check("الملف اتحفظ على القرص", os.path.exists(path), path)
    check("مسجل في الفهرس", name in cmd_files.list_text(cfg))

    duplicate = cmd_files.save_incoming(bot, 0, "FILE-2", "تقرير-المعمل.pdf", content=b"x")
    check("الاسم المتكرر بياخد رقم", duplicate == "تقرير-المعمل-2.pdf", duplicate)

    reply = cmd_files.send_back(bot, 0, "تقرير")
    check("بيبعته تاني بالاسم", reply is None and "كان هيتبعت ملف" in captured[-1], captured[-1])

    check("ملف مش موجود بيرد بوضوح", "مفيش ملف" in cmd_files.send_back(bot, 0, "حاجة-مش-موجودة"))


def test_bot_dispatch():
    print("\n7) البوت نفسه: توزيع الرسايل")
    cfg = fresh_cfg()
    build_pos_db(cfg["pos_db"])
    bot, captured = make_bot(cfg)

    bot.handle_text(0, 0, "/start")
    check("/start بيرحب", "أهلاً" in captured[-1])

    bot.handle_text(0, 0, "/help")
    check("/help بيشرح الأوامر", "تذكيرات" in captured[-1] and "المعمل" in captured[-1])

    bot.handle_text(0, 0, "فكرني بكرة 10")
    check("رسالة تذكير طبيعية", "هفكرك" in captured[-1], captured[-1])

    bot.handle_text(0, 0, "كام فاتورة النهاردة؟")
    check("سؤال عن المعمل", "فاتورة" in captured[-1], captured[-1])

    bot.handle_text(0, 0, "/mine")
    check("الأمر الفاضي بيرد إنه فاضي", "لسه فاضي" in captured[-1], captured[-1])

    bot.handle_text(0, 0, "كلام مش مفهوم خالص")
    check("رسالة مش مفهومة", "مش فاهم" in captured[-1], captured[-1])

    # صورة
    bot.handle_incoming(Incoming(0, 0, kind="photo", file_id="big"))
    check("الصورة بتتحفظ", "حفظت الصورة" in captured[-1], captured[-1])

    # لو حد مش مسموح
    locked = fresh_cfg()
    locked["allowed_user_ids"] = [12345]
    bot2, captured2 = make_bot(locked)
    bot2.handle_text(0, 999, "فكرني بكرة 10")
    check("البوت بيرفض حساب مش مسموح", captured2 == [], captured2)


def main():
    print("=" * 60)
    print("اختبار البوت — من غير توكن ومن غير إنترنت")
    print("=" * 60)
    for test in (
        test_numbers,
        test_time_parsing,
        test_reminders,
        test_lab,
        test_stock,
        test_files,
        test_bot_dispatch,
    ):
        try:
            test()
        except Exception:
            import traceback

            FAILED.append(test.__name__)
            print(f"  ✗ {test.__name__} وقع بخطأ:")
            traceback.print_exc()

    print("\n" + "=" * 60)
    print(f"النتيجة: {PASSED} نجح، {len(FAILED)} فشل")
    if FAILED:
        for name in FAILED:
            print(f"  - فشل: {name}")
        return 1
    print("كله تمام ✅")
    return 0


if __name__ == "__main__":
    sys.exit(main())
