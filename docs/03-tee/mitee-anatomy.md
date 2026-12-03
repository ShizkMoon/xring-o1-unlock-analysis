# MiTEE 核心架构

术语：MiTEE 是小米在玄戒 O1（jinghu，小米平板 7 Ultra）安全世界运行的 TEE 实现；TA（Trusted Application）是安全世界里的用户态程序；CA（Client Application）是普通世界的调用方；S-EL0 指安全态 EL0；FF-A 指 Arm Firmware Framework for Armv8-A；hrot 是提供根密钥派生的安全服务；RPMB 是 UFS 器件的重放保护存储区；BMPR 是 MiTEE 自己的 TEE FS 容器魔数。

对象：`0586D49041A00540`，Android 17 / OS4.0.5.0.XOXCNXM，内核 `6.18.21-android17-5-g284297031c53`。本章的每条结论标注证据级别，日志行可直接 grep，镜像偏移可复现。

## 0. 一句话

MiTEE 的入口层沿用 OP-TEE 的 GP 调用形态，装载、IPC、存储、鉴权四层是自研代码；TA 是固定基址、无 ASLR 的安全态用户态进程，跑在每 TA 一套页表的 S-EL0 沙箱里。

`tee_entry_std` 的 cmd 0/1/2 与 6 参数上限、`tee_ta_open_session` / `tee_ta_invoke_command` 的形态与上游一致。容器格式（v1/v2/v3 三套）、世界切换（FF-A yielding call 加 12 KB 环）、文件句柄（`tee_file_handle_valid(pid, fh)`）、CA 鉴权（`ta_auth_*` 白名单）在上游找不到对应物。上游 CVE 表能覆盖入口与 utee 校验，覆盖不到装载和 RPC 两层（`xiaomi-root/pandora/docs/docs/jinghu-mitee-core-anatomy.md:13`）。

## 1. 镜像、启动与组件

### 1.1 tee 分区

`tee_a` / `tee_b` 各 16,777,216 B，外层是 `sec` 容器，魔数 `f0debc9a78563412`。头部字段按 256 B 边界读出：

| 偏移 | 值（tee_a.img） | 含义 |
| --- | --- | --- |
| 0x00 | `f0debc9a78563412` | 容器魔数 |
| 0x08 | 1 | 容器版本 |
| 0x0C | 0x5BCB00 = 6,015,744 | total_len |
| 0x4C | 0x0A | image_id（tee 为 10） |
| 0x54 | 0x5BB980 = 6,011,264 | payload_len |
| 0x19C | 32 B | payload SHA-256 |

【实测】载荷熵 8.0，全镜像 0 个 `\x7fELF`，0 个 `OP-TEE` 字样（`xiaomi-root/pandora/docs/docs/jinghu-mitee-core-anatomy.md:40-57`）。core 本体离线不可读，core 内部结论只能从日志行号与运行时行为反推。

启动链可观测段：bootrom → xloader（`xloader built at Sep 16 2026 07:40:45`）→ DDR quickboot → UEFI（`EDK2-XRING 1.0`）→ kernel → `svchost init success`，开机 10.186 s。tee 镜像的加载点没有日志，core 侧至少认识三种容器版本，由 `ta-processer` 的 v1/v2/v3 三条路径反推（同文件 `:58`）。

### 1.2 组件模型

core 由按名字发布的 FIDL 服务组成，不走 OP-TEE 的 PTA 机制。全仓 3,021 个日志文件统计出的 tag 与职责：

| tag | 日志行数 | 职责 | 关键函数 |
| --- | ---: | --- | --- |
| `ta-mgr` | 250,086 | GP 入口、TA 会话、装载调度、RPC 循环 | `tee_entry_std`、`tee_ta_*`、`HandleRpc`、`decrypt_ta_image` |
| `svc` | 122,209 | 存储服务 `svchost`：文件句柄、REE FS、RPMB FS、FAT | `fidl_Open`、`tee_file_handle_valid`、`tee_rpmb_read_blk`、`rpmb_fs_open` |
| `ta-processer` | 22,414 | 镜像验签与解密 | `shdr_verify_signature`、`check_digest`、`process_ta`、`ta_decrypt` |
| `utee` | 15,147 | TA 侧 syscall 与 CA 鉴权 | `tee_ext_mmap`、`tee_xrse_set_nvcounter`、`ta_auth_get_ca_path`、`TEE_EXT_AddCallerCAUser` |
| `hrot-svc` | 12,538 | 根密钥服务 | `get_rk`、`get_rk_internal`、`fidl_invoke_command` |
| `hrot_client` | 10,745 | 根密钥客户端库 | `hrot_derive_rk_kek`、`hrot_get_cpuid` |
| `SECMEM` | 7,552 | 安全内存映射 | `fidl_Tee_secmem_smmu_mmap`、`clearNode`、`createVmoByFFAHandle` |
| `secmem-pta` | 1,902 | SECMEM 的 PTA 入口 | `TA_InvokeCommandEntryPoint:306-311` |
| `se-svc` | 694 | 安全元件通道 | `fidl_Ta_die:57` |
| `tui-svc` | 18 | 可信 UI | `provider_publish`、`tui_thread` |
| `devmgr` | 3 | 度量初始化 | `xrse_measure_init_once:190` |
| `tee-info` | 6 | 自检 | `parse_kernel_memory:22` |

