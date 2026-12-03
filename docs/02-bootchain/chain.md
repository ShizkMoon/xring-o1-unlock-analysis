# 启动链全景：从 BootROM 到内核

术语：**xloader** 是 BootROM 之后第一级可写加载器（MTK preloader 的同位物，名字是小米自己的）；**rom_ext** 是 `xloader` 之前那 128 KiB 的黑盒分区；**XRSE** 是独立安全核，有自己的 ROM 与固件；**sec_ 容器** 是引导链部件的统一封装（magic `0x123456789abcdef0`，见 `docs/02-bootchain/container-format.md`）；**crclist** 是刷机时由 `fastboot flash crclist` 写进 bootloader 的 CRC 清单，不是启动期校验闸。

本章回答三件事：启动顺序是什么、每一级的镜像在哪、谁验证谁。时间轴与分区表是【实测】，验证关系有一半是【推断】，逐处标注。

证据标注约定：承接旧文档的结论在句末标级并附源文档行号，本章直接读出的字节级结论标【实测】并附分区与偏移。

## 1. 链路总览

| 级 | 镜像 | 在哪 | 大小 | 谁加载它 | 谁验证它 | 证据 |
| --- | --- | --- | --- | --- | --- | --- |
| BootROM | 硅片内，未转储 | AP 内部 ROM | 未知 | 上电 | 无 | 推断（`o1_xrse_brom.bin`、`o1_lp_brom.bin` 两个转储文件名说明至少还有两个独立 ROM 实例） |
| rom_ext | 分区 `rom_ext_a/b` | LU0/LU1 LBA 12-43 | 128 KiB | BootROM | 未知 | 【实测】分区存在且全零，见 §5 |
| xloader | `sec_xloader.img` | LU0/LU1 LBA 44-299 | 1 MiB 分区，容器 241,344 B | BootROM（按镜像 ID `0x3`） | rom_ext（推断） | 【实测】分区与容器；验证者未见 |
| xrse | `sec_xrse_fw.img` | LU0/LU1 LBA 300-515 | 864 KiB | BootROM（ID `0x4`） | 同上 | 【实测】 |
| bl2 | `sec_bl2.bin` | LU2 LBA 8（A）/145160（B） | 4 MiB 分区，容器 219,584 B | xloader（推断） | sec_ 签名 + crclist | 【实测】分区与容器 |
| bl31 | `sec_bl31.bin` | LU2 LBA 1032 / 145160+ | 2 MiB 分区，容器 226,816 B | bl2（推断，TF-A 标准分层） | 同上 | 【实测】分区与容器；无日志 |
| uefi | `sec_uefi.img` | LU2 LBA 1544 / 146696 | 6 MiB 分区，容器 2,101,632 B | bl31（推断） | 同上 | 【实测】容器；UEFI 自报版本 |
| OsLoader + kernel | `boot_a/b` | LU2 LBA 52104 / 193000 附近 | 96 MiB | UEFI | AVB（HASH 描述符） | 【实测】日志与 vbmeta |

三处可以从字节上钉死：

1. 引导链部件全部是 sec_ 容器，载荷熵 7.9966 到 7.9974，签名 RSA-3072 PSS/SHA-256，摘要钉在容器 `0x19C`，19 个部件逐一验证通过。【实测】`sec_xloader.img+0x19C`、`sec_uefi.img+0x19C`
2. 分区名里没有 `abl`、`aboot`、`xbl`、`lk`、`preloader`、`devcfg`、`hyp`、`modem`，引导框架用 TF-A 的标准名 `bl2`/`bl31`，其余是小米自有命名（`xloader`、`xrse`、`xhee`、`xspm`、`xsps`、`xctrl_cpu`、`xctrl_ddr`、`lpctrl`）。【实测】`jinghu-dump/2026-12-01/rom-check/rom/sec_fdt_all.xml:5-19`
3. 官方固件包里 `sec_uefi.img` 与设备 `uefi_b.img` 前 2,101,632 字节 sha256 全等（`9d1bb38ff568570b049f4d5fd685bc3efca43241b2dbc06262c7ea4770fb4b62`）。同一版本下，ROM 里的容器密文与设备 B 槽逐字节相同，密钥不按设备绑定，刷机也不重新封装。【实测】

