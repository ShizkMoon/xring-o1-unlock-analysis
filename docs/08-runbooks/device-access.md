# 设备接入与工具位置

jinghu 的接入方式、工具落点、以及那些会让一次实验白做的细节。全部命令在 Windows PowerShell 或 MSYS bash 下都能跑，路径按需改。

## 1. 设备

| 项 | 值 |
| --- | --- |
| 型号 | 小米平板 7 Ultra，代号 `jinghu`，型号号 `25032RP42C` |
| SoC | 玄戒 O1（XRING O1） |
| 固件 | OS4.0.5.0.XOXCNXM（Android 17） |
| 内核 | `6.18.21-android17-5-g284297031c53-abogki553682993-4k`，clang 22.0.1，2026-08-31 构建 |
| adb 序列号 | `0586D49041A00540` |
| 分区 | 102 个 by-name，无 `lk`、无 `abl`、无 `esp`/`efisp` |

固件与内核串是硬前提。`uname -r` 不含 `abogki553682993` 时，本仓的偏移表、`violin_kernel_links`、TA 命令面结论全部不适用。

## 2. 主机工具

| 工具 | 位置 | 备注 |
| --- | --- | --- |
| adb | `C:\Users\Administrator\agent-src\tools\platform-tools\adb.exe` | platform-tools 37.0.1；另有 `%LOCALAPPDATA%\Android\Sdk\platform-tools\` 一份 |
| fastboot | `/tmp/pt-old/platform-tools/fastboot.exe` | MSYS bash 里没有 `fastboot` 命令，锁态下能用的动词只有两条 |
| Python | 3.12.10 | 脚本依赖 `pyserial`、`pyusb`、`paramiko` |
| PowerShell | 5.1 或 7 | 所有 `.ps1` 都用 `-ExecutionPolicy Bypass` 跑 |

`adb` 在 PATH 里常常是 `adb.cmd` shim。`Start-Process` 不能执行 `.cmd`，脚本会从 shim 里提取真实 exe；手工调时直接用 `.exe` 全路径。

## 3. 仓库内的工具

| 路径 | 用途 |
| --- | --- |
| `tools/jinghu-reroot.ps1` | 重启后恢复 root，见 `docs/08-runbooks/reroot.md` |
| `tools/fdl.py` / `tools/fdl_probe.py` | 下载模式协议实现与只读探测（`test_fdl.py` 52 条断言） |
| `tools/xrdload2.py` + `native/xrdump.c` | 内核模块物理读原语，实时 kallsyms 重定位 |
| `tools/xrdram-sweep.py` | DRAM 全盘扫描（11.4 GiB，双 KAT 交叉验证） |
| `native/xrsinv.c` + `tools/build-xrsinv.sh` | 内核侧 TEE 直调，绕开 `/dev/tee0` 的 CA 路径校验 |
| `native/tainvoke.c` / `native/nsmount.c` / `native/taopen.c` | 用户态 TA 通道：invoke、身份冒充、裸 ioctl |
| `native/tango32test.c` | tango32 能力面测试 |
| `native/smcfuzz.c` + `tools/smcfuzz_load.py` | SMC FID 全表扫描 |
| `tools/nve_tool.py` | NV 条目解析与 dump |
| `tools/reason-sweep/` + `tools/watch-download-mode.ps1` | reason 码注入与 USB 枚举观察 |
| `tools/xrbrom-probe.py` | bootrom 物理探测（会触发复位，慎用） |

设备侧工作目录统一在 `/data/local/tmp`：`xr98260`（exploit）、`su`（wrapper）、各探针与 `.ko`、`reroot-attempt<N>.log`。

## 4. 日常命令

```bash
ADB=/c/Users/Administrator/agent-src/tools/platform-tools/adb.exe
S="-s 0586D49041A00540"