服务发现走 `provider_publish` 加 `get_svc_handle_from_name`，调用走 `fidl_Open` / `fidl_invoke_command` / `fidl_Close`，销毁走 `fidl_Ta_die`（`xiaomi-root/pandora/docs/docs/jinghu-mitee-core-anatomy.md:59-79`）。

### 1.3 世界切换

normal world 到 secure world 的通道有三层，都在驱动源码里有定义。

第一层是 FF-A direct message。驱动通过 `msg_ops->sync_send_receive()` 发消息：

```text
w3 = OPTEE_FFA_SMC_NOTIFY        // OPTEE_FFA_BLOCKING_CALL(13)
w4 = token[31:0] | module_id[39:32] | type[47:40] | data_size[63:48]
w5,w6,w7 = payload
```

消息类型 `CONNECT 0x01 / SIGNAL 0x02 / DATAFRAG 0x03 / DATA 0x04`。`CONNECT` 用返回的 `data0` 当后续 token，等于一次握手鉴权（`xiaomi-root/pandora/docs/docs/jinghu-mitee-core-anatomy.md:82-90`，源码 `mitee_smc_notify.h:21-24`）。

第二层是 12 KB 共享环：

| 偏移 | 大小 | 内容 |
| --- | --- | --- |
| 0x0000 | 0x800 | tx（tee→ree），`struct shm_mem_desc {head, tail, size}` |
| 0x0800 | 0x800 | rx（ree→tee），同结构 |
| 0x1000 | 0x1000 | tx ring，16 项 |
| 0x2000 | 0x1000 | rx ring，16 项 |

每项 256 B，`struct shm_mem_msg` 前 8 个 u32 与 `struct optee_msg_arg` 完全重合（`cmd, func, session, cancel_id, pad, ret, ret_origin, num_params`），后跟 `params[6]`，尾部是 `timestamp` 与 `crc`。`msg_type` 四个值：REE 请求 0x1、调用完成 0x80000001、RPC 请求 0x80000002、RPC 返回 0x2。`cmd` 分两段：0x8001..0x8006 是 register/unregister/open/invoke/close/cancel，0xFFFF0001..0xFFFF0009 是 LOAD_TA / RPMB / FS / GET_TIME / SUSPEND / SHM_ALLOC / SHM_FREE / INTERRUPT / SE。

环上三道校验：magic `0x4D49`、version 1、crc32。第三道在本构建被编译掉，`mitee_task.h:60` 写的是 `#define MITEE_MSG_CRC (0)`，`mitee_task.c:224-250` 的 `#if` 分支不生成代码。rx ring 收进来的 256 B 除 magic 与 version 外全部自由（`xiaomi-root/pandora/docs/docs/jinghu-mitee-core-anatomy.md:91-108`）。

第三层是 FF-A yielding call。`OPTEE_FFA_YIELDING_CALL_WITH_ARG` 传共享内存句柄（w4/w5）与 `struct optee_msg_arg` 偏移（w6），secure world 让出 CPU 后，REE 栈在原共享内存里写应答，`OPTEE_FFA_YIELDING_CALL_RESUME`（w7 带 resume info）恢复执行。头文件列出的失败码只覆盖句柄、偏移、resume info 三项，校验不到结构体内容（同文件 `:109-110`）。

### 1.4 core 内部配额

`tee_entry_std:776` 每次会话结束打 `free memory N`，223 个样本落在 93,986,816..94,834,688，基线 0x5A71000，加载 TA 时掉到 0x59A2000，差值 847,872 B。一个 TA 会话占 core 侧约 0.83 MB 管理内存（`xiaomi-root/pandora/docs/docs/jinghu-mitee-core-anatomy.md:113-116`）。

