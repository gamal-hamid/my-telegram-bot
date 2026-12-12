# -*- coding: utf-8 -*-
"""الأمر الأول: منظّم شغل.

الفكرة: انت بتكتب شغلك بالعربي، والبوت بيرتّبه ويفكّرك بيه.

    ضيف مهمة مراجعة مخزون بكرة 10
    ضيف خطوة لمهمة 3 اتصل بالمورد
    شغلي النهاردة
    فاضل إيه الأسبوع دا؟
    خلصت خطوة 2 في مهمة 3
    خلصت 3
    أجل 3 لبكرة
    ملاحظة: المورد بيجهز الطلب يومين
    ملاحظاتي

كل ده محفوظ في قاعدة SQLite في `data/tasks.db`، فمفيش حاجة بتضيع لما البوت يقفل.

**البوت مبيخترعش خطوات لوحده.** هو بينظّم اللي انت بتكتبه بس.
مكان الاقتراحات الذكية سايب ومعلّم عليه في دالة `suggest_steps` تحت،
لو حبيت بعدين توصّله بموديل ذكاء اصطناعي (وده محتاج مفتاح API مدفوع).
"""
import os
import re
import sqlite3
from datetime import date, datetime, timedelta

import arabic

HELP = (
    "اكتب شغلك وأنا برتّبه:\n"
    "• ضيف مهمة مراجعة مخزون بكرة 10\n"
    "• ضيف خطوة لمهمة 1 اتصل بالمورد\n"
    "• شغلي النهاردة\n"
    "• فاضل إيه الأسبوع دا؟\n"
    "• خلصت 1  /  خلصت خطوة 2 في مهمة 1\n"
    "• أجل 1 لبكرة\n"
    "• ملاحظة: المورد بيجهز الطلب يومين\n"
    "• ملاحظاتي\n\n"
    "الأوامر: /today /week /done 1 /later 1 /notes\n"
    "وفي الصبح البوت بيبعتلك شغل اليوم لوحده."
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    day TEXT,
    due_time TEXT,
    done INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    done_at TEXT,
    alerted INTEGER NOT NULL DEFAULT 0,
    chat_id INTEGER
);
CREATE TABLE IF NOT EXISTS steps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    done INTEGER NOT NULL DEFAULT 0,
    position INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL,
    chat_id INTEGER
);
CREATE TABLE IF NOT EXISTS chats (
    chat_id INTEGER PRIMARY KEY,
    last_seen TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

# كلمات بنشيلها من عنوان المهمة عشان يبقى نضيف
_TASK_WORDS = {
    "ضيف", "ضيفي", "اضف", "أضف", "مهمه", "مهمة", "جديده", "جديدة", "تاسك",
    "اعمل", "عايز", "اكتب", "لي", "عندي",
}
_STEP_WORDS = {
    "ضيف", "ضيفي", "اضف", "أضف", "خطوه", "خطوة", "خطوات", "جديده", "جديدة",
    "لمهمه", "لمهمة", "مهمه", "مهمة", "تاسك", "في", "على", "لي",
}


# --------------------------------------------------------------------- القاعدة
def db_path(cfg):
    return os.path.join(cfg["data_dir"], "tasks.db")


def connect(cfg):
    con = sqlite3.connect(db_path(cfg))
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(SCHEMA)
    return con


def _stamp(now=None):
    return (now or datetime.now()).strftime("%Y-%m-%d %H:%M:%S")


def touch_chat(cfg, chat_id):
    """بنسجل كل شات بيكلم البوت، عشان رسالة الصبح تعرف تروح فين."""
    con = connect(cfg)
    try:
        con.execute(
            "INSERT OR REPLACE INTO chats(chat_id, last_seen) VALUES (?, ?)",
            (chat_id, _stamp()),
        )
        con.commit()
    finally:
        con.close()


def _get_state(con, key, default=None):
    row = con.execute("SELECT value FROM state WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def _set_state(con, key, value):
    con.execute("INSERT OR REPLACE INTO state(key, value) VALUES (?, ?)", (key, value))


# --------------------------------------------------------------------- الكتابة
def suggest_steps(title):
    """★ المكان اللي تقدر تضيف فيه اقتراح خطوات بالموديل بعدين ★

    البوت دلوقتي مبيخترعش خطوات — بيرجع ليستة فاضية، يعني بيحفظ اللي انت كتبته بس.
    لو عايز البوت يقترح خطوات لوحده، محتاج موديل ذكاء اصطناعي (OpenAI أو غيره)،
    وده محتاج مفتاح API مدفوع تحطه في settings.json.

    ساعتها الكود هنا يبقى حاجة زي:
        response = call_model("اقترح خطوات لمهمة: " + title)
        return response["steps"]        # ليستة نصوص

    وكل حاجة تانية في الملف هتشتغل زي ما هي، لأن دالة add_task بتستدعي الدالة دي
    وبتضيف اللي بترجعه كخطوات.
    """
    return []


def add_task(cfg, chat_id, title, day=None, due_time=None, now=None):
    """بيضيف مهمة ويرجع رقمها."""
    con = connect(cfg)
    try:
        cursor = con.execute(
            "INSERT INTO tasks(title, day, due_time, created_at, chat_id) VALUES (?,?,?,?,?)",
            (title, day, due_time, _stamp(now), chat_id),
        )
        task_id = cursor.lastrowid
        for position, step_title in enumerate(suggest_steps(title), start=1):
            con.execute(
                "INSERT INTO steps(task_id, title, position) VALUES (?,?,?)",
                (task_id, step_title, position),
            )
        con.commit()
        return task_id
    finally:
        con.close()


def add_step(cfg, task_id, title):
    """بيضيف خطوة لمهمة ويرجع رقمها في القايمة (1، 2، 3...)."""
    con = connect(cfg)
    try:
        row = con.execute(
            "SELECT COALESCE(MAX(position), 0) AS last FROM steps WHERE task_id = ?",
            (task_id,),
        ).fetchone()
        position = row["last"] + 1
        con.execute(
            "INSERT INTO steps(task_id, title, position) VALUES (?,?,?)",
            (task_id, title, position),
        )
        con.commit()
        return position
    finally:
        con.close()


def add_note(cfg, chat_id, text):
    con = connect(cfg)
    try:
        con.execute(
            "INSERT INTO notes(text, created_at, chat_id) VALUES (?,?,?)",
            (text, _stamp(), chat_id),
        )
        con.commit()
    finally:
        con.close()


def _set_task(cfg, task_id, **fields):
    if not fields:
        return
    assignments = ", ".join(f"{key} = ?" for key in fields)
    con = connect(cfg)
    try:
        con.execute(
            f"UPDATE tasks SET {assignments} WHERE id = ?",
            list(fields.values()) + [task_id],
        )
        con.commit()
    finally:
        con.close()


def _task_exists(cfg, task_id):
    con = connect(cfg)
    try:
        return con.execute("SELECT 1 FROM tasks WHERE id = ?", (task_id,)).fetchone() is not None
    finally:
        con.close()


def _last_open_task_id(cfg):
    con = connect(cfg)
    try:
        row = con.execute(
            "SELECT id FROM tasks WHERE done = 0 ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return row["id"] if row else None
    finally:
        con.close()


# --------------------------------------------------------------------- القراءة
def _task_lines(con, task, show_steps=True):
    """بيرجع سطور عرض مهمة واحدة، وتحتها خطواتها."""
    lines = []
    title = f"#{task['id']} {task['title']}"
    if task["due_time"]:
        title += f" — {task['due_time']}"
    if task["done"]:
        title += " ✅"
    lines.append(title)
    if show_steps:
        steps = con.execute(
            "SELECT * FROM steps WHERE task_id = ? ORDER BY position, id", (task["id"],)
        ).fetchall()
        for number, step in enumerate(steps, start=1):
            mark = "☑" if step["done"] else "☐"
            lines.append(f"   {mark} {number}. {step['title']}")
    return lines


def today_text(cfg, now=None):
    now = now or datetime.now()
    day = now.date().isoformat()
    con = connect(cfg)
    try:
        tasks = con.execute(
            "SELECT * FROM tasks WHERE day = ? "
            "ORDER BY done, COALESCE(due_time, '99:99'), id",
            (day,),
        ).fetchall()
        if not tasks:
            return (
                "مفيش مهام النهاردة.\n"
                "ضيف واحدة: ضيف مهمة مراجعة المخزون النهاردة 10"
            )
        open_count = sum(1 for task in tasks if not task["done"])
        lines = [
            f"شغلك النهاردة ({arabic.format_date(now.date())}) — "
            f"{arabic.count_text(len(tasks))}، {open_count} لسه مفتوحة:"
        ]
        for task in tasks:
            lines.extend(_task_lines(con, task))
        return "\n".join(lines)
    finally:
        con.close()


def week_end(today):
    """آخر يوم في الأسبوع دا. الأسبوع عندنا بيبدأ من النهاردة وبيخلص يوم الجمعة."""
    return today + timedelta(days=(4 - today.weekday()) % 7)


def week_text(cfg, now=None):
    now = now or datetime.now()
    today = now.date()
    end = week_end(today)
    con = connect(cfg)
    try:
        dated = con.execute(
            "SELECT * FROM tasks WHERE done = 0 AND day IS NOT NULL AND day BETWEEN ? AND ? "
            "ORDER BY day, COALESCE(due_time, '99:99'), id",
            (today.isoformat(), end.isoformat()),
        ).fetchall()
        undated = con.execute(
            "SELECT * FROM tasks WHERE done = 0 AND day IS NULL ORDER BY id"
        ).fetchall()
        if not dated and not undated:
            return "مفيش حاجة فاضلة الأسبوع دا. كله خلص 👌"

        lines = [
            f"فاضل الأسبوع دا ({arabic.format_date(today)} ← {arabic.format_date(end)}):"
        ]
        current_day = None
        for task in dated:
            if task["day"] != current_day:
                current_day = task["day"]
                lines.append("")
                lines.append("📅 " + arabic.format_date(date.fromisoformat(current_day)))
            lines.extend(_task_lines(con, task))

        if undated:
            lines.append("")
            lines.append(f"من غير يوم ({len(undated)}):")
            for task in undated:
                lines.append(f"#{task['id']} {task['title']}")
        return "\n".join(lines)
    finally:
        con.close()


def steps_text(cfg, text):
    norm = arabic.normalize(text)
    match = re.search(r"(?:مهمه|مهمة|تاسك|#)\s*(\d+)", norm)
    numbers = re.findall(r"\d+", norm)
    task_id = int(match.group(1)) if match else (int(numbers[0]) if numbers else None)
    if not task_id:
        return "خطوات أنهي مهمة؟ اكتب: خطوات مهمة 1"

    con = connect(cfg)
    try:
        task = con.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not task:
            return f"مفيش مهمة بالرقم #{task_id}."
        steps = con.execute(
            "SELECT * FROM steps WHERE task_id = ? ORDER BY position, id", (task_id,)
        ).fetchall()
        if not steps:
            return (
                f"مهمة #{task_id} ({task['title']}) ملهاش خطوات لسه.\n"
                f"ضيف خطوة: ضيف خطوة لمهمة {task_id} اتصل بالمورد"
            )
        lines = [f"خطوات مهمة #{task_id} — {task['title']}:"]
        for number, step in enumerate(steps, start=1):
            mark = "☑" if step["done"] else "☐"
            lines.append(f"{mark} {number}. {step['title']}")
        return "\n".join(lines)
    finally:
        con.close()


def notes_text(cfg, limit=10):
    con = connect(cfg)
    try:
        rows = con.execute(
            "SELECT * FROM notes ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        if not rows:
            return "مفيش ملاحظات. اكتب: ملاحظة: المورد بيجهز الطلب يومين"
        lines = [f"آخر {len(rows)} ملاحظة:"]
        for note in rows:
            lines.append(f"• {note['text']}  ({note['created_at'][5:16]})")
        return "\n".join(lines)
    finally:
        con.close()


# --------------------------------------------------------------------- الأفعال
def _clean_title(text, stop_words):
    """بيشيل كلمات الأمر والوقت، ويسيب العنوان اللي انت كتبته."""
    kept = []
    for token in text.split():
        norm = arabic.normalize(token)
        if norm in stop_words or arabic.is_time_word(token):
            continue
        kept.append(token)
    return re.sub(r"\s+", " ", " ".join(kept)).strip(" -:،.")


def _has_time(text):
    norm = arabic.normalize(text)
    return (
        arabic.parse_time_of_day(norm) is not None
        or arabic.parse_duration(norm) is not None
    )


def add_task_reply(cfg, chat_id, text, now=None):
    now = now or datetime.now()
    title = _clean_title(text, _TASK_WORDS)
    if not title:
        return "مهمة إيه؟ اكتب: ضيف مهمة مراجعة المخزون بكرة 10"

    when, _ = arabic.parse_when(text, now)
    day = when.date().isoformat() if when else None
    due_time = when.strftime("%H:%M") if when and _has_time(text) else None

    task_id = add_task(cfg, chat_id, title, day, due_time, now)
    reply = f"ضفت المهمة #{task_id}: {title}"
    if when:
        reply += f"\nالموعد: {arabic.format_when(when, now)}"
    reply += f"\nعايز خطوات؟ اكتب: ضيف خطوة لمهمة {task_id} اتصل بالمورد"
    return reply


def add_step_reply(cfg, chat_id, text, now=None):
    norm = arabic.normalize(text)
    match = re.search(r"(?:مهمه|مهمة|تاسك|#)\s*(\d+)", norm)
    task_id = int(match.group(1)) if match else _last_open_task_id(cfg)
    if not task_id:
        return "مفيش مهام لسه. ضيف مهمة الأول: ضيف مهمة مراجعة المخزون"
    if not _task_exists(cfg, task_id):
        return f"مفيش مهمة بالرقم #{task_id}. اكتب /week تشوف اللي عندك."

    title = _clean_title(text, _STEP_WORDS)
    if not title:
        return f"الخطوة إيه؟ اكتب: ضيف خطوة لمهمة {task_id} اتصل بالمورد"

    position = add_step(cfg, task_id, title)
    return f"ضفت الخطوة {position} لمهمة #{task_id}: {title}"


def _steps_of(cfg, task_id):
    con = connect(cfg)
    try:
        return con.execute(
            "SELECT * FROM steps WHERE task_id = ? ORDER BY position, id", (task_id,)
        ).fetchall()
    finally:
        con.close()


def done_reply(cfg, text, now=None):
    now = now or datetime.now()
    norm = arabic.normalize(text)
    step_match = re.search(r"خطوه\s*(\d+)", norm)
    task_match = re.search(r"(?:مهمه|مهمة|تاسك|#)\s*(\d+)", norm)
    numbers = re.findall(r"\d+", norm)

    # «خلصت خطوة 2 في مهمة 3»
    if step_match and task_match:
        task_id = int(task_match.group(1))
        step_number = int(step_match.group(1))
        steps = _steps_of(cfg, task_id)
        if not steps:
            return f"مهمة #{task_id} ملهاش خطوات."
        if not 1 <= step_number <= len(steps):
            return f"مهمة #{task_id} عندها {len(steps)} خطوات بس."
        step = steps[step_number - 1]
        con = connect(cfg)
        try:
            con.execute("UPDATE steps SET done = 1 WHERE id = ?", (step["id"],))
            con.commit()
        finally:
            con.close()
        return f"تمام ✅ خلصت الخطوة {step_number} في مهمة #{task_id}: {step['title']}"

    # «خلصت 3» أو «خلصت المهمة 3»
    if task_match:
        task_id = int(task_match.group(1))
    elif len(numbers) == 1:
        task_id = int(numbers[0])
    else:
        return "خلصت إيه؟ اكتب: خلصت 3  أو  خلصت خطوة 2 في مهمة 3"

    if not _task_exists(cfg, task_id):
        return f"مفيش مهمة بالرقم #{task_id}."
    _set_task(cfg, task_id, done=1, done_at=_stamp(now))
    return f"تمام ✅ المهمة #{task_id} خلصت."


def postpone_reply(cfg, text, now=None):
    now = now or datetime.now()
    norm = arabic.normalize(text)
    numbers = re.findall(r"\d+", norm)
    if not numbers:
        return "أجّل أنهي مهمة؟ اكتب: أجل 3 لبكرة"

    task_id = int(numbers[0])
    if not _task_exists(cfg, task_id):
        return f"مفيش مهمة بالرقم #{task_id}."

    day = arabic.parse_day(norm, now.date()) or (now.date() + timedelta(days=1))
    _set_task(cfg, task_id, day=day.isoformat(), alerted=0)
    return f"أجّلت المهمة #{task_id} لـ {arabic.format_date(day)}"


def add_note_reply(cfg, chat_id, text):
    body = re.sub(
        r"^(?:خد\s+)?(?:ملاحظة|ملاحظه|سجل|سجّل)\s*[:：\-]?\s*", "", text.strip()
    ).strip()
    if not body:
        return "الملاحظة إيه؟ اكتب: ملاحظة: المورد بيجهز الطلب يومين"
    add_note(cfg, chat_id, body)
    return f"سجلتها 📝\n«{body}»"


# --------------------------------------------------------------------- التلقائي
def _send_due_alerts(bot, now):
    """بيبعت تنبيه للمهام اللي معادها جه النهاردة."""
    cfg = bot.cfg
    day = now.date().isoformat()
    clock = now.strftime("%H:%M")
    con = connect(cfg)
    try:
        rows = con.execute(
            "SELECT * FROM tasks WHERE day = ? AND due_time IS NOT NULL AND due_time <= ? "
            "AND done = 0 AND alerted = 0 ORDER BY due_time, id",
            (day, clock),
        ).fetchall()
        sent = []
        for task in rows:
            lines = [f"⏰ وقتها: #{task['id']} {task['title']} — {task['due_time']}"]
            steps = con.execute(
                "SELECT * FROM steps WHERE task_id = ? AND done = 0 ORDER BY position, id",
                (task["id"],),
            ).fetchall()
            for number, step in enumerate(steps, start=1):
                lines.append(f"   ☐ {number}. {step['title']}")
            chat_id = task["chat_id"] if task["chat_id"] is not None else _first_chat(con)
            if chat_id is not None:
                bot.transport.send_text(chat_id, "\n".join(lines))
            con.execute("UPDATE tasks SET alerted = 1 WHERE id = ?", (task["id"],))
            sent.append(task["id"])
        if sent:
            con.commit()
        return sent
    finally:
        con.close()


def _first_chat(con):
    row = con.execute("SELECT chat_id FROM chats ORDER BY last_seen DESC LIMIT 1").fetchone()
    return row["chat_id"] if row else None


def _send_morning_digest(bot, now):
    """رسالة واحدة كل يوم الصبح فيها شغل اليوم، في الوقت اللي في settings.json."""
    cfg = bot.cfg
    target = str(cfg.get("morning_report_time") or "08:00")
    if now.strftime("%H:%M") < target:
        return []

    con = connect(cfg)
    try:
        today = now.date().isoformat()
        if _get_state(con, "last_digest") == today:
            return []
        chats = [row["chat_id"] for row in con.execute("SELECT chat_id FROM chats").fetchall()]
        if not chats:
            return []
        _set_state(con, "last_digest", today)
        con.commit()
    finally:
        con.close()

    text = "صباح الخير ☀️\n\n" + today_text(cfg, now)
    for chat_id in chats:
        bot.transport.send_text(chat_id, text)
    return ["digest"]


def tick(bot, now=None):
    """بتتنادى كل شوية من الخلفية: تنبيهات المواعيد + رسالة الصبح."""
    now = now or datetime.now()
    return _send_due_alerts(bot, now) + _send_morning_digest(bot, now)


# --------------------------------------------------------------------- التوزيع
def handle(bot, chat_id, text):
    """بيتنادى من bot.py مع كل رسالة نصية. بيرجع الرد أو None."""
    cfg = bot.cfg
    now = datetime.now()
    norm = arabic.normalize(text)
    low = norm.lower()

    touch_chat(cfg, chat_id)

    if low.startswith("/today") or any(
        phrase in norm
        for phrase in ("شغلي النهارده", "شغل النهارده", "مهام النهارده", "مهامي النهارده", "مهام اليوم")
    ):
        return today_text(cfg, now)

    if low.startswith("/week") or (
        ("فاضل" in norm and "اسبوع" in norm) or "مهام الاسبوع" in norm or "شغل الاسبوع" in norm
    ):
        return week_text(cfg, now)

    if low.startswith("/notes") or norm in ("ملاحظاتي", "الملاحظات"):
        return notes_text(cfg)

    if norm.startswith("ملاحظه") or norm.startswith("سجل"):
        return add_note_reply(cfg, chat_id, text)

    if low.startswith("/done") or norm.startswith("خلصت") or norm.startswith("خلاص"):
        return done_reply(cfg, text, now)

    if low.startswith("/later") or norm.startswith("اجل") or norm.startswith("اخر"):
        return postpone_reply(cfg, text, now)

    if "خطوات" in norm:
        return steps_text(cfg, text)

    if norm.startswith("ضيف خطوه") or norm.startswith("اضف خطوه") or "خطوه جديده" in norm:
        return add_step_reply(cfg, chat_id, text, now)

    if (
        norm.startswith("ضيف")
        or norm.startswith("مهمه")
        or norm.startswith("اعمل")
        or low.startswith("/add")
        or "مهمه جديده" in norm
    ):
        return add_task_reply(cfg, chat_id, text, now)

    return None
