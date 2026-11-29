#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Confirm uniform 5000-char limit for ASCII too (with pacing)."""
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

def run(text, label, pause=1.0):
    st, raw = post("/api/v1/translate",
        {"source_text": text, "source_language":"auto", "target_language":"zh",
         "scene":"web_selection", "stream": False},
        {"accept":"text/event-stream","content-type":"application/json",
         "x-source":"pc_plugin","x-id":uid,"x-token":tok,"user-agent":UA})
    print("%-26s len=%-6d HTTP %s %s" % (label, len(text), st, "OK" if st==200 else raw[:70]))
    time.sleep(pause)
    return st==200

en = "Machine translation converts text from one language to another language automatically. "
zh = "机器翻译把一种语言的文本自动转换成另一种语言的文字。"   # 26 chars

run((en*70)[:4999], "ascii 4999")
run((en*70)[:5000], "ascii 5000")
run((en*70)[:5001], "ascii 5001")
run(zh*192,         "cjk 4992")
run(zh*193[:5000],  "cjk exactly 5000")
run(zh*193[:5001],  "cjk 5001")
run("héllo"*1000,   "e-acute 5000")
run("héllo"*1000+"x","e-acute 5001")