文件句柄是 core 堆上的裸指针，`fidl_Open` 返回 `fh 1cf1200`、`fidl_Create` 返回 `fh 1ca2e80` 与 `fh 1d68f00`，落点 0x1Cxxxxx 到 0x1D6xxxx。

SECMEM 映射粒度 2 MiB：

```text
[SECMEM:INFO][clearNode:341]clearNode zx_vmar_unmap user va success 0 sfd: 0xc394e5d size: 2097152, mmuRefCount: 1
```

`sfd` 是 32 位句柄，`size` 按页取整，`mmuRefCount` 说明同一段可被多方引用，卸载按引用计数（同文件 `:117-121`）。

## 2. TA 装载链

### 2.1 一次 open_session 的完整数据流

```mermaid
sequenceDiagram
    participant ca as CA
    participant kern as 内核 mitee 驱动
    participant mgr as TEE ta-mgr
    participant supp as tee-supplicant
    participant proc as ta-processer
    participant hrot as hrot-svc
    participant ta as TA
    ca->>kern: TEEC_OpenSession，ioctl TEE_IOC_OPEN_SESSION
    kern->>kern: tee_ioctl_open_session:560，auth_ca_name:527 前缀白名单
    kern->>kern: params_from_user 转 memref，metadata_to_msg_param 把 num_params 加 2
    kern->>mgr: tee_entry_std:782 cmd 0，num_params = 6，前两个参数带 uuid 串、login 与 CA 路径
    mgr->>supp: RPC cmd 0，get_ree_fs_binary:245 调 alloc_binary_buffer:185
    supp-->>mgr: /odm/mitee/ta/uuid.ta 或 /vendor/mitee/ta/uuid.ta，size = 文件长度 + 8
    mgr->>proc: process_ta_image:822 或 v3_process_ta_image:769
    proc->>proc: v2_shdr_alloc_and_copy:66 头解析，get_keyblob:83 或 :86 选 keyblob，分 XR 与 XR legacy 两型
    proc->>hrot: hrot_derive_rk_kek:543
    hrot-->>proc: get_rk_internal:98 派生 32 B KEK
    proc->>proc: hpke_base_open:110 解密 payload
    proc->>ta: TA_CreateEntryPoint
    ta->>ta: ta_auth_get_ca_path:2219，ta_auth_check_ca_path:2269
```

图注：替代本节原有的装载数据流 ASCII 块，函数名与行号照原文。

【实测】CA 侧从头到尾没有碰过镜像。capstone 扫 `libmt_mitee.so`、`libteecli.so`、`mtd_mitee` 的全部 `.text`，立即数 508224 / 508216 / 0x7C040 / 0x75a50 命中数均为 0。508224 = 8 + 508216 由 TEE 里的 `alloc_binary_buffer` 打印，多出的 8 字节随 RPC 应答给出（`xiaomi-root/pandora/docs/docs/jinghu-tee-parser-channel.md:28-64`）。

supplicant 在 init 的 mount namespace（`mnt:[4026531832]`），不在 shell 的 `mnt:[4026533888]`。它在 `0xdb68` 用格式串 `%s/%08x-%04x-%04x-%02x%02x%s%02x%02x%02x%02x%02x%02x.ta` 组路径，依次试 `/odm/mitee/ta` 与 `/vendor/mitee/ta`。`SIGSTOP` 冻住 supplicant 后，同一次 open 从 68 ms 变成 1672 ms（同文件 `:89-94`）。

### 2.2 容器格式

v3.2 与 v2.2 并存，24 个出厂容器里 17 个 `0x203`、7 个 `0x202`。头部 24 B：

| 偏移 | 长度 | 内容 | 证据 |
| --- | --- | --- | --- |
| 0x00 | 4 | `fd 89 ee 6d` | 24 个样本一致 |
| 0x04 | 5 | ASCII `mitee` | 与魔数连写成 9 B 签名 |
| 0x08 | 4 | u32 LE 版本 `0x00000203` 或 `0x00000202` | 与日志 `Process V3 TA image` 对应 |
| 0x0C | 4 | u32 LE 载荷长度 L | mtdservice `0x7bf20`，keybox `0x18abb0` |
| 0x10 | 8 | `30 49 41 70 20 00 80 01` | 24 个容器全同，含义未定 |

