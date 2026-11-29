#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成/更新 Bob 插件的 appcast.json。

新增版本插到最前面（Bob 要求倒序），同版本先剔除再插入，重复跑幂等。
"""
import argparse
import json
import sys
import time


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--current", required=True, help="现有的 appcast.json（不存在时给空 JSON）")
    parser.add_argument("--info", required=True, help="plugin/info.json 路径")
    parser.add_argument("--sha256", required=True, help="插件包 sha256")
    parser.add_argument("--url", required=True, help="插件包下载地址")
    parser.add_argument("--desc", default="", help="更新说明")
    parser.add_argument("--timestamp", type=int, default=None, help="毫秒时间戳，默认当前时间")
    parser.add_argument("--out", required=True, help="输出路径")
    args = parser.parse_args()

    with open(args.info, encoding="utf-8") as f:
        info = json.load(f)

    try:
        with open(args.current, encoding="utf-8") as f:
            current = json.load(f)
    except (OSError, ValueError):
        current = {}
    versions = current.get("versions") if isinstance(current, dict) else None
    if not isinstance(versions, list):
        versions = []

    entry = {
        "version": info["version"],
        "desc": args.desc or "更新到 v%s" % info["version"],
        "sha256": args.sha256,
        "url": args.url,
    }
    if info.get("minBobVersion"):
        entry["minBobVersion"] = info["minBobVersion"]
    entry["timestamp"] = args.timestamp if args.timestamp is not None else int(time.time() * 1000)

    versions = [v for v in versions if isinstance(v, dict) and v.get("version") != entry["version"]]
    versions.insert(0, entry)

    payload = {"identifier": info["identifier"], "versions": versions}
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
