# jinghu JTAG/SWD 调试与 BootROM 获取作战文件

> 状态：就绪待硬件执行。本文件整合工厂脚本全部知识与零售机适配。
> 源：`common/_dl/jinghu/x/jinghu_images_OS4.0.5.0.XOXCNXM_17.0/images/platform-tools/openocd_script/`（原样未改的工厂配置）。

## 1. 结论先行

- XRSE 调试目标是 **Cortex-M（LPCore）**，走 ADIv6 DAP：`ap-num 0x40000000`、`ap-num-gateway 0x0002000`、`irlen 4`。JTAG 与 SWD 双通道都有工厂脚本。
- **EC 熔断后 DAP 大概率仍活**：工厂脚本在每条 JTAG 流程开头读 `0x9e302200` 判 EC——这个判断本身就是通过 DAP 读内存完成的。若零售机 DAP 已死，脚本读不到这个值（行为未定义，但不会等于 1 就走静默 exit 路径而非 error）。efuse 报告确认 `SECDEBUG_ENABLE=2`（secdebug disabled）——那指的是 A-core 安全调试，**XRSE M-core DAP 是另一条通道**，小米工程脚本没写它被熔断。
- 脚本拒灌 ELF 是**写策略**（"do not load elf, it is after ec"），读侧没设防。零售机改写为纯 dump 用法即可。
- lpcore 脚本里芯片名是 `xring_o3`——O1 平板的调试脚本与 O3 同源，XRSE 架构跨代一致。
- **缺口**：`load_image xloader_usb.img 0x10000 bin` 要的是裸二进制，包内只有 `sec_xloader_usb.img`（熵 8.00 全加密）。JTAG 灌入恢复需要这个裸文件（来源：泄漏、另一台设备 dump、或 BootROM UART 模式下的内存 dump）。

## 2. 硬件连接

jinghu 是平板，需拆后盖找测试点。XRSE 的 SWD/JTAG 焊盘位置未知——做法：

1. 找主板上的 6~10 点方形/条形测试垫阵（通常在屏蔽罩附近或边缘）。
2. 用万用表通断档排除 GND/VCC（上电对地阻抗 <10Ω 的是 GND，3.3V/1.8V 稳压是 VCC）。
3. SWD 只要 3 线：SWDIO、SWCLK、GND。先按 SWD 试（线少、容错高），SWD 失败再 JTAG（要 TDI/TDO/TMS/TCK/nTRST）。
4. 适配器：J-Link 最稳（工厂用 jlink.cfg）；树莓派 Pico 跑 picoprobe、FT2232H 也行——改 `adapter driver` 行即可。

## 3. 零售机 OpenOCD 配置（dump 专用）

在工厂 `f3_usb_boot_swd.cfg` 基础上改：去掉 EC 检查（改读为 dump）、去掉 load_image、加 dump 段。存为 `jinghu_dump.cfg`：

```tcl
# jinghu XRSE dump config — retail-safe (no writes)
script [find jlink.cfg]            # 或换 cmsis-dap / picoprobe
transport select swd
adapter_khz 400

set _CHIPNAME xring_o3
set _ENDIAN little

swd newdap $_CHIPNAME cpu -irlen 4
dap create $_CHIPNAME.dap -chain-position $_CHIPNAME.cpu -adiv6
set _TARGETNAME $_CHIPNAME.cpu
target create $_TARGETNAME cortex_m -endian $_ENDIAN -dap $_CHIPNAME.dap \
    -ap-num 0x40000000 -ap-num-gateway 0x0002000

init
halt

# --- 先读 EC 寄存器确认 DAP 活没活（只读，不写）---
set ec_reg [read_memory 0x9e302200 32 1]
echo "EC_REG = $ec_reg   (0x1=post-EC, 0=pre-EC, error=DAP dead)"

# --- 核心 dump 清单 ---
# LPCore SRAM 代码空间 [0x10000, 0x84000)
dump_image lpcore_sram_10000.bin 0x10000 0x74000
# 栈顶区 0x95400 附近（现场上下文）
dump_image lpcore_stack_90000.bin 0x90000 0x10000
# XRSE 控制寄存器
dump_image xrse_ctrl_cf22.bin 0xCF22C000 0x1000
# NoC/电源域寄存器
dump_image noc_9e04.bin 0x9E046000 0x1000
dump_image noc_9e20.bin 0x9E200000 0x4000
dump_image pwr_9e1f.bin 0x9E1FF000 0x1000
# BootROM 候选区——XRSE M-core 的 ROM 基址未知，扫这两段：
dump_image rom_lo.bin 0x0 0x10000
dump_image rom_hi.bin 0x84000 0x8000
exit
```

