# 研究 DAG：通向 BL 解锁的依赖图（基线 2026-12-07）

## 0. 定位与读法

本文是 16 路子代理全量语料消化（2026-12-07）之后的爬坡路线图：把「当前持有物 → 解锁终点」之间所有活路径画成依赖图，标注前沿、成本、风险与判定输出。死路只留索引（`docs/05-surface/dead-ends.md` 45 条）。

爬坡法则：前沿永远先做「成本×风险最低、判定价值最高」的节点；每个节点必须能写下判定输出（命中 / 未命中 / 行为差异），不产出判定的探测不进图。

## 1. 终点节点（T）

| 节点 | 含义 | 单独达成 → 解锁？ |
| --- | --- | --- |
| T1 | UEFI 明文白盒（可反汇编的 fastboot 命令层 / 判锁代码） | 间接——T2/T4 的设计前提 |
| T2 | 解锁态写原语（改掉锁判定三要素之一） | 是 |
| T3 | 对当前 48B token 合法的 256B RSA-2048 签名 | 是 |
| T4 | boot 链任意一层（xloader/UEFI/TEE）执行自有代码 | 是 |
| T5 | token 字节级位置 + RpmbGetHmac(159) 语义 | 间接——T2 的瞄准镜 |

锁判定三要素（`docs/04-lock/lock-mechanism.md`）：无解锁 token + AVB 通过 + efuse 允许 → green。改掉任何一项即解锁，故 T2 有三个子目标。

## 2. 当前持有物（A）

| 节点 | 内容 | 证据 |
| --- | --- | --- |
| A1 | root（CVE-2026-98260 链，18.7 s 重拿；第三个 GKI 构建到来即失效） | `docs/07-ecosystem/`；ChaYeWuu v1.0.8 五方案偏移 0x16a60 |
| A2 | 锁态 fastboot 表面：8 条 getvar 白名单 + `oem device-info`/`oem lock-state`/`reboot*`/`continue`；download 数据阶段实测不设防（24 MB 进 RAM 后在写闸被拒） | `docs/00-campaign/device-state-2026-12-05.md` |
| A3 | 内存 dump：xrmem 21 窗（sec_big/w_24200000 各 256 MB 等）；暖启动 UEFI 窗 w_5f800000.bin 113 MB + 三个靶向窗 w_62050000/w_63c00000/w_64240000（1/1.5/1 MB，正对函数指针泄露的 UEFI 代码地址）；xrddr-reserved 113 MB；bootrom/sec_region 4 KiB | `C:/Repos/xiaomi-root/jinghu-dump/2026-11-30、2026-12-01` |
| A4 | RPMB region0/region1 dump（region0=MiTEE 对象库 37 对象；region1=bootloader 独占，AVB rollback slots + 时间戳 1788220800/1790812800） | `C:/Repos/xiaomi-root/jinghu-dump/2026-11-30/rpmb/live/rpmb{0,1}-live.bin` |
| A5 | 全套工厂镜像（sec_ 容器 21 个）+ 砖修材料 | `C:/Repos/xiaomi-root/common/_dl/jinghu/` |
| A6 | 语料全消化：死路 45 条、fastbootd 18 动词、TEE 24 TA/78 命令、容器密码学 H1–H4、内核面、生态情报 | 本仓 01–07 章 + 2026-12-07 十六路子代理 |
| A7 | token 仪式模型完整：`getvar token` 48B TLV（`55 01 07 2c` · `01 10 <16B随机>` · `03 06 "jinghu"` · `02 10 <16B设备ID>`）；设备期待 256B = RSA-2048 PKCS#1 v1.5 对 base64url(token 文本) 的签名，私钥在小米服务器侧；长度闸 `len==256` 精确（255/257 拒）；e=65537 严格验签 | `docs/04-lock/mitoken-ceremony.md`、`docs/00-campaign/errata.md` #3 |
| A8 | RPMB 密钥扫描基础设施：`kat/rpmbkeyscan.exe`（3 MB）+ KAT 自测帧（builder_matches_mkkat=True）+ frames-summary（49152 帧、768 MAC 帧、MAC 布局 mac_at_63_mod_64） | `C:/Repos/xiaomi-root/jinghu-dump/2026-11-30/kat/、keymat/` |
| A9 | UEFI 模块基址表（E3 副产品）：AndroidFastbootApp.dll=0x62062000（PC 0x62068670）、MpServicesDxe.dll=0x63D05000（PC 0x63D0B128）、ResetSystemRuntimeDxe.dll=0x64254000（PC 0x64256DD0）；基址每次启动漂移 0x7000–0xA000；附带 5 份内存 vbmeta 头（4×SHA256_RSA4096 avbtool 1.4.0 + 1×SHA256_RSA2048 avbtool 1.2.0，rollback_index=0、flags=0，块内偏移不自洽描述符不可恢复） | `.osint_scratch/probe_out/uefi-code/module-map.json` |
| A10 | 容器格式语义实测（2026-12-07）：0x19C=SHA256(密文 payload) 20/20 容器复现（密文完整性可离线校验）；0x104 三假设（密文摘要/头摘要/头子段摘要）全否 0/20，跨构建 key_token 逐字节相同而 0x104 各异 → 0x104 与「明文 SHA-256」或「每构建随机量」相容；sec_ddr_para.img 容器体在 +0x10；0x2CC 常量全语料 102 处、无一处等于已知哈希 | `tools/sec_container_digest_probe.py`、`.osint_scratch/probe_out/efuse-kat/REPORT.md` |
| A11 | efuse EL1 可读面无密钥形态（2026-12-07）：efuse dump=纯文本寄存器表 30 字段仅 12 可读，唯一 ≥16B 高熵=24B DIE_ID；kat/keymat/efuse 三目录 51 文件 26 二进制全部 KAT（16/24/32 密钥长×双 oracle×对齐 4/16）0 确认 | `C:/Repos/xiaomi-root/jinghu-dump/2026-11-30/` 下 efuse、kat、keymat 三目录、`.osint_scratch/probe_out/efuse-kat/REPORT.md` |

