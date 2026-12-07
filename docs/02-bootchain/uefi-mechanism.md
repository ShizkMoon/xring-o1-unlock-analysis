# UEFI 子系统：logfs、时间线、token 验证、reason 消毒

本机的 UEFI 是 `EDK2-XRING 1.0 user`，构建于 2026-11-12 11:23:05，装在 sec_ 容器里，明文不可读。这一章从三个可观测面反推它的行为：它自己写的 `logfs`、它打到串口的日志、以及它对输入的处理结果。

本章回答四件事：日志落在哪、启动时序长什么样、token 验证走到哪一步、reason 码怎么被改写成另一个值。术语：**logfs**（UEFI 自写的 FAT12 分区）；**BDS**（引导设备选择，Boot Device Selection）；**AVB**（Android Verified Boot）；**RPMB**（重放保护内存块，Replay Protected Memory Block）；**token**（MiToken，锁判定用的 48 字节容器，结构见 §6）。凡未标级者为【实测】，【推断】【未解决】逐处标注。

## 1. 本体形态

| 项 | 值 |
| --- | --- |
| 分区 | `uefi_a` / `uefi_b`，各 6,291,456 B |
| 容器 | sec_ v1，magic `0x123456789abcdef0` |
| 载荷 | `0x200000`（2 MiB），偏移 `0x1180`，熵 7.9974 |
| 明文区 | 无 FV（无 `_FVH`）、无 PE、无字符串表 |
| 版本串 | `EDK2-XRING 1.0 user`，`built at 11:23:05 on Nov 12 2026`（B 槽）／`07:41:28 on Sep 16 2026`（A 槽） |
| 固件类型 | 打包版（`user`），非 DEBUG 构建 |

2 MiB 的载荷装一个完整 EDK2 是不够的，压缩或按需解压几乎必然。`boot_logo` 分区里的 `_FVH` 卷（`0x600000` LZMA 压缩，解出 5,316,616 B，14 张 BMP）说明这套构建链会打包 FV，但 UEFI 本体那一份不在明文里。

静态分析这条路到此为止。以下全部是动态面。

## 2. logfs：UEFI 唯一的持久输出

分区 `logfs` 8 MiB，只有前 5 MiB 被格式化。

| BPB 字段 | 值 |
| --- | --- |
| OEM | `MSDOS5.0` |
| 每扇区字节 | 4096 |
| 每簇扇区 | 1 |
| 保留扇区 | 1 |
| FAT 数 | 2 |
| 根目录项 | 512 |
| 总扇区 | 1280 |
| 每 FAT 扇区 | 1 |
| 文件系统类型串（`0x36`） | `FAT12   ` |
| 根目录偏移 | `0x3000` |
| 数据区偏移 | `0x7000` |
| 簇数 / 空闲簇 | 1273 / 1207 |

【实测】`logfs.img` BPB 逐字段读取，其中 `0x36` 处的类型串是 `FAT12   `，与 `totsec=1280`（5 MiB）对应的 FAT12 容量上限（约 4084 簇）吻合。

根目录里第一个是卷标项（属性 `0x08`，名字 `LOGFS`），随后 10 个文件 `UEFILOG9.TXT` 到 `UEFILOG0.TXT`，属性 `0x22`（归档 + 隐藏）。每个文件前都有一个 LFN 项（属性 `0x0F`）。

| 文件 | 簇 | 大小 (B) | 内容起始 Boot_Index |
| --- | ---: | ---: | ---: |
| `UEFILOG9.TXT` | 14 | 17,115 | 95（最旧） |
| `UEFILOG8.TXT` | 18 | 16,922 | 96 |
| `UEFILOG7.TXT` | 22 | 17,328 | 97 |
| `UEFILOG6.TXT` | 26 | 16,080 | 98 |
| `UEFILOG5.TXT` | 30 | 16,984 | 99 |
| `UEFILOG4.TXT` | 34 | 76,637 | 100 |
| `UEFILOG3.TXT` | 38 | 16,918 | 101 |
| `UEFILOG2.TXT` | 42 | 17,019 | 102 |
| `UEFILOG1.TXT` | 2 | 16,912 | 103 |
| `UEFILOG0.TXT` | 6 | 15,952 | 104（最新） |

