# 内核攻击面：CVE 候选、ioctl 面、SMC 服务面、共享区与安全内存

本章按「从哪进来」组织：用户态节点、内核模块导出、EL3 服务、安全世界 TA。每节先给可达性，再给已裁决的死活。
硬件层的地址与防火墙见 `docs/01-hardware/soc-map.md`；逐方向死因汇总见 `docs/05-surface/dead-ends.md`。

全部实测在同一台机：0586D49041A00540，内核 `6.18.21-android17-5-g284297031c53-abogki553682993-4k`，root 由 KernelSU 提供（`u:r:ksu:s0`，内存态，重启即失，重拿 18 到 60 s）。

## 1. 三条进入路径

| 路径 | 门槛 | 打开的东西 |
| --- | --- | --- |
| 用户态 ioctl / sysfs | 节点权限位加 SELinux 标签 | 九个 A 级面，单个节点一条命令流 |
| 内核模块 | `insmod` 需要 root | 全部 SMC、HVC、`EXPORT_SYMBOL`、`iommu_map`、`memremap` |
| 内核已有代码 | 无 | 驱动自己替用户发安全世界调用（xrisp cmd 7、secmem alloc） |

第二条是全战役的支点：`/proc/config.gz` 里 `CONFIG_MODULE_SIG=y`、`CONFIG_MODULE_SIG_FORCE` 未设、`CONFIG_MODULES=y`，内核无 `CONFIG_DEVMEM`。所以 root 能装未签名模块，模块能发 SMC。整条链的代价只有一次 modprobe 加一个 27 KiB 的 .ko。【实测】`jinghu-coprocessor-surface.md:210`

模块装载本身有个坑：kCFI 会校验函数指针类型哈希，`initcall_t = 0x6fbb3035`、kthread 入口 `int (void*) = 0xc069e464`，哈希不对直接 Oops：

```text
CFI failure at kthread+0x114/0x154 (target: smcf_thread+0x0/0x17c [smcfzc000]; expected type: 0xc069e464)
```

【实测】`jinghu-smc-surface.md:58`

```mermaid
flowchart TD
    u["用户态（shell / 服务）"] -->|"节点 mode + SELinux 标签"| k["内核：root 可 insmod 未签名模块，kCFI 校验函数类型哈希"]
    k -->|"SMC 434 个 FID / HVC 0xc300020x"| e["EL3：BL31 与 XHEE"]
    k -->|"/dev/tee0 login 门 + RPC"| s["安全世界：MiTEE TA"]
    e --- e1["26 个活跃 FID；7 个写类 FID 零参数返回 0"]
    s --- s1["fbe / heap / hpc 单会话 0xffff000d"]
    s --- s2["SECMEM TA：内核侧地址零校验"]
    s --- s3["XRSE TA：任意 8 位 func，载荷形状钉死"]
```

图注：补充 §1 的三条进入路径与 EL3、安全世界两端的对应，门槛与数字取自 §1、§4、§7、§8。

## 2. 内核 CVE 候选与复核

四个候选全部来自源码审查，没有一个对应已发布的 CVE。分级用 CVSS 3.1 自评。

### 2.1 A：`hpc-rpmsg` 的 IOVA 长度分叉

`hpc_mem.c:317` 按 `buf->size` 在 gen_pool 里分配 IOVA，`:324` 用 `iommu_map_sgtable` 按整张 sgt（即 `dmabuf->size`）建映射，两个长度来源不同；`xring_io_pgtable.c:51` 的 map 没有 `-EEXIST` 检查（上游有），重叠映射会被覆盖。【实测】

六处可疑点：

| 编号 | 位置 | 现象 |
| --- | --- | --- |
| G1 | `hpc_mem.c:120` | 空闲段查找用单向 `<` 比较 |
| G2 | `hpc_mem.c:311` | 分配长度取 `buf->size` |
| G3 | `hpc_mem.c:349` | 映射长度取 sgt，与 G2 不同源 |
| G4 | `hpc_mem.c:355` 对 `:369` | unmap 用 `dmabuf->size`，free 用 `buf->size` |
| G5 | `hpc_mem.c:491`、`:49` | 堆的 pid 与 ref 字段写了从不读 |
| G6 | `hpc_mem.c:556` | `put_map_mcu_iova` 的偏移换算不一致 |

