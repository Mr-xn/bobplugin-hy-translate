#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Confirm weight rule: ascii + 1.6*cjk <= 8000; check non-CJK non-ASCII weighting."""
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
en = "Machine translation converts text from one language to another language automatically. " * 200

def run(text, label):
    cjk = sum(1 for c in text if ord(c) > 0x2E80)
    w = (len(text)-cjk) + 1.6*cjk
    st, raw = post("/api/v1/translate",
        {"source_text": text, "source_language":"auto", "target_language":"zh",
         "scene":"web_selection", "stream": False},
        {"accept":"text/event-stream","content-type":"application/json",
         "x-source":"pc_plugin","x-id":uid,"x-token":tok,"user-agent":UA})
    print("%-28s total=%-6d cjk=%-5d weight=%-8.0f HTTP %s %s"
          % (label, len(text), cjk, w, st, "OK" if st==200 else "FAIL:"+raw[:60]))

run(zh[:3000] + en[:3000], "M1 expect OK (7800)")
run(zh[:3500] + en[:2500], "M2 expect FAIL (8100)")
run(zh[:3300] + en[:2700], "M3 expect OK (7980)")
run("é" * 8000,            "E2 8000 e-acute")
run("é" * 5000 + en[:3000],"E3 5000 e-acute + 3000 ascii")
run("日本語テスト" * 1000,  "E4 japanese 7000")
