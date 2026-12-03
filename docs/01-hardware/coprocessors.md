# 协处理器：驱动面、可达接口与逐核裁决

每个协处理器一节，结构固定：驱动面（AP 侧有什么代码）、可达接口（能下发的动词与载荷形状）、裁决（能否运行时装载、能摸到什么）。
SoC 层的内存与防火墙见 `docs/01-hardware/soc-map.md`；锁相关的裁决见 `docs/04-lock/lock-mechanism.md`。

## 1. ISP MCU（xrisp）：唯一一条无校验装载路径

### 1.1 驱动面

DT 节点 `/proc/device-tree/soc/xrisp_rproc@E508A0000`，compatible `xring,cam-remote-proc`，`firmware-name = "isp_firmware"`，`iommus = <&media2_smmu 3>, <&media2_smmu 7>`。五个寄存器窗：`0xe5609000`、`0xe5001000`、`0xe5000000`、`0xe508a000` 各 4 KiB，`0xe5100000` 128 KiB。【实测】`jinghu-coprocessor-surface.md:112`

装载函数 `xrisp_rproc_load()`（`xrisp_rproc.c:1963`）先装 resource table，再 `if (check_sec_scene(...)) return 0;`，注释写着 `//sec_boot no load fw`；非安全场景下把整份非 ELF 固件 `memcpy` 到 `rproc_da_to_va(rproc, XRISP_RPROC_BOOT_ADDR, fw->size)`。函数内没有 `verify`、`hash`、`sign`、`auth` 任何一步。【实测】

固件 `/odm/firmware/isp_firmware`，3678208 字节，头 `4d 5a 00 91`，`0x38` 处 `ARMd`，明文，非 ELF。冷启动后 `/sys/class/remoteproc/remoteproc0/state` 是 `offline`，写 `start` 即装载。【实测】

### 1.2 可达接口

| 口 | 位置 | 载荷形状 | 门 |
| --- | --- | --- | --- |
| remoteproc sysfs | `/sys/class/remoteproc` | `state=start` | 节点 0644 root:root |
| v4l2 自定义命令 | `/dev/video0` `vidioc_default` | `XRING_INIT`/`XRING_FENCE`/`XRING_IOC_CBM_BUF`/`XRING_IOC_CAMERA_CMD` | 0660 system:camera，单打开者 |
| xrisp TA cmd 7/8 | 内核 CA | `{u64 paddr,u64 len}[sg_num]` | 会话 + `isp_in_secmode()` |
| BL31 寄存器读写 | `FID_BL31_ISP_READ_REG` `0xc3000f00` / `WRITE_REG` `0xc3000f01` | `(addr)` / `(addr,val)` | 内核模块 |
| BL31 DMA 复位 | `FID_BL31_ISP_DMA_RESET` `0xc3000f02` | 无 | 内核模块 |
| debugfs | `/sys/kernel/debug/xr-isp/cam_ca/isp_mode` | 写 1 调 `xrisp_ca_switch_mode(TA_SECMODE_ISP, TA_SECMODE_SAFE)` | 需先建 TA 会话 |

【实测】`jinghu-smc-fid-inventory.md:111`、`jinghu-xrisp-injection.md:96`、`jinghu-smmu-firewall-map.md:88`

### 1.3 cmd 7/8 的门：三层，前两层能过，第三层过不去

线上格式已定到字节：param[0] `MEMREF_INPUT` 是 `struct sg_table_pa {u64 paddr; u64 len;}` 数组，size 为 16×`sg_num`；param[1] `MEMREF_INOUT` 是 `struct ta_dma_buf_nonsec_info {u32 mmap_type; u32 pad; u64 iova;}`；param[2]、[3] 为 NONE。TA 把解出的 paddr 直接编进 ISP SID 1 的 stage-1 页表。【实测】`xrisp_tee_ca_api.h:70`、`xrisp_tee_ca.c:580-595`

| 层 | 判据 | 结果 |
| --- | --- | --- |
| 内核 CA 路径白名单 | `auth_ca_name()`：`exe` 以 `/vendor/bin`、`/odm/bin` 或 widevine apex 的 `bin/hw` 开头（`tee_core.c:528`） | 能过，bind mount 伪造即可 |
| login 段 | `clnt_login` 落在 `REE_KERNEL` 段直接 `-EPERM`（`tee_core.c:618`） | 过不去，硬编码 |
| TEE 会话 | TA 内部，返回 `0xffff0001`（ACCESS_DENIED，origin 4） | 过不去，见矩阵 |

