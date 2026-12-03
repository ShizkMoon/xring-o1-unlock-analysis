# MiToken：解锁仪式的黑盒测绘

本章只写能观测到的东西：长度、时间、返回值、日志。验签算法、密钥来源、服务端协议都不在这台机器上，凡猜的一律标【推断】。
锁判定的整体结构见 `docs/04-lock/lock-mechanism.md`。

## 1. 可见面

设备侧环境：`getvar version` 回 `EDK2-XRING 1.0 user`，`max-download-size = 536870912`，`product = jinghu`，`token` 回 48 字节容器的 base64；USB 侧 `18d1:d00d`，interface 0，class `ff/42/03`，bulk `0x81`/`0x01`，包长 64 B。锁状态 `ro.boot.flash.locked=1`、`verifiedbootstate=green`、`oem device-info` 报 `Device unlocked: false`。【实测】`jinghu-uefi-ceremony-fuzz.md:24`

能读到的只有四样：`/proc/fastbootlog`（262,144 B 环形缓冲，留约 9 次开机，每段约 `0x71b5` 字节）、`logfs` 里的 `UEFILOGnTXT`、`oem unlock` 的返回串、以及每条日志的微秒时间戳。`logfs` 只有启动段（0.008 到 3.4 s 加 `Boot_Index = N`），一次 unlock 现场都没有，这是全章唯一的取证通道约束。【实测】`jinghu-mitoken-oracle.md:44`

环形缓冲的坑值得单独记：写指针绕回之后，文件尾部那条是最老的会话而不是最新的。按「最后一次出现」取窗口会读到几轮之前的数据，33 轮里 13 轮被标成 stale，05:48 到 06:01 之间七轮读到的都是同一条 `t0 = 5.048436`。修法是把环里每条会话都解出来存进 `sessions_all`，按载荷特征判归属。【实测】

一次失败会话的原文（`runs/fuzz/A014_20261201-205559/fastbootlog.txt`）：【实测】`jinghu-uefi-ceremony-fuzz.md:74`

```text
[4.664938] RpmbGetHmac(159), CryptoReeRpmbHmac IsTee:FALSE  Done
[4.664951] Verify Token : Not Found
[4.664962] Start unlock flow...
[4.665013] MiToken head not null
[4.665295] MiToken: rsa_pkcs_verify Failed!, ret = 5
[4.665313] MiToken: Verify Failed!, ret = 2
[4.665321] Error Verify Token: Invalid Parameter
[4.665332] Set unlock mode failed
[4.665363] [XR_DFX][REBOOT_REASON][SetRebootReasonValue:320][0x3]
[4.665372] rebooting
```

`ret = 5` 之后紧跟 `ret = 2`，说明函数内部把 RSA 错误码压成 5，再往上冒泡成 2。计时全靠这两行的时间差：`4.665295 - 4.665013 = 282 µs`。

```mermaid
sequenceDiagram
    participant H as 主机
    participant M as MiToken
    H->>M: download 声明长度与载荷分开
    M->>M: MiToken head not null
    alt 长度不等于 256
        M->>M: ret 2 闸门拒绝 11 到 19 µs
    else 长度等于 256
        M->>M: rsa_pkcs_verify 跑一次模幂
        M->>M: ret 5 282 到 315 µs
        M->>M: Verify Failed ret 2
    end
    M-->>H: Set unlock mode failed
    M->>M: SetRebootReasonValue 320 后复位
```

图注：补充上方的失败会话日志与 §3 的长度闸表，两条出口画在同一张图里。

## 2. 容器的真实结构：48 字节，四段

```text
55 01 07 2c | 01 10 <16B> | 03 06 "jinghu" | 02 10 <16B>
```

4 + 18 + 8 + 18 = 48。两个 16 字节字段是全随机字节，中间的 `"jinghu"` 是机型代号，明文摆着。【实测】`jinghu-uefi-ceremony-fuzz.md:46`

三条可下的判断：容器不加密（代号明文），没有校验字段（既无 CRC，也没有保护 TLV 自身的长度字段），48 字节远小于一个 256 字节 RSA 块。所以这 48 字节是待签消息的原料，不是签名本身。

## 3. 长度闸：一分不差的 256