## 3. 已证死路径（索引）

| 路径 | 死因 | 证据 |
| --- | --- | --- |
| 容器头明文密钥 | 14 头候选 × GCM/CBC/CTR/ECB 零命中 | `tools/sec_container_key_probe.py` |
| token 在 UEFI region0 数据区 [48494,48633] | 密文改动不敏感（Boot 303/304 对比） | `docs/00-campaign/errata.md` #1 |
| CardApp 种 token 进 region0 | 落点算术够不到 + UEFI 不敏感 | `docs/00-campaign/errata.md` #2 |
| Bleichenbacher 攻 256B 验签 | 观测面 1 bit（ret∈{2,5}），规范结构实测拒 | `docs/00-campaign/errata.md` #3 |
| 8e5 GBL/efisp 路径 | O1 无 efisp/android_esp 分区；VBRwDeviceState GUID 暖启动窗 0 命中【实测 2026-12-07，w_5f800000/xrmem 三窗】 | `docs/05-surface/8e5-unlock-analysis.md` |
| Ennea LK+服务器签名路径 | O1 无 lk 分区 | `docs/07-ecosystem/ennea-telegram.md` |
| EDL/9008 | O1 无 EDL 模式；SM8250 前例 PK_HASH 不绕 | `docs/02-bootchain/` |
| JTAG/SWD | 零售机焊盘未定位 | `docs/01-hardware/jtag-swd-bootrom-dump.md` |
| 暖启动 dump 提取 UEFI 代码（E3） | 机器码三重指标全零（限可读区域）；0x62050000 窗读取失败非真零（E4b 发现 1），0x60000000–0x63000000 零区性质未定 | `.osint_scratch/probe_out/uefi-code/` + `hmac-warmboot/REPORT.md` |
| 官方解锁通道 | 2025-12-31 关闭，XRING 从未开窗 | `docs/07-ecosystem/` |
| 11-30 内存 dump 找 RPMB HMAC 密钥 | 三组扫描全零（预期内：root 侧抓取时密钥已随 UEFI 退出抹除） | `keymat/sweep-*.log`、`rpmb-key-fastboot-residue/reserved-scan.jsonl` |
| BootROM EL1 物理读 | 42 地址：低 2MiB/XRSE/LPCTRL/安全区全 -EFAULT（pKVM stage-2）、TZASC 类 SError（总线/防火墙）、6 处可读无 ROM；13 oops，0xf0200000 探测伴随失联重启丢 root | `C:/Repos/xiaomi-root/jinghu-dump/2026-11-30/bootrom/bootrom-probe-report.md`（已折叠：docs/05-surface/dead-ends.md 第 4 节、docs/01-hardware/jtag-swd-bootrom-dump.md §7） |

