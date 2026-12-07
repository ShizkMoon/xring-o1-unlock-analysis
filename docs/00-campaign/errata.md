# 勘误与认知反转史

本文件记录战役中**被证伪的认知**。每条含：原结论、反转后的正确版本、证伪证据。
它的价值在于防止重蹈——大部分坑都是"看起来合理但实测为假"的假设。

## 锁机制相关

1. **token 在 RPMB region1**。原假设：UEFI 的 RpmbGetHmac(159) 读 region1 块 159。
   反转：region1 只有 16384 块，48494 只能是 region0 地址；且实测 UEFI 对
   region0 数据区 [48494,48633] 的密文变化完全不敏感（Boot 303/304 对比，
   内容差 240 字节而 token 验证序列逐行相同）=UEFI 不从 TEE FS 数据区读 token。
   token 真实位置【未解决】。
2. **CardApp 0x8001 写入内容不可控**。原 fuzz 判定：内容固定 'rkp'。
   反转：内容可控（改输入字节密文变），但对象名固定 rkp、region0 限定。
   种植方向死于落点算术（rkp 落 48460-48476，够不到窗口）+ UEFI 不敏感性。
3. **MiToken 仪式卡在最浅层**。早期判断：18µs 拒绝=没进 RSA。
   反转：256B 精确长度闸门存在，**过闸后 RSA-2048 真模幂在跑**（289-315µs，
   ret=5）。Bleichenbacher 立方根构造与规范 PKCS#1v1.5 结构均实测被拒。
   伪造签名数学死路（e=65537 严格验签）。
4. **"Dyn Part Table / Dynamic_Loadable Num=12" 等 UEFI 日志行**。
   反转：**从未存在**——是早期压缩摘要的幻觉产物，字节级扫描 101 个日志
   文件零命中。教训：压缩摘要不得出现无法字节级复现的"具体"内容。

## 启动链相关

5. **0x64 reason 码=组合键/下载模式触发**。原解读：注入后 55 秒停留=特殊模式。
   反转：异常系 reason 注入全被消毒为 soft=0xFF、bootmode 恒 normal，
   "55 秒"是高频重启循环的稳定性噪音。0x64 无任何下载模式效果。
6. **esp 分区无校验可塞任意内容**。反转：esp 是 O3（lhasa）的事，
   jinghu（O1）无此分区，该 lore 不适用。
7. **Flash64 支持 O1=bootrom 下载通道商用化**。原推测：证明 fdt 通道可用。
   反转：Flash64 逆向实证无 FA5F/fdt 帧协议，其 O1 支持是 fastboot+UFS 通用通道。
   fdt 通道商用化证据不成立。
8. **BootROM 阶段 USB 监听竞速**。原方案：BootROM 可能短暂枚举 USB。
   实测：两次完整开机 USB 零枚举直到 Android ADB 出现，正常 boot 不开 USB 控制器。

## 芯片与内存相关

9. **LP SRAM（0x0-0x200000）读不到是译码洞**。反转：权限级拦截——
   memremap 三种 cache 属性（WB/WT/WC）映射全建立但读取全 -14；
   VDSP 读两次直接死亡。NS 侧三重封死（AP/VDSP/权限）。
10. **TEE 保留区可用 XHEE 运行时 RECLAIM 剥开**。实测：boot 保护层独立编程，
    运行时 API 剥不动（LEND 受理但读取仍 NOC DEC 崩溃）。
11. **shmem 服务可能把 buf 内容当指针解引用**（AP→BL31 任意读原语）。
    全枚举 7 调用面 6 模块，buf 全定长结构无一含指针。证死。
12. **0xc3002axx = XRSE FUZZ 转发组存在**。猜测。331 模块扫描零命中，证死。
13. **RPMB key 可能在明文 flash（ddr_data 等）**。2.71 亿次 HMAC 验证
    （768 合法帧 KAT、1.11GiB 候选材料、多布局多派生）零命中。
    推论：key 可能永不以软件形态存在（硬件引擎槽位/hrot 内部）。
14. **"找 key"方向整体**。综合 DRAM 扫描（11.4GiB+72MiB 零命中）+
    明文 flash 扫描+保留区扫描全部零命中——key 不以原始形态存在于
    任何 AP 可读存储。【已否决】整个方向。

## TEE 相关

15. **XRSE TA cmd 0x14/0x15 被识别**。原证据：返回 BAD_PARAMETERS。
    反转：空参数对任何命令都回 BAD_PARAMETERS，分辨不出实现与否，证据无效。
