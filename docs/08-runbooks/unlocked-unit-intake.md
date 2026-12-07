# 解锁机到货验证：顺序、判据、停止条件

目标：在一台**已解锁**的 jinghu 上，把「token 存在哪、159 的语义、UEFI 判锁分支」三个零样本未知量读出来，全程不产生任何可能砖机的持久写。

适用范围：任一已解锁的小米平板 7 Ultra。若固件不是 `OS4.0.5.0.XOXCNXM`、内核串不含 `abogki553682993`，本方案的偏移、reroot 链、RPMB 工具全部不适用，见 §3 G7 的门。

## 0. 四条不变式

1. **零持久写。** 不 `fastboot flash`、不 `erase`、不 `format`、不 `oem lock`/`oem unlock`、不写 `/sys` 与 `/proc`、不 `dd` 到任何块设备、不改 `misc`/`persist`/`nvmem`/`proinfo`/`gsort`。设备侧唯一允许的写是 `/data/local/tmp` 下的临时文件，用完删。
2. **不更新系统。** 飞行模式，不插 SIM，不连 WiFi，不登录小米账号，不恢复备份。OTA 一旦把 build 换掉，全部偏移作废，且解锁态可能被刷回。
3. **一条一条发。** 有副作用的命令单条执行，发前 dump、发后 60 秒复查，不批量、不脚本循环。
4. **两台不同时接。** 所有命令带 `-s <serial>`，主机上只接一台。串错会作用到另一台（`docs/08-runbooks/reroot.md:86`）。

破例就跳过该步，并在汇总表里记「未做，原因」。方案的价值是知道缺哪块，不是凑齐步骤。

## 1. 风险分级

| 级 | 动作 | 持久写 | 失败后果 | 恢复 |
| --- | --- | --- | --- | --- |
| L0 | `getprop`、读 `/proc`、`exec-out` 读文件、`ls /dev/block` | 无 | 无 | 不需要 |
| L1 | 跑 98260 链拿临时 root（push 三个资产、load 两个 `.ko`） | 无（KernelSU 内存态） | exploit panic → 重启 | 重启，重跑 |
| L2 | fastboot 只读动词：`getvar:<name>` 单条、`oem device-info`、`oem lock-state` | 无 | USB OUT 永久 NAK（`getvar all` 已知会楔） | 物理断电 |
| L3 | `oem` 探测，只发**必然被拒**的输入 | 无 | 未知；以 region1 哈希前后一致为准 | 断电 |
| L4 | 所有写动作 | 有 | 砖 | 无 |

L4 禁试清单，不解释、不试探：

`flash`、`erase`、`format`、`oem lock`、`oem unlock`、`flashing *`、`set_active`、`reboot edl`、`reboot download`、`reboot ffbm`、`reboot factory`、`dd` 到 `/dev/block/*`、任何 `echo > /sys/...` 或 `/proc/...`。

这台机器上也不跑这三样：`tools/xrdram-sweep.py`（11.4 GiB 物理读，压力大且本阶段无收益）、`tools/xrbrom-probe.py`（会触发复位）、`native/smcfuzz.c`（未知 FID 可能复位或挂死）。

## 2. 为什么这套动作不会砖

砖只有一条路径：持久存储被写成不可启动的状态。覆盖点有四个，全部在禁试清单里。

- 引导链分区（`xbl`、`uefi_b`、`vbmeta`、`boot`）：不写。
- RPMB 两个 region：只用 `RPMB_IOC_RBLOCKS_CMD` 读。读请求不改数据、不改 `write_counter`，器件侧只回帧。
- `nvmem`/`persist`/`proinfo`/`gsort`：只读，且这几个分区没有公开镜像，写坏即不可恢复，所以连测写也不做。
- efuse：一次可写，任何工具都不碰。

KernelSU 由 `libexploit.so` 加两个 `.ko` 在内存里装载，重启即清（`docs/08-runbooks/reroot.md` §3）。唯一无法归零的是 exploit 自身触发 panic 的概率，结果是重启，不是砖。