## 4. 活路径依赖图

```mermaid
flowchart TD
  subgraph L0[L0 离线层：不碰设备]
    E1[E1 容器 AES KAT 全 dump 扫描]
    E4b[E4b RPMB HMAC 密钥横扫暖启动窗]
    E3[E3 暖启动窗原始代码提取 + 模块识别]
    E1 -->|签名扫描报告| E3
  end
  subgraph L1[L1 设备层：低风险可逆]
    E5[E5 mqsas/MQSNative 枚举]
    E7s[E7s token 静态性]
    E8[E8 reboot-fastboot → fastbootd]
    E6[E6 fastboot P2/P6 探针]
  end
  subgraph L2[L2 设计层]
    E12[E12 UEFI 白盒反汇编]
    E11[E11 mqsas 写实测]
    E14[E14 download 长度解耦 14 用例]
    E15[E15 fastbootd snapshot-update cancel]
  end
  subgraph L3[L3 牺牲层]
    E16[E16 RPMB 零 MAC 帧写]
    E17[E17 download mode 按键矩阵]
    E18[E18 已解锁同型号机 diff]
    E19[E19 JTAG 焊盘]
  end
  E3 --> T1
  E1 -->|命中密钥| T1
  E4b -->|命中| T2
  E5 --> E11 --> T2
  E6 --> E14
  E8 --> E15
  E12 --> T5
  E12 --> E11
  E12 --> E14
  T1 --> T2
  T1 --> T4
  T5 --> T2
  E18 --> T5
  E16 --> T2
  E19 --> T4
  E17 -.-> T4
  T2 --> UNLOCK[解锁]
  T3 --> UNLOCK
  T4 --> UNLOCK
```

### L0 边表（离线，零设备风险）