`flag4k` 分支把 `hdev->dma_handle` 映射进用户 IOVA，但 `dma_va` 全树没人读，那是一张死页。CVSS 7.5（AC:H；若能证明 first-fit 顺序则 8.4）。CPU 侧没有内核读写原语，只能经 NPU 的 DMA 做越界。【实测】`jinghu-kernel-cve-candidates.md:60`

实测判词：**idle 手机上不可达，这个方向在解释器不运行时是死的。** `open("/dev/hpc-rpmsg")` 返回 `ENODEV`，`xrisp-rproc` 是 `offline`，`/sys/bus/rpmsg/devices/` 空；节点实际 dev_t 是 10,290，不是源码里的值。前提要加一条「ISP 或 HPC 固件已运行」。【实测】`jinghu-kernel-cve-verification.md:14`

### 2.2 B：`xrisp_cdm` 的 `size=0`

`xrisp_cam_ctrl.c:250` 写的是 `kzalloc(cmd->size)`，只校验上界不校验下界，`size=0` 让 `kzalloc(0)` 走 `ZERO_SIZE_PTR`，随后按结构体大小写入即踩空；`size < struct` 时越界读。【实测】

真机确认一发即 oops，进程 SIGSEGV，内核活着：

```text
Internal error: UBSAN: unrecognized failure code: 00000000f2005549 [#1]
```

命令字是 `_IOWR('X',0x99..0x9c,16)`，`CAMERA_IOC_CMD_SENSOR_POWER_UP=1`、`POWER_DOWN=2`、`POWER_SET_SIZE_MAX=320`，路径 `ioctl(fd, 0xc010589c, &arg)` 加 `op_code=1` 加 `size=0`。CVSS 4.7，单打开者（`/dev/video0` 0660 system:camera）。忙分支返回 `atomic_cmpxchg` 旧值，触发 `vfs_open` 的 `WARN_ON_ONCE`，被夹成 `-EINVAL`。【实测】`jinghu-kernel-cve-verification.md:52`

### 2.3 C：`slot_bootable` 的整字写

`ab_slot_bootable_ctrl.c:66`、`:68` 对 POR 寄存器做整字写，没有读改写，一次写清掉另外 30 位，含 `SYS_CTRL_POR_REG_SC_REG_USEC0`。【实测】

实测只做到读侧：设备上 `A_bootable=1`、`B_bootable=1`，节点 0600 root，shell 拿 `EACCES`；空写与 34 字节写都返回 `EINVAL`，状态不变。写侧仍是源码结论。CVSS 5.3（需 root）。【实测】`jinghu-kernel-cve-verification.md:96`

### 2.4 D：`camlog` 的长度混用

`cam_sky.c:192` 的 `copy_to_user` 用内核侧字符串长度，忽略调用者给的缓冲长度，`/dev/camlog` 是 0666 root:root。【实测，仅源码】

### 2.5 一个勘误

早期把 CVE-2026-64560 与本机内核关联、把 49881 当成候选，两条都不成立：前者是上游 `posix-cpu-timers`，后者是 Telecom 的逻辑缺陷。本机相关的是 CVE-2026-98260（`de_thread` UAF），不是本章任何候选。【勘误第 18 条】`errata.md:63`

真机运行时环境：`panic=0`、`panic_on_oops=0`、`tainted=4613`，cmdline 带 `ftrace_dump_on_oops`、`mtdoops.devname=/dev/block/by-name/oops`、`loglevel=7`；`/proc/config.gz` 里 `CONFIG_PANIC_ON_OOPS=y`，与运行时值相反，说明是运行时改的。【实测】`jinghu-kernel-cve-verification.md:120`

## 3. ioctl 面

规模：92 个目录、1715 个 `.c`、295 个 `file_operations`。全树 `capable()`/`ns_capable()`/`CAP_SYS_ADMIN` 只有 3 处命中，2 处与本方向无关。权限模型就是「节点 mode 加 SELinux 标签」，没有 capability 检查兜底。【实测】`jinghu-kernel-ioctl-audit.md:130`