## 3. 顺序与门

段的顺序按「先建立可证明没变的基线，再做可能有副作用的动作」排。G7 必须排在 G6 之前，原因见 G6。

### G0 到货前，宿主侧

| 项 | 动作 | 判据 |
| --- | --- | --- |
| 工具 | 确认 `native/rpmbdump.c`、`tools/jinghu-reroot.ps1`、`ext/xring-CVE-2026-98260-OS4.0/android/app/src/main` 三个资产在位 | 当前工作区 `tools/` 与 `native/` 是空目录，必须先补齐或从其他副本取回 |
| 对照基线 | 在手头锁定机上跑一次 `rpmbdump`，保存 region0/region1 全量与 `write_counter` | 16384 帧、`result=0x0000`，否则 G7 无法判读 |
| 官方哈希 | 从官方包提取 `vbmeta_a/b`、`boot_a/b`、`xbl`、`uefi_b` 的 SHA256 | 拿不到就记「无官方基线」，G4 降级为记录现状 |
| 目录 | 建 `evidence/unlocked-unit-YYYYMMDD/`，dump 命名 `g<门>-<名>.bin` | 每个文件有 SHA256 |
| 隔离 | 主机只接一台设备，关闭自动同步与自动挂载 | `adb devices` 只一行 |

### G1 拆箱，不接电

拍照留证：机身、屏幕、螺丝、封条、USB 口磨损、开机键手感。记录 SN，只落本地，不进公开文档。

判据：有明显拆机痕迹就记「非原封」，流程不变。

### G2 首启，断网

不插卡、不连 WiFi、跳过账号与备份，进桌面后等 3 分钟。

记录：解锁警告页文案与停留秒数、是否 orange、`设置 > 关于` 的版本串与内核串。

【停止】卡 logo 超过 10 分钟、反复重启、黑屏但 USB 有枚举。触发后只做 G3 的 `getprop` 与 G5 的 `getvar:product`、`oem device-info`，其余不做。

### G3 系统内 L0 采集

```bash
ADB=/c/Users/Administrator/agent-src/tools/platform-tools/adb.exe
S="-s <SERIAL>"
OUT=evidence/unlocked-unit-YYYYMMDD

$ADB $S exec-out getprop > $OUT/g3-props.txt
$ADB $S shell uname -r > $OUT/g3-uname.txt
$ADB $S shell cat /proc/device-tree/chosen/bootargs > $OUT/g3-bootargs.txt
$ADB $S exec-out cat /proc/fastbootlog > $OUT/g3-fastbootlog.bin
$ADB $S shell ls -l /dev/block/by-name/ > $OUT/g3-byname.txt
$ADB $S shell cat /proc/partitions > $OUT/g3-partitions.txt
$ADB $S shell df -h /data > $OUT/g3-df.txt
```

【注意】`/proc/fastbootlog` 必须 `exec-out`，`adb shell` 的 CRLF 会毁二进制（`docs/08-runbooks/device-access.md` §5）。

关键属性，逐条对照：

| 属性 | 期望（已解锁） | 异常含义 |
| --- | --- | --- |
| `ro.boot.flash.locked` | `0` | `1` 说明没解或状态回退，停 |
| `ro.boot.verifiedbootstate` | `orange` | `green` 说明 AVB 还开着，解锁可能只是 flag |
| `ro.boot.veritymode` | `disabled` 或 `enforcing` | 与上一条交叉验证 |
| `ro.boot.slot_suffix` | 记下来 | 决定后续读哪个槽 |
| `ro.boot.bootreason` | `AP_S_COLDBOOT` | 其他值说明有异常复位历史 |
| `ro.boot.vbmeta.digest` | 与官方 `vbmeta` 一致 | 不一致说明刷过非原厂 vbmeta |
| `ro.build.version.incremental` | 记录 | 决定 G7 能否跑 |

### G4 完整性核对

