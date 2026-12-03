# 工厂下载协议：FA5F 帧与两阶段流程

协议本体由随固件发布的 `fdt-cli` v6.3.3 定义，`tools/fdl.py` 是第三方重实现。这份规范描述线协议与两阶段流程，末尾给出 `fdl.py` 与工具的 12 处行为差异。全部结论来自工具二进制反编译与 XML 配置，设备侧从未进入过下载模式，见 §11。

术语：**fdt**（工厂下载工具，`fdt-cli` 的简称）；**FA5F 帧**（以 `0xFA5F` 开头的定长头数据帧）；**cycle**（XML 里每包重试次数）；**PSS/HPKE** 的含义见 `docs/02-bootchain/container-format.md`。凡未标级者为【实测】（针对工具二进制），【推断】【未解决】逐处标注。

## 1. 工具形态

| 项 | 值 |
| --- | --- |
| 文件 | `fdt-cli`，21,712,128 B，PyInstaller 打包的 ELF |
| 版本 | v6.3.3 |
| 自有模块 | `fdt_cli`、`fdt_packet`、`device_io`、`fdt_cross_platform`、`ufs_para_img`、`ffu_list`、`conf` |
| USB 标识 | `2717:FF88`，CDC ACM 类，bulk 传输 |
| 串口 | Windows `COMx`，8N1，波特率来自 XML |
| 未随包发布 | `Downloader.exe`（`fdt_cli` 的 Windows 前端）、`merge_cali`（仅 Windows 可用，负责校准数据合并） |

工具里还有一条与下载无关的分支：`bw` 模式硬编码两台 SCP 主机 `10.227.193.246` 与 `10.227.65.91`，用户名 `bwxrdev`，密码 `XRdev260122=`，`paramiko.AutoAddPolicy` 接受任意主机密钥，上传完成后执行 `fastboot flash rdninfo`。这是工厂内网的生产线流程，落到公网等于把凭证放在明文二进制里。

## 2. 两个阶段

`sec_fdt_all.xml` 的根节点下只有两种 tool：

| 阶段 | 节点 | tool | 谁在跑 | 能做什么 |
| --- | --- | --- | --- | --- |
| 一级 | `<bootrom>` | `uart`，`baud="115200"` | BootROM 内的 UART 下载器 | 灌 xloader、xrse、bl2、uefi 等原始镜像 |
| 二级 | `<bootloader>` | `fastboot` | 已进 UEFI 的 bootloader | 按分区名刷写，走标准 fastboot 命令 |

一级阶段有一条硬性质：BootROM 只认 UART。设备侧两次完整开机 USB 零枚举（直到 Android ADB 出现），锁定状态下 `adb reboot edl` 与 `adb reboot download` 都回到 Android。所以 `2717:FF88` 这个 USB 标识对应的是 xloader 或 UEFI 起来之后的工厂 USB 下载器，不是 BootROM。【实测】`docs/02-bootchain/experiments/download-mode-probe.md:1`

二级阶段只是包装：XML 里的 35 条 image 项展开成 `fastboot flash <partition> <file>`，再拼上 `getvar flash-done`、`erase metadata`、`set_active a`、`reboot`。同一份 XML 的 fastboot 段与 `flash_all.sh` 的第 36 到 77 行内容一致（中间夹一条 `erase metadata`），两者是同一套流程的两个入口。

## 3. 帧格式

线上字节序是小端。

| 偏移 | 长度 | 字段 | 值 |
| --- | ---: | --- | --- |
| `0x00` | 2 | head | `0xFA5F`，线上字节 `5F FA` |
| `0x02` | 1 | packet_type | 1 到 7 |
| `0x03` | 1 | 未用 | 0 |
| `0x04` | 2 | data_len | 数据段长度 |
| `0x06` | 2 | reserved | 0 |
| `0x08` | n | data | 见 §4 |
| `0x08+n` | 2 | crc16 | CRC16-XMODEM |
| `0x0A+n` | 2 | tail | `0xF58F`，线上字节 `8F F5` |

CRC 覆盖 `[0x02, 0x08+n)`，即 type 到 data 结束，**不包含 head**。三个实测样本逐字节核对过：