0444 节点不构成只读限制：`ioctl()` 不受 open 模式约束，只要 `f_op` 有 `unlocked_ioctl`，只读打开照样下发写类命令。七个这样的节点：`hpc-cdev`、`hpc-heap`、`ocm-buf`、`xvp_queue`、`xr_dmabuf_helper`、`xr_meminfo`、`hpc-aon`。【实测】

| 节点 | mode / 标签 | 驱动 | 命令面 | 定级 |
| --- | --- | --- | --- | --- |
| `/dev/hpc-rpmsg` | 0666 npu_device | `hpc_rpmsg.ko` | `_IO('X',0..2)` 加 `write` 任意字节 | A1 高危 |
| `/dev/hpc-cdev` | 0444 npu_device | `hpc_cdev.ko` | `_IO('X',0)` 引导、`_IOWR('X',2)` 温度 | A2 中 |
| `/dev/hpc-aon` | 0440 hpc_aon_device | `hpc_aon.ko` | `_IO('X',0/1)` AON 固件装卸 | A3 |
| `/dev/camlog` | 0666 root:root | `cameralog.ko` | `'M'` 1..7 | A4 中 |
| `/dev/edr_device` | 0660 system:camera | 无 | `EDR_CMD_DUMP_MDR_LOG` 加路径 | A5 低（`CONFIG_XRING_DEBUG` 未开） |
| `/dev/video0` | 0660 system:camera | `xrisp_cdm` | `vidioc_default` | A6 中 |
| `/sys/class/.../npu_freq_qos_min|max` | 0666，缺 `.owner` | `npu_freq_qos.ko` | 写即调频 | A7 |
| `/dev/ocm-buf` | 0444 npu_device | `ocm_buf.ko` | `OCM_ALLOC` | B1 耗尽 |
| `/dev/xrp-mdr` | 0666 npu_service_device | `xrp_mdr.ko` | `mmap` DSP 日志环 | B3 泄露 |
| `/dev/xvp_queue` | 0444 npu_device | `xrp_task.ko` | `XRP_IOCTL_*` | B |
| `/dev/slot_bootable` | 0600 root:root major 498 | 无 | 整字写 | C |
| `/dev/xrisp-reg`、`/dev/xrisp-rproc`、`/dev/xrisp_ramlog` | 0600 root:root | 无 | 寄存器读写 | 加固清单 |

【实测】`jinghu-kernel-ioctl-audit.md:57`

分级表 A1 到 A7 是七条带原语的路径，不依赖 root 的排在前面，顺序是 A1、A4、A7、A6、A5、A2、A3，B 类跟进，C 与 D 归加固清单。【实测】`jinghu-kernel-ioctl-audit.md:312`

缓解现状：`CONFIG_ARM64_PAN=y`、`EPAN=y`、`SW_TTBR0_PAN=y`，所以内核不直接解引用用户指针；A6 的 oops 是内核自己算出的地址，不是用户指针。

## 4. SMC 服务面

编址规则（`bl31_smc_id.h:85`）：

```c
#define make_fid(group, id)  ((((OEM_BASE << 16) + group) << 8) + id)   /* OEM_BASE = 0xc3 */
```

头文件定义 48 个分组（`0x00` base 到 `0x2e` test，`FID_ATF_MAXGROUP = 0x2f`），140 条具名 FID。静态扫描 331 个 `.ko` 得到 130 个带调用证据的 SMCCC 形状常量，75 个能在头文件里找到名字，55 个不能。【实测】`jinghu-smc-fid-inventory.md:8`

真机扫了 434 个不同 FID，26 个活跃，全部落在 `0xc300_0000-0xc300_2fff`；26 个全部能在头文件里找到名字，说明该头文件对 EL3 实际导出的服务是完整的。【实测】`jinghu-smc-surface.md:8`

返回码：

| 值 | 含义 |
| --- | --- |
| `0` | 成功，26 个活跃 FID 里的 19 个 |
| `0xffffffffffffffff` | 服务不存在，或参数被拒，两种无法区分 |
| `0xfffffffffffffffb` | `-5`，`-EIO` |

第二种与第三种同形是这批数据的盲点：408 个「死 FID」里混着一批「存在但要参数」的服务，具体多少不知道。

活跃表（零参数调用）：

