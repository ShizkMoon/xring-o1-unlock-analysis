# Fuzz 战果汇总

术语：campaign 指一次按固定 spec 批量发 `TEEC_InvokeCommand` 的测试；坏体指不满足帧结构的请求；存活面指"发完 N 条仍返回确定错误码、不 panic"的命令集合；盖棺指已有足够证据下结论、不再重复投入。

覆盖面：CardApp 全量 65,535 条、cardapp_sweep 2,750 条、cardapp_rand 1,600 条、MiDevAuth 48 条、Misa 33 个 ID、MKEYBAG 3 条、Soter 48 条加 31 次复现、KEYMINT 86 条、Gatekeeper 17 条、解析器 312 个变异样本、tavfuzz 战役 400 余条。

## 0. 战果总表

| 目标 | 条数 | panic | 拿到的东西 | 判词 |
| --- | ---: | ---: | --- | --- |
| CardApp | 69,885 | 13 | 0x0300 带符号的越界读、0xf600 同代码第二入口、0x8001 写入口 | 读原语有界，写入口不可用于种植 |
| MiDevAuth | 48 | 3 | 0x2009 写地址随声明长度线性移动，斜率 1 | DoS，落点在空洞 |
| Misa | 33 | 2 | 33 个 ID 浅返回，零参数 panic，内核会话恒 TARGET_DEAD | 客户端侧不可用 |
| MKEYBAG | 3 | 3 | libutee 断言，`in_data_len` 恒 440 | 拒绝服务，输入不可控 |
| Soter | 79 | 31 | 0x1009 长度检查先于拷贝，边界 0x101..0x180 | 受检长度拦截造成的 DoS |
| KEYMINT | 86 | 0 | 0x4004 空体清空 device ID，0x90 返回 3,892 字节身份材料 | 一个持久写，一个信息回传 |
| Gatekeeper | 17 | 0 | 17 条全在帧检查被拒；第一轮另有一组成功 | 帧形状决定能否进 handler |
| 解析器 | 312 | 0 | 16 个阶段出口，只有原样容器到 S16 | 装载链无绕过 |
| xrsecface | 未跑 | 0 | 11 个命令按形状成功 | 面最宽，优先补 |
| aon / GfCa | 未跑 | 0 | 入口与依赖已摸清 | 需要本地文件/驱动配合 |

## 1. 方法与前置

三条路径并行：

| 路径 | 工具 | 入口 | 适用 |
| --- | --- | --- | --- |
| 进程内调用 | `tafuzz`、`taoffset` | 冒充 CA，`/dev/tee0` 直接 ioctl | A 类 TA、C 类白名单内名字 |
| 内核 login | `tainvoke`、`tasweep`、`taparam` | 内核模块以 `login=0` 开 session | 9 个内核放行的 TA |
| 会话借用 | `xrsinv` | 复用 secboot 的 session，改 `op` 参数 | 无法自己开 session 的 TA |

panic 处理统一：panic 后 runner 等 TA 进程退出再重开，`taparam` 记录 `REOPEN_OK`。tavfuzz 战役里 179 次重开全部成功，没有出现需要 reroot 的连续失败。

前置条件三条，缺一不可：CA 路径要么在 TA 的 caller 表里，要么 TA 是 A 类；帧长度必须精确等于 `sizeof(arg) + 32*num_params`；memref 长度必须等于 TA 期望值（CardApp 卡死在 `0x1008`）。

## 2. CardApp

### 2.1 全量命令扫描

65,535 条命令号每个发一次，22 个 ID 有分派，8 个按 `jinghu-tee-command-surface.md` 的口径可区分，其余 14 个是内部、门禁或恒错项。13 次 panic 全部落在两个入口：0x0300 与 0xf600。

帧形状：`paramTypes 0x65`，in/out 各 `0x1008`，载荷 `{u32 frame_version=3}{u32 inlen}{payload}`，`cmd` 在 `req[0]`。

### 2.2 0x0300 越界读

