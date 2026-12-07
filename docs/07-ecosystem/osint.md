# 外部世界：官方通道、公开书目与事实核查

本章回答三个问题：小米官方还能不能解（不能）、外部已经有多少人研究到哪一步（25 个仓库，全部停在临时 root）、以及哪些流传的说法经不起核对。所有条目带来源与日期；可靠性按三档标注：**一手**（原始页面、平台 API、仓库本体）、**转述**（第三方站点复述）、**未找到**。

术语：MiUnlock（小米官方的 bootloader 解锁申请流程）；AdaUnlocked 名单（社区维护的跨品牌解锁状态表）；GBL（Generic BootLoader，AOSP 的可复用引导框架）；TA（Trusted Application，TEE 内的可信应用）。

## 0. 三条外部前提

1. 中国大陆的官方解锁通道在 2025-12-31 关闭，2026-01-01 起所有未解锁设备不能再解。玄戒全系从未进入支持名单。
2. 公开研究的天花板是"重启即失的 root"。25 个与 O1 相关的仓库里，没有一个交付持久解锁，没有一个提到 bootloader 写入。
3. 灰产在卖 O1 解锁，价格是同店高通机型的五倍。唯一的技术性指控是"内鬼做的官方解锁"，出自一位当事人的博客，无第三方复核。

## 1. 官方通道

### 1.1 政策时间线

| 日期 | 事件 | 来源 | 可靠性 |
| --- | --- | --- | --- |
| 2023-11-08 | 政策基线：升级澎湃 OS 后解锁权限仅对开发者与发烧友开放，需在小米社区申请 | `web.vip.miui.com/page/info/mio/mio/detail?postId=41559680` | 一手 |
| 2025-09-30 | 澎湃 OS 项目组公告：即日起社区解锁不再开放新答题场次 | `doshare.jizhiku.net/archives/3366/`（2025-10-07 转载） | 转述（原文为官方公告） |
| 2025-12-31 | 关闭社区解锁权限申请、关闭解锁工具下载、停止解锁服务 | 同上 | 转述 |
| 2026-01-01 | 所有未解锁设备无法解锁（仅限中国大陆） | 同上 | 转述 |
| 2026-01-02 | 葡语科技站称小米社区 App 内解锁申请入口整体消失，此前通过率已"statistically irrelevant" | `pplware.sapo.pt/…/xiaomi-aperta-o-cerco…` | 二手 |
| 2026-10-10 | AdaUnlocked 名单：新发布机型无特殊情况一律无法解锁 | `github.com/AdaUnlocked/2026-All-Brands-Bootloader-Unlock-Status` | 一手（社区维护） |
| 2026-10-21 | 同一名单逐机型列出玄戒全系"无法解锁" | 同上 | 一手 |

一处必须记住的行政错位：官方排障页 `mi.com/service/support/BL-loc` 到 2026-11-30 仍在讲 72 小时与 360 小时绑定、仍在链 `miui.com/unlock`。公告关了，帮助页没改。

### 1.2 玄戒从未在名单里

AdaUnlocked 2026-10-21 块的原文条目：

```text
小米 18（玄戒 O3）：无法解锁
小米 18 fold（玄戒 O3）：无法解锁
小米平板 9 Pro Max（玄戒 O3）：无法解锁
小米平板 9 Ultra（玄戒 O5）：无法解锁
小米 SU7（玄戒 D100）：有 BL 锁，且无法解锁
```

同一名单里骁龙老机型的口径是"未升级 OS4、补丁不高于 2026 年 8 月的通常可解，OS4 不能解"。也就是说 2026 年是全线收紧，玄戒不是被单独针对；差别在于玄戒从来没有过窗口：O1 出厂是 OS3，理论上有过时间窗，但机型从未进过申请名单；O3 出厂即 OS4。

【未找到】小米官方文件点名"玄戒机型不支持解锁"。官方公告只谈规则不谈机型白名单，申请页的机型清单没有公开快照。这条结论的证据结构是"社区名单 + 零成功记录"，不是官方否定。