| FID | 名字 | 返回 |
| --- | --- | --- |
| `0xc3000300` | `FID_BL31_SHMEM_INFO` | `0x42c78000`、`0x8000`、8 槽 |
| `0xc3001502` | `FID_BL31_CPU_REG_READ_SYSREG` | `x1=0` → `0x72b8c`，`x1=1` → `0xffe34470` |
| `0xc3000902` | `DDR_PROFILE_MONITOR` | `0x208c08` |
| `0xc3001d00` | `IOC_CONFIG_GET` | `0x14` |
| `0xc3002300` | `GPU_POWER_GET` | r2 = `0x1` |
| `0xc3002400` | `CPU_PROFILE_GET` | `[0, 0x12c000, 0x267, 0x2ee]` |
| `0xc3002703` / `0xc3002704` | `XRSE_RIP_REALTIME/STATUS_REQUEST` | r1 = `0x5a5a5a5a5a5a5a5a`，r2 = `0x5a5a`（poison 字节） |
| `0xc3000901` | `DDR_CLOCK_GATE` | `-5` |

【实测】`jinghu-smc-surface.md:76`

七条写类 FID（`0xc3001503 WRITE_SYSREG`、`0xc3001d01 IOC_CONFIG_SET`、`0xc3001d03 IOC_FUNC_SET`、`0xc3002101 SET_RET_MODE`、`0xc3002200/2201 HWLOCK`、`0xc3002c00 PINCTRL`）用零参数调用全部返回 0，说明分发器不做「参数非零」校验就进 handler。没有对任何写类做过非零参数探测。【实测】

唯一确认「参数影响返回值」的服务是 `0xc3001502`：`x1=0` 与 `x1=1` 返回不同，`x1>=2` 的批量调用两次都伴随整机复位（干净重启，`/sys/fs/pstore` 空，符合 EL3 平台看门狗硬复位）。同期另一 worker 在做 NV 备份与固件切换，归因未做实，按红线停在这里。【实测】

覆盖缺口要写清楚：`0x8000_0000-0x8fff_ffff`（FF-A FID 空间）下发 0 条，`0xc000_0000-0xc2ff_ffff` 下发 0 条，`0xc300_3000` 以上只有头文件具名的几个。这三段是空白，不是「确认无服务」。【未解决】

HVC 侧是另一张表，按 conduit 分开记：`kmod_protect.ko` 的 `transfer_to_xhee` 走 `arm_smccc_1_2_hvc`，`0xc3000201/0202/0203` 是 XHEE 的模块移交（`struct module *` 派生信息，0x38 字节，7 个 8 字节字段，在模块 init 前、init 后、释放前三处发）。`0xc3000300`/`0301` 在 HVC 上是 XHEE 的 schedgenius 服务，数值与 BL31 的 `SHMEM_INFO`/`SHMEM_TEST_IN` 相同，混着记会把两条无关服务当成一条。【实测】`jinghu-smc-fid-inventory.md:245`

XHEE 那一组在 OSS 头文件里是空缺的，`0x2a`（`BL31_XHEE_GROUP`）只有 `FID_XHEE_ENABLED_STATUS = 0xc3002a00` 一条，331 个模块里零调用点，两个独立扫描器（CFG 数据流加原始 move wide 配对）都扫不到。想碰 XHEE，入口在 `0xc300020x`。【实测，勘误第 12 条】

## 5. BL31 共享区：协议清楚，任意读写已死

`FID_BL31_SHMEM_INFO` 交出物理基址 `0x42c78000`、长度 `0x8000`、8 个槽、每槽 `0x1000`。这块在 `/proc/iomem` 里是 `42480000-42c7ffff : reserved` 的尾部，`0x42c78000 + 0x8000 = 0x42c80000` 正好接上 System RAM，所以 `memremap` 安全。【实测】`jinghu-smc-surface.md:126`

驱动侧：`atf_shmem.c:210-216` 只检查 `paddr != 0`、`size != 0`、`buff_nums <= 32`，无范围校验；`:218` 算 `size / buff_nums`；`:220` `ioremap_cache`；`:118-121` 校验 `buf==NULL`、`size==0`、`size>per_size`；`:128-131` 拒绝中断上下文；`:173` 无论成败都 `memset(slot,0,0x1000)`。类型常量在 `atf_shmem.h:23-25`：IN `0x5F171A06`、OUT `0x00204081`、INOUT `0x5F375A87`。【实测】