历史 33 轮全走 `fastboot stage <file>`，这条路径的声明长度等于文件大小，尺寸声明这一层碰不到。本轮换裸 USB 投递（`tools/mitoken-oracle/fbusb.py`，pyusb 加 libusb winusb 后端），`download(declared, payload)` 把声明与实际解耦。【实测】`jinghu-uefi-ceremony-fuzz.md:20`

| 载荷 | 字节 | `ret` | head 到 rsa | 判定 |
| --- | --- | --- | --- | --- |
| `S_tok48` | 48 | 2 | 14 µs | 拒 |
| `S_z128` | 128 | 2 | 19 µs | 拒 |
| `S_z255` | 255 | 2 | 15 µs | 拒 |
| `S_z256` | 256 | 5 | 289 µs | 过闸 |
| `S_ff256r` | 256 | 5 | 315 µs | 过闸 |
| `S_f001` | 256 | 5 | 305 µs | 过闸 |
| `S_pkcs256` | 256 | 5 | 313 µs | 过闸 |
| `S_cbrt3` | 256 | 5 | 291 µs | 过闸 |
| `S_z257` | 257 | 2 | 17 µs | 拒 |
| `S_lv256` | 264 | 2 | 17 µs | 拒 |
| `S_tok48z256` | 304 | 2 | 17 µs | 拒 |
| `S_tok48f256` | 304 | 2 | 15 µs | 拒 |
| `S_z384` | 384 | 2 | 18 µs | 拒 |
| `S_pad512` | 512 | 2 | 19 µs | 拒 |

【实测】`jinghu-mitoken-oracle.md:74`

255 与 257 两侧各一发把边界夹死，257 不会被舍到 256，384 也不会被截成 256。合计 8 次落在 256 字节上全部过闸，10 次其他长度全部在 19 µs 内被拒。

fuzz 车道的 36 条长度用例给出同一结论，且推翻了历史记录：384 全零复测 3 次全是 `ret = 2`、14 到 19 µs，512 复测 `ret = 2`、17 µs。历史 `stage` 路径上「384 与 512 都进模幂（289 µs）」在新投递层复现不出来，那两条是 `stage` 只把首块送进缓冲区的行为或旧窗口归属问题，不是解析器的长度规则。`S_pad512`（首 256 字节是 `55 01 07 2c` 加 token 主体，`ret = 2`）与 `S_lv256`（首 256 字节是长度版本头，`ret = 2`）对这个解释同样成立。【实测，勘误第 3 条】`jinghu-uefi-ceremony-fuzz.md:100`

H1（闸门是 `len ≥ 256 && len % 128 == 0`）由此作废：288、320、352、416、448、480、640、896 全部 `ret = 2`。【已否决】

由此得到闸门形状：`len == 256`，返回 `ret = 2` 覆盖长度不足、长度超出、magic 不符、TLV 无效四种原因，返回值不区分。

```mermaid
flowchart TD
    in["投递载荷 48 到 512 字节"] --> hd["MiToken head not null"]
    hd --> len{"长度等于 256"}
    len -->|"否 10 次"| r2a["ret 2 闸门拒绝 11 到 19 µs"]
    len -->|"是 8 次"| mp["模幂 单次模乘约 17 µs"]
    mp --> rs["rsa_pkcs_verify 返回 5"]
    rs --> vf["Verify Failed ret 2"]
    vf --> fail["Set unlock mode failed 与复位"]
    mp -->|"若去填充与摘要通过 未观测"| ok["ret 0 与 Device unlocked true"]
```

图注：补充 §3 的 ret 码表与 14 条用例，把闸门、模幂与两条 ret 出口画成一条判定树；ret 2 同时是两个位置的出口，图中分列。

## 4. 模幂计时：e = 65537

固定开销约 15 µs（`head not null` 到 `rsa_pkcs_verify Failed` 之间的容器检查与日志打印），模幂把它推到 289 到 315 µs，增量 274 到 300 µs。2048 位模幂的耗时正比于模乘次数：

| 指数 | 模乘次数 | 预期 | 对照 285 µs |
| --- | --- | --- | --- |
| 3 | 2 | 约 35 µs | 不符 |
| 65537 | 17 | 约 290 µs | 吻合 |

