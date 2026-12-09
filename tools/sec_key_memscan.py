#!/usr/bin/env python3
"""sec_ v1 容器 AES 载荷密钥的离线内存搜索。

被测假设：某份 dump 的某个对齐窗口就是 sec_ 容器载荷的 AES 密钥（128/192/256 位）。

判定 oracle 三层：
1. GCM tag 校验通过（nonce/tag 取容器 0x124 值 B 与 0x13C 值 C 的四种组合）= 定论；
2. 全载荷解密后 SHA-256 == 0x104 的 32B 每镜像摘要（docs/02-bootchain/container-format.md §3
   的明文摘要假设）= 定论；
3. 明文结构：首块全零（UEFI FV 零向量）、MTK 镜像 magic（BRLYT / EMMC_BOOT / AND_ROM_INFO /
   ELF）、或 32 字节高可打印密度 = 候选，必须再过 1 或 2 才算命中。

模式：
filter      每个候选只做一次 ECB 批运算（8 块加密 + 2 块解密），在 6 个快速 scheme
            （GCM-B/C 的 96 位 nonce、CTR-B/C、CBC-B/C）上还原明文前两块并做结构判定。
            便宜，但对"首块既非零、无 magic、又不可打印"的明文可能漏判。
exhaustive  不做结构筛选，每个候选直接跑全载荷定论式检查。慢，是该假设下的完整覆盖。
hex         把 dump 里的十六进制字符串（32/48/64 字符）当密钥试。

用法：
  python tools/sec_key_memscan.py --mode filter --align 16 --keylen 16 --jobs 32
  python tools/sec_key_memscan.py --mode exhaustive --align 16 --keylen 16 --jobs 32
  python tools/sec_key_memscan.py --mode hex --jobs 32
"""
from __future__ import annotations

import argparse
import hashlib
import json
import mmap
import os
import re
import struct
import sys
import time
from dataclasses import dataclass
from multiprocessing import Pool

from Crypto.Cipher import AES
from Crypto.Util.strxor import strxor

IMG_DIR = r"C:/Repos/xiaomi-root/common/_dl/jinghu/x/jinghu_images_OS4.0.5.0.XOXCNXM_17.0/images"
DUMP_ROOT = r"C:/Repos/xiaomi-root/jinghu-dump"
OUT_DIR = r"C:/Repos/xring-o1-unlock-analysis/.osint_scratch/probe_out"
PAYLOAD_OFF = 0x1180

# 任务点名的材料
MATERIALS = [
    f"{DUMP_ROOT}/2026-11-30/bootrom/raw/be000000_12MiB.bin",
    f"{DUMP_ROOT}/2026-11-30/bootrom/raw/ctrl_gicd_ebc00000_4KiB.bin",
    f"{DUMP_ROOT}/2026-11-30/bootrom/raw/ns_sensorhub_44d00000_64KiB.bin",
    f"{DUMP_ROOT}/2026-11-30/bootrom/raw/ram_top_2ffffe000_4KiB.bin",
    f"{DUMP_ROOT}/2026-11-30/bootrom/raw/ram_top_83ffff000_4KiB.bin",
    f"{DUMP_ROOT}/2026-11-30/bootrom/raw/ramhole_023c0000_4KiB.bin",
    f"{DUMP_ROOT}/2026-11-30/bootrom/raw/ramhole_07ffd000_4KiB.bin",
    f"{DUMP_ROOT}/2026-11-30/bootrom/raw/sec_region_bfffe000_4KiB.bin",
    f"{DUMP_ROOT}/2026-11-30/bootrom/raw/ufs_param_70001000_4KiB.bin",
    f"{DUMP_ROOT}/2026-11-30/xrmem/sec_big.bin",
    f"{DUMP_ROOT}/2026-11-30/xrmem/w_24200000.bin",
    f"{DUMP_ROOT}/2026-11-30/xrmem/w_bc000000.bin",
    f"{DUMP_ROOT}/2026-11-30/xrddr-reserved.bin",
    f"{DUMP_ROOT}/2026-12-01/uefi-warmboot/w_5f800000.bin",
    f"{DUMP_ROOT}/2026-12-01/uefi-warmboot/cycle2/w_5f800000.bin",
]