参数语义是 `(index, len, type)`，`atf_shmem.c:111` 的 `smc_shm_mode` 展开成 `arm_smccc_smc(fid, index, buf_size, type, x4, 0,0,0)`。x1 是共享区里的**下标**，不是地址，BL31 自己算 `base + per_size * index`。要拿到任意读，需要的是「下标越界没被检查」，不是「指针被解引用」。【实测】`jinghu-smc-surface.md:150`

零售固件里 `smc_shm_mode` 有 6 个模块、7 个调用点，缓冲内容全部是定长记录或固定头部：

| 模块 | FID | 缓冲内容 |
| --- | --- | --- |
| `cpu_stats.ko` `.text+0xad4` | `0xc3002401` | u32 count 加 count 条 8 字节记录 |
| `l3_devfreq.ko` `.text+0x928` | `0xc3002401` | 同类输出记录 |
| `xr_gpufreq.ko` `.text+0x1960` | `0xc3002302` | 同类输出记录 |
| `npu_freq_drv.ko` `.text+0x54c` | `0xc3002502` | 同类输出记录 |
| `efuse.ko` `.text+0xa4` | `0xc3000100` | 前 4 字节 field_id，其余输出 |
| `efuse.ko` `.text+0x1d8` | `0xc3000101` | 调用者的 `u8 *`，TYPE_IN，无调用者 |
| `xr_ip_freq_trace.ko` `.text+0xb4` | `0xc3002303` | 栈上 100 字节清零区 |

【实测】`jinghu-shmem-attack-surface.md:35`

没有任何一处把缓冲内容当指针交给 BL31。唯一「内容完全由调用者决定」的接口是 `FID_BL31_EFUSE_WR`（TYPE_IN），它在零售固件里没有调用者，只有 `__ksymtab` 导出。【已否决，勘误第 11 条】

早先「BL31 对所有 shm 模式调用回全 `0xff`」这个结论要打折：探针有三处与驱动形状不符（`x5` 传了驱动不会传的值、槽内容没预填、efuse 的 `field_id` 放在 x5 而驱动写在缓冲头）。按驱动形状重做后仍是全拒，但拒绝的原因不能归给参数校验：BL31 连自己的 `SHMEM_TEST_*` 也拒。【实测】`jinghu-smc-surface.md:140`

还剩一条活线：共享区最后 2 KiB（`0x42c7f800`）有非零数据，两次 boot、WB 与 WC 映射共 4 次采样逐字节一致，AP 能改这段。它是不是 BL31 自己的结构，改了会不会影响 BL31 的状态机，没有证据。【未解决】`jinghu-shmem-attack-surface.md:12`

## 6. TZPC：master 属性控制器

`bl31_smc_id.h:59` `BL31_TZPC_GROUP 0x19`，`:287` `FID_XRSE_TZPC_SET = make_fid(0x19, 0)` 即 `0xc3001900`（紧邻注释写的 `0xc3001800~0xc30018ff` 是旧分组抄错，以宏为准）。内核里没有调用者，全树只出现在定义处。【实测】`jinghu-smmu-firewall-map.md:148`

运行时语义（`mitee-live.log:2130-2136`，调用者是 XRSE，标签 `02236.02269`，紧跟 xrisp TA 的 `switch_mode`）：

```text
tzpc set: case[0x4], attr[0x3c], lock[0xa5]!
xrse_vote_on: vote power on success. cnt = 1
tzpc set successful!
```

| 字段 | 观测值 | 解读 |
| --- | --- | --- |
| `case` | `0x4` | 选一组 master 或寄存器 bank，与 ISP 的 secmode 绑定（推断，高置信） |
| `attr` | `0x3c` 进安全 / `0xc3` 回非安全 | 8 位 master 掩码，两组互补且并集 `0xff`（推断，高置信） |
| `lock` | `0xa5` | 固定解锁键，两次调用不变（推断，中置信） |

【实测】`jinghu-smmu-firewall-map.md:160`

互补掩码是判据：如果 attr 是区间属性（读/写/安全），进与出不会刚好把 8 个 bit 分完；这更像 8 个 master 各占一位、`case` 选 bank 的标准 TZPC DECPROT 结构。

