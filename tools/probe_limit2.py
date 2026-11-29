#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pin down the length rule: CJK boundary + mixed-text validation."""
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

def probe(text, label):
    st, raw = post("/api/v1/translate",
        {"source_text": text, "source_language":"auto", "target_language":"zh",
         "scene":"web_selection", "stream": False},
        {"accept":"text/event-stream","content-type":"application/json",
         "x-source":"pc_plugin","x-id":uid,"x-token":tok,"user-agent":UA})
    ok = st == 200
    print("%-34s len=%-6d HTTP %s %s" % (label, len(text), st, "OK" if ok else raw[:80]))
    return ok

zh = "机器翻译把一种语言的文本自动转换成另一种语言的文字。" * 300   # 7800 chars
en = "Machine translation converts text from one language to another language automatically. "

# 1) bisect Chinese in [5000, 5200]
lo, hi = 5000, 5200
while lo < hi:
    mid = (lo+hi+1)//2
    if probe(zh[:mid], "bisect zh %d" % mid): lo = mid
    else: hi = mid-1
print("CJK limit ≈", lo)

# 2) mixed validations
probe(zh[:4500] + en[:3500], "mixed 4500cjk+350ascii = 4850")   # 4500*1.6=7200 + 350 = 7550
probe(zh[:5000] + en[:3000], "mixed 5000cjk+3000ascii = 8000")  # 5000*1.6=8000 + 3000 = 11000
probe(zh[:4800] + en[:7000], "mixed 4800cjk+7000ascii = 11800") # 4800*1.6=7680 + 7000 = 14680
probe(zh[:3000] + en[:7900], "mixed 3000cjk+7900ascii = 10900") # 4800 + 7900
probe(zh[:4999], "zh 4999")
probe(zh[:5001], "zh 5001")
