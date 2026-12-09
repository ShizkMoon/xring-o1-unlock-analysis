# 战役全景：目标、方法、战线与时间线

这份文档写给第一次打开本仓的人。读完它应当能在十分钟内回答四个问题：我们要拿到什么、为什么这么难、现在卡在哪、下一步该做什么。

术语：BL（bootloader）；AVB（Android Verified Boot，校验启动链与 `vbmeta`）；RPMB（Replay Protected Memory Block，UFS 里的带计数器防重放存储区，读写都要 HMAC）；MiToken（小米 fastboot 解锁仪式里的签名载荷）；locked 位（UEFI 启动期判定出的锁状态，最终体现为 `ro.boot.flash.locked`）；late-load（KernelSU 的内存态加载，不改 boot 分区）。

## 0. 十分钟版本

- **要的东西**：让 jinghu（小米平板 7 Ultra，玄戒 O1）在断电重启后仍然是"已解锁"状态，能刷未签名的 boot 与 vbmeta。
- **难在哪**：锁判定在 UEFI 里，依据是 RPMB 里一条不存在的 token 记录；写这条记录要 RPMB key，key 在 UFS 器件内、由 TEE 派生，REE 侧从未见过明文（11.4 GiB DRAM 全扫零命中）。
- **已经排除的**：找 key、伪造 RSA 签名、TEE 侧写 token、锁定态 fastboot 直写、bootrom 物理读、软件进下载模式、NV 工厂位、SMC 任意读、Flash64 的 bootrom 协议、公开工具的两条解锁腿。全部有实测反证，见 `docs/00-campaign/errata.md` 与 `docs/05-surface/kernel-surface.md`。
- **现在押的**：UEFI 面代码执行（链 B）。UEFI 自己就有 RPMB 写能力，拿到执行权等于拿到写原语，不需要 key。
- **最大障碍**：UEFI 是 `0x9ABCDEF0` 加密容器，静态不可读，只能黑盒观测，而每轮观测要重启一次设备。
- **设备状态（2026-12-05）**：主力机处于砖态（dtbo_b 验签失败循环），仅 fastboot 可达，锁态闸结构已测绘完毕。当前依赖外部突破口（Littlenine/Ennea 远程解锁或 SRC 披露）。全量状态与悬置线头见 `docs/00-campaign/device-state-2026-12-05.md`。
- **优先级入口**：实验 DAG 与当前排序见 `docs/00-campaign/research-dag.md`。

## 1. 目标：什么叫"解锁"

### 1.1 定义级表述

一台设备算"已解锁"，当且仅当下面四条同时成立：

1. **持久**：断电、重启、刷回 stock 之后仍然成立，不依赖每次开机重打。
2. **判定层认可**：UEFI 在启动期自己读出来的锁状态是 unlocked，而不是 UI 或属性被改写。
3. **可写**：`fastboot flash boot` / `vbmeta` 这类写操作被允许，且 AVB 不因此拒绝启动。
4. **可复现**：换一台同型号同固件设备，按同一流程能再做到一次。

四条缺一条就不算。只满足 1 与 2 是"假解锁"（改了显示），只满足 3 是"未授权写"（下次校验失败就变砖），只满足 4 而无 1 是"每次都重来"。

### 1.2 什么不算解锁

| 状态 | 为什么不等于解锁 |
| --- | --- |
| 内核 root（98260 / 99491 / 43499 任一条） | 内存态，重启即失；`ro.boot.flash.locked` 恒为 1；AVB 仍拦未签名镜像 |
| SELinux permissive | 同上；且 late-load 之后 KSU 自己会把 `enforcing` 写回 1 |
| 改 `ro.boot.flash.locked` 或 fastboot 显示 | 判定层没变，下次 UEFI 启动照样判 locked |
| 写入未签名分区（若 fastboot 允许） | 只解决"写"，不解决"校验"；AVB 与 xloader 的容器验签仍在 |
| 解锁后重新上锁（`oem lock`） | 回到 locked，不是解锁 |

这条边界在战役里被反复踩过：把提权当解锁，是圈内外最常见的混淆。

