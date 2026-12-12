# -*- coding: utf-8 -*-
"""فهم العربي: الأرقام، والوقت، والتواريخ.

الفكرة كلها في دالة واحدة اسمها normalize:
- بتحوّل الأرقام العربية (١٢٣) لإنجليزي (123).
- بتشيل التشكيل والتطويل.
- بتوحّد الهمزات والتاء المربوطة (أ/إ/آ ← ا، ى ← ي، ة ← ه).
- بتشيل علامات الترقيم.

بعد كده أي مقارنة نص بتبقى سهلة، وبنقدر ندوّر على كلمات زي «بكرة» و«بعد»
من غير ما نقلق من طريقة الكتابة.
"""
import re
from datetime import datetime, time, timedelta

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

# أسماء الأيام زي ما بتتكتب في الكلام ← رقم اليوم في بايثون (الاتنين = 0)
WEEKDAYS = {
    "السبت": 5,
    "الاحد": 6,
    "الاثنين": 0,
    "الاتنين": 0,
    "التنين": 0,
    "الثلاثاء": 1,
    "الثلاث": 1,
    "الاربعاء": 2,
    "الاربع": 2,
    "الخميس": 3,
    "الجمعه": 4,
}

# للعرض على الشاشة (بالهمزات الصح)
WEEKDAY_NAMES = [
    "الاثنين",
    "الثلاثاء",
    "الأربعاء",
    "الخميس",
    "الجمعة",
    "السبت",
    "الأحد",
]

# وحدات الوقت: (شكل الكلمة، عدد الدقايق). المثنى لازم يبقى قبل المفرد.
_DUR_UNITS = [
    (r"دقايق|دقيقه|دقيق", 1),
    (r"ساعتين", 120),
    (r"ساعات|ساعه|ساع", 60),
    (r"يومين", 2880),
    (r"ايام|يوم", 1440),
    (r"اسبوعين", 20160),
    (r"اسابيع|اسبوع", 10080),
    (r"شهرين", 86400),
    (r"شهور|شهر", 43200),
]

# أرقام بالكلام
_WORD_NUM = {
    "نص": 0.5,
    "نصف": 0.5,
    "ربع": 0.25,
    "واحد": 1,
    "اتنين": 2,
    "تلاته": 3,
    "تلات": 3,
    "اربعه": 4,
    "خمسه": 5,
    "سته": 6,
    "سبعه": 7,
    "تمانيه": 8,
    "تسعه": 9,
    "عشره": 10,
}

_AM_WORDS = r"(صباح|الصبح|الفجر|قبل الضهر|قبل الظهر)"
_PM_WORDS = r"(مساء|بالليل|الليل|بليل|بعد الضهر|بعد الظهر|العصر|المغرب|العشا)"


def normalize(text):
    """بيظبط النص للمقارنة. متستخدمهوش للعرض."""
    if not text:
        return ""
    text = str(text).translate(_DIGITS)
    text = re.sub(r"[\u0617-\u061A\u064B-\u0652\u0670\u0640]", "", text)  # تشكيل
    for a, b in (
        ("أ", "ا"),
        ("إ", "ا"),
        ("آ", "ا"),
        ("ى", "ي"),
        ("ة", "ه"),
        ("ؤ", "و"),
        ("ئ", "ي"),
    ):
        text = text.replace(a, b)
    text = text.replace("؟", " ").replace("?", " ").replace("،", " ").replace(",", " ")
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    return text.strip()


