# TA 清单与命令面总表

术语：TA 镜像指 `/vendor/mitee/ta` 与 `/odm/mitee/ta` 下的 24 个 `.ta` 文件；会话指 `TEEC_OpenSession` 成功返回的 `session`；内核 login 指 `TEEC_OpenSession` 的 `clnt_login` 字段被 mitee 驱动接受（`TEE_IOC_OPEN_SESSION` 的 `ret_origin != 3` 且不返回 `0xffff0001`）；路径门指 TA 内部对 `params[1]` 的 CA 可执行文件路径比对。

## 0. 24 个镜像

24 个文件，`/vendor/mitee/ta` 9 个、`/odm/mitee/ta` 15 个；19 个有进程内客户端，5 个没有（xrisp、HDCP、model_protection、biometric、a3ba6512）。uuid 按 8-4-4-4-12 归一，源文档里有三处未分组写法，见 §5。

| # | uuid | 组件 | 目录 / 大小 | 客户端 | 内核 login=0 探测 | 已知调用者可开 | 类 | 主要命令 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 07578c47-fb20-4d61-a309-8be0e5a419d2 | vdec | vendor 482,408 | libvpudec.so、libvpucommon.so | 拒 | 可（media.c2） | B | 0x2 |
| 2 | 3fffcf00-a684-4e03-a6d1-1022eef45939 | xrisp | vendor 302,632 | 无 | 0 | 未测 | B | 0x2 |
| 3 | 4d573443-6a56-4272-ac6f-2425af9ef9bb | gatekeeper | vendor 422,528 | gatekeeper-service.mitee | 拒 | 可 | B | 0x2、0x3 |
| 4 | 8f8e6cbf-b34b-48a4-a78a-08cd5ffb81bd | aon | vendor 698,984 | libaon_client.so | 拒 | 可 | C | 0x0..0x3 |
| 5 | 98f4690f-6d38-4422-ac87-af686a883d9f | xrsecface | vendor 13,665,144 | xrface_ca | 拒 | 可 | B | 0x0..0x5、0x7、0x8、0xa、0x20、0x22 |
| 6 | a72aaa20-375d-2729-10f1-d2f3c9b49315 | HDCP | vendor 273,248 | 无 | 0 | 未测 | B | 9 个 |
| 7 | dba51a17-0563-11e7-93b1-6fa7b0071a51 | MIKEYMINT | vendor 1,617,352 | keymint@3.0-service.mitee | 拒 | 可 | B | 27 个 |
| 8 | e97c270e-a5c4-4c58-bcd3-384a2fa2539e | widevine | vendor 1,275,608 | liboemcrypto.so | 拒 | 可 | B | 未测 |
| 9 | efff4308-e6cb-42b0-ac5a-a97eee959dc5 | model_protection | vendor 471,048 | 无 | 0 | 未测 | B | 未测 |
| 10 | 123af5d1-d6f5-cc54-f78f-a19030b2e76a | Misa | odm 500,064 | libmiriskmanager.so | 0 | 可 | A | 29 个 |
| 11 | 14b0aad8-c011-4a3f-b66a-ca8d0e66f273 | MFIDO | odm 910,904 | libmfido.so、fidoca_mitee | 拒 | 可 | B | 0x0..0x4 |
| 12 | 377ee4e8-af0e-474f-a9d6-36a9268fe85c | Soter | odm 491,752 | libsoter.so、soterd | 拒 | 可 | C | 15 个 |
| 13 | 3d08821c-33a6-11e6-a1fa-089e01c83aa2 | VSIM | odm 479,912 | libvsim.so、vsimd_mitee | 拒 | 可 | C | 0x1000..0x1003、0x2000、0x2001 |
| 14 | 59a4867c-9fe5-f7c2-b409-a46bae6ff73e | MKEYBAG | odm 525,024 | mikeybag-impl | 0 | 可 | A | 16 个 |
| 15 | 63118e20-e0f7-4337-89bd-e39e6409c6be | MiDevAuth | odm 508,568 | libmidevauth.so | 0 | 可 | A | 10 个 |
| 16 | 68bcd09d-4101-4c0a-9552-ed0af9ae16b2 | biometric | odm 273,376 | 无 | 0 | 可 | A | 未测 |
| 17 | 7b30b820-a9ea-11e5-b178-0002a5d5c51b | GfCa | odm 6,543,352 | libgf_ca.so、mfp-daemon | 拒 | 可 | B | 未知 |
| 18 | 86f623f6-a299-4dfd-b560-ffd3e5a62c29 | CardApp | odm 508,216 | libmt_mitee、mtd_mitee、mrmd_mitee、micrtkd | 拒 | 可 | C | 22 个分派 |
| 19 | 88ce8e6b-8646-4092-bb78-faf5b55ff4df | Mlipay | odm 590,736 | libmlipay.so、mlipayd_mitee | 拒 | 可 | C | 6 个 |
| 20 | 8aaaf201-2460-0000-23f2-1637c175b4d4 | Micrtk | odm 516,928 | libmicertkey.so | 0 | 可 | A | 5 个 |
| 21 | 8aaaf201-2460-0000-7143-fe4f7c823c80 | Miriskm | odm 648,096 | libmicertkey.so | 0 | 可 | A | 18 个 |
| 22 | a13339be-7082-4d2d-bf83-a53e4687a635 | Misecmedia | odm 730,928 | libmisecmedia.so | 拒 | 可 | B | 6 个 |
| 23 | a3ba6512-6e0e-4065-9316-5e4a7d04ca08 | 未命名 | odm 31,518,600 | 无 | 0xffff000d | 否 | 无 | 未知 |
| 24 | e5140b33-76fa-4c63-ab18-062caab2fb5c | Secauth | odm 458,936 | libtida.so、tidad_mitee | 拒 | 可 | C | 10 个 |