16 个 CA 路径、9 个 login 取值逐个试过，全部被拒，其中包含生产环境里真实存在的 `/vendor/bin/hw/vendor.xring.camera.provider-service`。三个对照组把工具链排除干净：随机 uuid 回 `0xffff0008`（ITEM_NOT_FOUND）；keymint 用伪造二进制加正确路径开会话成功；CardApp 用真实 CA 路径 invoke 到 `0xffff0006`。【实测】`jinghu-xrisp-injection.md:156`

判词：xrisp TA 对 NS 客户端结构性关闭，不是参数问题。`tainvoke` 直调 cmd 7、通过 debugfs 自切 secmode、逆 TA 找 PA 白名单三条同时作废。【已否决】`jinghu-xrisp-injection.md:204`

### 1.4 仍然成立的作物：让内核代发

内核自己会在 sec scene 下用 SID 1 发 cmd 7，参数由 `sg_phys()` 逐段生成：

```text
xrisp_cbm_ioctl (XRISP_CBM_BUF_MAP)     xrisp_cbm_buf.c:1037 / :1082
  xrisp_cam_buf_map
    cbm_buf_iovmap                        xrisp_cbm_buf.c:722
      xrisp_ns_dmabuf_ssmmu_map(sgl)      xrisp_cbm_iova.c:340
        xrisp_sgt_to_sgt_pa: sg_phys(sg)  xrisp_tee_ca.c:481、:499
          TA_CMD_SMMU_UNSAFE_MMAP (7)     xrisp_tee_ca.c:580
```

用户能决定的只有 dma-buf 本身，注入点从 TA 参数移到 sg 表的 `page_link`。【推断】依据是链上唯一用户可控对象是 dma-buf。前置条件三条：ISP 必须在 sec scene 下上电（当前 `isp_mode=0`）；SID 1 master 已 attach；`iomap->size` 与 `nents` 自洽。【未解决】`XRISP_CBM_BUF_MAP` 的 op_code 数值没取到，`xrisp.h` 不在 OSS 树。

## 2. VDSP（Xtensa XRP）：能装载，但视野等于它的页表

### 2.1 驱动面

DT `xrp_queue`（`xring,vdsp-task-queue`）子节点 `xrp_boot_device`（`xring,vdsp-boot`）；父节点 `hpc@E9000000` 的 `status = "disabled"` 不影响子节点。`xrp_task.c:2446-2458` 注册 misc 设备 `xvp_queue`，权限 `cr--r--r--`，标签 `npu_device`。

首次 `open` 走 `queue_open`（`:1089`）→ `xrp_poweron_map_on_process`（`:911`）→ `hw_ops->enable`（`npu_subsys`/`npu_vdsp` regulator 加 `xring_smmu_tcu_ctrl` 加 `npu_smmu_tbu8/tbu9`）→ halt → disreset → `load_fw_segment` → release。【实测】`jinghu-vdsp-exec.md:60`

三个固件槽：`xrp_boot.c:80-82` 的 `{"sram.bin",DDR_SYSRAM}`、`{"srom0.bin",DDR_SYSROM}`、`{"dram0.bin",NON_DDR}`。`load_image()`（`:300`）只有 `request_firmware` 加 `memcpy`，DDR 两类进 `sys_nocache_map` 缓冲，NON_DDR 走 `ioremap(0xE9200000)` 加 `memcpy_toio`，长度取 `fw->size`，无上限、无校验。【实测】

`/dev/xvp_boot` 是死代码：`xrp_boot.c:739` 有日志、`:770-773` 只填结构体，全模块 `misc_register` 计数为 0。【已否决】`jinghu-coprocessor-surface.md:130`

### 2.2 替换通道实测

SELinux 是唯一门槛：`/data/local/tmp` 的文件标签是 `shell_data_file`，`kernel_read_file()` 的 LSM 拒绝，open 先 `-13` 后 fallback `-2`，日志 `loading /vendor/firmware/dram0.bin failed with error -13`。`chcon u:object_r:vsdp_fwfile:s0` 之后通过。全局 `mount --bind` 成功，umount 后 sha256 复原、layer 数为 0。【实测】`jinghu-vdsp-exec.md:120`

装进去的结果：

| 替换 | 结果 |
| --- | --- |
| `dram0.bin` 换 12880 字节 `0xff` | 正常启动，握手成功 |
| `srom0.bin` 换 692 字节 `0x00` | DSP 不握手，dmesg `check_vdsp_status]: Invalid xrp_task_dev or vdsp_comm_vaddr_base` 加 `please dont send mbox msg` |
| 换回原厂 | 立刻恢复 |