# 同目录的其余窗口，任务未点名，体量小，顺手覆盖
EXTRAS = [
    f"{DUMP_ROOT}/2026-11-30/xrmem/w_35180000.bin",
    f"{DUMP_ROOT}/2026-11-30/xrmem/w_43480000.bin",
    f"{DUMP_ROOT}/2026-11-30/xrmem/w_47d80000.bin",
    f"{DUMP_ROOT}/2026-11-30/xrmem/w_48580000.bin",
    f"{DUMP_ROOT}/2026-11-30/xrmem/w_48d80000.bin",
    f"{DUMP_ROOT}/2026-11-30/xrmem/w_a0000000.bin",
    f"{DUMP_ROOT}/2026-11-30/xrmem/w_a0a00000.bin",
    f"{DUMP_ROOT}/2026-11-30/xrmem/w_b6000000.bin",
    f"{DUMP_ROOT}/2026-11-30/xrmem/w_b6800000.bin",
    f"{DUMP_ROOT}/2026-11-30/xrmem/w_b7000000.bin",
    f"{DUMP_ROOT}/2026-11-30/xrmem/w_b7800000.bin",
    f"{DUMP_ROOT}/2026-11-30/xrmem/w_b8000000.bin",
    f"{DUMP_ROOT}/2026-11-30/xrmem/w_b8800000.bin",
    f"{DUMP_ROOT}/2026-11-30/xrmem/w_b9000000.bin",
    f"{DUMP_ROOT}/2026-11-30/xrmem/w_b9800000.bin",
    f"{DUMP_ROOT}/2026-11-30/xrmem/w_ba000000.bin",
    f"{DUMP_ROOT}/2026-11-30/xrmem/w_ba800000.bin",
    f"{DUMP_ROOT}/2026-11-30/xrmem/w_bb000000.bin",
    f"{DUMP_ROOT}/2026-12-01/uefi-warmboot/w_62050000.bin",
    f"{DUMP_ROOT}/2026-12-01/uefi-warmboot/w_63c00000.bin",
    f"{DUMP_ROOT}/2026-12-01/uefi-warmboot/w_64240000.bin",
    f"{DUMP_ROOT}/2026-12-01/uefi-warmboot/cycle2/w_62050000.bin",
]

MAGICS = (
    b"BRLYT",
    b"BRLY",
    b"EMMC_BOOT",
    b"AND_ROM_INFO",
    b"AND_",
    b"\x7fELF",
    b"BOOT",
    b"BL2\x00",
    b"MMM",
)
# 可打印字节查表：可打印（含 tab/lf/cr）-> b"\x01"，其余 -> b"\x00"
_PRINT_TBL = bytes(
    1 if (0x20 <= i < 0x7F or i in (0x09, 0x0A, 0x0D)) else 0 for i in range(256)
)
# 32 字节随机缓冲的可打印数期望 11.9、标准差 2.73；阈值 26 对应随机误报约 2e-7
PRINT_PAIR_GATE = 26
HEX_RE = re.compile(rb"(?<![0-9A-Fa-f])[0-9A-Fa-f]{32}(?:[0-9A-Fa-f]{16}){0,2}(?![0-9A-Fa-f])")


@dataclass(frozen=True)
class Vector:
    name: str
    payload: bytes
    payload_len: int
    b: bytes
    c: bytes
    digest104: bytes


def log(msg):
    print(msg, flush=True)


def parse_vector(fname):
    path = f"{IMG_DIR}/{fname}"
    try:
        with open(path, "rb") as f:
            head = f.read(PAYLOAD_OFF)
            payload_len = struct.unpack_from("<I", head, 0x054)[0]
            payload = f.read(payload_len)
    except OSError as e:
        sys.exit(f"无法读取容器样本 {path}: {e}")
    if len(head) < PAYLOAD_OFF or len(payload) != payload_len:
        sys.exit(f"{fname} 载荷截断: {len(payload)} != {payload_len}")
    if payload_len % 16:
        sys.exit(f"{fname} 载荷不是 16 的整倍数: {payload_len:#x}，无法做 CBC 判定")
    return Vector(
        name=fname,
        payload=payload,
        payload_len=payload_len,
        b=head[0x124:0x134],
        c=head[0x13C:0x14C],
        digest104=head[0x104:0x124],
    )