字段布局以 `jinghu-ta-read-primitive.md` 为准，`jinghu-ta-cmd-fuzz.md` §2.4 的字段名已过时：

| 偏移 | 字段 | 语义 |
| ---: | --- | --- |
| +0x00 | u32 frame_version | 恒 3 |
| +0x04 | u32 data_size | 调用方声明的缓冲区大小，只用于和 `length` 比较 |
| +0x08 | u32 data_type | 0x30ff12ff 走未识别分支 |
| +0x0c | u32 length | 被当作从载荷基点算起的字节偏移 |
| +0x10 | data | 记录链起点 |

唯一校验是 `length <= data_size`（`cmd_ecc_sign_raw:941`），`data_size` 与 memref 实际大小无关，填 `0xFFFFFFFF` 就放行任意 `length`。

决定性实验：`L = 0x8000` 得到 FAR `0x10610eb010`，`L = 0xFFFFF000` 得到 FAR `0x11610e2010`，两者差正好 4 GiB，且 `FAR - base` 与 `L` 逐位相等。`L` 是无符号 32 位，负偏移不存在。

可达范围：

| 区间 | 大小 | 可读 | 可控 |
| --- | ---: | --- | --- |
| `base .. base+0x1007` | 4,104 | 是 | 是，memref 本身 |
| `base+0x1008 .. base+0x3FEF` | 12,264 | 是 | 否，同一个 16 KiB 分配内 |
| `base+0x3FF0` 以上 | 无限 | 页故障 | 否 |

窗口上限 `0x3FEF` 由 `L=0x3FEC` 成功、`L=0x3FED` 故障定出，差 1 字节。零内容路径只读 4 字节，`L=0x3FEC` 刚好剩 4 字节。

越界探测的返回码与输出长度：目标地址内容不影响结果，`0xdeadbeef`、16 字节 `0xFF`、`0x20000000` 三种标记都返回 0，`out_len` 都是 4104。正常路径的 0x0300 返回 64 B 签名，两者的区别只在 `length` 是否越过 memref。也就是说 TA 把越界读到的内容送进签名前没有可观测的差异，越界字节是否进入 ECDSA 消息无法从回包判断。

记录链（6.1）：整段填 `0xFF` 时日志 `length error, invalid length, length=-1, offset=4096, data_size=-1`，`offset=4096` 即 `L+0x10`，说明记录头 16 字节。把 0x1000 处的 u32 写成 0，同一次调用返回 0，链被 `type=0` 终止；写成 `0x00010000` 仍报错，定出长度字段在记录内 +4；写 `0x41414141` 加长度 `0x10000`，日志多一行 `Unknown data type 41414141`，FAR 前移 0x10000。地址由 `L` 与记录内 `len` 共同决定，两者都来自调用方可控区。

【实测】41 次专项探测里 19 次 panic，分布：`0x3FED` 1 次、`0x3FEF` 3 次、`0x3FF0` 2 次、`0x3FF8` 1 次、`0x4000` 2 次、`0x6000` 2 次、`0x8000` 2 次、`L=0xFF0` 4 次。

【已否决】errata 17 的"0x0300 越界可利用"。窗口上限 `0x3FEF` 是调用方自己那块 16 KiB shm 分配，跳不出去；`L` 与记录内 `len` 都取自攻击者写的缓冲，没有独立写原语能把地址推到 TA 身体。射程数学不可达，盖棺 DoS 级。

### 2.3 0xf600 的第二份代码

`0xf600` 是 `check_cmd_signature:592`，与 `0x0300` 的 `cmd_ecc_sign_raw:941` 不共享函数，但错误形态完全一致：同样的基点、同样的 `payload+L` 解引用、同样的 `0xffff3072`。日志里长度字段在 `:592` 叫 `*data_len`，在 `:941` 叫 `data_size`。

这是唯一的"验签失败继续"命令族：签名不匹配时它继续走后续逻辑，返回 `0xffff3072` 而不是直接拒绝。

### 2.4 长度门

两个 memref 必须都是 `0x1008`，参数类型必须都是 `0x65`，否则：