单次模乘约 17 µs，落在 2 GHz 级 Cortex 跑软件大数 Montgomery 的区间。参考实现 `ginkgo` 里 `e = 0x10001`。【实测】`jinghu-mitoken-oracle.md:120`

直接证据是 `S_cbrt3`：构造 `00 01 || FF×9 || 00 || 32 字节伪摘要 || 零填充`，取 `s = ceil(m^(1/3))`，则 `s³` 的头 44 字节原样保留该前缀（构造后验证过）。若设备用 `e = 3`，去填充会通过、摘要比较会跑、`ret` 与耗时应变。实测 `ret = 5`、291 µs，与 256 个零、256 个 FF 完全一致。【实测】

## 5. Bleichenbacher 这条路为什么整体失效

经典 Bleichenbacher 需要一个「这段明文是否填充合法」的判定比特。这里的结构是：

```text
攻击者给 s（256 字节）→ 设备算 s^e mod N → 结果送进后续校验 → 只回 ret ∈ {2,5}
```

`v = s^e mod N` 对攻击者是伪随机的：256 个零、256 个 FF、`00 01` 前缀加 254 个零、完整 PKCS#1 v1.5 形状（`00 01 || FF×221 || 00 || 32 字节`），四发 `ret` 都是 5，耗时 289 到 313 µs，差异全在噪声里。要让填充严格度变成可测量，得能给验证器一个填充合法的结果，那需要私钥，或 `e` 小到能开方。【已否决，勘误第 3 条】`jinghu-mitoken-oracle.md:145`

能下的结论只有一句：去填充一定失败了，失败在哪个字节不可区分。所以「填充检查宽松」与「填充检查严格」在本设备上都没有证据，也没有反证。

## 6. 头部与 TLV 变体：两条通道上都没有落点

原计划在 `55 01 07 2c` 之后的 `01 10`、设备名字段、`02 10` 尾部做手脚，三组实测全部落空：

- `stage` 通道送的是裸块，设备把它当签名值 `s` 用，TLV 头部不在这个位置被读取。
- 文本参数通道送不到 256 字节，永远进不了闸门。
- `S_tok48`（`getvar token` 的 48 字节原样）14 µs 被拒；`S_tok48z256`、`S_tok48f256`（token 后面拼 256 字节）同样被拒：拼了长度不对，不拼又太短。

【实测】`jinghu-mitoken-oracle.md:98`

判词：头部语义在这套 oracle 上不可观测，因为容器检查只数长度。

## 7. 文本参数通道

`fastboot oem unlock <arg>` 的参数据命令行走，四种长度全测：11 B（无参数）`ret=2`、12 B（`a`）`ret=2`、64 B（53 字符）`ret=2`、65 B（54 字符，越过 53 字节预算）`ret=2`。设备对 65 字节命令照收不误，回 `Set unlock mode failed`，不截断、不拒绝。【实测】`jinghu-mitoken-oracle.md:112`

这条通道的价值边界很清楚：能进到 MiToken 但送不进 256 字节，所以永远停在闸门外。

## 8. 判定树停在哪个节点

七个信号（S1 到 S7）在 33 轮里只有一个行为：

| 判断 | 触发条件 | 结果 |
| --- | --- | --- |
| 走了另一条退出路径 | S6 ≠ 320 | 33 轮全 320，未触发 |
| 容器过了，RSA 跑了 | S4 > 200 µs | 触发 8 次（289 到 315 µs），S7 仍 false |
| 验签通过 | S7 `Device unlocked: true` | 未触发 |

基线五轮（`oem unlock` 无参数）：S1 恒 true、S2 恒 2、S3 恒 1、S4 15 到 18 µs、S5 141 到 155 µs、S6 恒 320、S7 恒 false。S4 的抖动区间比模幂带来的跳变小一个数量级，200 µs 的门限因此安全。【实测】`jinghu-mitoken-oracle.md:40`

往下走需要的三样东西，黑盒都拿不到：私钥或 N 的分解；RPMB 里 `Verify Token : Not Found` 指向的 token 内容（读入口被 `fb lock: true, operation not permitted` 挡住，`oem gettoken`、`oem check-token`、`oem read-persist` 全拒）；验证器本体（`uefi_a.img` 熵 8.0000，反汇编对象不存在）。

