# fastbootd 攻击面：命令面、getvar 面、download 路径与 `getvar all` 楔死根因

本文件是对 jinghu（小米平板 7 Ultra / 玄戒 O1 / Android 15 recovery ramdisk）用户态 `fastbootd` 的反编译结论。硬件与内核侧见 `docs/01-hardware/soc-map.md`、`docs/05-surface/kernel-surface.md`；bootloader 侧（UEFI）fastboot 是另一套代码，本文件只管 userspace 这一侧，但第 10 节给出用它去探 bootloader 侧名字空间的用法。

工件与取证方式写在 §1。全文用两种引用：`fastbootd@0xNNNNN` 指函数地址，`fastbootd:0xNNN` 指 .rodata 字符串偏移。两者都等于 ELF 文件偏移，也等于运行时 vaddr（PIE，映像基址 0），只有 Ghidra 里显示的地址是再加 `0x100000`。

【实测】在本文件里指「从二进制里直接读出来的」：反编译文本、反汇编立即数、字符串表。设备侧的行为只有一条，来自操作者此前在真机上跑的 `fastboot getvar all`，凡涉及它的推断都单独标出。

## 0. 结论

1. **命令面 18 条动词**，全表在 §3。`oem` 是一条死路径：本机 `fastboot oem <任意>` 唯一可能的返回值是 `FAILED(Unable to do OEM command Command not supported in default implementation)`，因为 HAL 是 AOSP 的 default stub，`doOemCommand` 恒返回 `EX_UNSUPPORTED_OPERATION`。userspace 侧没有 oem 名字空间可探，oem 只活在 bootloader 侧。
2. **getvar 面 38 个变量 + `all` / `dmesg` 两个显示项**，全表在 §5，其中 6 个需要分区名参数。逐条给了 handler 地址和它读的属性。
3. **wedge 根因**：`GetVarAll@0xa0f1c` 逐条发 INFO 且**丢弃每次写的结果**，撞到 `battery-serial-number` 时其 handler 直接发一条 FAIL 把主机顶下线，主机退出后不再读 IN，于是下一条 INFO 的 `write` 永久阻塞，唯一的命令线程卡在写路径里，永远回不到 `transport->Read`，ep1（bulk OUT）上再也没有 read 请求，UDC 对所有 OUT 包全 NAK。ep0 活着是因为 fastbootd 启动后根本不碰 ep0（没有 ep0 事件线程），枚举是内核与 configfs 的活。
4. **download 上限 256 MiB**（`0x10000000`），缓冲就是一块 `std::vector<char>`，一次 `Read` 收齐，**全程没有任何校验和**，数据直接落到 `/dev/block/by-name/<part>` 的 fd 上。
5. **小米 delta ≈ 0**：编译单元清单、属性、日志路径与行号、HAL 实现全部与 stock AOSP 15 对得上，找不到小米自己加的分支。唯一值得记的常量是 `oem postwipedata userdata` 的硬编码 FAIL（§9.3）。

## 1. 工件、方法、地址约定

| 项 | 值 |
| --- | --- |
| 主二进制 | `C:\Repos\xiaomi-root\.scratch\recovery-ramdisk\system\bin\fastbootd`，1,861,904 B |
| 类型 | ELF64 aarch64 PIE，stripped，`.note.android.ident` NT_VERSION = `0x23`（API 35） |
| BuildID | `cd60574510d9d4350aac1aac13cf1a3d` |
| 判定版本 | Android 15。`prop.default` 里 `ro.build.id=AP3A.240905.015.A2`、`ro.build.version.sdk=35`、`ro.build.version.release=15` |
| 符号 | `.gnu_debugdata`（XZ，文件偏移 `0x1c0209`，长 `0x6004`）解开是 160,776 B 的 ELF，带 1512 个 FUNC 符号，Ghidra 直接吃进去了，所以反编译文本里的 `GetVarAll`、`ClientUsbTransport::Write` 是真名 |
| 节布局 | `.rodata` `0xcf70`+`0x7d608`，`.text` `0xa0000`+`0x11a19c`，`.data.rel.ro` `0x1bc038`，`.bss` 到 `0x2c0xxx`。所有节的 `p_offset` 等于 `sh_addr` |
| 工具 | Ghidra 12.1.4 headless（全量反编译 2144 个函数）、capstone 5.0.3、unicorn（模拟静态 map 构建循环）、`strings -a -t x` |