编号是反的：数字小的更新，`0` 是当前这次启动，`9` 是十次之前。写者按"删最旧、建最新"滚动，10 个槽位对应 10 次启动，第 11 次启动就覆盖 `9`。这是读 logfs 时最容易搞错的一点，文件名序号不是时间序。

`UEFILOG4.TXT` 76,637 B 是异常值，其余都在 15,952 到 17,328 B。原因是那次启动跑了一次完整的 fastboot 会话（`AndroidFastbootApp` 的交互日志），单次会话就吃掉了四倍空间。这个文件是拿到 fastboot 命令集与返回值的唯一来源。

簇链不连续：`UEFILOG1` 与 `UEFILOG0` 的簇号是 2 和 6，其余是 14 起的连续段。写者会复用最早释放的簇，所以簇号顺序与文件新旧无关。

时间戳有两种值：2026-10-05 起的每次启动一个，以及两个 1980 年的（FAT 零值）。1980 那两条对应 UEFI 还没拿到 RTC 之前写的记录。

`dfx` 分区里还有一份更早的同类日志，起始 Boot_Index 92。92 到 95 之间的 93、94 在两部分里都不存在，说明 `logfs` 的滚动与 `dfx` 的写入是两条独立路径，其中一条漏了两次启动。

## 3. 启动时间线

第 104 次启动，时间基准是 ROM 起跑。全部取自 `logfs` 的 `UEFILOG0.TXT`。

| 时刻 (s) | 阶段 | 该阶段的行 |
| ---: | --- | --- |
| 1.018787 | UEFI 入口 | `UEFI firmware (version EDK2-XRING 1.0 ... Nov 12 2026 11:23:05)` |
| 1.198086 | 存储栈 | `fastboot init storage` |
| 1.254338 | BDS 启动 | `BdsEntry...!` |
| 2.532541 | 启动介质确认 | `Ufs snapshot start`、`antiversion 1`、`BootLun = 2` |
| 2.537169 | DDR 复核 | `Ddr training` |
| 2.593786 | 移交 | `enter OsLoader` |
| 2.875217 | RPMB 读取 | `RpmbGetHmac(159) ... IsTee:FALSE ... Value=0x0` |
| 2.875305 | AVB 结论 | `avb verify result: OK!` |
| 2.878484 | 载入内核 | `fastboot load kernel img start, bootup[34]` |
| 2.885202 | 启动模式决议 | `Bootmode - normal` |
| 3.113082 | 开机动画退出 | logo exit |
| 3.251096 | 槽位元数据 | `CheckBootloaderControl TriesRemaining is 6` |
| 3.251140 | 交棒 | `uefi bootup success, bootup[70]` |
| 3.251687 | 记账 | `Boot_Index = 104` |

`bootup[34]` 到 `bootup[70]` 是 UEFI 自己的启动计数器，`[n]` 是以 100 µs 为单位的相对时刻，34 对应 2.878、70 对应 3.251。这个计数值在 12 份日志里单调递增到 70 就交棒，是判断"UEFI 走到哪一步"的稳定锚点。

1.25 到 2.59 秒这一段是 BDS 的空转：找启动项、读 GPT、确认 LUN、再看 DDR。1.34 秒里没有一次用户可见输出。这段延迟在 fastboot 模式下会变成 8 秒的等待窗（`FastbootShutdownTimeout` 15 分钟的另一侧）。

```mermaid
flowchart LR
    rom["ROM 0.008 s"] --> xl["xloader 0.412 s"]
    xl --> ue["UEFI 1.019 s"]
    ue --> bds["BdsEntry 1.254 s"]
    bds -->|"空转 1.34 s"| med["介质确认 2.533 s"]
    med --> ol["OsLoader 2.594 s"]
    ol --> ld["bootup 34 2.878 s"]
    ld --> ok["bootup 70 3.251 s"]
```

