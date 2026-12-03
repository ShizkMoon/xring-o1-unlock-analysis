# TEE 域未解决问题

术语：攻坚指下一步值得投入的 TA 或路径；命令面指某个 TA 的 `TA_InvokeCommandEntryPoint` 分派表；harness 指能按真实帧形状批量发请求并回收 TA 日志的工具；判据指一个能证伪假设的观测。

排序原则：先看能不能换到持久状态或代码执行，再看命令面宽度，最后看镜像大小。镜像大不等于面宽，31.5 MB 的 a3ba6512 连 session 都开不了。

本章条目除标注【实测】或【推断】外均为【未解决】。

## 0. 先做哪个 TA

两个轴分开排。解锁终点轴上，只有能改 RPMB 或影响 UEFI 判定的路径算数；通用攻击面轴上，能拿到 TA 代码执行或持久写的算数。

| 轴 | 第 1 | 第 2 | 第 3 |
| --- | --- | --- | --- |
| 解锁终点 | CardApp 0x8001（唯一 RPMB 写入口，已钉死） | MIKEYMINT 0x4004（已实证持久写） | Soter 0x1008（能生成持久密钥） |
| 通用攻击面 | xrsecface（13.6 MB、11 命令、图像解析） | MIKEYMINT（27 命令、keybox/attestation） | GfCa（6.5 MB、指纹、命令号未知） |

如果只能选一个继续打，选 xrsecface。理由三条：镜像最大且解析外部图像；已有两阶段状态机，说明命令之间有 TA 侧状态可以踩；宽高是 32 位乘且没有溢出检查，这是现成的整数溢出候选。CardApp 已经做过全量 65,535 条扫描、0x0300 做到窗口边界、0x8001 做到分配器边界，剩下的只有签名 oracle，对解锁没有新贡献。

第二选 MIKEYMINT。它的 0x4004 在完全合法的 body 形状下就改了持久状态（device ID 被清空），0x90 在空体下回 3,892 字节身份材料，两条都不需要内存破坏。27 个命令里只对 14 个做过畸形体，0x8000 与 0xc000 的 DER 解析器还没进去过。

## 1. 没扫过的命令面

### 1.1 完全空白

| TA | 命令数 | 现状 | 缺的入口条件 |
| --- | ---: | --- | --- |
| widevine | 13（估） | 一个没扫 | `/apex/com.google.android.widevine/bin/hw` 路径，内核 login 也拒 |
| GfCa | 未知 | 命令号都没定 | 指纹 HAL `/vendor/bin/hw/mfp-daemon` 的调用序列 |
| model_protection | 未知 | 无客户端，路径表未解 | 8 个候选路径全拒 |
| xrisp | 1 | 只有 0x2 返回 fail-closed | 无客户端，路径表未解 |
| biometric | 未知 | 可以开，没有客户端 | A 类，任意 `/odm/bin` 名字 |
| a3ba6512 | 未知 | session BUSY | 单会话持有者未知 |

### 1.2 只扫了零参数

| TA | 命令数 | 已试 | 缺口 |
| --- | ---: | --- | --- |
| Misa | 29 | 零参数全部成功 | 两段式 `lenA+lenB`、0xc001..0xc011 V2 族 |
| Miriskm | 18 | 0x9005 一条 | 0x9001..0x9007 密钥轮换族、0xa001..0xa007 远程口令族 |
| Micrtk | 5 | 0x8002、0x8003 | 0x8001 与 0x8004 转发 CardApp 的语义 |
| Mlipay | 6 | f001..f004 版本类 | 0x1000 二次透传的目标 TA |
| MFIDO | 5 | 0x0、0x4 | 0x1 init、0x2 key_prepare、0x3 key_load |
| Secauth | 10 | 1、2、0x200 | 0x300 sign_raw、0x301 sign_digest、0x102/0x103 公钥装载 |
| Misecmedia | 6 | 0x6002 | 0x7001..0x7005 的重试阶梯 |
| aon | 4 | 零参数 | 模型 id 与畸形 `.xnn` |

### 1.3 扫过但没扫完

| TA | 面 | 已覆盖 | 缺口 |
| --- | --- | --- | --- |
| CardApp | 22 个分派 | 全量命令号、长度 0..4104、结构化随机 | 0x0300 的 `data_type` 枚举、0xf600 的验签分支 |
| Soter | 15 | 0x1009 边界、0x100B | 0x1008 生成真实密钥后重跑 0x1009 |
| KEYMINT | 27 | 14 个畸形体 | 0x8000/0xc000 的 DER 解析、0x14 Import、0x64 ImportWrappedKey、0x74 GenerateRkpKey |
| xrsecface | 11 | 只验证了分派 | 两阶段 1 到 2、3 到 4，动态 OnImage，memref 尺寸 |
| Gatekeeper | 4 | 4 个都发过 | enroll 的帧形状差异、verify 的 password 路径 |

