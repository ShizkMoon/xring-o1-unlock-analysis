# 死路归档

本仓最有价值的一张表：每个已裁决的方向一行，写死因与证据指针。读它是为了不再重跑同一组实验。
术语：RPMB（Replay Protected Memory Block）、sfd（secure file descriptor，TEE 侧句柄）、TZPC（TrustZone Protection Controller）、NOC DEC（互连的非安全访问拒绝）、KAT（已知答案测试）。分级沿用 SPEC：实测证死、结构死、不可达。

## 1. 锁与 token

| 方向 | 死因 | 证据 |
| --- | --- | --- |
| token 在 RPMB region1 块 159 | region1 只有 16384 块，48494 只能是 region0 地址。更致命的是 UEFI 对 region0 数据区 [48494,48633] 的密文变化完全不敏感：Boot 303/304 内容差 240 字节，token 验证序列逐行相同 | `errata.md:8`、`jinghu-token-hmac-analysis.md:129` |
| 用 CardApp `0x8001` 把 token 种进 RPMB | 内容确实可控（改输入字节密文就变），但对象名固定 `rkp`、region0 限定。`rkp` 落 48460-48476，够不到 UEFI 读的窗口 | `errata.md:13` |
| 用 CardApp `0x0300` 越界写 TA 身体 | L 与 len 都来自攻击者自己的 memref，没有独立写原语，射程数学不可达。盖棺为 DoS 级 | `errata.md:60` |
| 找「任意数据进、MAC 出」的 RPMB oracle | CardApp 是本机唯一碰 RPMB 的 TA，65535 个 id 全扫只有 22 个分发，没有这种形状 | `jinghu-rpmb-key-oracle-hunt.md:10` |
| hrot `get_rk(0x7)` / `get_cpuid(0x2)` | 调用者只在 TEE 内，REE 侧 43 个客户端二进制 `hrot` 零命中。日志还写明 `rk is already initialized`，按 type 缓存，没有「换输入拿新密钥」的接口 | `jinghu-xrse-deepdive.md:271` |
| 从 XRSE 侧全量读 efuse | BL31 只放 12 个字段，TA 的 `0x20` 只多给 16 字节 SOCID。同一个接口装不下字段号 | `jinghu-xrse-deepdive.md:314` |
| MiToken 伪造签名（Bleichenbacher 立方根、规范 PKCS#1 v1.5） | e = 65537 严格验签，`s^e mod N` 对攻击者伪随机，所有输入落在同一分支 `ret = 5`。立方根构造实测 291 µs、与全零无区别 | `errata.md:16`、`jinghu-mitoken-oracle.md:145` |
| 用非 256 长度绕过容器闸 | 闸门是精确 `len == 256`：255 与 257 夹死边界，384 复测 3 次、512 复测 1 次全是 `ret = 2` | `jinghu-uefi-ceremony-fuzz.md:100` |
| 从文本参数通道送签名 | 65 字节命令照收不误，但这条通道送不进 256 字节，永远停在闸门外 | `jinghu-mitoken-oracle.md:112` |
| 从 `misc`/`frp`/`nvdata`/`persist` 找锁语义 | 96 个文件加 36 字节 frp 加全部分区名，没有 lock/unlock/secboot/oem 任何一个键 | `jinghu-lockstate-analysis.md:20` |
| 逆 `rom_ext` 找判锁逻辑 | dump 里 `rom_ext_a/b` 与 `auth_cert_a/b` 全零，读不到内容。同 LUN 的 `xloader`（LBA 3）与 `xrse`（LBA 4）反而读得出 | `jinghu-lockstate-analysis.md:111` |

## 2. 密钥与持久存储

