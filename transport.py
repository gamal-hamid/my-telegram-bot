# -*- coding: utf-8 -*-
"""الواجهة بين البوت وبين أي منصة محادثة: تليجرام دلوقتي، واتساب بعدين.

القاعدة اللي بنمشي عليها في المشروع ده:

    الأوامر (cmd_reminders, cmd_lab, cmd_files, cmd_mine) متعرفش حاجة عن تليجرام.
    هي بس بتاخد (البوت، رقم الشات، النص) وبترجع نص.

    والمنصة بتتكلم مع البوت من خلال 7 دوال بس، اللي في الكلاس Transport تحت.

ليه ده مهم؟ عشان انت قلت تليجرام دلوقتي وواتساب بعدين. لما نيجي نضيف واتساب:

    1. نعمل ملف جديد whatsapp_transport.py فيه كلاس WhatsAppTransport
       بنفس الدوال السبعة دي، بس بينده على واتساب.
    2. نضيفه في TRANSPORTS في bot.py.
    3. خلاص. كل الأوامر شغالة زي ما هي، من غير ما نلمس سطر واحد فيها.

ودي كمان طريقة تفكير تنفعك في أي مشروع: افصل «اللي بيعمله البرنامج»
عن «اللي بيوصّله للناس». لما تفصلهم، تقدر تبدّل الوصلة من غير ما تعيد كتابة البرنامج.
"""
import os


class TransportError(Exception):
    """أي مشكلة في الوصلة: توكن غلط، إنترنت واقع، المنصة رفضت الطلب."""

    def __init__(self, description, retry_after=None, code=None):
        super().__init__(description)
        self.description = description
        self.retry_after = retry_after
        self.code = code


class Incoming:
    """رسالة جاية من أي منصة، بشكل واحد مهما كانت المنصة.

    kind واحد من: text / photo / document / other
    """

    def __init__(self, chat_id, user_id, kind="text", text="", file_id=None, file_name=None):
        self.chat_id = chat_id
        self.user_id = user_id
        self.kind = kind
        self.text = text or ""
        self.file_id = file_id
        self.file_name = file_name

    def __repr__(self):
        return f"Incoming(kind={self.kind}, chat={self.chat_id}, text={self.text!r})"


class Transport:
    """الواجهة. أي منصة جديدة بتعمل كلاس بيرث من ده وبيغطي الدوال دي."""

    name = "?"

    def __init__(self, log=print):
        self.log = log

    def get_me(self):
        """معلومات البوت نفسه (الاسم/اليوزر) عشان نتأكد إن الوصلة شغالة."""
        return {}

    def get_updates(self, timeout=30):
        """بيرجع ليستة من Incoming. الوصلة هي اللي مسؤولة عن إنها متكررش رسالة."""
        return []

    def send_text(self, chat_id, text):
        raise NotImplementedError

    def send_photo(self, chat_id, path, caption=None):
        raise NotImplementedError

    def send_document(self, chat_id, path, caption=None):
        raise NotImplementedError

    def resend(self, chat_id, file_id, kind="document"):
        """يبعت ملف متحفظ عند المنصة نفسها من غير ما ينزّله على الجهاز."""
        raise NotImplementedError

    def download(self, file_id, dest):
        """ينزّل ملف المنصة على الجهاز. بيرجع مسار الملف."""
        raise NotImplementedError


class ConsoleTransport(Transport):
    """منصة وهمية للتجربة: بترد على الشاشة بدل ما تبعت حاجة.

    دي اللي بتشتغل لما تكتب: python bot.py --dry-run
    """

    name = "console"

    def send_text(self, chat_id, text):
        self.log(f"[تجربة] كان هيتبعت لـ {chat_id}:\n{text}")

    def send_photo(self, chat_id, path, caption=None):
        self.log(f"[تجربة] كان هيتبعت صورة لـ {chat_id}: {os.path.basename(path)}")

    def send_document(self, chat_id, path, caption=None):
        self.log(f"[تجربة] كان هيتبعت ملف لـ {chat_id}: {os.path.basename(path)}")

    def resend(self, chat_id, file_id, kind="document"):
        self.log(f"[تجربة] كان هيتبعت {kind} محفوظ لـ {chat_id}: {file_id}")

    def download(self, file_id, dest):
        os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
        with open(dest, "wb") as f:
            f.write(b"dry-run")
        return dest
