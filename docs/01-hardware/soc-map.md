# SoC 地图：玄戒 O1（jinghu）

本章回答三个问题：这颗 SoC 上有几个核、它们各自的固件谁装、AP 侧能不能看见它们的内存。
设备基线：小米平板 7 Ultra（`jinghu`，`hwproject 0x2`），系统 `OS4.0.5.0.XOXCN`，内核
`6.18.21-android17-5-g284297031c53-abogki553682993-4k`，`ro.boot.slot_suffix=_b`，
`ro.boot.flash.locked=1`。

术语：
- NOC（network on chip）：片上互连，本仓特指 arteris NoC 及其地址区间检查，越界访问以 DEC 错误上报，不是 MMU 行为。
- TZASC（TrustZone address space controller）：按物理地址区间划分安全/非安全属性的控制器。
- SMMU（system memory management unit）：设备侧 IOMMU，Arm SMMUv3，分 stage-1（每 master 页表）与 stage-2（hypervisor 侧）。
- TZPC（TrustZone protection controller）：按 master 给外设/地址窗打安全属性的控制器，O1 上由 XRSE 代写。
- carveout：DT `reserved-memory` 里声明、内核不纳入 buddy 的保留物理区。
- XRSE / XHEE / VDSP：见下表，分别指安全协处理器、EL2 hypervisor、视觉 DSP。

## 1. 三层特权结构

| 层 | 实体 | 入口 | 证据 |
| --- | --- | --- | --- |
| EL3 | BL31（镜像 ID 0x09，AArch64），SMC 服务号 `0xc3000000+(group<<8)+id` | `arm_smccc_smc` | 【实测】`jinghu-smc-surface.md:14`；`smc_fid` 编址 `platform/O1/common/smc_id/bl31_smc_id.h:30` |
| EL2 | XHEE（镜像 ID 0x0B，8 MiB），同时也是 pKVM 的 hyp | HVC，group 0x02 | 【实测】`kmod_protect.ko` 用 `0xc3000201/0202/0203` 走 `arm_smccc_1_2_hvc`（`jinghu-smc-fid-inventory.md:245`） |
| EL1-S | TEEOS（`rsv_mem_teeos`，192 MiB），内含 MiTEE、`hrot-svc`、`ta-mgr` | TA 会话 / FIDL | 【实测】`jinghu-xrse-mailbox.md:18`；`jinghu-xrse-deepdive.md:258` |
| EL1-NS | Linux 6.18.21，root 由 KernelSU 提供（`u:r:ksu:s0`） | 常规 | 【实测】全局 |

三条与解锁直接相关的事实：

1. LSM 与 SELinux 是 AP 侧唯一还能拦人的东西。内核树里没有能力检查，节点 mode 加 SELinux 标签就是全部权限模型（`jinghu-kernel-ioctl-audit.md:123`）。
2. `CONFIG_MODULE_SIG=y` 而 `CONFIG_MODULE_SIG_FORCE` 未设，root 可 `insmod` 未签名模块。这等于把「任意 SMC FID、任意 `EXPORT_SYMBOL`、任意 carveout `ioremap`」变成常规手段（`jinghu-coprocessor-surface.md:3`）。
3. `CONFIG_PANIC_ON_OOPS=y`，运行时 sysctl 可能为 0，一次 oops 是否重启取决于重启后的默认值（`jinghu-kernel-ioctl-audit.md:44`）。

## 2. 九个核：谁负责什么，谁能被运行时重装

总判：只有 ISP MCU（xrisp remoteproc）与 VDSP（Xtensa XRP）能在 Linux 起来之后装载未校验固件。其余七个核的固件在 Linux 起来之前由引导链从签名加密容器写进各自 carveout，内核侧连读取入口都没有。【实测】`jinghu-coprocessor-surface.md:6`