图注：补充 §3 时间线表，只留阶段链与两个 bootup 锚点；逐条事件见表。

## 4. BDS 没有 fallback

EDK2 的 BDS 通常靠 `Boot####` 变量与 `BootOrder` 枚举启动项。本机这两样都不存在。

变量扫描覆盖 `1,988,100,096` 字节（76 个镜像全量），`_FVH` 只命中 2 处（都在 `boot_logo`），`NVAR` 2 处、`VARS` 3 处全是子串误命中，`$VSS`、`BootOrder`、`Boot0000`、`SecureBoot`、`SetupMode`、`ConOut` 全部零命中，`PK`、`KEK`、`db`、`dbx` 全部零命中。

结论是**实测**级的：这份固件不读变量的非易失存储。`BdsEntry` 之后直接进 `enter OsLoader`，中间没有任何 `Boot####` 解析痕迹。启动项是编译期固定的一个。【实测】76 个镜像 1,988,100,096 B 全量扫描，`$VSS`/`BootOrder`/`Boot0000` 零命中

推论链条很清楚：没有变量就没有"BootOrder 指向下一个候选"的机制，所以不存在"第一个启动项失败就退到第二个"的 fallback。这条推论用一个探针做了实验验证。

探针设计（一次性，代价是可能变砖）：

1. 在 `logfs` 根目录放 `\BOOTAA64.EFI`，8.3 名字，内容先自删再写 `PROBE.TXT` 到同一目录。
2. 返回 `EFI_LOAD_ERROR`。
3. 主板侧看门狗 20 秒，超时回滚到原启动路径。

两轮部署，零执行：`PROBE.TXT` 没出现，`BOOTAA64.EFI` 没被删除，`Boot_Index` 221 那次的日志里全篇没有任何"加载 EFI 应用"的行。UEFI 启动时根本不枚举卷上的 `\EFI\BOOT\BOOTAA64.EFI`。

这条结果同时否掉了两个候选：logfs 上的未签名 EFI 执行路径，以及"用 ESP 风格目录投递应用"的通用思路。98 个分区里也没有 ESP 类型。

## 5. token 验证序列

每次启动都会跑一段固定的 token 校验，日志行顺序在所有 12 份样本里完全一致：

```
RpmbGetHmac(159) CryptoReeRpmbHmac IsTee:FALSE Done
RpmbGetHmac(159) CryptoReeRpmbHmac IsTee:FALSE Value=0x0
call smc 0xc3000000
Verify Token : Not Found
SetRebootReasonValue:320
```

```mermaid
sequenceDiagram
    participant U as UEFI
    participant R as RPMB
    participant T as TEE
    U->>R: RpmbGetHmac(159) 连打
    R-->>U: CryptoReeRpmbHmac IsTee 恒为 FALSE Value 恒为 0x0
    U->>T: call smc 0xc3000000
    T-->>U: 判定未定位 该函数号未测
    U->>U: Verify Token 判为 Not Found
    U->>U: SetRebootReasonValue 320 后写复位原因
    Note over U: 68 次判定全为 Not Found，token 缺席不影响 avb verify result OK
```

图注：补充上方的日志块，把 RPMB 读、SMC 调用与判定三段的先后固定下来；次数与耗时见表。

时间上：`RpmbGetHmac(159)` 三次连打在 3.468 到 3.469 秒之间，`smc 0xc3000000` 在 3.476244 秒，`Verify Token : Not Found` 紧随。

| 事实 | 值 |
| --- | --- |
| `RpmbGetHmac` 调用次数 | 每次启动 10 次，共 114 次 |
| `Verify Token` 判定次数 | 68 次（10 次调用里约 6 次跟一次判定） |
| 判定结果 | `Not Found`，68/68，零次成功 |
| `IsTee` 字段 | 恒为 `FALSE` |
| `Value` 字段 | 恒为 `0x0` |
| 后续动作 | `call smc 0xc3000000`，随后一律 `Not Found` |
| `rsa_pkcs_verify` | 返回 2，耗时 289 到 315 µs |

