#!/usr/bin/env python3
"""在内存/ROM dump 里搜引导链已知明文签名。

签名表里的字符串是引导链各段的头部特征：UEFI FV（`_FVH`）、PE（`MZ`/`PE\\0\\0`）、
VZ（内核镜像容器）、ELF、sec_ 容器 magic（`Tn0G`）、以及 xloader 自己的名字。
命中只说明"这段明文曾经或正在内存里"，本身不解锁任何东西；它的用途是标定
哪些 dump 值得做密码学搜索，以及判断残留明文的完整性。

用法：python tools/sec_plaintext_sigscan.py [--dirs d1,d2] [--limit 50]
"""
from __future__ import annotations

import argparse
import json
import mmap
import os
import re

DUMP_ROOT = r"C:/Repos/xiaomi-root/jinghu-dump"
OUT_DIR = r"C:/Repos/xring-o1-unlock-analysis/.osint_scratch/probe_out"

DEFAULT_DIRS = [
    f"{DUMP_ROOT}/2026-11-30/bootrom/raw",
    f"{DUMP_ROOT}/2026-11-30/xrmem",
]

# (名字, 字节模式, 是否大小写不敏感)
PATTERNS = [
    ("_FVH", b"_FVH", False),
    ("PE00", b"PE\x00\x00", False),
    ("MZ", b"MZ", False),
    ("VZ", b"VZ", False),
    ("ELF", b"\x7fELF", False),
    ("Tn0G", b"Tn0G", False),
    ("xloader", b"xloader", True),
]


def scan_file(path, limit):
    try:
        with open(path, "rb") as f:
            size = f.seek(0, os.SEEK_END)
            f.seek(0)
            if size == 0:
                return {"bytes": 0, "counts": {}, "samples": []}
            mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
            try:
                data = bytes(mm)
            finally:
                mm.close()
    except (OSError, ValueError) as e:
        print(f"[读失败 {path}: {e}]", flush=True)
        return None

    counts = {}
    samples = []
    for name, pat, ci in PATTERNS:
        rx = re.compile(re.escape(pat), re.IGNORECASE if ci else 0)
        n = 0
        for m in rx.finditer(data):
            n += 1
            if len(samples) < limit * len(PATTERNS) and sum(
                1 for s in samples if s["pattern"] == name
            ) < limit:
                off = m.start()
                lo = max(0, off - 16)
                ctx = data[lo : off + len(pat) + 48]
                samples.append(
                    {
                        "pattern": name,
                        "offset": off,
                        "context_hex": ctx.hex(),
                        "context_ascii": "".join(
                            chr(b) if 0x20 <= b < 0x7F else "." for b in ctx
                        ),
                    }
                )
        counts[name] = n
    return {"bytes": size, "counts": counts, "samples": samples}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dirs", default="", help="逗号分隔目录，覆盖默认")
    ap.add_argument("--limit", type=int, default=20, help="每个签名每文件打印多少条上下文")
    args = ap.parse_args()

    dirs = [d for d in args.dirs.split(",") if d] or DEFAULT_DIRS
    files = []
    for d in dirs:
        try:
            names = sorted(os.listdir(d))
        except OSError as e:
            print(f"[跳过目录 {d}: {e}]", flush=True)
            continue
        for n in names:
            p = f"{d}/{n}"
            if n.endswith(".bin") and os.path.isfile(p):
                files.append(p)

    report = {}
    for p in files:
        r = scan_file(p, args.limit)
        if r is None:
            continue
        report[p] = r
        print(f"== {p}  bytes={r['bytes']}", flush=True)
        for name, _pat, _ci in PATTERNS:
            print(f"   {name:8s} {r['counts'][name]}", flush=True)
        for s in r["samples"]:
            print(
                f"   {s['pattern']}@{s['offset']:#010x} {s['context_hex']}  |{s['context_ascii']}|",
                flush=True,
            )

    try:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(f"{OUT_DIR}/sigscan.json", "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print(f"report -> {OUT_DIR}/sigscan.json", flush=True)
    except OSError as e:
        print(f"[报告落盘失败: {e}]", flush=True)

    tot = {}
    for r in report.values():
        for k, v in r["counts"].items():
            tot[k] = tot.get(k, 0) + v
    print("TOTAL " + " ".join(f"{k}={v}" for k, v in tot.items()), flush=True)


if __name__ == "__main__":
    main()
