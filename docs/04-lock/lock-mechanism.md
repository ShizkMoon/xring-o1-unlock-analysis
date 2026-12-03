# 锁判定机制：观测点、分层结构与「key 在哪」的全盘否决

本章回答一件事：这台机器怎么判「锁」。答案是三个层次叠起来的一次合成判定，而不是某个分区的某个字节。
token 的铸造仪式（MiToken）单独成章，见 `docs/04-lock/mitoken-ceremony.md`。

## 1. 观测点：它在每次启动和每条命令前都读一次 RPMB

UEFI 每次启动都在 RPMB 里找一个 token，紧跟着才决定 verified boot state。原文（`logfs` 分区 `UEFILOG0.TXT:176-177`，十份日志逐字相同）：【实测】`jinghu-lockstate-analysis.md:20`

```text
[UEFI][cpu0][2.875217] RpmbGetHmac(159), CryptoReeRpmbHmac IsTee:FALSE  Done
[UEFI][cpu0][2.875239] Verify Token : Not Found
[UEFI][cpu0][2.875305] [AvbVerify][SetVerifiedBootStateByVerifyResult:109]avb verify result: OK!
```

四条读数：

1. 单次安静启动是 10 读 6 判，分成两簇：第一簇 8 读跨 3,164 µs，第二簇 2 读间隔 12,882 µs。判定只出现在第 1、2、3、8 读之后与第二簇两次读之后。【实测】`jinghu-token-hmac-analysis.md:129`
2. 每行 `RpmbGetHmac` 对应一次 RPMB 事务，间隔 250 到 650 µs，是 UFS 上一次 RPMB 读往返的量级。【实测】
3. 读也发生在每条 fastboot 命令处理之前：`4.508400` 读一次并判定，`4.508733` 才收包，`4.519313` 打印 `Token:`，`4.541025` 再读一次。锁定态是现读现判，没有缓存，所以一次会话出现 14 次判定。【实测】`jinghu-token-hmac-analysis.md:190`
4. 参数 `159` 跨构建不是常量：2025-11-05 构建打 `154`，2026-09-16 之后的构建打 `159`，同一启动内恒定。全语料里 `IsTee:TRUE` 出现 0 次。【实测】`jinghu-token-hmac-analysis.md:158`

判「锁」用到的信号只有两个：`Verify Token` 命中与否，以及 AVB 的结果。锁定态下 `Not Found` 不影响 `avb verify result: OK!`，也就是说 token 缺席本身是一个合法输入，不是错误。

```mermaid
flowchart TD
    boot["每次启动与每条 fastboot 命令前"] --> read["RpmbGetHmac(159) 读 RPMB"]
    read --> mac["CryptoReeRpmbHmac 记录层 MAC 校验 IsTee 恒 FALSE"]
    mac --> q{"Verify Token 命中"}
    q -->|"Not Found 68 次全此路"| miss["token 缺席"]
    q -->|"命中 0 次"| hit["无样本"]
    miss --> avb["AVB 结果独立生效 锁定态仍 OK"]
    avb --> state["verified boot state green 推断"]
    state --> cmd{"下一条命令"}
    cmd -->|"flash erase oem"| blk["fb lock true 拒绝"]
    cmd -->|"oem unlock"| flow["Start unlock flow"]
    blk --> redo["重读 RPMB 无缓存"]
    flow --> redo
    redo --> read
```

图注：补充 §1 的四条读数与 §3 的 unlock 窗口，只画日志能证实的节点；token 命中分支零样本，保持未观测状态。

## 2. 分层结构

| 层 | 载体 | 内容 | 可写性 |
| --- | --- | --- | --- |
| 信任根 | efuse（`OEM_SECBOOT_ENABLE`、`SECDEBUG_ENABLE`） | 是否只跑签名固件、是否允许安全调试 | 一次可写，烧断不可逆 |
| 持久安全态 | UFS RPMB（块号 2、34、48500 以上、48633） | AVB rollback index（槽 9/10/13）、记录 MAC、HROT 密钥材料 | 需 RPMB key，key 与 efuse 绑定 |
| 启动决策 | UEFI 内部逻辑 | 读 RPMB → 找 token → 映射 verified boot state → 写 bootconfig | 逻辑在 `uefi_b` 密文里 |
| 槽位状态 | `misc` `0x800`/`0x1000`、`gsort` `0x600000` | bootctrl、重试计数、UFS 快照、RIC | 可写，但不决定锁 |
| 镜像完整性 | `vbmeta_*`、`auth_cert`、`rom_ext` | 签名与公钥链 | `rom_ext`/`auth_cert` 运行态读不到 |

