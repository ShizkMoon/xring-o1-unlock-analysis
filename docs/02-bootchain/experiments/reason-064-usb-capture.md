# 实验：0x64（XR_AP_COMBINATIONKEY）注入时的 USB 枚举与启动形态

2026-11-30 19:49 到 20:12，厂商实验室机（jinghu，`25032RP42C`，OS4.0.5.0.XOXCNXM，BL 锁定，内存态 root）。目的：验证 reason 码 `0x64` 是否会把设备带进主机可见的下载模式，以及那个流传的"55 秒等待窗"是否存在。

## 1. 装置

`usbwatch.ps1` 每秒用 `Get-PnpDevice -PresentOnly` 取 USB 相关子集（`InstanceId` 以 `USB\` 或 `USBSTOR\` 开头，或 Class 为 `Ports`、`USBDevice`），与上一拍差集，只在变化时打一行 `ADD/DEL/MOD`，带相对时间与毫秒墙钟。同时直接连 adb server 的 5037 端口查设备状态，绕开 `adb.exe`（设备消失时客户端会卡住）。每 30 秒一条心跳，用来证明采样没有中断。

基线快照 29 个 USB 相关 PnP 节点。判定三个 VID:PID：`18d1:4e11`（Android ADB）、`18d1:d00d`（fastboot）、`2717:ff88`（工厂下载模式）。

## 2. 时间线

三次运行，同一脚本、同一端口、同一根线。

| 运行 | 发射 | `DEL 18d1:4e11` | `ADD 18d1:4e11` | `ADB device` |
| --- | --- | --- | --- | --- |
| 0x64 第一次 | 19:50:04 (+4.8 s) | +9.4 s | +28.3 s | +29.3 s |
| 0x64 第二次 | 20:08:30 (+4.6 s) | +9.2 s | +28.4 s | +29.4 s |
| 对照 `reboot,shell` | 19:59:29 (+5.8 s) | +10.3 s | +26.3 s | +27.4 s |

`persist.sys.boot.reason.history` 记到了字符串，说明 reason 送达 Android：

```
reboot,xr_ap_combinationkey,1796039425
reboot,xr_ap_combinationkey,1796040531
reboot,shell,1796039987
```

## 3. 结果

USB 总线上只发生一件事：手机自己的 `18d1:4e11` 消失再出现。全程没有 `2717:ff88`，没有新 COM 口，没有 `18d1:d00d`，没有未知设备，没有同一设备的二次枚举。

| 区间 | 0x64 第一次 | 0x64 第二次 | 对照 |
| --- | ---: | ---: | ---: |
| USB 断开到内核起跑 | 10.0 s | 9.3 s | 6.2 s |
| USB 断开到 USB 回来 | 18.93 s | 19.17 s | 16.03 s |
| USB 断开到 adb 可用 | 19.92 s | 20.20 s | 17.08 s |

UEFI 侧读数（`logfs` 对应 Boot_Index）：

| 观测点 | 0x64 | 对照 |
| --- | --- | --- |
| `soft reboot reason is 0x` | `0xFF` | `0x4` |
| `pmic reboot reason is 0x` | `0x0` | 非 0 |
| `Dfx reset crg reason is 0x` | `0x0` | 非 0 |
| `RebootReason=` | `AP_S_COLDBOOT` | `AP_S_COLDBOOT` |
| `Bootmode -` | `normal` | `normal` |

## 4. 判定

`XR_AP_COMBINATIONKEY` 是一条"写进 reason 寄存器、在 UEFI 之前被消费、随后冷复位正常开机"的路径。它没有对应的 USB 形态，也没有可被主机观测到的等待窗口。

三条支撑：

1. `soft reboot reason` 是 `0xFF`，即寄存器擦除态，说明 UEFI 根本没看到 0x64。普通 `adb reboot` 在同一台机器上读到 `0x4`，证明这条通路本身是通的。消费点在 UEFI 之前的某级，未定位。
2. 冷复位三处一致：PMIC reason `0x0`、crg reason `0x0`、soft reason `0xFF`。
3. 900 ms 左右的时间差（10.0 / 9.3 对 6.2）与两次注入的冷复位形态吻合，是可测代价，不是异常。

历史上的"注入 0x64 后停留 55 秒"是相邻两次启动的间隔被读成一次启动。今天两次都是单次启动，18.9 s 与 19.2 s。该结论已在勘误表登记。

## 5. 未解决与边界

- 只测了 `0x64`。其它 named reason 由 `jinghu-uefi-input-e1e3-results.md` 的 9 轮实验覆盖，结论同向：全部消毒成 `0xFF`。
- 没有测按键组合。`0x64` 走的是 reason 参数路径，物理按键走的是另一条判据（见 `docs/02-bootchain/experiments/download-mode-probe.md` §5 的未测矩阵）。
- 没有抓 USB 描述符。`2717:ff88` 未出现，所以没有可抓的对象。
- 消费点（谁把 0x64 抹成 0xFF）没有定位到函数，只有 `mdr.c:79` 的掩码证据。