| 边 | 动作 | 成本 | 判定输出 | 状态（2026-12-07） |
| --- | --- | --- | --- | --- |
| E1 | 全 dump AES KAT（GCM/CBC/CTR 全组合 + 24/32B 宽度 + hex 形态）+ 签名扫描 | 已跑完 | **未命中，穷举级**：917,598,208 B/57,349,888 窗（AES-128/16B 对齐）filter 140 候选全拒、GCM/CBC/CTR 逐窗穷举 0、k24/k32/hex 全 0 确认；`_FVH` 全库零=无解密 FV 驻留形态。**gcm_b16/c16 已落盘：TOTAL windows=57,349,888 hits=0 confirmed=0**（134k win/s，JSON 21:42）；efuse/kat/keymat 三目录补扫 0 确认（51 文件 26 二进制全 KAT）——**E1 全关** | ❌ 报告 .osint_scratch/probe_out/report-2026-12-07-sec-key-memscan.md + efuse-kat/REPORT.md；工具 tools/sec_key_memscan.py（--dir）+ sec_container_digest_probe.py |
| E3 | ~~暖启动窗原始 ARM64 代码提取~~ **已跑完：未命中（2026-12-07）**。四窗机器码三重指标全零（ret 0 / 函数序言 0 / adrp;add 9 对散布 47MB），同套检测器在正对照 control-ktext 上数出 ret 14,942 → 零值真实；0x60000000–0x63000000 连续 48MB 全零且 AndroidFastbootApp.dll 基址 0x62062000 落在零区内（w_62050000 靶向窗两轮抓取均全零）；UEFI 残留=6 页 print 环形缓冲文本（0x6489e000/0x64ef3000/0x64eff000/0x65890000/0x658db000/0x65f16000，24KB/250 行） | 已跑 | **E3 死**，后继为 E3′ | ❌ 报告 .osint_scratch/probe_out/uefi-code/ |
| E-cap | **暖启动重抓（本 DAG 当前最高价值设备侧实验）**：修 0x62050000–0x6214FFFF 读取失败（换访问通道/pagemap 直读——0x60000000–0x63000000 疑似整段读取盲区而非真零）+ 补抓 0x200000–0x4BA0000 全镜像（现只 9%）；时刻锁定在 fastboot 空闲窗 3.35–39.46 s 内（E4b 时刻考证：两轮抓取时 UEFI 均存活、无 ExitBootServices） | 需设备在线+抓取工具链 | 一次抓取可能同时得 UEFI 代码（T1）与 HMAC 密钥（T2）——若读取路径修复后该窗仍真零，才回到 E3′ 三候选 | 🆕 待设备在线 |
| E3′ | 窗内观测三候选（E-cap 重抓证伪后才升优先级）：UEFI 异常处理器崩溃 oracle（print 环形缓冲已证跨暖启动存活、崩溃先例 uefi-ring-cycle2.txt:146）/ DSP 可见性裁决 / download mode 按键进入；基址每次启动漂移 0x7000–0xA000 需活发现 | 需设备在线，L1+ | 窗内代码或密钥 → T1/T2 | ⏳ E-cap 之后 |
| E4b | 暖启动 7 窗 HMAC 密钥横扫（Go 扫描器+Python 双实现、11 拼法、16/24/32 密钥长、真值帧 5 条含 region1） | 已跑完 | **未命中（可读区域内）**：约 4.85e9 次 HMAC 零确认；三发现=w_62050000 整窗读取失败非真零（E3 修正）、control 只 9%、**两轮抓取时 UEFI 均存活**（cycle2 fastboot 空闲 3.35–39.46 s、全镜像无 ExitBootServices）→ 后继 E-cap 重抓 | ❌ 报告 .osint_scratch/probe_out/hmac-warmboot/REPORT.md |
| E-prov | 暖启动采样时刻考证：抓取是否落在 2.875 s UEFI 窗内（`uefi-ring-cycle2.txt` 14 KB 应有记录） | 文档考古 | 决定 E4b 先验 | ★ 并入 E4b 任务 |

### L1 边表（设备侧，低风险）

| 边 | 动作 | 成本 | 判定输出 | 状态 |
| --- | --- | --- | --- | --- |
| E5 | mqsas/MQSNative 在 jinghu 的存在性枚举（`service list` + 只读探接口） | root 下分钟级 | 存在写类 transaction → 新写原语候选（8e5 的 idmgr 前例说明小米系有此类高权限服务） | ★ 待跑（设备在线时） |
| E7s | token 静态性：`getvar token` 连取两次比对 01-10 随机段 | 两条命令 | 静态 → 一次合法签名永久有效，猎签名策略复活；动态 → 官方通道死后无来源，该策略死 | ★ 待跑 |
| E8 | `reboot-fastboot`（reboot* 白名单成员，从未发送过）→ fastbootd 是否可达 → `snapshot-update cancel`（fastbootd 侧唯一无锁闸写类动词）行为 | 一次重启 | 可达 → userspace 侧唯一无闸写动词可测 | 待跑（需向用户报备：会重启设备） |
| E6 | fastboot P2（`download:00000000` 一条命令定 download 闸门）+ P6（64/65 B 命令边界，CVE-2021-1931 同类）+ >4GiB 声明截断（上游 UINT32 缺陷） | 分钟级 | P2 决定 download 侧全部探测是否有意义 | ⏸ 用户暂缓 download 侧，待放行 |

### L2 边表（依赖 L0/L1 产出）