def parse_duration(norm):
    """لو الكلام فيه مدة («بعد ساعتين»، «بعد ٣٠ دقيقة») بيرجعها timedelta."""
    m = re.search(r"(?:^|\s)بعد(?:\s|$)", norm)
    if not m:
        return None
    tail = norm[m.end():]

    for pattern, minutes in _DUR_UNITS:
        # (?<!ال) عشان «الساعه» متتحسبش مدة في «بعد بكرة الساعة 8»
        um = re.search(r"(?<!ال)(?:" + pattern + r")", tail)
        if not um:
            continue
        before = tail[: um.start()].strip()
        after = tail[um.end():].strip()

        amount = None
        nm = re.search(r"(\d+(?:\.\d+)?)", before)
        if nm:
            amount = float(nm.group(1))
        else:
            for word, value in _WORD_NUM.items():
                if re.search(r"(?:^|\s)" + word + r"(?:\s|$)", before):
                    amount = value
                    break
        if amount is None:
            amount = 1.0

        # «بعد ساعه ونص» / «بعد ساعه الا ربع»
        if re.match(r"(?:و\s*)?نص(?:\s|$)", after):
            amount += 0.5
        elif re.match(r"(?:الا|إلا)\s*ربع(?:\s|$)", after):
            amount -= 0.25

        if amount <= 0:
            return None
        return timedelta(minutes=round(amount * minutes))
    return None


def parse_day(norm, today):
    """لو الكلام فيه يوم («بكرة»، «الجمعة الجاية») بيرجع تاريخه."""
    if re.search(r"بعد\s*بكره", norm):
        return today + timedelta(days=2)
    if "بكره" in norm:
        return today + timedelta(days=1)
    if re.search(r"النهارده|النهاردة|دلوقتي", norm):
        return today
    if re.search(r"امبارح|امس", norm):
        return today - timedelta(days=1)

    for name, weekday in WEEKDAYS.items():
        if re.search(r"(?:^|\s)" + name + r"(?:\s|$)", norm):
            delta = (weekday - today.weekday()) % 7
            if delta == 0:
                delta = 7  # لو النهاردة نفس اليوم، تتحسب الأسبوع الجاي
            return today + timedelta(days=delta)
    return None


def parse_time_of_day(norm):
    """بيرجع (ساعة، دقيقة) زي ما اتكتبوا، من غير ما يحدد صباح ولا مساء."""
    patterns = [
        r"الساعه\s*(\d{1,2})(?::(\d{1,2}))?",
        r"(?<![\d:])(\d{1,2}):(\d{1,2})",
        r"(?<![\d:])(\d{1,2})(?![\d:])",
    ]
    for pattern in patterns:
        m = re.search(pattern, norm)
        if not m:
            continue
        hour = int(m.group(1))
        minute = int(m.group(2)) if (m.lastindex or 0) >= 2 and m.group(2) else 0
        if not (0 <= hour <= 24) or not (0 <= minute <= 59):
            return None
        tail = norm[m.end(): m.end() + 12]
        if re.match(r"\s*(?:و\s*)?نص", tail):
            minute = 30
        return hour, minute
    return None


def meridiem(norm):
    """صباح ولا مساء؟ None يعني مفيش علامة، وساعتها بنستخدم القاعدة الافتراضية."""
    if re.search(_AM_WORDS, norm):
        return "am"
    if re.search(_PM_WORDS, norm):
        return "pm"
    if re.search(r"(?:^|\s)ص(?:\s|$)", norm):
        return "am"
    if re.search(r"(?:^|\s)م(?:\s|$)", norm):
        return "pm"
    return None


def apply_meridiem(hour, marker):
    """بيحوّل الساعة لنظام 24 ساعة.

    القاعدة الافتراضية (لما مفيش ص/م): من 1 لـ 7 تتحسب مساءً،
    ومن 8 لـ 12 تتحسب صباحًا. يعني «فكرني بكرة 10» = 10 الصبح،
    و«فكرني الساعة 5» = 5 العصر.
    """
    if hour == 24:
        hour = 0
    if marker == "am":
        return 0 if hour == 12 else hour % 24
    if marker == "pm":
        return hour + 12 if hour < 12 else hour
    if 1 <= hour <= 7:
        return hour + 12
    return hour