设备侧文件长 = `0x18 + L + 0x200`。mtdservice 508216 = `0x18+0x7bf20+0x200`，keybox 1617352 = `0x18+0x18abb0+0x200`。尾部 512 B 熵接近 8，无可打印串，不含对 `ct`、`hdr+ct`、整文件的 SHA-1/256/384/512 与 MD5 摘要。512 B 正好是 RSA-4096 签名长度，但用上游默认公钥验签 168 组零命中（`xiaomi-root/pandora/docs/docs/jinghu-ta-signing-analysis.md:25-91`）。

载荷熵 7.99964（mtdservice）/ 7.99989（keybox），卡方 253.1 / 239.0（255 自由度），16 B 分块全唯一（31730 块 / 101051 块，重复 0），zlib / raw deflate / gzip / lzma / bz2 五种解码全失败。v3 载荷是机型级确定性加密：出厂 `super.img` 与设备 `/odm` 的密文逐字节相同（mtdservice `0x18..0x7bf38` 全同，keybox `0x18..0x18a000` 全同），密钥与 IV 都不随机器变化（同文件 `:19-23`、`:59-91`）。

### 2.3 验签与密钥

| 事实 | 内容 | 证据 |
| --- | --- | --- |
| 签名密钥位置 | 硬编码在 TEE 内，日志 `get_ta_signing_key:147 Using hardcoded TA signing key` | dfx 行 1057 |
| REE 侧能力 | `tee-supplicant` 85 个动态符号里 crypto 相关 0 个 | `.dynsym` |
| 上游默认密钥 | RSA-4096 私钥公开在 `keys/default.pem`，模数首字节 `00:e9:ee:82:63:9f:0b:cd` | `mk/config.mk:254` |
| 默认密钥是否签本机 TA | 否，168 组切分 × 哈希 × 填充全部零命中 | `verify_default.py` |
| keyblob KEK | 由 hrot RK 派生，32 B，日志 `hrot_derive_rk_kek:543 returned buff size 32` | dfx 行 1062-1064 |
| REE 加载器 | 死代码，1149 条分支无一指向 `0xdb00`，`movk #0xffff,lsl#16` 计数 0 | capstone 全 `.text` |

装载路径按版本分三段：

| 版本 | 函数 | 关键动作 | 失败码 |
| --- | --- | --- | --- |
| v1 | `v1_process_ta_image:436-450` | `shdr_verify_signature:283` 加 `check_digest:383-425` | `ffff3072` 验签失败，被折成 `ffff000f` |
| v2 | `v2_process_ta_image:585` | keyblob `XR legacy type`，HPKE 解密 | `ffff0000` BAD_DECRYPT |
| v3 | `v3_process_ta_image:769-804` | keyblob `XR type`，`decrypt_ta_image:231`，HPKE | `ffff300f` 结构错 |

【实测】解析器 fuzz 的 127 个变异样本给出 16 个阶段出口（S1..S16），只有原样容器能走到 S16 的 `TA_CreateEntryPoint`。任何改动都会在明文头 32 字节、uuid 与 `0x1c8` 的摘要、keyblob 与密文的 HPKE 这三层里被拦。跨 TA 容器会被完整解密后才被 uuid 拒绝，身份检查退化成解密后的 16 字节比较（`xiaomi-root/pandora/docs/docs/jinghu-parser-fuzz-round1.md:214-249`、`:465-477`）。

### 2.4 装载规模

dfx 日志里 `Process V3 TA image`、`Using hardcoded TA signing key`、`OEM type` 各出现 27 次，`alloc_binary_buffer:193 buf size = 508224` 出现 27 次且尺寸恒定。装载器累计 3014 次有效装载、零崩溃；外层长度是精确等式 `filesize == L + 0x218`，L 同时进 AAD（`xiaomi-root/pandora/docs/docs/jinghu-tee-endgame-analysis.md:63-75`，`xiaomi-root/pandora/docs/docs/jinghu-ta-signing-analysis.md:25-53`）。

## 3. CA 身份双层门

### 3.1 内核层

`auth_ca_name()`（`tee/tee_core.c:527-557`）用 `d_path(&current->active_mm->exe_file->f_path)` 取调用者 exe 路径，前缀必须是 `/vendor/bin`、`/odm/bin`、`/apex/com.google.android.widevine/bin/hw` 之一，否则 ioctl 直接 `-EINVAL`。直接用 `/data/local/tmp/...` 跑得到 `OPEN rc=-1 errno=22`。

`invoke` 侧没有这个检查。快照里 `tee_ioctl_invoke` 不调用 `auth_ca_name`，实测一致：一旦拿到 fd 和合法 sid，路径门不再参与（`xiaomi-root/pandora/docs/docs/jinghu-tee-core-surface.md:24-32`、`:262-265`）。