【实测】12 份 `logfs`/`dfx` 日志逐行计数；时间戳取 Boot_Index 104 与 138 两次启动。

`rsa_pkcs_verify` 这一段是零长度输入触发的提前返回。2 在 mbedTLS 里是 `MBEDTLS_ERR_RSA_INVALID_PADDING`，289 到 315 µs 是 RSA-2048 一次模幂的量级，说明它真的做了一次模幂才判 padding 错。PKCS#1 v1.5 的可塑性攻击与 Bleichenbacher 预言机在这个形状下都没有输出面：结果不进分支，只进日志。

`Not Found` 的含义要分清：它是"没找到 token"，不是"token 错"。68 次全 `Not Found` 说明 RPMB 里那个位置没有有效记录，`IsTee:FALSE` 说明读取路径没经过 TEE（REE 侧直接读 RPMB）。

## 6. `159` 的语义边界

`RpmbGetHmac(159)` 里那个 159 是这段日志唯一可变的数字，值得单独定界。

已排除的读法：

| 假设 | 否证 |
| --- | --- |
| RPMB 块号 | region1 只有 16384 块，159 落在其中但没有任何块读写日志与之对应；且 2025 年构建打印的是 154 |
| 启动次数 | 12 次启动、Boot_Index 从 92 到 285，159 恒定 |
| 返回码 | 恒为 159，而同一行的 `Value=0x0` 才是返回值 |
| 句柄或槽位号 | 与 A/B 槽、`rollback_index_location`、启动模式都无关 |
| 编译期常量之外的任何东西 | 2025 年构建 154，2026 年构建 159，中间跨了一次版本 |

剩下两种读法都能同时容纳 154 与 159：

1. **密钥或记录选择器。** 159 是某个枚举值，154 与 159 是两个不同的记录。证据是 `IsTee` 字段只在 2026 年构建里出现，说明这一版改过这条调用。差 5 正好能对应枚举里插入了新项。
2. **固定记录长度。** 154 是原来的长度，2026 年加了 5 字节（例如新增一个 tag）。这个读法要假设 `RpmbGetHmac` 的参数位被复用来传长度，代码风格上不常见。

两种都没有决定性证据。判定需要拿到一次 `IsTee:TRUE` 的样本，或者直接读 RPMB region1 的 0 到 200 块。见 §11 第 1 条。

token 本体只在一次快速重启的 dump 里露出来过：串口日志里一行 `Token:`，48 字节，base64 `VQEH...`。解出来的结构：

| 偏移 | 内容 |
| --- | --- |
| `0x00` | `55 01 07 2c`，低 16 位 `0x5501` 当 magic，`0x07` 是类型，`0x2c` 是长度 44 |
| `0x05` | tag `0x01`，16 字节随机数，每次会话不同 |
| 其后 | tag `0x03`，字符串 `jinghu` |
| 其后 | tag `0x02`，16 字节设备 ID，恒定 `1d62d2cc51561b6601b10e694515a452` |

这个 16 字节设备 ID 与 efuse die id、`ddr_data` `+0x30` 的记录都不同，是第四个身份标识。它在两次不同会话里完全相同，所以是按设备派生的，不是随机数。

## 7. reason 码消毒

Android 侧写进 `misc` 或 `bootloader` 参数区的重启原因，到 UEFI 手上已经被改写过。9 次注入实验（0x60、0x64、0x6D、0xA0、0xA4、0xA5、0xA9、0xB0 及一次无参对照）的结果一致：

| 观测点 | 注入已知码 | 无参对照 |
| --- | --- | --- |
| `soft reboot reason is 0x` | `0xFF`（全部） | `0x4` |
| `Final reboot reason is 0x0` | `0x0` | `0x4` |
| `RebootReason=` | `AP_S_COLDBOOT` | `ADB_REBOOT` |
| `Bootmode -` | `normal` | `normal` |
| `mtdoops.bootmode=` | `normal` | `normal` |
| `IsExceptionPoweroff[` | `false` | `false` |
| `Dfx actrl reg val is 0x` | `0xFE` | `0xFE` |
| `KDumpExe run failed:` | `Not Ready` | `Not Ready` |
| USB 枚举 | 只有 `18D1:4E11` | 同 |
| `ro.boot.bootreason` | `AP_S_COLDBOOT,NA` | `ADB_REBOOT` |
| ADB 回到可用 | 27.6 到 27.7 s | 24.6 s |

