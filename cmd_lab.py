# -*- coding: utf-8 -*-
"""الأمر التاني: أسئلة عن المعمل من قاعدة بيانات الكاشير.

بيقرا ملف lab_pos.db اللي برنامج الكاشير بيعمله (lab-pos).
بيفتحه «قراءة بس» (mode=ro) — يعني مستحيل البوت يعدّل أو يبوّظ بيانات الكاشير.

الجداول اللي بنستخدمها:
    invoices      كل فاتورة: اليوم (day) والإجمالي (total)
    invoice_items كل سطر في الفاتورة: اسم التحليل (test_name) والكمية (qty)
    tests         قايمة التحاليل وأسعارها

والمخزون مش هنا: هو في مشروع lab-inventory في ملف inventory.db،
وبنقراه كمان لو حطيت مساره في settings.json.
"""
import os
import re
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import arabic

HELP = (
    "اسألني عن المعمل:\n"
    "• كام فاتورة النهاردة؟\n"
    "• مبيعات النهاردة؟\n"
    "• كام صورة دم كاملة اتباعت النهاردة؟\n"
    "• سعر صورة دم كاملة؟\n"
    "• إيه اللي ناقص في المخزون؟\n\n"
    "الأوامر: /lab ملخص النهاردة، /stock المخزون"
)

# كلمات بنشيلها عشان نعرف اسم التحليل من وسط السؤال
_STOPWORDS = (
    "كام",
    "اتباع",
    "اتباعت",
    "اتعمل",
    "اتعملت",
    "اتعملوا",
    "مبيعات",
    "عدد",
    "من",
    "تحليل",
    "التحليل",
    "النهارده",
    "النهاردة",
    "امبارح",
    "امس",
    "الشهر",
    "ده",
    "دي",
    "في",
    "الفاتوره",
    "الفاتورة",
    "فاتوره",
    "فاتورة",
    "فاتور",
    "سعر",
    "بكام",
    "هو",
    "ايه",
    "إيه",
    "عايز",
    "اعرف",
    "قولي",
    "لو",
    "سمحت",
    "كان",
    "قد",
)


def connect(db_path):
    """بيرجع (اتصال، رسالة خطأ). واحد منهم بس بيبقى فيه قيمة."""
    if not db_path:
        return None, (
            "مفيش مسار لقاعدة بيانات المعمل.\n"
            "افتح settings.json وحط مسار ملف lab_pos.db في الخانة pos_db."
        )
    if not os.path.exists(db_path):
        return None, (
            f"مش لاقي قاعدة بيانات المعمل على المسار:\n{db_path}\n\n"
            "اتأكد إن برنامج الكاشير اشتغل مرة على الأقل، وصحّح المسار في settings.json."
        )
    uri = Path(db_path).resolve().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True, timeout=5)
    con.row_factory = sqlite3.Row
    return con, None


def _period(norm, today):
    """بيحدد بنتكلم عن أنهي يوم: النهاردة (الافتراضي)، امبارح، ولا الشهر ده."""
    if re.search(r"امبارح|امس", norm):
        day = today - timedelta(days=1)
        return "day", [day.isoformat()], f"امبارح ({day.day}/{day.month})"
    if "الشهر" in norm:
        return "month", [today.strftime("%Y-%m") + "%"], f"الشهر ده ({today.month}/{today.year})"
    return "day", [today.isoformat()], f"النهاردة ({today.day}/{today.month})"


def _cond(kind, column="day"):
    return f"{column} = ?" if kind == "day" else f"{column} LIKE ?"


def _clean_query(norm, extra=()):
    text = norm
    for word in sorted(set(_STOPWORDS) | set(extra), key=len, reverse=True):
        text = re.sub(r"(?:^|\s)" + re.escape(word) + r"(?=\s|$)", " ", text)
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _money(cfg, value):
    return arabic.format_money(value, cfg.get("currency", "ج.م"))


def invoices_reply(con, cfg, kind, params, label):
    row = con.execute(
        f"SELECT COUNT(*) AS c, COALESCE(SUM(total),0) AS t FROM invoices WHERE {_cond(kind)}",
        params,
    ).fetchone()
    if row["c"] == 0:
        return f"مفيش فواتير {label} لسه."
    return (
        f"فواتير {label}: {arabic.format_count(row['c'])} فاتورة\n"
        f"الإجمالي: {_money(cfg, row['t'])}"
    )


