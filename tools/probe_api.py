#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Probe the Tencent Hunyuan translate endpoint variants.

Usage: python3 -I probe_api.py [case ...]
Cases: default, selection, word, sidebar, style, json, zh2en, multi, badtoken
"""
import json
import re
import sys
import urllib.request
import uuid

BASE = "https://translate.hunyuan.tencent.com"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def post(path, payload, headers, timeout=30):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
    )
    for k, v in headers.items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.headers.get("content-type", ""), resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("content-type", ""), e.read().decode("utf-8", "replace")


def login(device_id):
    status, ctype, body = post(
        "/api/login/anon",
        {"deviceId": device_id},
        {"accept": "application/json", "content-type": "application/json",
         "x-source": "pc_plugin", "user-agent": UA},
    )
    if status != 200:
        raise SystemExit("login failed: %s %s" % (status, body[:300]))
    data = json.loads(body)
    return data["userId"], data["token"], data.get("maxAge")


def parse_sse(raw):
    text, det, finishes, errs = "", None, [], []
    for frame in re.split(r"\r?\n\r?\n", raw):
        for line in frame.split("\n"):
            if not line.startswith("data:"):
                continue
            d = line[5:].strip()
            if d == "[DONE]":
                finishes.append("[DONE]")
                continue
            try:
                p = json.loads(d)
            except Exception:
                continue
            if "detected_language" in p:
                det = p["detected_language"]
            if p.get("error"):
                errs.append(str(p["error"]))
            for c in p.get("choices", []):
                text += ((c.get("delta") or {}).get("content") or "")
                if c.get("finish_reason"):
                    finishes.append(c["finish_reason"])
    return text, det, finishes, errs


def translate(uid, tok, body, accept="text/event-stream", source="pc_plugin"):
    headers = {
        "accept": accept,
        "cache-control": "no-cache",
        "content-type": "application/json",
        "user-agent": UA,
        "x-source": source,
        "x-id": uid,
        "x-token": tok,
    }
    return post("/api/v1/translate", body, headers)


def run_case(name, uid, tok, body, accept="text/event-stream"):
    status, ctype, raw = translate(uid, tok, body, accept)
    print("\n=== %s ===" % name)
    print("HTTP %s  ctype=%s  bytes=%d" % (status, ctype, len(raw)))
    if "application/json" in ctype:
        print("JSON:", raw[:600])
        return
    text, det, finishes, errs = parse_sse(raw)
    print("detected:", det)
    print("finishes:", finishes)
    if errs:
        print("errors:", errs)
    print("text:", repr(text))


def main():
    cases = sys.argv[1:] or ["default", "selection", "word", "style", "json", "zh2en", "multi", "badtoken"]
    device_id = str(uuid.uuid4())
    uid, tok, max_age = login(device_id)
    print("login ok userId=%s maxAge=%r" % (uid, max_age))

    en = "The quick brown fox jumps over the lazy dog."
    zh = "敏捷的棕色狐狸跃过了懒狗。"

    for case in cases:
        if case == "default":
            run_case("scene=web_auto auto->zh", uid, tok,
                     {"source_text": en, "source_language": "auto",
                      "target_language": "zh", "scene": "web_auto"})
        elif case == "selection":
            run_case("scene=web_selection", uid, tok,
                     {"source_text": en, "source_language": "auto",
                      "target_language": "zh", "scene": "web_selection"})
        elif case == "word":
            run_case("scene=web_selection_word", uid, tok,
                     {"source_text": "hello", "source_language": "auto",
                      "target_language": "zh", "scene": "web_selection_word"})
        elif case == "sidebar":
            run_case("scene=web_sidebar", uid, tok,
                     {"source_text": en, "source_language": "auto",
                      "target_language": "zh", "scene": "web_sidebar"})
        elif case == "style":
            run_case("style=academic_paper", uid, tok,
                     {"source_text": en, "source_language": "auto",
                      "target_language": "zh", "scene": "web_auto",
                      "style": "academic_paper"})
        elif case == "json":
            run_case("accept=application/json", uid, tok,
                     {"source_text": en, "source_language": "auto",
                      "target_language": "zh", "scene": "web_auto"},
                     accept="application/json")
        elif case == "streamfalse":
            run_case("stream=false", uid, tok,
                     {"source_text": en, "source_language": "auto",
                      "target_language": "zh", "scene": "web_auto",
                      "stream": False})
        elif case == "zh2en":
            run_case("zh -> en", uid, tok,
                     {"source_text": zh, "source_language": "zh",
                      "target_language": "en", "scene": "web_auto"})
        elif case == "multi":
            run_case("multi paragraph", uid, tok,
                     {"source_text": "Hello world.\n\nSecond paragraph here.",
                      "source_language": "auto", "target_language": "zh",
                      "scene": "web_auto"})
        elif case == "badtoken":
            run_case("bad token", uid, "deadbeef" + tok[-8:],
                     {"source_text": en, "source_language": "auto",
                      "target_language": "zh", "scene": "web_auto"})
        elif case == "zhtr":
            run_case("zh-Hant target", uid, tok,
                     {"source_text": en, "source_language": "auto",
                      "target_language": "zh-TR", "scene": "web_auto"})
        elif case == "badlang":
            run_case("unsupported lang xx", uid, tok,
                     {"source_text": en, "source_language": "auto",
                      "target_language": "xx", "scene": "web_auto"})
        elif case == "empty":
            run_case("empty text", uid, tok,
                     {"source_text": "", "source_language": "auto",
                      "target_language": "zh", "scene": "web_auto"})
        else:
            print("unknown case:", case)


if __name__ == "__main__":
    main()