（`xiaomi-root/pandora/docs/docs/jinghu-ta-command-surface.md:110-136`、`xiaomi-root/pandora/docs/docs/jinghu-mitee-all-ta-surfaces.md:85-110`、`xiaomi-root/pandora/docs/docs/jinghu-tee-command-surface.md:24-33`）

会话数：24 个镜像里 20 个有已知调用者且实测开到 session；a3ba6512 单会话 BUSY（`0xffff000d`，origin 3，三次开机最早 66 s 都一样）；xrisp、HDCP、model_protection 三个孤儿无调用者，TA 侧路径表未解，无法判定。vdec 的 `login=0` 探测被拒，media.c2 服务是它唯一入口。

本章 24 行总表里，uuid、大小、命令 ID、paramTypes、缓冲区大小、login 均为【实测】；组件归属与语义列中凡未直接反汇编确认的为【推断】。

### 0.1 内核 login 放行的 9 个

kernel `clnt_login` 只对 9 个 TA 放行，其余 15 个直接 `0xffff0001`：

| uuid | 组件 | 备注 |
| --- | --- | --- |
| 123af5d1-d6f5-cc54-f78f-a19030b2e76a | Misa | 无路径检查 |
| 3fffcf00-a684-4e03-a6d1-1022eef45939 | xrisp | 无客户端 |
| 59a4867c-9fe5-f7c2-b409-a46bae6ff73e | MKEYBAG | 无路径检查 |
| 63118e20-e0f7-4337-89bd-e39e6409c6be | MiDevAuth | 无路径检查 |
| 68bcd09d-4101-4c0a-9552-ed0af9ae16b2 | biometric | 无路径检查 |
| 8aaaf201-2460-0000-23f2-1637c175b4d4 | Micrtk | 无路径检查 |
| 8aaaf201-2460-0000-7143-fe4f7c823c80 | Miriskm | 无路径检查 |
| a72aaa20-375d-2729-10f1-d2f3c9b49315 | HDCP | login 放行，TA 路径门仍拒 |
| efff4308-e6cb-42b0-ac5a-a97eee959dc5 | model_protection | login 放行，TA 路径门仍拒 |

（`xiaomi-root/pandora/docs/docs/jinghu-tee-core-surface.md:44-53`）

内核放行是必要不充分条件。HDCP 与 model_protection 拿到 login 0 之后，TA 自己的路径表仍然返回 `0xffff0001`，说明两层的判定互相独立。

### 0.2 三种身份门

| 类 | 判据 | TA |
| --- | --- | --- |
| A | 无任何路径检查，任意 `/odm/bin` 名字可开 | Misa、MKEYBAG、MiDevAuth、biometric、Micrtk、Miriskm |
| B | 硬编码表，日志不打印登记行 | vdec、xrisp、gatekeeper、xrsecface、HDCP、model_protection、widevine、MFIDO、GfCa、Misecmedia、MIKEYMINT |
| C | `TEE_EXT_AddCallerCAUser` 登记，日志可见完整表 | aon、Soter、VSIM、CardApp、Mlipay、Secauth |