## 9. 已跑与未跑的车道

63 条 fastboot 探针（`runs/enum_20261201-044355/`）分类：OKAY 正常返回、GATED 被 `fb lock: true` 拒、UNKNOWN 主机侧没这个动词、LOCAL_USAGE 缺参数、UNLOCK_FLOW 进解锁流程。`oem` 白名单只放 `device-info` 一个只读动词，`oem gettoken`、`oem info`、`oem get-hwid`、`oem read-persist`、`oem selinux`、`oem auth`、`oem antirollback` 等全部 GATED；`oem unlock` 是唯一进流程的动词，回 `Set unlock mode failed` 后设备自行复位。【实测】`jinghu-mitoken-oracle.md:170`

矩阵跑到 len 车道就停了（设备要交给另一组 UEFI 输入面实验），已录 39 轮，len 36 条跑完，设备回到 Android，无挂起进程。剩余车道按优先级：

| 车道 | 假设 | 用例 | 状态 |
| --- | --- | --- | --- |
| `declared` | 收数循环按声明长度阻塞，解析器用声明长度 | 14 条 | 计划，最高优先级 |
| `tlv` | TLV 解析在模幂前，但只在长度闸通过后 | 截断组加 tag/len 扫描组 | 计划 |
| `hdr` | 头部参与判定 | 55 条 | 计划 |
| `len` | 长度接受域 | 36 条 | 已跑完 |

【实测】`jinghu-uefi-ceremony-fuzz.md:140`

`declared` 车道值得单独说明：`F000`（声明 256 实发 512）与 `A026`（512 全零、声明 512）若表现不同，说明设备按声明截断；`F004`（声明 512 实发 256）若让设备停在收数状态，后续 `oem unlock` 的 11 字节命令会被当数据吃掉，表现为设备不回 Android、需强制复位。这是唯一可能打出缓冲区边界的形状。【推断】

每轮判读约定：`ret = 2` 且 S4 < 200 µs 是形状闸拒绝；`ret = 5` 且 S4 > 200 µs 是模幂执行；`ret` 出现 2、5 之外的值或 `SetRebootReasonValue ≠ 320` 记为新分支；设备 30 s 不回 fastboot、180 s 不回 Android 是最高优先级证据；`stale_trace = true` 则结论作废重跑。中止条件：连续 2 轮设备不回来。

一次客户端协议错误的教训：1 字节载荷被补到 64 字节整包发出，多出的 63 个零成了下一条命令的前缀，命令串等不到短包收尾，之后 `getvar`、`reboot` 全部无响应。恢复靠 `python oracle.py recover`（USB detach/reattach），不需要长按电源键。这不是固件缺陷。【实测】`jinghu-uefi-ceremony-fuzz.md:112`

`oem unlock` 之后设备立即复位，`unlock-go`、`unlock_critical`、`unlock_bootloader`、`fus`、`continue` 五条没有窗口可发，记为 NO_DEVICE。要测它们得单独一轮，先发再观察，风险是可能直接改状态，没有做。【未解决】

## 10. 未解决

| 项 | 状态 | 卡点 |
| --- | --- | --- |
| 256 字节块的内部结构（PKCS#1 v1.5 / PSS / 自定义） | 【未解决】 | 填充严格度不可观测，`ret` 只有一个比特 |
| 验签公钥与摘要算法 | 【未解决】 | `uefi_b` 密文，只能靠一次成功解锁的签名反推 |
| 48 字节 TLV 与 256 字节块的关系 | 【未解决】 | `getvar token` 的容器在闸门处被拒，说明它不是直接提交物 |
| `declared` 车道的设备行为 | 【未解决】 | 14 条用例未跑，需设备交回 |
| `unlock-go` 一族 | 【未解决】 | 复位后无窗口，需单独一轮 |
| 一次合法解锁的完整日志 | 【未解决】 | 唯一能反推全部结构的输入，需要同型机 |
| `RpmbGetHmac(159)` 的 159 与 MiToken 的关系 | 【未解决】 | 见 `docs/04-lock/lock-mechanism.md` 第 8 节 |
