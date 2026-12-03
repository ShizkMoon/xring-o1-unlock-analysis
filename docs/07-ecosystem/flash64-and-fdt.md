# Flash64 与 fdt-cli：工厂通道的实证边界

两个对象常被混为一谈：商业盒子 Flash64 Ultra，和小米随零售 ROM 一起发的 `fdt-cli-v6.3.3`。前者没有实现玄戒的下载协议，后者实现了但没有主机侧鉴权。本章把两者的证据分开摆，再给出"这条通道能做什么、不能做什么"的判定。

术语：FDT（Flash Download Tool，小米产线的下载工具家族，版本号 v6.x）；BootROM 下载人格（设备上电后前 0.41 秒里由掩膜 ROM 提供的 USB 接收状态）；sec 镜像（`sec_xloader_usb.img` 一类经过 `0x9ABCDEF0` 容器签名的工厂镜像）；CDC ACM（USB 通信设备类，主机侧表现为串口）。

## 0. 三个结论

1. **Flash64 对 O1 的"支持"是通用 Android 管线加一个 SoC 名字。** 385 MB 完整解包镜像里 `FA5F`、`5A5A5A5A`、`DL_INFO`、`CONN_START`、`xloader` 命中数全为 0，它实现的是 fastboot 客户端，硬件段交给自己的盒子。据此"Flash64 证明玄戒有 bootrom 下载通道"不成立（勘误 `docs/00-campaign/errata.md:31`）。
2. **fdt-cli 的会话层没有主机身份验证。** 7 个包类型里没有 unlock/lock/token/efuse 动词，`DL_AUTH` 载荷恒为 0 字节，本包的 `sec_fdt_all.xml` 连 `<command name="auth"/>` 节点都没有。门槛全在设备侧：镜像要过容器签名与防回滚。
3. **工厂工具不是泄露物。** 它就在官方线刷包的 `images/` 目录里，配 `FDTv6.3.3.exe.bat`、`sec_fdt_all.xml` 与 `gpt/`。想拿"工厂刷机工具"，装一个官方包就有。

## 1. Flash64 Ultra：发行物与解包

| 文件 | 字节 | SHA-256 前 16 |
| --- | --- | --- |
| `F64_Android_V2026.10.08.zip` | 448,962,404 | `a23beee414c2f29f` |
| `F64_V1.10.09.2026_Setup.rar` | 451,189,424 | `5b5ca6471f9f45da` |
| `F64_V1.11.27.2026_Setup_Language Fix.exe` | 453,020,799 | `6471b9233d4c2d59` |
| `Flash64.msi` | 455,200,256 | `bf6c11386e49d674` |
| `Data1.cab` | 448,494,713 | `73d06d4806f61caa` |
| `f64_ultra.exe` | 38,223,872 | `7bcc7af10cc1e5c5` |