| 方向 | 死因 | 证据 |
| --- | --- | --- |
| RPMB key 在明文 flash | 24 个明文分区、1.11 GiB、2142 万候选窗口、2.71 亿次 HMAC/HASH 求值，对 4 个真 KAT 零命中。四种派生形态同样零命中 | `errata.md:47` |
| RPMB key 在 DRAM 或保留区 | 11,525.7 MiB 系统内存加 108 MiB UEFI 窗，11 种 MAC 拼法零命中；72.0 MiB 保留区零命中 | `jinghu-token-hmac-analysis.md:349` |
| 容器解密 key 在 DRAM | 11,429.7 MiB 加 72.0 MiB 保留区，26 个容器样本、每样本 5 到 10 个解密假设、32 与 16 字节两种 key 长度，零命中 | `jinghu-container-key-scan.md:5` |
| 「找 key」这个方向整体 | 三组扫描零命中合起来只支持一个结论：key 不以原始形态存在于任何 AP 可读存储 | `errata.md:50` |
| 从 NV 里找锁开关 | `nvmem` 8 区 192 条目，差异只有库仑计校准、一个单字节计数器 `0x1b`→`0x01`、item 43 的 20 字节高熵 blob（等于 efuse DIE_ID 前 8 字节，芯片绑定） | `jinghu-nv-attack-surface.md:14` |
| 往 NV item40 写 `0x1b` 改行为 | `0x1b`→`0x01` 的改动在出厂期就由外部工具写进了 primary 与 backup，绕过 key 逻辑。T1 复现持久化成功，UEFI 日志、fastboot、USB、`getprop` 全部无变化 | `jinghu-nv-experiments.md:9` |
| 用 NV item6 的 `'1'` 当开关 | T3 改成 `'0'` 无任何可观测变化，没有内核读者 | `jinghu-nv-experiments.md:11` |

## 3. 协处理器

| 方向 | 死因 | 证据 |
| --- | --- | --- |
| VDSP 代码越界读 TEE carveout、RPMB/UFS 控制器、外设寄存器 | 15 个目标地址全部被 SMMU `event 0x10` 挡住。DSP 的内存视野恰好等于驱动给它建的 stage-1 映射，一个字节不多 | `jinghu-vdsp-verdict.md:8` |
| VDSP 算子通道（`XRP_IOCTL_ENQUEUE`） | `vdsp_message_dispatch` 对所有 `cmd_type` 走 `VDSP_ERROR_CMD_TYPE`，包括小米自家 `libVDSPRuntime.so` 的 `0x41`，没有一条任务进算子 | `jinghu-vdsp-firewall-verdict.md:6` |
| 用旧报告的 VDSP 钩点 `0x500002B1` | 探针证明不执行。实际链路是 `0x000 → 0x284 → 0x1DA → 0x1F0 → 0x227 → 0x252`，`0x0F8` 与 `0x290`-`0x2B0` 也不执行 | `jinghu-vdsp-verdict.md:56` |
| NS 直接 invoke xrisp TA 的 cmd 7/8 | 16 个 CA 路径 × 9 个 login 取值全被拒，返回 `0xffff0001`，其中包含生产环境真实的相机 provider。三个对照组排除了工具链问题 | `jinghu-xrisp-injection.md:156` |
| `/dev/xvp_boot` 作为装载入口 | 该 misc 设备从未注册，模块内 `misc_register` 计数 0 | `jinghu-coprocessor-surface.md:130` |
| lpctrl / xspm / xsps / sensorhub / adsp 运行时装载 | 五个核里没有一个有 `request_firmware`：lpctrl 只有 DFX、xspm 与 xsps 无驱动、sensorhub 只有电源状态机、adsp 只写中断锁 | `jinghu-coprocessor-surface.md:50` |
| 用 XHEE 运行时 RECLAIM 剥掉 TEE carveout 的启动保护 | boot 保护层独立编程，运行时 API 剥不动：LEND 受理，读取仍死在 NOC DEC | `errata.md:42` |
| 从 pvmfw 逃逸到 hyp | pvmfw 是 pKVM 的 EL1 客户机，不建也不持有 stage-2（148,013 条指令里 `vttbr_el2`/`vtcr_el2`/`hcr_el2`/`vsttbr_el2` 零命中）。EL1 改不了 VTTBR/VTCR | `jinghu-pvmfw-audit.md:9` |
| 直接读 LP SRAM（`0x0`-`0x200000`） | 权限级拦截三重封死：AP 三种 cache 属性映射全建立但读全 `-14`，VDSP 读两次直接死亡，互连属性也不放行 | `errata.md:39` |