| 核 | 架构 | 镜像 ID | 大小 | AP 侧驱动 | AP 侧接口 | 能运行时重装 |
| --- | --- | --- | --- | --- | --- | --- |
| lpctrl | Cortex-M | 0x08 | 1 MiB | `lp_mdr.ko` 仅 DFX | 无固件入口 | 否 |
| xrse | Cortex-M85 | 0x03 | 864 KiB | `xrse.ko`（sysfs、secboot、RIP、DFX） | sysfs 只读、TA 会话、SMC | 否 |
| xspm | Cortex-M | 0x10 | 6 MiB | 无 | BL31 SMC（MDR） | 否 |
| xsps | Cortex-M | 0x11 | 8 MiB | 无 | 无 | 否 |
| xhee | AArch64 EL2 | 0x0B | 8 MiB | 仅内存借出/回收 | HVC group 0x02 | 否 |
| sensorhub | Cortex-M | 0x0D | 16 MiB | `shub_*.ko` 电源与数据面 | misc + IPC | 否 |
| adsp | 音频 DSP | 0x0F | 32 MiB | `adsp_boot_driver` 只上电 | 中断锁 | 否 |
| ISP MCU | 厂商 MCU | 0x15（安全）/`isp_firmware`（非安全） | 20 MiB / 3.5 MiB | `xr_isp.ko`、`cam_rproc` | `remoteproc`、v4l2 | 是（非安全路径无校验） |
| VDSP | Xtensa XRP | 无独立分区 | `sram.bin` 1743108 B + `srom0.bin` 692 B + `dram0.bin` 12880 B | `hpc_xrp_task.ko` | `/dev/xvp_queue` | 是（无校验） |
| NPU（对照） | 厂商 NPU | 0x0E | 2 MiB `npu_a.img` | `xring-hpc.ko` | TEE 代装 | 否（校验在 TA 内） |

九个核的固件容器格式统一：magic `0x123456789abcdef0`，header 0xD0 加 crypto header 0x1F0 加 key manifest 0x50，RSA-3072 PSS/SHA-256 覆盖 `[0,0x310)`，载荷 AES 加密，`0x19C` 一处 SHA-256。验签在 bootloader，密钥不在镜像里。【实测】`jinghu-coprocessor-surface.md:44`

## 3. 内存地图

### 3.1 LP SRAM：`0x0` 到 `0x200000`

xloader 的运行窗口，也是全机唯一一块 AP 三种 cache 属性都建表成功、读一个字节却全部失败的区域。它的不可读是权限级拦截，不是地址没译码：`memremap` 用 WB/WT/WC 三种属性各映射一次，映射全部建立，读取全部返回 `-14`（EFAULT）；VDSP 侧读两次直接死亡。NS 侧三重封死（AP 权限、VDSP 视野、互连属性）。【实测，勘误第 9 条】`jinghu-container-key-scan.md:187`、`errata.md:39`

推论有两条，都影响后续章节：LP SRAM 里的内容只能靠 JTAG 或 XRSE 侧固件取；容器 key 扫描的零命中不能把这个窗口算进去，它是扫描覆盖不到的 0.17%（`jinghu-container-key-scan.md:203`）。

### 3.2 保留区全表

下表取自设备 pull 的 `/sys/firmware/devicetree/base/reserved-memory`。【实测】`jinghu-secmem-unprotect-analysis.md:301`

| 节点 | 基址 | 大小 | no-map | 用途 |
| --- | --- | --- | --- | --- |
| `rsv_mem_pvmfw` | `0x35180000` | `0x100000` | 是 | pvmfw 1 MiB，pKVM 的 EL1 客户机 |
| `rsv_mem_teeos` | `0x35680000` | `0xC000000` | 是 | TEEOS 本体 192 MiB，含安全 SMMU 表 |
| `rsv_mem_tee` | `0xa0a00000` | `0x400000` | 否 | 4 MiB，TEE 共享内存候选 |
| `rsv_mem_secure_dtb` | `0xa1000000` | `0x40000` | 是 | 256 KiB 安全 DT |
| `rsv_mem_sec_isp_load` | `0xbf3fe000` | `0xc00000` | 是 | 12 MiB 安全 ISP 固件区 |
| `rsv_mem_sec_region` | `0xbfffe000` | `0x2000` | 是 | 8 KiB 安全边界页 |
| `rsv_mem_xhee` | `0x70010000` | `0x4000000` | 是 | 64 MiB XHEE 运行区 |
| `rsv_mem_bl31` | `0x42880000` | `0x400000` | 是 | 4 MiB BL31 |
| `rsv_mem_xrse` | `0x45480000` | `0x200000` | 是 | 2 MiB XRSE |
| `rsv_mem_sec_sensorhub` | `0x43e80000` | `0xe80000` | 是 | 14.5 MiB sensorhub 安全侧 |
| `rsv_mem_sec_lpctrl` | `0x45680000` | `0x100000` | 是 | 1 MiB lpctrl |

另有三块不在这张表里：

| 区域 | 基址 | 大小 | 依据 |
| --- | --- | --- | --- |
| LP SRAM | `0x0` | `0x200000` | 无 DT 节点，xloader 运行窗口 |
| ATF 共享区 | `0x42c78000` | `0x8000` | `FID_BL31_SHMEM_INFO` 返回，8 槽 × `0x1000`，驱动 `ioremap_cache` |
| adsp 三段 | `0x41680000`/`0x47D80000`/`0x49180000` | 10/20/2 MiB | `adsp_image`、`adsp_run`、`adsp_share` |