### 3.2 TA 层

TA 自己的 `TA_CreateEntryPoint` 调 `TEE_EXT_AddCallerCAUser` 登记三元组 `(路径, 长度, 槽位)`。`entry_open_session:268` 调 `ta_auth_get_ca_path:2219` 取 `params[1]` 的字符串，再 `ta_auth_check_ca_path:2269` 比对。比对是 `(字符串, 长度)` 精确匹配，不含哈希。CardApp 的 5 条登记原文：

```text
ta auth add caller /odm/bin/cardapp_client 23 0
ta auth add caller /odm/bin/mtd_mitee 18 1
ta auth add caller /odm/bin/mrmd_mitee 19 2
ta auth add caller /odm/bin/micrtkd 16 3
ta auth add caller /odm/bin/misecmedia 19 4
```

【实测】把自制静态二进制 bind 到 `/vendor/bin/vendor.xring.vpu.service` 再执行，TEE 看到的就是这个字符串，门就开了。同一工具换 `/vendor/bin/android.hardware.media.c2@1.2-service-x` 被拒，日志显示我们的路径长度 51，表项存的是 54，差 3 个字符。这是字符串不等，不是哈希不匹配（`xiaomi-root/pandora/docs/docs/jinghu-tee-parser-channel.md:95-128`）。

### 3.3 两层的实际强度

| 层 | 判据 | 绕过方式 | 强度 |
| --- | --- | --- | --- |
| 内核 | exe 路径前缀 | 目录 bind mount 加同名文件 | 弱，只看字符串 |
| TA | 调用者表里的 `(路径, 长度)` | 用表内的名字执行 | 弱，按 TA 换名字即可 |

【已否决】早期记录说这道门是"路径加 SHA256 双绑定"，外来二进制换路径仍报 `0xffff0008`。2026-12-01 复核推翻了它：目录 bind mount 一个自编译静态二进制即可通过，日志里没有任何哈希字段（`xiaomi-root/pandora/docs/docs/jinghu-ta-cmd-fuzz.md:14-20`）。`xiaomi-root/pandora/docs/docs/jinghu-rpmb-write-paths.md:171-186` 的流程图仍写着 "path + hash 校验"，以本节实测为准。

TA 侧身份检查分三类：

| 类 | 判据 | 代表 TA |
| --- | --- | --- |
| A | 完全没有路径检查，任意 `/odm/bin` 名字可开 | Misa、MKEYBAG、MiDevAuth、biometric、Micrtk、Miriskm |
| B | 有硬编码表，日志不打印登记行 | xrisp、gatekeeper、xrsecface、HDCP、model_protection、widevine、MFIDO、GfCa、Misecmedia、MIKEYMINT |
| C | 用 `TEE_EXT_AddCallerCAUser` 登记，日志可见完整表 | CardApp、Soter、VSIM、Mlipay、Secauth、aon |

A 类的判定用了两次对照：同一个二进制分别以 `/odm/bin/mtd_mitee` 和 `/vendor/bin/mtd_mitee` 执行都能开，日志里没有任何 `ta auth add caller` 行（`xiaomi-root/pandora/docs/docs/jinghu-ta-command-surface.md:94-142`）。

## 4. /dev/tee0 ioctl 面

### 4.1 设备与能力

| 项 | 观测值 |
| --- | --- |
| `/dev/tee0` | `crw-rw---- system system`，SELinux `u:object_r:mitee_client_device:s0` |
| `/dev/teepriv0` | 存在，root 打开 `EPERM`（SELinux） |
| 驱动 | mitee 编进内核，151552 B，supplicant `mtd_mitee` 常驻 |
| impl | `impl_id=1`（OPTEE），`impl_caps=0x1`，`gen_caps=0x5`（GP + `TEE_GEN_CAP_REG_MEM`） |

（`xiaomi-root/pandora/docs/docs/jinghu-tee-core-surface.md:13-22`）

### 4.2 参数语法

`struct tee_ioctl_open_session_arg` 56 B，后跟 32 B/个的 `struct tee_ioctl_param`：

| 偏移 | 字段 | 说明 |
| --- | --- | --- |
| 0x00 | uuid[16] | 按镜像文件名的显示字节序原样传 |
| 0x10 | clnt_uuid[16] | 全 0 即可 |
| 0x20 | clnt_login u32 | 0 PUBLIC、1 USER、2 GROUP；≥0x80000000 被驱动拒 |
| 0x24 | cancel_id u32 | 0 |
| 0x28 | session u32 | 出参 |
| 0x2c | ret u32 | 出参 |
| 0x30 | ret_origin u32 | 3 = TEE，4 = TA |
| 0x34 | num_params u32 | `libteecli` 恒填 4 |