```
CONN_START  5F FA 01 00 04 00 00 00 5A 5A 5A 5A 7C FE 8F F5   crc=0xFE7C  over[2:-4]=0xFE7C
CONN_END    5F FA 04 00 00 00 00 00 A1 06 8F F5               crc=0x06A1  over[2:-4]=0x06A1
DL_AUTH     5F FA 06 00 00 00 00 00 E1 8D 8F F5               crc=0x8DE1  over[2:-4]=0x8DE1
```

算法是 CRC16-XMODEM（多项式 `0x1021`，初值 0，不反射），标准校验串 `crc16("123456789") = 0x31C3`。三个样本确定的是覆盖起点在 `0x02`，终点由 `data_len` 推到 crc 字段前；`0x03` 那个未用字节参与计算。

## 4. 七种包类型

| type | 名称 | data 内容 | 说明 |
| ---: | --- | --- | --- |
| 1 | `CONN_START` | 4 字节 `5A 5A 5A 5A` | 建立会话，定长 4 |
| 2 | `DL_INFO` | image_id u32 + image_len u32 | 告知下一块的归属与总长 |
| 3 | `DL_DATA` | 数据块，最大 16,372 字节 | 主体 |
| 4 | `CONN_END` | 空 | 结束传输，响应里带设备算出的偏移与长度 |
| 5 | `CONN_ABORT` | 空 | 中止 |
| 6 | `DL_AUTH` | 空（0 字节） | 名字叫鉴权，实际不带任何凭证 |
| 7 | `MISC` | cmd u32 | 查询类命令，见表 §8 |

`DL_AUTH` 是这份协议里最容易误判的地方。它一个字节的载荷都没有，设备侧也没有对应的校验分支，真正的信任来自镜像本身（sec_ 容器的 RSA-3072 签名，`docs/02-bootchain/container-format.md` §4）。协议层没有口令、没有挑战应答、没有会话密钥。任何能拉低 UART 并说 FA5F 的东西都能走到"发镜像"这一步，被拒一定发生在签名验证。

16,372 字节这个上限决定吞吐：1 MiB 的 xloader 要 65 个数据包，2.1 MB 的 uefi 要 129 个。

## 5. 响应帧

设备回两种帧，长度固定：

| 类型 | 长度 | 判据 | 含义 |
| --- | ---: | --- | --- |
| ACK | 29 | `[4:6] == 0x0011` | 成功，带 4 个返回字 |
| NAK | 14 | `[4:6] == 0x0002` | 失败，原因码在 `[9]` |

ACK 的 4 个返回字在偏移 9、13、17、21（`range(9, 22, 4)`），即 `0x09`、`0x0D`、`0x11`、`0x15` 各一个 u32。`CONN_END` 之后前两个字才有意义：`ret_val[0]` 是设备要求的下一个偏移，`ret_val[1]` 是长度（`ddr_param` 的两阶段全靠这两字，见 §7）。另两个字在已测路径里恒为 0，语义未定。

工具对响应的 CRC 与 tail **不校验**，只看长度与 `[4:6]`。这是实现上的宽松点，不是协议规定，抓包重放时不要依赖它能识别坏帧。

## 6. 会话时序

一次正常传输：

```mermaid
sequenceDiagram
    participant H as 主机
    participant D as 设备
    H->>D: CONN_START 载荷 5A5A5A5A
    D-->>H: ACK 29 字节 带 4 个返回字
    H->>D: DL_INFO image_id 与 image_len
    D-->>H: ACK
    H->>D: DL_AUTH 空载荷
    D-->>H: ACK
    loop 每 16372 字节
        H->>D: DL_DATA 数据块
        D-->>H: ACK 或 NAK 原因码在偏移 9
    end
    opt cycle 用尽
        H->>D: CONN_ABORT
        D-->>H: ACK
    end
    opt 查询
        H->>D: MISC cmd
        D-->>H: ACK 状态字
    end
    H->>D: CONN_END
    D-->>H: ACK 返回字 0 与 1 为偏移与长度
```

图注：替代原有的会话图，补上七种包类型与 CONN_ABORT、MISC 两条旁路；ACK 的 4 个返回字见 §5。