### 1.3 判定链（实测拼接）

```mermaid
flowchart TD
    efuse["efuse：SECBOOT_ENABLE=1、SECDEBUG=2（禁用）、EFUSE_IMG_NVC=1"] -->|"仅 BL31 经 SMC 可读写，FID 0xc3000100"| rom["BootROM：验签 v1 容器"]
    rom --> xl["xloader：0.41 s 接管，0.41 到 1.0 s 解密全链"]
    xl --> uefi["UEFI（EDK2-XRING 1.0）"]
    uefi --> t1["2.875 s：RpmbGetHmac(159) + CryptoReeRpmbHmac(IsTee:FALSE)"]
    t1 --> t2["3.03 s：10 次 rpmb read（数据区 48494 起）+ 6 次 Verify Token : Not Found"]
    t2 --> t3["3.47 s：smc(0xc3000000) 交 XRSE"]
    t3 --> verdict["token 记录缺席，locked=1"]
    verdict --> prop["ro.boot.flash.locked=1"]
    prop --> android["Android（Enforcing）"]
```

图注：替代本节原有的判定链 ASCII 块，节点内容与时间点照原文。

锁判定（层 A）与解锁仪式（层 B）是两套东西：层 A 读记录算 HMAC，对称原语；层 B 是 `fastboot oem unlock <payload>`，要厂商私钥签的 token，非对称原语。**攻击层 A 不需要攻破层 B 的 RSA**，这是全案最重要的结构事实。

## 2. 方法论

### 2.1 第一性原理：解锁只有三条路

任何方案最终都落在三者之一，没有第四种：

| 路 | 需要什么 | 现状 |
| --- | --- | --- |
| 伪造授权 | 厂商私钥，或让验签分支走错 | RSA 侧数学死（e=65537 + 严格 padding）；只剩解析器分流 |
| 绕过判定 | 改存储位，或改读它的代码 | 改存储要 RPMB 写；改代码要 UEFI 执行权 |
| 拿写原语 | RPMB key | key 不在 REE（盖棺） |

【推断】这三条是从闸门模型（G1 判定 / G2 仪式 / G3 RPMB 写 / G4 下载入口 / G5 镜像验签 / G6 容器加密）归纳出来的。它有用，因为它把"还能试什么"变成有限枚举：每条路只剩少数几个未闭合环节。

### 2.2 证据分级

四档，全仓强制：

| 标记 | 含义 | 反例 |
| --- | --- | --- |
| 【实测】 | 设备或二进制上量过，附命令/偏移/字节 | "SMC 434 FID 全表跑完，26 个活服务全是查询类" |
| 【推断】 | 有证据链但没走完，链要写出来 | "0x5 同时是 misc 命令与 bl2 镜像 ID，两套命名空间" |
| 【未解决】 | 卡住，写清卡在哪、谁在给答案 | "UEFI 明文怎么拿" |
| 【已否决】 | 死路，附死因与反证 | "RAM 捞 key：11.4 GiB 零命中 + 双 KAT 交叉验证" |

一条硬规则：**没有反证就不能标【已否决】。** 反过来，标了【已否决】的路不许再开实验，除非新证据直接推翻反证。

### 2.3 确定性优先

"不吃概率"的定义：链上每一步要么是实测事实，要么是确定性工程动作（逆向、构造、数学伪造），不存在成功率低于 100% 的竞态或运气步。

这条规则把内核 root 从交付链里赶了出去：98260 的触发成功率约每阶段 1/3，它属于实验基建（读内存、跑探针），不属于最终方案。终端用户拿到的应当是一条 `fastboot oem unlock <载荷>`。

## 3. 战线快照（2026-12-02）

按"离解锁的距离"排序，不按投入时间。