执行：`openocd -f jinghu_dump.cfg`。openocd 报错 ap not found 就试 `-ap-num 0` 常规枚举；DAP 全开时先 `dap apsel 0x40000000` 逐 ap 探。

## 4. 拿到 DAP 后的行动序列

1. **先跑 dump 脚本**（纯读，零风险）。能读出 LPCore SRAM = DAP 活，进入 2；全超时 = XRSE DAP 也被封，只剩 UART 一条路。
2. **对比正常态/故障态内存**：砖机现状下 LPCore 在跑什么（xloader？xrse_fw？）——halt 后看 pc 与 SRAM 内容，与正常机 dump 对照。
3. **找 BootROM 代码**：XRSE M-core 的 ROM 应该在低地址（0x0 附近）或独立 ROM 区，扫 0x0~0x10000 以外的候选：`0x30000000`、`0x40000000`、`0x80000000` 段。M-class 向量表特征：第一个字是初始 SP（指向 SRAM 顶部），第二个字是 reset handler 地址。
4. **恢复路径**（另算）：DAP 活 + 拿到 xloader_usb 裸文件 → 复刻工厂流程灌入 → 进入 FA5F 下载模式 → fdl.py 刷分区复活。没有裸文件时的退路：halt LPCore 后往 SRAM 直接写从正常机 LPCore dump 出的现场（恢复后验证）。

## 5. UART BootROM 旁路

BootROM（A-core 复位 ROM，不是 XRSE）只在 xloader 校验失败时进 UART 115200 下载模式：

- 触发条件：xloader 损坏/缺失（短路 UFS 时钟或数据脚可在不拆 UFS 的情况下制造"读失败"）。
- 代价：进去之后只有协议层交互，没有代码 dump——但协议本身是 fuzz 面（checkm8 式内存泄漏靠下载协议 bug）。
- UART 也是测试垫，3 线（TX/RX/GND），FT232/CH340 皆可。
- 风险：BootROM 下载模式可能同样要 sec_ 容器验签，能灌什么未知。

## 6. 已知寄存器速查（从工厂脚本提取）

| 地址 | 用途 |
|---|---|
| 0x9e302200 | EC 熔断标志（==1 则 after ec，工厂拒灌 elf） |
| 0xCF22C070/074 | XRSE_AO_CTRL_XRSE_CPUHALT0/1，写 1 halt 双核 |
| 0xcf22c064/068 | LPCore 启动地址（0x28000 / 0x40） |
| 0xe000ed94 | LPCore MPU 开关（写 0 关） |
| 0xE000ED28/2C | CFSR/HFSR 故障寄存器 |
| 0xE000ED0C | AIRCR（写 0x05fa0002 清 VECTCLRACTIVE） |
| 0x9E033200 | reset_udp，写 1 |
| 0x9E046xxx | peri 电源域/异步桥控制 |
| 0x9E1FF050/054 | lpis NOC 复位 |
| 0x9E201618 | lpis NOC 中断标志（bit13=异常） |
| 0xCFA00014..30 | lpis NOC 异常日志寄存器 |

LPCore 内存图：代码 `[0x10000,0x84000)`，栈顶 `0x95400`，入口 `pc=0x10400`、`xpsr=0x21000000`。

## 7. 采购清单

| 项 | 预算 | 备注 |
|---|---|---|
| J-Link EDU/OB-ARM | ¥50-600 | 工厂脚本原生；CMSIS-DAP 兼容器也行（改 adapter driver cmsis-dap） |
| 焊线/探针 | ¥20 | 0.3mm 漆包线 + 松香，测试点上锡 |
| CH340 USB-TTL | ¥10 | UART 旁路备用 |
| 拆机工具 | ¥30 | 撬片+螺丝刀，平板后盖胶粘 |

Open objectives: 等 worker（abl 反编译→移植性）+ researcher（泄漏源）回来；用户接回砖机后跑 fastboot flash 试探与 USB 枚举观察。