`struct tee_ioctl_param { u64 attr; u64 a; u64 b; u64 c; }`，attr 低 32 位是类型：0 NONE、1 VALUE_INPUT、2 VALUE_OUTPUT、3 VALUE_INOUT、5 MEMREF_INPUT、6 MEMREF_OUTPUT、7 MEMREF_INOUT、8 MEMREF_INOUT 的 IO 变体。memref 的 `a` 是 shm 内偏移，`b` 是长度，`c` 是 `TEE_IOC_SHM_ALLOC` 返回的 id，`c == 0xFFFFFFFF` 表示空 memref。驱动校验 `sizeof(arg) + 32*num_params == buf.buf_len`，多一个字节都返回 EINVAL（`xiaomi-root/pandora/docs/docs/jinghu-tee-parser-channel.md:66-88`）。

*uuid 字节序*：传 `86f623f6a2994dfdb560ffd3e5a62c29` 得到 `OPEN ret=0`；传 `f623f68699a2fd4db560ffd3e5a62c29` 得到 `0xffff0008`。TEE 回显 `uuid: 86f623f6-a299-4dfd-b560-ffd3e5a62c29`，即收到的字节就是显示顺序（`xiaomi-root/pandora/docs/docs/jinghu-ta-command-surface.md:28-40`）。

### 4.3 校验矩阵（摘要）

| 输入类 | 取值 | 结果 |
| --- | --- | --- |
| `num_params` | 0..4 | `rc=0 ret=0xffff0008 o=3`（不存在的 uuid） |
| `num_params` | 5、6 | 内核线程永久自旋，无返回 |
| `num_params` 伪造 | 31、`0xffffffff` | `EINVAL`（长度不匹配先于解析） |
| `buf_len` | 精确值 ±1、0、1024、1025、超大 | `EINVAL` |
| `buf_ptr` | 未映射、内核地址、`~0` | `EFAULT` |
| `attr` 类型位 | 0、1、2、3、5、6、7 | 通过，到达 TEE |
| `attr` 类型位 | 4、8、9 | `EINVAL` |
| `attr` 其它位 | 0x40、0x100、0x20、0x100000005、`0xffffffff...` | `EINVAL`，`params_from_user:526 unknown attribute` |
| memref `b` | `size+1`、`a+b=size+1`、加法溢出 | `EINVAL`，`params_from_user:509 val is error` |
| memref `c` | 0、1、`INT_MAX`、`INT_MAX+1` | `EINVAL`，`params_from_user:497 shm is error` |
| memref `c` | `TEE_MEMREF_NULL` | 驱动放行，TEE 回 `0xffff0006` |
| `login` | 0、1 | 通过 |
| `login` | 2 | `EPERM`（不在指定 gid） |
| `login` | 3..8、`0x7fffffff`、`0xffffffff` | `EINVAL`，只认 0/1/2 |
| `login` | `0x80000000` 及以上 | `EPERM`（REE 内核保留区间） |

（`xiaomi-root/pandora/docs/docs/jinghu-tee-core-surface.md:61-124`）

### 4.4 行为异常

| 编号 | 现象 | 判定 |
| --- | --- | --- |
| A1 | `open_session` 的 `num_params >= 5` 让内核线程不可杀死自旋，`kill -9` 无效，占满一个核 | 严重，DoS |
| A2 | `SHM_ALLOC` 接受任意 `flags`，`flags_out` 恒改写为 0x23 | 低，无内存安全影响 |
| A3 | `TEE_IOC_CLOSE_SESSION` 对真实 sid 也返回 `EINVAL`，会话只能随 fd 释放 | 中 |
| A4 | `SHM_REGISTER` 接受 1 字节与页内任意地址，`len_out` 保留用户值，可访问范围 4096 字节 | 低 |
| A5 | 客户端设备开了 `cap_memref_null`，空 memref 能进 TEE | 信息 |
| A6 | `CANCEL` 未实现，自旋无法打断 | 低 |
| A7 | `SUPPL_RECV` / `SUPPL_SEND` 返回 `EINVAL`，supplicant 角色被 SELinux 封死 | 信息 |
| A8 | shm 池上限在 3.5 MiB 与 4 MiB 之间 | 信息 |
| A9 | 14 个上游 PTA uuid 全部 `ITEM_NOT_FOUND` | 正面结论 |
| A10 | `invoke` 没有 CA 路径检查 | 信息 |
| A11 | 4096 个并发会话全部成功，sid 9..0x1008 | 信息 |
| A12 | sid 顺序分配，fd 关闭后复用 | 低 |