### 1.3 官方工具对玄戒报什么错

小米官方《解锁 BL 异常问题》列出的全部错误码与提示语里没有一条涉及玄戒或"机型不在支持列表"：

| 侧 | 码/文案 |
| --- | --- |
| 手机端 | `20034` 政企账号、`10008` 机型异常/无法识别、`401` 参数过期、`20086` 获取手机参数失败 |
| 工具端 | "账号与设备没有绑定关系"、"账户查询异常"、"当前解锁账号与手机中登录的账号不一致"、"此账号本月解锁次数达到上限"、"此账号本年累计解锁次数达到上限" |

来源：`cdn.cnbj1.fds.api.mi-img.com/ics-resources/articles/613ec6f905853004a7ff5f0a.html`（一手）。【未找到】玄戒机型在 miflash_unlock 上的实测报错截图。

【推断】玄戒设备会停在绑定环节，表现为"账号与设备没有绑定关系"或"当前解锁账号与手机中登录的账号不一致"，因为资格校验在服务器侧、机型不在白名单时不会给出明确机型错误。这条对排查有用：看到这两句不要以为是账号问题。

### 1.4 灰产：价格与它卖的东西

| 店 | 商品 | 价格 | 交付 |
| --- | --- | --- | --- |
| 宏盛 刷機/電腦（桃园） | 小米 15S Pro Root / BL 解鎖 / XRING O1 玄戒 / 平板 7 Ultra | NT$500（约 ¥110 至 115） | 远程需自备电脑，可现场 |
| 同上 | 小米/红米/POCO Root 改机，17/15/13/15S | NT$100 起 | 同上 |
| 佛手科技（台北万华） | 小米全系列免 168 小时解锁 | NT$1200 起 | 远程自备电脑 |

来源：BigGo 比价页 `biggo.com.tw/s/小米 解鎖 bootloader`（2026-03，一手商品页）；店铺 listing（抓取 2026-11-30）。

玄戒条目是同店高通机型的 5 倍价。这个差价本身是信息：卖家把它当特殊品类，不是批量工具能做的事。

【未找到】任何 listing 的成交记录、买家评价、解锁后 `fastboot getvar unlocked` 的截图。所有关于"他们怎么做到的"的说法都在推测层。

### 1.5 唯一的技术性指控：内鬼

博客园作者 sakrain 2026-11-14 的杂谈（`cnblogs.com/sakrain/p/23666770/zatan1`，一手，当事人陈述）写：他们线下找人解锁后，读回设备的 RPMB，用官方公钥解密成功，据此判断对方是"通过内鬼搞了个官方解锁然后忽悠我们说是漏洞"；对玄戒用的是"好像也是差不多的故事"，措辞带不确定。

同段给出的 MTK 侧机制判断值得记：小米 MTK 机型的 BL 锁靠 RPMB 里一段签名判定，开机时读 RPMB、用嵌在 LK 里的公钥解密比对，没有私钥或黑盒签名机就不可能持久解锁。这个机制与"内部人员代做官方解锁"的指控方向一致。

【推断】sakrain 描述的"某自称加拿大人"与某公开工具作者的 GitHub 所在地吻合，但 sakrain 没点名。该作者 28 个公开仓库里没有一个玄戒项目，仓库谱系集中在高通 EDL/Sahara/firehose、BootROM dump、三星 Odin、UFS、ABL dump——与其公开件的判断一致：玄戒材料全在本地。

### 1.6 一条 12 秒的视频

B 站 `BV18CjpzgEse`《小米15s pro 玄戒O1 BL解锁》，2025-05-23 22:47 发布（`pubdate` 1748011632，`.osint_scratch/bili_view.json:1`），12 秒，720x1280，播放 87,818（2026-12-03 读数；本文先前记录 87,812，两数差 6，以快照里的 87,818 为准），UP 主"下北泽の我"（mid 604160647）。简介原文：`群友的` / `原味漏洞自用→很行` / `原味漏洞泄漏→很刑`。热评第一是 `mlgmxyysd`（Xiaomi-HyperOS-BootLoader-Bypass 作者）："这不我的视频么"，607 赞，被 UP 主置顶。

