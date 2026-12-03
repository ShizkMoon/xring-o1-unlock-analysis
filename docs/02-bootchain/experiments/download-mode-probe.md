# 实验：工厂下载模式入口探测

2026-12-01，jinghu（`25032RP42C`，OS4.0.5.0.XOXCNXM，BL 锁定，内存态 root）。目的：找到能进 `2717:FF88`（`fdt-cli` 的下载模式）的入口，或证明软件侧没有入口。

判定方法：每条命令发出后 30 秒内轮询 PnP，看出现 `18D1:4E11`（Android）、`18D1:D00D`（fastboot）、`2717:FF88`（下载模式）中的哪一个。出现目标形态就停。

## 1. `adb reboot` 参数矩阵

| 参数 | 观察 | 判定 |
| --- | --- | --- |
| `bootloader` | 约 13 s 后 `USB\VID_18D1&PID_D00D\0586D49041A00540 [Android Bootloader Interface]` | 进 fastboot |
| `fastboot` | 同上 | 与 `bootloader` 等价 |
| `edl` | 冷启动回 Android，`ro.boot.bootreason=AP_S_COLDBOOT,NA` | bootloader 没有 edl 分支 |
| `download` | 回 Android | 无对应分支，但 history 记到了 `reboot,download` |
| `recovery` | 27 s 窗口内 USB 零枚举，两轮 40 s 等待仍等不到 Android | recovery 不带 USB gadget，退出时间在 27 s 到 110 s 之间 |
| `ffbm` | 未测，发命令时设备还在 recovery 里 | 待测 |
| `factory` | 同上 | 待测 |

`adb reboot edl` 的现场原文：

```text
$ adb reboot edl
$ sleep 12; cat /proc/uptime; getprop ro.boot.bootreason
17.25 100.58
AP_S_COLDBOOT,NA
```

`uptime` 归零说明确实重启了，`bootreason` 说明 bootloader 把它当普通冷启动。`persist.sys.boot.reason.history` 里能看到 `reboot,download`、`reboot,fastboot`，所以字符串是送达的，缺的是消费分支。

## 2. `fastboot oem` 矩阵

| 子命令 | 回复 | 是否复位 |
| --- | --- | --- |
| `device-info` | `(bootloader) Device unlocked: false` + OKAY | 否 |
| `lock-state` | `OKAY [ 0.001s]`，无载荷 | **是**，回 OKAY 后立刻复位 |
| `edl`、`reboot-edl`、`enter-edl`、`download`、`help` | `FAILED (remote: 'fb lock: true, operation not permitted')` | 否 |
| `get-rdninfo-status`、`get-bw-chipid`、`print-factory` | 同上 | 否 |
| `zzzznotacommand` | 同上 | 否 |

最后一行是这份矩阵里最有信息量的一条：杜撰的名字拿到与真实命令完全相同的锁错误，说明闸在名字分派之前。错误文案不能用来区分"命令存在但被锁"与"命令不存在"。

`lock-state` 是唯一一条"回 OKAY 然后立刻踢出 fastboot"的允许命令，无名、无载荷、无返回值，设备重新起来是 Android。一台锁定机在 bootloader 里被一条只读名义的命令终止会话，这件事本身就可利用。

```text
$ timeout 8 fastboot oem lock-state
OKAY [  0.001s]
Finished. Total time: 0.001s
$ fastboot devices
(空)
```

## 3. `getvar` 面

bootloader 段（`18d1:d00d`）只放 8 条：

| 变量 | 值 |
| --- | --- |
| `product` | `jinghu` |
| `variant` | `XR_UFS` |
| `unlocked` | `no` |
| `current-slot` | `b` |
| `slot-count` | `2` |
| `slot-successful:a` / `:b` | `no` / `yes` |
| `max-download-size` | `536870912`（512 MiB） |
| `all` | `FAILED (remote: 'Something went wrong when looking up the variable')` |

`serialno`、`secure`、`hardware`、`hw-revision`、`battery-voltage`、`partition-type:boot`、`partition-size:boot`、`soc-id`、`soc_id` 全部是同一句 `Something went wrong when looking up the variable`。锁定状态把变量面压到只剩 8 条，连 `partition-size` 都不给。

`fastbootd`（userspace fastboot）面宽得多：`is-userspace: yes`、`version: 0.4`、接口字符串 `fastbootd`、`partition-size:super: 0x2C0000000` 可读，`getvar all` 先吐 130 余行 `(bootloader)` 变量再 `FAILED (remote: 'Device is locked')`，其中 115 条 `partition-size:*` 可读（`rom_ext_a:0x20000`、`auth_cert_a:0x8000`、`xloader_a:0x100000`、`misc:0x400000`、`logfs:0x800000`、`blackbox:0x9A00000`、`ffu:0x800000`）。`fetch` 不支持（`Device does not support fetch command.`）。这些尺寸与刷机脚本里的数字一致，不算新情报。

