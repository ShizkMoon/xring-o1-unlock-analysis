# 实验：安全岛/协处理器保留区 NS 可读性探测

2026-12-03，jinghu（`25032RP42C`，OS4.0.5.0.XOXCNXM，BL 锁定，内存态 root，`u:r:ksu:s0`）。目的：判定 DT 保留内存表里的安全岛/协处理器固件区能否从 NS 侧读到明文——能读到就意味着 BL31/XRSE 等特权代码可以直接静态分析。

## 1. 方法

用 `xrdump` 内核模块（`copy_from_kernel_nofault` 容错读），对照优先设计：第一个 job 读已知可读的 pvmfw 区（`0x35180000`），对照通过后每个目标区只读头 4 KiB。文件逐 job 落盘 sync，即使中途机器死亡，已完成的 job 结果幸存。探测为只读，不写任何区域。

工程细节两条，复用者注意：

- 模块已驻留时（`[permanent]`）insmod 报 `File exists`：改 .ko 内嵌模块名（`.gnu.linkonce.this_module` 的 name 字段与 `.modinfo` 的 `name=` 串，两处同长度替换）后以新文件名 push 即可并存。
- MSYS bash 会把 `/data/local/tmp` 这类参数改写成 `C:/Program Files/Git/...`，必须 `export MSYS2_ARG_CONV_EXCL='*'` 再调 python/adb，否则 job 写到畸形路径、open 失败（读判仍然有效，但文件拿不到）。

## 2. 结果

### 第一轮（7 窗）

| job | 区域 | 地址 | 判定 |
| --- | --- | --- | --- |
| 0 | pvmfw（对照） | `0x35180000` | **可读**（va 分配成功，无 fault） |
| 1 | bl31 | `0x42880000` | 不可读 |
| 2 | xrse | `0x45480000` | 不可读 |
| 3 | xsps | `0x42480000` | 不可读 |
| 4 | xspm | `0x45780000` | 不可读 |
| 5 | sec_lpctrl | `0x45680000` | 不可读 |
| 6 | sec_sensorhub | `0x43e80000` | 不可读 |

### 第二轮（4 窗）

| job | 区域 | 地址 | 判定 |
| --- | --- | --- | --- |
| 0 | pvmfw（对照） | `0x35180000` | **可读**，`status=K` |
| 1 | isp_aoc | `0x35280000` | 不可读 |
| 2 | m85_image | `0x49380000` | 不可读 |
| 3 | sec_isp_load | `0xbf3fe000` | 不可读 |

两轮全部同步 fault、`copy_from_kernel_nofault` 干净拦截、设备全程存活。对照每轮都通过，方法有效。【实测】

## 3. 判定

九个安全岛/协处理器区 NS 侧全部封死，xPU 防火墙在这些区域配置正确。「BL31 或 XRSE 明文」从 DRAM 捡拾判死（`errata.md` 第 24 条）。可读固件只剩 pvmfw、adsp、ns_sensorhub 三个本来就不需要保密（或配置宽松）的，均不在解锁链上。

## 4. 副产品一：`0x35180000` = pvmfw 结案

【实测】DT `rsv_mem_pvmfw@35180000`（1 MiB，no-map=yes）窗口对齐。镜像画像：48 个 `hvc`、16 个 `eret`、0 个 `smc`、`ret` 2,381 次、含 SHA-256 K 常量表、无真实文本串（1,841 个"字符串"全是指令字节巧合）。头部形状 `msr` → `movz/movk` → `hvc #0` → `wfi` → `b .` 是 pvmfw 在 VM 内经 hypercall 与 XHEE 交互的运行形态。与 `bl31/bl2/tee/xloader/uefi` 分区镜像零字节匹配（分区全是 `f0debc9a` 加密容器，必然零匹配）。结案为 pvmfw，不在解锁链上。

## 5. 副产品二：`rsv_mem_tee` 头部是 CA 凭据表

【实测】`w_a0a00000.bin`（4 MiB，熵 6.9，93.45% 非零）头部为 `{CA 二进制路径, SHA-256 hex}` 配对序列：

| 偏移 | 路径 |
| --- | --- |
| `0x108` | `/vendor/bin/hw/vendor.xring.camera.provider-service` |
| `0x149` | `/odm/bin/mtd_mitee` |
| `0x2a9` | `/odm/bin/fidoca_mitee` |
| `0x409` | `/odm/bin/mlipayd_mitee` |
| `0x569` | `/odm/bin/misecmedia` |

每条路径后约 `0x120-0x160` 处跟 64 字符 hex 串（SHA-256 形状）。login=2「凭据运行身份」的实体化结构。与 `errata.md` 第 21 条的关系未定：实测执行层只查 exe 路径精确匹配，表内哈希字段是否参与校验未知。【未解决】

## 6. 副产品三：fastbootlog-ddr 环的内容画像

【实测】`jinghu-dump/2026-11-30/fastbootlog-ddr.txt`（2,338 行，跨 11 次开机）含三类 logfs 17 KiB 摘要之外的信息：

1. 函数指针泄露：`Cpu N: ApProcedure=0x6204C200/0x6204BFE0/0x63D0682C` 等。
2. 崩溃记录实证：`PC 0x000064252DD0 (0x000064250000+0x00002DD0) [ 1] ResetSystemRuntimeDxe.dll`——UEFI 崩溃会打印 PC + 模块基址偏移 + 模块名。
3. `DecompressLogoImageForTargetPanel(1) load logo_3200_2136.img: LogoCompressedData=0x341D3000, Size=0x2A000`——UEFI 每启 2.8 s 解 boot_logo 压缩流。boot_logo_a.img 里扫到多个 `0x78` 系列 zlib 头（`0xbc8` 处 `78da`、`0x18358` 处 `789c`、`0x10c89` 处 `7801`，首流在 `0x20` 处 `78e5`）。

boot_logo 写入面与崩溃触发面 2026-12-03 决定封存（前者几乎必砖，后者成本过高，见 `errata.md` 第 27 条）。事实留档。

## 7. 未解决

1. pvmfw 区是否 NS 可写。若可写，存在 pvmfw→pVM→XHEE hypercall 的投机链（XHEE 是内存保护执行点）。未测，链长，优先级低。
2. CA 凭据表是否可写、哈希字段是否参与校验。若可写且参与，可注册自有二进制为合法 CA 调 login=2 高价值 TA。未测。
3. 九区不可读的精确机制未分离：xPU 拒绝与总线译码洞在 NS 视角同形（都是同步 fault），但这九个区有 coprocessor 正常使用，不是洞，是 xPU。
