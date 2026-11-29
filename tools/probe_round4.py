#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Round 4: word-scene envelope (stream:false), remaining style codes,
text length limit, x-source necessity, timing.

Usage: python3 -I probe_round4.py
"""
import json
import re
import time
import urllib.error
import urllib.request
import uuid

BASE = "https://translate.hunyuan.tencent.com"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def post(path, payload, headers, timeout=60):
    req = urllib.request.Request(BASE + path,
                                 data=json.dumps(payload).encode("utf-8"),
                                 method="POST")
    for k, v in headers.items():
        req.add_header(k, v)
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.headers.get("content-type", ""), resp.read().decode("utf-8", "replace"), time.time() - t0
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("content-type", ""), e.read().decode("utf-8", "replace"), time.time() - t0


def login():
    status, _, body, _ = post("/api/login/anon", {"deviceId": str(uuid.uuid4())},
                              {"accept": "application/json", "content-type": "application/json",
                               "x-source": "pc_plugin", "user-agent": UA})
    data = json.loads(body)
    return data["userId"], data["token"]


def tr(uid, tok, body, with_x_source=True):
    h = {"accept": "text/event-stream", "content-type": "application/json",
         "x-id": uid, "x-token": tok, "user-agent": UA}
    if with_x_source:
        h["x-source"] = "pc_plugin"
    return post("/api/v1/translate", body, h)


def main():
    uid, tok = login()
    print("login ok\n")

    # 1) word scene with stream:false
    print("--- word scene, stream:false ---")
    for word in ("hello", "serendipity", "running"):
        status, ctype, raw, dt = tr(uid, tok, {
            "source_text": word, "source_language": "auto",
            "target_language": "zh", "scene": "web_selection_word",
            "stream": False})
        print("%-14s HTTP %s %.2fs ctype=%s" % (word, status, dt, ctype))
        try:
            p = json.loads(raw)
            print("    keys:", sorted(p.keys()))
            tt = p.get("translated_text", "")
            print("    translated_text:", repr(tt[:300]))
            if isinstance(tt, str) and tt.startswith("{"):
                try:
                    env = json.loads(tt)
                    print("    envelope keys:", sorted(env.keys()))
                except Exception as e:
                    print("    envelope parse fail:", e)
        except Exception as e:
            print("    raw:", raw[:300], e)

    # word scene with non-word input
    print("\n--- word scene, sentence input ---")
    status, ctype, raw, dt = tr(uid, tok, {
        "source_text": "The quick brown fox jumps over the lazy dog.",
        "source_language": "auto", "target_language": "zh",
        "scene": "web_selection_word", "stream": False})
    p = json.loads(raw)
    print("HTTP", status, "keys:", sorted(p.keys()))
    print("translated_text:", repr(str(p.get("translated_text", ""))[:400]))

    # 2) remaining style codes
    print("\n--- style codes ---")
    for style in ("novel", "popular_science", "business_formal", "promotion_copy",
                  "bogus_style"):
        status, ctype, raw, dt = tr(uid, tok, {
            "source_text": "The plan was approved by the committee.",
            "source_language": "auto", "target_language": "zh",
            "scene": "web_selection", "style": style, "stream": False})
        out = raw[:120] if status != 200 else repr(json.loads(raw).get("translated_text", ""))
        print("%-18s HTTP %s %s" % (style, status, out))

    # 3) length limit
    print("\n--- length limit ---")
    base = "Machine translation converts text from one language to another language automatically. "
    for n in (9000, 11000, 15000):
        text = (base * (n // len(base) + 1))[:n]
        status, ctype, raw, dt = tr(uid, tok, {
            "source_text": text, "source_language": "auto",
            "target_language": "zh", "scene": "web_selection", "stream": False})
        info = ""
        if status == 200:
            info = "out_len=%d" % len(json.loads(raw).get("translated_text", ""))
        else:
            info = raw[:150]
        print("in_len=%-6d HTTP %s %.2fs %s" % (n, status, dt, info))

    # 4) x-source necessity
    print("\n--- x-source omitted ---")
    status, ctype, raw, dt = tr(uid, tok, {
        "source_text": "hello", "source_language": "auto",
        "target_language": "zh", "scene": "web_selection", "stream": False},
        with_x_source=False)
    print("HTTP", status, raw[:150])

    # 5) SSE vs JSON timing on medium text
    print("\n--- timing stream:false vs sse ---")
    text = base * 20  # ~1600 chars
    b = {"source_text": text, "source_language": "auto", "target_language": "zh",
         "scene": "web_selection"}
    b1 = dict(b); b1["stream"] = False
    status, ctype, raw, dt = tr(uid, tok, b1)
    print("stream:false HTTP %s %.2fs ctype=%s" % (status, dt, ctype))
    status, ctype, raw, dt = tr(uid, tok, b)
    print("sse          HTTP %s %.2fs ctype=%s bytes=%d" % (status, dt, ctype, len(raw)))


if __name__ == "__main__":
    main()