【实测】`jinghu-lockstate-analysis.md:535`

锁状态是三件事的合成：没有解锁 token、镜像校验通过、efuse 允许安全启动。【推断】依据是 `SetVerifiedBootStateByVerifyResult` 一处生成 `green`/`orange`，且 token 缺席时校验照常通过。

## 3. token 检查序列

一次解锁尝试的完整日志窗口（`/proc/fastbootlog`，Boot_Index 304 同构）：【实测】`jinghu-uefi-ceremony-fuzz.md:118`

```text
[4.664938] RpmbGetHmac(159), CryptoReeRpmbHmac IsTee:FALSE  Done
[4.664951] Verify Token : Not Found
[4.664962] Start unlock flow...
[4.665013] MiToken head not null
[4.665295] MiToken: rsa_pkcs_verify Failed!, ret = 5
[4.665313] MiToken: Verify Failed!, ret = 2
[4.665321] Error Verify Token: Invalid Parameter
[4.665332] Set unlock mode failed
[4.665363] [XR_DFX][REBOOT_REASON][SetRebootReasonValue:320][0x3]
[4.665372] rebooting
```

`ret` 的取值把流程切成三段，这是全部黑盒实验的判据基础：

| ret | 含义 | 典型耗时 |
| --- | --- | --- |
| 2 | 形状闸门拒绝，没进 RSA | 11 到 19 µs |
| 5 | 过了闸门，RSA 公钥运算跑了，失败 | 282 到 315 µs |
| 其他 | 走到新分支 | 未出现 |

写动词在锁定态被闸：`fastboot flash` 的 Sending 阶段 OKAY，Writing 阶段返回 `fb lock: true, forbid flash`；`erase` 返回 `forbid erase`；`oem <任意词>` 除 `device-info` 外一律 `operation not permitted`。数据阶段开着，所以 256 字节以内的载荷能送进设备缓冲。【实测】`jinghu-mitoken-oracle.md:118`

## 4. RPMB 两个区的实际内容

`native/rpmbdump.c` 走只读 `RPMB_IOC_RBLOCKS_CMD` 拉全量：region0 25165824 字节（49152 帧 × 512），region1 8388608 字节（16384 帧）。【实测】`rpmb-bmpr-analysis.md:3`

region0 是 MiTEE 的对象库，不是锁存储：

- 37 个 TEE/KeyMint/fido/soter/mi 凭据对象，按块地址索引，值全部加密。键名包括 `mitee_ta_version.dat`、`cardapp`、`rkp`、`soter_*`、`fido*`、`mi_*`、`misecmedia_*`、`AttestKeyCert.ec/.rsa`、`AttestationIds`、`keymint_ephemeral_secret`，外加 7 个 4 字节 ID 对象。
- 没有 `lock`/`unlock`/`token`/`devinfo`/`state` 任何一个键名。
- 索引记录里的 u16 是对象在数据区的块地址，用它把 37 个对象铺满 145 块（141 块数据加 4 块空洞，无缝）。
- 数据区 37120 字节整体卡方 269.6（df=255，p=0.05 临界 293.2），每 256 字节块经验熵均值 7.179，与同尺寸均匀随机样本的 7.177 一致；207 次解压尝试全部失败，无已知容器魔数。

region1 只有两块非零：块 16 与 17，各 12 个非零字节。【实测】`rpmb-bmpr-analysis.md:264`

```text
块 16: 0x48 = 1788220800 (2026-09-01T00:00:00Z)
       0x50 = 1788220800
       0x68 = 1788220800
块 17: 0x48 = 1790812800 (2026-10-01T00:00:00Z)
       0x50 = 1788220800
       0x68 = 1788220800
```

`1788220800` 与 `vbmeta` 的 `rollback_index` 逐位相同（三个分区同值，落点 9/10/13）。块 17 的 `0x48` 比本机任何一份 vbmeta 都新一个月，说明这台机器写过更晚的 epoch 又回退过，或者块 16 是活动副本、块 17 是待用副本。【未解决】

运行日志与这份解析逐条吻合，这是解析正确性的硬证据：`Read 33 blocks at index 48567` 对应 `AttestKeyCert.ec`（8228 字节 = 33 块），`Read 3 blocks at index 48500` 对应 `AttestationIds`（636 字节 = 3 块），8 组地址全部命中对象起点，无一例外。另外 `tee_rpmb_write_blk` 在十次启动的 `dfx` 日志里出现 0 次，TEE 只读不写。【实测】`rpmb-bmpr-analysis.md:355`