| # | 战线 | 机制 | 卡点 | 状态 |
| --- | --- | --- | --- | --- |
| B | UEFI 面代码执行 | UEFI 自己会写 RPMB；拿到执行权 = 拿到写原语 | 无 UEFI 明文；只有黑盒 oracle，每轮一次 reboot | **主攻**。仪式 oracle 33 轮已收官，形状-时延信号成立（S4 从 13-18µs 跳到 282µs） |
| D | 锁定态 fastboot 直写 | `fastboot flash` 的 Sending 阶段放行，Writing 阶段返回 `fb lock: true, forbid flash` | 写动词被闸；数据阶段仍可用，是 MiToken oracle 的运输通道 | 【已否决】。早期总账记"flash 动词本身无闸"，被实机输出推翻 |
| C | VDSP/ISP 协处理器 | 无签名固件装载已实证（4/4 复现），可跑任意 Xtensa 代码 | 投递层全拒（`VDSP_ERROR_CMD_TYPE`）；SMMU/防火墙裁决未测 | 执行权有，投递无路 |
| A | TEE TA 内存破坏 | 借 TA 自己的 RPMB 写机制 | 需新 bug 类别：F3 算术判死，CardApp 射程锁在 ±2G | 保温。soter/aon/GfCa 未 fuzz |
| F | secboot TA 直调 | 内核侧 own-open 免 CA 伪装（xrsinv） | `0x14`/`0x15` 回 `0xa5521212`（深层状态拒绝），与未知命令 `0xa5b0ca32` 可分；早前"已识别"的判定因证据不具区分度被勘误否定（`docs/00-campaign/errata.md:56`） | 通道已通，verify oracle 死 |
| G | 明文分区消费者盲 fuzz | `boot_logo`/`ddr_data`/`misc` 可被 root 直接写，UEFI 会解析 | 每轮一次 reboot，观测面窄 | 备选 |
| E | reason 码全表扫描 | `xr_dfx.ko` 71 条 reason 表可注入任意码 | `0x64` 已证死；ff88 触发码未扫到 | 排队 |
| H | 物理按键矩阵 | 下载模式唯一剩余物理入口 | 需要人；无任何实测 | 等用户 |
| I | 内核 ioctl 审计 | 28 个候选，头号 `hpc-rpmsg` IOVA 重叠 | 只给 root，对解锁无增量（`slot_bootable` 选槽原语除外） | 旁支 |
| J | XRSE TA func 8 位分发 | 无范围校验打 TA | 面极窄，未派 | 候选 |

排序理由：B 与 D 都能一步到"写"，C 需要先解决投递，A/F 需要先挖到洞，G/E/H 是低概率但零成本的旁路。三张入口券的有效性排序是 B > D > C > A。

## 4. 时间线

| 日期 | 事件 |
| --- | --- |
| 2025-05-22 | 玄戒 O1 发布（小米 15S Pro 首发） |
| 2025-05-23 | B 站 12 秒视频《小米15s pro 玄戒O1 BL解锁》，素材来自 mlgmxyysd |
| 2025-06-02 | Flash64 更新日志加入 O1 整机刷写（通用管线，非 bootrom 协议） |
| 2025-09-30 | 小米公告停止社区解锁；12-31 关停，2026-01-01 起全禁（仅中国大陆） |
| 2026-03 | 8 Elite Gen5 解锁链事件：脚本流出到 3.0.301 封堵不到两周 |
| 2026-06-18 | 某公开工具发布 O3 的 gbl.efi 解锁载荷，同时宣布玄戒成果永不公开 |
| 2026-09-24 | 18 Fold（O3）解锁 |
| 2026-10-26 | `ChaYeWuu/xring-CVE-2026-98260-OS4.0` 建仓，O1 三机型一键 root |
| 2026-11-20 | 本仓战役开工：pandora（17 Pro）与 jinghu 双线规划 |
| 2026-11-21 | pandora 98260 全链实机通过（cred → fullcap → rootd → su） |
| 2026-11 下旬 | jinghu 已升 OS4.0.5.0（内核 6.18.21），98260 链跑通，reroot 实测 18.7s |
| 2026-11-30 | TEE 容器解析器通道打通（bind-mount 喂任意 TA 镜像，字段级错误反馈） |
| 2026-12-01 | MiToken oracle 33 轮收官：容器=精确 256B、e=65537、padding 严格；链 A 双断点判定；UEFI 未签名输入地图完成 |
| 2026-12-02 | `xrsinv` 内核直调器编成，secboot TA 命令面扫完 256 条 |
| 2026-12-03 | RPMB 写实验导致 bootloop（keymint 持久态污染），wipe data 恢复；写入安全红线 |