16. **DICE 命令（0x5A/0xA5/0x3C/0xC3）在 XRSE TA**。实测全部返回未知命令
    0xa5b0ca32，不在此 TA。
17. **CardApp 0x0300 越界可利用**。原判定：OOB 读原语。
    反转：L 和 len 都来自攻击者自己的 memref，无独立写原语够不到 TA 身体，
    射程数学不可达——盖棺 DoS 级。
18. **CVE-2026-64560/49881 是玄戒提权 CVE**。反转：串号误传——64560 是上游
    posix-cpu-timers、49881 是 Telecom 逻辑洞，玄戒 root 正主是 CVE-2026-98260
    （de_thread UAF）。

## 方法论

19. **压缩摘要可当事实源**。反转：压缩会产生"具体但不可复现"的幻觉条目
    （见第 4 条）。规则：报告级文件必须字节级可复扫，摘要只当索引。
20. **RPMB 写实验低风险**。反转：keymint/启动链对象的持久状态污染可致
    bootloop（2026-12-03 事故，wipe data 才恢复）。红线：RPMB 写实验先快照，
    keymint/Micrtk/启动链对象永不测写。

## 重写期补记（2026-12-03）

21. **CA 门是"路径+SHA256"双因子**。原写法见 jinghu-rpmb-write-paths.md
    流程图。反转：实测只有 exe 路径字符串精确匹配一层，无二进制 SHA256
    内容校验。重写正文按实测（docs/03-tee/mitee-anatomy.md）。
22. **CardApp 0x0300 字段名**。jinghu-ta-cmd-fuzz.md §2.4 与
    jinghu-ta-read-primitive.md 两说冲突，后者声明以实测为准：+4 data_size、
    +8 data_type、+0xc length。重写正文采用后者（docs/03-tee/fuzz-results.md）。
23. **`0x35180000` 那 1 MiB ARM64 代码的归属**。原列为未解决
    （`docs/02-bootchain/uefi-mechanism.md` §11.8）。结案：DT 保留内存
    `rsv_mem_pvmfw@35180000`（1 MiB，no-map=yes）与窗口逐字节对齐；镜像含
    48 个 `hvc`、16 个 `eret`、零 `smc`、无真实文本串——pvmfw（AVF 保护
    虚拟机固件）的运行画像吻合。不在解锁链上，方向关闭。
24. **安全岛/协处理器 DRAM 明文可从 NS 侧捡拾**。证死：对照（pvmfw
    `0x35180000`，两次均 `status=K`）可读的前提下，九个区域全部同步不可读
    （`copy_from_kernel_nofault` 拦截，设备不崩）：bl31 `0x42880000`、
    xrse `0x45480000`、xsps `0x42480000`、xspm `0x45780000`、
    sec_lpctrl `0x45680000`、sec_sensorhub `0x43e80000`、
    isp_aoc `0x35280000`、m85_image `0x49380000`、sec_isp_load `0xbf3fe000`。
    xPU 防火墙在这些区域配置正确，「BL31 或 XRSE 明文」从 DRAM 捡拾判死，
    `docs/05-surface/dead-ends.md` §7 复活条件 2 只剩外部样本一条路。
    实验记录：`docs/02-bootchain/experiments/secure-region-probes.md`。
25. **`rsv_mem_tee`（`0xa0a00000`，4 MiB，no-map=no）头部是 CA 凭据表**。
    `{路径, SHA-256 hex}` 配对：`/odm/bin/mtd_mitee`、`/odm/bin/fidoca_mitee`、
    `/odm/bin/mlipayd_mitee`、`/odm/bin/misecmedia`、
    `/vendor/bin/hw/vendor.xring.camera.provider-service`。注意与第 21 条
    的关系：实测执行层只查 exe 路径，表内哈希字段存在但是否参与校验未定。
26. **VDSP T2/T3 未裁决口子**。2026-12-03 决定放弃裁决：xPU 对主设备
    一视同仁的证据链闭合（九区全封 + LP SRAM 三重封死 + 15 目标翻译错误），
    内核级 `iommu_map` 实验投入产出不成比例，不再投入。
27. **boot_logo 解压面与崩溃联动两条观测/攻击面**。2026-12-03 决定封存，
    不动：boot_logo 写入几乎必砖，崩溃触发成本过高。事实记录仍成立，
    见 `docs/02-bootchain/uefi-mechanism.md` §12。
