# 容器格式：sec_ 引导链容器与 TA 镜像容器

本机有两族完全不同的容器，名字都叫"容器"，版本号还都从 1 起。混用会直接读错字段。

本章回答两件事：两族容器各自的字节布局，以及哪些字段是判定点。术语：**TA**（可信应用，Trusted Application）；**keyblob**（被 RSA 包裹的密钥块）；**HPKE**（混合公钥加密，Hybrid Public Key Encryption）；**TOC**（表目录，Table of Contents）。凡未标级者为【实测】，【推断】【未解决】逐处标注。

| 族 | 用途 | 版本字段 | 本章节 |
| --- | --- | --- | --- |
| sec_ 容器 | 引导链部件（xloader、bl2、uefi 等 19 个） | `0x008` u32，值 1 或 2 | §1 到 §5 |
| TA 镜像容器 | TEE 可信应用（`mitee` 封装） | `0x008` u8 `sig_ver`，值 1/2/3 | §6 到 §8 |

两族共享的只有一件事：magic 不同、签名算法不同、证书体系不同，任何字段都不能互相套用。

## 1. sec_ 容器 v1 的完整布局

以 `xloader_a.img`（文件 1,048,576 B，`0x00C` 记 241,344）为例，全部偏移是文件内绝对偏移。

| 偏移 | 长度 | 内容 | 观测值 |
| --- | ---: | --- | --- |
| `0x000` | 8 | magic | `f0 de bc 9a 78 56 34 12`，按小端读是 `0x123456789abcdef0` |
| `0x008` | 4 | version | `1` |
| `0x00C` | 4 | total_len | 241,344；与文件长度不同，文件被填充到分区大小 |
| `0x010` | 4 | 未定 | 0 |
| `0x014` | 4 | header_len | `0xD0` |
| `0x018` | 4 | 未定 | 0 |
| `0x01C` | 4 | header_len 副本 | `0xD0` |
| `0x020` | 48 | TOC，6 项 × (size u32, next u32) | 见 §2 |
| `0x050` | 4 | payload_off | `0x1180` |
| `0x054` | 4 | payload_len | `0x39D40`（xloader）；uefi 是 `0x200000` |
| `0x058` | 120 | 6 条 × 20 B 记录 | 全部 `deadbeef` 填充，最后一条的第 20 字节不同 |

上表是 38 个容器逐个 dump 后取的交集，除长度字段外全部一致。【实测】`parts/sec_*.img`

`0x058` 那 120 字节是最容易被误读的地方。前 5 条完全一致，第 6 条最后一个字节不是 `0xEF`，所以它不是纯填充图案，但也不是任何已知结构。语义未定。

## 2. TOC 布局与分区填充

TOC 的 `next` 字段存的是下一个槽位的绝对偏移，`size` 是长度。6 个槽位在 38 个容器里形状固定：

| 槽 | 指向 | 偏移 | size | 内容 |
| ---: | --- | --- | ---: | --- |
| 0 | crypto_header | `0x0D0` | `0x1F0` | 加密参数、摘要、IV 候选 |
| 1 | 空 | 0 | 0 | 未用 |
| 2 | 空 | 0 | 0 | 未用 |
| 3 | key_manifest | `0x2C0` | `0x50` | 镜像 ID 的权威副本 |
| 4 | signature | `0x310` | `0x190` | RSA-3072 签名 |
| 5 | cert_chain | `0x4A0` | `0xCE0` | 三张 X.509 |

槽 5 的 `next`（即 `0x04C`）存 image id。这一处很隐蔽：`0x04C` 同时是最后一个 TOC 项的 `next` 字段和镜像 ID 字段，两个语义复用同一 4 字节。38 个容器全部自洽：`[0x04C] == [0x2C4]`，即 TOC 结尾处的 ID 必须等于 key_manifest 里的 ID l。这是最快的完整性预检，一条 `cmp` 就能筛出拼接错误的镜像。

槽 5 的 `size` 是 `0xCE0`，`0x4A0 + 0xCE0 = 0x1180`，正好等于 `payload_off`。证书链的长度由 TOC 决定，不由证书自身长度决定，所以尾部有填充（第三张证书结束于 `0x1176`，后面 10 字节是零）。