基址候选两个，没有证据二选一：PERI 配置窗 `0xEC000000-0xEC00FFFF`（`pclk_peri_tzpc` 挂在 `clk_pericfg_bus_ini` 上，`clk-o1.c:1537`），或 LPS 常开域 `0xE0000000-0xE0020FFF`。DT 无 tzpc 节点，`/proc/iomem` 只有整段保留。【未解决】

## 7. 安全内存：SECMEM TA 与 XHEE

### 7.1 两条命令形状

TA `a734eed9-d6a1-4244-aa50-7c99719e6b6b`。`cmd=0x1 / 0x100 / 0x10000` 的 payload 是 `{u64 addr, u32 nr_pages}` 数组，`nents` 与 `type` 走 VALUE 参数，返回 sfd；`type` 是堆类别枚举（1 CMA / 2 CARVEOUT / 3 CPA / 4 CGA / 5 SGA / 6 SYSTEM），方向由 `func` 编码。`cmd=0x1000000`（heapinfo）的 payload 是 `{u32 heap_case, phys_addr_t heap_base, size_t heap_size}` 数组，入口 `xr_send_heapinfo()` 是 `EXPORT_SYMBOL`（`xr_heap_tee_ops.c:248`）。【实测】`jinghu-physaddr-shm-survey.md:16`

内核侧对地址零校验，所以「任意物理地址进安全世界」这条最短路径在模块面上是通的。

### 7.2 六条底数与字面链的死因

| 编号 | 事实 | 结果 |
| --- | --- | --- |
| F1 | 无 heapinfo，4 KB buddy 页，`cmd=0x1 type=5 nr_pages=1` | `0xffff0007` BAD_STATE |
| F2 | `cmd=0x1000000` 直调，base 填 0 或填自己的 PA | `param[3].a=0`，`sfd=0x0` |
| F3 | 先 heapinfo(case, base=自己的 PA)，再发 `cmd=0x1 type=5` | 仍 BAD_STATE |
| F4 | 用 `heapinfo(case=6, base=自己的页, size=0x1000)` 覆盖后 | 合法 case 6 分配立刻变 BAD_STATE；覆盖前成功 |
| F5 | 同一 boot 内 132 次 `cmd=0x1 type=5` 与 132 次 `cmd=0x10` | 全部 `Exec TEE CMD success` |
| F6 | 导出的 `xr_send_heapinfo` 发出 memref 长度 0 | TA 回 BAD_STATE |

【实测】`jinghu-secmem-unprotect-analysis.md:28`

F4 是唯一一条「攻击者能影响安全世界判定」的实证：窗口归属这个 gate 可被覆盖。字面链「注册窗口盖住 TEE carveout → 触发 unprotect → 安全内存掉保护」仍然死，死在结构上：unprotect 命令（`0x10`/`0x1000`/`0x100000`）的线上载荷只有一个 sfd，没有 memref、没有地址、没有 type；heapinfo 的 `0x1000000` 不产生 sfd（`0x1000000 & 0x10101 == 0`，F2 实测 `sfd=0`）。窗口与 FREE 之间缺一个句柄，没有接口把窗口翻译成句柄。【已否决】`jinghu-secmem-unprotect-analysis.md:327`

比 case/type 更早的一层：驱动在 ALLOC 前发 EL3 的 `FID_XHEE_MEM_LEND`，FREE 后发 `MEM_RECLAIM`（`xr_heap_tee_ops.c:147`）。探针直调 TA 把这层绕过了；绕过之后硬件分区是否真放开，未知。【实测】

而实测已经给出反面答案：TEE carveout 在运行时用 XHEE RECLAIM 掉不了启动期保护，LEND 接受，读仍然死在 NOC DEC 上。【实测，勘误第 10 条】`errata.md:42`

还剩一个未解矛盾：F6 说装机用的 sender 发的是长度 0 的坏 memref，F5 说 132 次真实分配又确实通过了窗口判据。两者不能同时成立，除非还有第二条 heapinfo 路径。【未解决】`jinghu-secmem-unprotect-analysis.md:40`

## 8. XRSE TA：8 位功能号可达，无区分度