## 5. 第一天该做什么

如果有人要接手，第一天只做三件事，全部只读。

**一、把设备接上，确认身份。** 装机、开 adb、确认 `uname -r` 与 `ro.build.version.incremental`，命令见 `docs/08-runbooks/device-access.md`。固件不对（内核串不含 `abogki553682993`）就先别往下走，链对不上。

**二、备份不可再生分区。** 原则是"先备份后分析，备份不完整的设备不做任何写实验"。必 dump 清单：`nvmem`、`proinfo`、`nvram`、`nvcfg`、`protect_f`、`protect_s`、`nvdata`、`frp`、`persist`、`gsort`、`misc`、`pfg`、`metadata`、`backup2` 至 `backup5`，加上引导链两套（`auth_cert`、`rom_ext`、`xloader`、`xrse`、`boot_reserve`、`uefi`、`bl2`、`bl31`、`tee`、`vbmeta`、`sec_dtbo`、`dtbo`，A/B 各一）。`rom_ext` 是链根且零售包里没有镜像，任何情况下不写。

**三、把观测通道搭起来。** `logfs` 是 FAT12，UEFI 每次启动写一个 `UEFILOGn.TXT`，是预启动环境唯一持久可读的日志；`/proc/fastbootlog`（262,144 B）可读，必须用 `adb exec-out` 取，`adb shell` 的 CRLF 会毁二进制。这两条是后面所有黑盒实验的眼睛。

红线（违反即可能变砖或熔死设备）：efuse 写 FID（`0xc3000101` 附近）不可逆；`rom_ext` 不写；RPMB 测试写要先快照、绝不试写 keymint / Micrtk / boot-chain 对象；`misc`/BCB 只在备份后动；内核模块不许访问掉电 MMIO 域；`/proc/mitee_log` 是活管道，`cat` 会挂死。

## 6. 怎么读这个仓

| 章 | 回答什么 |
| --- | --- |
| `docs/00-campaign/` | 本文件（全景）、`methodology.md`（决策史与教训）、`errata.md`（勘误，冲突时以它为准） |
| `docs/01-hardware/` | O1 的执行域、内存与存储地形、协处理器群 |
| `docs/02-bootchain/` | BootROM → xloader → UEFI 的每一段、容器格式、分区布局 |
| `docs/03-tee/` | TEE、TA 供应链、RPMB 对象、secboot TA |
| `docs/04-lock/` | 锁判定的完整逆向、token 结构、MiToken 仪式 |
| `docs/05-surface/` | 攻击面总账：每条路为什么死或为什么活 |
| `docs/06-experiments/` | 实验记录，含失败与事故 |
| `docs/07-ecosystem/` | Flash64/fdt、外部 OSINT |
| `docs/08-runbooks/` | 可执行手册：reroot、设备接入 |

读法建议：先本文件第 1 节与第 3 节，再 `errata.md`（二十条反转，全是踩过的坑），然后按兴趣进 04 或 05。不要从 06 开始，实验记录脱离上下文会误导。

## 7. 未解决

1. UEFI 明文的获取方式。它是所有静态逆向的总钥匙，目前只有三条候选：oracle crash 联动、DSP 视野裁决、下载模式入口。
2. 锁定态写动词的边界：`flash` 已证被闸（`forbid flash`），但 `erase`、`download`、`set_active`、`oem` 各自动词的门是否同宽没有逐一测过。
3. 下载模式的物理入口存在性。需要人按键，无替代方案。
4. 若 UEFI 执行权拿到，token 记录的字节布局仍未知（当前 RPMB region1 里没有任何 token 结构，解锁后新增什么字节没有对照机）。
5. 一台已解锁的同型机。有了它，RPMB 与 NV 的 diff 能直接读出解锁态的格式；没有就只能靠推。