元数据来自 `api.bilibili.com/x/web-interface/view?bvid=BV18CjpzgEse` 与评论 API（一手）。三个可读点：画面只显示解锁完成、无步骤；发布落在 15S Pro 首销次日，官方渠道当时要答题与等级，不可能当天完成；素材来源是另一位研究者。这是"有人在首销期就解开了 O1"的唯一影像证据，也是"漏洞而非官方申请"的自述。

## 2. 玄戒 O1 公开研究书目

书目收录 25 个独立 GitHub 仓库（去重计数），另有 6 份本地基线快照。下表按用途合并成 26 行，其中 `ChaYeWuu/xring-CVE-2026-98260-OS4.0` 属基线、不在书目的 25 个之内。

### 2.1 内核提权与临时 root（O1 家族）

| 仓库 | 内容 | 与本仓关系 |
| --- | --- | --- |
| `ChaYeWuu/xring-CVE-2026-98260-OS4.0` | 三机型一键 root（violin/jinghu/dijun），98260 链，四套 root 方案共用 | 本仓 `tools/jinghu-reroot.ps1` 的资产来源 |
| `ChaYeWuu/XRING-CVE-2026-99491` | 换用 99491（wacom HID 兄弟节点 UAF），8 字节受控内核写 | 备用链 |
| `Lw5959/xring-cve-2026-98260` | 98260 独立实现，含 `docs/98260-任意写研究.md`：复合 LSM blob、osid/sid 偏移、运行时 sid 分配 | 公开面唯一讲清任意写原语的文档 |
| `wfqefwqf/share-poc-XRing-O1` | 43499（GhostLock）PoC：kernelsnitch 泄漏 + futex/PI 栈上 UAF + cred 覆写，附反汇编 | 第三条链 |
| `ayyy7128/ghostlock-xringo1` | 原生加载器，`offsets.h` 覆盖多个内核串；issue #2 记录 violin `6.6.30` 的偏移来源 | 43499 的移植母本 |
| `MIKAZE3/ghostlock-xringo1-dijun-fix` | 修 `pselect_waiter_shift` 与 KASLR 指针两处缺陷 | 移植修补 |
| `RMDycz/K80Pro-miro-CVE-2026-98260` | 同 CVE 在 Redmi K80 Pro 上的适配 | 非玄戒，方法参照 |
| `nmsglmg/temproot-tools-backup` | 按 CVE 归档的 APK 与设备包（43284/43499/98260/99491/98499） | 样品库 |
| `fynks/awesome-temporary-root` | 索引站：设备页、loader 清单、解锁与 AVB 绕过章节、CVE 表 | 索引 |
| `shu0011/dijun-kernel-ci` | GitHub Actions 构建 GKI 6.18/Android 17，内建 SukiSU 与 SUSFS v2.4.0 | 不是漏洞，是打包流水线 |

### 2.2 O3 与引导链

| 仓库 | 内容 |
| --- | --- |
| `Ronnie15143/lhasa-research` | 18 Fold（lhasa，O3）解锁链：GBL efisp + 未签名 `EFI/BOOT/BOOTAA64.EFI` + 2560 字节 ESP payload + `UEFI_UNPACK.md`，11 个攻击面 |
| `AbelDuan/Xring-O3-Jailbreak` | 只有一行 README，占位仓库 |
| `MollySophia/xring-o3-kvm-pmu-bridge` | 把厂商 `xring_arm_pmu`（perf type 11）接到 KVM PMUv3 |

### 2.3 设备树、恢复与 BSP