A 类的对照实验：同一个二进制分别以 `/odm/bin/mtd_mitee` 与 `/vendor/bin/mtd_mitee` 执行都开，日志里 0 条 `ta auth add caller`。C 类的对照：CardApp 对 `/vendor/bin/mtd_mitee` 返回 `0xffff0001`，表确实生效（`xiaomi-root/pandora/docs/docs/jinghu-ta-command-surface.md:94-142`）。

MIKEYMINT 是个混合体：冒充 `/odm/bin/mtd_mitee` 能开，冒充 `/vendor/bin/mtd_mitee` 被拒。它的表按完整路径比对，而 `/odm/bin/mtd_mitee` 恰好是 keymint 服务的真实调用者。

```mermaid
flowchart TD
    img["24 个 TA 镜像"] --> kl{"内核 login 放行"}
    kl -->|"9 个放行"| gate{"TA 侧路径门"}
    kl -->|"拒"| d1["内核层拒绝：0xffff0001"]
    gate -->|"A 类：无路径检查"| cmd["命令面：三轮扫描出 78 个可区分 ID"]
    gate -->|"B 类：硬编码表"| cmd
    gate -->|"C 类：AddCallerCAUser 登记"| cmd
    gate -->|"表不匹配"| d2["TA 层拒绝：0xffff0001"]
```

图注：补充 §0.1 与 §0.2 的两道门次序，类目与返回码取自上文。

## 1. 78 个命令 ID 总表

统计口径：在 2026-11 到 12 月的三轮参数化扫描里，至少有 1 个非通用返回（不返回 `0xffff0006` / `0xffff0001` / `0xffff000f` 这三类通用码）的命令号。同一 TA 的 `0x0..0xN` 连续区间按一个族计。

| TA | 条数 | 命令 ID | 语义 |
| --- | ---: | --- | --- |
| CardApp | 8 | 0x0000、0x0102、0x8001、0x8003、0xb000、0xb001、0xb003、0xf600 | 见 §1.1；分派表共 22 个，另 14 个在 78 口径下与通用码不可区分 |
| MIKEYMINT | 21 | 0x04、0x08、0x0c、0x10、0x20、0x3c、0x44、0x48、0x4c、0x50、0x58、0x5c、0x60、0x64、0x68、0x6c、0x74、0x7c、0x88、0x8c、0x90 | 对应 KM4 Begin/Update/Finish/Abort、AddRngEntropy、GetKeyChars、UpgradeKey、Configure、ComputeSharedHmac、DeleteKey、DeleteAllKeys、CleanDeviceId、ImportWrappedKey、DeviceLocked、EarlyBootEnded、GenerateRkpKey、GenerateTimestampToken、GetRootOfTrust、GetHwInfo、GenerateCsrV2 |
| xrsecface | 11 | 0x0、0x1、0x2、0x3、0x4、0x5、0x7、0x8、0xa、0x20、0x22 | LoadTa、FaceEnroll 开始/结束、FaceAuthenticate 开始/结束、RemoveEnrollments、GetAlgoMemSize、FaceAON 开始/结束、FaceC2PA 开始/结束 |
| MFIDO | 5 | 0x0、0x1、0x2、0x3、0x4 | authenticate、init、key_prepare、key_load、key_get_version |
| MKEYBAG | 16 | 0x0..0xf | 16 个低位全段有分派，返回 `0xffff0006`；客户端宏 f001..f007 与低位的对应关系未定 |
| HDCP | 9 | 0x1、0x2、0x3、0x4、0x6、0x7、0x9、0xa、0xc | 无参数返回成功，语义未定 |
| aon | 4 | 0x0、0x1、0x2、0x3 | 4 个入口返回成功；0x2/0x3 读字符设备，语义未定 |
| gatekeeper | 2 | 0x2、0x3 | deleteUser、deleteAllUsers；0x0 enroll 与 0x1 verify 存在但返回通用码 |
| vdec | 1 | 0x2 | 返回 335 B，首 8 B `00 01 00 00 dd 82 2d 23` |
| xrisp | 1 | 0x2 | 返回 `0xffff0001`，fail-closed |

合计 78。CardApp 的分派表实际有 22 个 ID，14 个返回同一通用码，不计入 78（`xiaomi-root/pandora/docs/docs/jinghu-ta-fuzz-round2.md:306-324`）。

### 1.1 CardApp 的 22 个分派 ID

78 总表按 `jinghu-tee-command-surface.md` 的口径只计 8 个可区分项。实际分派表有 22 个 ID，全列如下，语义取日志里的名字。0x2121、0x2122、0xb002 在本构建不分发，返回 `0xffff000a`。