槽 3 的 `0x2C0` 到 `0x310` 是 key_manifest。`0x2C4` 是镜像 ID，`0x2CC` 起 16 字节是一个全语料同值的常量 `38f418f11405af71da424ae004dfe13f`：两代 jinghu dump 49 处、五个变体包 33 处、工厂包 20 处，共 102 处，全部落在 manifest 区（v1 容器相对 `0x2CC`，`sec_ddr_para.img` 在 `0x2DC`，lhasa v2 在 `0x320`，lhasa 的 `xrse.img` 另有 `0x120` 与 `0x1480`），容器之外 0 处，也没有一处等于语料里任何文件的 SHA-256。它跨构建、跨机型（dijun、violin、lhasa）恒定，不是逐构建量，语义未定。【实测】`tools/sec_container_digest_probe.py`、`.osint_scratch/probe_out/efuse-kat/manifest16_occurrences.txt`

## 3. crypto_header

`0x0D0` 到 `0x2C0` 共 496 字节。这个区里放的是解密与验证所需的全部参数，其中两个 16 字节值从未被解释。

| 偏移 | 长度 | 内容 |
| --- | ---: | --- |
| `0x0D0` | 4 | 子版本 `1` |
| `0x0D8` | 4 | `0x00000102` |
| `0x0DC` | 4 | `0x47306e54`，ASCII `Tn0G` |
| `0x0E0` | 32 | key_token `4f04ecef899d8886be77d40e95fc8343081307dd41e1667f02b01d2100000001` |
| `0x104` | 32 | 每镜像不同的 32 字节摘要 |
| `0x124` | 16 | 值 B，38 个容器里各不相同 |
| `0x134` | 4 | 0 或 1 |
| `0x13C` | 16 | 值 C，与值 B 不相等 |
| `0x14C` | 80 | 全零 |
| `0x19C` | 32 | 密文载荷的 SHA-256，38/38 与实测一致 |
| `0x1BC` | 260 | 全零 |

`0x19C` 的性质已经钉死：对 `[0x1180, 0x1180+payload_len)` 求 SHA-256，38 个容器逐个复算全部相等。也就是说摘要覆盖的是**密文**，明文任何一个字节都无法从容器自身校验。

第二个语料（工厂包 `jinghu_images_OS4.0.5.0.XOXCNXM_17.0/images/`）把它再确认一遍：21 个 `sec_*` 名字里 20 个是 v1 容器，`0x19C` 复算 20/20 相等。两个打包例外要先处理，否则偏移全错：`sec_fdt_all.xml` 是 XML，不是容器；`sec_ddr_para.img` 的容器体从文件 `0x10` 开始，所有容器相对偏移都要加 `0x10`，它的 crypto 头整块为零（key_token、`0x104`、值 B、值 C 全 0），`0x19C` 仍然等于密文摘要。【实测】`tools/sec_container_digest_probe.py`、`.osint_scratch/probe_out/efuse-kat/REPORT.md:134`

`0x104` 的 32 字节看着像 SHA-256，但不是密文的任何已知变换：明文、密文、头部前缀、载荷拼接的 SHA-256 都不是它。最可能的是明文摘要（便于验证解密结果），但没有明文可供对照，所以未定。

工厂包让假设范围又收窄一圈。【实测】三组主假设全否：`H-a`（== SHA256(密文载荷)）0/19，`H-c`（== SHA256(`[0, 0x1180)`)）与 `H-c2`（== SHA256(`[0x100, 0x1180)`)，区间含 `0x104` 自身，自指）各 0/20；附加变体（到 `total_len`、到文件尾、把 `0x104` 剔除）同样 0/20。`sec_ddr_para.img` 的 crypto 头全零，`0x104` 本就为零，不计入 `H-a`。跨代对比把「派生量」这类也排掉：`OS2.0.104.0.VOXCNXM` 变体与 `OS4.0.5.0` 工厂包的四个同逻辑镜像里，key_token（§3 表 `0x0E0` 那一行）与 manifest 常量 `38f418f11405af71da424ae004dfe13f` 逐字节相同，`0x104` 四组全不同；uefi 两代 `payload_len` 同为 `0x200000`，`0x104` 仍不同，所以按长度派生也不成立。剩下两个与全部实测相容的解释：明文载荷的 SHA-256，或签名时生成的每构建 32 字节随机量。两者只差「与明文有无函数关系」，没有明文分不开。结构上更偏前者：密文摘要已经由 `0x19C` 承担，再放一个密文摘要没有用途；`0x104` 紧挨 key_token 与值 B/值 C，位置在同一块解密参数区；TA 容器有明文侧的 `check_digest`（S14 `hash compare failed`），sec_ v1 大概率同构。这一条是【推断】。证据：`tools/sec_container_digest_probe.py`、`.osint_scratch/probe_out/efuse-kat/REPORT.md:161-213`；实验记录 `docs/02-bootchain/experiments/container-key-memscan.md`