$ADB $S devices
$ADB $S shell uname -r
$ADB $S shell getprop ro.build.version.incremental
$ADB $S shell getprop ro.boot.flash.locked      # 锁定态为 1
$ADB $S shell su -c id                          # 有 root 时 uid=0, context=u:r:ksu:s0
$ADB $S shell su -c getenforce                  # late-load 之后为 Enforcing，属正常
```

锁状态与启动原因的读法：

```bash
$ADB $S shell cat /proc/device-tree/chosen/bootargs
$ADB $S shell 'dmesg | grep -iE "lock|unlock|secboot|avb|vbmeta|rom_ext|xrse"'
$ADB $S shell su -c 'cat /proc/iomem /proc/partitions'
```

## 5. 观测通道

| 通道 | 读法 | 注意 |
| --- | --- | --- |
| `logfs`（FAT12） | 每次 UEFI 启动写一个 `UEFILOGn.TXT`，索引 277-289 连续 | 预启动环境唯一持久可读日志，oracle 的信号源 |
| `/proc/fastbootlog` | 262,144 B | **必须 `adb exec-out`**，`adb shell` 的 CRLF 会毁二进制 |
| `/data/vendor/mitee/mitee.log` | 实时落盘，5 分钟轮转 | 真正的 TEE 日志；`/proc/mitee_log` 是活管道，`cat` 会挂死 |
| USB 枚举 | `tools/reason-sweep/pnp_monitor.ps1` | 观察是否出现 `2717:FF88` |
| 内核日志 | `adb shell su -c dmesg` | 重启后丢，重要内容先落盘 |

二进制一律用 `exec-out`：

```bash
$ADB $S exec-out "su -c 'dd if=/dev/block/by-name/misc bs=4096'" > misc.img
```

## 6. 注意事项

**锁态 fastboot 只放行两条 `oem` 命令。** `oem device-info`（回 `unlocked:false`）与 `oem lock-state`。其余 `oem selinux`、`check-token`、`get-hwid`、`read-persist`、`info`、`get-boot-info` 全部返回 `fb lock: true, operation not permitted`。别按高通机型的习惯去试 cmdline 注入。

**`getvar all` 之后可能 wedge。** fastbootd 在锁定态下 `getvar all` 之后 USB OUT 会永久 NAK，只能物理断电。要枚举变量就一条一条取。

**`adb reboot edl` / `adb reboot download` 无效。** 玄戒 O1 不进下载模式，`ffbm`/`factory`/`edl`/`download` 四条软件路径实测全断。反复试只是消耗时间。

**设备黑屏但 USB 还在。** 曾出现 fuzz 之后 adb offline 18 分钟、屏幕全黑、USB 仍枚举 `18D1:4E11`（`BusReportedDeviceDesc=jinghu`）的情况，无 fastboot、无 `2717:FF88`。电源键冷恢复，启动原因 `AP_S_COLDBOOT`。遇到这种状态先等两分钟再动手。

**写实验前先备份。** 不可再生分区（`proinfo`、`nvdata`、`nvmem`、`persist`、`frp`、`protect_f/s`、`nvcfg`、`gsort`）没有公开镜像，丢了就是真砖。`rom_ext` 是链根且零售包里没有镜像，任何情况下不写。

**内核模块开发的三个坑。** 访问掉电 MMIO 域会总线级挂死（`reboot` 系统调用都不返回）；`insmod` 自旋会占死 `module_mutex` 拖垮整机；模块要过 BTI 桩、kCFI typehash（`0x6fbb3035`）、实时 kallsyms 三道关，照 `native/xrdump.c` 的写法来。

**`/proc/mitee_log` 不要 `cat`。** 它是活管道，被 tee-supplicant 独占消费，读会永久阻塞。要看日志去 `/data/vendor/mitee/mitee.log`。

## 7. 验证清单

接手第一天的只读检查，全部应通过：

```bash
$ADB $S devices                          # 恰好一台 device
$ADB $S shell uname -r                   # 含 abogki553682993
$ADB $S shell getprop ro.boot.flash.locked   # 1
$ADB $S shell 'ls -l /dev/block/by-name/ | wc -l'   # 约 102
$ADB $S shell 'ls /dev/tango32 /dev/rpmb* /dev/tee* 2>/dev/null'
```

任何一条不符合预期，先解决接入问题，再谈实验。

## 8. 未解决

1. `2717:ff88` 在下载模式下的真实描述符未抓（`usb.ids` 写的是 RNDIS+ADB 复合设备，与 CDC ACM 冲突，见 `docs/07-ecosystem/osint.md` §3.5）。
2. fastboot wedge 的触发条件只知"`getvar all` 之后"，是否与某条具体变量有关未定。
3. `/proc/fastbootlog` 的 262,144 B 是环形还是追加未验证，旧日志会不会被覆盖直接决定它能不能当历史窗口用。
4. 黑屏 + USB 仍枚举的那个状态没有根因，怀疑是 fuzz 之后 USB 控制器状态残留，没有取证。