中间产物在 `C:\Repos\xiaomi-root\.scratch\fastbootd-re\`：`fastbootd.decomp.c`（9.5 MB，函数边界标记 `/* ==== <ghidraaddr> <name> ==== */`）、`syms.txt`、`funcs.txt`、`fastbootd.strings.txt`、`extract.py`（按地址打印单个函数）、`lits2.py`（抽函数里的属性名字面量）。

三条复用命令：

```bash
cd C:/Repos/xiaomi-root/.scratch/fastbootd-re
python extract.py 001a2794          # DownloadHandler，参数是 Ghidra 地址
python lits2.py b3c14               # GetProduct 里引用的 .rodata 字面量
grep -n "0x10ea6" fastbootd.strings.txt   # 字符串偏移反查
```

Ghidra 地址与本文件地址差 `0x100000`：`fastbootd@0xa2794` 在 Ghidra 里是 `0x1a2794`。

## 2. 分派骨架

`main@0xae9d0` 干的事很少：`InitLogging`，把 `sparse_print_verbose` 指向 `LogSparseVerboseMessage`，然后死循环 `do { FastbootDevice device; device.ExecuteCommands(); } while (true)`。**进程正常路径下永不退出**，一次 transport 读失败只是重建 transport 再读。

`FastbootDevice` 构造函数 `@0xa96a0` 取四样东西：fastboot HAL 的 shim 指针（`this+0x48`）、health HAL（`this+0x38`）、boot control HAL、`ReadDefaultFstab` 的结果，外加两次 `EnsurePathUnmounted(&fstab_, "/cache")`。transport 由属性 `fastbootd.protocol`（`fastbootd:0xe6c9`，默认 `usb`）决定，值为 `tcp` 时走 `ClientTcpTransport`，否则 `ClientUsbTransport`。

```mermaid
flowchart TD
    m["main@0xae9d0：死循环"] --> r["transport->Read(buf, 0x100)<br/>单条命令上限 256 B"]
    r -->|"返回 -1"| dead["log fastboot_device.cpp:213<br/>Couldn't read command，返回 main"]
    r --> p{"StartsWith(cmd, 'oem ', 4)?"}
    p -->|"是"| oe["命令名取 'oem'<br/>args[0] = 整条原始命令（含 'oem '）"]
    p -->|"否"| sp["Split(cmd, ':')"]
    oe --> cc{"含控制字符?"}
    sp --> cc
    cc -->|"是"| f1["FAIL Command contains control character<br/>fastbootd:0x16446"]
    cc -->|"否"| look["unordered_map 查 18 条表"]
    look -->|"未命中"| f2["FAIL Unrecognized command &lt;cmd&gt;<br/>fastbootd:0xf4f8"]
    look -->|"命中"| h["handler(device, args)"]
    h -->|"返回 false"| out["直接 return，本进程不再读"]
    h -->|"返回 true"| r