值 B（`0x124`）与值 C（`0x13C`）都是 16 字节，长度与 AES 分组、GCM nonce 都吻合。两者在 38 个文件里都随机分布，且互不相同。这给出三种可能：一个是 IV、一个是 tag，或者一个是 IV、另一个是 salt。无法从字节分辨，见 §10。

## 4. 签名与证书链

签名块 `0x310` 到 `0x4A0`。真正起作用的签名在 `0x318`，384 字节，即 RSA-3072 的一个模数长度，按大端存储。

| 项 | 值 |
| --- | --- |
| 算法 | RSASSA-PSS，SHA-256，MGF1-SHA-256 |
| PSS salt 长度 | 32 |
| 覆盖范围 | `[0x000, 0x310)`，从 magic 到 key_manifest 结束，签名块自身不在内 |
| 验证公钥 | `0x8E0` 那张证书（`CA=false`） |

【实测】38 个容器逐个用 `0x8E0` 的公钥重算 PSS 签名全部通过，覆盖区间与 salt 长度都是复算值而非猜测。

三张证书都是 X.509 v3，RSA-3072，`e=65537`，签名算法 PSS/SHA-256，有效期 2024-05-11 至 2034-05-09。

| 偏移 | DER 长度 | Subject | 扩展 |
| --- | ---: | --- | --- |
| `0x4A0` | 0x438（1080） | `CN=N` | `CA=true`，`NVCOUNTER:1` |
| `0x8E0` | 0x441（1089） | `CN=N, O=U` | `CA=false`，`NVCOUNTER:1` |
| `0xD30` | 0x446（1094） | `CN=N, O=XZ` | `NVCOUNTER:1` |

反回滚计数放在 Netscape Comment 扩展（OID `2.16.840.1.113730.1.13`）里，内容是 IA5 字符串 `NVCOUNTER:1`，三张证书都是 1。这是小米自有约定，不是标准的 `X509v3 CRL Number`，也不是微软的 `szOID_NESTED_SIGNATURE`。标准工具链（`openssl verify`、`keytool`）会把它当注释忽略。

一个反例：工厂用的 `sec_xloader_usb.img`（260,992 B，与分区版同类容器）证书段能读到的明文里有 `NVCOUNTER:10` 与时间戳 `240511021116Z`，计数是 10 而不是 1。同一套证书模板、不同计数，说明这个字段被当作版本号用，且工厂版比分区版高 9 级。

旧文档写"两级证书链、RSA-2048、扩展 OID `1.3.6.1.4.1.3704.1.13`"，三处全错，已在勘误表登记。实际是三张证书、RSA-3072、Netscape Comment。哪张签哪张没有定论：`0x4A0` 的 `CA=true` 与 `0x8E0` 的 `CA=false` 是标准的两级形状，`0xD30` 的 `CN=N, O=XZ` 看起来是另一个签发域（`XZ` 是 Xiaomi 的缩写域），它的位置在链尾，不符合"根在最前"的顺序。见 §10。

## 5. sec_ v2：另一代封装

`O3`（lhasa）的固件里有 6 个 v2 容器，字段位置整体位移，算法代数也换了。

| 字段 | v1（本机） | v2（O3） |
| --- | --- | --- |
| version `0x008` | 1 | 2 |
| header_len | `0xD0` | `0x110` |
| payload_off | `0x1180` | `0xCB0` |
| TOC 项数 | 6 | 8 |
| image id 位置 | `0x04C` / `0x2C4` | `0x5C` |
| payload_off/len 字段 | `0x050` / `0x054` | `0x060` / `0x064` |
| 载荷摘要 | SHA-256 @`0x19C` | SHA-384 @`0x1EC` |
| 签名算法 | RSA-3072 PSS | ECDSA P-384 |
| 证书曲线 | RSA-3072 | brainpoolP384r1，`CN=F3 Devices Cert, OU=STD` |

v2 的签名覆盖范围没解出来：试过 4 个区间 × 3 张证书 × 两种摘要模式（SHA-384、Prehashed），全部不匹配。这一条是 O3 的负债，不影响本机结论。

## 6. TA 容器 v3 的完整布局

