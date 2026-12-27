# -*- coding: utf-8 -*-
"""העלאה לימות המשיח, עם ניסיונות חוזרים ובדיקת תשובה."""
import json
import os
import urllib.parse

from .util import http_post, log, retry

API = "https://www.call2all.co.il/ym/api/"


class Yemot:
    def __init__(self, number, password):
        self.token = f"{number}:{password}"

    @staticmethod
    def _check(resp):
        try:
            j = json.loads(resp)
        except ValueError:
            raise RuntimeError("תשובה לא צפויה מימות: " + resp[:200])
        if j.get("responseStatus") != "OK":
            j.pop("token", None)
            raise RuntimeError("פעולה בימות נכשלה: " + json.dumps(j, ensure_ascii=False)[:300])
        return j

    def _form(self, method, data):
        body = urllib.parse.urlencode({"token": self.token, **data}).encode("utf-8")
        return self._check(http_post(API + method, body))

    def check_login(self):
        return retry(lambda: self._form("GetSession", {}), tries=3, what="התחברות לימות")

    def upload_audio(self, path, file_path):
        """מעלה קובץ שמע. ימות ממירה אותו לפורמט הטלפוני (convertAudio=1)."""
        with open(file_path, "rb") as f:
            data = f.read()

        def go():
            boundary = "----wx" + os.urandom(8).hex()
            crlf = "\r\n"
            body = b""
            for k, val in (("token", self.token), ("path", path), ("convertAudio", "1")):
                body += f'--{boundary}{crlf}Content-Disposition: form-data; name="{k}"{crlf}{crlf}{val}{crlf}'.encode()
            ext, mime = ("wav", "audio/wav") if file_path.endswith(".wav") else ("mp3", "audio/mpeg")
            body += (f'--{boundary}{crlf}Content-Disposition: form-data; name="file"; filename="a.{ext}"{crlf}'
                     f"Content-Type: {mime}{crlf}{crlf}").encode() + data + crlf.encode()
            body += f"--{boundary}--{crlf}".encode()
            return self._check(http_post(API + "UploadFile", body,
                                         {"Content-Type": f"multipart/form-data; boundary={boundary}"}))

        return retry(go, tries=4, what=f"העלאת {path}")

    def upload_text(self, path, text):
        return retry(lambda: self._form("UploadTextFile", {"what": path, "contents": text}),
                     tries=4, what=f"העלאת {path}")

    def list_files(self, path):
        """שמות הקבצים בתיקייה (רשימה ריקה אם התיקייה לא קיימת)."""
        try:
            j = self._form("GetIVR2Dir", {"path": path})
        except Exception:  # noqa: BLE001
            return []
        return [f.get("name", "") for f in j.get("files", [])]

    def newest(self, path, count=8):
        """הגדרות השלוחה והקבצים שעודכנו אחרונים."""
        return retry(lambda: self._form("GetIVR2Dir", {"path": path, "orderBy": "mtime", "orderDir": "desc",
                                                       "filesLimit": count}), tries=3, what=f"רשימת {path}")

    def upload_next(self, folder, file_path):
        """מעלה כהודעה חדשה: ימות נותנת את המספר הבא (מספור אוטומטי). מחזיר את נתיב הקובץ שנוצר."""
        with open(file_path, "rb") as f:
            data = f.read()

        def go():
            boundary = "----wx" + os.urandom(8).hex()
            crlf = "\r\n"
            body = b""
            for k, val in (("token", self.token), ("path", folder), ("convertAudio", "1"), ("autoNumbering", "true")):
                body += f'--{boundary}{crlf}Content-Disposition: form-data; name="{k}"{crlf}{crlf}{val}{crlf}'.encode()
            ext, mime = ("wav", "audio/wav") if file_path.endswith(".wav") else ("mp3", "audio/mpeg")
            body += (f'--{boundary}{crlf}Content-Disposition: form-data; name="file"; filename="a.{ext}"{crlf}'
                     f"Content-Type: {mime}{crlf}{crlf}").encode() + data + crlf.encode()
            body += f"--{boundary}--{crlf}".encode()
            return self._check(http_post(API + "UploadFile", body,
                                         {"Content-Type": f"multipart/form-data; boundary={boundary}"}))

        return retry(go, tries=2, what=f"העלאה ל-{folder}").get("path")

    def delete(self, path):
        """מחיקה שקטה: אם הקובץ לא קיים זה בסדר."""
        try:
            self._form("FileAction", {"action": "delete", "what": path})
            log("נמחק:", path)
        except Exception:  # noqa: BLE001
            pass