A1 的边界：np=4 正常返回 `0xffff0008`，np=5、6 挂；np=31 与 `0xffffffff`（buf 只有 1 槽）在长度检查就被 `EINVAL` 拒绝。uuid 无关，全 0、`deadbeef`、CardApp 都复现。路径无关：`invoke` 的 np=5 返回 `rc=0 ret=0xffff0006`，不自旋。触发点在 `open_session` 独有的"元数据参数加用户参数"拼装路径（`xiaomi-root/pandora/docs/docs/jinghu-tee-core-surface.md:218-229`）。

### 4.5 CVE 对照

| CVE | 本机判定 | 理由 |
| --- | --- | --- |
| CVE-2021-36133 / 44149 | 不适用 | 平台不是 i.MX |
| CVE-2022-46152 | 本接口面不可达 | 驱动自己重排参数且先做精确长度校验；np≥5 在 open 上直接自旋 |
| CVE-2022-47549 | 不适用 | 需要 EMFI 物理手段 |
| CVE-2023-41325 | 不适用 | 没有签名密钥，open 只装载磁盘上已签名镜像 |
| CVE-2026-71968 | 前提不满足 | 需要恶意但已签名的 TA；并发会话这一半条件成立 |
| CVE-2026-40290 / 45702 | 不适用 | 本机无 FF-A SPMC 配置，走 `OPTEE_SMC_*` |
| CVE-2026-42546 | 未观测到泄漏 | `regchurn` 300 轮无 OOM |

（`xiaomi-root/pandora/docs/docs/jinghu-tee-core-surface.md:200-216`）

## 5. TA 运行上下文与崩溃恢复

### 5.1 地址空间

一次 MiDevAuth 崩溃的 symbolizer 输出给出完整布局：

| 区间 | 大小 | 权限 | 内容 |
| --- | --- | --- | --- |
| 0x01000000 | 0x20000 | r | 镜像 ELF 头与只读段（`VMO#63946`） |
| 0x01020000 | 0x58000 | rx | 代码 |
| 0x01078000 | 0x10000 | rw | 数据，止于 0x01088000 |
| 0x01089000 | 0xa000/0x18000/0x5000 | r/rx/rw | `libfdio.so` |
| 0x010b0000 | 0x1000 ×3 | r/rx/rw | `libasync-default.so` |
| 0x010b3000 | 0x2000/0x5000/0x2000 | r/rx/rw | `libsecurec.so` |
| 0x010bc000 | 0x3000/0x7000/0x2000 | r/rx/rw | `libhrot_client.so` |
| 0x7fffff800000 | 0x54000/0x71000/0x7000 | r/rx/rw | `ld.so.1` |
| 0x7fffff8cc000 | 0x7000/0x2000 | r/rx | `vdso/full` |
| 0x01088000 → 0x0131a000 | 0x292000 | rw | brk 堆 |
| 0x010d2b90 / sp 0x10d6b80 | 栈顶约 0x010e0000 | rw | 用户栈 |
| 0x010610e3034 / 0x011610e2fe4 | 2 MiB 粒度 | rw | 共享内存映射 |

（`xiaomi-root/pandora/docs/docs/jinghu-mitee-core-anatomy.md:271-299`）

基址固定：两个不同 TA（soter 栈 0x010d2b90、MiDevAuth `sp 0x10d6b80`）落在同一段，装载基址 0x01000000 没有随机化。`ld.so.1` 在 VA 顶端 0x7fffff800000，栈与堆在 0x01000000 一侧，这是 Zircon 形态的用户态装载器，与上游 ldelf 的布局不同。

shm 落在 0x010610e3000 与 0x011610e2fe4 一带，远高于静态映射，这是"从堆喷够不到 shm"的算术根据。

### 5.2 TA 能做什么