无 root 阶段只能做属性级核对（上一张表最后两行）。分区级哈希留到 G7 拿到 root 之后补做：`su -c 'sha256sum /dev/block/by-name/vbmeta_a'` 等，逐分区，对上官方包。

判据：`boot`、`vbmeta`、`uefi_b`、`xbl` 中任何一个与官方包不一致，标记「非原厂基线」。后续所有 diff 只与这台机器自身比，不能与锁定机混用。

### G5 fastboot L2

一条一条发，单条超时 5 秒，无响应就断电重来，不重试第二次。

```bash
FB=/tmp/pt-old/platform-tools/fastboot.exe
$FB $S getvar:product
$FB $S getvar:serialno
$FB $S getvar:unlocked
$FB $S getvar:secure
$FB $S getvar:current-slot
$FB $S getvar:slot-count
$FB $S getvar:max-download-size
$FB $S oem device-info
$FB $S oem lock-state
```

【禁止】`getvar all`。锁定态实测之后 USB OUT 永久 NAK，只能物理断电（`docs/08-runbooks/device-access.md` §6）。

判据：`unlocked` 的返回值与 `ro.boot.flash.locked=0` 一致。不一致就记「状态不一致」，跳过 G6。

### G7 临时 root 与 RPMB 基线（必须先于 G6）

前置门两条，缺一不跑：

1. `uname -r` 含 `abogki553682993`。不含就不跑 98260，符号表选择会走错（`docs/08-runbooks/reroot.md` §1）。此时标记「无 root 路径」，跳过 G7、G8 的 RPMB 部分，只保留 G3、G5、G6、G9。
2. 电量高于 60%，USB 供电接上。

```powershell
powershell -ExecutionPolicy Bypass -File tools\jinghu-reroot.ps1 -Serial <SERIAL>
```

预期一轮 18.7 秒。5 轮不成功就停，不加大 `-Attempts`，panic 概率随轮次累积。

拿到 `su -c id` 里 `uid=0` 之后，立刻建立基线，顺序不能反：

```bash
$ADB $S shell su -c 'blockdev --getsize64 /dev/block/by-name/misc'      # 先量尺寸
$ADB $S exec-out "su -c 'dd if=/dev/block/by-name/misc'" > $OUT/g7-misc.bin
# RPMB region1 先，8 MiB / 16384 帧
$ADB $S shell su -c '/data/local/tmp/rpmbdump -d /dev/rpmb0 -r 1 -o /data/local/tmp/r1.bin'
$ADB $S pull /data/local/tmp/r1.bin $OUT/g7-rpmb-region1.bin
$ADB $S shell su -c 'rm -f /data/local/tmp/r1.bin'
# region0 后，24 MiB / 49152 帧
```

二进制一律 `exec-out` 或 `pull`，不走 `adb shell` 重定向（CRLF）。

【判据】每帧 `result=0x0000`；记录 `write_counter`；region1 与锁定机 dump 做逐帧 diff，差异表当场写。

【停止】`result != 0x0000`、单次读超时 120 秒、设备重启。任一触发就停，不连续重试超过 3 次。

### G6 oem 动词 L3

前置：G7 的 region1 哈希已在手，才能证明这一步没写东西。

只发「必然被拒」的输入，绝不发可能成功的输入。

```bash
$FB $S oem check-token                    # 先无参，看是否列出子命令
$FB $S oem check-token AAAA...            # 48 字节全零的 base64，必然验签失败
$FB $S oem get-hwid
$FB $S oem read-persist
$FB $S oem info
```

每条之后重读 region1 哈希，比对 G7 基线。变了就停，落盘全部日志。

【判据】`check-token` 返回 `ret=2` 说明断在形状闸门（11 到 19 µs）；`ret=5` 说明进了 RSA（282 到 315 µs）。两个值都能直接对上 `docs/04-lock/lock-mechanism.md` §3 的表。若 `check-token` 在线可用，它就成了毫秒级 oracle，替代现在「每次提交都要重启」的循环，这是这台机器最值钱的产出。