```mermaid
flowchart LR
    br["BootROM 0.008 s"] -->|"第二级 内容全零"| re["rom_ext 128 KiB"]
    br -->|"镜像 ID 0x3"| xl["xloader 0.412 s"]
    br -->|"镜像 ID 0x4"| xr["xrse"]
    xl -->|"解封 sec_ 容器 推断"| b2["bl2"]
    b2 -->|"TF-A 分层 推断"| b31["bl31"]
    b31 -->|"加载 推断"| ue["UEFI 1.019 s"]
    ue -->|"AVB 验签"| ol["OsLoader 2.594 s"]
    ol --> kn["kernel 与 Android 3.251 s"]
```

图注：补充 §1 链路表与 §7 验证关系表，时间戳取 §2 第 104 次启动；rom_ext 与 bl2 之后的验证关系仍是推断，见 §7。

## 2. 时间轴（第 104 次启动，`UEFILOG0`）

时间基准是 ROM 起跑，不是 UEFI 起跑，xloader 与 UEFI 的秒数连续。偏移都在 `jinghu-dump/2026-11-30/dump/parts/logfs.img` 上，时刻取 `UEFILOG0.TXT` 的行首微秒时间戳。【实测】

| 时刻 (s) | 事件 | 偏移 |
| ---: | --- | --- |
| 0.008222 | ROM 侧打印标记 `N+` / `ufs+` | `+0xB000` |
| 0.026119 | UFS 初始化，`IS: 0x404` | `+0xB01E` |
| 0.411737 | `jump to xloader` | `+0xB0CD` |
| 0.412222 | `xloader built at Nov 12 2026 11:22:35` | `+0xB0E8` |
| 0.421481 | `reboot_bootup[250]` | `+0xB119` |
| 0.767263 | `dram_type:1, speed_max:9600, rank_num:2, vendor_id:6` | `+0xB613` |
| 0.837238 | DDR 5472 拉到 9600 Mbps | `+0xB711` |
| 0.919616 | `fea invalid` | `+0xB7E5` |
| 1.018787 | `UEFI firmware (version EDK2-XRING 1.0 ... Nov 12 2026 11:23:05)` | `+0xB7FC` |
| 1.254338 | `BdsEntry...!` | `+0xC4FE` |
| 2.532541 | `Ufs snapshot start`，`antiversion 1`，`BootLun =2` | `+0xC948` |
| 2.593786 | `enter OsLoader` | `+0xD689` |
| 2.875305 | `avb verify result: OK!` | `+0xDF53` |
| 2.878484 | `fastboot load kernel img start, bootup[34]` | `+0xE26A` |
| 3.251140 | `uefi bootup success, bootup[70]` | `+0xEDCB` |
| 3.251687 | `Boot_Index = 104` | `+0xEE27` |

0.4117 到 1.0188 这 0.607 秒是 xloader 独占的窗口：它完成 DDR 训练、读 `ddr_data` 的 quickboot 记录、解封 bl2/bl31/uefi 三个 sec_ 容器。`bl2` 与 `bl31` 没有任何日志，两者必须挤在 0.92 到 1.02 秒之间跑完，这是**推断**，依据是上下两端的时间戳与 TF-A 的加载顺序，没有第三节证据。

这条时间轴对攻击面的意义：任何在 pre-UEFI 阶段执行代码的路径，窗口是 0 到 1.02 秒，而这一段的全部代码都在 sec_ 容器里。

## 3. 分区表

UFS 逻辑块 4096 字节。`gpt.img` 不是裸 GPT，是 `PTNTABLE` 容器（magic `PTNTABLE`，版本 1，总长 0xE044），后接 4 个块，分别对应 LU2、LU1、LU3、LU0；设备侧 `sda` 到 `sdd` 四份 GPT 各 32 KiB，与包内四块逐字节一致。