| ID | 日志名 | 入参 / 返回 | 备注 |
| --- | --- | --- | --- |
| 0x0000 | pok | 空 / 空 | 心跳 |
| 0x0102 | FID 读取 | 空 / 0x61 字节 | 设备 FID |
| 0x0300 | eccSign | `{3, data_size, data_type, length, data}` / 64 B | 见 fuzz 章 |
| 0x2114 | rpmb_read_wvkey | 未知 / `0xffff0008` | 恒 ITEM_NOT_FOUND |
| 0x8001 | set_rkp_status | `{0, 0x8001, 0, len, data}` / 无 | 写 region0 的 rkp |
| 0x8003 | get_rkp_status | `{0, 0x8003, ...}` / 0x1008 | 需 6 字节 status 前缀 |
| 0xa000 | 内部 | 任意 / `0xffff0006` | 输入无关 |
| 0xa001 | 内部 | 任意 / `0xffff0006` | 输入无关 |
| 0xb000 | get secure state | 空 / 变长 | 安全状态字 |
| 0xb001 | get RPMB state | 空 / u32 0x14 | RPMB 状态 |
| 0xb003 | set nvcounter | `{0, 0xb003, idx, 0, val}` / 无 | 恒 `0xfffffff5` |
| 0xf002 | provision data | 空 / 1573 B | 恒成功 |
| 0xf600 | reload | 变长 / 无 | 第二份签名代码 |
| 0xff01 | cmd_ecc_internal_sign | 见 0x0300 | 构建门禁 |
| 0xff02 | verify | 见 0x0300 | 构建门禁 |
| 0xff03 | sign_n | 见 0x0300 | 构建门禁 |
| 0xff04 | sign_f | 见 0x0300 | 构建门禁 |
| 0xff05 | verify_f | 见 0x0300 | 构建门禁 |
| 0xff06 | fid | 见 0x0300 | 构建门禁 |
| 0xff07 | sign_nr | 见 0x0300 | 构建门禁 |
| 0xff08 | verify_n | 见 0x0300 | 构建门禁 |
| 0xff0b | verify_devauth | 见 0x0300 | 构建门禁 |

0xff09 与 0xff0a 不存在而 0xff0b 存在，说明这是精确 ID 表，不是区间表。0x0300 的字段布局以 `jinghu-ta-read-primitive.md` 为准，`jinghu-ta-cmd-fuzz.md` §2.4 的字段名已过时。

### 1.2 MIKEYMINT 的 27 与 28

按 `ta-cmd-fuzz` 的扫描口径是 27 个（0x00、0x04、0x08、0x0c、0x10、0x14、0x20、0x3c、0x44、0x48、0x4c、0x50、0x58、0x5c、0x64、0x68、0x6c、0x74、0x7c、0x88、0x8c、0x90、0x30000、0x2c000、0x4004、0x8000、0xc000）；`keymint-gatekeeper-recon` 另计 0x0060 CleanDeviceId，共 28。差 1 的原因是两个扫描的探针帧不同，0x0060 在 27 口径里返回通用码（`xiaomi-root/pandora/docs/docs/jinghu-keymint-gatekeeper-recon.md:32-106`）。

## 2. CA 白名单

CardApp 登记 5 项，槽位 0..4：

| 槽 | 路径 | 长度 | 设备上存在 |
| ---: | --- | ---: | --- |
| 0 | `/odm/bin/cardapp_client` | 23 | 否 |
| 1 | `/odm/bin/mtd_mitee` | 18 | 是 |
| 2 | `/odm/bin/mrmd_mitee` | 19 | 是 |
| 3 | `/odm/bin/micrtkd` | 16 | 是 |
| 4 | `/odm/bin/misecmedia` | 19 | 是 |

`cardapp_client` 在设备上不存在，槽 0 是死项。其余 4 个都是真实服务，其中 `mtd_mitee` 同时是 supplicant 与 CardApp 的客户端（`xiaomi-root/pandora/docs/docs/jinghu-ta-command-surface.md:145-175`）。

其他 TA 的白名单没有完整日志。已知项：Soter 登记 `/odm/bin/soterd` 与 `/vendor/bin/soterd`；VSIM 登记 `/odm/bin/vsimd_mitee` 与 `/vendor/bin/vsimd_mitee`；Mlipay 登记 `/odm/bin/mlipayd_mitee` 与 `/vendor/bin/mlipayd`；Seauth 登记 `/odm/bin/tidad_mitee` 与 `/vendor/bin/tidad_mitee`；aon 登记 `/vendor/bin/hw/vendor.xring.camera.provider-service`；MFIDO 登记 `/odm/bin/fidoca_mitee`；GfCa 登记 `/vendor/bin/hw/mfp-daemon`；Misecmedia 登记 `/odm/bin/misecmedia`。