```text
[CardApp:ERROR][TA_InvokeCommandEntryPoint:109]Unknown params type or illegal length,
  type: 00000065 00000065, size 00004000 00001008, 00001008 00001008
```

`--in-size 0x4000` 被拒。这条门把调用方可控区锁在前 4,104 字节，也是 0x0300 读原语"能读不能写"的根因。

### 2.5 签名 oracle

0x0300 同时是一个签名 oracle：任意不超过 200 B 的 blob 加任意 keyid 得到 64 B ECDSA 签名。TA 不哈希，客户端传 SHA256 摘要，所以可以对任意消息 M 签 `SHA256(M)`。`device_info_str` 里拼进 `ro.product.system_ext.name`、`ro.vendor.oem.serialno`、`ro.boot.hwlevel`。入口有 hwbinder 与 5 个 caller 路径。限制：200 B、签名随机、私钥不出（`xiaomi-root/pandora/docs/docs/jinghu-ta-client-semantics.md:21-72`）。

## 3. 0x8001 三问

| 问题 | 判定 | 证据 |
| --- | --- | --- |
| 内容可不可控 | 可控 | `inlen` 字节原样进对象值，`0x5a` 填充在 dump 的 48461..48476 可见 |
| 名字可不可控 | 不可控 | 固定 `/F623F686.../rkp`，日志与 dump 一致，6 次重写名字不变 |
| 能不能落到 region0 之外 | 不能 | 只写 `[48448, 48448+N)`，N ≤ 29，region1 从未被写 |
| 能不能种一个 159 号对象 | 不能 | TEE FS 没有 159 这个编号，落块由首次适配定，UEFI 不读这张表 |

参数门：文件 `0x1009`、`inlen 0x1001` 返回 `0xffff0006`；`inlen 0x1000` 通过。值长 = `inlen + 0x18`，即 4120 B、17 块。落点是 `48460..48476`，因为这是全表唯一的 17 块连续空位。

种植死亡的三道墙：长度门把值长锁在 4120；落块由 FS 分配器定，不能指定块号；UEFI 的 `RpmbGetHmac(159)` 走自己的 UFS 栈，`IsTee:FALSE`。

【已否决】"0x8001 能改 region0 任意字节"与"0x8001 能覆盖 token 槽"两条早期假设都不成立。前者受 17 块上限，后者 UEFI 不读。

## 4. MiDevAuth

### 4.1 0x2002 越界读

帧 `{u32 1}{u32 0}{u32 declared}{payload}`，`declared = 0xFFFFFFFF` 触发：

```text
data fault: PC 0x7fffff8bebfc, FAR 0x10130c0b3, esr 0x92000045, iss 0x45
x0 0x10130c0b3  x1 0x10e0a68  x2 4  x3 4  lr 0x10b638c
bt#05 pc 0x10213b8
```

`memcpy(dst, heap_src, 4)`，写方向，dst 未映射。

declared 扫描出两段行为：`0x4000` 到 `0x20000` 是读，FAR 恒为页边界 `0x10610e7000`，源地址 `0x10610e2fcc + declared`，斜率 1，拷贝长度固定 0x40；`0xFFFFFFFF` 走哨兵分支，变成 4 字节写。`0x100000` 与 `0x7fffffff` 反而返回 `0xaa000003`，说明 -1 是特判。

### 4.2 0x2004 同族第二入口

`0x2004 BlackUidList_load`，declared `0xFFFFFFFF`，FAR `0x10130c0d3`，与 0x2002 的 `0x10130c0b3` 差 0x20，同一基址不同偏移。同根因。

### 4.3 0x2009 写地址可控

`0x2009 OnlineDerivedkey_load`，三段拼接，声明长度等于真实长度也会崩：