【停止】返回里出现 `written`、`success`、`unlocked`、`okay` 之外的成功语义；设备重启；USB 掉线 60 秒；屏幕异常。

### G8 多次启动差分

三次正常重启加一次断电重启。每次：`adb reboot`（不用 `reboot edl`）→ 等启动完成 → 重跑 reroot（18.7 秒）→ dump region1 与 `misc`。

【判据】

- 块 16、17 的 rollback epoch 每次启动都变，说明 UEFI 在 2.875 s 写这两块（`docs/04-lock/lock-mechanism.md` §4）。
- 其余块保持不变，若有稳定的非零块，就是候选 token 记录。
- 断电重启后的 `misc` bootctrl 计数与 RIC 变化，用来区分「每次写」与「仅解锁时写」。

### G9 UEFI 日志

`logfs`（FAT12）里每次启动写一个 `UEFILOGn.TXT`，索引 277-289。需要 root，读法同锁定机（`docs/08-runbooks/device-access.md` §5）。全部取出。

【判据】找到 token 命中分支的完整序列，不是 `Verify Token : Not Found`。重点看 `RpmbGetHmac(159)` 之后到 `Verify Token` 之间的行，以及失败时 `ret` 的值。

### G10 汇总

三张表，三类结论。

| 表 | 内容 |
| --- | --- |
| region1 diff | 与锁定机、与自身多次启动的差异，标出 token 候选块 |
| 属性 diff | G3 表里的每一项，与锁定机的对照 |
| oem 面 | 解锁态放开的动词清单，以及 `check-token` 是否在线可用 |

| 结论 | 判定依据 | 决定下一步 |
| --- | --- | --- |
| token 在 RPMB region1 | 出现稳定非零块，且解锁机上存在、锁定机上不存在 | 攻击面收敛到写记录，攻 key 与记录 MAC key |
| token 不在 RPMB | region1 只有 rollback 块 | 转 `nvmem`、`persist`、`misc` 找，写 region1 路线作废 |
| 状态有不可逆成分 | `misc` 或 `nvmem` 留痕且与 efuse 相关 | 排除软件回锁，转向 efuse 侧研究 |
| `check-token` 在线可用 | 返回 `ret=2`/`ret=5` 且 region1 未变 | 建形状闸门 fuzz 靶场，取代重启循环 |

## 4. 停止条件汇总

| 触发 | 动作 |
| --- | --- |
| `ro.boot.flash.locked=1` | 停全部，先问卖家 |
| 卡 logo、反复重启、黑屏有 USB | 只做 L0，等两分钟再判断 |
| 任一 L3 命令后 region1 哈希变化 | 停，落盘全部日志，不再发任何 oem 动词 |
| reroot 连跑 5 轮不成功 | 停，不加大轮次 |
| RPMB 读 `result != 0x0000` | 停，记录帧号与错误码 |
| USB 掉线超过 60 秒 | 断电冷恢复，本轮实验作废，不重试 |

## 5. 时间预算

| 段 | 预计 | 卡点 |
| --- | --- | --- |
| G0 | 半天 | 工具补齐是主要工作量，`tools/` 与 `native/` 现在是空的 |
| G1 到 G5 | 半天 | 无 |
| G7 | 一天 | build 门不过则零天结束 |
| G8 | 一天 | 每次重启都要重跑 reroot |
| G6、G9 | 半天 | G6 依赖 G7 的基线 |
| G10 | 半天 | 无 |

合计三到四天。若 G7 的 build 门不过，整个方案缩到一天以内，只剩属性、fastboot 动词与系统日志。

## 6. 交付物

- `evidence/unlocked-unit-YYYYMMDD/` 下全部 dump 与 SHA256 清单。
- `docs/04-lock/lock-mechanism.md` §4、§8 按实测更新。
- `docs/03-tee/open-questions.md` 里 159 那一行改成已解或写清仍未知。
- `docs/05-surface/dead-ends.md:85` 的复活条件标注执行结果。