XML 的 `cycle` 属性是**每包重试次数**，不是整轮重启次数。bootrom 段写 3，fastboot 段写 5。重试耗尽后的行为工具与 `fdl.py` 不同，见 §9 第 9 条。

## 7. ddr_param 的两阶段载荷

`ddr_param` 是唯一需要设备参与决定长度的镜像（`sec_ddr_para.img`，1,837,003 B）。

1. 若 `platform_version == 1`，先发 16 字节 `boot_mark_len`。
2. 头部长度字段在 `seek(boot_mark_len + 12)` 处读。
3. 第一段固定 `16 + 15,488 = 15,504` 字节。
4. 之后由设备驱动：每次 `CONN_END` 的响应给 `(offset, length)`，直到返回 `(0, 0)`。

这条路径解释了两件事：为什么 `sec_ddr_para.img` 在容器之外还有 16 字节前缀（`0x10` 处才是 sec_ 容器），以及为什么它的大小不是 4 KiB 的整数倍。

## 8. 镜像 ID 与 misc 命令

协议层的 ID 空间与 sec_ 容器的镜像 ID 空间**不同**，同名不同号是正常现象。

| XML name | id | 阶段 | 说明 |
| --- | --- | --- | --- |
| `xloader` | `0x3` | bootrom | `sec_xloader_usb.img`，260,992 B |
| `xrse` | `0x4` | bootrom | |
| `bl2` | `0x5` | bootrom | 与 misc 命令值 `0x5` 撞号，两个命名空间 |
| `uefi` | `0x6` | bootrom | XML 注释：`0x6` 也可作 enter test mode |
| `xctrl_cpu` | `0x7` | bootrom | |
| `gpt` | `0x8` | bootrom | `gpt.img`，PTNTABLE 容器 |
| `ddr_param` | `0xA` | bootrom | 两阶段载荷 |
| `xctrl_ddr` | `0xB` | bootrom | |
| `lpctrl` | `0xC` | bootrom | |
| `ff u` | `0xE` | bootrom | FFU 包序号，仅 `ffu_list` 模块使用 |

bootrom 阶段的 `xloader` 用的是 `sec_xloader_usb.img`（260,992 B），不是分区的 `sec_xloader.img`（241,344 B）。两者都是合法 sec_ 容器，容器头字段除长度外几乎一致；USB 版本多出的 19,648 字节未分析。刷机走 fastboot 段，写的是分区版本。

`misc` 命令表（`MISC` 包，cmd u32）：

| cmd | 功能 | 返回 |
| ---: | --- | --- |
| 1 | LP 核错误状态 | 状态字 |
| 2 | XRSE 指针与错误 | 地址 + 错误码 |
| 3 | SoC ID | 16 字节 |
| 4 | 随机数 | 16 字节 |
| 5 | quit storage prepare | XML 里作为 command 使用 |
| 6 | enter test mode | XML 注释记载，工具未用 |
| 8 | UFS 厂商与版本 | 厂商码 + 版本 |
| 9 | UFS 型号 | 字符串 |
| 11 | die id 低 32 位 | u32 |
| 12 | die id 高 32 位 | u32 |
| 13 | DDR 类型与 seal | `raw[0] & 1` 为类型，`(raw[0] >> 1) & 7` 为 seal |

cmd 13 的 seal 三位在不同位置有不同的掩码：工具二进制里是 `& 7`，`tools/fdl.py:517` 是 `& 3`，`tools/fdl_probe.py` 沿用后者。两个取值的实际设备行为都未测，见 §12。

`enter test mode`（cmd 6）是整份配置里唯一指向"绕过正常启动"的字眼，注释写在 bootrom 段，工具没有调用点。设备是否响应、响应后进什么状态，没有任何证据。

## 9. 与 `fdl.py` 实现的偏差

`tools/fdl.py` 是本仓库的 Python 重实现。逐条比对后的 12 处差异，按"会不会导致行为不同"排序：