## 4. 启动链

| 方向 | 死因 | 证据 |
| --- | --- | --- |
| 注入 `0x64` reason 码造下载模式 | 注入值全被消毒成 `soft=0xFF`，`bootmode` 恒为 normal。当年「55 秒停留」是高频重启循环的稳定性噪音 | `errata.md:26` |
| 用 `esp` 分区塞未校验内容 | `esp` 是 O3（lhasa）的事，jinghu（O1）没有这个分区 | `errata.md:29` |
| 用 Flash64 走 fdt/bootrom 下载通道 | Flash64 逆向实证无 FA5F/fdt 帧协议，它的 O1 支持是 fastboot 加 UFS 的通用通道 | `errata.md:31` |
| BootROM 阶段抢 USB 枚举 | 两次完整开机，USB 零枚举直到 Android ADB 出现。正常 boot 不开 USB 控制器 | `errata.md:34` |
| 拿「Dyn Part Table」「Dynamic_Loadable Num=12」当启动参数线索 | 这两行从未存在。101 个日志文件字节级扫描零命中，条目来自早期压缩摘要的幻觉 | `errata.md:20` |
| 暴破 fastboot `oem` 动词 | 63 条探针里只有 `oem device-info` 放行，其余全部 `fb lock: true, operation not permitted`，连只读的 `oem info` 也不例外 | `jinghu-mitoken-oracle.md:170` |
| BootROM EL1 物理读（42 个地址） | 一套读法全灭。低 2 MiB `rsv_mem_zero`（4 点）、XRSE 区（5 点）、LPCTRL 区（3 点）、xsps/bl31/isp_aoc 等安全区全 `-EFAULT`，是 pKVM stage-2 的拒；`0x35680000`（TEEOS 起点）、`0xf0000000`、`0xfe000000`、`0xfff00000`、`0xffff0000` 回 SError，是互联解码到从设备后被防火墙拒。WB 换 WC 后判定无一改变，排除属性不匹配。可读的非 RAM 区 6 处没有一处是掩膜 ROM（`0xbe000000` 是协处理器镜像加自描述表，其余是传感器共享内存、加密块、UFS 参数块、擦除态填充，再加一页不可信的 GICD 读数）。代价 13 次 oops，探 `0xf0200000`（arteris-noc）时 adb 失联、设备重启、root 丢失 | `C:/Repos/xiaomi-root/jinghu-dump/2026-11-30/bootrom/bootrom-probe-report.md:57`、`:179` |

## 5. 内核与服务