| declared | 返回 | FAR | 说明 |
| ---: | --- | --- | --- |
| 0x00 | `0xaa000003` | | 拒绝 |
| 0x08 | `0xaa000003` | | 拒绝 |
| 0x10 | `0xffff3024` | `0x101319fbc` | 写 |
| 0x14 | `0xffff3024` | `0x101319fc0` | 写，+4 |
| 0x18 | `0xffff3024` | `0x101319fc4` | 写，+8 |
| 0x1c | `0xffff3024` | `0x101319fc8` | 写，+0xC |
| 0x20 | `0xffff3024` | `0x101319fcc` | 写，+0x10 |
| 0x24 | `0xffff3024` | `0x10130bff0` | 换基址 `0x10130bfcc` |
| 0x28 | `0xaa000003` | | 拒绝 |
| 0x10000 | `0xffff3024` | `0x10610e7000` | 读 |

`FAR = 0x101319fac + declared`，0x10 到 0x20 严格线性。两个基址都未映射，接受区间只有 0x14 字节宽，够不到任何映射区。判定：写方向、地址可控、落点全在空洞，仍是 DoS。

## 5. Misa

33 个 ID 用 `{3,0}` 加 0x1008 零填充缓冲调用，全部返回 0，但每条日志都打 `invalid command id:3`。入口只读了帧首字就返回，真实命令号没有被解析。

改用 `TAINV_NPARAM=0` 的零参数 invoke，func 0x0 与 func 0x5 各复现一次 panic：

```text
[Misa:INFO][TA_InvokeCommandEntryPoint:38]receive cmd 00000005
[ta-mgr:ERROR][tee_ta_invoke_command:920]ta panic pid=1090624
[ta-mgr:ERROR][tee_ta_invoke_command:934]sess ctx panicked
[ta-mgr:ERROR][tee_ta_invoke_command:947]ffff3024 of 3
```

之后同一会话的每条 invoke 都返回 `0xffff3024`，33 条全部如此。崩溃点在 `TA_InvokeCommandEntryPoint:38` 之后、任何命令分支之前，形态像空参数解引用。重新装载可恢复，未波及整个 TEE。

【推断】Misa 的 29 条真实命令需要正确的帧形状才会被解析；零参数与 `{3,0}` 两种探针都在入口前返回，没有触到命令分支。

## 6. MKEYBAG

三条用例全部 panic：

```text
[MKEYBAG:ERROR][ClientTicket_prepare:97]in_data_len is: 440
[MKEYBAG:INFO][_generate_aes_key:71]_generate_aes_key : 71,key_len=32
Assertion failed: 0 (system/ulib/utee/tee_api_operations.c: __GP11_TEE_AsymmetricEncrypt: 2766)
```

没有 data fault，是 libutee 断言主动 abort，`ret 0xffff3024`，`x0..x3` 全零。`in_data_len` 恒为 440，不随声明长度变，崩溃点在 `_generate_aes_key` 之后没有判空的 `TEE_AsymmetricEncrypt` 上，输入不可控。

`0xf001` 是 `getClientTicketFromKeybagTA`，`0xf007` 是 `execute`（长度透传无上限），两个入口的语义差别值得后续单独看。

## 7. Soter

### 7.1 0x1009 的边界

48 个 case 里 21 个是 `no_ioctl`（p1 或 p2 的 size 为 0，shm 分配失败，`ioctl=-1 errno=22`），到达 TA 的 27 个全部返回 `0xfffffffa` 或 `0xffff3024`，没有一次成功，输出 memref 从未被写过。

触发边界不是 0x800。`p1.size=0x100` 安全，`0x180` 必崩，边界在 `0x101..0x180`；判据是 memref size，strlen 不参与比较（`0x801` 配 18 字节 NUL 终止内容仍然崩）。

### 7.2 中止点

长度检查在拷贝前中止，输入字节没有进入被中止的帧，帧 canary 完好，帧内容在 `p1.size` 0x180 到 0x2000 之间逐字节相同。canary 同时出现在 `x25` 与栈上，PC 落在 `ld.so.1` 的 rx 段（`0x7fffff8bebfc`），不在 TA 自己的 text。

判定：受检长度拦截造成的 DoS，没有写原语。

### 7.3 客户端侧的真实问题