```

图注：`oem` 特例来自 `ExecuteCommands@0xaab90` 开头 4 字节前缀比较，作用是把整条命令行塞进 `args[0]`，所以 `OemCmdHandler` 拿到的 `args[0]` 是 `"oem postwipedata userdata"` 这 25 个字节，不是拆开的词。

写响应的唯一出口是 `WriteStatus@0xaa820`：4 字节状态字 + 消息体，消息截到 252 字节（`0xfc`），拼成不超过 256 字节的一块，一次 `transport->Write` 发走（`0xaa8fc` 处 `blr x8`）。状态码表在文件偏移 `0x16e64`，四个 int32 下标指向 `OKAY`(`0x12e0c`)、`FAIL`(`0xf8d5`)、`INFO`(`0x13348`)、`DATA`(`0xd743`)。

handler 的 `bool` 返回值语义是「传输写成功」，不是「命令成功」。`ExecuteCommands` 里 `uVar10 = !ret; if (uVar10 != 3 && uVar10 != 0) return;`，即 handler 返回 false 时直接退出命令循环。

## 3. 命令分派表（18 条）

map 是 `unordered_map<std::string, std::pair<std::string, std::function<bool(FastbootDevice*, const std::vector<std::string>&)>>>`，在构造函数 `FastbootDevice@0xa96a0` 里逐条插入：18 个 emplace 调用点连续分布在 `0xa9b18` 到 `0xa9c28`（模板实例 `__emplace_unique_key_args<std::string, std::pair<std::string_const, std::function<bool(FastbootDevice*, std::vector<std::string> const&)>> const&>@0xabdc4`），显示项那张小 map 的两条插在 `0xa95b8` 与 `0xa95c4`（模板 `@0xa6c50`）。

| 动词 | handler | 地址 | 锁门 | 备注 |
| --- | --- | --- | --- | --- |
| `getvar` | GetVarHandler | `0xa12f8` | 无（变量内部各自判） | §5 |
| `download` | DownloadHandler | `0xa2794` | 有 | §7 |
| `flash` | FlashHandler | `0xa44b8` | 有 | §7 |
| `erase` | EraseHandler | `0xa1b2c` | 有 | `erase userdata` 额外触发 PostWipeData + OemPostWipeData |
| `set_active` | SetActiveHandler | `0xa2bb4` | 有 | |
| `oem` | OemCmdHandler | `0xa23c4` | 无（HAL 决定） | §4 |
| `reboot` | RebootHandler | `0xa30dc` | 无 | |
| `reboot-bootloader` | RebootBootloaderHandler | `0xa320c` | 无 | |
| `reboot-fastboot` | RebootFastbootHandler | `0xa333c` | 无 | |
| `reboot-recovery` | RebootRecoveryHandler | `0xa346c` | 无 | |
| `shutdown` | ShutDownHandler | `0xa2fb0` | 无 | |
| `create-logical-partition` | CreatePartitionHandler | `0xa39f8` | 有 | 4 个参数：名、大小、组名（可选） |
| `delete-logical-partition` | DeletePartitionHandler | `0xa3e28` | 有 | |
| `resize-logical-partition` | ResizePartitionHandler | `0xa40bc` | 有 | |
| `update-super` | UpdateSuperHandler | `0xa4880` | 有 | |
| `gsi` | GsiHandler | `0xa4a10` | 有 | |
| `snapshot-update` | SnapshotUpdateHandler | `0xa4ff8` | **无** | 符号表里 Ghidra 误标成 `GetActiveDsu`；`cancel` 会调 `SnapshotManager::FinishMergeInRecovery` |
| `fetch` | FetchHandler | `0xa5434` | 无 | 本机恒 FAIL，见下 |

`snapshot-update` 与 `fetch` 都没有锁门，是这张表里仅有的两条能在锁态下推进状态机的写类命令。`snapshot-update cancel` 走 libsnapshot 的 `FinishMergeInRecovery`，在锁定设备上也能把 snapshot 合并收尾。【实测】`fastbootd@0xa4ff8` 里没有 `GetDeviceLockStatus` 调用点，全二进制 12 个调用点见 §8。

`fetch` 是空壳：`FetchHandler@0xa5434` 只有一条 `WriteStatus(FAIL, "Fetch is not allowed on user build")`（`fastbootd:0x1053b`），无条件。配套的 `getvar max-fetch-size` 里 `GetMaxFetchSize@0xb6994` 直接 `return 0`。所以 AOSP 15 新加的 fetch 读分区能力在这台机器上完全关死，锁态下没有这条读通道。

## 4. oem 子命令全集：空

`OemCmdHandler@0xa23c4` 全文只有三段。

1. `fastboot_hal == nullptr` → `FAIL(Unable to open fastboot HAL)`（`fastbootd:0x13795`）。
2. 若 `args[0]` 长度等于 25 且逐字节等于 `oem postwipedata userdata` → 无条件 `FAIL(Unable to do oem postwipedata userdata)`（`fastbootd:0x148ea`）。这条路径不碰 HAL，也不调 `PostWipeData`。
3. 其他情况 → `fastboot_hal->doOemCommand(args[0], &msg)`（shim vtable `+0x30`）。成功则 `WriteStatus(INFO,msg)` 后 `WriteStatus(OKAY,msg)`；失败则 `FAIL("Unable to do OEM command " + description)`（前缀 `fastbootd:0x1233c`）。

第 3 段是全部 oem 子命令的唯一出口，而服务端 `Fastboot::doOemCommand@0x4604`（HAL 二进制）的实现是：命令非空返回 `AStatus_fromExceptionCodeWithMessage(-7, "Command not supported in default implementation")`，为空返回 `(-3, "Invalid command")`。**恒失败**。

所以本机 oem 的可观测行为只有两种：

```text
fastboot oem postwipedata userdata   ->  FAILED(Unable to do oem postwipedata userdata)
fastboot oem <其他任意字符串>        ->  FAILED(Unable to do OEM command Command not supported in default implementation)
```

两者都是编译期常量路径，没有可探的分支、没有可枚举的子命令、没有 HAL 侧的实现可在运行期换掉。oem 名字空间在 userspace 侧等于零。

## 5. getvar 变量表（38 条 + 2 个显示项）

`GetVarHandler@0xa12f8` 先查一张「显示项」map（值类型 `std::function<bool(FastbootDevice*)>`，两个成员在构造函数 `0xa95b8`、`0xa95c4` 处插入）：`all` → `GetVarAll@0xa0f1c`，`dmesg` → `GetDmesg@0xb69bc`。其余名字落到第二张 map：注册代码在 `_GLOBAL__sub_I_commands.cpp@0xa717c`，逐条 emplace 并在其中把 handler 存两份，实测 86 处函数地址赋值，扣掉 `GetVarAll` 与 `GetDmesg` 各 1 处后是 84 处，即 38 条变量（每条两份）加 2 个参数供给函数的额外 4 处引用。handler 返回 false 时 `GetVarHandler` 把 handler 写进 out 的字符串当 FAIL 文案发出去（`0xa12f8` 里 `WriteStatus(this, (ret ^ 0xffffffff) & 1, &msg)`）；名字不在两张 map 里则发 `Unknown variable`（`fastbootd:0x12dc3`）。

### 5.1 无参变量（32 条，外加上表末行的 `dmesg` 显示项）

| 变量 | handler | 地址 | 数据来源 | 锁态行为 |
| --- | --- | --- | --- | --- |
| `version` | GetVersion | `0xb38b0` | 常量 `"0.4"`（`movz 0x2e30` + `movk 0x34`） | OK |
| `version-bootloader` | GetBootloaderVersion | `0xb38e4` | `ro.bootloader`（`fastbootd:0x119c7`） | OK |
| `version-baseband` | GetBasebandVersion | `0xb39a8` | `ro.build.expect.baseband`（`0x149d5`） | OK |
| `version-os` | GetOsVersion | `0xb3a7c` | `ro.build.version.release`（`0x14072`） | OK |
| `version-vndk` | GetVndkVersion | `0xb3b50` | `ro.vndk.version`（`0x10e81`） | OK |
| `product` | GetProduct | `0xb3c14` | `ro.product.device`（`0x111af`） | OK |
| `serialno` | GetSerial | `0xb3cd4` | `ro.serialno`（`0x10b58`） | OK |
| `secure` | GetSecure | `0xb3d9c` | `ro.secure`（`0x133a0`） | OK |
| `unlocked` | GetUnlocked | `0xb4ef0` | 取反 `GetDeviceLockStatus()` | OK，锁态回 `no` |
| `variant` | GetVariant | `0xb3e40` | **HAL** `getVariant`；HAL 缺失报 `Fastboot HAL not found`（`0x11f08`）。本机 stub 回 `NA` | OK |
| `hw-revision` | GetHardwareRevision | `0xb60b4` | `ro.revision`（`0x15cc7`） | OK |
| `cpu-abi` | GetCpuAbi | `0xb6354` | `ro.product.cpu.abi`（`0xf8f7`） | OK |
| `system-fingerprint` | GetSystemFingerprint | `0xb6418` | `ro.system.build.fingerprint`（`0x144f7`），空则回落 `ro.build.fingerprint`（`0x10e91`） | OK |
| `vendor-fingerprint` | GetVendorFingerprint | `0xb6584` | `ro.vendor.build.fingerprint`（`0x1600a`） | OK |
| `dynamic-partition` | GetDynamicPartition | `0xb6658` | `ro.boot.dynamic_partitions`（`0xde49`） | OK |
| `first-api-level` | GetFirstApiLevel | `0xb672c` | `ro.product.first_api_level`（`0x1386c`） | OK |
| `security-patch-level` | GetSecurityPatchLevel | `0xb6800` | `ro.build.version.security_patch`（`0x105ed`） | OK |
| `treble-enabled` | GetTrebleEnabled | `0xb68d4` | `ro.treble.enabled`（`0x140be`） | OK |
| `is-userspace` | GetIsUserspace | `0xb5958` | 常量 `yes` | OK |
| `is-force-debuggable` | GetIsForceDebuggable | `0xb598c` | `ro.force.debuggable`（`0x164c0`） | OK |
| `current-slot` | GetCurrentSlot | `0xb4928` | boot control HAL；无槽报 `Device has no slots`（`0x128b3`） | OK |
| `slot-count` | GetSlotCount | `0xb4a34` | boot control HAL | OK |
| `max-download-size` | GetMaxDownloadSize | `0xb4e74` | 常量 `0x10000000` | OK |
| `max-fetch-size` | GetMaxFetchSize | `0xb6994` | `return 0`，即不支持 | **FAIL** |
| `super-partition-name` | GetSuperPartitionName | `0xb617c` | liblp 元数据 | OK |
| `snapshot-update-status` | GetSnapshotUpdateStatus | `0xb6220` | libsnapshot 合并状态 | OK |
| `off-mode-charge` | GetOffModeChargeState | `0xb447c` | **HAL** `getOffModeChargeState` | OK |
| `battery-voltage` | GetBatteryVoltage | `0xb468c` | health HAL（helper `0xb40a0`），失败文案 `Unable to query battery data`（`0xf934`） | OK |
| `battery-soc-ok` | GetBatterySoCOk | `0xb423c` | health HAL | OK |
| `battery-soc` | GetBatterySoC | `0xb4734` | health HAL | OK |
| `battery-part-status` | GetBatteryPartStatus | `0xb7064` | health HAL | OK |
| `battery-serial-number` | GetBatterySerialNumber | `0xb6da8` | health HAL，前置锁门 | **FAIL(Device is locked)** |
| `dmesg` | GetDmesg | `0xb69bc` | `popen("/system/bin/dmesg")`，前置锁门 | **FAIL(Cannot use when device flashing is locked)** |

### 5.2 需要分区名参数的变量

这 6 条在 `getvar all` 里的展开方式分两类：槽类按槽展开（两槽就是两行），分区类按分区展开（一行一个块设备）。操作者实测的 115 条 `partition-size` 就是后者的规模。

| 变量 | handler | 地址 | 参数来源 | 输出格式 |
| --- | --- | --- | --- | --- |
| `has-slot:%s` | GetHasSlot | `0xb4f34` | `GetAllPartitionArgsWithSlot@0xb5a38` | `has-slot:<名>:<yes/no>` |
| `slot-successful:%s` | GetSlotSuccessful | `0xb4ae4` | 同上 | 槽数决定行数 |
| `slot-unbootable:%s` | GetSlotUnbootable | `0xb4cac` | 同上 | 槽数决定行数 |
| `partition-size:%s` | GetPartitionSize | `0xb523c` | `GetAllPartitionArgsNoSlot@0xb5bcc` | `partition-size:<名>:0x<hex>`，值来自 `get_block_device_size(fd)` |
| `partition-type:%s` | GetPartitionType | `0xb53b8` | 同上 | **HAL** `getPartitionType`，失败 `Invalid partition`（`0xe6f7`） |
| `is-logical:%s` | GetPartitionIsLogical | `0xb5790` | 同上 | 失败 `Partition not found`（`0xeb4b`） |

参数供给函数在初始化器里出现 6 次 `GetAllPartitionArgsWithSlot` 与 2 次 `GetAllPartitionArgsNoSlot`，这个数在数量上刚好覆盖 6 条带参变量（槽类三条走 WithSlot，分区类三条按 6:2 分摊），但哪条变量配哪个供给函数没有逐条还原，所以「`partition-type:%s` 与 `is-logical:%s` 真的注册进 map 了吗」仍留一个洞。【未裁决】一条命令能定案：锁态下发 `fastboot getvar partition-type:super`，回 `OKAY` 说明注册了，回 `FAILED(Unknown variable partition-type:super)` 说明这两条只剩 handler、没有注册项。`partition-size:super` 属于已证实的 115 行来源，必然 OKAY。

分区枚举在 `ListPartitions@0xb26d8`：`opendir("/dev/block/by-name")`（字面量 `fastbootd:0x149c1`），`readdir` 后按 `st_mode & 0xf000 == 0x6000` 过滤块设备，再叠加 super 元数据里的逻辑分区。操作者实测锁态下能读出 115 条 `partition-size`，与这个枚举口径一致：直接对应 `/dev/block/by-name` 下的块设备条目数加逻辑分区数。【推断】115 这个数字本身来自设备，反编译侧只给出枚举口径。

参数缺失时的通用文案是 `Missing argument`（`fastbootd:0x15783`）。

## 6. `getvar all` 楔死：bulk OUT 永久 NAK 的代码级成因

### 6.1 现场

锁态下发 `fastboot getvar all`，主机打约 130 行后收到 `FAILED(Device is locked)` 并退出；此后 bulk OUT 端点对所有包回 NAK，USB 重置、disable/enable、重新枚举均无效，ep0 控制传输正常；只有断电重启恢复。

### 6.2 代码链路

```mermaid
flowchart TD
    a["GetVarAll@0xa0f1c<br/>遍历全部变量"] --> b["撞到 battery-serial-number"]
    b --> c["GetBatterySerialNumber@0xb6da8<br/>GetDeviceLockStatus() == true"]
    c --> d["WriteStatus(FAIL, 'Device is locked')<br/>0xb2e58 之后、0xb6da8 内"]
    d --> e["主机打印 FAILED(Device is locked)，进程退出，<br/>不再读 IN"]
    a -->|"忽略 handler 返回值，继续下一个变量"| f["WriteStatus(INFO, 'k:v')"]
    f --> g["transport->Write<br/>ClientUsbTransport::Write@0xb0da4"]
    g --> h["usb_ffs_do_aio@0xaf704<br/>io_getevents(ctx, n, n, ev, NULL)"]
    h -->|"没有读者，请求永不完成，无超时"| h
    g -.->|"线程卡死，永不返回 ExecuteCommands"| i["transport->Read 不再被调用"]
    i --> j["ep1 (bulk OUT) 上没有 pending read<br/>UDC 对全部 OUT 包回 NAK"]
