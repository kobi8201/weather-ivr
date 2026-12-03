# -*- coding: utf-8 -*-
"""בדיקה: מה יש בפועל בשלוחות בימות המשיח (לא מדפיס סיסמאות)."""
import json
import os
import sys
import urllib.parse
import urllib.request

API = "https://www.call2all.co.il/ym/api/"
token = f"{os.environ['YEMOT_NUMBER']}:{os.environ['YEMOT_PASSWORD']}"


def call(method, **params):
    url = API + method + "?" + urllib.parse.urlencode({"token": token, **params})
    with urllib.request.urlopen(url, timeout=30) as r:
        txt = r.read().decode("utf-8")
    try:
        j = json.loads(txt)
    except ValueError:
        return txt[:500]
    j.pop("token", None)
    return j


for path in sys.argv[1:] or ["ivr2:/", "ivr2:/00", "ivr2:/00/7"]:
    print("=" * 10, path)
    res = call("GetIVR2Dir", path=path)
    if isinstance(res, dict):
        print("status:", res.get("responseStatus"), res.get("message", ""))
        print("ini:", res.get("thisPath"), res.get("extType"), json.dumps(res.get("ini", ""), ensure_ascii=False)[:400])
        print("dirs:", [d.get("name") for d in res.get("dirs", []) if len(d.get("name","")) < 6])
        files = res.get("files", [])
        print("files count:", len(files))
        if files:
            ms = sorted(f.get("mtime", "") [6:10] + f.get("mtime", "")[3:5] + f.get("mtime", "")[:2] for f in files)
            print("oldest/newest dates:", ms[0], ms[-1])
        for f in files:
            if not f.get("name", "").startswith("8"):
                print("  file:", f.get("name"), f.get("size"), f.get("mtime"))
    else:
        print(res)
    ini = call("GetTextFile", what=path.rstrip("/") + "/ext.ini")
    print("ext.ini:", json.dumps(ini, ensure_ascii=False)[:500])