`libsoter.so` 把 alias 的 `strlen` 当 memref size 发出，且不拷 NUL；回程按 TA 回报长度直接 `memcpy`，容量只在前置检查看过（pub 0x400、cert 0x100）。TA 一旦回报大于 0x100 的长度，溢出 soterd 的堆块。代码可达，触发条件未满足（TA 从未回报过大于 0x100 的长度）。

0x100C 走同一份 alias，alias 0x801 返回 `TEE_SUCCESS`，说明中止点不与它共享；0x1008/0x100A 本轮 0 覆盖；0x100B 有同源 OOB 读，只到页故障。

### 7.4 副作用

每次 0x1009 调用 TA 会自己写 3 块 RPMB（索引 48624），内容固定，三轮快照一致。这次写由 TA 自己发起，属于日志/计数行为，我们控制不了内容。

## 8. KEYMINT

86 个 case，0 panic，0 内核 oops，0 复位。命令集 27 个（recon 口径 28），全部有分派，`0xffff000f` 39 次，`0xffff0006` 0 次（那 11 次在 gatekeeper 批次）。

### 8.1 0x4004 空体清空 device ID

批次 km-r 第 68 例 `0x2c000 CheckDeviceId` 读回 88 字节，开头是三条长度前缀字符串：

```text
06000000 5869616f6d69 06000000 6a696e6775 06000000 6a696e6775
"Xiaomi"             "jingu"            "jingu"
```

唯一成功分发的写型命令是 `0x4004 install_device_id` 空体（body 是 0x1000 全零）。之后 `0x2c000` 回包变成 36 字节全零。重跑一次 `0x4004` 仍读回 36 字节零，第一笔写已清干净，之后幂等。

RPMB `final` 与 `idle` 两次 dump 之间零差异，`0x4004` 重跑后也没有新增块，说明这次清空没有落到 RPMB，改的是 TEE 内的持久结构或 keymint 自己的存储。这是本轮唯一的持久状态变更。

### 8.2 0x90 返回身份材料

`0x90 GenerateCsrV2` 空体（0x20000 全零）返回 `err 0`，`param.b = 3892`，前 8 字节 `[u32 0][u32 3884]`。日志：

```text
Dispatching KM_GENERATE_CSR_V2, size 131072
mitee_remote_provisioning_context.cpp:196: Get deviceinfo from id attestation success
mitee_remote_provisioning_context.cpp:224: boot_os_version:170000
do_dispatch #1: serialized response, 3973 bytes
```

3884 字节里能直接读出的明文有 `android.15`、`xloader`、`firmware`、`cbl2`、`dbl31`、`dspmc`、`qctee`、`code_keym` 等。两次连续调用回包不同、长度相同，说明每次内容新鲜。重复调用不写 RPMB，不是每次新建密钥。

边界：3884 字节里没有 ASN.1 DER 结构，`30 82` 出现 0 次，`sha256WithRSAEncryption`、`ecdsa-with-SHA256`、`ecPublicKey`、`commonName`、`extensionRequest` 的 OID 字节全部找不到。回包是自定义序列化，不是证书。

### 8.3 长度型畸形体统一撞 memcpy_s 150

39 个 `0xffff000f` 全部同一签名：

```text
Dispatching <CMD>, size N
TA_InvokeCommandEntryPoint:1393] memcpy_s failed 150
tee_ta_invoke_command:947] ffff000f of 4
```

分布：`0x8000` 7 例、`0xc000` 6 例、`0x0` 与 `0x14` 各 3 例，`0x44`、`0x50`、`0x58`、`0x64`、`0x90`、`0x3c`、`0x4004` 各 2 例，其余各 1 例。

`0x4004` 定点探测：body 前 4 字节 `0xFFFFFFFF` 返回 `0xffff000f`，`0x00000001` 分发并 `err 0`，`0x00000104` 分发并返回 `KM_ERROR_INVALID_ARGUMENT`。门槛在 body 自己的长度字段，超过 TA 固定暂存区就 150。