【实测】9 轮注入，Boot_Index 277 到 285 连续，无一次重启循环。

消毒发生在 `set_reboot_reason()`（`ext/micode-dijun-v-oss/xring-modules/drivers/dfx/mdr/mdr.c:79`）：先 `reboot_reason &= 0xFF`，再替换 PMIC `0x1501` 的低字节（掩码 `0xFFFFFF00`）。名字表来自 `xr_dfx.ko`，71 条 × 72 字节，结构是 `{char name[32]; u32 reason; char subtype[32]; u32 subtype_code;}`，其中只有 5 个重启名（`AP_S_COLDBOOT`=0、`bootloader`=1、`recovery`=2、`FASTBOOT_REBOOT`=3、`ADB_REBOOT`=4），`0xC0` 到 `0xFF` 没有任何名字。注入 0x64 落在无名区间，于是被归一成 0xFF 并显示为 `AP_S_COLDBOOT`。

代价是可测的：注入已知码比无参 `adb reboot` 多花 3.1 秒，且全部是冷复位（PMIC reason `0x0`、crg reason `0x0`）。多出来的时间是完整的关机再上电路径。

后果：`0x64` 不能当"进下载模式"的触发器。历史上的"注入 0x64 后停留 55 秒"是相邻两次启动的间隔被读成一次启动，属于重启循环的稳定性噪音，不是等待窗。这条已进勘误表。

## 8. Bootmode 只有两种

全部 12 份日志里 `Bootmode -` 只出现过两个值：`normal` 与 `recovery`。没有 `fastboot`、没有 `ffbm`、没有 `charger`。

那 fastboot 怎么进？靠 `poweroff_cg` 字段，不是靠 `Bootmode`。判别式写在 fastboot 分支里：`Bootmode` 仍是 `normal`，但关机原因与按键状态组合出 `poweroff_cg` 为真，`AndroidFastbootApp` 才被拉起。开机动画退出（3.113082）之后如果进 fastboot，日志换成 `AndroidFastbootApp` 的交互输出。

`bootonce-bootloader` 这个 BCB 命令的消费者至今没有证据：20 份日志加 1 份串口抓取里，`misc` 偏移 `0x0` 的 BCB 命令字段零读取痕迹。`boot-recovery` 是 init 与 recovery 自己读的。

## 9. 未签名输入面

UEFI 在启动期读的输入里，被实证"内容改变导致行为改变"的只有两处：

| 输入 | 位置 | 实测结果 |
| --- | --- | --- |
| reboot reason 码 | `misc` / bootloader 参数区 | 9 次注入全部被消毒成同一条路径，见 §7 |
| `nvmem` item 5 | `NV_DFX_SWITCH_CHANNEL` | `bit0=1` 时 UEFI 改用 NV 副本，并把 33 字符位图写进内核 cmdline 的 `dfxswitch=` |

item 5 的形状：33 字符 ASCII 位图，`valid_size=33`，`nv_update=1`，`key=0`。两轮实测：

```
bit0=0 -> DfxSwitch from DTS:000011111110110010000100000000100
bit0=1 -> DfxSwitch from NV:101011111110111110000100111111110
```

基线字符串与 NV 副本差 10 位（KDUMP bit2、EXCEPTION_FASTBOOT 14、ASYNC_UART_CONSOLE 15、HOOK_DEFAULT 24、HOOK_OTHER 25、FASTBOOTLOG_PRINT 26、SOCSUBSYS_RESET 27、MODEM_RESET 28、WCN_RESET 29、PMIC_OCP_SYS_RESET 31）。UEFI 只查 `Switch[0x2]`（KDUMP）、`[0xE]`、`[0xF]` 三位，其余位它不看。AP 侧的 KDUMP 位没有可见效果（无 `/proc/vmcore`，无 crashkernel）。

