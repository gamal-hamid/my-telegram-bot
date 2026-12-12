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
import cmd_tasks
from transport import ConsoleTransport, Incoming

PASSED = 0
FAILED = []

# وقت ثابت للاختبار: السبت 12/12/2026 الساعة 11 الصبح
NOW = datetime(2026, 12, 12, 11, 0)
TODAY = NOW.strftime("%Y-%m-%d")
TOMORROW = (NOW + timedelta(days=1)).strftime("%Y-%m-%d")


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
        "transport": "telegram",
        "token": "",
        "data_dir": data_dir,
        "currency": "ج.م",
        "morning_report_time": "08:00",
        "pos_db": os.path.join(tmp, "lab_pos.db"),
        "inventory_db": os.path.join(tmp, "inventory.db"),
        "allowed_user_ids": [0],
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
        ("بكرة 10", datetime(2026, 12, 13, 10, 0)),
        ("بكرة", datetime(2026, 12, 13, 9, 0)),
        ("بعد ساعتين", datetime(2026, 12, 12, 13, 0)),
        ("بعد نص ساعة", datetime(2026, 12, 12, 11, 30)),
        ("بعد ٣٠ دقيقة", datetime(2026, 12, 12, 11, 30)),
        ("بعد ساعة ونص", datetime(2026, 12, 12, 12, 30)),
        ("الساعة 5 العصر", datetime(2026, 12, 12, 17, 0)),
        ("الساعة 5", datetime(2026, 12, 12, 17, 0)),
        ("الساعة 9 الصبح", datetime(2026, 12, 13, 9, 0)),
        ("الجمعة الجاية", datetime(2026, 12, 18, 9, 0)),
        ("بعد بكرة الساعة 8 بالليل", datetime(2026, 12, 14, 20, 0)),
        ("الساعة 5 ونص", datetime(2026, 12, 12, 17, 30)),
    ]
    for text, want in cases:
        got, _ = arabic.parse_when(text, NOW)
        eq(text, got, want)

    got, why = arabic.parse_when("بقى", NOW)
    check("من غير وقت بيرجع سبب", got is None and why, f"got={got} why={why}")
    eq("الوقت بيتكتب بالعربي", arabic.format_when(datetime(2026, 12, 13, 10, 0), NOW), "بكرة الساعة 10:00 صباحًا")


def test_tasks_add():
    print("\n3) تنظيم الشغل: إضافة مهام وخطوات")
    cfg = fresh_cfg()

    reply = cmd_tasks.add_task_reply(cfg, 0, "ضيف مهمة مراجعة المخزون بكرة 10", now=NOW)
    check("المهمة اتضافت", "#1" in reply and "مراجعة المخزون" in reply, reply)

    con = cmd_tasks.connect(cfg)
    task = con.execute("SELECT * FROM tasks WHERE id = 1").fetchone()
    con.close()
    eq("العنوان نضيف من كلمات الوقت", task["title"], "مراجعة المخزون")
    eq("اليوم اتحدد", task["day"], TOMORROW)
    eq("الوقت اتحدد", task["due_time"], "10:00")
    eq("البوت مبيخترعش خطوات لوحده", len(cmd_tasks._steps_of(cfg, 1)), 0)

    reply = cmd_tasks.add_task_reply(cfg, 0, "ضيف مهمة الاتصال بالمورد بكرة", now=NOW)
    check("مهمة من غير وقت", "#2" in reply, reply)
    con = cmd_tasks.connect(cfg)
    task2 = con.execute("SELECT * FROM tasks WHERE id = 2").fetchone()
    con.close()
    eq("اليوم بس من غير وقت", (task2["day"], task2["due_time"]), (TOMORROW, None))

    reply = cmd_tasks.add_step_reply(cfg, 0, "ضيف خطوة لمهمة 1 اتصل بالمورد", now=NOW)
    check("الخطوة اتضافت", "الخطوة 1" in reply and "اتصل بالمورد" in reply, reply)

    reply = cmd_tasks.add_step_reply(cfg, 0, "ضيف خطوة لمهمة 1 راجع الأصناف", now=NOW)
    check("خطوة تانية", "الخطوة 2" in reply, reply)

    reply = cmd_tasks.add_step_reply(cfg, 0, "ضيف خطوة اتصل بالمعمل", now=NOW)
    check("من غير رقم مهمة بيروح لآخر مهمة مفتوحة", "#2" in reply, reply)

    reply = cmd_tasks.steps_text(cfg, "خطوات مهمة 1")
    check("عرض الخطوات", "☐ 1. اتصل بالمورد" in reply and "☐ 2. راجع الأصناف" in reply, reply)

    check("مهمة مش موجودة", "مفيش مهمة" in cmd_tasks.steps_text(cfg, "خطوات مهمة 99"))

    # البيانات بتفضل بعد إعادة التشغيل (كل نداء بيفتح القاعدة من جديد)
    check("قاعدة SQLite موجودة على القرص", os.path.exists(cmd_tasks.db_path(cfg)))
    con = cmd_tasks.connect(cfg)
    count = con.execute("SELECT COUNT(*) AS c FROM tasks").fetchone()["c"]
    con.close()
    eq("المهام لسه موجودة بعد إعادة الفتح", count, 2)