## 2. 需要什么 harness

现有工具四个：`tafuzz`（进程内调用）、`taoffset`（CardApp 偏移原语）、`tainvoke`/`tasweep`/`taparam`（内核 login）、`xrsinv`（借用会话）。缺口六个，按重要性排：

| # | 工具 | 解决什么 | 现状为什么不够 |
| ---: | --- | --- | --- |
| 1 | `tastate` | 有状态序列：同一 session 连发多条，或按 1 到 2、3 到 4 的两阶段调用 | 现有 spec 每条 case 独立开 session，状态全丢 |
| 2 | `tamemref` | memref 大小作为独立轴，与 inlen 解耦 | `tafuzz` 由 inlen 推 memref，CardApp 的 0x1008 门与 xrsecface 的 `req[1]+8` 都因此打不进去 |
| 3 | `tavalue` | value 参数与混合 paramTypes（0x03、0x0E、0xED） | Soter、MFIDO 的请求全在共享内存里，现有工具只发 memref |
| 4 | `tarelogin` | 内核 login 后的 invoke 能活过 TA 重启 | A 类 TA 的 invoke 恒 `0xffff3024`，等于没有命令面 |
| 5 | `tarpmb` | 每次 invoke 前后 dump RPMB 并 diff | 现在只能整轮结束后 dump，副作用与命令对不上 |
| 6 | `tafeed` | 用日志行号做覆盖率反馈 | 每个阶段有唯一行号，逐条跑却没有汇总成覆盖率 |

`tamemref` 最急。xrsecface 的 memref 尺寸由请求第 1 个字决定，CardApp 卡 0x1008，Soter 的 0x1009 判据是 memref size 不是 strlen，这三条都要求把 memref 大小当自变量。现有工具把 inlen 当唯一长度轴，等于把这三个 TA 的关键判据全部绕开了。

`tarelogin` 第二急。9 个内核放行的 TA 里，6 个 A 类 TA 在进程内可开，但真实调用者是内核客户端，invoke 形状与进程内不同。Misa 的"零参数成功、内核 TARGET_DEAD"就是这个差异的表现。

## 3. 按 TA 的具体问题

### 3.1 xrsecface

1. 图像宽高的 32 位乘在哪一步、乘积用在分配还是拷贝。需要一次真实 `FaceEnroll` 两阶段调用，带一张 1x1 与一张 65536x65536 的图。
2. `memref size = req[1] + 8` 的 `req[1]` 是图像字节数还是像素数。若 TA 用像素数分配、用字节数拷贝，就是堆溢出。
3. `LoadTa` 的 0x0 加载的是哪个子 TA，是否落在 `/vendor/mitee/ta` 之外的路径。
4. `OnImage` 动态命令的 id 从哪来，是否由帧内字段决定。
5. 两阶段之间 TA 保存了什么状态，第二次调用是否信任第一次的句柄。

### 3.2 MIKEYMINT

1. 0x4004 清空 device ID 后，`0x2c000` 读回 36 字节零。清空发生在哪一层：TA 堆、hrot 持久区、还是 keymint 自己的文件。RPMB 无差异，说明不在 TEE FS。
2. 0x90 的 3,884 字节自定义序列化字段表。里面已有 `android.15`、`xloader`、`firmware`、`cbl2`、`dbl31`、`dspmc`、`qctee`，可能还有设备唯一值。
3. 0x8000 与 0xc000 的 DER 解析器从 CA 路径进不去，生产客户端的 0x1008 形状在这台 TA 上必然失败。谁能进？
4. 0x64 ImportWrappedKey 的封装格式与密钥来源。
5. 0x74 GenerateRkpKey 与 CardApp 的 rkp 是不是同一份数据。

### 3.3 Soter

1. 0x1008 生成真实认证密钥后，0x1009 的回报长度会不会超过 0x100。这是客户端堆溢出可达性的唯一判据。
2. 0x1009 的中止边界在 0x101..0x180，具体是哪个 memref 字段与哪个常量比较。
3. 0x100C 的 alias 0x801 返回成功，说明中止点不与它共享。两条路径的差别在哪一行。
4. 0x100B 的同源 OOB 读只到页故障，能否用同样的声明长度推到映射区。

### 3.4 CardApp

