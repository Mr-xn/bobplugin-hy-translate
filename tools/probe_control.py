#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Control: is the endpoint still behaving, or are we rate-limited?"""
import json, urllib.request, urllib.error, uuid, time

BASE = "https://translate.hunyuan.tencent.com"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

def post(path, payload, headers, timeout=60):
    req = urllib.request.Request(BASE+path, data=json.dumps(payload).encode(), method="POST")
    for k,v in headers.items(): req.add_header(k,v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8","replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8","replace")

st, body = post("/api/login/anon", {"deviceId": str(uuid.uuid4())},
                {"accept":"application/json","content-type":"application/json",
                 "x-source":"pc_plugin","user-agent":UA})
d = json.loads(body); uid, tok = d["userId"], d["token"]
print("login ok")

def run(text, label):
    st, raw = post("/api/v1/translate",
        {"source_text": text, "source_language":"auto", "target_language":"zh",
         "scene":"web_selection", "stream": False},
        {"accept":"text/event-stream","content-type":"application/json",
         "x-source":"pc_plugin","x-id":uid,"x-token":tok,"user-agent":UA})
    out = "OK" if st==200 else "FAIL "+raw[:70]
    print("%-32s len=%-6d HTTP %s %s" % (label, len(text), st, out))
    return st==200

en = "Machine translation converts text from one language to another language automatically. "
zh = "机器翻译把一种语言的文本自动转换成另一种语言的文字。"

run("hello world", "tiny")
run(en * 92, "ascii 8000 (known OK)")           # 87*92 = 8004 -> trim
run((en * 92)[:8000], "ascii exactly 8000")
run(zh * 100, "cjk 2600 (known OK)")
run(zh * 192, "cjk 4992 (near limit)")
run(zh[:3000] + (en * 40)[:3000], "M1 retry 3000cjk+3000asc")
time.sleep(3)
run(zh[:3000] + (en * 40)[:3000], "M1 retry2")
run(zh[:2000] + (en * 40)[:2000], "2000cjk+2000asc")
run(zh[:1000] + (en * 40)[:1000], "1000cjk+1000asc")