def total_reply(con, cfg, kind, params, label):
    row = con.execute(
        f"SELECT COUNT(*) AS c, COALESCE(SUM(total),0) AS t FROM invoices WHERE {_cond(kind)}",
        params,
    ).fetchone()
    if row["c"] == 0:
        return f"مفيش مبيعات {label} لسه."
    return (
        f"مبيعات {label}: {_money(cfg, row['t'])}\n"
        f"من {arabic.format_count(row['c'])} فاتورة"
    )


def _names_like(con, names_sql, name):
    """بيدوّر على أسماء التحاليل مع تجاهل فرق الهمزات والتاء المربوطة.

    «صورة دم كاملة» و«صوره دم كامله» لازم يتطابقوا، عشان كده بنقارن
    النص بعد normalize مش بـ LIKE مباشرة.
    """
    wanted = arabic.normalize(name)
    if not wanted:
        return []
    names = [row[0] for row in con.execute(names_sql).fetchall() if row[0]]
    hits = [n for n in names if wanted in arabic.normalize(n)]
    if not hits:
        words = [w for w in wanted.split() if len(w) > 2]
        if words:
            hits = [n for n in names if words[0] in arabic.normalize(n)]
    return hits


def _test_rows(con, kind, params, name):
    """بيدوّر على التحليل بالاسم، وبيرجع كل الأسماء اللي اتطابقت."""
    names = _names_like(con, "SELECT DISTINCT test_name FROM invoice_items", name)
    if not names:
        return []
    marks = ",".join("?" * len(names))
    sql = (
        "SELECT ii.test_name AS name, SUM(ii.qty) AS qty, "
        "COALESCE(SUM(ii.line_total),0) AS revenue, COUNT(DISTINCT ii.invoice_id) AS invoices "
        "FROM invoice_items ii JOIN invoices i ON i.id = ii.invoice_id "
        f"WHERE {_cond(kind, 'i.day')} AND ii.test_name IN ({marks}) "
        "GROUP BY ii.test_name ORDER BY qty DESC"
    )
    return con.execute(sql, params + names).fetchall()


def test_sales_reply(con, cfg, kind, params, label, name):
    rows = _test_rows(con, kind, params, name)
    if not rows:
        return (
            f"مفيش تحليل اسمه «{name}» في فواتير {label}.\n"
            "جرّب اسم تاني، مثال: كام صورة دم كاملة اتباعت النهاردة"
        )
    if len(rows) == 1:
        row = rows[0]
        return (
            f"{row['name']} — {label}\n"
            f"اتباع: {arabic.format_count(row['qty'])} مرة\n"
            f"بقيمة: {_money(cfg, row['revenue'])}\n"
            f"في {arabic.format_count(row['invoices'])} فاتورة"
        )
    lines = [f"اللي فيه «{name}» — {label}:"]
    for row in rows[:10]:
        lines.append(
            f"• {row['name']}: {arabic.format_count(row['qty'])} × "
            f"{_money(cfg, row['revenue'])}"
        )
    return "\n".join(lines)


def price_reply(con, cfg, name):
    names = _names_like(con, "SELECT name FROM tests WHERE active = 1", name)
    if not names:
        return f"مفيش تحليل بالاسم «{name}» في قايمة التحاليل."
    marks = ",".join("?" * len(names))
    rows = con.execute(
        f"SELECT name, price FROM tests WHERE name IN ({marks}) ORDER BY price LIMIT 10",
        names,
    ).fetchall()
    if len(rows) == 1:
        return f"{rows[0]['name']}: {_money(cfg, rows[0]['price'])}"
    lines = ["الأسعار:"]
    for row in rows:
        lines.append(f"• {row['name']}: {_money(cfg, row['price'])}")
    return "\n".join(lines)


def summary(con, cfg, kind, params, label):
    row = con.execute(
        f"SELECT COUNT(*) AS c, COALESCE(SUM(total),0) AS t FROM invoices WHERE {_cond(kind)}",
        params,
    ).fetchone()
    lines = [
        f"ملخص {label}:",
        f"• الفواتير: {arabic.format_count(row['c'])}",
        f"• الإجمالي: {_money(cfg, row['t'])}",
    ]
    if row["c"]:
        lines.append(
            f"• متوسط الفاتورة: {_money(cfg, row['t'] / row['c'] if row['c'] else 0)}"
        )
        top = con.execute(
            "SELECT ii.test_name AS name, SUM(ii.qty) AS qty "
            "FROM invoice_items ii JOIN invoices i ON i.id = ii.invoice_id "
            f"WHERE {_cond(kind, 'i.day')} GROUP BY ii.test_name ORDER BY qty DESC LIMIT 3",
            params,
        ).fetchall()
        if top:
            lines.append("• أكتر تحاليل:")
            for item in top:
                lines.append(f"   - {item['name']}: {arabic.format_count(item['qty'])}")
    return "\n".join(lines)