TA 容器由 `mitee` 组件解析，入口 `process_ta_image()`。v3 是本机 TA 的实际格式，`vdec_ta`（`07578c47-fb20-4d61-a3098be0e5a419d2`）是唯一实测样本，另有 3 个 seed。

| 偏移 | 长度 | 内容 | 约束 |
| --- | ---: | --- | --- |
| `0x000` | 8 | magic `fd 89 ee` + `mitee` | 必须逐字节相等 |
| `0x008` | 1 | `sig_ver` | 1、2、3 |
| `0x009` | 1 | `img_type` | 1 或 2 |
| `0x00A` | 2 | 保留 | 参与摘要 |
| `0x00C` | 4 | 外层长度 `L` | `filesize == L + 0x218` 精确成立 |
| `0x010` | 4 | `w4` | `0x70414930` |
| `0x014` | 4 | `w5` | `0x01800020`，低 16 位是明文前缀长度 `0x20` |
| `0x018` | 32 | 明文参数块 | 参与摘要 |
| `0x038` | 360 | keyblob，RSA 包裹 | 长度 `0x168` |
| `0x1A0` | 24 | 未定位 | 无已知语义 |
| `0x1B8` | 16 | 嵌入的 TA UUID | `07578c47fb204d61a3098be0e5a419d2` |
| `0x1C8` | 4 | 零 | 参与摘要 |
| `0x1CC` | 4 | `alg1` | `0x40000810` |
| `0x1D0` | 4 | keyblob 类型 | bit31 为 XR/OEM 域，低 31 位是白名单索引 |
| `0x1D4` | 4 | `alg2` | `0x0010000C` |
| `0x1D8` | 2 | 低半字 | 必须 `0x20` |
| `0x1DA` | 2 | 高半字 | 必须 0 |
| `0x1DC` | 12 | nonce | 长度 12 |
| `0x1E8` | 0x30 | 密文前最后一段（未定位） | 密文起点两处记录不一致，见 §10 第 8 条 |

上表的约束在 4 个样本上逐个验证过：3,014 次加载里，只有完全满足这些约束的镜像能走到 `TA_CreateEntryPoint`。【实测】`jinghu-parser-fuzz-round3.md` 的 2,851 个样本

两个字段的形状在第二轮才被纠正，记下来避免重复踩：

1. `0x1D8` 是两个 `u16`，低半字 `0x20`、高半字 0。第一轮把它读成 `0x80000020` 一个 dword，于是把 `0x8000` 当成 HPKE 标志位，得出了错误的调用路径。
2. 外层长度是精确等式 `filesize == L + 0x218`，不是"至少"。第一轮写 `L + 0x18` 是把 `0x218` 的低字节漏了。

`0x1A0` 那 24 字节在 4 个样本里都不全同，却没有任何校验函数读它，也没有日志打印。未知区域。

## 7. v3 的检查顺序（S1 到 S16）

把 mmap 的 TA 镜像逐字节扰动，按日志出口给每个检查点编号。这张表是按**执行顺序**排的，可以直接当验证流程读。

| 段 | 函数:行 | 日志 | 返回码 | 触发输入 |
| --- | --- | --- | --- | --- |
| S1 | `process_ta_image:822` | `invalid img_size` | `0xffff0005` | 文件小于 0x40 |
| S2 | `process_ta_image:840` | `invalid or deprecated sig_ver: N` | `0xffff000a` | `[0x008]` 不在 1/2/3 |
| S3 | `v1_process_ta_image:436` → `shdr_verify_signature:283` → `:450` | `crypto_acipher_rsassa_verify faild: ffff3072` | `0xffff000f` | `sig_ver=1`，签名验不过 |
| S4 | `process_ta:489` | `v2_shdr_alloc_and_copy() failed` | `0xffff300f` | 头块越界 |
| S5 | `v2_shdr_alloc_and_copy:66` | `invalid magic` | `0xffff300f` | 内层 magic |
| S6 | `process_ta:495` | `bad format: invalid img_type` | `0xffff0005` | `[0x009]` 不是 1/2 |
| S7 | `process_ta:503` | `v2_bhdr_alloc_and_copy() failed` | `0xffff300f` | 参数块越界 |
| S8 | `ta_decrypt:231` → `process_ta:511` | `v2_ehdr_alloc_and_copy() failed` | `0xffff300f` | 扩展头越界 |
| S9 | `tee_open_cipher:131` | `unsupported algo, kem: 80000044` | `0xffff000a` | `0x1CC` 被改 |
| S10 | `get_keyblob:93` | `invalid type N` | `0xffff0006` | `0x1D0` 越白名单 |
| S11 | `hpke_base_open:110` 起 | `hpke open failed: BAD_DECRYPT` | `0xffff0000` | keyblob 或 nonce 被改 |
| S12 | `process_ta:517` | `bad format: wrong size` | `0xffff0005` | 尺寸字段与实测不符 |
| S13 | `check_digest:383` | `invalid hash algo or size!` | `0xffff0005` | 摘要算法字段 |
| S14 | `check_digest:425` | `hash compare failed` | `0xffff6000` | 明文摘要不符 |
| S15 | `process_ta:537` | `uuid match failed` | `0xffff0005` | `[0x1B8]` 与请求的 UUID 不符 |
| S16 | `TA_CreateEntryPoint` | 无日志 | `0x0` | 全部通过 |