| LUN | 设备节点 | 角色 | 分区数 | 容量 |
| --- | --- | --- | ---: | --- |
| LU0 | `sda` | 引导链 A 槽 | 5 | 3.0 MiB |
| LU1 | `sdb` | 引导链 B 槽 | 5 | 3.0 MiB |
| LU2 | `sdd` | Android 主分区 | 80 | 23,522 MiB（模板） |
| LU3 | `sdc` | NV/工厂 | 8 | 260 MiB |

引导链 LUN 的五个分区（LU0 与 LU1 布局相同）：

| 分区 | LBA | 大小 | 备注 |
| --- | --- | --- | --- |
| `auth_cert` | 4-11 | 32 KiB | 全零，见 §5 |
| `rom_ext` | 12-43 | 128 KiB | 全零，见 §5 |
| `xloader` | 44-299 | 1 MiB | sec_ 容器 241,344 B |
| `xrse` | 300-515 | 864 KiB | sec_ 容器 382,400 B |
| `boot_reserve` | 516-771 | 1 MiB | 全零 |

LU2 有 29 组 A/B 分区共 58 个，A 槽在前、B 槽从 LBA 145160 起，中间不交叉。非 A/B 分区里与启动相关的：`nvdata`、`misc`（4 MiB，BCB）、`rescue`、`dfx`（300 MiB 日志）、`metadata`、`ffu`、`mem`、`blackbox`、`pfg`、`super`（11,264 MiB）、`frp`、`backup2` 到 `5`、`logfs`（8 MiB，FAT12）、`oops`（16 MiB，mtdoops）、`userdata`。

`userdata` 是 LU2 最后一个分区（LBA 3400200-6021639），所以真机扩容只改它的长度，前面所有偏移不变。模板只覆盖 UFS 的前 24.66 GB（`last_lba 6021639 × 4096`），零售 256/512 GB 机型的 `userdata` 由工厂按实际容量重算。【实测】`gpt.img` 内 `last_lba` 字段

98 个分区的 GPT 类型 GUID 全部是 `EBD0A0A2-B9E5-4433-87C0-68B6B72699C7`（Microsoft Basic Data），没有 ESP 类型 `C12A7328-...`，没有 `uefivarstore` 类型 `165BD6BC-...`。

## 4. A/B 两槽装着两代引导链

设备活动槽是 `_b`，B 槽与零售包同版本；A 槽停在上一代。

| 项 | A 槽 | B 槽 |
| --- | --- | --- |
| 6 个可读引导容器 | 与包内文件 93.12% 到 99.60% 不同 | 逐字节相同 |
| UEFI 自报构建 | `built at 07:41:28 on Sep 16 2026` | `built at 11:23:05 on Nov 12 2026` |
| `vbmeta_system` rollback_index | 1,788,220,800（2026-09-01） | 1,790,812,800（2026-10-01） |

A 槽与 B 槽的容器在头（`0x000-0x103`）、两张证书（`0x498-0x1180`）、固定图案区三处全等，只有 3 个摘要字段与 2 MiB 载荷不同。这是同一格式、同一签名者、不同载荷的形状。

推论：RPMB 里那个 10 月 epoch（`rpmb0.bin` 块 17 的 `0x48`）等于 B 槽 system vbmeta 的 rollback 落点（`rollback_index_location=9`），不是异常值。按 libavb 规则，把活动槽切到 A（rollback 9 月）应当被拒，这条**未验证**，是可测的预测。

## 5. 三个真空分区

| 分区 | 大小 | 非零字节 | 熵 | sha256 |
| --- | ---: | ---: | ---: | --- |
| `auth_cert_a` / `_b` | 32,768 | 0 | 0.0000 | 两槽相同 |
| `rom_ext_a` / `_b` | 131,072 | 0 | 0.0000 | 两槽相同 |
| `proinfo` | 3,145,728 | 0 | 0.0000 | 全零 |

