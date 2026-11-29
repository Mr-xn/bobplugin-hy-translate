#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Find the exact source_text length limit (chars vs bytes)."""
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

def probe(text, label):
    st, raw = post("/api/v1/translate",
        {"source_text": text, "source_language":"auto", "target_language":"zh",
         "scene":"web_selection", "stream": False},
        {"accept":"text/event-stream","content-type":"application/json",
         "x-source":"pc_plugin","x-id":uid,"x-token":tok,"user-agent":UA})
    ok = st == 200
    msg = "OK len=%d" % len(text) if ok else raw[:120]
    print("%-28s HTTP %s  %s" % (label, st, msg))
    return ok

base = "Machine translation converts text from one language to another language automatically. "
for n in (4000, 6000, 7000, 8000, 8500, 8800):
    probe((base * (n//len(base)+1))[:n], "ascii %d" % n)

# binary search ascii limit
lo, hi = 8000, 9000
while lo < hi:
    mid = (lo+hi+1)//2
    if probe((base * (mid//len(base)+1))[:mid], "bisect ascii %d" % mid):
        lo = mid
    else:
        hi = mid-1
print("ASCII limit ≈", lo)

# chinese chars: 9000 zh chars
zh = "机器翻译把一种语言的文本自动转换成另一种语言的文字。" * 200
for n in (3000, 4000, 5000, 6000, 7000, 8000, 9000):
    probe(zh[:n], "chinese %d" % n)
