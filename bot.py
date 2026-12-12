# -*- coding: utf-8 -*-
"""نقطة التشغيل: بيقرا الإعدادات، بيفتح الوصلة، وبيوزّع الرسايل على الأوامر.

شغّله كده:
    python bot.py

أو من غير توكن، عشان تجرّب من غير ما تعمل بوت:
    python bot.py --dry-run

إزاي بيشتغل؟ (ده أهم جزء تفهمه)
1. البوت بيسأل المنصة: «في رسايل جديدة؟» — وده اسمه long polling.
2. تليجرام بيمسك الطلب مفتوح حوالي 30 ثانية. لو جات رسالة، بيرد فورًا.
3. كل رسالة بترجع بشكل موحّد اسمه Incoming: مين بعت، وأنهي شات، والنص.
4. بنشوف نص الرسالة، وبنمرّرها على الأوامر واحد واحد، وأول أمر يفهمها بيرد.
5. الأوامر نفسها متعرفةش إن فيه حاجة اسمها تليجرام — بص على transport.py.
"""
import argparse
import os
import sys
import threading
import time
import traceback
from datetime import datetime

import arabic
import cmd_files
import cmd_lab
import cmd_mine
import cmd_tasks
import config
from telegram_transport import TelegramTransport
from transport import ConsoleTransport, TransportError

# الأوامر بالترتيب: أول واحد يفهم الرسالة هو اللي بيرد
MODULES = [cmd_tasks, cmd_lab, cmd_mine]

# الوصلات المتاحة. لو جبنا واتساب بعدين، بنضيف سطر هنا وخلاص.
TRANSPORTS = {
    "telegram": TelegramTransport,
}

WELCOME = (
    "أهلاً 👋\n"
    "أنا البوت بتاعك، وشغال على اللابتوب بتاعك انت.\n"
    "اكتب /help تشوف أقدر أعمل إيه."
)

HELP_TEXT = (
    "أقدر أعمل 4 حاجات:\n\n"
    "1) تنظيم شغلك\n"
    f"{cmd_tasks.HELP}\n\n"
    "2) أسئلة عن المعمل\n"
    f"{cmd_lab.HELP}\n\n"
    "3) ملفات\n"
    f"{cmd_files.HELP}\n\n"
    "4) أمر بتاعك انت\n"
    "اكتب /mine — وتلاقي مكانه في ملف cmd_mine.py\n\n"
    "ولما تحتاج رقمك في تليجرام: /id"
)


def log(message):
    print(f"[{datetime.now():%H:%M:%S}] {message}", flush=True)


