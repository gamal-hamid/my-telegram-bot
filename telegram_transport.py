# -*- coding: utf-8 -*-
"""الوصلة بتاعة تليجرام.

ده الملف الوحيد في المشروع اللي يعرف حاجة عن تليجرام.
لو جبنا واتساب بعدين، بنعمل ملف تاني زي ده بالظبط، والأوامر متتلمسش.

فكرة تليجرام بسيطة: كل حاجة عبارة عن لينك واحد
    https://api.telegram.org/bot<التوكن>/<اسم_الدالة>
بتبعتله طلب HTTPS بيرجعلك JSON فيه {"ok": true, "result": ...}.

بنستخدم urllib من المكتبة القياسية، يعني مفيش أي pip install.

الدوال اللي بنستخدمها من تليجرام:
    getMe        نتأكد إن التوكن سليم
    getUpdates   نجيب الرسايل الجديدة (long polling)
    sendMessage  نبعت رسالة
    sendPhoto    نبعت صورة
    sendDocument نبعت ملف
    getFile      نعرف مكان الملف على سيرفرات تليجرام
"""
import json
import mimetypes
import os
import time
import urllib.error
import urllib.request

from transport import Incoming, Transport, TransportError

API_URL = "https://api.telegram.org/bot{token}/{method}"
FILE_URL = "https://api.telegram.org/file/bot{token}/{path}"


class TelegramTransport(Transport):
    name = "telegram"

    def __init__(self, token, log=print, timeout=40):
        super().__init__(log=log)
        self.token = token
        self.timeout = timeout
        self.offset = None

    # ------------------------------------------------------------------ أساسي
    def call(self, method, params=None, timeout=None):
        """بينادي أي دالة في تليجرام وبيرجع الـ JSON كله."""
        params = params or {}
        url = API_URL.format(token=self.token, method=method)
        data = json.dumps(params).encode("utf-8")
        req = urllib.request.Request(
            url, data=data, headers={"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = {}
            try:
                detail = json.loads(e.read().decode("utf-8"))
            except Exception:
                pass
            retry_after = (detail.get("parameters") or {}).get("retry_after")
            raise TransportError(
                detail.get("description", f"{method}: {e}"), retry_after, e.code
            )
        except urllib.error.URLError as e:
            raise TransportError(f"مش قادر أوصل لتليجرام: {e.reason}")

        if not body.get("ok"):
            raise TransportError(body.get("description", "خطأ غير معروف"))
        return body

    def get_me(self):
        return self.call("getMe")["result"]

    # ------------------------------------------------------------------ استقبال
    def get_updates(self, timeout=30):
        """long polling: تليجرام بيخلّي الطلب مفتوح لحد ما تيجي رسالة أو الوقت يخلص."""
        params = {"timeout": timeout, "allowed_updates": ["message"]}
        if self.offset is not None:
            params["offset"] = self.offset
        body = self.call("getUpdates", params, timeout=timeout + 20)

        messages = []
        for update in body.get("result") or []:
            # بنعلّم على آخر رسالة شفناها عشان مانقراهاش مرتين
            self.offset = update.get("update_id", 0) + 1
            incoming = _to_incoming(update)
            if incoming is not None:
                messages.append(incoming)
        return messages

    # ------------------------------------------------------------------ إرسال
    def send_text(self, chat_id, text):
        text = (text or "").strip()
        if not text:
            return None
        text = text[:4000]  # تليجرام بيرفض أكتر من 4096 حرف
        return self.call(
            "sendMessage",
            {"chat_id": chat_id, "text": text, "disable_web_page_preview": True},
        )

    def send_photo(self, chat_id, path, caption=None):
        return self._send_file("sendPhoto", "photo", chat_id, path, caption)

    def send_document(self, chat_id, path, caption=None):
        return self._send_file("sendDocument", "document", chat_id, path, caption)

    def resend(self, chat_id, file_id, kind="document"):
        method = "sendPhoto" if kind == "photo" else "sendDocument"
        field = "photo" if kind == "photo" else "document"
        return self.call(method, {"chat_id": chat_id, field: file_id})

    def _send_file(self, method, field, chat_id, path, caption=None):
        name = os.path.basename(path)
        boundary = "----bot" + str(int(time.time() * 1000))
        parts = [_form_field(boundary, "chat_id", str(chat_id))]
        if caption:
            parts.append(_form_field(boundary, "caption", caption[:900]))
        with open(path, "rb") as f:
            content = f.read()
        mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
        header = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{field}"; filename="{name}"\r\n'
            f"Content-Type: {mime}\r\n\r\n"
        ).encode("utf-8")
        parts.append(header + content + b"\r\n")
        parts.append(f"--{boundary}--\r\n".encode("utf-8"))
        body = b"".join(parts)

        url = API_URL.format(token=self.token, method=method)
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                answer = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raise TransportError(f"فشل رفع الملف: {e}")
        if not answer.get("ok"):
            raise TransportError(answer.get("description", "خطأ غير معروف"))
        return answer

    # ------------------------------------------------------------------ ملفات
    def download(self, file_id, dest):
        """بنسأل تليجرام عن مكان الملف، وبعدين ننزّله على الجهاز."""
        body = self.call("getFile", {"file_id": file_id})
        remote_path = body["result"]["file_path"]
        url = FILE_URL.format(token=self.token, path=remote_path)
        os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
        with urllib.request.urlopen(url, timeout=120) as resp:
            data = resp.read()
        with open(dest, "wb") as f:
            f.write(data)
        return dest


def _to_incoming(update):
    """بيحوّل رسالة تليجرام الخام لشكل Incoming الموحّد."""
    message = update.get("message") or {}
    chat_id = (message.get("chat") or {}).get("id")
    if chat_id is None:
        return None
    user_id = (message.get("from") or {}).get("id")

    if message.get("photo"):
        return Incoming(chat_id, user_id, kind="photo", file_id=message["photo"][-1]["file_id"])
    if message.get("document"):
        doc = message["document"]
        return Incoming(
            chat_id,
            user_id,
            kind="document",
            file_id=doc.get("file_id"),
            file_name=doc.get("file_name"),
        )
    if message.get("text"):
        return Incoming(chat_id, user_id, kind="text", text=message["text"])
    return Incoming(chat_id, user_id, kind="other")


def _form_field(boundary, name, value):
    return (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
        f"{value}\r\n"
    ).encode("utf-8")