## 3. 传输层形状

每行是一次 `TEEC_InvokeCommand` 的线上形态。`paramTypes` 是 `op.paramTypes` 的十六进制值，memref 两列是 `TEEC_AllocateSharedMemory` 的字节数，帧是载荷前几个 u32 的布局。

| TA | paramTypes | in / out | 帧头 | login | session |
| --- | --- | --- | --- | --- | --- |
| CardApp | 0x65 | 0x1008 / 0x1008 | `{3, inlen}`，payload 从 +8 | 0 | 常驻 |
| Micrtk | 0x65 | 0x2000 / 0x1000 | `{cmd}`，payload 从 +4 | 0 | 每调用 |
| Miriskm | 0x65 | 0x1000 / 0x1000 | `{cmd}`，payload 从 +4 | 0 | 每调用 |
| Misa | 0x65 | 0x1000 / 0x1000 | `{cmd}`，payload 从 +4 | 0 | 每调用 |
| MiDevAuth | 0x65 | 0x100C / 0x1008 | `{1, 0, inlen}`，payload 从 +0xC | 1 | 每调用 |
| Misecmedia | 0x65 | 0x810 / 0x810 | `{cmd}`，payload 从 +4 | 1 | 每调用 |
| Secauth | 0x65 | 0x40C / 0x408 | `{1, cmd, inlen}`，payload 从 +0xC | 1 | 每调用 |
| Mlipay | 0x65 | 0x100C / 0x1008 | `{1, 0, inlen}`，payload 从 +0xC | 0 | 每调用 |
| VSIM | 0x65 | 0x608 / 0x608 | `{1, cmd}`，payload 从 +8 | 1 | 每调用 |
| MKEYBAG | 0x65 | 0x80C / 0x808 | `{2, 0, inlen}`，payload 从 +0xC | 0 | 每调用 |
| xrsecface | 0x65 / 0x765 | req[1]+8 / rsp[1]+8 | `{cmd, len}` | 0 | 每调用 |
| MFIDO | 0xED | 共享内存 | 无帧，命令在首 u32 | 0 | 每调用 |
| Soter | 0x03 / 0x0E | 共享内存 | 无帧 | 0 | 每调用 |
| aon | 调用方 op | 调用方定 | 无统一帧 | 0 | 常驻 |
| gatekeeper | 0x65 | 0x2000 | 无带内头 | 1 | 每调用 |
| MIKEYMINT | 0xCC | 0x20000 / 0x20000 | 无带内头 | 0 | 常驻 |

（`xiaomi-root/pandora/docs/docs/jinghu-mitee-all-ta-surfaces.md:85-110`、`:118`、`:227`、`:281`、`:325`、`:344`、`:390`）

两个例外值得单列。Soter 用 `0x03`（value inout）与 `0x0E`，请求与应答都在共享内存里，TA 侧没有长度字段可校验。MFIDO 用 `0xED`，`paramTypes` 的低位是 1（value input）、高位 0xED 是共享内存 id 的打包形式，客户端把结构体指针直接放进 value。

## 4. 未解决

1. 78 条只统计"返回值可区分"的 ID。返回通用码的 ID 里可能有真实分派，例如 CardApp 另外 14 个、gatekeeper 0x0/0x1。要判定需要构造满足形状的帧，而不是零参数探针。
2. HDCP 9 个 ID 的语义全是空白，客户端不存在，只能从镜像字符串反推。
3. widevine 13 个命令一个没扫。它的客户端是 `/apex/com.google.android.widevine/bin/hw`，路径门单独，内核 login 也拒。
4. GfCa 的命令号完全未知，6.5 MB 镜像里没有可用的分派表特征。
5. a3ba6512（31.5 MB）打不开，单会话 BUSY 跨三次开机一致，无法判断是设计常驻还是上次崩溃残留。
6. 24 个镜像里有 5 个孤儿 TA 没有任何客户端，它们的 caller 表项在设备上可能根本不存在，A 类判定对它们不适用。
7. `Misa` 的 29 条与 `Miriskm` 的 18 条只做了零参数扫描，两段式命令（lenA+lenB）的真实语义需要按正确长度构造。
8. 传输层表里的 `login` 是客户端源码里的值，不等于内核放行结果；两者对 MIKEYMINT 与 HDCP 已经出现分歧，其余 TA 没有逐一核对。
