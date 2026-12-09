# 实验：暖启动 RPMB HMAC 密钥横扫（E4b）

2026-12-07，离线扫描暖启动抓取的内存窗，不碰设备。语料 7 个窗、234,356,736 B。
产物：`.osint_scratch/probe_out/hmac-warmboot/REPORT.md`，扫描记录 `scans.jsonl`、`pysweep.jsonl`，真值帧 `frames/`，时刻考证 `ring_cycle1.json` 与 `ring_cycle2.json`。

## 1. 目的

锁判定判词（`docs/04-lock/lock-mechanism.md`）：RPMB 记录密钥只在 UEFI 存活期存在，UEFI 退出即抹。11-30 那三组 dump 都在 root 侧抓，晚于抹除，全零是预期结果。12-01 的暖启动抓取是唯一可能落在 UEFI 存活窗内的样本，此前从未被扫。

目的：在这些窗里判定密钥是否以明文形态出现，命中即直达写原语（DAG 节点 T2），不需要攻 RSA，也不需要撬 TEE。

## 2. 方法

真值先行。从 `C:/Repos/xiaomi-root/jinghu-dump/2026-11-30/rpmb/live/rpmb1-live.bin`、`rpmb0-live.bin` 里取 5 条已知 MAC 帧作 ground truth，帧布局经 KAT 文件逐字节比对后固定，再用扫描器把这 5 帧当注入样本自测。

| 文件 | 帧号 | 文件内偏移 | 备注 |
| --- | --- | --- | --- |
| `rpmb1-live.bin` | 63 | `0x7e00` | MAC `39d5da0e…c11b`，含 rollback index |
| `rpmb1-live.bin` | 127 | `0xfe00` | 无 rollback index |
| `rpmb0-live.bin` | 63 | `0x7e00` | 无 |
| `rpmb0-live.bin` | 48511 | `0x17afe00` | 无 |
| `rpmb0-live.bin` | 48575 | `0x17b7e00` | 无 |

帧布局【实测】：`C:/Repos/xiaomi-root/jinghu-dump/2026-11-30/kat/k64_r1b0.bin` 与 `rpmb1-live.bin[0:32768]` 逐字节相同，据此定死：MAC 在帧内 `+196`、nonce 在 `+484`、地址大端在 `+504`。布局定不下来，后面的命中统计全部无意义。

扫描面：7 个暖启动窗共 234,356,736 B。两套独立实现，避免单实现的拼法错误被当成阴性结果：

- Go 扫描器：257,607,361 次 HMAC-SHA256。
- Python 独立实现：2,015,623,236 次。
- 合计约 4.85e9 次；11 种 MAC 拼法（帧内不同字段拼接顺序）× 密钥长 16/24/32。

自测【实测】：把真值帧注入 `planted_w_00200000.bin:0x7f000`，扫描器报 CONFIRMED。检测器活着，阴性才有意义。

## 3. 结果

【实测】0 命中。约 4.85e9 次 HMAC 无一确认，可读区域内不存在明文形态的记录密钥。

扫描过程本身产出三条发现，价值高于阴性结论：

1. **`w_62050000.bin` 的两轮抓取整 1 MiB 全零出自读取失败**。依据是 `AndroidFastbootApp.dll` 的 PC `0x620691F4` 正落在这个窗内：代码在跑，那一 MiB 不可能是真零。连带结论：`0x60000000`-`0x63000000` 那 48 MB 零区的性质未定，可能是「代码页已清零」，也可能是「抓取盲区」。
2. **control-ktext 只覆盖镜像的 9%**。`control-ktext` 是 43,646,976 B 的镜像，实际被检的是 4 MiB。正对照通过只证明检测器在 4 MiB 内有效，不能外推到整个暖启动窗。
3. **采样时刻两轮都落在 UEFI 存活期**，2.875 s 不是 UEFI 死线（详见 `docs/00-campaign/errata.md` 第 29 条）。cycle2 的 print ring 最新条目 `0x65eb3f9b`，`t=39.937697` s；fastboot 空闲窗 3.353058-39.459480 s，即 `SetConfig Okay` 到 `RpmbGetHmac` 之间；整个镜像无 `ExitBootServices`、无 `BootLinux` 字样。cycle1 的 ring 最新条目 `0x65f16f6f`，`t=1.143463` s。

第 3 条的直接后果：0 命中不能读成「密钥不在窗内」。cycle2 落在 reset 路径上，密钥在抓取时刻是否已被抹除，ring 里没有能排除的证据。

## 4. 未解决与后继

1. 【未解决】`0x60000000`-`0x63000000` 的 48 MB 零区性质。「代码页清零」与「抓取盲区」两假设并存，且这一带正是 UEFI fastboot 代码的地址，裁决直接决定 T1 还有没有设备侧入口。
2. 【未解决】cycle2 的 reset 路径是否已抹掉记录密钥。要排除只能靠重抓，且抓取点必须落在 `SetConfig Okay` 之后、reset 之前。
3. 【未解决】扫描面偏窄：只覆盖可读窗的 234 MB，且 MAC 拼法限于 11 种。密钥若以派生中间态或非帧字段拼法存在，本扫描看不见。
4. 后继为 E-cap（暖启动重抓，`docs/00-campaign/research-dag.md`）：修 `0x62050000`-`0x6214FFFF` 的读取失败，补抓 `0x200000`-`0x4BA0000` 全镜像，时刻锁在 fastboot 空闲窗 3.35-39.46 s。一次抓取可能同时拿到 UEFI 代码与密钥。