| 能力 | 能否 | 机制 |
| --- | --- | --- |
| 读写自己的堆、栈、`.text`、`.rodata` | 能 | 自己的映射 |
| 打开属主是自己的持久对象并读明文 | 能 | `TEE_OpenPersistentObject` |
| 读另一个 TA 的内存 | 不能 | 每 TA 独立页表 |
| 读 core 的 `.bss` 与堆 | 不能 | EL0 没有 EL1 映射 |
| 对外设发 MMIO | 不能 | TA 页表没有设备窗口 |
| 直接发 SMC 进 BL31 | 不能 | 用 SVC 进 core，SMC 由 core 代发并按 FID 过滤 |
| 调 hrot-svc 或 ta-mgr | 不能 | FIDL 句柄不出安全世界内部 |
| 自己造密钥跑 HMAC/AES/ECDSA | 能 | GP 内部 API |
| 创建持久对象 | 能 | core 加密后写 region0 |
| 决定对象落在哪一块 | 不能 | TEE FS 分配器定 |
| 取回自己触发那次写帧的 MAC | 不能 | core 不回传帧 |

（`xiaomi-root/pandora/docs/docs/jinghu-tee-endgame-analysis.md:27-46`）

### 5.3 panic 与恢复

一次 TA 崩溃在 TEE 日志里留固定三行：

```text
[ta-mgr:ERROR][tee_ta_invoke_command:920]ta panic pid=<pid>
[ta-mgr:ERROR][tee_ta_invoke_command:934]sess ctx panicked
[ta-mgr:INFO][tamgr_set_nametable:602]add permission 2 to ta with exception -25
```

调用方收到 `0xffff3024`（TARGET_DEAD）。同一会话内后续 invoke 继续返回 `0xffff3024`，内核 `open_session` 计数器打 `open session panicked N, res ffff0001`。TA 进程由 ta-mgr 重新拉起，soter 的实测重开窗口 0.44 到 0.48 秒，tavfuzz 战役 `REOPEN_OK` 179 次，没有出现连续失败或需要 reroot（`xiaomi-root/pandora/docs/docs/jinghu-tavfuzz-campaign.md:60-70`、`xiaomi-root/pandora/docs/docs/jinghu-ta-command-surface.md:324-340`）。

canary 由 musl 风格运行时提供。soter 的一次 abort：

```text
<== sw breakpoint, PC at 0x7fffff857800
 x0 0xfffffffa ... x25 0x6b482376fe15a14f
0x010d2b90: 010c54b0 00000801 fe15a14f 6b482376
```

PC 落在 `ld.so.1` 的 rx 段（0x7fffff854000 + 0x37800），不在 TA 自己的 text，触发点是运行时的 `__stack_chk_fail` 或 `abort`。canary 同时出现在 `x25` 与栈上（`xiaomi-root/pandora/docs/docs/jinghu-mitee-core-anatomy.md:320-334`）。

### 5.4 崩溃 dump 的泄漏面

一次崩溃打印：进程 uuid 与 pid、线程名与 tid、出错 PC、x0..x29、`lr`、`sp`、`psr`、`far`、`esr`、用户栈 64 B、完整模块映射（含 `VMO#NNNN` 与每段大小/权限/偏移）、`bt#NN` 回溯。日志落在 dfx 环，REE 侧有 root 就能读回。

结合无 ASLR，一次可控崩溃等于拿到 TA 的完整地址空间常数、栈上的 canary 与指针、运行时库版本。这是现成的信息泄漏通道，不需要额外原语（同文件 `:335-340`）。

## 6. 未解决

1. v1/v2/v3 的版本回滚检查没有证据。容器里有版本字节，装载路径是否比较它无法确认。
2. v2 与 v3 的字段级语义只看到入口：0x202 走 `v2_process_ta_image:585` 并选 `XR legacy` keyblob，0x203 走 v3 选 `XR`，两者都调 `hpke_base_open`；keyblob 类型如何影响密钥派生没有往下拆。
3. core 是否编译了 `-fstack-protector-strong` 未知，dfx 里 0 次 `stack smashing`、0 次 `canary` 字样。
4. `0xffff300f` 的语义没有拆开：魔数错、截断、长度溢出三种原因都返回它。
5. 堆与栈是否相交没有定界。堆已观测到 0x0131a000，栈 sp 在 0x010d6b80 与 0x010d2b90，两组数在同一段 VA 内。
6. `TEE_EXT_AddCallerCAUser` 的槽位越界没有实测。它一次装载写 0..4 五个槽，从 TA 内以槽位 255 调用会写到哪里未知。
7. FF-A 线上报文号 `c4000074` / `84000075` 不在 `optee_ffa.h` 注释的 1.0 那对里，具体映射未核实。
8. TA 到 core 的 syscall 面（`tee_ext_mmap`、`tee_xrse_set_nvcounter`、`ta_auth_*`）没有动态测试，需要先有 TA 代码执行。