```

图注：左边是失败被上报的那条线，右边是写阻塞的那条线，两条线共用同一个命令线程，所以第二条一旦卡住，第一条也再没有机会继续。

逐步对应到代码：

1. `GetVarAll@0xa0f1c` 遍历全局 getvar map（头指针 `.bss 0x2c0128`，节点 `{next, hash, std::string name, pair<fn, fn>}`，两个 std::function 的 invoker 分别在 `+0x50` 与 `+0x80`）。每条变量调 `WriteStatus(param_1, 2, ...)` 发一条 INFO，**返回值不接收**（反编译里是裸调用 `FastbootDevice::WriteStatus(param_1,2,&local_98);`）。函数末尾 `return 1` 无条件。
2. 走到 `battery-serial-number` 时，`GetBatterySerialNumber@0xb6da8` 第一件事是 `GetDeviceLockStatus()`，真则自己调 `WriteStatus(param_1, 1, "Device is locked")`（`0xb6da8+` 内，字符串 `fastbootd:0x10ea6`）。这条 FAIL 是全二进制里唯一使用 `Device is locked` 的地方，与实测文案逐字对上。
3. 主机侧 `fastboot` 见到 FAIL 立即打印 `FAILED(Device is locked)` 并退出，关闭 USB fd。【推断】主机工具不在本次分析范围内，这一步来自实测现象（FAILED 之后立刻 wedge），不是反编译结论。
4. `GetVarAll` 不看 handler 返回值，继续遍历后面的变量，继续 `WriteStatus(INFO, ...)`。
5. `WriteStatus@0xaa820` → `transport->Write`（`ClientUsbTransport::Write@0xb0da4`，按 `0x40000` 分块循环调 `usb_handle` 的写，vtable `+0x60`）。底层是 ep2（`/dev/usb-ffs/fastboot/ep2`，`O_WRONLY` 打开，构造函数 `0xb074c` 里 `__open_2(...,1)`）上的一次 AIO 写。
6. `usb_ffs_do_aio@0xaf704` 提交 `io_submit` 后调 `io_getevents(ctx, n, n, events, NULL)`，**第 5 个参数是 0，即 timeout = NULL，没有超时**。主机不读，FunctionFS 的请求永不完成，线程永久阻塞。
7. 唯一的命令线程就是 `main` 线程（全二进制只有两个 `pthread_create` 调用点，`Initialize@0xf3eb4` 与 `InitWorkers@0x1918e4`，都不在 fastboot 的 TU 里），它卡在写里，永远不会回到 `ExecuteCommands@0xaab90` 的 `transport->Read`。
8. ep1（bulk OUT）是 `O_RDONLY` 打开的（`/dev/usb-ffs/fastboot/ep1`）。没有进程在它上面挂 read 请求，UDC 对该端点所有 OUT 包回 NAK。

同一条链在 `sys.usb.ffs.aio_compat=1` 的同步路径下也一样死：`usb_ffs_write@0xaf0f0` 直接 `write(2)`，同样无超时。`create_usb_handle@0xaed7c` 里三条分支的选择顺序是 `sys.usb.ffs.io_uring_enabled`（`0x12375`）→ `sys.usb.ffs.aio_compat`（`0x1537d`）→ 默认 AIO；这个 ramdisk 里三个属性一个都没设（`*.rc` 与 `prop.default` 全无），所以生效的是 AIO。换属性不解决问题。

### 6.3 为什么 ep0 还活着

`ClientUsbTransport` 构造函数 `@0xb074c` 对 ep0 只做四件事：`open("/dev/usb-ffs/fastboot/ep0", O_RDWR)`、`write(fd, &DAT_002c0220, 0x69)`（105 字节描述符，运行时在 `.bss` 里拼装）、`write(fd, 字符串描述符, 0x1c)`、置 `sys.usb.ffs.ready=1`。之后整个进程再不读也再不写 ep0：没有 ep0 事件线程，没有 control request 循环，`ep0` 的 fd 只是挂着。

枚举与 SET_CONFIGURATION 由内核的 FunctionFS 与 configfs 处理，`init.rc:146-147` 已经把 functionfs 挂到 `/dev/usb-ffs/fastboot`。所以 ep0 通、bulk 端点死，是必然结果：控制面在内核，数据面在用户态那个已经卡死的线程里。

### 6.4 为什么重新枚举救不回来

死锁是对称的：设备侧等一个 IN 读者，主机侧（重新枚举后的新进程）先发 OUT 再等 IN。新进程的 OUT 被 NAK 之后它不会去发 IN 读，于是设备侧那个 pending 写永远等不到读者。禁用/启用、重置、重新枚举都不改变「设备侧有一笔未完成的 IN 传输，且没有读者」这个状态。

断电重启能恢复，是因为它杀掉进程、拆掉 FunctionFS 实例、清掉 UDC 队列里的 pending 请求。

### 6.5 可验证预测

1. 锁态 `fastboot getvar battery-serial-number` 单独发 → `FAILED(Device is locked)`。这是 §6.2 第 2 步的直接验证，也顺带确认 `battery-serial-number` 在 map 里。
2. 锁态 `fastboot getvar dmesg` → `FAILED(Cannot use when device flashing is locked)`（`GetDmesg@0xb69bc` 锁门，字符串 `fastbootd:0xf90a`）。
3. 锁态 `fastboot getvar unlocked` → `OKAY`，值为 `no`。
4. 锁态 `fastboot getvar all` 若把主体的 IN 一直读到底（不因为 FAIL 就退出），设备侧不会卡死：写会逐个完成，`GetVarAll` 跑完回到 `Read`，OUT 恢复。【推断】依据是阻塞点只有一个读者可用性，没有任何状态位被写坏。
5. 已经楔死的设备在**不重启**的前提下有理论恢复路径：用一个只做 bulk IN 读的裸 libusb 程序把 ep2 上积压的 INFO 行读空，阻塞的写逐个完成，`GetVarAll` 跑完，命令线程回到 `Read`，OUT 恢复服务。未在真机验证。【推断】

### 6.6 修法方向

`GetVarAll` 与 `WriteStatus` 之间缺一条失败回传链：`GetVarAll@0xa0f1c` 应该接收并检查每次 `WriteStatus` 的返回值，任一失败立即 return；`usb_ffs_do_aio@0xaf704` 的 `io_getevents` 应传一个非 NULL 的 `timespec`（AOSP 上游也没有，属共性缺陷）；`ClientUsbTransport::Write` 在 `-EPIPE`/`-ETIMEDOUT` 后应把 transport 置死，让 `ExecuteCommands` 退回重建路径而不是原地卡住。

## 7. download 阶段

```mermaid
stateDiagram-v2
    [*] --> Parse
    Parse --> FailSize: 无参数，或长度字段不等于 8
    Parse --> FailLocked: 设备已锁
    Parse --> Alloc: 解析成功且落在 1..0x10000000
    Alloc --> Data: 发 DATA 响应
    Data --> Recv: transport->Read 收数
    Recv --> FailShort: 读不满
    Recv --> Okay: 读满
    FailLocked --> [*]
    FailSize --> [*]
    FailShort --> [*]
    Okay --> [*]