驱动侧的代价：`xrp_vdsp_enable()` 先 `atomic_inc_return(&power)` 再装载，失败无回滚，之后每次 open 返回 `-EBUSY`；清计数只有 `queue_release()`（需成功 open 过）与 `xrp_boot_remove()`（sysfs unbind，被 SELinux 拒）。一次失败 open 等于一次重启。【实测】

### 2.3 探针：DSP 上确实能跑代码

`0x50000000` 起的 srom0 启动流程按钩点扫描还原为 `0x000 → 0x284 → (跳走) → 0x1DA → 0x1F0 → 0x227 → 0x252`。把候选指令改成 `j .` 自循环，执行到就整机卡死，没执行到就照常回 mailbox，两种结果互斥。【实测】`jinghu-vdsp-verdict.md:56`

| 地址 | 是否执行 | 说明 |
| --- | --- | --- |
| `0x50000000` | 是 | 复位向量 |
| `0x50000284` | 是 | 复位向量的跳转目标 |
| `0x500001DA` | 是 | 区域表循环 |
| `0x500001F0` | 是 | way 表循环 |
| `0x50000227` | 是 | MEMCTL 段，本轮钩点 |
| `0x50000252` | 是 | `callx0 a0` |
| `0x500000F8` | 否 | 反向报告说主体起点，错 |
| `0x50000290` 到 `0x500002B0` | 否 | |
| `0x500002B1` | 否 | 反向报告选的钩点，上一版探针不跑的原因 |

执行证据三组：握手字探针把 `3` 写进 `comm+0x2000` 后驱动放行但无人应答门铃；坏值 `0xDEADBEEF` 让 `check_vdsp_status` 永不满足；1 比特 oracle 用预期值与实际值比对后条件改写握手字，正反两发都符合设计。顺带从寄存器读出应用入口 `a4 = 0x101A8430`。【实测】

### 2.4 读原语：有效，但只对已映射 IOVA

`probe3 --probe write` 的协议：写握手字 3，延时约 50 M 周期，`dhi` 丢目标行陈旧 cache，读目标 4 个字写进结果 dma-buf，再回显目标地址、`a4`、钩点地址、nonce，`dhwb` 回写后自旋。结果缓冲 IOVA 每次都是 `0x80504000`（DMA-IOMMU 分配器起点固定）。【实测】`jinghu-vdsp-verdict.md:100`

三组验证：宿主预填 `0xA5A5A5A5` 的 dma-buf 读回 `0xA5A5A5A6`（探针故意加一）；`0x10000000` 读出 `0xFF000001`（sram.bin 首字 `0xFF000000` 加一）；comm 区读回宿主刚写进去的任务。

### 2.5 裁决：链 D 死

15 个目标地址（TEE carveout、RPMB/UFS 控制器窗口、外设寄存器、VDSP 自己的 `dram0` 物理区）全部被挡，SMMU `event 0x10` 翻译错误。DSP 的内存视野恰好等于驱动给它建的 stage-1 映射，一个字节都不多。【实测】`jinghu-vdsp-verdict.md:8`

另一条独立路径同样死：走 `VDSP_IOCTL_MAP` 加 `XRP_IOCTL_ENQUEUE` 的算子通道，DSP 收到了每条任务消息、握手正常，但 `vdsp_message_dispatch` 对所有 `cmd_type` 取值都走 `VDSP_ERROR_CMD_TYPE` 分支，包括小米自家 `libVDSPRuntime.so` 里的 `0x41`，没有任何一条任务跑进算子。【实测】`jinghu-vdsp-firewall-verdict.md:6`

两条合起来：装载面开着，但装进去的代码只能用驱动给它的 IOVA；算子面关着，连 DMA 都发不出去。要突破需要内核侧自建 IOVA 映射（`hpc_mem_map_al_iova`，`hpc_mem.c:378`，`EXPORT_SYMBOL_GPL`，或 `iommu_get_domain_for_dev()` 加 `iommu_map`），这属于内核写原语，不是协处理器面。【未解决】

### 2.6 「视野死」的另一半：结构上不可绕

`add_address_ranges_to_pool()`（`xrp_task.c:2270`）给 gen_pool 12 段 IOVA，刻意留了两个洞：`0xD0000000-0xD0FFFFFF` 与 `0xE9001000-0xE9FFFFFF`。DT 里 `iova-reserve = <0xd0000000 0x30000000>` 是别的平台版本残留，以代码为准。【实测】`jinghu-vdsp-reverse.md:265`

`xvp_mem_map_iova()`（`xrp_task.c:1740`）对 `da` 不校验，`iova` 与 `size` 全由用户给。所以「DSP 能看见哪块物理内存」完全由发起映射的进程决定，不由固件或 ROM 决定。【实测】`jinghu-vdsp-reverse.md:306`