`0x8000` 与 `0xc000` 的 DER 解析器从 CA 路径进不去：补了 11 次探测，覆盖 buffer 0x10 到 0x10000，全部 150 或通用拒绝。生产客户端的 `0x1008` 调用形状在这台 TA 上必然失败。

## 9. Gatekeeper

17 个 case，0 panic。

| 命令 | case | 结果 |
| --- | ---: | --- |
| 0x0 enroll | 6 | 全部 `0xffff0006`，body 零字节，未进 handler |
| 0x1 verify | 8 | 3 例 `0xffff0006`；5 例 `TEE_SUCCESS` 但 HAL status 1 或 3，没有 status 0 |
| 0x2 deleteUser | 3 | `uid=0xffffffff` 返回 `0xffff0000` + status 3；两条截断体 `0xffff0006` |

第一轮的另一组结果：`enroll` cmd 0 且 `handle_len 0` 返回成功并生成 58 字节句柄（`TA_CreatePasswordHandle`）；`deleteUser(uid 0)` 成功；`deleteAllUsers`（cmd 3，64 字节垃圾体）成功。两次的差别在 body 是否过帧检查，第一轮的体过了，第二轮的全零体没过。

副作用只在限流表：调用只读凭据块 2 和 34，只写失败记录表（块 48496，10 个块）。块 2/34 无写入，`/data/misc/gatekeeper` 文件 mtime 仍是 2026-10-29，`locksettings.db` 里 `sp-handle-2392089339790790277` 与 `prev-sp-handle-4469426360055277825` 未变，`password_length` 6 未变。

## 10. 未跑但已摸清形状的面

| TA | 已知 | 缺什么 | 优先级 |
| --- | --- | --- | --- |
| xrsecface | 11 个常量命令，两阶段 1→2、3→4，图像宽高 32 位乘无溢出检查，memref 尺寸 = `req[1]+8` | 一次真实的两阶段调用 | 高 |
| Soter | 15 个命令的语义与客户端序列化全解 | 0x1008 生成真实密钥后重跑 0x1009 | 高 |
| aon | 4 个入口，模型 id 要命中 map，p2 memref size=0 | 畸形 `.xnn` 本地文件 | 中 |
| GfCa | 命令号未知，`sxtw` 负长度，p2 空 memref，失败即 close_session | 指纹 HAL 的调用序列 | 中 |
| Secauth | 10 个命令，0x300 sign_raw 收 0x278 字节 | 公钥与签名语义 | 中 |
| Micrtk / Miriskm | 5 + 18 个命令，两段式 lenA+lenB | 正确长度构造 | 中 |
| Mlipay | f003 key_load 两段，0x1000 二次透传 | 二次透传的目标 | 低 |
| MFIDO | 5 个命令，客户端侧 out len 越界 | TA 侧是否同构 | 低 |

## 11. 未解决

1. 0x0300 越界读到的字节是否进入 ECDSA 消息，没有公钥无法验证。若进入，它就是一个对任意 TA 内存前缀的签名 oracle。
2. 0x0300 的 `data_type` 枚举没有扫完。`:977` 的 `Unknown data type` 是天然判据，65,536 个值约 60 秒可扫，未做。
3. 0xf600 的"验签失败继续"具体跳过了哪一步，没有反汇编确认。
4. MiDevAuth 0x2009 的两个基址 `0x101319fac` 与 `0x10130bfcc` 为什么落在空洞，是否有别的声明长度能命中映射区，未穷举。
5. Misa 的 29 条真实命令需要什么帧形状未知。`{3,0}` 探针只到 `invalid command id:3`，零参数直接 panic，两条路都没进命令分支。
6. Gatekeeper 两轮 enroll 结果冲突的 body 差异没有逐字节比对，`0xffff0006` 的触发字段未定位。
7. KEYMINT 0x4004 的清空没有落到 RPMB，持久结构在哪一层（TA 堆、hrot、还是 keymint 自己的文件）未知。
8. 0x90 回包的 3884 字节只做了字符串扫描，没有解出自定义序列化的字段表。