| # | 位置 | 工具行为 | `fdl.py` 行为 | 后果 |
| ---: | --- | --- | --- | --- |
| 1 | `tools/fdl.py:225` | `DL_INFO` 解 4 个字 | 解 3 个字 `<III` | 少读一个字段，长度字段错位 |
| 2 | `tools/fdl.py:225` | 注释说 `[4:6]` 是载荷长度 | 备注错误（是响应类型） | 阅读者被误导 |
| 3 | `tools/fdl.py:517` | seal `& 7` | `& 3` | DDR seal 三位被截成两位 |
| 4 | `tools/fdl.py:897` | `delay` 按十六进制解析 | 按十进制 | 延迟差 10 倍 |
| 5 | `tools/fdl.py:697` | 未知 bootrom 命令告警后跳过 | 直接报错退出 | 新命令导致整轮失败 |
| 6 | `tools/fdl.py:656` | 只用 XML 的 baud | 还校验 baud 合法性 | 非常规波特率被拒 |
| 7 | `tools/fdl.py:215` | ACK 长度宽松 | 必须恰好 29 | 新固件加字段就断 |
| 8 | 缺失 | `merge_cali`、`ufs_param`、FFU | 无 | 校准数据与 FFU 路径不可用 |
| 9 | `tools/fdl.py:387` | 重试耗尽发 `CONN_ABORT` | 直接抛异常 | 设备停在半开会话 |
| 10 | `tools/fdl.py:938` | fastboot 按 `cycle` 重试 | 只试一次 | 单次失败即整体失败 |
| 11 | `tools/fdl.py:629` | `bw` 模式可用 | 只告警 | 生产线分支不可用 |
| 12 | `tools/fdl.py:57` | 无请求上限 | `DDR_MAX_REQUESTS = 256` | 超过 256 段 DDR 请求被截断 |

第 1 与第 3 条会改变线上字节，其余是容错与覆盖面的差别。要拿 `fdl.py` 当真机工具，第 1、3、4、9 条必须先修。

## 10. 鉴权在哪里

协议层不管是哪一阶段都没有认证，判断必须落在镜像上：

| 层 | 是否校验 | 证据 |
| --- | --- | --- |
| `DL_AUTH` 包 | 空载荷，无校验分支 | 反编译 |
| 容器 magic 与 ID | 设备侧检查（推断） | `docs/02-bootchain/container-format.md` §2 的 `[0x04C] == [0x2C4]` 关系 |
| sec_ 签名 | 必过（推断，验证点未定位） | 19 个容器签名自洽，密钥不在明文 flash |
| crclist | 刷机时比对 | `getvar crc` 返回 `crc: 1` |

`flash_all_lock.sh` 的最后一行是 `oem lock`，脚本里没有 `oem unlock`，也没有 `flashing unlock`。锁定状态下 `oem` 类命令返回 `OKAY` 后立刻 reset，只读名字里只有 `device-info` 与 `lock-state` 两条被允许（矩阵见 `docs/02-bootchain/experiments/download-mode-probe.md` §2）。

## 11. 实测边界

- 没有一次进入过 bootrom 阶段的 UART 下载。理由是连锁的：BootROM 不枚举 USB，锁定时无 EDL，`adb reboot edl` 无效，UART 需要拆机并接 `TXD/RXD/GND` 三个点。
- `2717:FF88` 只在工厂流程文档里出现，本机三次抓包（含 0x64 reason 注入两轮）零命中。
- 二级阶段的 fastboot 部分有真实数据：`getvar all` 130 行后 `FAILED (remote: 'Device is locked')`，`max-download-size: 536870912`。
- XML 与工具的关系是配置驱动，同一二进制换 XML 就能刷另一颗芯片。工具里没有任何设备型号字符串。

## 12. 未解决

1. cmd 13 的 seal 到底是 2 位还是 3 位。两个实现两个答案，需要真机读回。
2. `enter test mode`（cmd 6）的行为。工具没有调用点，XML 只有注释。
3. `sec_xloader_usb.img` 比 `sec_xloader.img` 多出的 19,648 字节是什么。
4. bootrom 阶段 `DL_INFO` 的第 4 个字。工具读 4 个，`fdl.py` 读 3 个，字段名与语义都未定。
5. 设备侧验证 sec_ 签名的那一级（xloader 内、还是 rom_ext 内）无法从协议侧确定。
6. `bw` 分支的 SCP 凭证是否仍然有效。这是个外部事实，不在本机可测范围，但它是包里唯一一组明文凭证。
