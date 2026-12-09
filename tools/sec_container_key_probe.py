#!/usr/bin/env python3
"""sec_ v1 容器载荷密码学探测：用容器明文头里的候选密钥直接试解载荷。

判定 oracle 分三层：
1. GCM tag 校验通过 = 定论；
2. SHA256(明文) == 0x104 的 32B 每镜像摘要（docs/02-bootchain/container-format.md §3 的明文摘要假设）；
3. 明文结构特征（UEFI FV 的 _FVH magic @0x28 / 可打印字符串密度）。

样本：工厂包 sec_bl2.bin（小、快）与 sec_uefi.img（FV 特征明确）。
"""
import hashlib
import struct
import sys

from Crypto.Cipher import AES

IMG_DIR = r"C:/Repos/xiaomi-root/common/_dl/jinghu/x/jinghu_images_OS4.0.5.0.XOXCNXM_17.0/images"
PAYLOAD_OFF = 0x1180
OUT_DIR = r"C:/Repos/xring-o1-unlock-analysis/.osint_scratch/probe_out"


def parse(path):
    try:
        with open(path, "rb") as f:
            d = f.read()
    except OSError as e:
        sys.exit(f"无法读取容器样本 {path}: {e}")
    total_len = struct.unpack_from("<I", d, 0x00C)[0]
    payload_len = struct.unpack_from("<I", d, 0x054)[0]
    return {
        "name": path.split("/")[-1],
        "token": d[0x0E0:0x100],           # key_token 32B（含 0x0FC slot 00000001）
        "digest104": d[0x104:0x124],      # 每镜像 32B 摘要（假设=明文 SHA-256）
        "B": d[0x124:0x134],              # 值 B 16B
        "C": d[0x13C:0x14C],              # 值 C 16B
        "manifest16": d[0x2CC:0x2DC],     # key_manifest 里的 16B 全局常量
        "payload": d[PAYLOAD_OFF:PAYLOAD_OFF + payload_len],
        "payload_len": payload_len,
        "total_len": total_len,
        "raw": d,
    }


def candidate_keys(c):
    t, m = c["token"], c["manifest16"]
    yield ("token[:16]", t[:16])
    yield ("token[:24]", t[:24])
    yield ("token[:32]", t)
    yield ("manifest16", m)
    yield ("manifest16+token[:16]", m + t[:16])
    yield ("token[:16]+manifest16", t[:16] + m)
    yield ("sha256(token)", hashlib.sha256(t).digest())
    yield ("sha256(manifest16)", hashlib.sha256(m).digest())
    yield ("sha256(token[:24])", hashlib.sha256(t[:24]).digest())
    yield ("sha256(token+manifest16)", hashlib.sha256(t + m).digest())
    yield ("B", c["B"])
    yield ("C", c["C"])
    yield ("B+C", c["B"] + c["C"])
    yield ("C+B", c["C"] + c["B"])


def looks_like_fv(dec):
    return b"_FVH" in dec[:0x100]


def printable_density(b):
    if not b:
        return 0.0
    ok = sum(1 for x in b[:4096] if 32 <= x < 127 or x in (9, 10, 13))
    return ok / min(len(b), 4096)


def save_hit(c, mode_desc, dec):
    import os
    out = f"{OUT_DIR}/{c['name']}.{mode_desc}.bin"
    try:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(out, "wb") as f:
            f.write(dec)
    except OSError as e:
        print(f"   [保存命中明文失败: {e}]")
        return
    print(f"   [saved {out}]")


def try_all(c):
    p = c["payload"]
    nblocks = len(p) // 16 * 16
    hits = []
    for kname, key in candidate_keys(c):
        if len(key) not in (16, 24, 32):
            continue
        # --- GCM：nonce ∈ {B[:12], B[:16], C[:12], C[:16]}，tag 取另一个 16B ---
        for nname, nonce, tag in (
            ("B[:12]", c["B"][:12], c["C"]),
            ("B[:16]", c["B"], c["C"]),
            ("C[:12]", c["C"][:12], c["B"]),
            ("C[:16]", c["C"], c["B"]),
        ):
            try:
                cph = AES.new(key, AES.MODE_GCM, nonce=nonce)
                pt = cph.decrypt_and_verify(p, tag)
            except ValueError:
                pt = None
            if pt is not None:
                hits.append(("GCM-VERIFY", kname, nname, "TAG OK"))
                save_hit(c, f"gcm-verify-{kname}-{nname}", pt)
                continue
            cph = AES.new(key, AES.MODE_GCM, nonce=nonce)
            dec = cph.decrypt(p)
            if hashlib.sha256(dec).digest() == c["digest104"]:
                hits.append(("GCM", kname, nname, "digest104 MATCH"))
            if looks_like_fv(dec):
                hits.append(("GCM", kname, nname, "_FVH@head"))
        # --- CBC / CTR：IV ∈ {B, C} ---
        for ivname, iv in (("B", c["B"]), ("C", c["C"])):
            try:
                cph = AES.new(key, AES.MODE_CBC, iv=iv)
            except ValueError:
                cph = None
            if cph is not None:
                dec = cph.decrypt(p[:nblocks])
                if hashlib.sha256(dec).digest() == c["digest104"]:
                    hits.append(("CBC", kname, ivname, "digest104 MATCH"))
                if looks_like_fv(dec):
                    hits.append(("CBC", kname, ivname, "_FVH@head"))
                if printable_density(dec[:64]) > 0.9 and len(dec) > 64:
                    hits.append(("CBC", kname, ivname, "printable>0.9"))
            try:
                cph = AES.new(key, AES.MODE_CTR, nonce=b"", initial_value=iv)
            except ValueError:
                cph = None
            if cph is not None:
                dec = cph.decrypt(p[:nblocks])
                if hashlib.sha256(dec).digest() == c["digest104"]:
                    hits.append(("CTR", kname, ivname, "digest104 MATCH"))
                if looks_like_fv(dec):
                    hits.append(("CTR", kname, ivname, "_FVH@head"))
                if printable_density(dec[:64]) > 0.9 and len(dec) > 64:
                    hits.append(("CTR", kname, ivname, "printable>0.9"))
        # --- ECB ---
        cph = AES.new(key, AES.MODE_ECB)
        dec = cph.decrypt(p[:nblocks])
        if hashlib.sha256(dec).digest() == c["digest104"]:
            hits.append(("ECB", kname, "-", "digest104 MATCH"))
        if looks_like_fv(dec):
            hits.append(("ECB", kname, "-", "_FVH@head"))
    return hits


def main():
    for fname in ("sec_bl2.bin", "sec_uefi.img"):
        c = parse(f"{IMG_DIR}/{fname}")
        print(f"== {c['name']} payload_len={c['payload_len']:#x} "
              f"B={c['B'].hex()} C={c['C'].hex()}")
        hits = try_all(c)
        if not hits:
            print("   全部候选×模式：无命中")
        for h in hits:
            print("   HIT:", h)
        sys.stdout.flush()
    print("done")


if __name__ == "__main__":
    main()
