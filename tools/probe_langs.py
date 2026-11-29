#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Determine which language codes the endpoint actually accepts.

Usage: python3 -I probe_langs.py
"""
import json
import urllib.error
import urllib.request
import uuid

BASE = "https://translate.hunyuan.tencent.com"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

# codes claimed by the magpie source, plus Bob codes and common guesses
CANDIDATES = [
    "zh", "zh-TR", "zh-Hans", "zh-Hant", "zh-CN", "zh-TW", "zh-HK", "cht", "ch",
    "yue", "en", "ja", "ko", "fr", "de", "es", "pt", "pt-pt", "pt-br", "ru",
    "ar", "it", "th", "tr", "vi", "ms", "id", "fil", "tl", "hi", "pl", "cs",
    "nl", "km", "my", "fa", "gu", "ur", "te", "mr", "he", "bn", "ta", "uk",
    "bo", "kk", "mn", "ug", "no", "in", "sv", "da", "fi", "el", "cs", "ro",
    "uk", "bg", "hr", "sk", "sl", "lt", "lv", "et", "ca", "sw", "am", "az",
    "be", "ka", "hy", "sq", "mk", "sr", "fa", "ur", "ps", "sd", "ne", "si",
    "lo", "ka", "mn", "auto",
]


def post(path, payload, headers, timeout=30):
    req = urllib.request.Request(BASE + path,
                                 data=json.dumps(payload).encode("utf-8"),
                                 method="POST")
    for k, v in headers.items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.headers.get("content-type", ""), resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("content-type", ""), e.read().decode("utf-8", "replace")


def login(device_id):
    status, _, body = post("/api/login/anon", {"deviceId": device_id},
                           {"accept": "application/json", "content-type": "application/json",
                            "x-source": "pc_plugin", "user-agent": UA})
    data = json.loads(body)
    return data["userId"], data["token"]


def probe(uid, tok, code, field):
    body = {"source_text": "hello", "source_language": "auto",
            "target_language": "zh", "scene": "web_auto", "stream": False}
    body[field] = code
    status, ctype, raw = post("/api/v1/translate", body,
                              {"accept": "text/event-stream", "content-type": "application/json",
                               "x-source": "pc_plugin", "x-id": uid, "x-token": tok,
                               "user-agent": UA})
    return status, raw


def main():
    uid, tok = login(str(uuid.uuid4()))
    print("login ok")

    ok_t, bad_t = [], []
    seen = set()
    for c in CANDIDATES:
        if c in seen:
            continue
        seen.add(c)
        status, raw = probe(uid, tok, c, "target_language")
        mark = "OK " if status == 200 else "no "
        msg = "" if status == 200 else raw[:80]
        print("%s target %-8s %s %s" % (mark, c, status, msg))
        (ok_t if status == 200 else bad_t).append(c)

    print("\nACCEPTED target_language (%d): %s" % (len(ok_t), ", ".join(ok_t)))
    print("REJECTED target_language (%d): %s" % (len(bad_t), ", ".join(bad_t)))

    # source_language probes (only report rejects, "auto" always fine)
    ok_s, bad_s = [], []
    seen = set()
    for c in CANDIDATES:
        if c in seen:
            continue
        seen.add(c)
        status, raw = probe(uid, tok, c, "source_language")
        (ok_s if status == 200 else bad_s).append(c)
    print("\nREJECTED source_language (%d): %s" % (len(bad_s), ", ".join(bad_s)))
    print("ACCEPTED source_language (%d): %s" % (len(ok_s), ", ".join(ok_s)))


if __name__ == "__main__":
    main()
