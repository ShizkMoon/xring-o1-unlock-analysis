# reroot：重启后恢复 root

设备重启后 KernelSU 是内存态，root 消失。`tools/jinghu-reroot.ps1` 按 App 内的同一条路径重放 98260 链，以 shell（uid 2000）身份执行 exploit，轮询到 `su` 可用为止。实测成功一轮 18.7 秒。

## 1. 前置

| 项 | 要求 |
| --- | --- |
| 设备 | jinghu，OS4.0.5.0.XOXCNXM，内核 `6.18.21-android17-5-g284297031c53-abogki553682993-4k` |
| 主机 | Windows，PowerShell 5.1 或 7 |
| adb | 可用；`adb devices` 只列出一台 `device` |
| 资产 | `libexploit.so`、`kernelsu-violin.ko`、`ksufd.ko` 在 `ext/xring-CVE-2026-98260-OS4.0/android/app/src/main` 下 |

内核串对不上就别跑：`abogki` 号决定 `violin_kernel_links` 表的选择，别的构建号会走错符号表。

## 2. 用法

```powershell
cd C:\Repos\xiaomi-root

# 最常用
powershell -ExecutionPolicy Bypass -File tools\jinghu-reroot.ps1

# 多设备或换线
powershell -ExecutionPolicy Bypass -File tools\jinghu-reroot.ps1 -Serial 0586D49041A00540

# 竞态一直失败时加轮次
powershell -ExecutionPolicy Bypass -File tools\jinghu-reroot.ps1 -Attempts 8 -AttemptTimeoutSec 90

# 资产已确认在位，跳过 push
powershell -ExecutionPolicy Bypass -File tools\jinghu-reroot.ps1 -SkipPush
```

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `-Serial` | `0586D49041A00540` | adb 序列号，所有命令带 `-s` |
| `-AdbPath` | 自动 | 依次找 PATH 的 `adb.exe`、`adb.cmd` 里的真实 exe、`%LOCALAPPDATA%\Android\Sdk\platform-tools\`、`%USERPROFILE%\agent-src\tools\platform-tools\` |
| `-Attempts` | 5 | exploit 最多跑几轮 |
| `-AttemptTimeoutSec` | 90 | 单轮从起进程到 `su` 就绪的上限 |
| `-BootWaitSec` | 180 | 开始前等设备上线的上限 |
| `-PollMs` | 2000 | 轮询 `su -c id` 的间隔 |
| `-DeviceTmp` | `/data/local/tmp` | 设备侧工作目录 |
| `-AssetRoot` | `ext/xring-CVE-2026-98260-OS4.0/android/app/src/main` | 省略时按脚本相对路径 `../ext/xring-CVE-2026-98260-OS4.0/android/app/src/main` 推导，找不到则抛异常 |
| `-SkipPush` | 关 | 不推送、不校验设备侧资产 |

退出码：`0` 已就绪或本次成功；`1` 全部轮次失败；`2` 设备在 `BootWaitSec` 内没上线。资产目录缺失是抛异常，不是退出码。

## 3. 它做了什么

1. 等设备上线（`adb -s <serial> get-state` 返回 `device`）。
2. 查当前是否已 root（`su -c id` 里有 `uid=0`）。是就直接退 0。
3. 按大小比对三个资产，不一致就 push：`libexploit.so` 推成 `/data/local/tmp/xr98260`，两个 `.ko` 原名推。随后 `chmod 755`。
4. 每轮起一次 `adb shell "XRING_APP_MODE=1 /data/local/tmp/xr98260 --run >> /data/local/tmp/reroot-attempt<N>.log 2>&1"`，同时每 2 秒轮询 `su -c id`。
5. 命中就打印本轮耗时、累计耗时、`id` 输出与最后一条 `KSU_STATE` 行，退 0。
6. 超时就杀主机侧 adb 客户端，等 2 秒进下一轮。

## 4. 验证

```bash
adb -s 0586D49041A00540 shell su -c id
# uid=0(root) gid=0(root) groups=0(root) context=u:r:ksu:s0

adb -s 0586D49041A00540 shell su -c getenforce
# Enforcing        ← 正常，不是失败

adb -s 0586D49041A00540 shell su -c 'grep kernelsu /proc/modules'
# kernelsu <size> 1 - Live
```

`context=u:r:ksu:s0` 是判据。`Enforcing` 是 KSU late-load 的正常收尾，不要因为看到它就以为没成功。

## 5. 坑

**判据只认 `su`。** 脚本不解析 exploit 日志，因为 98260 是竞态 UAF，日志尾部可能晚于进程退出才刷出。日志里出现 `KSU_STATE READY` 之前的所有 `*_PASS` 都只是中间态。

**资产同步只比大小。** 换了一个同尺寸的新 `libexploit.so` 不会被识别，会继续用设备上的旧件。改过资产就带 `-AssetRoot` 指到新目录，或先 `adb shell rm /data/local/tmp/xr98260`。

**exploit 的 stdout 必须落设备文件。** 无缓冲 `printf` 撞上满管道会阻塞，进而打乱竞态时序。别把它改成管道或 `adb shell` 的前台输出。

**只杀主机侧 adb 客户端。** 超时后脚本 kill 的是本机 `adb.exe`，设备上的 `xr98260` 留着自己收尾。对设备侧进程 `kill -9` 会留下半死状态，下一次触发更容易失败。

**别在同一个 boot 里死磕。** 5 轮全失败就先重启再跑。每阶段成功率约 1/3，"失败后留僵尸进程、同次开机不能重试"这个说法来自 pandora 侧记录，jinghu 上游文档没有，按"失败即重启再试"处理。

**adb 是 `.cmd` 时不要直接调。** `Start-Process` 不能执行 `.cmd`，脚本会从 shim 里提取真实 exe；PATH 里只有 shim 且解析失败时用 `-AdbPath` 指到 `adb.exe`。

**多设备一定要 `-Serial`。** 脚本所有命令都带 `-s`，串错会作用到另一台机器上。

**不要同时装 Magisk。** 两套 su 提供方互相踩，藏也藏不住。

## 6. 失败处理

| 现象 | 处理 |
| --- | --- |
| 退出码 2 | 设备没上线：查线、查驱动、`adb devices` 是否 `unauthorized`（在设备上点允许） |
| 5 轮全失败 | 重启设备再跑；仍失败则查内核串是否 `abogki553682993` |
| `su` 报"获取 Root 失败" | `KSU_LOAD_PASS` 在而 `KSUFD_LOAD_PASS` 缺：LKM 装上了但影子表没建起来，重跑一次 |
| root 拿到但一分钟后丢 | 检查是否有别的管理器接管了 `su`，或设备进了 soft reboot |
| push 失败 | `/data/local/tmp` 空间、SELinux 上下文、USB 线；先 `adb push` 手工试一次 |

软重启（管理器里的"软重启"）做的是框架重启（`stop` → `waitsys` → `start`），内核不重启，LKM 与影子表留在内存里，root 不掉，不需要 reroot。

## 7. 未解决

1. 成功率只有外部记录（约每阶段 1/3），本机没有统计样本。18.7s 是成功轮的数字，失败轮的成本没量化。
2. "失败后留僵尸进程、同次开机不能重试"只在 pandora 侧有记录，jinghu 上未核实。
3. 资产同步只比大小，没有哈希校验。换了一个同尺寸的新 `libexploit.so` 无法察觉。
4. KSU 四选一（KernelSU / SukiSU / KernelSU Next / 7kimisu）的 reroot 差异没有逐一验证，脚本默认只走 `kernelsu-violin.ko`。
