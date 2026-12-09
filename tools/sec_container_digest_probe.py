#!/usr/bin/env python3
"""sec_ v1 容器 0x104 摘要字段的语义判定。

对工厂包里的每个 sec_* 文件读 0x104 的 32 字节，并逐个复算候选覆盖区间的
SHA-256，做字节对照：

  H-a   SHA256(密文载荷 [0x1180, 0x1180+payload_len))
  H-a2  SHA256([0x1180, total_len))        容器尾按 0x00C 截断
  H-a3  SHA256([0x1180, 文件尾))           含分区填充
  H-c   SHA256(头 [0x000, 0x1180))
  H-c2  SHA256(头 [0x100, 0x1180))         区间含 0x104 自身，自指，必不相等
  H-c3  SHA256([0x100,0x104) || [0x124,0x1180))  把 0x104 自身剔出后再算

0x19C 的 SHA-256 密文摘要作为对照项一并复算（文档已钉死 38/38 成立）。

交叉验证：变体包里同一逻辑镜像（bl2/uefi/dtbo/tee）的 0x104 与工厂版比较，
并同时比较 key_token、key_manifest 常量、载荷 SHA-256，用来区分"头派生"与
"载荷派生"。

附带两件事：
  --grep-dir     在语料里搜 0x2CC 的 16 字节常量，列出 文件:偏移；
  --hash-scan    把语料里每个普通文件的 SHA-256 与全部 0x104 值比对，用来
                 检验"0x104 是明文摘要"的假设（语料里若有明文副本会命中）。

用法：
  python tools/sec_container_digest_probe.py \
      --images <images dir> --variants <variant dir> \
      --grep-dir <dir> --grep-dir <dir> --hash-scan <dir> --out <json>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import struct
import sys

IMG_DIR = (
    "C:/Repos/xiaomi-root/common/_dl/jinghu/x/"
    "jinghu_images_OS4.0.5.0.XOXCNXM_17.0/images"
)
VAR_DIR = "C:/Repos/xiaomi-root/common/_dl/_variants/jinghu_OS2.0.104.0.VOXCNXM"
OUT_JSON = "C:/Repos/xring-o1-unlock-analysis/.osint_scratch/probe_out/efuse-kat/digest_probe.json"

MAGIC = bytes.fromhex("f0debc9a78563412")
PAYLOAD_OFF = 0x1180
DIGEST_OFF = 0x104
DIGEST_LEN = 32
CIPHER_DIGEST_OFF = 0x19C
B_OFF = 0x124
C_OFF = 0x13C
TOKEN_OFF = 0x0E0
MANIFEST16_OFF = 0x2CC
MANIFEST16 = bytes.fromhex("38f418f11405af71da424ae004dfe13f")
# 本工具自己的产物会回写 0x2CC 常量与 0x104 值，扫全语料时排除，避免自命中
OUT_DIR = os.path.dirname(OUT_JSON)

# 变体包文件名 -> 工厂包同名逻辑镜像
VARIANT_PAIRS = (
    ("bl2.img", "sec_bl2.bin"),
    ("uefi.img", "sec_uefi.img"),
    ("sec_dtbo.img", "sec_dtb.img"),
    ("tee.img", "sec_tee.bin"),
)


def sha(b):
    return hashlib.sha256(b).digest()


def parse_container(path):
    """按 v1 布局解析；magic 或长度字段不自洽时返回 None。"""
    try:
        with open(path, "rb") as f:
            d = f.read()
    except OSError as e:
        print(f"[跳过 {path}: {e}]")
        return None
    # sec_ddr_para.img 在 v1 容器前加了 0x10 字节前缀，magic 出现在 +0x10
    base = 0
    if not d.startswith(MAGIC):
        for cand in (0x10, 0x100):
            if len(d) > cand + PAYLOAD_OFF and d[cand:cand + 8] == MAGIC:
                base = cand
                break
        else:
            return None
    if len(d) < base + PAYLOAD_OFF:
        return None
    version = struct.unpack_from("<I", d, base + 8)[0]
    total_len = struct.unpack_from("<I", d, base + 0x0C)[0]
    payload_off = struct.unpack_from("<I", d, base + 0x50)[0]
    payload_len = struct.unpack_from("<I", d, base + 0x54)[0]
    if version != 1 or base + payload_off + payload_len > len(d):
        return None
    return {
        "path": path,
        "name": os.path.basename(path),
        "size": len(d),
        "base": base,
        "version": version,
        "total_len": total_len,
        "payload_off": payload_off,
        "payload_len": payload_len,
        "data": d,
        "field104": d[base + DIGEST_OFF:base + DIGEST_OFF + DIGEST_LEN],
        "field19c": d[base + CIPHER_DIGEST_OFF:base + CIPHER_DIGEST_OFF + 32],
        "B": d[base + B_OFF:base + B_OFF + 16],
        "C": d[base + C_OFF:base + C_OFF + 16],
        "token": d[base + TOKEN_OFF:base + TOKEN_OFF + 32],
        "manifest16": d[base + MANIFEST16_OFF:base + MANIFEST16_OFF + 16],
    }


def hypotheses(c):
    d = c["data"]
    b = c["base"]
    poff, plen = c["payload_off"], c["payload_len"]
    total_end = min(b + c["total_len"], len(d))
    return {
        "H-a_sha256_cipher_payload": sha(d[b + poff:b + poff + plen]),
        "H-a2_sha256_to_total_len": sha(d[b + poff:total_end]) if total_end >= b + poff else b"",
        "H-a3_sha256_to_file_end": sha(d[b + poff:]),
        "H-c_sha256_head": sha(d[b:b + poff]),
        "H-c2_sha256_head_from_0x100": sha(d[b + 0x100:b + poff]),
        "H-c3_sha256_head_0x100_minus_field": sha(
            d[b + 0x100:b + DIGEST_OFF] + d[b + 0x124:b + poff]
        ),
        "ctr_sha256_cipher_payload": sha(d[b + poff:b + poff + plen]),
    }


def mark(got, want):
    return "MATCH" if got == want else "no"


def scan_images(img_dir):
    rows, skipped = [], []
    for name in sorted(os.listdir(img_dir)):
        if not name.startswith("sec_"):
            continue
        path = os.path.join(img_dir, name)
        if not os.path.isfile(path):
            continue
        c = parse_container(path)
        if c is None:
            skipped.append(name)
            continue
        c["hyp"] = hypotheses(c)
        rows.append(c)
    return rows, skipped


def scan_variants(var_dir, factory):
    out = []
    by_name = {c["name"]: c for c in factory}
    for vname, fname in VARIANT_PAIRS:
        vpath = os.path.join(var_dir, vname)
        v = parse_container(vpath)
        f = by_name.get(fname)
        if v is None or f is None:
            out.append({"variant": vname, "factory": fname, "status": "missing"})
            continue
        v["hyp"] = hypotheses(v)
        out.append({
            "variant": vname,
            "factory": fname,
            "status": "ok",
            "variant_payload_len": v["payload_len"],
            "factory_payload_len": f["payload_len"],
            "field104_equal": v["field104"] == f["field104"],
            "field19c_equal": v["field19c"] == f["field19c"],
            "token_equal": v["token"] == f["token"],
            "B_equal": v["B"] == f["B"],
            "C_equal": v["C"] == f["C"],
            "manifest16_equal": v["manifest16"] == f["manifest16"],
            "payload_equal": (sha(v["data"][v["payload_off"]:v["payload_off"] + v["payload_len"]])
                              == sha(f["data"][f["payload_off"]:f["payload_off"] + f["payload_len"]])),
            "variant_field104": v["field104"].hex(),
            "factory_field104": f["field104"].hex(),
        })
    return out


def excluded(path):
    return os.path.abspath(path).startswith(os.path.abspath(OUT_DIR) + os.sep)


def find_all(path, needle, chunk=8 << 20):
    """返回 needle 在文件里的全部偏移；只读、分块、带 overlap。"""
    if excluded(path):
        return []
    hits = []
    overlap = len(needle) - 1
    try:
        with open(path, "rb") as f:
            pos = 0
            tail = b""
            while True:
                buf = f.read(chunk)
                if not buf:
                    break
                data = tail + buf
                base = pos - len(tail)
                start = 0
                while True:
                    i = data.find(needle, start)
                    if i < 0:
                        break
                    hits.append(base + i)
                    start = i + 1
                tail = data[-overlap:] if overlap else b""
                pos += len(buf)
    except OSError as e:
        print(f"[grep 跳过 {path}: {e}]")
    return hits


def grep_corpus(dirs):
    found = []
    for root in dirs:
        if os.path.isfile(root):
            paths = [root]
        else:
            paths = []
            for dp, _dn, fs in os.walk(root):
                for f in fs:
                    p = os.path.join(dp, f)
                    if os.path.isfile(p):
                        paths.append(p)
        for p in sorted(paths):
            for off in find_all(p, MANIFEST16):
                found.append({"file": p, "offset": off})
                print(f"FOUND {p}:{off:#x}")
    return found


def hash_scan(dirs, wanted, max_size=512 << 20):
    """把语料文件的 SHA-256 与 wanted {hexdigest: label} 比对。"""
    hits = []
    for root in dirs:
        if os.path.isfile(root):
            paths = [root]
        else:
            paths = []
            for dp, _dn, fs in os.walk(root):
                for f in fs:
                    p = os.path.join(dp, f)
                    if os.path.isfile(p):
                        paths.append(p)
        for p in sorted(paths):
            if excluded(p):
                continue
            try:
                size = os.path.getsize(p)
            except OSError:
                continue
            if size > max_size:
                continue
            h = hashlib.sha256()
            try:
                with open(p, "rb") as f:
                    while True:
                        chunk = f.read(4 << 20)
                        if not chunk:
                            break
                        h.update(chunk)
            except OSError:
                continue
            label = wanted.get(h.hexdigest())
            if label:
                hits.append({"file": p, "size": size, "label": label})
                print(f"HASHMATCH {p} -> {label}")
    return hits


def print_tables(factory, skipped, variants, grep_hits, hash_hits):
    print("\n== 工厂包 sec_* 清单 ==")
    print(f"容器 {len(factory)} 个，非容器 {len(skipped)} 个: {', '.join(skipped)}")
    for c in factory:
        print(f"{c['name']}\tsize={c['size']}\tpayload_len={c['payload_len']:#x}"
              f"\t0x104={c['field104'].hex()}")
    print("\n== 假设复算（MATCH 表示 0x104 == 该 SHA-256）==")
    keys = list(factory[0]["hyp"]) if factory else []
    print("name\t" + "\t".join(keys))
    for c in factory:
        h = c["hyp"]
        print(c["name"] + "\t" + "\t".join(mark(h[k], c["field104"]) for k in keys))
    print("\n== 逐容器实测对照（0x104 vs 三个假设的实算 SHA-256）==")
    for c in factory:
        h = c["hyp"]
        print(f"\n{c['name']} payload_len={c['payload_len']:#x}")
        print(f"  field104     {c['field104'].hex()}")
        print(f"  H-a cipher   {h['H-a_sha256_cipher_payload'].hex()}")
        print(f"  H-c head     {h['H-c_sha256_head'].hex()}")
        print(f"  H-c2 0x100   {h['H-c2_sha256_head_from_0x100'].hex()}")
        print(f"  ctrl 0x19C   {c['field19c'].hex()}")
        print(f"  sha256(pt?)  (无法复算，缺明文)  0x19C==sha256(cipher)={c['field19c'] == h['ctr_sha256_cipher_payload']}")
    print("\n== 变体交叉验证 ==")
    for v in variants:
        if v["status"] != "ok":
            print(f"{v['variant']}: {v['status']}")
            continue
        print(f"{v['variant']} vs {v['factory']}: 104_equal={v['field104_equal']} "
              f"19c_equal={v['field19c_equal']} token_equal={v['token_equal']} "
              f"manifest16_equal={v['manifest16_equal']} payload_equal={v['payload_equal']} "
              f"plen={v['variant_payload_len']:#x}/{v['factory_payload_len']:#x}")
    print("\n== 0x2CC 常量出现处 ==")
    if not grep_hits:
        print("(none)")
    for g in grep_hits:
        print(f"{g['file']}:{g['offset']:#x}")
    print("\n== 明文摘要假设的文件级 SHA-256 比对 ==")
    if not hash_hits:
        print("(none)")
    for h in hash_hits:
        print(f"{h['file']} -> {h['label']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", default=IMG_DIR)
    ap.add_argument("--variants", default=VAR_DIR)
    ap.add_argument("--grep-dir", action="append", default=[])
    ap.add_argument("--hash-scan", action="append", default=[])
    ap.add_argument("--out", default=OUT_JSON)
    args = ap.parse_args()

    factory, skipped = scan_images(args.images)
    if not factory:
        sys.exit(f"没有解析到容器: {args.images}")
    variants = scan_variants(args.variants, factory)
    grep_hits = grep_corpus(args.grep_dir) if args.grep_dir else []

    wanted = {}
    for c in factory:
        wanted[c["field104"].hex()] = f"{c['name']}:0x104"
        wanted[c["field19c"].hex()] = f"{c['name']}:0x19C"
    hash_hits = hash_scan(args.hash_scan, wanted) if args.hash_scan else []

    print_tables(factory, skipped, variants, grep_hits, hash_hits)
    report = {
        "images_dir": args.images,
        "variants_dir": args.variants,
        "containers": [
            {
                "name": c["name"],
                "size": c["size"],
                "base": c["base"],
                "total_len": c["total_len"],
                "payload_off": c["payload_off"],
                "payload_len": c["payload_len"],
                "field104": c["field104"].hex(),
                "field19c": c["field19c"].hex(),
                "B": c["B"].hex(),
                "C": c["C"].hex(),
                "token": c["token"].hex(),
                "manifest16": c["manifest16"].hex(),
                "matches": {k: (v == c["field104"]) for k, v in c["hyp"].items()},
                "computed": {k: v.hex() for k, v in c["hyp"].items()},
                "control_19c_is_cipher_sha256": c["field19c"] == c["hyp"]["ctr_sha256_cipher_payload"],
            }
            for c in factory
        ],
        "skipped": skipped,
        "variants": variants,
        "manifest16_grep": grep_hits,
        "hash_scan": hash_hits,
    }
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"\nreport -> {args.out}")


if __name__ == "__main__":
    main()