| 仓库 | 内容 |
| --- | --- |
| `xiatian410/xringo1-twrp` | dijun 的 TWRP/YARP 统一 recovery 设备树，`dtsrc/O1_asic_dual`，不含镜像 |
| `Lw5959/dijun_orangefox` | OrangeFox + KernelSU 模块，完整设备树、`avbtool.py`、AVB 属性补丁 |
| `Hi-Jiajun/xiaomi-dijun-devicetree` | 纯源码 DT：base.dts + 8 个 dtbo overlay + KMI symvers + 内核补丁 |
| `Hi-Jiajun/dijun-kernel-devicetree` | 同一作者的相邻仓库，内容重叠 |
| `lolipuru/android_device_xiaomi_dijun` | AOSP 设备树，自述 recovery 能起但别用 |
| `UniOHOS-Devices/xiaomi-xring-o1-bsp` | Apache-2.0 的 O1 BSP：display/GPU/NPU/camera/audio/power 六个子系统 |
| `UniOHOS-Devices/xiaomi-xring-o1-kernel` | 6.18 纯源码 DT、补丁栈、树外 `.ko` |
| `dakonglongyou/xring-o1-droidspaces` | 自编译 GKI + Debian 13 XFCE 容器 |

### 2.4 硬件侧写与移植实验

| 仓库 | 内容 |
| --- | --- |
| `liang1228/UniXNU-xring-o1-common` | XNU 移植公共 SoC 仓库：`soc.toml`、`configs/xring-o1.config`、`dts/xring-o1.dtsi`、ArmCpu 表 |
| `liang1228/UniXNU-violin` | Pad 7S Pro（violin）XNU 移植入口 |
| `ayyy7128/UniXNU-dijun` | dijun 的 iOS 移植实验，公开进度，不含 Apple 二进制 |
| `freefrank/mali-g2-panvk` | Mali-G2-Ultra-NX（Valhall v15）PanVK 移植，含 G2 诊断与抓帧 |
| `misdake/ChipAnnotationData` | ChipAnnotationTool 生成的分块裸片图数据集，issue 里有 `Xring O3` 两条 |

六份本地基线：`ext/lhasa-research`、`ext/uefi-violin`、`ext/Xiaomi-bootloader`（lrh2000，小米 bootloader 通用机制）、`ext/xringo1root`（NaBr406，`o1p Root` + KASLR 日志）、`ext/CVE-2026-64560-Analysis`、`ext/micode-dijun-v-oss`（小米官方内核源码 V 版归档，2025-08-06 被撤）。

书目层面的结论：**O1 的公开研究覆盖内核、设备树、BSP、GPU 与 XNU，唯独不覆盖 bootrom、xloader、UEFI 与 RPMB。** 这四块是空白，也是本仓全部工作的所在。

## 3. 关键外部事实

### 3.1 极客湾的裸片

2025-05 的裸片视频（`bilibili.com/video/BV1JfNqzKEyF/`）磨掉封装看金属层：丝印 `XRING O1`、封装时间 2024 年第 52 周、左下角蚀刻微型小米 Logo、面积 109 mm²、190 亿晶体管、定制 Cell。TechPowerUp 与 EET-China 是二次描述，ChargerLAB 是整机拆机。这是唯一有物理证据的一手硬件记录。

### 3.2 bootrom dump：截图真、物料没流出

2026-11-28 酷安有人目击一条动态：IDA 数据库窗口标题为 `franklin_o1_bootrom` 加发布者 ID 后缀，工程里列着 `o1_xrse_brom.bin`、`o1_lp_brom.bin` 及 `.i64`，配文大意"O1 过保密期了终于能发出来了说是"。单一来源，需登录，未复核。

三个可读点：文件名后缀与发布者 handle 一致，是其本人工程；`xrse` 与 `lp` 是两套 ROM，应用核与低功耗子系统各一套（或量产片与工程片各一套）；有 `.i64` 说明已过 IDA 自动分析。

