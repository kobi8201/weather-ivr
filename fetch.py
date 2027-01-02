# -*- coding: utf-8 -*-
"""מוריד הקלטה של המהדורה מהקו, כדי לשלוח אותה לבדיקה. קריאה בלבד - לא משנה דבר בקו.

  python fetch.py 106363
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request

from wx.yemot import API

name = sys.argv[1]
if not re.fullmatch(r"\d{1,9}", name):
    sys.exit("צריך מספר קובץ בלבד")
with open("config.json", encoding="utf-8") as f:
    cfg = json.load(f)
path = cfg["yemot"]["base"].rstrip("/") + cfg["edition"]["path"].rstrip("/") + f"/{name}.wav"
token = os.environ["EDITION_YEMOT_NUMBER"] + ":" + os.environ["EDITION_YEMOT_PASSWORD"]
body = urllib.parse.urlencode({"token": token, "path": path}).encode()
with urllib.request.urlopen(urllib.request.Request(API + "DownloadFile", data=body), timeout=60) as r:
    data = r.read()
if data[:4] != b"RIFF":
    sys.exit("לא התקבל קובץ שמע מהקו")
with open("fetched.wav", "wb") as f:
    f.write(data)
print("הורד:", path, len(data))