```

`DownloadHandler@0xa2794` 的顺序是：

1. 参数数 < 2 → `FAIL(size argument unspecified)`（`0x152fb`）。
2. `GetDeviceLockStatus()` 真 → `FAIL(Download is not allowed on locked devices)`（`0x104a3`）。
3. 长度字段必须**正好 8 个字符**，否则 `FAIL(Invalid size (length of size != 8))`（`0x10a87`）。这是协议要求，短一位就死在这里。
4. 解析走 `strtoull`：跳过前导空格，`0` 后跟 `x`/`X` 按 16 进制，否则按 10 进制；前导 `-` 直接按 `EINVAL` 失败；`errno` 非 0、尾随垃圾、大于 `0x10000000` 三种情况都落到 `FAIL(Invalid size)`（`0xe6bc`），零值落到 `FAIL(Invalid size (0))`（`0x1111a`）。
5. 通过后把 `download_data_`（`FastbootDevice+0x58` 的 `std::vector<char>`，含 end 指针 `+0x60`）`resize` 到声明的长度（不够就 `__append`，多了就截断），`WriteStatus(DATA, StringPrintf("%08x", size))`；这一步写失败直接返回 0，不进入收数。
6. `HandleData(device, true, &download_data_)`，失败记 `Couldn't download data`（`commands.cpp:0x13c`）。成功收尾 `WriteStatus(OKAY,"")`。