【未找到】任何公开可下载的 O1 bootrom。GitHub 代码搜索、普通网页、中文技术站都没有 `franklin_o1_bootrom`、`o1_xrse_brom.bin`、`o1_lp_brom.bin` 的记录；`lokey0905` 的漏洞清单 2026-10-28 版里 XRING 只出现一次，是一句概括，无 bootrom 条目。

### 3.3 O3 的 GBL 链

`Ronnie15143/lhasa-research` 把 O3 的解锁讲到了可执行程度：GBL 的 efisp 分区放未签名 `BOOTAA64.EFI`，payload 2560 字节，附 `UEFI_UNPACK.md`。这条链与某公开工具此前发布的 gbl.efi 载荷是同一机制的两个实例：UEFI 应用 locate 固件协议，调 `WRITE_CONFIG` 写锁状态。

它与 O1 的关系只有方法论上的：O1 没有 `android_esp`/`efisp` 分区（勘误 `docs/00-campaign/errata.md:29`），这条链在 O1 上没有落点。

### 3.4 Check Point 2022：MiTEE 的 soter TA

Slava Makkaveev，2022-08，`research.checkpoint.com/2022/researching-xiaomis-tee/`，CVE-2020-14125：`soter` TA（`d78d338b1ac349e09f65f4efe179739d.ta`）的 `initSigh`（0x100C）堆溢出，长度字段在缓冲区之外，可控制写入长度。

这是玄戒 O1 之前小米 TEE 唯一被公开打穿的案例，也是本仓 TA fuzz 的模板：jinghu 的 CardApp `runCmd`（0x0300/0xf600）呈现同构形状（长度声明在载荷外、`check_cmd_signature` 报错后继续执行），但射程被锁在 shm 窗口 ±2G，落点不可达（`docs/00-campaign/errata.md:60`）。同一模板在 O1 上不成立的结论，比"没试过"有价值得多。

### 3.5 `2717:ff88` 的身份冲突

`usb.ids` 把 `2717:ff88` 描述为 `Mi/Redmi series (RNDIS + ADB)`，一个复合设备，不是下载模式（`rxtx.org/device/2717-ff88-mi-redmi-series-rndis-adb`，一手）。

而 `fdt-cli` 把 `idVendor=0x2717, idProduct=0xFF88` 写死为下载目标，Windows 侧还要求 `PNPClass="Ports"` 且 Caption 带 `(COMn)`，Linux 侧要求能被 `list_ports.comports()` 看见（详见 `docs/07-ecosystem/flash64-and-fdt.md` §5.1）。两条描述不能同时成立。本机从未进入过下载模式，三次抓包（含 `0x64` reason 注入两轮）零命中 `2717:FF88`（`docs/02-bootchain/fdt-protocol.md` §11），因此这条冲突没有设备侧仲裁，标【未解决】。

## 4. CVE 串号纠正

这一段是勘误表 `docs/00-campaign/errata.md:63` 的展开。流传最广的错误是"64560 与 49881 是玄戒提权 CVE"，实际两个都不是玄戒厂商 CVE，且玄戒 root 的正主是另一个编号。