"读失败"这个解释被排除：同一 LUN、同一 `dd` 循环里 `sda3`（xloader）、`sda4`（xrse）读出完整容器且 `0x19C` 摘要自洽，19 个容器全部对上。通路是好的，分区是空的。【实测】`jinghu-dump/2026-11-30/dump/parts/auth_cert_a.img`、`rom_ext_a.img`、`proinfo.img`

后果有三条：

1. `rom_ext` 这条路在本机上不存在内容。它若真是 BootROM 的第二级，验证策略也在 BootROM 内部，不落在这 128 KiB 里。想拿到它只能走 BootROM 或 EDL 级整块读取。
2. `auth_cert` 若是解锁授权落点，当前为空说明该流程没走过，或者不写这个分区。
3. `proinfo` 是占位分区，产品身份走 efuse（die id 24 字节，与 `ddr_data_a` `+0x30` 逐字节相同）、cmdline（`hwid.hwid_value=0x90000 hwid.project_name=jinghu`）、`nvram` 三条路。

官方刷机路径碰不到这三个分区：`sec_fdt_all.xml` 共 44 条 image 项（bootrom 段 9 条、fastboot 段 35 条），`flash_all.sh` 40 条有效 `flash` 行，没有一条指向 `auth_cert`、`rom_ext`、`proinfo`。它们只可能是工厂工具链写的，而工厂没写。

## 6. vbmeta 的覆盖面

三份 vbmeta 都是 AVB 1.2，字段大端（`0x00 00 00 01` 是版本 1，标准 avbtool 写小端），算法 `SHA256_RSA4096`，`rollback_index` 1,788,220,800 当日期用（2026-09-01），`flags=0`，`rollback_index_location=10`。

| 文件 | 大小 | 描述符 |
| --- | ---: | --- |
| `vbmeta.img` | 8,192 | 15 PROPERTY + 6 HASH + 2 HASHTREE + 2 CHAINPART |
| `vbmeta_system.img` | 4,096 | 3 HASHTREE（`product`、`system`、`system_ext`） |
| `vbmeta_vendor.img` | 8,192 | 5 HASHTREE（`odm`、`odm_dlkm`、`system_dlkm`、`vendor`、`vendor_dlkm`） |

HASH 描述符覆盖 `boot`、`dtbo`、`init_boot`、`pvmfw`、`recovery`、`vendor_boot`，整分区一个摘要，没有 dm-verity 树。大分区走 HASHTREE，是标准 dm-verity。

不在 AVB 里的 21 个分区：`xloader`、`xrse`、`bl2`、`bl31`、`uefi`、`xctrl_cpu`、`xctrl_ddr`、`ddr_param`、`ddr_data`、`xhee`、`xspm`、`xsps`、`tee`、`sec_dtbo`、`lpctrl`、`isp`、`sensorhub`、`adsp`、`npu`、`hdcp`、`boot_logo`。其中 19 个在 sec_ 容器的签名体系内，`ddr_data` 与 `boot_logo` 两头都不在。

三层覆盖的实际形状：

| 层 | 覆盖 | 性质 |
| --- | --- | --- |
| sec_ 容器签名 | 19 个引导部件，签名覆盖头 `[0x000,0x310)`，摘要覆盖密文 | 启动期必过（推断：验证点在 xloader 或 rom_ext） |
| crclist（30 条） | 含 `xloader`、`uefi`、`bl2`、`bl31`、`tee`、`misc`、`nvmem`、`logfs`、`boot_logo`；不含 `ddr_data`、`ddr_param` | 刷机时核对，非启动期闸 |
| vbmeta | Android 侧 8 个分区 + 两张 chain | 启动期由 UEFI 校验，日志 `avb verify result: OK!` |

crclist 校验的是密文。21 个可对照文件的 CRC32 与清单值全部相等，清单覆盖封装后的字节，通过不说明明文的任何性质。【实测】`images/crclist.txt` 与 `parts/` 逐个复算`nvmem` 在清单里，而实测改掉 NV item 5 后 UEFI 立刻改用 NV 位图，说明启动期不按清单核对 `nvmem`。