| 边 | 依赖 | 动作 | 增益 |
| --- | --- | --- | --- |
| E12 | E3 或 E1 | UEFI 白盒：锁闸实现、Verify Token、download 缓冲地址、oem handler 表 | 后续一切攻击的瞄准镜；顺带解 159 语义 = T5 |
| E11 | E5 + 接口 dump | mqsas 写类 transaction 目标选择与实测 | 命中 → T2 |
| E14 | E6-P2 放行 | declared/actual 长度解耦 14 用例（F000 声明 256 实发 512、F004 声明 512 实发 256——后者已知让设备停在收数态吞掉后续命令） | RAM 写原语候选 |
| E15 | E8 | fastbootd `snapshot-update cancel` → FinishMergeInRecovery 行为刻画 | userspace 无闸写动词的行为边界 |

### L3 边表（牺牲层）

| 边 | 动作 | 风险 | 增益 |
| --- | --- | --- | --- |
| E16 | RPMB 零 MAC 帧写测试（若器件只验 MAC、UEFI 组帧侧可被喂零帧 → T2） | 前例 bootloop 靠 wipe 恢复；需快照纪律 + 理想上第二台机 | T2 |
| E17 | download mode 物理按键矩阵（音量键组合从未系统试过） | 砖（工厂镜像可修 dtbo 类） | 新传输层（若可达） |
| E18 | 已解锁同型号机收购 + region0/1 全量 diff | 市场可得性 | T5 + 159 + token 字节布局一次全解 |
| E19 | JTAG 焊盘定位 + LPCore dump（工厂脚本已备）。**计划修订（2026-12-07 BootROM 裁决）**：0xbe000000 12MiB 可读窗内协处理器自带地址描述表 {name[4],base,size}（_ROM=本地 0x00800000/0x58000=352KiB、_ILM/_DLM/SRAM/CI_M/CRAM）→ 上核后先读本地 ROM 窗，盲扫变有靶读；核归属（LP/AOC）待 JTAG ID 寄存器确认 | 硬件操作 | 9 区 NS 侧镜像 + BootROM |
| E-ROM | **O1 BootROM 二进制获取线**（仓内持有量=0）。渠道排序：①用户直问 Ennea（已有联系，白名单+90 天禁运条件在案）②KuAn franklin_o1_bootrom 原帖附件/私信（公开证据只有截图，.i64/.bin 从未公开）③双 SoC-BootROMs 仓目录 watch（2026-12-07 一查均无 xring/ 目录，一次性阴性）④复刻 Ennea EUD 取证法（需工程样机） | 人际/市场，无设备风险 | **触发条件：o1_xrse_brom.bin / o1_lp_brom.bin / .i64 任一到手 → 立即派反编译 worker，优先级压过一切离线任务**。到手可裁决：容器解密实现（0x124/0x13C 哪个是 IV/tag、0x104 覆盖面、0x058 120B 记录）、下载协议隐藏命令集、rom_ext 全零策略与 NVCOUNTER 硬闸语义（降级可行性） | 🆕 获取中 |

## 5. 被忽略点清单（2026-12-07 新增，用户问题「哪里被忽略」的直接回答）