def test_tasks_lists():
    print("\n4) تنظيم الشغل: اليوم والأسبوع والإنجاز والتأجيل")
    cfg = fresh_cfg()

    cmd_tasks.add_task_reply(cfg, 0, "ضيف مهمة مراجعة المخزون النهاردة 10", now=NOW)
    cmd_tasks.add_task_reply(cfg, 0, "ضيف مهمة الاتصال بالمورد بكرة", now=NOW)
    cmd_tasks.add_task_reply(cfg, 0, "ضيف مهمة تجهيز تقرير", now=NOW)
    cmd_tasks.add_step_reply(cfg, 0, "ضيف خطوة لمهمة 1 راجع الأصناف", now=NOW)
    cmd_tasks.add_step_reply(cfg, 0, "ضيف خطوة لمهمة 1 اطلب الناقص", now=NOW)

    today = cmd_tasks.today_text(cfg, now=NOW)
    check("شغلي النهاردة فيه مهمة النهاردة", "#1 مراجعة المخزون — 10:00" in today, today)
    check("وفيها خطواتها", "☐ 1. راجع الأصناف" in today, today)
    check("ومش فيه مهام بكرة", "#2" not in today, today)
    check("والعنوان فيه اليوم", "السبت 12/12" in today, today)

    week = cmd_tasks.week_text(cfg, now=NOW)
    check("الأسبوع فيه مهمة بكرة", "#2 الاتصال بالمورد" in week, week)
    check("وفيه المهام اللي من غير يوم", "من غير يوم" in week and "#3 تجهيز تقرير" in week, week)

    reply = cmd_tasks.done_reply(cfg, "خلصت خطوة 1 في مهمة 1", now=NOW)
    check("إنجاز خطوة", "خلصت الخطوة 1" in reply, reply)
    steps = cmd_tasks._steps_of(cfg, 1)
    eq("الخطوة اتعلّمت خلصت", steps[0]["done"], 1)
    eq("والتانية لسه", steps[1]["done"], 0)

    reply = cmd_tasks.done_reply(cfg, "خلصت 2", now=NOW)
    check("إنجاز مهمة كاملة", "المهمة #2 خلصت" in reply, reply)
    week = cmd_tasks.week_text(cfg, now=NOW)
    check("المهمة خلصت ومش في الأسبوع", "#2 الاتصال بالمورد" not in week, week)

    reply = cmd_tasks.postpone_reply(cfg, "أجل 1 لبكرة", now=NOW)
    check("التأجيل", "أجّلت المهمة #1" in reply and "13/12" in reply, reply)
    con = cmd_tasks.connect(cfg)
    day = con.execute("SELECT day FROM tasks WHERE id = 1").fetchone()["day"]
    con.close()
    eq("اليوم اتغير لبكرة", day, TOMORROW)

    reply = cmd_tasks.add_note_reply(cfg, 0, "ملاحظة: المورد بيجهز الطلب يومين")
    check("الملاحظة اتسجلت", "سجلتها" in reply, reply)
    notes = cmd_tasks.notes_text(cfg)
    check("والملاحظات بتتعرض", "المورد بيجهز الطلب يومين" in notes, notes)