## 7. 谁验证谁

能写死的只有"谁加载谁"，"谁验证谁"有一半是推断。

| 关系 | 结论 | 依据 |
| --- | --- | --- |
| BootROM 验证 xloader | 推断成立 | BootROM 按镜像 ID 下载并跳转（`sec_fdt_all.xml` 的 bootrom 段），跳转前必然有校验，但校验逻辑在 ROM 内，未转储 |
| rom_ext 验证 xloader | 未知 | rom_ext 是 BootROM 之后第一段可写代码，128 KiB，内容为空。它校验什么、公钥从哪来，全部未知 |
| xloader 验证 bl2/bl31/uefi | 推断 | 这三者的 sec_ 容器签名只在启动期有意义；xloader 是唯一有足够时间（0.41-1.02 s）做这事的阶段 |
| bl31 之后 UEFI 自校验 | 否 | UEFI 分区本身是 sec_ 容器，进入 UEFI 时校验已完成 |
| UEFI 验证 boot/vbmeta | 是 | `avb verify result: OK!` 每启动一次，12 次全 OK |
| bootloader 验证 crclist | 只在刷机时 | `fastboot flash crclist` 写入，`getvar crc` 返回 `crc: 1` 才刷 |

反回滚三条线：`anti_version.txt` 是 `1`，三张证书的 Netscape Comment 扩展都是 `NVCOUNTER:1`，`vbmeta.rollback_index` 是日期。这套包没有表现出"回滚会被拒绝"的证据，实际拒绝行为依赖设备侧 NV 实现，未验证。

## 8. 已否决

| 结论 | 死因 |
| --- | --- |
| O1 有 esp/efisp 分区，可塞未签名 EFI 应用 | 98 个分区里没有该名字，没有 ESP 类型 GUID。该 lore 来自高通 GBL 链与 lhasa（O3），不适用于 jinghu |
| BootROM 阶段会短暂枚举 USB | 两次完整开机 USB 零枚举，直到 Android ADB 出现 |
| 零售包里的 `gpt.img` 是整机分区表 | 主表 `last_lba=6021639`（约 3 GiB），`uefi_a` 给 786,432 B，与设备不符；它只服务 BootROM 的存储准备 |
| `adb reboot edl` / `download` 能进下载模式 | 实测回 Android，`bootreason=AP_S_COLDBOOT`；`persist.sys.boot.reason.history` 记到了字符串，说明送达了但无分支 |
| reason 码 0x64 触发下载模式或 55 秒等待 | 9 次注入实测，UEFI 读到 `soft reason 0xFF`、`Bootmode - normal`，无 `2717:ff88`。55 秒是高频重启循环的稳定性噪音 |

## 9. 未解决

1. `rom_ext` 的验证策略。128 KiB 全零，包里无镜像，`flash_all.sh` 与 `sec_fdt_all.xml` 都不写它。要定论只能整块读 boot LUN 或拿到工厂工具链。
2. BootROM 的签名校验与 `misc 0x6`（enter test mode）。XML 注释证明测试模式命令存在，工具也随包发布，但零售机是否响应未测。
3. 解密发生在哪一级。`sec_xloader.img` 自己就是密文，解开它的代码必然在 xloader 之前；解开 bl2/uefi 的那一级可能是 xloader 或 bl2，两级都没有验证。
4. 密钥是否跨版本全局。只覆盖 `OS4.0.5.0.XOXCNXM` 一个版本，能证明"不随设备变化"，不能证明"跨版本不变"。
5. 零售机 JTAG/SWD 是否熔断。工厂脚本给出完整路径（`0xCF22C070/0x74` 停核，`load_image xloader_usb.img 0x10000`，`pc=0x10400`），efuse 状态未读。
6. 切到 A 槽是否被 rollback 拒绝。这是一条零写入、可回滚的预测，尚未测。
