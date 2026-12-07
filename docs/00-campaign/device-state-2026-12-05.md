# 设备状态存档：jinghu 变砖与闸结构测绘（2026-12-05）

状态冻结点。写这份文档时设备处于可复现的砖态：无限 bootloop，仅 fastboot（18d1:d00d）可达。
下一阶段外部依赖：用户联系 Littlenine/Ennea 尝试远程解锁；SRC 协调披露预计 2027-03。

## 1. 砖的成因（可控变量，非硬件故障）

- 探针内容：向 dtbo_b 的 entry7（board id 0x9020101，本机 0x9080108 永不选中）内翻 1 字节，
  位置 dtbo_b 偏移 0x1ef3ac，字节 0x6f('o')→0x58('X')。
- 设备路径：/dev/block/sdc45（dtbo_b），sdc16=dtbo_a 完好（字节已还原并往返验证）。
- 备份：/sdcard/dtbo_b_backup.bin（25,165,824B 全分区），**在设备上，从未拉回主机**。
  若后续拿到写原语，第一动作应是先把这个备份拉回。
- 症状：验签失败 → "The system has been destroyed" → 重启 → 循环。
- 修复只需一件事：把原厂 dtbo.img（common/_dl/jinghu/x/jinghu_images_OS4.0.5.0.XOXCNXM_17.0/images/dtbo.img，
  25,165,824B）写回 dtbo_b。任何写原语都行，没有写原语就修不了。

## 2. bootctrl 快照（为什么永远等不到 fallback）

| 字段 | a | b |
|---|---|---|
| slot-successful | no | yes |
| slot-unbootable | yes | no |
| slot-retry-count | 0 | 7 |

- current-slot=b、slot-count=2、unlocked=no、product=jinghu、variant=XR_UFS、
  max-download-size=536870912、has-slot:dtbo=yes。
- 验签失败不消耗 tries：retry:b 恒为 7，fallback 条件永不满足 → 无限循环。
- unbootable:a=yes + successful:a=no 在**砖前基线**就存在（出厂态 A 从未成功启动过）。
  推测：A 是较老构建或回滚计数落后的槽，即使修 bootctrl 元数据也未必能引导 A。
  【未解决】A 槽镜像集合是否完整可引导，无写原语时无法判定。

## 3. fastboot 闸结构（零写入测绘完成）

三层架构，每层独立错误串：

```
命令进来
  → 层1 动词存在性：不存在 → 'unknown command'（boot、get_staged 实测）
  → 层2 动词锁闸：存在但越权 → 'fb lock: true, operation not permitted'
        （所有 oem 读动词、set_active、erase 方向统一同串，闸在解析前）
  → 层3 写闸：download 数据收完后最后一步 → 'fb lock: true, forbid flash'
```

锁态放行清单（实测全表）：

- getvar：product / variant / unlocked / current-slot / slot-count /
  slot-successful:{a,b} / slot-unbootable:{a,b} / slot-retry-count:{a,b} /
  has-slot:dtbo / max-download-size（version-bootloader、secure、all 均拒）
- oem device-info → Device unlocked: false
- oem lock-state → OKAY 后设备复位
- reboot / reboot-bootloader / continue（continue 接受后重演失败循环）

锁态拒绝清单：flash（写闸）、erase、set_active、oem 全动词（含 uart-enable/edl/ramdump/
idmgr-*/fbreason/lkmsg/uefilog/lpmsg/hwid/getguid/get_log/dmesg/getram/edl/download/
ffbm/factory/testmode/enter-download/reboot-edl/reboot-download）、boot、fetch、get_staged。

【实测新事实】download 阶段零设防：24MB 数据完整进设备 RAM 才被写闸拦下。
**ArmVFastboot 的 USB 接收栈在锁态是裸露攻击面**——这是本次测绘最有价值的发现。

## 4. 已排除的恢复路径（全有实测）

| 路径 | 死法 |
|---|---|
| bootctrl fallback | §2，验签失败不耗 tries + A 槽 unbootable |
| flash 原厂镜像 | 层3 写闸 'forbid flash'，dtbo_b 实测 |
| fastboot boot（RAM 启动） | 动词不存在 |
| 读侧外带（fetch/ramdump/日志） | 层2 全闸 |
| 软件进下载模式 | adb/fastboot 全入口死，循环中不枚举 2717:FF88 |
| 按键矩阵 6 组合 | 关机+音量加减/电源全组合，0 次新 USB 枚举 |
| 售后 | 咬定换主板、过保自费；用户拒，要求寄回+线下问深刷 |

## 5. 悬而未决的线头（按优先级）

1. **远程解锁（当前依赖）**：用户联系 Littlenine/Ennea。Ennea 已证实 O1 BootRom
   攻破在野（SRC 严重级受理，2026-12-02，90 天披露）。若远程解锁成功：
   - 第一件事：拉回 /sdcard/dtbo_b_backup.bin 比对；
   - 写原语到手后恢复 dtbo_b（或不修，直接以解锁态刷机）；
   - 解锁后 fastboot 面全表复测，解锁态的命令面是新的侦察目标。
2. **fastboot 闸覆盖探测（未跑，零风险方案）**：用工厂包原厂镜像逐分区 flash
   遍历——写闸若是按分区名做名单，98 个分区可能有盲区。闸拒=零写入，
   闸放=写入的也是原厂字节。判定写闸是全拒还是名单制，几分钟出结果。
3. **download 缓冲区内存破坏 fuzz（未跑，有升级风险）**：锁态下 RAM 接收全量暴露。
   盲打（无 UEFI 二进制、无日志回读、唯一反馈是 USB 行为）成功率低、周期长。
   **升级风险：畸形数据若溜进写路径打到 xloader/bl2/uefi，活砖变死砖，
   fastboot 这个最后的活研究面会丢。** 用户已决定暂缓。
4. **ArmVFastboot 白盒化（外部）**：UEFI 是 EDK2-XRING 1.0 user（fastbootlog 自报）。
   公版 EDK2 fastboot 实现对小米 delta 的近似分析没做完（原 researcher run 失败未重派）。
   若有同代公版实现对得上，可以静态推演 download 栈的已知 CVE 类。
5. **MiToken 残局**：unlock-go/unlock_critical/unlock_bootloader/fus 五动词未测
   （动词闸统一拒绝后已无意义，除非锁态变化）。
6. **祭品机**：本机即可充当，无需另购——但仅限"不破坏 fastboot 活面"的实验。
7. **enmea SRC 披露**：约 2027-03，若公开技术细节=整个战役的免费突破口。

## 6. 数据与工件位置

- 砖因写入记录：上文 §1；工具与命令历史在会话 archive。
- 工厂镜像：common/_dl/jinghu/x/jinghu_images_OS4.0.5.0.XOXCNXM_17.0/images/（dtbo.img 已验证可读）
- 闸测绘原始输出：本文件 §3 即汇总，原始命令序列在会话记录。
- Ennea 证据：docs/07-ecosystem/ennea-*.jpg、osint.md、ennea-telegram.md
- 关联文档：docs/02-bootchain/fdt-protocol.md、docs/02-bootchain/experiments/download-mode-probe.md、
  docs/05-surface/fastbootd-analysis.md、docs/05-surface/8e5-unlock-analysis.md、
  docs/01-hardware/jtag-swd-bootrom-dump.md
