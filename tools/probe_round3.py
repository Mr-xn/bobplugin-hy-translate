#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Round 3: extra language codes, <xN> artifact rate per scene, paragraph quality.

Usage: python3 -I probe_round3.py
"""
import json
import re
import urllib.error
import urllib.request
import uuid

BASE = "https://translate.hunyuan.tencent.com"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

EXTRA_LANGS = [
    "nb", "nn", "is", "ga", "cy", "mt", "eu", "gl", "yi", "uz", "tk", "ky",
    "ii", "kl", "fo", "haw", "mi", "sm", "to", "ty", "sn", "nd", "tn", "ts",
    "nr", "nso", "ve", "ss", "rw", "lg", "ak", "tw", "bm", "mfe", "li",
    "lb", "hsb", "dsb", "vec", "lij", "lmo", "nap", "pms", "rue", "xal",
    "ady", "av", "ce", "kv", "ba", "inh", "udm", "alt", "kum", "kaa",
    "ceb", "tlh", "eo", "ia", "io", "vo", "zu", "xh", "af", "sq", "mk",
    "hy", "ka", "be", "am", "sw", "lo", "ne", "si", "ps", "sd",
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


def login():
    status, _, body = post("/api/login/anon", {"deviceId": str(uuid.uuid4())},
                           {"accept": "application/json", "content-type": "application/json",
                            "x-source": "pc_plugin", "user-agent": UA})
    data = json.loads(body)
    return data["userId"], data["token"]


def tr(uid, tok, body):
    return post("/api/v1/translate", body,
                {"accept": "text/event-stream", "content-type": "application/json",
                 "x-source": "pc_plugin", "x-id": uid, "x-token": tok,
                 "user-agent": UA})


def sse_text(raw):
    text = ""
    for frame in re.split(r"\r?\n\r?\n", raw):
        for line in frame.split("\n"):
            if line.startswith("data:"):
                d = line[5:].strip()
                if d == "[DONE]":
                    continue
                try:
                    p = json.loads(d)
                except Exception:
                    continue
                for c in p.get("choices", []):
                    text += ((c.get("delta") or {}).get("content") or "")
    return text


def main():
    uid, tok = login()
    print("login ok\n")

    # --- extra language codes ---
    ok, bad = [], []
    for c in EXTRA_LANGS:
        status, _, raw = tr(uid, tok, {
            "source_text": "hello", "source_language": "auto",
            "target_language": c, "scene": "web_auto", "stream": False})
        (ok if status == 200 else bad).append(c)
    print("EXTRA ACCEPTED (%d): %s" % (len(ok), ", ".join(ok)))
    print("EXTRA REJECTED (%d): %s" % (len(bad), ", ".join(bad)))

    # --- <xN> artifact rate per scene, 6 runs each ---
    en = "The quick brown fox jumps over the lazy dog."
    print("\n--- artifact rate (6 runs x scene) ---")
    for scene in ("web_auto", "web_selection", "web_sidebar"):
        hits = 0
        samples = []
        for _ in range(6):
            status, ctype, raw = tr(uid, tok, {
                "source_text": en, "source_language": "auto",
                "target_language": "zh", "scene": scene, "stream": False})
            payload = json.loads(raw)
            text = payload.get("translated_text", "")
            if re.search(r"<x\d+>", text):
                hits += 1
            samples.append(text)
        print("%-15s xN=%d/6" % (scene, hits))
        for s in samples[:3]:
            print("    ", repr(s))

    # --- paragraph quality, 4 runs of a 2-paragraph input ---
    print("\n--- multi paragraph (4 runs, web_selection) ---")
    body_text = "Machine translation has improved a lot.\n\nThe weather is nice today."
    for _ in range(4):
        status, ctype, raw = tr(uid, tok, {
            "source_text": body_text, "source_language": "auto",
            "target_language": "zh", "scene": "web_selection", "stream": False})
        print("    ", repr(json.loads(raw).get("translated_text", "")))

    # --- style variants on same input ---
    print("\n--- style variants (web_selection) ---")
    for style in (None, "academic_paper", "daily_spoken", "news_report", "legal_contract"):
        b = {"source_text": "The plan was approved by the committee.", "source_language": "auto",
             "target_language": "zh", "scene": "web_selection", "stream": False}
        if style:
            b["style"] = style
        status, ctype, raw = tr(uid, tok, b)
        print("%-16s %s" % (style or "(none)", repr(json.loads(raw).get("translated_text", ""))))


if __name__ == "__main__":
    main()