安全堆的 dma-buf 交不进 VDSP：映射前内核就崩在堆的回调里（`xr_cga_heap_map_dma_buf+0x28`）。【实测】`jinghu-vdsp-firewall-verdict.md:30`

## 3. XHEE（EL2 hypervisor）：只有借出原语

驱动面只有内存借出与回收：`drivers/heaps/{cga,cpa,sga}_heap.c` 调 `xr_xhee_action(info, FID_XHEE_MEM_LEND / FID_XHEE_MEM_RECLAIM)`，`xr_heap_tee_ops.c` 用 xhee 的 page header 记账；`drivers/atf_mdr/atf_mdr.c` 只解析 `atf xhee runtime panic`。【实测】`jinghu-coprocessor-surface.md:64`

可达接口两条：HVC 上的 `0xc3000201/0202/0203`（`kmod_protect.ko` 在模块 init 前/后与释放前把 `struct module *` 派生信息交给 XHEE，结构 0x38 字节，7 个 8 字节字段），以及 FF-A 的 `ffa_mem_lend`/`ffa_mem_share`（`0x84000072`/`0x84000073`，64 位版 `0xc4000072`/`0xc4000073`）。【实测】`jinghu-smc-fid-inventory.md:245`、`:303`

OSS 头文件里 group 0x02 是空缺的；`0x2a`（`BL31_XHEE_GROUP`）在 331 个模块里零调用点。想碰 XHEE，入口在 `0xc300020x`，不在 `0x2a`。【已否决，勘误第 12 条】

裁决：XHEE 本体不可装载（镜像由引导链预装，`0x70010000` 加 64 MiB 无驱动映射）。借出原语是唯一的 AP 主动交页接口，用途与死因见 `docs/05-surface/kernel-surface.md` 第 8 节。

## 4. XRSE（Cortex-M85）：窄缝三条，都不可写

驱动面：`xrse_basic.c:163` 匹配 `xring,xrse`，ioremaps `ACPU_LPIS_ACTRL + LPIS_ACTRL_SC_RSV_NS_1` 只读 ready 位，注册 `DEVICE_ATTR(xrse,0660,xrse_show,xrse_store)`（`:77`，store 在 `:59`）。store 按 `module case args` 解析，模块只有 secboot，case 只有 check，落 `secboot_status_check.c:28` 读 efuse 的 `EFUSE_SECDEBUG_ENABLE`/`EFUSE_OEM_SECBOOT_ENABLE`。【实测】

带校验能力的代码在 `xrse/secboot/xrse_secboot_ca.c:243`：

```c
int xrse_secboot_verify(u8 cmd, u32 image_id, u32 subimage_id,
                        const struct sb_addr_info *src, const struct sb_addr_info *dst);
```

`EXPORT_SYMBOL`，命名空间为空，把 src/dst 交给 secboot TA（UUID `82d80280-2185-4e69-b505-9acc9b32f87e`）。树内零调用者，无 ioctl/sysfs 出口。【实测】

三条可达窄缝：

| 缝 | 形状 | 可达性 |
| --- | --- | --- |
| BL31 SMC 代理 group 0x27 | `0xc3002700` VOTE、`0xc3002702/03/04` RIP | 内核模块 |
| secboot TA 的 8 位 func 分发 | 一个 `VALUE_INPUT`（cmd 在 `invoke_arg.func`）加 16 字节输出 | 内核模块，无白名单 |
| DFX 日志环加 5 条中断 | `ioremap_wc` 后轮询 `+4` 握手字 | 任意内核模块 |

裁决：XRSE 固件不可装载；TA 面能发任意 8 位功能号但载荷形状钉死，扫不出区分度（见 `docs/05-surface/kernel-surface.md` 第 5 节）。`0x14/0x15` 的旧结论已推翻，理由见 `docs/04-lock/lock-mechanism.md` 第 6 节。

## 5. HPC（NPU 主机侧）：设备面比固件面大

NPU 固件走 TEE 代装，内核不看镜像一个字节：`hpc_tee_ca.c:50` 的 `hree_ca_boot()` 发 `TA_CMD_HPC_BOOT`，`:107` 的 `hree_ca_load_aonfw()` 发 `TA_CMD_HPC_LOAD_AONFW`，镜像以 shm memref 交给 TA（`HPC_TA_UUID = 8aaaf201-2480-0000-abe2-0002a5d5c518`），随后 `hpc_atf.c:46` 的 `hpc_smc_boot()` 走 `FID_BL31_HPC_BOOT`。这条路径证明厂商有能力把固件校验放进安全世界，只是没对 ISP/VDSP 这么做。【实测】`jinghu-coprocessor-surface.md:96`