1. **暖启动 dump 的二进制代码从未提取**——E3 跑完：可读区域内未命中（机器码三重指标全零、正对照通过；carve 报告的「64MB 低熵块」是日志/数据/零页不是代码）。但 E4b 证实 w_62050000 整窗是**读取失败非真零**（AndroidFastbootApp 内 PC 0x620691F4 正落此窗），0x60000000–0x63000000 的 48MB 零区性质随之未定——「代码页已清零」与「抓取盲区」两假设都活着，裁决靠 E-cap 重抓。
2. **RPMB HMAC 密钥的「窗内存在」从未被针对性捕捉**。判词（`docs/04-lock/lock-mechanism.md`）：HMAC 记录密钥只在 UEFI 窗内、退出即抹。11-30 三组扫描全部晚于抹除（root 侧抓取），全零是预期结果；12-01 暖启动 dump 是唯一可能含密钥时刻的抓取，从未被扫。扫描器现成（A8）。E4b。
3. **mqsas/MQSNative 写分区假设从未上机**。8e5 工具链里 idmgr 三件套（get-token/set-auth-token/check-auth-token）证明小米系存在高权限系统服务；jinghu 上有没有等价物，service list 一条命令的事。E5。
4. **token 静态性从未测**。若 01-10 随机段跨 getvar 不变，一次合法签名永久有效，猎签名（二手市场、日志考古、云端泄露）成为活策略；若每次刷新则该策略整体死。E7s，两条命令。
5. **fastbootd 从未进入**。`reboot-fastboot` 在锁态 reboot* 白名单内却从未发送；userspace 侧有唯一无锁闸写类动词 `snapshot-update cancel`（GetDeviceLockStatus 只是 getprop 读 ro.boot.verifiedbootstate）。E8。
6. **允许动词的参数面未探**：`oem device-info` 后缀解析、64/65 B 命令边界（上游 AcceptCmd 有检查，小米血统的检查未知）、>4 GiB 声明截断。E6。
7. **xloader 消费 misc 已实证但从未刻画 parser 面**（0x64 注入 → 冷复位；`docs/02-bootchain/`）。root 可写 misc；xloader 在 TEE 验签之前跑。依赖 T1/xloader 明文。
8. **仓内不一致**：SPEC 引用 `06-experiments/` 目录不存在；三个 runbook 引用的 ext/ 资产不在仓内。维护项。

## 6. 对 overview 优先级的增量裁决

`docs/00-campaign/overview.md` 优先级表基于 2026-12-05 认知，按本日 DAG 调整：

| overview 旧序 | 新裁决 | 理由 |
| --- | --- | --- |
| (1) 远程解锁 | 降权 | A7 仪式模型完整后无新进攻面：服务器签名不可得、伪造数学死、官方通道死 |
| (2) fastboot 闸覆盖探针 | 拆成 E6（P2/P6，被 download 暂缓令挡）与 E8（fastbootd 进入，无需放行） | E8 是当前最低成本设备侧未跑项 |
| (3) download fuzz | 维持暂缓，E14 排在 P2 之后 | — |
| (4) ArmVFastboot 白盒 | 被 E3/E12 取代 | 暖启动窗里可能直接有本机代码，不需要外部样本对照 |
| (5) MiToken 残余动词 | 并入 E7s | 若 token 动态刷新，残余动词全无意义 |
| (6) 牺牲机 | 维持，E16/E17 排队 | — |
| 新增 | E4b 排离线 P0 | 已跑完：未命中（可读区域），后继 E-cap |
| 新增 | E5 排设备侧 P0 | 只读、分钟级（§5.3） |
| 新增（12-07 晚） | E-ROM BootROM 获取线仅次于 E-cap | 到手即派反编译 worker；E19 同步改为有靶读（§4 L3 表） |

## 7. 未解决

- E1/E4b/E3 全收口：穷举级未命中（E3 限可读区域）。**离线层全部关死**（含 gcm16 与 efuse/kat/keymat 补扫），活路集中到：设备侧 E-cap 重抓（读取盲区裁决）、L1 批次、外部获取线 E-ROM。
- 暖启动采样时刻（E-prov）已并入 E4b 考证结案：两轮抓取时 UEFI 均存活，采样窗不必压 2.9 s 前。
- O1 BootROM 获取（E-ROM）：触发条件=文件到手；Ennea「O1 fully broken」为单源声称。
- device-state 文档「SRC 受理 2026-12-02」在语料中无佐证（只有 90 天禁运记录），2027-03 不当硬约束。
- mqsas 存在性（E5）；token 静态性（E7s）；fastbootd 可达性（E8）。
- 小米 fastboot 命令层 AcceptCmd 边界（P6）。
- xloader misc parser 面（依赖 T1）。
- RpmbGetHmac(159) / Verify Token 精确语义（依赖 T1 或 E18）。
- region1 块 16/17 活动副本判定（依赖 E4b 命中或 E18）。
- 第三 GKI 构建到来后 root 链失效风险（A1 维护项）。