@dataclass(frozen=True)
class Plan:
    enc_in: bytes
    enc_mask: bytes
    dec_in: bytes
    slots: tuple


def scheme_plan(v):
    """6 个快速 scheme 的 ECB 批运算输入。

    enc 方向 8 块：GCM 96 位 nonce 的计数器块 2、3（B 与 C 各一组），
    CTR 的初始计数器 B、B+1、C、C+1，与密文异或即明文。
    dec 方向 2 块：CBC 下 D(K, ct0)、D(K, ct1)，再与 IV/前一块明文异或。
    """
    ct0 = v.payload[0:16]
    ct1 = v.payload[16:32]
    b, c = v.b, v.c
    b_next = ((int.from_bytes(b, "big") + 1) & ((1 << 128) - 1)).to_bytes(16, "big")
    c_next = ((int.from_bytes(c, "big") + 1) & ((1 << 128) - 1)).to_bytes(16, "big")
    enc_in = b"".join(
        (
            b[:12] + b"\x00\x00\x00\x02",
            b[:12] + b"\x00\x00\x00\x03",
            c[:12] + b"\x00\x00\x00\x02",
            c[:12] + b"\x00\x00\x00\x03",
            b,
            b_next,
            c,
            c_next,
        )
    )
    slots = (
        ("gcm_b12", 0, False, b),
        ("gcm_c12", 2, False, c),
        ("ctr_b", 4, False, b),
        ("ctr_c", 6, False, c),
        ("cbc_b", 0, True, b),
        ("cbc_c", 0, True, c),
    )
    return Plan(enc_in=enc_in, enc_mask=(ct0 + ct1) * 4, dec_in=ct0 + ct1, slots=slots)


_VEC = {}
_PLAN = None
_ORACLE = None


def _init(vec_list, out_dir, oracle_name):
    global _VEC, _PLAN, _ORACLE, OUT_DIR
    _VEC = {v.name: v for v in vec_list}
    _ORACLE = _VEC[oracle_name]
    _PLAN = scheme_plan(_ORACLE)
    OUT_DIR = out_dir


def _classify(dec, v):
    if hashlib.sha256(dec[: v.payload_len]).digest() == v.digest104:
        return "DIGEST_OK"
    if b"_FVH" in dec[:0x100]:
        return "FVH"
    head = dec[:4096]
    if head and sum(head.translate(_PRINT_TBL)) / len(head) > 0.85:
        return "PRINTABLE"
    return ""


def verify_key(key):
    """对该 key 跑全部 scheme 的全载荷验证，返回 [(verdict, vector:scheme, 明文)]。"""
    out = []
    for v in _VEC.values():
        payload = v.payload
        b, c = v.b, v.c
        gcm_variants = (
            ("gcm_ivB12_tagC", b[:12], c),
            ("gcm_ivC12_tagB", c[:12], b),
            ("gcm_ivB16_tagC", b, c),
            ("gcm_ivC16_tagB", c, b),
        )
        for sname, nonce, tag in gcm_variants:
            try:
                pt = AES.new(key, AES.MODE_GCM, nonce=nonce).decrypt_and_verify(
                    payload, tag
                )
            except ValueError:
                continue
            out.append(("TAG_OK", f"{v.name}:{sname}", pt))
        for sname, iv in (("cbc_ivB", b), ("cbc_ivC", c)):
            try:
                dec = AES.new(key, AES.MODE_CBC, iv=iv).decrypt(payload)
            except ValueError:
                continue
            verdict = _classify(dec, v)
            if verdict:
                out.append((verdict, f"{v.name}:{sname}", dec))
        for sname, iv in (("ctr_ivB", b), ("ctr_ivC", c)):
            try:
                dec = AES.new(
                    key, AES.MODE_CTR, nonce=b"", initial_value=iv
                ).decrypt(payload)
            except ValueError:
                continue
            verdict = _classify(dec, v)
            if verdict:
                out.append((verdict, f"{v.name}:{sname}", dec))
    return out