class Bot:
    def __init__(self, cfg, transport):
        self.cfg = cfg
        self.transport = transport

    # ---------------------------------------------------------------- أمان
    def allowed(self, user_id):
        """مين مسموح يكلم البوت؟

        البوت **مقفول افتراضيًا**: ليستة فاضية معناها مفيش حد مسموح، مش الكل مسموح.
        ليه؟ لأن البوت بيقرا قاعدة بيانات المعمل ويبعت ملفات محفوظة،
        فمينفعش أي حد يلاقيه شغال على شبكة وياخد منه حاجة.

        عشان تفتحه لنفسك: ابعتله أول رسالة، هيرد عليك برقمك، وحطه في
        allowed_user_ids في settings.json وشغّله تاني.
        """
        allowed = {str(x) for x in (self.cfg.get("allowed_user_ids") or [])}
        if user_id is None:
            return False
        return str(user_id) in allowed

    def access_message(self, user_id):
        """الرد على أي حد مش مسموح.

        لو الليستة فاضية (يعني البوت لسه مقفول)، بنقوله رقمه وازاي يعرّف نفسه،
        من غير ما يوصله أي حاجة تانية. ولو الليستة متظبطة، بنرفضه بسطر قصير.
        """
        allowed = self.cfg.get("allowed_user_ids") or []
        if not allowed:
            return (
                f"البوت مقفول. رقمك في تليجرام: {user_id} — حطّه في settings.json "
                f'كده: "allowed_user_ids": [{user_id}] وبعدين شغّل البوت تاني.'
            )
        return "البوت ده مش متاح للحساب ده."

    def reply(self, chat_id, text):
        if not text:
            return
        try:
            self.transport.send_text(chat_id, text)
        except TransportError as error:
            log(f"مش قادر أبعت رسالة: {error}")

    # ---------------------------------------------------------------- الرسايل
    def handle_incoming(self, incoming):
        if incoming.chat_id is None:
            return
        if not self.allowed(incoming.user_id):
            log(f"رفضت رسالة من حساب مش مسموح: {incoming.user_id}")
            self.reply(incoming.chat_id, self.access_message(incoming.user_id))
            return

        if incoming.kind == "text":
            self.handle_text(incoming.chat_id, incoming.user_id, incoming.text)
        elif incoming.kind in ("photo", "document"):
            self.handle_media(incoming)
        else:
            self.reply(incoming.chat_id, "مقدرش أستقبل النوع ده. ابعتلي نص أو صورة أو ملف.")

    def handle_media(self, incoming):
        try:
            reply = cmd_files.handle_media(self, incoming)
        except Exception:
            log("خطأ في حفظ الملف:\n" + traceback.format_exc())
            reply = "حصلت مشكلة وأنا بحفظ الملف. جرّب تبعته تاني."
        self.reply(incoming.chat_id, reply)

    def handle_text(self, chat_id, user_id, text):
        if not self.allowed(user_id):
            # في التشغيل العادي الرد بيتبعت من handle_incoming
            log(f"رفضت رسالة من حساب مش مسموح: {user_id}")
            return
        norm = arabic.normalize(text)
        low = norm.lower()

        if low.startswith("/start") or norm in ("سلام", "هلا", "ابدأ"):
            return self.reply(chat_id, WELCOME)
        if low.startswith("/help") or norm in ("مساعده", "مساعدة"):
            return self.reply(chat_id, HELP_TEXT)
        if low.startswith("/id"):
            return self.reply(
                chat_id,
                f"رقمك في تليجرام: {user_id}\n"
                f"رقم الشات: {chat_id}\n"
                "حط الرقم الأول في allowed_user_ids في settings.json لو عايز البوت يرد عليك انت بس.",
            )
        if low.startswith("/files"):
            return self.reply(chat_id, cmd_files.list_text(self.cfg))
        if low.startswith("/send"):
            parts = text.split(maxsplit=1)
            query = parts[1] if len(parts) > 1 else ""
            return self.reply(chat_id, cmd_files.send_back(self, chat_id, query))

        # الأوامر بتاعة المشروع: كل واحد بيرجع نص أو None
        for module in MODULES:
            try:
                reply = module.handle(self, chat_id, text)
            except Exception:
                log(f"خطأ في {module.__name__}:\n" + traceback.format_exc())
                reply = "حصلت مشكلة في الأمر ده. جرّب تاني."
            if reply:
                return self.reply(chat_id, reply)

        self.reply(chat_id, "مش فاهم الرسالة دي. اكتب /help تشوف أقدر أعمل إيه.")


# -------------------------------------------------------------------- الخلفية
def background_worker(bot, stop_event):
    """خيط في الخلفية بيمر كل 30 ثانية: تنبيهات المواعيد + رسالة الصبح.

    ليه في الخلفية؟ عشان البوت مش بيستنى رسالة منك عشان يفتكر المواعيد،
    بيفضل صاحي في الخلفية ويشوف الساعة.
    """
    while not stop_event.wait(30):
        try:
            cmd_tasks.tick(bot)
        except Exception:
            log("خطأ في التنبيهات:\n" + traceback.format_exc())


def poll(bot, poll_timeout=30):
    log("البوت شغال. سيب الشباك ده مفتوح (أو اقفل الشاشة، مش تقفل البرنامج).")
    while True:
        try:
            messages = bot.transport.get_updates(timeout=poll_timeout)
        except TransportError as error:
            wait = error.retry_after or 5
            log(f"المنصة رفضت الطلب: {error.description} — هجرب تاني بعد {wait} ثانية")
            time.sleep(wait)
            continue
        except Exception as error:
            log(f"مشكلة في الشبكة: {error} — هجرب تاني بعد 5 ثواني")
            time.sleep(5)
            continue

        for incoming in messages:
            try:
                bot.handle_incoming(incoming)
            except Exception:
                log("خطأ في معالجة رسالة:\n" + traceback.format_exc())