两个实现的锁错误不同（bootloader 是查表失败，fastbootd 是 `Device is locked`），说明 fastboot 的两段不是同一套代码。

## 4. 可复现的 fastbootd wedge

锁定状态下执行 `fastboot getvar all`，在 `FAILED (remote: 'Device is locked')` 之后，bulk OUT 端点永久 NAK。此后每一条命令都是：

```text
FAILED (AdbWriteEndpointSync failed: 信号灯超时时间已到 (121))
```

`fastboot reboot` 也一样。USB 设备仍在枚举，`fastboot devices` 仍能列出序列号，ep0 控制传输正常，说明 gadget 活着、只有 bulk OUT 0x01 被 NAK 到超时。

设备侧确认，不是 Windows 驱动：`libusb` 直连同样超时。以下恢复动作全部无效，只能断电重启：

| 动作 | 结果 |
| --- | --- |
| `Disable-PnpDevice` / `Enable-PnpDevice` | 仍超时 |
| `pnputil /restart-device` | `Device restarted successfully`，仍超时 |
| `pnputil /remove-device` + `/scan-devices` | 重新枚举，仍超时 |
| 停用再启用整个 `USB\ROOT_HUB30` 口 | 重新枚举，仍超时 |
| `libusb_reset_device` | `reset ok`，仍超时 |
| `clear_halt(0x01)` / `clear_halt(0x81)` | 都成功，仍超时 |
| `set_configuration(1)` | 成功，仍超时 |

复现率：本轮 1 次观测、1 次命中。成因是假设，不是结论。

对防守方：不影响 bootloader，不影响正常启动，断电即恢复，没有持久化影响。对自动化：产线或售后的脚本若在锁定机上跑 `getvar all`，会卡死在这里。

## 5. 未测：按键矩阵

这是唯一还没被否掉的入口，也是"判据在 XBL 早期"那条假设的唯一实测手段。七组组合，每组之间等 USB 消失再开始下一组：

1. 关机，按住音量减，插 USB 10 秒。
2. 关机，按住音量加，插 USB 10 秒。
3. 关机，音量加与音量减同时按住，插 USB 10 秒。
4. 关机，音量减 + 电源 15 秒（先确认出来的不是 `18D1:D00D`）。
5. 关机，音量加 + 电源 15 秒。
6. 关机，音量加 + 音量减 + 电源同时按住 15 秒。
7. 开机状态按住音量减再 `adb reboot`。

每组记三件事：枚举到的 VID:PID、屏幕内容、是否回 Android。

明确不做：写 `misc` 的 bootmode 字段（实机 `misc` 4 MiB，包里 `images/misc.img` 只有 4096 字节且全零，写入约定未知）；破坏 `xloader_a/b` 逼 BootROM 落进下载模式（需 LU0/LU1 全量备份，且 `fdl.py conn` 已在已知好状态跑通）。

## 6. 判定

软件侧没有入口。`adb reboot` 的 6 个参数全部落在 Android 或 fastboot，`fastboot oem` 的 10 个名字里只有 2 个被允许（一个只读、一个踢会话），`getvar` 面在锁定态被压到 8 条。下载模式的入口若存在，只能在 BootROM 或 XBL 内部的判据里，而 BootROM 不枚举 USB。

顺带钉死三条反面事实：`adb reboot recovery` 期间 USB 完全不枚举；`sec_xloader_usb.img` 是 `0x9ABCDEF0` 容器的密文，能读到的明文只有证书段（`NVCOUNTER:10`）；113 MiB 的 UEFI 保留窗里 `download mode`、`fdl`、`test mode`、`FF88` 四个字符串计数为 0。

## 7. 未解决

1. 按键矩阵七组未跑。
2. `adb reboot ffbm` 与 `factory` 未测（当时设备在 recovery 里）。
3. fastbootd 的 `flashing get_unlock_ability`、`fetch`、`snapshotted` 面没测完，设备在测到一半时进了 wedge。
4. wedge 的复现率只有 1/1，成因未定。
5. bootloader 段是否还有别的允许 `oem` 名字。闸在名字分派之前，所以靠错误文案枚举不出来，只能靠试名字加观察会话是否存活。
6. `sec_xloader_usb.img` 证书里的 `NVCOUNTER:10` 与分区版容器的 `NVCOUNTER:1` 不一致，含义未定。