8 个字符的上限是 `0xFFFFFFFF`，`> 256 MiB` 由第 4 步的数值检查挡掉，所以声明的长度范围实际是 `1..0x10000000`。

上限来自 `GetMaxDownloadSize@0xb4e74`：`StringPrintf("0x%X", 0x10000000)`，即 **256 MiB**，硬编码，无其它约束。

`HandleData@0xaa9b0` 只做一次 `transport->Read(buf, size)`：返回 `-1` 记 `read from transport failed`，短读记 `expected N bytes, got M`，两者都返回 false。`ClientUsbTransport::Read@0xb0bb4` 内部按 `0x40000` 分块循环直到读满或短读。**收数阶段没有任何校验和、没有签名检查、没有 header 校验**，第一个做数据解释的地方是 flash 阶段的 sparse magic。

`Flash@0xac720`：读属性 `ro.system.build.type`（`0x14007`）与 `"user"` 比较（该布尔值只影响刷完之后的一段收尾分支，具体动作未还原，【未裁决】）；`lseek64(fd,0,SEEK_SET)`；读前 4 字节，若不是 sparse magic `0xED26FF3A` 就走 `FlashRawDataChunk@0xac2d0`（`posix_memalign` 1 MiB bounce buffer，按 4 KiB 边界补齐，纯 `write()`），否则 `sparse_file_import_buf` + `sparse_file_callback(..., WriteCallback@0xac61c, ...)`，空洞用 `lseek64(fd, len, SEEK_CUR)` 跳过；收尾 `sync()`。