# -------------------------------------------------------------------- التجربة
def dry_run(cfg):
    """وضع التجربة: من غير توكن ومن غير إنترنت.

    بنستخدم ConsoleTransport بدل تليجرام، والردود بتتطبع على الشاشة.
    لاحظ إن الأوامر نفسها مش عارفة الفرق — ودي فايدة فصل الوصلة.
    """
    # في وضع التجربة انت اللي بتكتب، فبنعتبر رقم 0 مسموح.
    # ده في التجربة بس — التشغيل الحقيقي بيفضل مقفول لحد ما تحط رقمك.
    if not cfg.get("allowed_user_ids"):
        cfg["allowed_user_ids"] = [0]

    transport = ConsoleTransport(log=log)
    bot = Bot(cfg, transport)
    log("وضع التجربة: اكتب أي رسالة واضغط Enter، وشوف البوت كان هيرد بإيه.")
    log("اكتب «خروج» عشان تقفل.")
    interactive = sys.stdin.isatty()
    while True:
        try:
            if interactive:
                print("\n> ", end="", flush=True)
            line = sys.stdin.readline()
        except KeyboardInterrupt:
            break
        if not line:
            break
        line = line.strip()
        if not line:
            continue
        if line in ("خروج", "exit", "quit"):
            break
        bot.handle_text(0, 0, line)
    log("قفلت وضع التجربة.")
    return 0


# -------------------------------------------------------------------- التشغيل
def build_transport(cfg):
    """بيفتح الوصلة اللي مكتوبة في settings.json (telegram دلوقتي)."""
    name = (cfg.get("transport") or "telegram").strip()
    if name not in TRANSPORTS:
        raise SystemExit(
            f"مفيش منصة اسمها «{name}». المتاح: {', '.join(TRANSPORTS)}"
        )
    if name == "telegram":
        token = (cfg.get("token") or "").strip()
        if not token or "ضع" in token or token.upper().startswith("PUT"):
            raise SystemExit(
                "مفيش توكن في settings.json. هاته من BotFather وحطه في الخانة token."
            )
        return TelegramTransport(token, log=log)
    raise SystemExit(f"المنصة {name} لسه مش متظبطة.")


def main(argv=None):
    parser = argparse.ArgumentParser(description="البوت بتاعك")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="تجربة من غير توكن: بيطبع الردود بدل ما يبعتها",
    )
    args = parser.parse_args(argv)

    if os.name == "nt":
        # عشان العربي يطبع صح في شباك الأوامر على ويندوز
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    # في وضع التجربة بنشتغل من غير settings.json لو مش موجود
    cfg = config.load(allow_missing=args.dry_run)

    if args.dry_run:
        return dry_run(cfg)

    try:
        transport = build_transport(cfg)
    except SystemExit as error:
        log(str(error))
        return 2

    try:
        me = transport.get_me()
    except TransportError as error:
        log(f"التوكن مش شغال: {error.description}")
        return 2
    log(f"متصل باسم @{me.get('username', '?')}")

    bot = Bot(cfg, transport)
    stop_event = threading.Event()
    threading.Thread(
        target=background_worker, args=(bot, stop_event), daemon=True
    ).start()

    # أول ما يفتح: لو فيه تنبيهات فاتت أو رسالة صبح لسه ما اتبعتتش، تتبعت
    try:
        cmd_tasks.tick(bot)
    except Exception:
        log("خطأ في أول تشغيل:\n" + traceback.format_exc())

    try:
        poll(bot)
    except KeyboardInterrupt:
        log("قفلت البوت.")
    finally:
        stop_event.set()
    return 0


if __name__ == "__main__":
    sys.exit(main())