| 编号 | 真实归属 | 玄戒上的角色 | 出处 |
| --- | --- | --- | --- |
| CVE-2026-98260 | `fs/exec.c` `begin_new_exec()` 清理顺序导致的 POSIX CPU timer UAF；非 leader 线程 `exec()` 与进程级 timer 并发；Hyunwoo Kim 报告；修复 `acb03d3881818581052924a9bbbe92b8741ed448`；修复版本 6.6.158 / 6.12.112 / 6.18.54 / 7.2.8 | **玄戒 root 正主**。ChaYeWuu、Lw5959、NaBr406 三条独立实现都走它 | 内核提交、linux-cve-announce |
| CVE-2026-99491 | `wacom` HID 驱动兄弟节点 UAF，受控 8 字节内核写 | 玄戒第二条 root 链（ChaYeWuu 的 XRING-KSU） | 仓库 README |
| CVE-2026-43499 | `rtmutex` 经 `futex_requeue` 触发的 waiter UAF（GhostLock）；CVSS 7.8；影响 2.6.39 至 6.1.174 | 玄戒第三条 root 链（ayyy7128 移植） | kernelCTF、`x-spy` |
| CVE-2026-64560 | `kernel/time/posix-cpu-timers.c` 的 `k_itimer` UAF（Zombietick）；CVSS 7.8；2026-07-29 公布；修复 `920f893f735e92ba3a1cd9256899a186b161928d` | 通用内核洞，被某公开解锁工具选型使用；**不是玄戒厂商 CVE** | linux-cve-announce |
| CVE-2026-49881 | Android 17 Telecom `InCallController` 逻辑缺陷，普通 app 可在 `system_server` 执行任意代码 | 框架层，被某公开解锁工具用于进 uid 1000；**不是内核 CVE** | 2026-09 安全公告 |
| CVE-2026-24088 | 高通 ABL/GBL：`efisp` 里的 UEFI 应用只校验格式不校验签名；`fastboot oem set-gpu-preemption` 参数未过滤可注 cmdline | 与 O1 无关，但提供了"UEFI 应用不验签"的机制参照 | 2026-01 发现，02 修复，03 公开 PoC |

98260 与 64560 常被混成一个，原因是两者都发生在"非 leader 线程 exec + POSIX CPU timer"这个组合上，只是一个在 `fs/exec.c` 的清理顺序、一个在 `posix-cpu-timers.c` 的对象生命周期。写报告时按上表分开。

还有一处未定的版本标注冲突：Lw5959 把内核串 `g284297031c53-abogki553682993` 标为 OS4.0.4.0，ChaYeWuu 把同一串标为 OS4.0.5.0 起。本仓设备的 `uname -r` 就是该串（OS4.0.5.0，`docs/08-runbooks/device-access.md`），与 ChaYeWuu 的标注一致；Lw5959 的 OS4.0.4.0 标注既无本机证据支持，也没有被证伪。

## 5. 书目对本仓的四条用法

1. **验签与容器逆向靠 `ext/Xiaomi-bootloader`（lrh2000）。** 它的 `verify.c` 是 MiToken 的 PKCS#1 v1.5 验签实现，`e=65537` 与全宽严格 padding 两条结论由此而来，直接决定了 Bleichenbacher'06 不可行。
2. **偏移与符号靠 `ChaYeWuu` 与 `Lw5959`。** jinghu 的 `violin_kernel_links` 表、ksu 符号表与 KASLR slide 手法都在公开仓库里有对应物，不必从零逆。
3. **TA fuzz 的模板靠 Check Point 2022。** `initSigh` 的形状（长度在载荷外、校验失败继续执行）在 CardApp 上重现，但射程不同，结论是 DoS 而非 RCE。
4. **O3 的 GBL 链是机制参照，不是可移植路径。** 它证明"UEFI 应用 + 固件协议"这条路在玄戒平台上被实现过，仅此而已。

## 6. 未解决

1. 灰产交付的到底是什么：真解锁、假解锁（改了显示）、还是内鬼官方解锁。三条路都缺一手物证，唯一线索是 sakrain 的 RPMB 读回实验，且他没给设备型号与日期。
2. `2717:ff88` 在下载模式下的真实描述符（CDC ACM 还是厂商自定义）。需要一次 `lsusb -v` 或 USBPcap 抓取，目前没有。
3. bootrom dump 是否已在小圈子流传。酷安那条动态只能证明"有人有 IDA 工程"，不能证明物料外流。
4. AdaUnlocked 名单的维护者口径与小米服务器实际判定是否一致。名单是社区推断，官方从未确认任何机型白名单。
5. 98260 与 64560 在 jinghu 上是否都能触发（前者已实测，后者未在玄戒上验证过）。若 64560 在 6.18.21 上仍可利用，等于多一条独立 root 链，但对解锁无增量。
6. `misdake/ChipAnnotationData` 的 O3 条目是否真有数据上传，只从 issue 标题确认过。