由此得到 region 分工：region1 归 bootloader 独占（AVB rollback，UEFI 在 2.875 s 写入），region0 归 TEE 独占（对象库）。token 最可能落在 region1，或者根本不在 RPMB 里，见第 6 节。

## 5. RPMB key 派生模型：三把 key，各在各的位置

| key | 用途 | 位置 | Android 运行时 REE 可读 |
| --- | --- | --- | --- |
| RPMB key（32 B） | 器件对每个读写帧验 MAC | UFS 器件内部；主机侧副本只在启动期存在于 REE | 否 |
| 记录 MAC key（若存在） | 记录级对称 MAC | UEFI 窗内，随退出抹掉 | 否 |
| 小米 RSA 公钥/私钥 | token 签名与验签 | 公钥在 UEFI 镜像；私钥在服务端 | 公钥无所谓，私钥不在设备上 |

【实测】`jinghu-token-hmac-analysis.md:326`

内核侧完全不持 key：`include/soc/xring/rpmb.h:55-56` 的注释写明「transaction 成功后仍由 user space 校验 MAC」；`ufs-xring-rpmb.c:383-388` 显式拒绝 Advanced RPMB（MAC 由主机算的模式），`:392` 上报 `auth_method = RPMB_HMAC_ALGO_SHA_256`，认证在器件侧完成。驱动只搬帧。【实测】

`RpmbGetHmac`/`CryptoReeRpmbHmac` 是玄戒自加的记录层：四个函数名在 GitHub code search 全部零命中，EDK2 主线无 RPMB 协议实现，公开 XBL 的 `RPMBReadData` 全程不做 HMAC、连 nonce 都不生成。所以「MAC 校验加在记录层」这一层是小米自己的代码，不在任何公开原型里。【实测】`jinghu-token-hmac-analysis.md:50`

`IsTee:FALSE` 三种读法都留着，对攻击面的影响同向：key 在内存、在引擎、在 TEE 三种情况下，REE root 在 Android 运行时都碰不到。把 `IsTee` 逼成 TRUE 不是收益，那时材料留在安全世界，只会更看不见。【推断】`jinghu-token-hmac-analysis.md:208`

## 6. 「key 在哪」：五个假设，逐个否决

### 6.1 DRAM

11,525.7 MiB 系统内存加 108 MiB UEFI 保留窗，对 11 种 MAC 拼法逐窗口验证，零命中；保留区 72.0 MiB 同样零命中。【实测】`jinghu-token-hmac-analysis.md:349`、`errata.md:50`

覆盖的边界要写清楚：剩 358.7 MiB 属于 no-map 或无页表空洞，物理不可读；只覆盖已尝试的 11 种拼接，字段顺序的黑盒判定做不到；时间点是 Android 起来之后。启动窗内（2.86 s 前后）的材料不在扫描范围。【未解决】

### 6.2 明文 flash

24 个明文分区、1.11 GiB 数据，以 4 字节步长取 16/24/32 字节窗口得 2,142 万个候选，对从 768 个合法帧里挑出的 4 个真 KAT 打了 2.71 亿次 HMAC/HASH 求值，命中 0。四种派生形态（`H(k)`、`k^0xFF`、`H(k‖m)`、AES 单块解包）同样 0。ddr_data 的高熵窗口 304,435 个，命中 0；其它 23 个明文分区 19.6M 个窗口，命中 0。【实测】`jinghu-ddrdata-key-test.md:12`

KAT 的构造可核：`rpmb0.bin` 是 49152 帧、768 组、每组末帧（下标 ≡ 63 mod 64）带非零 MAC，768 个 MAC 彼此不同、`result` 全 `0x0000`、`write_counter` 全 0、nonce 单一 `a0..af`、地址从 `0x0000` 步进到 `0xbfc0`。地址与 MAC 绑定，所以帧集能当已知答案测试。【实测】

### 6.3 LP SRAM

`0x0` 到 `0x200000`，xloader 运行窗口，AP 三种 cache 属性全部映射成功但读取全部 `-14`，VDSP 读两次直接死亡。它不在容器 key 扫描的覆盖里，所以「零命中」不能把它算进去，它是全机唯一还没被排除的 xloader 运行区。【实测，勘误第 9 条】`jinghu-container-key-scan.md:203`

容器解密 key 的全内存扫描同样零命中：11,429.7 MiB DRAM 加 72.0 MiB 保留区，26 个容器样本、每样本 10 或 5 个解密假设、32 与 16 字节两种 key 长度。【实测】`jinghu-container-key-scan.md:5`

### 6.4 服务面

