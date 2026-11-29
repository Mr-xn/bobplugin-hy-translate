#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Distinguish: A) total<=8000 AND cjk<=5000   vs   B) ascii + 1.6*cjk <= 8000"""
import json, urllib.request, urllib.error, uuid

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

zh = ("机器翻译把一种语言的文本自动转换成另一种语言的文字。" * 400)[:6000]
en = "Machine translation converts text from one language to another language automatically. " * 200  # 17400

def probe(cjk_n, ascii_n, label):
    text = zh[:cjk_n] + en[:ascii_n]
    cjk = sum(1 for c in text if ord(c) > 0x2E80)
    w = cjk * 1.6 + (len(text) - cjk)
    st, raw = post("/api/v1/translate",
        {"source_text": text, "source_language":"auto", "target_language":"zh",
         "scene":"web_selection", "stream": False},
        {"accept":"text/event-stream","content-type":"application/json",
         "x-source":"pc_plugin","x-id":uid,"x-token":tok,"user-agent":UA})
    print("%-30s total=%-6d cjk=%-5d weight=%-8.0f HTTP %s %s"
          % (label, len(text), cjk, w, st, "OK" if st==200 else "FAIL"))
    return st == 200

# A says OK / B says FAIL
probe(4000, 4000, "T1 4000cjk+4000asc")
probe(5000, 1,    "T2 5000cjk+1asc")
# both FAIL (control)
probe(5001, 0,    "T3 5001cjk+0asc")
probe(0, 8001,    "T4 0cjk+8001asc")
# A says FAIL / B says OK  (weight<=8000 needs few cjk; e.g. 0cjk only) - can't since weight>=total
# boundary: A OK total exactly 8000
probe(4999, 3001, "T5 4999cjk+3001asc")