落点由 `OpenPartition@0xb1a98` 决定：`/dev/block/by-name/<name>`，逻辑分区走 dm-linear 的 `/dev/block/dm-*`。数据不进内存文件系统，直接从 USB 缓冲写到块设备。

## 8. 锁校验位置

判定函数 `GetDeviceLockStatus@0xb2e58` 只有一句：`android::base::GetProperty("ro.boot.verifiedbootstate", "") != "orange"`（`fastbootd:0xf568`，比较长度 6 与字节 `oran`+`ge`）。返回 true 即锁定。

这是纯 getprop，读的是 bootloader 写进 cmdline 的属性；不查 HAL、不走 binder、不读 efuse。所以 `fastbootd` 的锁态完全继承 bootloader 的判断，userspace 侧没有独立判定逻辑，也没有可以绕过的第二条路径。属性来源链在 `docs/05-surface/` 的 bootloader 章节。

闸门位置与 bootloader 侧相反：**这里闸在每个 handler 内部**，即命令已经过 `unordered_map` 查表命中之后，不是分派之前。全二进制 12 个 `GetDeviceLockStatus` 调用点，逐个核实如下。

| 调用者 | 地址 | 锁态文案 | 字符串偏移 |
| --- | --- | --- | --- |
| EraseHandler | `0xa1b2c` | `Erase is not allowed on locked devices` | `0x1046d` |
| DownloadHandler | `0xa2794` | `Download is not allowed on locked devices` | `0x104a3` |
| SetActiveHandler | `0xa2bb4` | `set_active command is not allowed on locked devices` | `0x10aaa` |
| CreatePartitionHandler | `0xa39f8` | `Command not available on locked devices` | `0x14e20` |
| DeletePartitionHandler | `0xa3e28` | 同上 | `0x14e20` |
| ResizePartitionHandler | `0xa40bc` | 同上 | `0x14e20` |
| FlashHandler | `0xa44b8` | `Flashing is not allowed on locked devices` | `0x13fc4` |
| UpdateSuperHandler | `0xa4880` | `Command not available on locked devices` | `0x14e20` |
| GsiHandler | `0xa4a10` | 同上（另有 `Command not available on locked DSU/devices`，`0x127bb`） | `0x14e20` |
| GetUnlocked | `0xb4ef0` | 无文案，取反输出 `yes/no` | 不适用 |
| GetDmesg | `0xb69bc` | `Cannot use when device flashing is locked` | `0xf90a` |
| GetBatterySerialNumber | `0xb6da8` | `Device is locked` | `0x10ea6` |

两点后果值得记。

第一，锁态下仍然可用的东西比「全锁」这个印象多：`getvar` 的 38 条里只有 `battery-serial-number`、`dmesg`、`max-fetch-size` 会 FAIL，`snapshot-update` 整条命令没有锁门，`reboot*`、`shutdown`、`oem` 也没有。

第二，因为闸在 handler 内，锁态下「命令名不认识」这条分支仍然可达（`FAIL(Unrecognized command ...)`），可以用它去探名字空间而不会撞到锁门。这也意味着 userspace 侧没有「先验锁、后分派」的逻辑，与 bootloader 侧「闸在分派前」不同。

## 9. 小米 delta 与 HAL 服务

### 9.1 编译单元清单与 stock 一致

符号表里的源文件串只出现这些：`system/core/fastboot/device/{commands,fastboot_device,flashing,main,tcp_client,usb,usb_client,usb_iouring,utility,variables}.cpp`，加 libsnapshot、libfstab、liblp、libsparse。没有多出来的 `.cpp`，也就是说小米没有往 fastbootd 里加源文件。

日志宏里嵌的 AOSP 行号也是连续的：`fastboot_device.cpp:213`（`Couldn't read command`）、`usb_client.cpp:0xc4/0xca/0xd0/0xd6/0xdf/0xe5/0xfb/0x109`、`usb.cpp:0xe8/0xef/0xf6`、`commands.cpp:0x113`、`flashing.cpp:0x55/0x61/0x68/0x7e/0x8b`。如果小米改过这些文件，行号会错位。

属性面同样干净：全部是 AOSP 会用到的（`ro.boot.verifiedbootstate`、`fastbootd.protocol`、`sys.usb.ffs.*`、`ro.system.build.type`、`ro.boot.dynamic_partitions`、`ro.treble.enabled`…），没有 `ro.miui.*`、`persist.vendor.*`、`ro.xring.*` 这类厂商串。

### 9.2 HAL 服务功能清单

`C:\Repos\xiaomi-root\.scratch\recovery-ramdisk\system\bin\hw\android.hardware.fastboot-service.example_recovery`，52,600 B，`.text` 只有 0x18d8 字节。它注册的是 AIDL 服务 `android.hardware.fastboot.IFastboot/default`（`system/etc/vintf/manifest/android.hardware.fastboot-service.example.xml`，`system/etc/init/android.hardware.fastboot-service.example_recovery.rc` 里 `service vendor.fastboot-default`），实现是 AOSP 的 `hardware/interfaces/fastboot/aidl/default` 机器。