`misc` 偏移 `0x800` 的 `bootloader_control` 只在"刷入新构建后第一次启动"出现：20 份日志里 3 份打印 `CheckBootloaderControl TriesRemaining is 6`，这 3 份正好是 Boot_Index 97、99、104，即 Sep 20、Sep 29、Nov 12 三次刷机后的首启。旧文档"每次启动都打印"要改成 3/20。

`ddr_data`（20 MiB）是唯一既不进 vbmeta、也不进 `crclist.txt`、也不在 sec_ 容器里的早期启动明文分区，xloader 每次打印 `ddr boot ver 0x5011` 与 `cur quickboot drate 5472`，说明它在用这个分区。

## 10. 已否决

| 结论 | 死因 |
| --- | --- |
| logfs 上放 `\EFI\BOOT\BOOTAA64.EFI` 能被 UEFI 执行 | 两轮探针零执行，Boot_Index 221 日志无加载行 |
| 解密后的 UEFI 代码留在保留内存里，dump 整窗即可静态分析 | 113,246,208 B × 2 次 dump，PE32+ 有效 0、TE 0、`ret` 0、`nop` 0；三个已知模块基址（`0x62062000`、`0x63D05000`、`0x64254000`）全零。阳性对照（内核代码 4 MiB 段）同法扫出 `ret` 14,942、`nop` 32,769、PE 1 个、熵 6.13，说明方法有效，是 UEFI 页被清了 |
| token 存在 RPMB region1 | region1 只 16384 块，48494 落在 region0；改 region0 `[48494,48633]` 不影响 UEFI 行为（Boot 303/304 对照） |
| `Dyn Part Table` / `Dynamic_Loadable Num=12` | 该结构从未存在。101 份日志全文扫描零命中，是推断产物 |
| `0x64` reason 进下载模式 | 见 §7 |
| 保留窗里能找到 RPMB key 或 token 明文 | 两次扫描共 1,094,765,409 个位置、14 种候选布局，零命中；前一轮 70,211,284 个 HMAC 候选零命中 |

保留窗里唯一有价值的残留是 46 MiB 的文本环形缓冲：`Token:` 那一行只在第二次 dump 里出现（环形缓冲轮转导致，机制未定）。`0x35180000` 那 1 MiB 是可识别的 ARM64 代码（`ret` 2,381 次，含 SHA-256 K 常量表，无字符串），真实性未定，可能是固件里的常驻段。

## 11. 未解决

1. `RpmbGetHmac(159)` 的参数语义。需要一次 `IsTee:TRUE` 的样本，或直接读 RPMB region1 前 200 块。
2. `call smc 0xc3000000` 之后的 TEE 侧判定。SMC 函数号落在 XRSE 的 FUZZ 组，该组已判死（`0xc3002axx` 全集零效果），`0xc3000000` 本身未测。
3. 谁是 `misc 0x800`、`0x1000`、`0x8000` 三段的写者。Android 侧零写入，出厂镜像全零，只可能是 UEFI 或 XRSE。
4. `bootloader_control` 的字段映射。按 AOSP 解析两个槽位都不可启动，按大端位域读 `0x1F00` 得 priority 1、tries 7（减一为 6），与"设备正常启动"矛盾。两种读法都不对，真实布局未定。
5. `CheckBootloaderControl` 只在首启打印的原因。三种解释（缓存、条件编译、状态位）都没有证据。
6. fastboot 模式的完整命令集。只有一份 `getvar all` 130 行后 `FAILED (Device is locked)` 的样本，`max-download-size` 536870912。
7. token 的 16 字节设备 ID（`1d62d2cc...`）从什么派生。它不是 efuse die id，也不是 `ddr_data` 的记录。
8. ~~`0x35180000` 那 1 MiB ARM64 代码的归属。~~ 已结案（`errata.md` 第 23 条）：
   DT 标签 `rsv_mem_pvmfw@35180000`，pvmfw（AVF 保护虚拟机固件），不在解锁链上。