```mermaid
flowchart TD
    in["TA 镜像 mmap"] --> s1["S1 长度小于 0x40"]
    s1 -->|"0xffff0005 invalid img_size"| deny["拒绝"]
    s1 --> s2["S2 sig_ver 不在 1 2 3"]
    s2 -->|"0xffff000a"| deny
    s2 -->|"sig_ver 为 1"| s3["S3 验签 shdr_verify_signature:283"]
    s3 -->|"0xffff000f"| deny
    s2 -->|"sig_ver 为 2 或 3"| s4["S4 头块越界 process_ta:489"]
    s4 -->|"0xffff300f"| deny
    s4 --> s5["S5 内层 magic"]
    s5 -->|"0xffff300f invalid magic"| deny
    s5 --> s6["S6 img_type 不是 1 或 2"]
    s6 -->|"0xffff0005"| deny
    s6 --> s7["S7 参数块越界"]
    s7 -->|"0xffff300f"| deny
    s7 --> s8["S8 扩展头越界 ta_decrypt:231"]
```

图注：补充 §7 表，表保留函数与日志原文，这里只画顺序、v1 分叉与出口码；v1 只走 S1 到 S3，见 §8。

```mermaid
flowchart TD
    s8["S8 扩展头越界"] --> s9["S9 0x1CC 算法字段 tee_open_cipher:131"]
    s9 -->|"0xffff000a"| deny["拒绝"]
    s9 --> s10["S10 0x1D0 keyblob 类型 get_keyblob:93"]
    s10 -->|"0xffff0006"| deny
    s10 --> s11["S11 hpke_base_open:110 解密 keyblob"]
    s11 -->|"0xffff0000 BAD_DECRYPT"| deny
    s11 --> s12["S12 尺寸字段与实测不符"]
    s12 -->|"0xffff0005 wrong size"| deny
    s12 --> s13["S13 摘要算法字段 check_digest:383"]
    s13 -->|"0xffff0005"| deny
    s13 --> s14["S14 明文摘要比对 check_digest:425"]
    s14 -->|"0xffff6000 hash compare failed"| deny
    s14 --> s15["S15 0x1B8 UUID 与请求不符"]
    s15 -->|"0xffff0005 uuid match failed"| deny
    s15 --> ok["S16 TA_CreateEntryPoint 返回 0x0"]
```

图注：承接上图，S9 之后进入解密与摘要；3,014 次加载只产生 8 个返回码，见下文。

全部 3,014 次加载只产生了 8 个不同的返回码：`0x0`、`0xffff0000`、`0xffff0005`、`0xffff0006`、`0xffff000a`、`0xffff000f`、`0xffff300f`、`0xffff6000`。返回码集合这么窄，说明解析器在早期就把绝大多数畸形输入归一化了，没有留下状态机式的中间态。

`0xffff000f` 是 `TEE_ERROR_SECURITY`。第一轮把它标成 `SHORT_BUFFER`，是错的；`ffff3072` 是内层 `crypto_acipher_rsassa_verify` 的 `TEE_ERROR_SIGNATURE_INVALID`，两码是两个域。

## 8. v1 分支与 v3 的差异

`sig_ver=1` 走 `v1_process_ta_image:436`，这是一条几乎不读输入的旧路径。

对 `0x009` 到 `0x1FF` 的 503 个位置逐字节翻转，全部落在同一个出口：`shdr_verify_signature:283` 返回 `0xffff000f`。也就是说 v1 分支只读三样东西：magic 8 字节、`0x008` 一个字节、文件长度。其余字节全部进不了逻辑。