| 服务 | 判定 | 依据 |
| --- | --- | --- |
| TEE 内的 RPMB key 到 REE | 无 | 5 个 TA 客户端/服务端库、keymint 28 条命令、内核 CA、supplicant 全扫，无一条返回 key；`0x2114` 恒 `0xffff0008`，名字指向 Widevine |
| RPMB MAC oracle | 无 | CardApp 是本机唯一碰 RPMB 的 TA，65535 个 id 全扫只有 22 个分发，没有「任意数据进、MAC 出」的形状 |
| CardApp `0x8001` 写 token | 落点算术死 | 对象名固定 `rkp`、region0 限定，`rkp` 落 48460 到 48476，够不到窗口 |
| CardApp `0x0300` 越界 | DoS 级 | L 与 len 都来自攻击者自己的 memref，无独立写原语，射程数学不可达 |
| XRSE 侧 efuse 全量读 | 无 | BL31 只放 12 个字段，TA 的 `0x20` 只多给 16 字节 SOCID |
| hrot `get_rk` / `get_cpuid` | 无 | 调用者只在 TEE 内，REE 侧 43 个客户端二进制 `hrot` 零命中 |

【实测】`jinghu-rpmb-key-oracle-hunt.md:10`、`errata.md:13`、`errata.md:60`、`jinghu-xrse-deepdive.md:314`

`get_rk` 还有一条独立的约束：日志写明 `rk is already initialized`，按 type 缓存，重复调用返回同一份，不产生新派生。所以即便拿到调用能力，也没有「换输入拿新密钥」的接口。【实测】`jinghu-xrse-deepdive.md:271`

### 6.5 整体

DRAM 扫描、明文 flash 扫描、保留区扫描三组零命中合起来，能下的结论是：key 不以原始形态存在于任何 AP 可读存储。「找 key」这个方向整体否决。【已否决，勘误第 14 条】`errata.md:50`

推论：key 可能永不以软件形态存在，只在硬件引擎槽位或 hrot 内部。这与「11.4 GiB 扫描零命中」和「器件侧强制认证」两条观测同向。

## 7. 锁状态与分区的关系：全部扫过，没有一处带锁语义

| 分区/结构 | 结论 |
| --- | --- |
| `nvmem` 8 区 192 条目 | 差异只有库仑计校准、一个单字节计数器 `0x1b`→`0x01`、以及 item 43 的 20 字节高熵 blob |
| `nvdata` 96 文件、`persist` 11 文件、`nvcfg`、`protect_f`、`protect_s` | 文件名全表无 lock/unlock/secboot/oem |
| `misc` | 只有 bootctrl 与 BCB |
| `frp` | 36 字节不透明 blob，不是锁 |
| `gsort` | `mi_ric` 与 UFS 快照，未验证是否被校验 |
| `rom_ext_a/b`、`auth_cert_a/b` | 各 128 KiB、32 KiB，dump 里全零；同 LUN 的 `xloader`（LBA 3）与 `xrse`（LBA 4）却读得出内容 |

【实测】`jinghu-lockstate-analysis.md:20`、`:45`、`:111`

`rom_ext` 全零这条要单独记：它推翻的是「逆向 rom_ext 找锁判定」这条路，原因是读不到，不是加密。上游 128 KiB 分区的实际内容还在 flash 上，只是 dump 路径拿不到。【未解决】

## 8. 未解决

| 项 | 状态 | 怎么证 |
| --- | --- | --- |
| token 的真实位置 | 【未解决】 | 解锁一次后 dump region1 与 region0 全量，做 49152 块逐字节 diff；删除不擦数据，密文会留在空洞里 |
| `RpmbGetHmac(159)` 的 159 | 【未解决】 | 三个活着的读法：region1 块号、记录号按表换算、TEE 侧对象句柄。需要一台解锁成功的同型机，或在 `uefi_b` 密文里定位字符串 |
| `Verify Token` 的确切语义 | 【推断】 | 需要 `SetVerifiedBootStateByVerifyResult` 解密后的代码 |
| region1 块 16 与 17 哪个是活动副本 | 【未解决】 | 装一次更高 OTA 再回退，dump 后看哪块变 |
| `rom_ext` 为什么全零 | 【未解决】 | EDL/BootROM 模式读 LU0 LBA 12 到 43 |
| `nvmem` item 43 的 20 字节 | 【未解决】 | 解锁前后各 dump 一次，看这 20 字节变不变 |
| RPMB 写路径「设备是否接受合法形状的零 MAC 帧」 | 【未证】 | `/dev/rpmb0` 的 `RPMB_IOC_WBLOCKS_CMD` 传输层是通的，唯一闸门是器件侧 MAC；测写要先快照，keymint/启动链对象永不测写 |