安装包是一个 453 MB 的 InstallShield 引导程序：运行时把 `Flash64.msi`、`Setup.INI`、`0x0409.ini` 落到 `%TEMP%\{370F1FA3-2442-4B20-8340-19F0B8169086}\` 再拉 `msiexec`。引导程序本体的 PE 映像只有约 1.06 MB（最后一个节 `.reloc` 结束于 `0x103E00`），其余约 452 MB 是叠加数据，逐 32 MiB 算熵落在 7.99 至 8.00，整段加密，静态取不出东西。拿 MSI 的办法是趁向导运行时把 `%TEMP%` 里那份 copy 出来，不必装完。

`Data1.cab` 711 个文件：主程序、104 个语言包 txt、87 张 ISP 引脚图、64 个 eMMC/UFS 描述符、壁纸与提示音。**没有 `.inf`、`.sys`、`.cat`，一个驱动都没有。** 这条对判断设备侧形态有用：串口驱动只能是 Windows 自带的 `usbser.sys`。

主程序是加壳的 32 位 Delphi 程序，静态字符串不可用，全部字符串证据来自进程内存转储（转储 `0x00a63edc` 处是 SoC 表，`0x009ef300` 处是 XML 词汇表）。

## 2. Flash64 做不到的三件事

### 2.1 不提供进下载模式的触发

程序里 `reboot-edl`、`oem edl`、`download mode` 这类字符串 UTF-16 与 ASCII 都是 0 命中，只有通用 fastboot 命令 `reboot`、`reboot-bootloader`。这与设备侧实测一致：`adb reboot edl` 与 `adb reboot download` 在玄戒 O1 上都不进下载模式，正常开机 USB 也零枚举。下载模式只有设备侧判据能进。

### 2.2 没有实现 fdt 帧协议

385 MB 镜像里没有 `FA5F`、`5A5A5A5A`、`DL_INFO`、`CONN_START`、`baud`、`xloader`；`bootrom` 只有 2 次命中，都在 MTK preloader 语境（`Preloader BootROM Layout Header`）。它自带一套 fastboot 错误消息集，说明 flash 段走的是 fastboot 客户端。

### 2.3 不认识手机 VID/PID

进程内存里 `VID_xxxx&PID_xxxx` 字面量共六对：

| VID:PID | 次数 | 判断 |
| --- | --- | --- |
| `303A:813A` | 230 | Espressif，F64 盒子本体 |
| `303A:1001` | 11 | 同一颗芯片的另一个接口 |
| `072F:2200` | 3 | ACS ACR122U，NFC 读卡器 |
| `1679:2001` | 2 | VID 归 Kingston，型号未核实 |
| `2458:0001` | 1 | 未核实 |
| `04F2:B802` | 2 | Chicony 摄像头 |

`2717`、`FF88`、`05C6`、`0E8D`、`1782` 全部 0 命中。手机侧它枚举注册表 `SYSTEM\CurrentControlSet\Services\usbser\Enum`、`...\qcusbser\Enum`、`...\WINUSB\Enum`，用 `HARDWARE\DeviceMap\SERIALCOMM` 与 `\\.\COM%u` 打开串口，也就是**按 COM 口找设备**，与 CDC ACM 的设备模型自洽。

## 3. 它到底"支持"了什么

SoC 表里一行 `o1_asic -> ShaMe Xring O1`（`ext/flash64-analysis/extracted/01_soc_table.txt`）。导入过滤器是 `ShaMe GPT|*gpt.img`、`ShaMe XML Files|*sec_fdt*.xml`、`*.bat`、`*.sh`。也就是它不内置玄戒镜像清单，让用户把小米包里的 `gpt.img`、`sec_fdt_all.xml`、`flash.bat`/`flash.sh` 当文件导进来。

配套的 UI 文案是通用 UFS 描述符配置；`chipdb.json`（232 KB）全是 SPI NOR 与 eMMC/UFS 存储芯片条目，跟机型无关。厂商 changelog 的时间线可以核对到三行：

| 日期 | 条目 |
| --- | --- |
| 2025-04-30 | `Added Generic Android OEM Unlock`，注"Additional Steps may be required" |
| 2025-06-02 | `Added Support for Xiaomi Xring O1 Devices`；`UFS Provisioning supported via gpt.img`；`Full Firmware Flashing supported via flash.bat / flash.sh`；`... via fdt_sec.xml` |
| 2025-10-22 | O1 的 WriteBooster 自动配置 |

`Generic Android OEM Unlock` 比玄戒支持早一个月，属于通用功能，不能当成"玄戒可解"的证据。

## 4. sec_fdt XML：镜像 ID 与命令词汇

下载内容完全由 XML 决定，工具里没有硬编码镜像列表。`CliDownload.parse_xml()` 读 `<root>`：

| 节点 | 属性 | 处理 |
| --- | --- | --- |
| `root` | `platform_version`(int)、`sub_platform_version` | 存 `dl_props`；`sub_version` 缺省 `F`，`lower()=='bw'` 时进 SCP 修复分支 |
| `bootrom` | `tool`、`baud`、`cycle` | 串口阶段；`tool="uart"` 时读 `baud`，缺则报 `attribute baud not set in xml` |
| `bootloader` | `tool`、`cycle` | fastboot 阶段，`tool` 非 `fastboot` 报 `not supported` |
| `image` | `name`、`id`、`path`、`cycle`、`partition` | `id` 按 16 进制解析（`int(cmd['id'], 16)`）；`path` 相对 XML 目录 |
| `command` | `name`、`value` | `name` 取 `auth`/`misc`/`delay`；fastboot 段直接把 `name` 当子命令 |

本包 `sec_fdt_all.xml` 的 BootROM 阶段（`id` 为 16 进制）：

| id | 名称 | 文件 | cycle |
| --- | --- | --- | --- |
| 0x3 | xloader | `sec_xloader_usb.img` | 3 |
| 0x4 | xrse | `sec_xrse_fw.img` | 3 |
| (misc 0x5) | quit storage prepare | 命令 | - |
| 0xa | ddr_param | `sec_ddr_para.img` | 3 |
| 0x5 | bl2 | `sec_bl2.bin` | 3 |
| 0x6 | uefi | `sec_uefi.img` | 3 |
| 0x7 | xctrl_cpu | `sec_xctrl_cpu.img` | 3 |
| 0xb | xctrl_ddr | `sec_xctrl_ddr.img` | 3 |
| 0xc | lpctrl | `sec_lpctrl.bin` | 3 |
| 0x8 | gpt | `gpt/jinghu/gpt.img` | 3 |

XML 自带注释解释 misc：`misc 0x5: quit storage prepare; 0x6: enter test mode`。`0xe`(14) 是代码里的 FFU 固定 ID（`ffu_img_id = 14`），由 `--load-ufs-para` 触发，不在 BootROM 清单里。`cycle` 的语义是每个包最多发几次，失败即整体抛 `IOError`。

fastboot 段用 `<image partition path cycle/>` 加 `<command name="erase metadata"/>`、`getvar flash-done`、`set_active a`、`reboot`，拼成 `<fastboot> -s <sn> <args>` 交子进程。这一段与 Flash64 的属性表逐项对得上，是 Flash64"能读这份 XML"的全部技术基础。

一处未解决的自洽问题：`0x5` 同时出现在 `misc 0x5` 与 bl2 的 image id 上。两者不在同一个命名空间（命令值与镜像 ID），工具确实按两个表分别处理，但 `com1.0` 那份笔记把两行并排写，容易被读成冲突。

## 5. fdt-cli 协议全文

帧层语义的完整推导在 `docs/02-bootchain/fdt-protocol.md`。本章保留与工具行为绑定的部分：常量、XML 词汇、SCP 分支、攻击面。两边同源于同一个 21,712,128 B 二进制，数值应逐项一致，不一致就是其中一份写错了。

对象：`jinghu_images_OS4.0.5.0.XOXCNCM/images/fdt-cli-v6.3.3`，21,712,128 B，Linux x86_64。`file` 报 stripped ELF，`.text` 仅 27 KB，第 27 个 section 叫 `pydata`，尾部 64 字节是 PyInstaller 的 `MEI` cookie：`pkg_len=0x14A7201`、`toc_off=0x14A6169`、`toc_len=0x1040`、`pyver=0x138`(312)。CArchive 70 条，PYZ 429 个模块，自写业务代码 7 个（`fdt_cli`、`conf`、`fdt_packet`、`device_io`、`fdt_cross_platform`、`ufs_para_img`、`ffu_list`）。

### 5.1 端口与后端

`platform_check_force_load_dev()` 用正则 `/usb/\d+-\d+` 分流：

| 端口形态 | 后端 | 通道 |
| --- | --- | --- |
| `/usb/BUS-PORT` | `UsbIo` | libusb，取配置里第一个 OUT 与第一个 IN 端点，`detach_kernel_driver(0)` |
| `COMx` / `/dev/ttyACM*` | `SerialIo` | pyserial，`baudrate` 来自 XML 或 `-baud`，8N1，无流控 |

USB 会话的设备 ID 写死为 `idVendor=0x2717, idProduct=0xFF88`：Windows 侧 WMI 条件是 `PNPDeviceID like "USB\VID_2717&PID_FF88%" and PNPClass = "Ports"` 且 Caption 带 `(COMn)`，Linux 侧同一个设备能被 `list_ports.comports()` 看见。两条同时成立指向 CDC ACM、数据走 bulk 端点【推断】。与 `usb.ids` 里 `2717:ff88 = Mi/Redmi series (RNDIS + ADB)` 的描述冲突（`docs/07-ecosystem/osint.md` §3.5）。本机从未进入过下载模式，三次抓包零命中该 VID/PID（`docs/02-bootchain/fdt-protocol.md` §11），这条描述符关系因此没有设备侧仲裁，停在【推断】。

`-baud` 做范围检查：`9600 <= baud <= 2400000` 且 `baud % 100 == 0`，报错文案点明上限来自 38.4 MHz 时钟。

四个 mode：`version`（打印 `FDT v6.3.3` 与捆绑 fastboot 版本）、`list`（串口与 fastboot 设备各列一遍）、`download`（建 `runLogs/`、DEBUG 日志、起 watchdog、跑 `CliDownload`）、`exit`。`RetCode`：`OK=0, GENERAL_ERR=1, FILE_ERR=2, SERIAL_ERR=3, TIMEOUT=4, CTRLC=5, FASTBOOT_ERR=6`。

决定时序的常量：`serial_base_timeout=120`、`fastboot_base_timeout=120`、`serial_speed=10240`（B/s，按 115200 8N1 估）、`fastboot_speed=3145728`、`max_block_read=16372`、`serial_read_timeout=5`、`serial_write_timeout=30`。

### 5.2 帧格式

请求帧（`fdt_packet.Packet`，`layout_before_crc` 五段）：

```text
偏移  长度  字段
0x00   2   head = 0xFA5F          小端，线上 5F FA
0x02   2   packet_type           见 5.3
0x04   2   data_len              载荷字节数
0x06   2   reserved              恒 0
0x08   N   data
0x08+N 2   crc16 = CRC16-XMODEM(packet_type..data)，不覆盖 head
0x0A+N 2   tail = 0xF58F          线上 8F F5
```

CRC16/XMODEM 的校验值 `crc16("123456789") = 0x31C3`。可直接拿去比对抓包的合法帧：

```text
CONN_START      5F FA 01 00 04 00 00 00 5A 5A 5A 5A 7C FE 8F F5
DL_INFO 0x3     5F FA 02 00 08 00 00 00 03 00 00 00 C0 AE 03 00 75 65 8F F5
DL_DATA 16B     5F FA 03 00 10 00 00 00 00 01 02 ... 0F 06 8C 8F F5
CONN_END        5F FA 04 00 00 00 00 00 A1 06 8F F5
DL_AUTH         5F FA 06 00 00 00 00 00 E1 8D 8F F5
MISC 0x5        5F FA 07 00 04 00 00 00 05 00 00 00 D2 AF 8F F5
MISC 0x6        5F FA 07 00 04 00 00 00 06 00 00 00 0E 34 8F F5
```

响应侧的解析比请求松得多（`ack_size=29`、`nak_size=14`）：

| 检查项 | ACK | NAK |
| --- | --- | --- |
| 首两字节 | `0xFA5F` | 同 |
| 总长度 | 必须 29 | 必须 14 |
| `data[4:6]` | 必须 `0x0011`(17) | 必须 `0x0002`(2) |
| CRC | 不校验 | 不校验 |

`get_ret_from_ack()` 从偏移 9 起按 4 字节小端取三个 u32（9、13、17），`get_raw_ret_from_ack()` 返回 `data[9:25]`，`get_info_from_nak()` 返回 `data[9]` 一个字节。`RespType.ACK=17`、`RespType.NAK=2` 这两个常量恰好等于 ACK/NAK 的载荷长度，说明它们照着长度抄的【推断】。不管设备填的是 type 还是 len，主机接受条件就是上面四条。

**主机从不校验响应 CRC，也不校验返回字合法性。** 这是第 7 节第 3 条的基础。

### 5.3 包类型

| 值 | 名称 | data_len | 载荷 |
| --- | --- | --- | --- |
| 1 | `CONN_START` | 4 | `5A 5A 5A 5A` |
| 2 | `DL_INFO` | 8 | `image_id`(u32 LE) + `image_len`(u32 LE) |
| 3 | `DL_DATA` | N | 文件片段，最大 16372 |
| 4 | `CONN_END` | 0 | 空 |
| 5 | `CONN_ABORT` | 0 | 空 |
| 6 | `DL_AUTH` | 0 | 空（`generate_packet` 里写死 `b''`） |
| 7 | `MISC` | 4 | `misc_cmd`(u32 LE) |

`DL_INFO` 的 `image_len` 取 `os.path.getsize(path) - offset`，一次 `DL_INFO` 只描述即将发送的那一段，设备按这个长度收 `DL_DATA` 到收满。

### 5.4 MISC 命令全表

| 值 | 语义 | 返回解码 | 本包 XML 可达 |
| --- | --- | --- | --- |
| 1 | lpcore 错误码 | `ack_ret[0]<<32 \| ack_ret[1]` | 否 |
| 2 | xrse point 与错误码 | `ack_ret[0]`、`ack_ret[1]` | 否 |
| 3 | soc id | 16 字节 raw | 否 |
| 4 | 随机数 | 16 字节 raw | 否 |
| 5 | quit storage prepare | 不解码 | 是（bootrom 第 3 步） |
| 6 | enter test mode | 不解码 | 否 |
| 8 | UFS vendor/version | `raw[0:8]`、`raw[8:12]` ASCII | 否（需 ufs_param） |
| 9 | UFS model | 全段 ASCII | 否 |
| 11 | die id 低 32 位 | 4 个 u32 拼 die_id | 否 |
| 12 | die id 高位 | `ack_ret[:2]` | 否 |
| 13 | DDR 类型/封装类型 | `raw[0] & 1`（0=lp5x，1=lp6）、`(raw[0]>>1) & 7`（0=pop，1=bga，2=sbs）；位宽在 `fdt-cli` 与 `fdl.py` 之间不一致（3 位 vs 2 位），真机未读回 | 否 |

7 与 10 是保留位。`misc 5`/`misc 6` 的语义只有 XML 注释作依据，代码侧没有任何特殊处理：不等特定应答、不放宽超时、不发后续命令。`misc 0x6` 之后设备进入什么状态，工具侧看不到。

`misc 3/4/11/12` 是本仓判别"有没有挑战应答"的关键：这些值全部只打印，不参与运算、不回送。真要做挑战应答，随机数必须进签名，这里没有。

### 5.5 特殊流

**ddr_param 两阶段**：`boot_mark_len = 16 if platform_version == 1 else 0`；`platform_version == 3` 时先发 `MISC 13`，按 DDR 类型（0=lp5x，1=lp6）与封装（0=pop，1=bga，2=sbs）从 `ddr_para_partition_name[seal][ddr]` 取文件名，越界打 `ddr info error` 抛 `IOError`；然后 `seek(boot_mark_len + 12)` 读 4 字节小端 `para_header_size`，发第一段，`CONN_END` 的四个返回字里 `ret_val[0]` 是下一段偏移、`ret_val[1]` 是下一段长度，非 `(0,0)` 就继续，直到设备回 `(0,0)`。

**FFU 与 UFS 参数**：`--load-ufs-para` 触发 `ufs_para_img.UfsParaXmlParser`，字段是 UFS 规范的 LUN 描述符（`b_lu_num`、`b_lu_enable`、`b_boot_lun_id`、`b_lu_write_protect`、`b_mem_type`、`b_data_reliability`、`b_logical_block_size`、`b_provisioning_type`、`q_size_kb`、`q_wb_size_kb`、`w_context_capabilities`、`w_lu_max_active_hpb_regions`、`w_hpb_pinned_region_start_idx`、`w_num_hpb_pinned_regions` 等）加 `UfsLunCfgDesc` 全局字段（`b_boot_enable`、`b_descr_access_en`、`b_init_power_mode`、`b_hpb_enable`、`b_rpmb_region_enable`、`b_config_descr_lock`、`q_vendor_config_code`），`gen_payload()` 按小端逐字段拼成镜像下发。`ffu_list.txt` 每行 `vendor model version filename`，按三级键查表。

### 5.6 网络侧：SCP 与 fastboot OEM

`sub_version == 'bw'` 时，fastboot 阶段先做一遍修复检查：`fastboot oem get-rdninfo-status`（含 `legal` 就跳过）、`fastboot oem get-bw-chipid`（正则取 chip id）、paramiko 走 SCP 拉一个 `.dat`、`fastboot flash rdninfo <本地路径>`。

连接参数硬编码，只允许用工作目录下的 `server_config.json` 覆盖服务器地址：

| 项 | 值 |
| --- | --- |
| 主服务器 | `10.227.193.246`（`main_server` 可覆盖） |
| 备服务器 | `10.227.65.91`（`backup_server` 可覆盖） |
| 用户名 | `bwxrdev` |
| 口令 | `XRdev260122=` |
| 远端路径 | `/date/DRAM/<chip_id 前段>/<chip_id 后段>/<chip_id>.dat` |
| 主机密钥策略 | `paramiko.AutoAddPolicy()`，不校验 |
| SCP 参数 | `buff_size=5242880`、`socket_timeout=30` |

另一半是 Windows 专用的 `merge_cali()`：`fastboot getvar partition-size:<part>` 取尺寸，`fastboot oem flashdump 0x0:0x<size> <part>_inside.bin` 取回，再调外部 `Downloader.exe -c 0 -p -r ... -z ...` 合并 `mdnv_cali`/`mdnv_calibak`。`Downloader.exe` 不在包里，Linux 上直接抛 `merge cali not supported on non-Windows platform!`。

## 6. 与 `tools/fdl.py` 的差异

仓库里的独立实现与原件有 5 处实质偏差、2 处多余严格、4 块功能缺失：

| 类别 | 项 |
| --- | --- |
| 偏差 | ACK 返回字少取一个 u32；`misc 13` 的 seal 掩码；`delay` 的进制；重试耗尽不发 `CONN_ABORT`；未知命令名直接报错（原件忽略或按子命令透传） |
| 多余严格 | XML `baud` 范围校验（原件只在上限处报错）；ACK 长度必须精确 29 |
| 缺失 | UFS para/FFU（id 14）、`merge_cali`、`bw` 分支、fastboot 段的全部命令 |

`tools/test_fdl.py` 的 52 条断言覆盖的是帧层，不能替代设备侧验证：本章的帧表来自字节码与常量，**没有任何一帧是在真实设备上抓到的**（入口未开，见第 8 节）。证据级：帧格式【实测】（二进制内常量与样本帧可复算），设备行为【推断】。

## 7. 攻击面

| # | 面 | 前置条件 | 影响 | 难度 |
| --- | --- | --- | --- | --- |
| 1 | SCP 硬编码凭据 + 不校验主机密钥 | 能影响 `10.227.x` 网段或 DNS/路由，或能写 `server_config.json` | 替换 `.dat` 直接进 `fastboot flash rdninfo`，工具不验签 | 低 |
| 2 | XML 零校验 | 能改 XML | 镜像 ID 任意、路径任意本地文件、分区名直接来自 XML，可写任意分区或在 fastboot 子命令里注参数 | 低 |
| 3 | 响应 CRC 不校验 | 能在 UART/USB 中间人 | 伪造 ACK 让主机继续发，或伪造 NAK 制造重试风暴 | 中 |
| 4 | `--wait-for-com` 自动开刷 | 插上 `2717:FF88` 设备 | 无确认提示直接下载 | 低 |
| 5 | DEBUG 日志 | 读 `runLogs/` | 完整命令行、文件路径、die id、soc id 落盘 | 无 |

对防守方的意义：拿到 `10.227.193.246` 与那组凭据，就拿到了这条修复链的分发权。`rdninfo` 写入后是否还有二次校验取决于 fastboot 侧，未验证。

## 8. 对解锁战役的判定

**会话层没有可绕的东西。** 协议里没有主机身份这一层：不联网取 token、不要账号、不读证书、不做签名。所谓"刷机权限验证"指的是设备侧的容器验签与镜像 ID 白名单，拒绝点不在 USB/UART 会话里，而在 BootROM/xloader 的验签里。

**能力边界等于"搬运厂商已签名的镜像"。** 用它刷自制镜像会在设备侧被拒。反过来说，一旦能进下载模式，这条通道就是全量重刷能力（分区读写、内存写、UFS provisioning），这解释了"救砖端口"的存在理由。

**入口仍未证。** 物理按键矩阵是唯一未测的入口；软件侧三段（`ffbm`/`factory`/`edl`/`download`）已实测全断。`0x64` combination key 注入被 xloader 消费后冷复位，不进下载模式（勘误 `docs/00-campaign/errata.md:26`）。

**Flash64 这条路对战役的贡献是负的。** 它既没有 bootrom 帧证据，也没有进入方式，只有"通用管线 + SoC 名字"。它的真实价值在于证明 O1 上市两周内第三方就能整机刷写，说明工厂包结构不神秘；但"商用盒子能做"不等于"有可攻击的协议面"。

## 9. 未解决

1. 下载模式的物理入口：按键组合、插线时序、是否拆机短接，一条都没有实证。这是本章所有"设备行为"结论的前提。
2. `2717:FF88` 与下载模式的对应关系只有 fdt-cli 的代码常量与 WMI 条件作依据，缺一次 `lsusb -v` 描述符抓取。`usb.ids` 把它写成 RNDIS+ADB 复合设备，与 CDC ACM 冲突。
3. F64 盒子的固件没有拿到（发行物里对应目录为空），"协议在盒子里"只是推断。
4. `DL_AUTH` 在真实设备上是否被要求、需要什么载荷，没有实测。工具侧证据只能说明"本包 XML 不触发它"。
5. `misc 0x6` 之后设备进入什么状态、该状态是否放宽镜像 ID 的接受条件，未知。这是唯一一条"工具看得见但说不清"的命令。
6. `0x5` 同时作为 misc 命令值与 bl2 镜像 ID，两套命名空间是否在设备侧真的分开，未验证。