ADSP 与 sensorhub 的非安全侧不在上面任何一条里：`ns_sensorhub` 在 `0x44D00000` 加 7.5 MiB，内容加密。【实测】`jinghu-coprocessor-surface.md:141`

### 3.3 一处地址算术上的观察

`/proc/iomem` 里 `42480000-42c7ffff` 是一整段 reserved，紧接着 `42c80000` 起是 System RAM。把三段拼起来看：xsps 的 4 MiB carveout 在 `0x42480000`，`rsv_mem_bl31` 在 `0x42880000` 加 4 MiB，正好等于 `0x42c80000`；ATF 共享区 `0x42c78000` 加 `0x8000` 也正好落在这一段顶端。

所以共享区占的是 BL31 carveout 的最后 32 KiB。【推断】依据是两段地址首尾相接且共享区上界与 `42c80000` 严格相等（`jinghu-smc-surface.md:145`、`jinghu-shmem-attack-surface.md:22`）。这条如果成立，含义是 ATF 的共享缓冲与 BL31 的代码数据同属一块 no-map 区，AP 侧 `memremap` 成功只是因为 BL31 主动把这块交出来。

### 3.4 协处理器的地址视野

各核在总线上是 arteris NoC 的 master，`/proc/device-tree/arteris-noc@10560000` 的 mid 表如下。【实测】`jinghu-coprocessor-surface.md:141`

| mid | master | mid | master |
| --- | --- | --- | --- |
| 2 | sensor_mcu | 10 | ufs_ctrl |
| 3 | sensor_dma | 19 | xrse_m85 |
| 4 | dsp | 20 | xrse_dma |
| 6 | adsp_dma | 63 | isp_mcu |
| 7 | lpis_dma | 64 | isp_dma |
| | | 66 | vdsp_mcu |
| | | 67 | vdsp_dma |

这十一个 master 里只有两个挂 SMMU：ISP 走 `media2_smmu`（SID 3、5、6、7，安全侧 SID 1），VDSP 走 `npu_smmu`（SID `0x0d`、`0x13`）。其余核靠互连属性与 TZASC 隔离，没有页表这一层。`drivers/smmu/xring_smmuv3.c:54` 的 `disable_bypass = true` 决定了默认行为：没有 domain 的 stream 直接 abort，不做恒等映射旁路。【实测】

## 4. 防火墙体系

O1 上拦人的是四层装置，不同层的失败长得不一样，这一点决定了怎么判实验结论。

### 4.1 第一层：互连地址区间检查（NOC DEC）

E1 实验：SECMEM TA 接受一块 2 MB 对齐的 order-9 块（`nr_pages=512`）并返回 sfd，随后该块从 NS 侧消失；NS 侧再访问，得到同步外部中止。【实测】`jinghu-smmu-firewall-map.md:190`

```text
ESR      0x96000410   (外部中止，ISV=1)
noc intr 0x3
ErrLog0  0x803f0100   ErrCode 0x1 = DEC
ErrLog1  0x4800       initflow cpu2main_data_p0_axi4_256_r
                      targetflow main2ddr_data_p0_axi4_128_r
ErrLog7  security 0x1 = NonSecure
```

判读：拦截发生在互连的地址检查上，不在 SMMU。SMMU 的问题会长成 event `0x10`（translation fault），而不是 DEC。NoC 基址 `0xf0200000`，错误寄存器在 `0xf0200100+0x20e0`。

编程方是 XHEE：`sga_heap.c:376`、`cga_heap.c:204`、`cpa_heap.c:733` 在分配时发 `arm_smccc_hvc(FID_XHEE_MEM_LEND, page_phys, PAGE_SIZE, ...)`（`xr_heap_tee_ops.c:147`）。

### 4.2 第二层：SMMU stage-2

pvmfw 不建 stage-2，它自己是 pKVM 的 EL1 客户机，全部内存动作只有两条：给自己建 stage-1，再用 HVC 请求 hyp 把 payload 页从 host 的 stage-2 里 unshare。【实测】`jinghu-pvmfw-audit.md:10`

因此 carveout 的 stage-2 保护范围不在这 1 MiB 镜像里，它在 hyp。EL1 侧没有改 `VTTBR_EL2`/`VTCR_EL2` 的路径，从 EL1 绕开 stage-2 读 carveout 不成立。【已否决】`jinghu-pvmfw-audit.md:20`

### 4.3 第三层：SMMU stage-1（每 master）