def parse_when(text, now=None, default_hour=9):
    """قلب الموضوع: بياخد كلام المستخدم ويرجع (وقت، شرح) أو (None، سبب).

    مثال: parse_when("فكرني بكرة 10") ← 2026-12-13 10:00
    """
    now = now or datetime.now()
    norm = normalize(text)

    delta = parse_duration(norm)
    if delta is not None:
        return now + delta, "بعد " + human_delta(delta)

    day = parse_day(norm, now.date())
    tod = parse_time_of_day(norm)

    if tod is None:
        if day is None:
            return None, "مفيش وقت في الكلام"
        hour, minute = default_hour, 0
    else:
        hour, minute = tod

    hour = apply_meridiem(hour, meridiem(norm))
    if not (0 <= hour <= 23):
        return None, "الساعة مش مفهومة"

    when = datetime.combine(day or now.date(), time(hour=hour, minute=minute))
    if day is None and when <= now:
        # الوقت عدّى النهاردة، فالأكيد إنه يقصد بكرة
        when += timedelta(days=1)
    return when, ""


def human_delta(delta):
    minutes = int(delta.total_seconds() // 60)
    if minutes < 60:
        return f"{minutes} دقيقة"
    hours = minutes / 60
    if abs(hours - 0.5) < 0.01:
        return "نص ساعة"
    if abs(hours - 1) < 0.01:
        return "ساعة"
    if abs(hours - 2) < 0.01:
        return "ساعتين"
    if abs(hours - round(hours)) < 0.01:
        return f"{int(hours)} ساعات"
    return f"{hours:.1f} ساعة"


def clock_text(when):
    """10:30 صباحًا / 5:00 مساءً"""
    hour12 = when.hour % 12 or 12
    suffix = "صباحًا" if when.hour < 12 else "مساءً"
    return f"{hour12}:{when.minute:02d} {suffix}"


def format_when(when, now=None):
    """«بكرة الساعة 10:00 صباحًا» — بصيغة مفهومة مش تاريخ خام."""
    now = now or datetime.now()
    days = (when.date() - now.date()).days
    if days == 0:
        day_text = "النهاردة"
    elif days == 1:
        day_text = "بكرة"
    elif days == 2:
        day_text = "بعد بكرة"
    elif days == -1:
        day_text = "امبارح"
    elif 3 <= days <= 6:
        day_text = "يوم " + WEEKDAY_NAMES[when.weekday()]
    else:
        day_text = f"{when.day}/{when.month}"
    return f"{day_text} الساعة {clock_text(when)}"


def format_money(value, currency="ج.م"):
    value = float(value or 0)
    if abs(value - round(value)) < 0.005:
        text = f"{int(round(value)):,}"
    else:
        text = f"{value:,.2f}"
    return f"{text} {currency}"


def format_count(value):
    return f"{int(value or 0):,}"


# ---------------------------------------------------------------------------
# كلمات الوقت: بنستخدمها عشان نعرف نشيل الوقت من نص المهمة
# («ضيف مهمة مراجعة المخزون بكرة 10» ← «مراجعة المخزون»)
# ---------------------------------------------------------------------------
TIME_WORDS = {
    "بكره", "النهارده", "امبارح", "بعد", "الساعه", "الصبح", "صباحا", "صباحًا",
    "العصر", "بالليل", "مساء", "مساءً", "الليل", "بليل", "الظهر", "الضهر",
    "الجمعه", "السبت", "الاحد", "الاتنين", "الاثنين", "الثلاثاء", "الاربعاء",
    "الخميس", "الجاي", "الجيه", "الجاية", "ونص", "نص", "ربع", "الا",
    "ساعه", "ساعتين", "ساعات", "دقيقه", "دقايق", "يوم", "يومين", "ايام",
    "اسبوع", "اسبوعين", "اسابيع", "شهر", "شهرين", "شهور", "من", "الساعة",
}


def is_time_word(token):
    """الكلمة دي وقت ولا كلام عادي؟"""
    if not token:
        return False
    if token.isdigit():
        return True
    if re.fullmatch(r"\d{1,2}:\d{1,2}", token):
        return True
    return normalize(token) in TIME_WORDS


def count_text(number, single="مهمة", dual="مهمتين", plural="مهام"):
    """«مهمة واحدة» / «مهمتين» / «5 مهام» — بدل «1 مهمة»."""
    if number == 1:
        return f"{single} واحدة"
    if number == 2:
        return dual
    return f"{number} {plural}"


def format_date(day):
    """«الجمعة 18/12»"""
    return f"{WEEKDAY_NAMES[day.weekday()]} {day.day}/{day.month}"