1. `data_type` 的 65,536 个值扫一遍，用 `:977 Unknown data type` 当判据，约 60 秒。
2. 0x0300 读到的字节是否进入 ECDSA 消息。没有公钥，能否从签名可区分性反推。
3. 0xf600 的"验签失败继续"跳过了哪一步，是否有一条不验签的分支。
4. 0x8001 的 4,120 字节上限是 TA 常量还是 memref 上限，能否用两次调用拼出更长对象。
5. 5 个 CA 白名单里 `cardapp_client` 不存在，槽 0 是否可被别的路径复用。

### 3.5 GfCa 与 aon

1. GfCa 的调用序列只能从 `mfp-daemon` 拿。没有序列就没有命令号。
2. GfCa 的 `sxtw` 负长度是客户端传负数还是 TA 把 u32 当 s32。
3. aon 的模型 id 表与 `.xnn` 解析器，需要一份畸形模型文件。
4. aon 的 p2 memref size=0 是设计还是缺陷。

## 4. TEE 基础设施的问题

| 域 | 问题 | 判据 |
| --- | --- | --- |
| 装载 | v1/v2/v3 是否检查版本回滚 | 改版本字节后能否装载旧容器 |
| 装载 | v3 的 HPKE 私钥在哪一层，能否从 hrot 导出 | 需要 TA 内代码执行或 hrot 侧入口 |
| 装载 | 512 B 尾部对 v2/v3 是否参与验签 | 改尾部后看是否只影响 HPKE |
| TEE FS | `rkp` 的 len 4120 与实际 25 字节不符，真实长度记在哪 | 逐块解析块内头 |
| TEE FS | 48448..48459 提交前缀的功能 | 断电实验或对比多次提交 |
| TEE FS | 帧 48511 的写者是谁 | 每次提交后立即 dump，看 MAC 与数据 |
| RPMB | MAC 密钥的派生链 | hrot 日志里 `get_rk` 的输入输出 |
| RPMB | 159 是 region1 块号还是 UEFI 记录号 | 已解锁同型机的 region1 dump，或 `uefi_b.img` 离线解析 |
| core | `num_params >= 5` 的自旋点 | 反汇编 `tee_ioctl_open_session` 的元数据拼装 |
| core | `CLOSE_SESSION` 对真实 sid 返回 EINVAL | 对比上游 `tee_ioctl_close_session` |
| core | TA panic dump 的寄存器与栈是否可被非 root 读到 | 改 SELinux 上下文后重试 |
| SECMEM | sfd 生命周期能否用 `GETSFD` 串起来 | 持 fd 的进程能否读到别人的 sfd |
| RPC | 类型域能否在 `to_msg_param` 之前改 | hook 点前移到 `optee_to_msg_param` 入口 |

## 5. 需要的外部样本

| 样本 | 用途 | 获取方式 |
| --- | --- | --- |
| 已解锁同型机的 region1 dump | 判定 159 是否是 region1 块号 | 一台官方解锁的 jinghu，`dd` RPMB region1 |
| `uefi_b.img` | 离线解 UEFI 的 token 记录号与 HMAC 输入 | 固件包 |
| 指纹 HAL 调用序列 | GfCa 命令号 | `mfp-daemon` 的 strace 或反汇编 |
| camera provider 调用序列 | xrsecface 两阶段形状 | `vendor.xring.camera.provider-service` 反汇编 |
| widevine apex 二进制 | widevine 13 个命令 | `/apex/com.google.android.widevine/bin/hw` |
| keymint HAL 调用序列 | 0x8000/0xc000 的真实帧 | `keymint@3.0-service.mitee` 反汇编 |

## 6. 未解决

1. 优先级排序依赖"哪条路径能到 RPMB"这个判断，而 RPMB MAC 密钥的派生链没有实测，排序可能整体偏移。
2. xrsecface 的面宽是静态推断（13.6 MB、11 命令、两阶段），没有一次真实调用验证，可能像 Misa 一样在入口就返回。
3. MIKEYMINT 0x4004 的持久写对解锁判定有没有影响未知。它清的是 device ID，不是 boot state。
4. 9 个内核放行的 TA 里，6 个 A 类 TA 的真实调用形状完全未知，`tarelogin` 做出来之前无法判断它们是否比 xrsecface 更值。
5. a3ba6512 的 31.5 MB 镜像没有任何信息，单会话 BUSY 跨三个 boot 一致，可能是设计常驻，也可能是上次崩溃残留。
6. 上述 26 条问题里没有一条能在纯离线条件下单独结案，都需要设备或新样本。