ISP 侧：`media2_smmu@E5400000` 加 `0x20000`，TCU 在 `0xE5600000`，TBU 四组；IDR5 `0x200072` 给出 OAS=2，即 40 位物理地址。谁写表分四种：Linux DMA 映射写 SID 3；安全缓冲由 xrisp TA 写 SID 1（表在 TEEOS，`STRTAB_BASE=0x358de000` 去掉 bit62 后落 `rsv_mem_teeos`）；非安全 cmabuf 由 xrisp TA cmd 7/8 直映；secmem 安全堆走 `Tee_secmem_smmu_mmap`（master_key 1）。【实测】`jinghu-smmu-firewall-map.md:17`、`:67`

内核页表对物理地址无过滤：`xring_io_pgtable.c:66` 只检查 IOVA 下界，`paddr` 在 `:88`/`:131` 只做 `PADDR_MASK` 掩码。PTE 写什么就译什么。【实测】

VDSP 侧：`npu_smmu@E9400000`，2 MiB，`hpc_xrp` 的 `iommus = <&npu_smmu 0x0d 0x13>`，只用 stage-1，与设备默认 DMA domain 同一张表。DSP 发的地址是 IOVA，物理地址与 IOVA 是两套编号。【实测】`jinghu-vdsp-reverse.md:257`

### 4.4 第四层：TZPC 与 master 安全属性

`bl31_smc_id.h:59` 定义 `BL31_TZPC_GROUP 0x19`，`:287` 定义 `FID_XRSE_TZPC_SET`，按 `make_fid` 算得 `0xc3001900`，参数是 `(case, attr, lock)`。内核树无调用者。【实测】

运行时序列（切相机会话时）：`tzpc set: case[0x4], attr[0x3c], lock[0xa5]!` → `xrse_vote_on` → mailbox 往返 → `tzpc set successful!` → `xrse_vote_off`，调用者是 XRSE 自己（`mitee-live.log:2130-2150`）。反方向见过 attr `0xc3`（`v1walk.out:1646`）。

`0x3c` 与 `0xc3` 按位互补，并集 `0xff`，所以 attr 大概率是 8 位 master 掩码；`lock` 是固定键；`case` 选 bank。【推断】地址候选两处：PERI 配置窗 `0xEC000000-0xEC00FFFF`（中）与 LPS 域 `0xE0000000-0xE0020FFF`（低），DT 无 tzpc 节点，`/proc/iomem` 只有整段保留。

### 4.5 一条排除

`border_prot_mem1..6` 不是防火墙寄存器：mem1 `0x2ffffe000`/8 KiB、mem2 `0x83fffe000`/8 KiB、mem3 到 mem6 base 为 0，形态是 DRAM 顶端守卫页。【已否决】`jinghu-smmu-firewall-map.md:210`

## 5. 一条不属于攻击面的窗口

`0xbe000000` 起 12 MiB 是 MediaTek MT6639 connsys MCU 写进 EMI 的 coredump，sha256 `c086fb43c900c00b2161d07674a24bcd755d0f9f425e092b802f04faeca14ada`。头结构：`0x00` 为描述项宽度 8，`0x14` 为 `0x19f8`（831×8 字节），`0x18` 为段数 6；六段 `_ROM 0x00800000/0x58000`、`_ILM 0x00900000/0x20000`、`_DLM 0x02200000/0x70000`、`SRAM 0x00400000/0x14000`、`CI_M 0x7c050000/0xc000`、`CRAM 0xe0000000/0x190000`；`0x10000` 起 831 条 `{u32 addr;u32 len}`。【实测】`jinghu-coprocessor-surface.md:220`

它曾被怀疑是「外部 CM4 的固件装载面」，实测是 WiFi/BT 固件的崩溃转储，`btmtk_proj_sp_debug.c:36` 的 `REMAP_DLM` 与 `connsys_coredump.c:116-117` 的 DUMP_TYPE_ILM/DLM 两处代码对得上。【已否决】

## 6. 未解决

| 项 | 卡在哪 | 下一步 |
| --- | --- | --- |
| 七核互连防火墙的实际范围 | AP 侧无寄存器访问路径，DT 无节点 | JTAG，或走 `xrse_secboot_verify` 一类安全世界入口 |
| TZPC 的 case 编号与地址基址 | 只观测到 case 4 一次 | 发 `0xc3001900` 带不同 case，看 XRSE 日志回显 |
| ATF 共享区是否真在 BL31 carveout 尾部 | 只有地址算术 | 用 `FID_BL31_SHMEM_INFO` 返回值与 DT `rsv_mem_bl31` 交叉核 |
| `rsv_mem_xspm` 节点名 `@42080000` 与 reg `0x45780000` 不一致 | 两处来源冲突 | 重新 pull 一次 DT 并逐字节比对 |
| LP SRAM 的内容 | 三重封死，读不到 | 见第 3.1 节，只能从安全侧取 |