| 方向 | 死因 | 证据 |
| --- | --- | --- |
| 内核 CVE A：`hpc-rpmsg` 的 IOVA 长度分叉 | idle 手机上 `open()` 直接 `ENODEV`，`xrisp-rproc` 是 `offline`，`/sys/bus/rpmsg/devices/` 空。节点 dev_t 实际是 10,290，源码值与设备不符 | `jinghu-kernel-cve-verification.md:14` |
| 内核 CVE B：`xrisp_cdm` 的 `size=0` | 一发即 oops 已确认，但只到进程 SIGSEGV、内核存活，没有提权原语。CVSS 4.7，单打开者 | `jinghu-kernel-cve-verification.md:52` |
| 内核 CVE C：`slot_bootable` 整字写 | 需 root，节点 0600，读侧实测 `EACCES`，写侧只有源码结论。CVSS 5.3 | `jinghu-kernel-cve-verification.md:96` |
| 把 BL31 共享区缓冲内容当指针（AP→BL31 任意读） | 全枚举 6 个模块 7 个调用点，缓冲全是定长记录或固定头部，没有一处含指针。参数语义是 `(index, len, type)`，x1 是下标不是地址 | `errata.md:44` |
| 用 `0xc3002axx` 当 XRSE FUZZ 转发组 | 331 个模块、两个独立扫描器零命中，这组只活在 OSS 头文件与静态推断里 | `errata.md:46` |
| XRSE TA 的 `0x14/0x15` 当多镜像三段式 | 出货 `.ko` 的验签白名单是 `0x10`-`0x13`，`0x14/0x15` 走 `printk "cmd:%d not supported!"`。旧证据无效：空参数对任何命令都回 BAD_PARAMETERS | `errata.md:56` |
| XRSE TA 里的 DICE 命令 `0x5A/0xA5/0x3C/0xC3` | 四条全部返回 `0xa5b0ca32`（未知命令），不在此 TA | `errata.md:58` |
| 靠 8 位功能号谱系找 XRSE TA 的数据出口 | 入口可达且无白名单，但 fbe TA 上 256 次 invoke 全部 `origin=4`、返回同一个 `0xffff0006`，没有一次 dirty=1 | `jinghu-xrsinv-wave2-results.md:12` |
| secmem 字面链：注册窗口盖 carveout 触发 unprotect | unprotect 命令只收一个 sfd，heapinfo 的 `0x1000000` 不产生 sfd，窗口与 FREE 之间缺一个句柄 | `jinghu-secmem-unprotect-analysis.md:327` |
| `mqsas` 的 `runCommand` | uid 2000（shell）被硬拒：`Command not allowed for shell user` | `jinghu-mqsas-interface.md:81` |

## 6. 方法论

| 方向 | 死因 | 证据 |
| --- | --- | --- |
| 把压缩摘要当事实源 | 摘要会产生「具体但不可复现」的条目（第 4 节第 5 行就是实例）。报告级文件必须字节级可复扫，摘要只当索引 | `errata.md:69` |
| 认为 RPMB 写实验低风险 | 2026-12-03 实际把机器写进 bootloop，`wipe data` 才恢复。红线：先快照，keymint/Micrtk/启动链对象永不测写 | `errata.md:71` |

## 7. 复活条件

死路是按当前证据封的，三类新事实会重开：

- 一台**解锁过**的同型机：token 位置、`RpmbGetHmac(159)` 的语义、UEFI 判锁代码三件事同时可解，第 1 节前两行随之重开。
- 一份 **BL31 或 XRSE 明文**：TZPC 基址、`0xc3002701` 的形状、shmem 尾 2 KiB 的归属、`x1>=2` 复位的归因一次解决。注意：从本机 DRAM 捡拾这条路 2026-12-03 已证死（九区 NS 全封，见 `errata.md` 第 24 条），只剩外部样本（泄露、同型机、固件解包）。
- 一次**固件上线**让 `xrisp-rproc` 不再 `offline`：内核 CVE A 从死节点变成可打，`/sys/bus/rpmsg` 才有设备。

## 8. 未解决

| 线 | 状态 | 下一步 |
| --- | --- | --- |
| BL31 共享区尾 2 KiB（`0x42c7f800`） | 活着，4 次采样一致，AP 可改 | 写它再看 BL31 行为，或从 BL31 明文确认归属 |
| FF-A FID 空间 `0x8xxx_xxxx` | 空白，下发 0 条 | 一批 `arm_smccc_smc` 探针 |
| TZPC 基址（`0xEC000000` 或 `0xE0000000`） | 两个候选无证据二选一 | 发一次 `0xc3001900` 带 `(4,0x3c,0xa5)` 看 `a0` 与 XRSE 日志 |
| secmem 修正链与 F5/F6 矛盾 | 需实验 | 自有页上的完整 ALLOC→FREE 往返，几何与 type/case 重做 |
| `0xc3002701 XRSE_FUZZ` | 零参数回 0，形状未知 | 需 XRSE 明文或一条可恢复的加载链 |
| `mqsas` 的 `readFile`（code 8） | 活着，以 root 读，SELinux 放行 | 枚举可读路径，确认服务端 `/system_ext/bin/hypsys_system` 的权限边界 |
| `bl31_efuse_read` 是否对 NS 放行 | 未测 | 用户态触发一次驱动自己的路径，看返回值形状 |