def test_tasks_automatic():
    print("\n5) التنبيهات ورسالة الصبح (من غير ما تسأل)")

    # تنبيه موعد
    cfg = fresh_cfg()
    bot, captured = make_bot(cfg)
    cmd_tasks.add_task_reply(cfg, 555, "ضيف مهمة فحص الأجهزة النهاردة 10", now=NOW)
    check("قبل المعاد مفيش تنبيه", cmd_tasks.tick(bot, now=datetime(2026, 12, 12, 9, 59)) == [])
    sent = cmd_tasks.tick(bot, now=datetime(2026, 12, 12, 10, 5))
    check("لما المعاد يجي بيتبعت تنبيه", sent and "⏰ وقتها" in captured[-1], captured)
    check("مش بيتبعت مرتين", cmd_tasks.tick(bot, now=datetime(2026, 12, 12, 10, 30)) == [])

    # رسالة الصبح
    cfg2 = fresh_cfg()
    bot2, captured2 = make_bot(cfg2)
    cmd_tasks.add_task_reply(cfg2, 555, "ضيف مهمة مراجعة المخزون النهاردة 10", now=NOW)
    cmd_tasks.touch_chat(cfg2, 555)
    check("قبل وقت الرسالة مفيش حاجة", cmd_tasks.tick(bot2, now=datetime(2026, 12, 12, 7, 30)) == [])
    sent = cmd_tasks.tick(bot2, now=datetime(2026, 12, 12, 8, 1))
    check("رسالة الصبح بتتبعت", sent and "صباح الخير" in captured2[-1], captured2)
    check("وفيها شغل اليوم", "مراجعة المخزون" in captured2[-1], captured2[-1])
    before = len(captured2)
    cmd_tasks.tick(bot2, now=datetime(2026, 12, 12, 12, 0))
    new_messages = captured2[before:]
    check(
        "مرة واحدة بس في اليوم",
        not any("صباح الخير" in message for message in new_messages),
        new_messages,
    )

    # البوت كان مقفول وقت الصبح: أول ما يفتح يبعت
    cfg3 = fresh_cfg()
    bot3, captured3 = make_bot(cfg3)
    cmd_tasks.touch_chat(cfg3, 555)
    cmd_tasks.tick(bot3, now=datetime(2026, 12, 12, 23, 0))
    check("لو البوت كان مقفول الصبح بيبعت أول ما يفتح", any("صباح الخير" in m for m in captured3), captured3)


def test_lab():
    print("\n6) أسئلة عن المعمل (من قاعدة بيانات الكاشير)")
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
    print("\n7) المخزون (من مشروع lab-inventory)")
    cfg = fresh_cfg()
    build_inventory_db(cfg["inventory_db"])

    reply = cmd_lab.answer(cfg, "إيه اللي ناقص في المخزون؟", now=NOW)
    check("بيقول الناقص", "محلول CBC" in reply, reply)
    check("ومش بيقول اللي تمام", "أنابيب سحب" not in reply, reply)

    cfg2 = fresh_cfg()
    reply = cmd_lab.answer(cfg2, "المخزون؟", now=NOW)
    check("لو المسار مش متظبط بيشرح", "inventory_db" in reply, reply)