| 方法 | 地址 | 行为 |
| --- | --- | --- |
| `getVariant(string* out)` | `0x4678` | `*out = "NA"`，返回 ok |
| `getOffModeChargeState(bool* out)` | `0x46c8` | `*out = false`，返回 ok |
| `getBatteryVoltageFlashingThreshold(int* out)` | `0x46f0` | `*out = 0`，返回 ok |
| `getPartitionType(string name, string* out)` | `0x4378` | `ReadDefaultFstab` + `GetEntryForMountPoint`；失败文案 `Invalid partition name` / `Failed to read default fstab` |
| `doOemCommand(string cmd, string* out)` | `0x4604` | 恒失败：非空 `(-7, "Command not supported in default implementation")`，空 `(-3, "Invalid command")` |
| `doOemSpecificErase()` | `0x4718` | 恒 `-7 "Command not supported in default implementation"` |

导入只有 binder ndk、`AServiceManager_addService`、base logging、fs_mgr，没有任何厂商库。**oem 名字空间在这台设备的 userspace 侧为空，这一条从两个方向都成立**：调用方只有一条通路且被 stub 挡住，被调方没有任何实现。

fastbootd 侧的调用点（`FastbootShim` 类在 `0xbacf0` 起：`getPartitionType@0xbacf0`、`doOemCommand@0xbae68`、`getVariant@0xbb004`、`getOffModeChargeState@0xbb150`、`getBatteryVoltageFlashingThreshold@0xbb280`、`doOemSpecificErase@0xbb3b0`）：

| fastbootd 侧使用点 | 走哪个 HAL 方法 | 幂等 |
| --- | --- | --- |
| `getvar variant` | `getVariant` | 是 |
| `getvar off-mode-charge` | `getOffModeChargeState` | 是 |
| `getvar partition-type:<p>` | `getPartitionType` | 是 |
| `flash` 前的电量检查 | `getBatteryVoltageFlashingThreshold` | 是 |
| `oem <cmd>` | `doOemCommand` | 恒失败 |
| `erase userdata` / `flash userdata` 之后 | `doOemSpecificErase` | 恒 `-7` |

`OemPostWipeData@0xa1804` 是 `doOemSpecificErase` 的调用者，它按 AStatus 的异常码分支：`-7` 静默忽略，`-8` 把 description 当 FAIL 发出去。所以 `erase userdata`（解锁态）会真正执行 `PostWipeData()` 然后打一次恒 `-7` 的 HAL 调用，用户看不到任何东西。

### 9.3 唯一的异常常量：`oem postwipedata userdata`

`OemCmdHandler` 里对 25 字节命令 `"oem postwipedata userdata"` 的硬编码 FAIL 是这段代码里唯一说不清出处的地方。它与 HAL 的 `doOemSpecificErase` 语义上重复（同一个动作，两种叫法），像是从更早的实现里留下来的兼容分支。判断它是 AOSP 原样还是小米改动，需要 AOSP 源码比对，本次环境无网络取不到。【未裁决】`fastbootd@0xa23c4` 里这条分支的判定是长度等于 25 加逐字节比较，没有其它条件。

另一种可能是它来自 AOSP 里 `fastboot oem postwipedata` 的历史路径（`commands.cpp` 曾有 post-wipe-data 的 oem 别名）。无论哪一种，行为都是失败，不影响可探面。

## 10. 用这份分析去探 bootloader 侧

userspace 与 bootloader 是两套名字空间，但两边的形状来自同一份 AOSP 血统，可以当作字表来用。

1. 18 条动词是低风险的探测起点：`getvar`、`download`、`flash`、`erase`、`set_active`、`oem`、`reboot*`、`shutdown`、`*-logical-partition`、`update-super`、`gsi`、`snapshot-update`、`fetch`。bootloader 侧大概率只有其中一个子集，其余的回复会是 `unknown command` 或 `FAILED`。
2. `oem` 是 bootloader 侧唯一可能有实体实现的分支。userspace 这边保留了一个 `oem postwipedata userdata` 的特判，说明某处代码仍按 `oem <动词> <参数>` 的旧约定生成命令。【推断】可以把它当作 bootloader 侧 oem 动词的候选名去试，同时试 AOSP 与高通/HTC 血统里的常见集合。
3. `getvar` 的 38 个名字在 bootloader 侧是另一份实现，但名字空间高度重合（`version-bootloader`、`serialno`、`secure`、`unlocked`、`slot-count`、`current-slot`、`partition-size:*`、`has-slot:*` 几乎必然存在）。锁态下 `getvar` 不走锁门，是安全的批量探测面。
4. 判定「这个 getvar 是用户态回答的还是 bootloader 回答的」有个简单办法：`getvar max-fetch-size` 在本机用户态恒 FAIL，`getvar variant` 用户态恒 `NA`。在 bootloader 侧拿到不同答案，就说明命令落到了另一套代码。

## 11. 未裁决与后续

| 项 | 状态 | 卡在哪 |
| --- | --- | --- |
| `oem postwipedata userdata` 是否 AOSP 原有 | 【未裁决】 | 需要 AOSP 15 `system/core/fastboot/device/commands.cpp` 原文，本机无网络 |
| 115 条 `partition-size` 的准确构成 | 【推断】 | 反编译只给枚举口径（`/dev/block/by-name` 块设备 + 逻辑分区），逐条名单要在真机上 `fastboot getvar all` 抓全 |
| 排空 IN 端点能否免重启解除 wedge | 【推断】 | 需要在楔死状态下跑一个裸 bulk IN 读循环，尚未验证 |
| `getvar dmesg` 输出的内容范围 | 【未裁决】 | 锁态直接 FAIL，解锁态才有 `popen("/system/bin/dmesg")`，本次未采集 |
| getvar 名称与 handler 的逐条配对 | 【推断】 | 38 条 handler 与名字的对应按 AOSP 语义配对，名字字面量由立即数还原（部分被编译器改写成交错 store），未做运行期逐条回读验证 |