secboot TA（`82d80280-2185-4e69-b505-9acc9b32f87e`）对内核暴露一个「任意 8 位功能号」的入口：`get_info` 把一个 `VALUE_INPUT` 的 `cmd` 放进 `invoke_arg.func`，配 16 字节定长输出，路上没有白名单。日志显示 `0xa5b0ca32` 表示未知命令。【实测】`jinghu-xrse-deepdive.md:290`

可达但没用的原因：载荷形状钉死，两个输入 param 全空，输出定长，扫不出区分度。这一点由 `xrsinv` wave2 直接实证：借会话进了 fbe TA，256 次 invoke 全部 `origin=4`，256 个 func 返回同一个 `0xffff0006`。

| TA | uuid | 自己 open | 判词 |
| --- | --- | --- | --- |
| fbe | `644c9648-91e6-49db-83ca-84bec6043108` | `0xffff000d` | 存在，单会话，被 `fbe.ko` 持有 |
| heap | `a734eed9-d6a1-4244-aa50-7c99719e6b6b` | PUBLIC 被拒，REE_KERNEL 后 BUSY | 存在，单会话 |
| hpc | `8aaaf201-2480-0000-abe2-0002a5d5c518` | `0xffff000d` | 存在（首次实证），单会话 |
| hrot | 无 uuid | 未跑 | 非 GP TA，不可达 |
| 对照：随机 uuid | 无 | `0xffff0008` | 不存在 |

【实测】`jinghu-xrsinv-wave2-results.md:12`

对照组是这张表的支点：同样路径上「没有这个 TA」长成 `0xffff0008`，所以三个 `0xffff000d` 不是通用失败，是各自的单会话被内核客户端在 probe 阶段就占住了。三个 boot、最早 66 s 已经 BUSY，所以「什么时候插进去才有窗口」这个问题的答案是没有窗口。【实测】

`xrse_secboot_verify(u8 cmd, u32 image_id, u32 subimage_id, const struct sb_addr_info *src, const struct sb_addr_info *dst)` 是 `EXPORT_SYMBOL`，出货 `.ko` 的验签白名单是 `0x10` 到 `0x13`，三段落在 `0x11`-`0x13`，任何内核模块都能带自己的物理地址调。`sb_addr_info` 这个「一个 64 位地址加一个 `in_ddr` 选择器」的黄金形状全树只有这一处，没有第二个实例。【实测】`jinghu-physaddr-shm-survey.md:8`

0x14/0x15 不是多镜像三段式的一部分：`.text 0x196c` 的 `sub w9,w21,#0x14` 加 `cmn w9,#5` 加 `b.hi` 把白名单卡在 `0x10`-`0x13`，`0x14`/`0x15` 走到 `printk "cmd:%d not supported!"` 加 `-EINVAL`。而「0x14/0x15 被识别」这类旧证据不成立：空参数对着任意命令号都回 BAD_PARAMETERS。【已否决，勘误第 15 条】`jinghu-xrse-deepdive.md:34`

DICE 四条命令（`0x5A`/`0xA5`/`0x3C`/`0xC3`）在 XRSE TA 里全部返回 `0xa5b0ca32`（未知命令），这条方向 Closed。【已否决，勘误第 16 条】

## 9. 未解决

| 项 | 卡点 |
| --- | --- |
| 共享区尾 2 KiB 是不是 BL31 的状态 | 需要 BL31 明文或一次畸形写加观察 |
| `x1>=2` 复位到底是不是 `CPU_REG_READ_SYSREG` 引起 | 需隔离窗口，设备独占 |
| FF-A FID 空间（`0x8xxx_xxxx`）有没有服务 | 0 条下发，属空白 |
| hpc-rpmsg 的 IOVA 分叉能不能在固件运行时打出来 | 需先让 ISP 或 HPC 上线，且 `/sys/bus/rpmsg` 有设备 |
| secmem F5 与 F6 的矛盾 | 需找到第二条 heapinfo 路径，或验证装机 sender |
| 修正链（ALLOC 收下目标页再 FREE 掉保护） | 需实验，几何与 type/case 都要重做 |
| TZPC 基址 | 无 DT 节点，只能从 BL31 明文或一次 SMC 试探定 |
| `0xc3002701 XRSE_FUZZ` 是否原样转发 | 零参数回 0，一次畸形调用可能触发 XRSE 看门狗复位整机 |
