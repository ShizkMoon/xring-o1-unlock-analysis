# 8e5-unlock 工程 ABL 与解锁 payload 反编译

本文件分析小米社区解锁工具 `8e5-unlock`（作者酷安 @Kernix）的三个二进制：工程版 ABL、写入 `efisp` 的 EFI payload、以及 `LD_PRELOAD` 用的提权库。三个工件全部来自 `C:\Repos\xiaomi-root\common\_dl\v2\`。

先说适用机型：这五个 `*_abl.elf`（pudding / pandora / nezha / popsicle / myron）是骁龙 8 Elite Gen 5（SM8850）机型的 ABL，**不是玄戒 O1**。镜像里的构建路径、Qualcomm EDK2 目录树、`gEfiChipInfoProtocolGuid`、SCM/TZ 调用都指向高通平台。把它们当成「同为玄戒 O1 所以能移植」是错的，§10 按这个前提重写。

地址约定：ABL 的 PE32+ 映像基址为 0，所以下文 `abl@0xNNNNN` 同时是 RVA、`LinuxLoader.efi` 文件偏移和 Ghidra 显示地址。`llu@0xNNN` 同理（`linuxloader_unlock.efi`）。`so@0xNNNNN` 是 `preload-8e5-Ennea.so` 的文件偏移，Ghidra 里要加 `0x100000`。字符串用 `str@0xNNNNN`。

## 0. 结论

1. **解锁不是 `fastboot oem unlock` 走通的。** 工程 ABL 里的 `oem unlock`（`abl@0x5e068`）仍然要求一个 MiToken：它 `LocateProtocol` GUID `0c00a314-11a1-4d7a-a5c8-70bd5f88e7df`，取 token、验签，失败就打 `Error Verify Token` 并停机。这套 ABL 自己没有实现该 protocol，GUID 在整份镜像里只出现一次（作为 Locate 参数，`abl@0xcb364`）。bat 脚本也从未调用 `oem unlock`。
2. **真正生效的是 `efisp` 里的 EFI 应用在开机早期被免验签加载执行。** ABL 的函数 `abl@0x56b8` 打开 `efisp` 分区、把内容读进内存，然后用 `gBS->LoadImage(BootPolicy=FALSE, ...)`（`blr` 在 `abl@0x1667c`，取 `[gBS+0xC8]`）加载，成功后 `gBS->StartImage`（`blr` 在 `abl@0x16e4c`，取 `[gBS+0xD0]`）。这条路径不经过 `LoadImageAndAuth` / `LoadImageAndAuthVB2`；镜像里另有两个自制 no-auth 包装的名字串 `LoadImageNoAuthWrapper`（`str@0x703d4`）和 `LoadBootImageNoAuth`（`str@0x6daeb`）。
3. **payload 干的事是把验签状态块里的两个字节改成 1 再写回。** `linuxloader_unlock.efi` 的构建路径是 `QcomPkg/QcomTestPkg/VbRwStateApp`，即 Qualcomm 的 `VbRwStateApp`。它 `LocateProtocol` GUID `8e5eff91-21b6-47d3-af2b-c15a01e020ec`（`llu@0x8068`），先 `VBRwDeviceState(op=0, buf, 0xD10)` 读 3344 字节配置，把 `buf[0x0D]=1`、`buf[0x0E]=1`（`llu@0x11398`、`llu@0x113A0`），再 `VBRwDeviceState(op=1, buf, 0xD10)` 写回（`llu@0x113C0`）。
4. **ABL 的 `oem unlock` 与这个 payload 写的是同一块状态。** ABL 的 `SetDeviceUnlock`（`abl@0x259e0`）改的是全局 VB 配置缓冲（`abl@0xd5b38`）偏移 `0x0D` / `0x0E` 两个字节（`abl@0x25cc8` 的 `strb w0,[x1,0xd]`、`abl@0x25d44` 的 `strb w0,[x1,0xe]`），然后经同一个 VB protocol 的 `vtable+8` 以 0xD10 为长度整块写回（`abl@0x1bb90`）。`oem device-info` 打印的 `Device unlocked:` / `Device critical unlocked:` 就来自这两个字节（`abl@0x5f570`，字符串 `str@0x6885f`、`str@0x7494c`）。
5. **ABL 只是把 payload 送进执行环境，验签状态由平台自己的 VerifiedBoot protocol 写入。** ABL 只以消费者身份出现（GUID 常量在 `abl@0xc5240` 只有一份，三处都是 Locate：`abl@0x1bb90`、`abl@0x1c1a8`、`abl@0x2fb94`，第三处失败时打 `Unable to locate VerifiedBoot Protocol`，`str@0x703ac`），没有找到 InstallProtocolInterface 一侧的实现。谁提供、写进 RPMB 还是别的存储，本次分析没有拿到提供方代码，标【未知】。
6. **`preload-8e5-Ennea.so` 是内核本地提权（LPE），不是解锁组件。** 符号表未剥离，299 项，构建路径写死为 `/Users/littlenine/Downloads/CVE-2026-43499-popsicle/source`，日志前缀 `[ennea] build path:`。手法是 futex 哈希桶碰撞泄漏内核基址（`kernelsnitch_*`）加 `pselect` 的 `fd_set` 拷贝做任意写，最后直接改自身 `task_struct` 的 cred 指针、把 SELinux 置 0，再释放内嵌 su。CVE 编号来自作者的构建目录名，未独立核实。
7. **对 jinghu 的移植性：全部依赖项都不成立。** jinghu 没有 `abl` 分区、没有 `efisp`/`esp`（98 个分区里没有该名字，`docs/02-bootchain/chain.md:171`），UEFI 走 `uefi_a`/`uefi_b` 的 `sec_` 容器 RSA-3072 验签。§10 列了缺失清单。

## 1. 工件与解包链

五个 ABL 全是 335,672 B，结构相同，只有载荷内容不同：

| 层 | 内容 | 证据 |
| --- | --- | --- |
| 外层 | ELF32 / ARM，`e_entry 0x9fa00000`，3 个 phdr，LOAD `@0x1000` 大小 `0x50000` RWE | `readelf -hW` |
| 尾部 | `0x51000` 起 `0xF38` 字节 Qualcomm ELF hash segment（`00 00 00 00 07 00 00 00 18 00 00 00`） | 十六进制 |
| FV | `0x1000` 起 UEFI FV，FS GUID `8c8ce578-8a3d-4f1c-9935-896185c32dd3`，`FvLength 0x50000`，`_FVH` 在 `0x1028` | `_FVH` + GUID |
| FFS | 单文件 GUID `9e21fd93-9c72-4c15-8c4b-e77f1db2d792`，type `0x0B`（FV image），size `0x4155A` | FV 解析 |
| Section | type `0x02` GUID 定义段，GUID `ee4e5898-3914-4259-9d6e-dc7bd79403cf`（LZMA），data offset `0x18` | 段头 |
| LZMA | props `0x5D`、字典 16 MiB、解压长度 1,085,640，数据从 `0x1085` 起 | `lzma` 裸流 |
| 内层 | 解压结果 = `fv_pandora.bin` 逐字节相同（md5 `2175e4fcdc968aa0d6a84768bcd61977`） | 校验 |
| PE | 内层 FV 里是 `LinuxLoader` 应用，PE32+ AArch64，`.text 0xC4000` `@0x1000`、`.data 0x43000` `@0xC5000`、`.reloc` `@0x108000`，entry `0x1A58` | `readelf`/PE 头 |

PE 头里的调试路径写得很清楚：`.../bootable/bootloader/edk2/out/abl-user/obj/ABL_OUT/Build/DEBUG_CLANG35/AARCH64`。这是一个 `abl-user` 变体的 DEBUG 构建，不是量产 release 构建。整份镜像的源码路径前缀是 `/home/work/mnt/miui_codes2/build_home_rom-odm-merged/kernel_platform/...`，即小米内部 bazel 构建树。

五个变体的差异不是「只改设备名」：解压后逐字节比较，pandora 对 myron 有 584,485 字节不同，对 nezha 586,542，对 pudding 575,983，对 popsicle 90,062。载荷里能读到的设备标识串是 `pudding,pandora,popsicle,end` 和单独的 `pandora`，myron / nezha 则是 `myron,end` / `nezha,end`。同名函数在不同变体里地址会漂移，跨机型套地址不可行。

## 2. `fv_pandora.bin` 与 `pandora_cert.der`

`fv_pandora.bin` 不是新格式，它就是上面的 LZMA 解压结果（与 `pandora_fv_raw.bin` md5 相同）。结构：

| 偏移 | 内容 |
| --- | --- |
| `0x00` | 8 字节厂商前缀 `04 00 00 19 C4 90 10 17`，字段含义未能确定 |
| `0x08` | UEFI FV 头：ZeroVector 16 字节全 0，FS GUID `8c8ce578-...`，`FvLength 0x1090C0`，`_FVH`，attributes `0x3FEFF`，HeaderLength `0x48`，ExtHeaderOffset `0x60` |
| `0x80` | 单 FFS 应用，GUID `59d536f5-9f45-fa48-8bbc-43b554ecae8d`，type `0x09`（APPLICATION），size `0x109038`，state `0xF8` |
| `0x98` | UI 段 `0x15`，UTF-16 `LinuxLoader` |
| `0xB8` | PE32 段 `0x10`，size `0x109004`，内容就是 §1 里那个 1 MB 的 `LinuxLoader.efi` |

所以「头 `78 E5` 疑似 zlib 但解不开」的原因很简单：那 4 个字节是 FS GUID `8c8ce578-...` 的小端表示 `78 E5 8C 8C`，不是 zlib 头。真正的压缩在外层 ELF 的 LZMA 段里。

`pandora_cert.der` 与这个 FV 没有绑定关系。证书是 X.509，subject `CN=Xiaomi Third-level Cert, O=SecToolsV2, C=CN`，issuer `CN=Generated Xiaomi Attestation CA, O=SecToolsV2`，ECDSA P-384 / SHA-384，serial `01`，有效期 2025-03-14 到 2045-03-09。FV 文件在 `FvLength` 处正好结束（`0x08 + 0x1090C0 = 0x1090C8` = 文件长度），尾部没有签名块，也没有证书记录。它更像是工具侧做设备/账号认证用的材料，而不是 ABL 的签名证书【推断】。

## 3. 工程 ABL 的命令面

命令表在 `.data` 的 `0xcac08`，每项 16 字节 `{char *name; void (*handler)()}`，共 37 条：

| # | 名字 | handler | # | 名字 | handler |
| --- | --- | --- | --- | --- | --- |
| 1 | `flash:` | `0x5b6bc` | 20 | `oem poweroff` | `0x5f958` |
| 2 | `erase:` | `0x5d9b0` | 21 | `oem getguid` | `0x5f9ac` |
| 3 | `set_active` | `0x59eb4` | 22 | `oem edl` | `0x5fad4` |
| 4 | `flashing get_unlock_ability` | `0x5e000` | 23 | `oem dm-verity-enforcing` | `0x5fc64` |
| 5 | `oem unlock` | `0x5e068` | 24 | `oem lkmsg` | `0x5fd0c` |
| 6 | `oem lock` | `0x5e284` | 25 | `oem lpmsg` | `0x5fda4` |
| 7 | `oem catrb` | `0x5e31c` | 26 | `oem uefilog` | `0x5fe3c` |
| 8 | `boot` | `0x5e8e0` | 27 | `continue` | `0x5ff94` |
| 9 | `oem enable-charger-screen` | `0x5eab0` | 28 | `reboot` | `0x60048` |
| 10 | `oem disable-charger-screen` | `0x5eb28` | 29 | `oem uart-enable` | `0x600a8` |
| 11 | `oem off-mode-charge` | `0x5eba0` | 30 | `reboot-bootloader` | `0x602f0` |
| 12 | `oem select-display-panel` | `0x5ed4c` | 31 | `getvar:` | `0x60350` |
| 13 | `oem set-hw-fence-value` | `0x5f0a0` | 32 | `download:` | `0x60690` |
| 14 | `oem set-display-op-mode` | `0x5f23c` | 33 | `oem audio-framework` | `0x60994` |
| 15 | `oem set-gpu-preemption` | `0x5f3d4` | 34 | `oem idmgr-get-token` | `0x60a14` |
| 16 | `oem device-info` | `0x5f570` | 35 | `oem idmgr-set-auth-token` | `0x60c64` |
| 17 | `oem hwid` | `0x5f6b8` | 36 | `oem idmgr-check-auth-token` | `0x60fa4` |
| 18 | `oem ramdump` | `0x5f780` | 37 | `oem shouhoujiance` | `0x61024` |
| 19 | `oem fbreason` | `0x5f8b4` | | | |

表在 `0xcae58` 之后转为其他数据（`none` / `snapshotted` / `cancelled` 等 boot 状态串），不是命令项。

值得单独记的几条：

- `oem catrb`（`0x5e31c`）出现在标准 Qualcomm 表里没有的位置，语义是读 rollback index，属于小米加的诊断命令【推断】。
- `oem shouhoujiance`（售后检测，`0x61024`）读 blackbox 分区的 boot fail 记录：`CmdGetBootFail start`、`[boot_fail] get blackbox partion info error`，再按分区头里的 offset 读 `0xa00000` 字节。
- `oem idmgr-*` 三件套是 MiDeviceIdManager 协议：`get-token`（`0x60a14`）拿 CPUID 和 product 走 TEE 生成 token 并 hex 打印；`set-auth-token`（`0x60c64`）把 64 字节 auth token 从 hex 解出、`IMiDeviceIdManager_installAuthToken` 后立刻 `CheckIdMgrAuthToken`；`check-auth-token`（`0x60fa4`）只查。
- `oem lkmsg` / `oem lpmsg` / `oem uefilog` / `oem fbreason` 都是把上一次崩溃/日志读出来，属于产线诊断面。

`fastboot` 协议的基础面（`download:`、`flash:`、`erase:`、`getvar:`、`reboot`、`reboot-bootloader`、`continue`、`boot`）与上游 QcomModulePkg 一致，没有额外裁剪。`boot` 在锁定态会被拒：`Fastboot boot command is not available in locked device`（`str@0x65cce`）。

## 4. getvar 面

`getvar:` 的处理函数是 `abl@0x60350`。变量名不是静态表，而是运行期注册的双向链表（头在 `abl@0x106368`，文件里为 0，init 期填充），匹配在函数里内联做字符串比较，`partition-` 前缀和 `:` 后缀单独处理。所以只能从字符串面枚举，实测存在的键：

| 键 | 字符串地址 | 键 | 字符串地址 |
| --- | --- | --- | --- |
| `version-bootloader` | `0x6f163` | `slot-count` | `0x65298` |
| `version-baseband` | `0x7c3b2` | `current-slot` | `0x66903` |
| `product` | `0x7572f` | `slot-suffixes` | `0x7aae6` |
| `serialno` | `0x6ad5e` | `has-slot` | `0x65ca9` |
| `secure` | `0x6935a` | `partition-size:` | `0x6a036` |
| `unlocked` | `0x7e5a6` | `is-userspace` | `0x78ea3` |
| `off-mode-charge` | `0x6796d` | `hw-revision` | `0x72640` |
| `battery-voltage` | `0x66881` | `cpuid` | `0x6f176` |
| `max-download-size` | `0x73dd8` | `variant` | `0x6d42d` |
| `token` | `0x67992` | `has-slot:boot` | `0x70c8c` |

`partition-size:system`（`0x72696`）说明 `partition-*` 家族按名字动态拼。`hwid.build_adc=`（`0x653c6`）与 `hwid.project_adc=`（`0x6ca2f`）是小米加的 ADC 通道读数，配合 `oem hwid` 使用。

## 5. `oem unlock` / `oem lock` 与验签状态

### 5.1 `oem unlock`（`0x5e068`）调用链

1. `LocateProtocol(0c00a314-11a1-4d7a-a5c8-70bd5f88e7df)`，失败打 `Error Locate MiToken Protocol: %r`（`str@0x77216`）。
2. `vtable+8` 取 token 长度，打 `Token Length: %d`；再取 token 本体，失败打 `Error Get Token: %r`。
3. `vtable+0x10` 验签，失败打 `Error Verify Token: %r`，再走 `abl@0x1e2a4(2)` 的异常收尾。
4. 验签通过后连调两次 `SetDeviceUnlock`：`abl@0x259e0(0,1)` 与 `abl@0x259e0(1,1)`，分别对应 unlocked 与 critical unlocked。失败打 `Error Set Device Unlock: %r`（`str@0x6adb4`）或 `Error Set Device UnlockCritical: %r`（`str@0x6e19c`）。
5. 收尾调 `abl@0x1e574`、`abl@0x204a8` 等，最后 `abl@0x63a98`。

`oem lock`（`0x5e284`）走反向：先按当前槽调 `SetDeviceUnlock(slot,0)`，再调 `SetDeviceUnlock(1,0)`，失败串同上。

### 5.2 `SetDeviceUnlock`（`0x259e0`）写的是什么

- 两个缓存字节：`DAT_000d5b45`（unlocked，槽 0）、`DAT_000d5b46`（critical，槽 1）。相等时打 `Device is already : %a`（`str@0x670b8`）。
- 不等时走 `abl@0x25c94`（槽 0）/ `abl@0x25d10`（槽 1）：把新值写到全局 VB 配置缓冲 `abl@0xd5b38` 的偏移 `0x0D` / `0x0E`，然后调 `abl@0x1bb90(1, buf)`。
- `abl@0x1bb90` 再 `LocateProtocol(8e5eff91-21b6-47d3-af2b-c15a01e020ec)`，调 `vtable+8(This, 1, buf, 0xD10)`。反汇编在 `0x2bbf0` 处可见 `mov w3, 0xd10`。
- 紧接着 `abl@0x1c1a8` 对同一个 protocol 调 `vtable+0x30`（复位设备状态），失败打 `Error Reseting device state: %r`。
- 解锁转换时还会写一次 misc 的 BCB：拼 `boot-recovery`（`str@0x6af05`）与 `recovery\n--wipe_data\n--reason=MasterClearConfirm\n`（`--reason=MasterClearConfirm` 在 `str@0x670e5`），经 NandPartiGuid protocol 把 `misc` 解析成 GUID（`abl@0x1bc38`，失败串 `NandPartiGuid GenGuid failed with: %r`）后写入。这就是解锁必然清数据的原因。

结论：**状态载体是一块 0xD10 字节的 VerifiedBoot RW 配置，unlocked 在 `+0x0D`，critical unlocked 在 `+0x0E`。** ABL 与 payload 写的是同一块、同两个偏移。

### 5.3 状态怎么被消费

- `oem device-info`（`0x5f570`）依次打印 `Verity mode: %a`、`Device unlocked: %a`、`Device critical unlocked: %a`、`Charger screen enabled: %a`。
- 启动路径把这两个字节合成一对使用（`abl@0x2fb94` 里 `CONCAT11(DAT_000d5b46, DAT_000d5b45)`），并据此决定是否跳过 AVB：`State: Unlocked, AvbSlotVerify returned %a, continue boot`（`str@0x75be7`）、`Device is unlocked, Skipping boot verification`（`str@0x77a04`）。
- 未解锁态的告警串在 `str@0xc5afa`：`The boot loader is unlocked and software integrity cannot be guaranteed...`。

【未知】0xD10 块的持久化介质。写入经过 platform 的 VerifiedBoot protocol，ABL 自己不碰 RPMB；该 protocol 的提供方不在本镜像里，因此「写进 RPMB 还是 NV」本次没有代码证据。

## 6. `efisp` → GBL 的免验签执行路径

函数 `abl@0x56b8`（约 6 KB，反编译超时，以下按反汇编与字符串定位）：

| 步骤 | 证据 |
| --- | --- |
| 打开分区 `efisp` | `str@0x7e7e8`，引用点 `abl@0x5e6c`、`abl@0x5e98` |
| 取 BlockIO handle，失败打 `EFISP: GetBlkIOHandles failed loading GBL: %r` | `str@0x7dce5`，引用 `abl@0x6060` |
| 分配缓冲，失败打 `EFISP: GBL partition buffer allocation failure` | `str@0x74a2c`，引用 `abl@0x6288` |
| 读入失败打 `EFISP: GBL partition buffer loading failed` | `str@0x6a213`，引用 `abl@0x5f40` |
| 判断缓冲区前 8 字节是否全 0，非 0 才继续 | `abl@0x1662c` 起的 `ldrb/cbz` 循环 |
| 打 `Loading GBL app`，`gBS->LoadImage(FALSE, gImageHandle, NULL, buf, size, &h)` | `str@0x7b97f` @`0x16644`；调用 `0x1667c`：`ldr x9,[x8,0x138]` 取 gBS，`ldr x9,[x9,0xc8]`，`blr x9` |
| 打 `Starting GBL app`，`gBS->StartImage(h, &exitDataSize, NULL)` | `str@0x6f2f8` @`0x16e28`；调用 `0x16e4c`：`ldr x8,[x8,0xd0]`，`blr x8` |

`BootPolicy=FALSE` 加上没有 `LoadImageAndAuth`，是这个机制的要点：efisp 里放什么就执行什么，执行者是拥有完整 Boot Services 的 EFI 应用，在 Android 起来之前。

镜像里有 `LoadImageNoAuthWrapper`（`str@0x703d4`）与 `LoadBootImageNoAuth`（`str@0x6daeb`，引用 `abl@0x249b8`）两个自制包装，说明小米在这个 ABL 变体里系统性地关掉了镜像验签，不止 efisp 一处。

## 7. `linuxloader_unlock.efi`（VbRwStateApp）

- 文件 40,960 B，PE32+ AArch64，entry `0x1000`，`.text 0x7000`，`.data 0x1000`，`.reloc 0x1000`。
- `entry`（`llu@0x1000`）先跑 `AutoGen` 构造链（`llu@0x1080`），再调 `llu@0x12a8` → `llu@0x12cc`，最后析构（`llu@0x1244`）。
- 主函数 `llu@0x12cc` 的四个动作：
  1. `LocateProtocol(8e5eff91-21b6-47d3-af2b-c15a01e020ec)`（GUID 在 `llu@0x8068`），失败打 `VbRwStateApp: LocateProtocol(VerifiedBoot) failed: %r`。
  2. `VBRwDeviceState(This, 0, buf=sp+0x38, 0xD10)`（`llu@0x11318` 到 `0x11368`，`ldr w3,[sp,0x24]` 即 0xD10）。
  3. `buf[0x0D]=1`、`buf[0x0E]=1`：`llu@0x11398` `strb w0,[sp,0x45]`、`llu@0x113A0` `strb w0,[sp,0x46]`，缓冲基址 `sp+0x38`。
  4. `VBRwDeviceState(This, 1, buf, 0xD10)`（`llu@0x113C0`），成功打 `VbRwStateApp: VBRwDeviceState(WRITE_CONFIG) success.`
- 没有 token、没有签名、没有用户交互。它不写分区、不改锁标志位以外的任何东西，也不擦 frp。bat 里的 `fastboot erase frp` 是另一件事。

这也解释了为什么它必须由 ABL 加载：protocol GUID 是 ABL/GBL 环境的私有接口，放到 Android 或别的 EFI 环境里 `LocateProtocol` 会失败。

## 8. `preload-8e5-Ennea.so`（CVE-2026-43499 提权）

- ELF64 AArch64，85,608 B，`DT_NEEDED libdl/libc`，`BIND_NOW`，`init_array` 3 项（`so@0x14800`、`so@0x14b68`、`so@0x143cc`）。
- 符号表完整，299 项，功能分区一眼可读：

| 组 | 关键符号 |
| --- | --- |
| 泄漏 | `kernelsnitch_setup` `0x103ac`、`kernelsnitch_find_collisions` `0x106d8`、`kernelsnitch_bruteforce` `0x10a38`、`__futex_hash` `0x10194`、`futex_hashsize` |
| KASLR | `slide_leak_kernel_base` `0x1325c`、`slide_read_stext` `0x12f84`、`kaslr_base` / `kaslr_slide` |
| 任意写 | `do_pselect_fake_lock_route` `0x13524`、`prepare_slide_pselect_fdsets` `0x1257c`、`set_pselect_write` `0x11668`、`pselect_custom_value` / `pselect_write_target` / `pselect_write_shape` |
| 堆喷 | `prepare_skb_payload` `0x11880`、`prepare_good_kernel_page` `0x11acc` |
| 提权 | `install_real_cred`（日志串 `install_cred_then_selinux_zero`）、`run_exploit` `0xf1dc` |
| 安装 | `install_embedded_su` `0x13fa0`、`embedded_su_start` `0x6050` 到 `embedded_su_end` `0x99e8`（14,728 B 内嵌 su） |

- 手法：先用 futex 哈希桶碰撞把内核指针泄漏出来（`kernelsnitch` 状态机：`KERNELSNITCH_INIT` → `COLLISIONS_FOUND` → `MM_FOUND`），再用 `pselect` 在栈上拷贝 `fd_set` 的过程构造 fake lock / fake task，拿任意写；然后把 `init_cred` / 自身 `real_cred` 写进当前任务，把 SELinux 状态清零并重载 policy（`/sys/fs/selinux/load`、`/sys/fs/selinux/enforce`），最后把内嵌 su 写到 `/apex/com.android.virt/bin/su` 与 `/data/local/tmp/su`，并 fork + `setns` 进 `adbd` 的 mount namespace 再写一次，让 `su` 在 adb shell 里可见。
- 目标常量写死四个内核地址：`0xffffffc0823eb810`、`0xffffffc0823a2400`、`0xffffffc082412a68`、`0xffffffc08267a5b8`，分别用于 `per_cpu_offset`、`init_task` 一类结构的定位。这些是 popsicle 那版内核的地址，换内核就全废。
- 运行期自检串：`direct-root-summary root=%d id=%d su=%d/%d daemon=%d selinux=%d->%d uid=%u euid=%u gid=%u egid=%u`，`/data/local/tmp/su_daemon.log`，`/data/local/tmp/temp_su.sock`。
- 构建路径 `/Users/littlenine/Downloads/CVE-2026-43499-popsicle/source` 与日志 `[ennea] build path: %s` 指向作者 littlenine（Ennea）与 CVE 编号。编号与漏洞归属未独立核实，标【未知】。

与解锁的关系：它是前置条件，不是解锁机制。bat 里 `LD_PRELOAD=... id` 触发构造器跑提权，随后 `su -c id` 验证；有了 root 才能 `dd` 写 `abl_a/abl_b/efisp`。

## 9. 与零售版 ABL 的差异（推断，无零售件对照）

手上没有同机型零售 ABL，无法做二进制 diff。从代码结构能指出的、明显带「工程/调试」标记的点：

1. 构建变体是 `abl-user` + `DEBUG_CLANG35`，带完整 assert 和 debug 打印。
2. 存在 `LoadImageNoAuthWrapper`、`LoadBootImageNoAuth` 两个 no-auth 包装，量产件通常走 `LoadImageAndAuth` / `LoadImageAndAuthVB2`（两者在本镜像里也都在，`str@0x64ba5`、`str@0x6cc7c`）。
3. 有一整条 `efisp` → GBL 的 `LoadImage/StartImage` 路径，且对 efisp 内容不做签名检查。
4. `oem` 面比公开的 QcomModulePkg 多出 `idmgr-*`、`hwid`、`shouhoujiance`、`lkmsg/lpmsg/uefilog/fbreason` 等小米私有命令。

第 2、3 条是否就是「工程版」与零售版的唯一差别，需要零售 `abl_a` dump 做对照才能定论【未知】。

## 10. 移植到 jinghu 的缺口

前提修正：这套机制属于骁龙 8E5（SM8850），jinghu 是玄戒 O1，两者 bootloader 不是同一套代码。逐项对照：

| 机制依赖 | 8E5 上的形态 | jinghu 上的状态 | 能否直接搬 |
| --- | --- | --- | --- |
| 可刷写的 ABL 槽 | `abl_a` / `abl_b`，root 下 `dd` 即可换 | 无 `abl` 分区；对应物是 `uefi_a` / `uefi_b`，各 6 MiB，内容为 `sec_` 容器，RSA-3072 PSS/SHA-256 验签，摘要钉在容器 `0x19C` | 否 |
| 早期可执行、免验签的口子 | `efisp` 分区里放 EFI 应用，ABL 用 `BootPolicy=FALSE` 加载 | 98 个分区里没有 `esp`/`efisp`/FAT 分区（`docs/02-bootchain/chain.md:171`）；UEFI 在 `uefi_a/b` 内，是否加载外部 EFI 应用无证据 | 否 |
| VerifiedBoot EFI protocol | GUID `8e5eff91-21b6-47d3-af2b-c15a01e020ec`，`VBRwDeviceState` 读写 0xD10 配置 | 玄戒 UEFI 是另一套代码；未发现同名 protocol | 未知，需在 `uefi_b` 里找等价物 |
| 状态布局 | `+0x0D` unlocked、`+0x0E` critical | jinghu 的锁判定是 RPMB 里找 token 加 AVB 结果（`docs/04-lock/lock-mechanism.md` §1），不是一块 0xD10 配置 | 否 |
| MiToken protocol | GUID `0c00a314-...`，`oem unlock` 的验签入口 | 玄戒侧有 MiToken 铸造仪式（`docs/04-lock/mitoken-ceremony.md`），协议形态未知 | 未知 |
| 内核提权件 | CVE-2026-43499，写死 popsicle 内核地址 | jinghu 内核 6.18.21-android17，地址与漏洞适用性都不同 | 否，需重写 |

能拿走的只有方法论，不是二进制：

1. 「在 Android 之前、用平台自己的先启动应用去写平台自己的验签状态」这个思路，比在 Android 里对抗 AVB 更靠近根。
2. 状态块两个字节的语义（unlocked / critical）与「解锁必清数据（写 misc BCB）」这套组合，是 Qualcomm 血统的通用形状，可在玄戒 UEFI 里找对应结构验证。
3. `VbRwStateApp` 这种「只读配置、改两位、写回」的最小 payload 形态，可以直接照抄成玄戒版，只要找到对应的 protocol。

另外一条旁证（来自外部情报，未经本仓库验证）：Ennea 本人 2026-12-02 向小米 SRC 提交了「玄戒 O1 BootROM 漏洞」，自评严重、审核中、90 天保密期，并称芯片级问题无法 OTA 修复。如果属实，玄戒的可行通道在 BootROM 层，而不是这条骁龙 ABL 路径。

## 11. 早期启动线索（顺带）

ABL 已经在 BootROM 之后，镜像里没有 BootROM 代码或漏洞面。能看到的相邻线索：

- 读 XBL 日志分区：`xbl_sc_logs`（`str@0x65158`）、`GetXblLogToPartition`、`WriteXblHardresetLog`、`[ddr_retraining] Exception`。
- 通过 SCM 调 TZ：`TZ_DUMP_SECURITY_ALLOWS_MEM_DUMP failed, Status = (0x%x)`（`str@0x64bb9`）、`UpdateRollbackSyscall`、`KeyMasterSetRotAndBootState: SetFuse (TZ_HLOS_TAMPER_NOTIFY_FUSE) fails!`（`str@0x65863`）、`TZ_UPDATE_ROLLBACK_VERSION_IF_A_B_PARTITION_FEATURE_ENABLED_ID failed`。
- 读 IMEM 判定启动设备类型：`SharedImemBootCfgVal`（`abl@0x1c7e0` 里 `(**(code**)(DAT_001063f0+0x48))(L"SharedImemBootCfgVal",...)`）。
- 芯片信息走 `gEfiChipInfoProtocolGuid`（`str@0x67d89`），DDR 走 `DDR Size:%d`、`ddr_gsort` 一类日志。

这些都只是「ABL 读谁的状态」，不构成对 BootROM 的利用面。

## 12. 证据与复现

中间产物在 `C:\Repos\xiaomi-root\.scratch\8e5-re\`：

| 文件 | 内容 |
| --- | --- |
| `fvparse.py` | FV/FFS/section 解析器 |
| `abl_payload.bin` | ELF 内 LZMA 解压结果，等于 `fv_pandora.bin` |
| `LinuxLoader.efi` | 从内层 FV 抽出的 1 MB ABL PE |
| `llu.efi` | `linuxloader_unlock.efi` 副本 |
| `cmdtable.txt` | `0xcabf8` 起逐 16 字节指针扫描结果 |
| `DumpAt.java` / `DumpStrings.java` / `DumpSym.java` | Ghidra headless 反编译脚本 |

复现命令：

```bash
python fvparse.py /c/Repos/xiaomi-root/common/_dl/fv_pandora.bin 8
python - <<'EOF'
import lzma,struct
d=open(r'C:/Repos/xiaomi-root/common/_dl/v2/unlockFolder/factoryABL/pandora_abl.elf','rb').read()
p=0x1078; props=d[p]; dic=struct.unpack_from('<I',d,p+1)[0]; unc=struct.unpack_from('<Q',d,p+5)[0]
f=[{'id':lzma.FILTER_LZMA1,'dict_size':dic,'lc':props%9,'lp':(props//9)%5,'pb':props//45}]
open('abl_payload.bin','wb').write(lzma.LZMADecompressor(lzma.FORMAT_RAW,filters=f).decompress(d[p+13:],max_length=unc))
EOF
```

Ghidra headless 参数（Windows 下先 `export MSYS2_ARG_CONV_EXCL='*'`，项目目录必须已存在）：

```bash
analyzeHeadless.bat <projdir> abl -import LinuxLoader.efi -scriptPath <scratch> -postScript DumpStrings.java
```