def save_hit(key, vec_scheme, plain, verdict):
    keyhex = key.hex()
    base = f"{OUT_DIR}/key_{keyhex}.{vec_scheme.replace(':', '.')}"
    meta = {
        "key": keyhex,
        "key_bits": len(key) * 8,
        "vector_scheme": vec_scheme,
        "verdict": verdict,
        "plaintext_sha256": hashlib.sha256(plain).hexdigest(),
        "plaintext_len": len(plain),
        "plaintext_head_hex": plain[:64].hex(),
    }
    try:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(base + ".json", "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        with open(base + ".head4k.bin", "wb") as f:
            f.write(plain[:4096])
    except OSError as e:
        log(f"   [落盘失败 {base}: {e}]")
        return
    log(f"   [saved {base}.json / .head4k.bin]")


def _candidate_tier(p0, p1):
    if p0 == bytes(16):
        return "zero16"
    if p0.startswith(MAGICS):
        return "magic"
    if p0.count(0) >= 12:
        return "zeros12"
    if sum((p0 + p1).translate(_PRINT_TBL)) >= PRINT_PAIR_GATE:
        return "print"
    return ""


def _scan_filter(data, keylen, step, plan):
    """结构筛选。每窗口一次 ECB 批运算，6 个 scheme 各出一对明文块。"""
    hits = []
    n = len(data) - keylen + 1
    windows = 0
    for off in range(0, n, step):
        w = data[off : off + keylen]
        windows += 1
        if not any(w):
            continue
        aes = AES.new(w, AES.MODE_ECB)
        e = strxor(aes.encrypt(plan.enc_in), plan.enc_mask)
        dec = aes.decrypt(plan.dec_in)
        for sname, slot, is_dec, iv in plan.slots:
            if is_dec:
                p0 = strxor(dec[0:16], iv)
                p1 = strxor(dec[16:32], p0)
            else:
                p0 = e[slot * 16 : slot * 16 + 16]
                p1 = e[slot * 16 + 16 : slot * 16 + 32]
            tier = _candidate_tier(p0, p1)
            if tier:
                hits.append((sname, tier, w.hex()))
    return windows, hits


def _exhaustive_plan(checks, v):
    """把 --checks 的 token 展开成 [(类型, 名字, IV/nonce, tag)]。"""
    b, c = v.b, v.c
    table = {
        "gcm_b": ("gcm", "gcm_ivB12_tagC", b[:12], c),
        "gcm_c": ("gcm", "gcm_ivC12_tagB", c[:12], b),
        "gcm_b16": ("gcm", "gcm_ivB16_tagC", b, c),
        "gcm_c16": ("gcm", "gcm_ivC16_tagB", c, b),
        "cbc_b": ("cbc", "cbc_ivB", b, None),
        "cbc_c": ("cbc", "cbc_ivC", c, None),
        "ctr_b": ("ctr", "ctr_ivB", b, None),
        "ctr_c": ("ctr", "ctr_ivC", c, None),
    }
    out = []
    for tok in (t.strip() for t in checks.split(",")):
        if tok not in table:
            sys.exit(f"未知 check token: {tok}，可用: {sorted(table)}")
        out.append(table[tok])
    return out


def _scan_exhaustive(data, keylen, step, checks, v):
    """不做筛选：每个候选直接跑全载荷定论式检查。"""
    hits = []
    n = len(data) - keylen + 1
    windows = 0
    payload = v.payload
    digest = v.digest104
    plan = _exhaustive_plan(checks, v)
    for off in range(0, n, step):
        w = data[off : off + keylen]
        windows += 1
        if not any(w):
            continue
        for kind, sname, iv, tag in plan:
            if kind == "gcm":
                try:
                    AES.new(w, AES.MODE_GCM, nonce=iv).decrypt_and_verify(payload, tag)
                except ValueError:
                    continue
                hits.append((sname, "TAG_OK", w.hex()))
            elif kind == "cbc":
                dec = AES.new(w, AES.MODE_CBC, iv=iv).decrypt(payload)
                if hashlib.sha256(dec).digest() == digest:
                    hits.append((sname, "DIGEST_OK", w.hex()))
                elif b"_FVH" in dec[:0x100]:
                    hits.append((sname, "FVH", w.hex()))
            else:
                dec = AES.new(
                    w, AES.MODE_CTR, nonce=b"", initial_value=iv
                ).decrypt(payload)
                if hashlib.sha256(dec).digest() == digest:
                    hits.append((sname, "DIGEST_OK", w.hex()))
                elif b"_FVH" in dec[:0x100]:
                    hits.append((sname, "FVH", w.hex()))
    return windows, hits


def _scan_hex(data):
    hits = []
    windows = 0
    for m in HEX_RE.finditer(data):
        key = bytes.fromhex(m.group().decode("ascii"))
        windows += 1
        hits.append(("hexstr", f"len{len(key)}", key.hex()))
    return windows, hits


def scan_task(task):
    path, start, end, keylen, step, mode, checks = task
    t0 = time.perf_counter()
    try:
        with open(path, "rb") as f:
            mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
            try:
                data = mm[start:end]
            finally:
                mm.close()
    except (OSError, ValueError) as e:
        log(f"   [读失败 {path} {start:#x}: {e}]")
        return {"path": path, "start": start, "end": end, "windows": 0,
                "hits": [], "sec": 0.0, "byte": -1}
    if mode == "filter":
        windows, hits = _scan_filter(data, keylen, step, _PLAN)
    elif mode == "exhaustive":
        windows, hits = _scan_exhaustive(data, keylen, step, checks, _ORACLE)
    else:
        windows, hits = _scan_hex(data)
    return {
        "path": path,
        "start": start,
        "end": end,
        "windows": windows,
        "hits": hits,
        "sec": time.perf_counter() - t0,
        "byte": -1,
    }


def self_test():
    """合成样本自检：已知密钥埋进随机缓冲，两个扫描路径 + 全载荷验证都要把它找出来。"""
    global _VEC
    ok = True
    cases = []

    # GCM：96 位 nonce、tag 入 C，三种密钥宽度
    for keylen in (16, 24, 32):
        key = bytes(range(keylen))
        plain = b"BRLYT" + bytes(11) + os.urandom(4080)
        nonce = bytes(range(0x40, 0x4C))
        ct, tag = AES.new(key, AES.MODE_GCM, nonce=nonce).encrypt_and_digest(plain)
        cases.append(
            (
                "gcm",
                keylen,
                key,
                Vector("selftest", ct, len(ct), nonce + b"\x00\x00\x00\x01", tag,
                       hashlib.sha256(plain).digest()),
                "TAG_OK",
            )
        )

    # CBC：首块零向量（UEFI FV 形状），IV 入 B，digest104 定论
    key = bytes(range(16))
    iv = os.urandom(16)
    plain = bytes(16) + b"BRLYT" + bytes(11) + os.urandom(4096 - 32)
    ct = AES.new(key, AES.MODE_CBC, iv=iv).encrypt(plain)
    cases.append(
        ("cbc", 16, key,
         Vector("selftest_cbc", ct, len(ct), iv, os.urandom(16),
                hashlib.sha256(plain).digest()), "DIGEST_OK")
    )

    # CTR：128 位初始计数器入 B
    key = bytes(range(16, 32))
    iv = os.urandom(16)
    plain = b"BRLYT" + bytes(11) + os.urandom(4096 - 16)
    ct = AES.new(key, AES.MODE_CTR, nonce=b"", initial_value=iv).encrypt(plain)
    cases.append(
        ("ctr", 16, key,
         Vector("selftest_ctr", ct, len(ct), iv, os.urandom(16),
                hashlib.sha256(plain).digest()), "DIGEST_OK")
    )

    for kind, keylen, key, v, want in cases:
        plan = scheme_plan(v)
        buf = os.urandom(4096) + key + os.urandom(4096)
        w, hits = _scan_filter(buf, keylen, 16, plan)
        filt = [h for h in hits if h[2] == key.hex()]
        w2, hits2 = _scan_exhaustive(buf, keylen, 16, "gcm_b,gcm_c,cbc_b,cbc_c,ctr_b,ctr_c", v)
        exh = [h for h in hits2 if h[2] == key.hex()]
        _VEC = {"selftest": v}
        full = verify_key(key)
        _VEC = {}
        got = [f[0] for f in full]
        print(
            f"selftest {kind} keylen={keylen}: windows={w}/{w2} "
            f"filter_hit={len(filt)} schemes={sorted({h[0] for h in filt})} "
            f"tiers={sorted({h[1] for h in filt})} "
            f"exhaustive_hit={len(exh)} verdicts={got}"
        )
        ok &= bool(filt) and bool(exh) and want in got
    print("SELFTEST " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("filter", "exhaustive", "hex"), default="filter")
    ap.add_argument("--align", type=int, choices=(16, 8, 4, 1), default=16)
    ap.add_argument("--keylen", type=int, choices=(16, 24, 32), default=16)
    ap.add_argument("--checks", default="gcm_b,gcm_c,cbc_b,ctr_b",
                    help="exhaustive 的检查项，逗号分隔：gcm_b,gcm_c,gcm_b16,gcm_c16,"
                         "cbc_b,cbc_c,ctr_b,ctr_c")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 4)
    ap.add_argument("--group", choices=("materials", "extras", "all"), default="materials")
    ap.add_argument("--files", default="", help="逗号分隔的绝对路径，覆盖 --group")
    ap.add_argument("--dir", action="append", default=[],
                    help="目录，递归纳入其下所有普通文件；可重复")
    ap.add_argument("--vector", default="sec_bl2.bin", help="exhaustive 的 oracle 样本")
    ap.add_argument("--chunk", type=int, default=4 << 20)
    ap.add_argument("--max-chunks", type=int, default=0, help="冒烟用：只跑前 N 个 chunk")
    ap.add_argument("--self-test", action="store_true", help="合成样本自检后退出")
    args = ap.parse_args()

    if args.self_test:
        sys.exit(self_test())

    files = [p for p in (args.files.split(",") if args.files else []) if p]
    for d in args.dir:
        for dirpath, _dirnames, filenames in os.walk(d):
            for fname in filenames:
                path = os.path.join(dirpath, fname)
                if os.path.isfile(path):
                    files.append(path)
    files = sorted(set(files))
    if not files:
        files = {"materials": MATERIALS, "extras": EXTRAS,
                 "all": MATERIALS + EXTRAS}[args.group]

    vec_all = [parse_vector("sec_bl2.bin"), parse_vector("sec_uefi.img")]
    names = {v.name for v in vec_all}
    if args.vector not in names:
        sys.exit(f"未知 oracle 样本 {args.vector}")

    tasks = []
    total_bytes = 0
    per_file_bytes = {}
    for path in files:
        try:
            size = os.path.getsize(path)
        except OSError as e:
            log(f"[跳过 {path}: {e}]")
            continue
        total_bytes += size
        per_file_bytes[path] = size
        for start in range(0, size, args.chunk):
            end = min(start + args.chunk, size)
            if args.mode == "filter":
                min_len = max(args.keylen, 32)  # filter 一次出两块明文
            elif args.mode == "exhaustive":
                min_len = args.keylen
            else:
                min_len = 1
            if end - start < min_len:
                continue
            tasks.append((path, start, end, args.keylen, args.align, args.mode,
                          args.checks))
    if args.max_chunks:
        tasks = tasks[: args.max_chunks]

    log(
        f"mode={args.mode} align={args.align} keylen={args.keylen} "
        f"checks={args.checks if args.mode == 'exhaustive' else '-'} "
        f"oracle={args.vector} files={len(files)} bytes={total_bytes} "
        f"chunks={len(tasks)} jobs={args.jobs}"
    )
    t0 = time.perf_counter()
    per_file = {}
    all_hits = []
    done = 0
    with Pool(
        args.jobs, initializer=_init, initargs=(vec_all, OUT_DIR, args.vector)
    ) as pool:
        for r in pool.imap_unordered(scan_task, tasks, chunksize=1):
            done += 1
            st = per_file.setdefault(
                r["path"], {"windows": 0, "cpu": 0.0, "hits": 0}
            )
            st["windows"] += r["windows"]
            st["cpu"] += r["sec"]
            st["hits"] += len(r["hits"])
            for h in r["hits"]:
                all_hits.append(
                    {"file": r["path"], "offset": r["start"], "scheme": h[0],
                     "tier": h[1], "key": h[2]}
                )
            if done % 20 == 0 or done == len(tasks):
                el = time.perf_counter() - t0
                wtot = sum(s["windows"] for s in per_file.values())
                log(
                    f"   {done}/{len(tasks)} chunks  {wtot/1e6:.2f}M windows  "
                    f"{wtot/el/1e3:.1f}k win/s  hits={len(all_hits)}"
                )

    el = time.perf_counter() - t0
    win_total = sum(s["windows"] for s in per_file.values())

    log("== 幸存候选全载荷验证 ==")
    confirmed = []
    seen = set()
    for h in all_hits:
        key = bytes.fromhex(h["key"])
        if key in seen:
            continue
        seen.add(key)
        res = verify_key(key)
        for verdict, vec_scheme, pt in res:
            confirmed.append(
                {"verdict": verdict, "vector_scheme": vec_scheme,
                 "key": h["key"], "file": h["file"], "offset": h["offset"],
                 "tier": h["tier"]}
            )
            log(
                f"   CONFIRMED {verdict} {vec_scheme} key={h['key']} "
                f"@ {h['file']}+{h['offset']:#x}"
            )
            save_hit(key, vec_scheme, pt, verdict)
        if not res:
            log(
                f"   rejected {len(h['key']) * 4}-bit key={h['key']} "
                f"@ {h['file']}+{h['offset']:#x} [{h['tier']}]"
            )

    report = {
        "mode": args.mode,
        "keylen": args.keylen,
        "align": args.align,
        "checks": args.checks,
        "oracle": args.vector,
        "elapsed_sec": round(el, 1),
        "windows_total": win_total,
        "windows_per_sec": round(win_total / el, 1) if el else None,
        "bytes_total": total_bytes,
        "files": {
            p: {
                "bytes": per_file_bytes.get(p, 0),
                "windows": s["windows"],
                "hits": s["hits"],
                "cpu_sec": round(s["cpu"], 1),
                "win_per_cpu_sec": round(s["windows"] / s["cpu"], 1) if s["cpu"] else None,
            }
            for p, s in per_file.items()
        },
        "hits": all_hits,
        "confirmed": confirmed,
    }
    slug = args.checks.replace(",", "+") if args.mode == "exhaustive" else ""
    tag = f"{args.mode}-k{args.keylen}-a{args.align}" + (f"-{slug}" if slug else "")
    try:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(f"{OUT_DIR}/memscan_{tag}.json", "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        log(f"report -> {OUT_DIR}/memscan_{tag}.json")
    except OSError as e:
        log(f"[报告落盘失败: {e}]")

    log("== 每文件 ==")
    for p, s in sorted(per_file.items()):
        rate = s["windows"] / s["cpu"] if s["cpu"] else 0
        log(
            f"{p}: bytes={per_file_bytes.get(p, 0)} windows={s['windows']} "
            f"hits={s['hits']} cpu={s['cpu']:.0f}s rate={rate/1e3:.0f}k win/s"
        )
    log(
        f"TOTAL windows={win_total} bytes={total_bytes} elapsed={el:.0f}s "
        f"rate={win_total/el/1e3:.0f}k win/s hits={len(all_hits)} "
        f"confirmed={len(confirmed)}"
    )


if __name__ == "__main__":
    main()