设备面才是攻击面所在：

| 节点 | 权限 | 标签 | 命令面 |
| --- | --- | --- | --- |
| `/dev/hpc-rpmsg` | 0666 | `npu_device` | `_IO('X',0..2)` 加 `write` 任意字节加 `read` |
| `/dev/hpc-cdev` | 0444 | `npu_device` | `_IO('X',0)` 引导 NPU、`_IO('X',1)` 查状态、`_IOWR('X',2)` 查温度 |
| `/dev/hpc-heap` | 0444 | `npu_device` | `HDEV_MEM_HEAP_ALLOC` |
| `/dev/hpc-aon` | 0440 | `hpc_aon_device` | `_IO('X',0)` 装 AON 固件、`_IO('X',1)` 卸 |
| `/dev/xrp-mdr` | 0666 | `npu_service_device` | `_IOWR('V',1..3)` 加 `mmap`（DSP 日志环） |

【实测】`jinghu-coprocessor-surface.md:20`、`jinghu-kernel-ioctl-audit.md:53`

0444 不构成只读限制：`ioctl()` 不受 open 模式限制，只要 `f_op` 有 `unlocked_ioctl`，只读打开照样能下发写类命令。全树七个这样的节点：`hpc-cdev`、`hpc-heap`、`ocm-buf`、`xvp_queue`、`xr_dmabuf_helper`、`xr_meminfo`、`hpc-aon`。【实测】`jinghu-kernel-ioctl-audit.md:130`

`/dev/hpc-rpmsg` 的 IOVA 长度分叉是本章唯一一条不依赖 root 的内核面候选，实测在 idle 手机上 `open()` 直接 `ENODEV`，因为 `xrisp-rproc` 是 `offline`、`/sys/bus/rpmsg/devices/` 为空。它是死节点，前提要加一条「ISP/HPC 固件已运行」。【实测】`jinghu-kernel-cve-verification.md:14`

## 6. lpctrl / xspm / xsps / sensorhub / adsp：不可装载

| 核 | 驱动事实 | 判据 |
| --- | --- | --- |
| lpctrl | 只有 `lp_mdr.c:161` 的 DFX，走 `IPC_VC_PERI_NS_AP_LP_COMMON_1` 发 minidump 请求，无 firmware、无复位、无寄存器窗 | 不可装载；`0x45680000` 的 `sec_lpctrl` 在 bootrom 探测即 SError |
| xspm | 无驱动；只有 MDR 日志与 `BL31_XSPM_GROUP 0x28` 的 `FID_BL31_XSPM_MDR`（0x28/0）、`FID_BL31_XSP_MDR`（0x28/1） | 不可装载；carveout 不可读 |
| xsps | 无驱动，无 SMC 面 | 不可装载；`0x42480000` 的 4 MiB 探测 SError |
| sensorhub | `shub_boot_drv.c:92` probe，`:111` 发 `CMD_SH_PM_AP_SR_ON`，suspend/resume 在 `:146`/`:161`；整目录 `request_firmware` 命中 0 | 不可装载，只有电源状态机 |
| adsp | `adsp_boot_driver.c:190` 的 `adsp_poweron_flow()` 只写中断锁并轮询 audsys 电源状态 | 不可装载 |

【实测】`jinghu-coprocessor-surface.md:50-92`

sensorhub 的数据面另算：`ns_sensorhub` 可映射 `0x44D00000` 加 7.5 MiB，内容加密；四个 misc 设备（`shub_chre_router_dev.c:207`、`shub_aoc_dump.c:128`、`shub_direct_channel_dev.c:250`、`shub_sensor_power_manager.c:100`）没有审过，属于「AP 写、sensorhub 读」的同类面。【未解决】

## 7. 未解决

| 项 | 卡在哪 |
| --- | --- |
| `XRISP_CBM_BUF_MAP` 的 op_code | `xrisp.h` 不在 OSS 树，只能扫 |
| TA 侧对 cmd 7 的 paddr 有无白名单 | 镜像是 HPKE 密文，NS 到不了会话 |
| ISP sec scene 能否由 NS 打开 | 需要相机 provider 走一次 `rproc_boot` |
| `FID_BL31_ISP_READ_REG` 是否校验地址范围 | BL31 静态看不到 |
| VDSP 能否自建 IOVA | 需内核写原语，未做 |
| sensorhub 四个 misc 设备 | 未审 |
| XHEE `0xc300020x` 的指针校验 | 需要 XHEE 镜像或一次畸形调用 |