def test_files():
    print("\n8) الملفات")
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
    print("\n9) البوت نفسه: توزيع الرسايل")
    cfg = fresh_cfg()
    build_pos_db(cfg["pos_db"])
    bot, captured = make_bot(cfg)

    bot.handle_text(0, 0, "/start")
    check("/start بيرحب", "أهلاً" in captured[-1])

    bot.handle_text(0, 0, "/help")
    check("/help بيشرح الأوامر", "تنظيم شغلك" in captured[-1] and "المعمل" in captured[-1])

    bot.handle_text(0, 0, "ضيف مهمة مراجعة المخزون بكرة 10")
    check("إضافة مهمة من الشات", "ضفت المهمة" in captured[-1], captured[-1])

    bot.handle_text(0, 0, "/today")
    check("/today بيرد بقايمة اليوم", "مفيش مهام النهاردة" in captured[-1] or "شغلك النهاردة" in captured[-1], captured[-1])

    bot.handle_text(0, 0, "فاضل إيه الأسبوع دا؟")
    check("سؤال عن الأسبوع", "فاضل الأسبوع دا" in captured[-1], captured[-1])

    bot.handle_text(0, 0, "كام فاتورة النهاردة؟")
    check("سؤال عن المعمل", "فاتورة" in captured[-1], captured[-1])

    bot.handle_incoming(Incoming(777, 0, kind="text", text="/id"))
    check("/id بيرد بالرقم", "رقم الشات: 777" in captured[-1], captured[-1])

    bot.handle_text(0, 0, "/mine")
    check("الأمر الفاضي بيرد إنه فاضي", "لسه فاضي" in captured[-1], captured[-1])

    bot.handle_text(0, 0, "كلام مش مفهوم خالص")
    check("رسالة مش مفهومة", "مش فاهم" in captured[-1], captured[-1])

    # صورة
    bot.handle_incoming(Incoming(0, 0, kind="photo", file_id="big"))
    check("الصورة بتتحفظ", "حفظت الصورة" in captured[-1], captured[-1])

    # ---------------------------------------------------------- الباب
    # 1) ليستة فاضية = البوت مقفول، مش مفتوح للكل
    closed = fresh_cfg()
    closed["allowed_user_ids"] = []
    build_pos_db(closed["pos_db"])
    bot3, captured3 = make_bot(closed)
    bot3.handle_incoming(Incoming(999, 999, kind="text", text="كام فاتورة النهاردة؟"))
    check("البوت مقفول افتراضيًا: الغريب بيترفض", len(captured3) == 1, captured3)
    check("وبيردله برقمه", "999" in captured3[-1], captured3[-1])
    check("وبيقوله يحطه فين", "allowed_user_ids" in captured3[-1], captured3[-1])
    check("ومش بيوصله أي حاجة عن المعمل", "فاتورة" not in captured3[-1], captured3[-1])

    before = len(cmd_files.load(closed))
    bot3.handle_incoming(Incoming(999, 999, kind="photo", file_id="secret-photo"))
    check("ومش بيحفظله صورة", len(cmd_files.load(closed)) == before, cmd_files.load(closed))

    bot3.handle_incoming(Incoming(999, 999, kind="text", text="/files"))
    check("ومش بيوريه ملفات محفوظة", "الملفات المحفوظة" not in captured3[-1], captured3[-1])

    # 2) ليستة متظبطة: اللي فيها بيدخل، وغيرهم بيترفض بسطر قصير
    locked = fresh_cfg()
    locked["allowed_user_ids"] = [12345]
    bot4, captured4 = make_bot(locked)
    bot4.handle_incoming(Incoming(12345, 12345, kind="text", text="/start"))
    check("اللي رقمه في الليستة بيدخل", "أهلاً" in captured4[-1], captured4[-1])
    bot4.handle_incoming(Incoming(999, 999, kind="text", text="/start"))
    check("وغيرهم بيترفض", "مش متاح" in captured4[-1], captured4[-1])
    check("من غير ما نقول رقمه", "رقمك" not in captured4[-1], captured4[-1])


def main():
    print("=" * 60)
    print("اختبار البوت — من غير توكن ومن غير إنترنت")
    print("=" * 60)
    for test in (
        test_numbers,
        test_time_parsing,
        test_tasks_add,
        test_tasks_lists,
        test_tasks_automatic,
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