v1 的头部长度是编译期常量 336（`0x150`），`img_size` 直接取文件长度。出口分布：

| 出口 | 返回码 | 样本数 |
| --- | --- | ---: |
| `process_ta_image:822`（长度 < 0x40） | `0xffff0005` | 13 |
| `shdr_alloc_and_copy:102`（magic） | `0xffff000f` | 42 |
| `shdr_alloc_and_copy:125`（`img_size < 336`） | `0xffff000f` | 69 |
| `shdr_verify_signature:283` | `0xffff000f` | 2,612 |
| `process_ta_image:840`（sig_ver） | `0xffff000a` | 14 |

2,759 个标注样本里没有一个拿到 `0x00000004`（`TEE_ERROR_ITEM_NOT_FOUND`），说明没有一条路径绕到"找不到条目"的软失败分支。

两版并列：

| 项 | v1 分支 | v3 分支 |
| --- | --- | --- |
| 入口 | `v1_process_ta_image:436` | `process_ta:769` |
| 头长 | 常量 336 | 由 `L` 与字段共同决定 |
| 尺寸来源 | 文件长度 | `filesize == L + 0x218`，且 `w5` 低半字、`0x1D8` 低半字 |
| 密钥路径 | 无（不调 `get_ta_signing_key`） | keyblob → `hrot_derive_rk_kek` → HPKE |
| 最深检查点 | `shdr_verify_signature:283`（RSA 验签） | `process_ta:537`（UUID 匹配） |
| 返回码集合 | 3 个 | 6 个 |
| 日志特征 | 从不打印 `Using hardcoded TA signing key` | 打印该行，随后走 keyblob |

上游 OP-TEE 的 `struct shdr` 是 20 字节：`<IIIIHH`（magic `0x4f545348`、img_type、img_size、algo、hash_size、sig_size）。本机 v1 的 336 字节头是它的扩展版，magic 也不同（`mitee` 而非 `OPTE`），所以不能拿上游解析器直接套。

## 9. 判定

引导链容器的签名面是闭合的：magic、版本、TOC、ID 双写、摘要、三张证书、PSS 覆盖头全部自洽，38 个样本零例外。可攻击的点只剩载荷密码学本身，而这需要密钥，密钥不在明文 flash 里（271M 个 HMAC 候选零命中，见 `docs/00-campaign/errata.md`）。这条线是死的。

TA 容器的面窄得多，但也没打开：v1 分支只读 3 个字段，全部输入都被 RSA 验签挡住；v3 的字段边界稳固（3,014 次加载零 panic、零 hang、最慢 0.41 s），长度字段不可利用，解析器没有可写的越界点。唯一还有余地的是 `0x1A0` 那 24 字节未知区域与 `alg1`/`alg2` 的组合空间，两者都需要设备侧调试能力才能探。

## 10. 未解决

1. `0x124`（值 B）与 `0x13C`（值 C）哪个是 IV、哪个是 tag 或 salt。需要明文与密文成对样本，或拿到解密实现。
2. `0x104` 那 32 字节摘要覆盖什么。明文载荷的 SHA-256 与每构建随机量两个解释都还活着，没有明文分不开；密文、头前缀、自指区间、按长度派生四项已排，见 §3。
3. `0x058` 那 120 字节记录的结构与用途，第 6 条为何不同。
4. 三张证书谁签谁，`0xD30`（`O=XZ`）在链中的位置为何排在末尾。
5. v2 容器的签名覆盖范围，4 区间 × 3 证书 × 2 摘要模式全部失配。
6. TA 容器 `0x1A0` 的 24 字节。4 个样本内容不同，无读者。
7. `w4 = 0x70414930` 的语义（ASCII 形状像 `0I Ap` 的变体，无证据）。
8. TA v3 的密文起点。第一轮按字段表记 `0x1E8`，第三轮的长度等式 `filesize == L + 0x218`（样本 `0x75c68` 对 `L=0x75a50`）推出载荷前有 `0x218` 字节头，两者差 `0x30`。哪个读法正确未定，可能是 `0x1E8` 到 `0x217` 还有一段未识别的 48 字节结构。
9. `0x2CC` 那 16 字节常量 `38f418f11405af71da424ae004dfe13f` 是什么。全语料 102 处同值，容器外 0 处，不等于任何已知文件哈希，见 §2。