def stock_reply(cfg, now=None):
    """المخزون في مشروع lab-inventory (inventory.db)، مش في قاعدة الكاشير."""
    db_path = cfg.get("inventory_db")
    if not db_path:
        return (
            "المخزون مش في قاعدة بيانات الكاشير.\n"
            "هو في مشروع lab-inventory في ملف inventory.db.\n"
            "حط مساره في settings.json في الخانة inventory_db وأنا أقراه."
        )
    if not os.path.exists(db_path):
        return (
            f"مش لاقي ملف المخزون على المسار:\n{db_path}\n"
            "صحّح المسار في settings.json (inventory_db)."
        )

    uri = Path(db_path).resolve().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True, timeout=5)
    con.row_factory = sqlite3.Row
    try:
        low = con.execute(
            "SELECT name, qty, unit, min_qty FROM items WHERE qty <= min_qty "
            "ORDER BY (qty - min_qty) LIMIT 15"
        ).fetchall()
        soon = con.execute(
            "SELECT name, qty, unit, expiry FROM items "
            "WHERE expiry IS NOT NULL AND expiry != '' AND date(expiry) <= date('now', '+30 day') "
            "ORDER BY date(expiry) LIMIT 10"
        ).fetchall()
    finally:
        con.close()

    if not low and not soon:
        return "المخزون تمام 👌 مفيش حاجة ناقصة ولا حاجة قربت تنتهي."

    lines = []
    if low:
        lines.append(f"📦 ناقص في المخزون ({len(low)}):")
        for item in low:
            lines.append(
                f"• {item['name']}: {item['qty']:g} {item['unit']} "
                f"(الحد الأدنى {item['min_qty']:g})"
            )
    if soon:
        lines.append("\n⏳ قرب ينتهي:")
        for item in soon:
            lines.append(f"• {item['name']}: ينتهي {item['expiry']}")
    return "\n".join(lines)


def answer(cfg, text, now=None):
    """بيرجع رد على سؤال عن المعمل، أو None لو الرسالة مش سؤال عن المعمل."""
    now = now or datetime.now()
    norm = arabic.normalize(text)
    low = norm.lower()

    wants_stock = low.startswith("/stock") or any(
        word in norm for word in ("مخزون", "ناقص", "خلص", "الحد الادني")
    )
    if wants_stock:
        return stock_reply(cfg, now)

    wants_summary = low.startswith("/lab") or any(
        word in norm for word in ("ملخص", "احصائيات", "تقارير")
    )
    wants_price = "سعر" in norm or "بكام" in norm
    wants_invoices = "فاتور" in norm
    wants_total = any(word in norm for word in ("مبيعات", "اجمالي", "دخل", "كسبت", "ايراد"))
    wants_sales = any(word in norm for word in ("اتباع", "اتباعت", "اتعمل", "اتعملت", "عدد"))

    # لو مش سؤال عن المعمل، منفتحش قاعدة البيانات أصلاً
    if not (wants_summary or wants_price or wants_invoices or wants_total or wants_sales):
        return None

    kind, params, label = _period(norm, now.date())

    con, error = connect(cfg.get("pos_db"))
    if con is None:
        return error
    try:
        if wants_summary:
            return summary(con, cfg, kind, params, label)

        if wants_price:
            name = _clean_query(norm, ("سعر", "بكام"))
            if not name:
                return "سعر إيه؟ مثال: سعر صورة دم كاملة"
            return price_reply(con, cfg, name)

        if wants_invoices:
            return invoices_reply(con, cfg, kind, params, label)

        if wants_total:
            name = _clean_query(norm, ("مبيعات", "اجمالي", "دخل", "كسبت", "ايراد"))
            if name:
                return test_sales_reply(con, cfg, kind, params, label, name)
            return total_reply(con, cfg, kind, params, label)

        name = _clean_query(norm, ("اتباع", "اتباعت", "اتعمل", "اتعملت", "عدد"))
        if not name:
            return "اتباع إيه؟ مثال: كام صورة دم كاملة اتباعت النهاردة"
        return test_sales_reply(con, cfg, kind, params, label, name)
    finally:
        con.close()


def handle(bot, chat_id, text):
    return answer(bot.cfg, text)
