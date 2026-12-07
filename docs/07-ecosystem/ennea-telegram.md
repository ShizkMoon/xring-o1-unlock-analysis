# Ennea's Chitchat 与 Ennea's Live：673 条频道消息、40,055 条群记录与一个 O1 解锁声称的证据审计

语料：主源是 `evidence/tg-ennea/desktop-export/result.json`（Telegram Desktop 全量导出，2026-12-04 抓取）：687 条记录 = 673 条正文 + 14 条服务消息，id 区间 1 到 853，其中 166 个 id 不存在（已删除或从未存在）。媒体清点来自同一份文件：含图消息 442 条、去重后 435 张；含文件消息 66 条、附件 51 件共 1,292,204,930 字节；`video_files/` 37 个共 242,179,982 字节；贴纸 43 个。合计 1,607,407,912 字节（`evidence/tg-ennea/export-summary.json`）。辅源是 `evidence/tg-ennea/web-preview/`（`t.me/s` 网页预览，506 条、440 张 800px 图），用途只有一个：网页预览保留了每条消息的图片分组，桌面导出把多图消息拆成了连续 id，核"一条消息几张图"要靠预览。

第二份语料已补齐：讨论组 `evidence/tg-ennea/discussion-export/result.json`（17,458,212 字节，40,055 条记录，2026-12-04 18:17 导出完成），导出报告在同目录 `EXPORT-REPORT.md`，全量分析见第 7 节。频道 673 条正文与讨论组 40,055 条记录合起来，是这个账号目前能拿到的全部公开语料。

日期口径：全文用导出里的本地时间（UTC+8）。本频道发帖高峰在 UTC 16:00 之后，按 UTC 记会早一天。#837 的 UTC 时间是 2026-12-01T16:30，本地是 2026-12-02T00:30，两个日期都在流通，第 2 节逐条标了两栏。

术语：PBL（Primary Boot Loader，掩膜 ROM 里跑的第一阶段代码，等同于 BootROM 本体）；TME（Qualcomm 的可信执行环境固件镜像）；GBL（Generic Bootloader Library，AOSP 在高通 ABL 之上加的一层 UEFI 引导阶段）；ABL（Android Bootloader，高通平台承接 fastboot 的 EDK2 应用）；efisp（高通为 GBL 预留的 FAT 分区）；LK（Little Kernel，联发科平台 bootloader）；SRC（Security Response Center，厂商漏洞响应中心）；MP（Mass Production，量产件）；LKM（Loadable Kernel Module，此处指 KernelSU 的内核模块加载模式）；devinfo（fastboot 里存解锁状态的虚拟分区）；ghostlock（只改显示、不改真实锁状态的假解锁手法）；larp（该群黑话，指伪造身份或伪造成果）。

## 0. 实体定性：一条广播频道，一个人，没有第二个发言者

`t.me/EnneaChitChat` 是公开广播频道，不是群。三处一手读数：

| 字段 | 值 | 来源 |
| --- | --- | --- |
| 类型 | `public_channel` | `evidence/tg-ennea/export-summary.json` |
| chat id | 3580723489 | 同上 |
| 订阅者 | 7.14K | `t.me/s` 页计数器，`.osint_scratch/raw_tg/before_10.html.gz`（解压后第 191 行） |
| 频道页计数器 | 照片 440、视频 11、文件 51、链接 56 | 同上 |
| 创建 | 2026-01-21 20:00，原始标题 `Ennea's Channel` | `#1`（`action: create_channel`） |
| 首条消息 | 2026-01-21 20:04:19，名片（`Me: @Littlenine`，全文见 1.1 节） | `#3` |
| 首条技术正文 | 2026-01-21 20:09，`QRD8650 SKU1 EVT2 with my personal build Android 16` | `#10` |
| 末条有内容的正文 | 2026-12-03 12:54 | `#843` |

流传的"2026-03 创建"与记录不符：`#1` 的 `create_channel` 落在 2026-01-21，语料第一条也在同一天。3 月只是他自己生日所在的月份（`#113`）。

673 条正文的 `from` 字段只有一个值，`Ennea's Chitchat`。【实测】网页预览里 `#113`、`#114`、`#115` 三条另带 `Littlenine Ennea` 的署名，那是 Telegram 的 post author signature，不是第二个账号。别人的声音只剩四种残留：被 @ 的账号、被点名讨论的第三方、reactions 计数、以及被转发的帖子。本报告里凡是"他说"之外的引述，都只能是这三种形态之一。

讨论组是 `t.me/EnneaLiving`（现名 `[En🇨🇦/Fr🇨🇦] Ennea's Live`，supergroup id 3758522200，2026-05-14 由普通群迁移而来），`#3` 自我介绍里给出，`#389` 贴群规，`#260`、`#391` 是置顶。它的全量导出在 `evidence/tg-ennea/discussion-export/result.json`：40,055 条记录（39,398 条正文 + 657 条服务），id 1 至 73,009，1,256 个作者，2026-05-14 至 2026-12-04，成员 3,689（导出当时的资料卡读数），5,896 个媒体引用零缺失。先前那次导出在写入时被截断（`json.load` 在第 55,780 行报 `Expecting ',' delimiter`），只拿到 3,000 余条，已废弃重导。

两份语料的连接点是转发：频道 71% 的帖子在群里有回声（480 / 673，拆法见 7.1）。讨论组因此是全文唯一能听到第三方声音的地方，也是第 7 节的全部材料来源。语料完整性到此为止，剩下的缺口只有 45.1% 的 id 空洞。

媒体构成：

| 类 | 数量 | 备注 |
| --- | --- | --- |
| 照片 | 435 张（去重） | 442 条消息带图；0 张带 EXIF，Telegram 导出剥掉了相机型号、时间、GPS |
| 文件 | 51 件 / 1.29 GB | 其中 `ubuntu.qcow2` 一件占 1.17 GB |
| 视频消息 | 13 条 | `video_file` 11 + `animation` 2；频道页计数器只算 11 |
| 投票 | 4 个 | `#242`、`#405`、`#729`、`#807` |
| 服务消息 | 14 条 | 建频道、改头像 ×2、置顶 ×10、付费消息改价 ×1（`#829`，2026-11-28） |

`#829` 那条 `paid_messages_price_change` 值得单独记一笔：2026-11-28，频道改了一次付费消息的价格。【推断】这个动作意味着付费消息已经开着。它是商业化链条里唯一不涉及技术的一条，也是判断这个频道性质的第四条证据（前三条是订阅数、单一发言者、转介制）。

## 1. 人物谱与商业化链条

### 1.1 身份锚点

`#3` 是他自己的名片：

> Me: @Littlenine
> GitHub: github.com/LittlenineEnnea
> X: x.com/LittlenineEnnea
> My personal group here: https://t.me/EnneaLiving
> This is my personal channel, mainly sharing some prototypes and daily life

同条末尾写 `BTW I'm from` 加三面加拿大国旗，回复里也是同一句自述（`from my country Canada`，`#114`）。频道标题原文带加拿大国旗后缀，导出里 `from` 字段与标题逐字一致。

| 平台 | 标识 | 一手依据 |
| --- | --- | --- |
| Telegram 频道 | `@EnneaChitChat` | `#1`、`#3` |
| Telegram 个人号 | `@Littlenine` | `#3` |
| Telegram 讨论组 | `@EnneaLiving` | `#3`、`#389` |
| GitHub 主号 | `LittlenineEnnea`（28 个公开仓库） | `#3`；28 这个计数在本仓只出现在 `docs/07-ecosystem/osint.md:78`，没有留下抓取快照 |
| GitHub 副号 | `Linuxoid-cn`（14 个仓库，2024-11-29 注册） | `.osint_scratch/raw/gh_repos.json:6` 起共 14 条记录；`.osint_scratch/raw/gh_user.json:29`（`public_repos`）、`:33`（`created_at` 2024-11-29）；`.osint_scratch/rd_8e5.md:172` 写"感谢来自 @Littlenine 的核心技术支持" |
| 酷安 | `Littlenine` | `docs/07-ecosystem/ennea-coolapk-post-2026-12-02.jpg` |
| 小米安全中心 | `Littlenine` | `docs/07-ecosystem/ennea-src-submission-2026-12-02.jpg` 右上角登录名 |

酷安 uid 2291337 这条【未解决】，只有编号没有旁证：`api.coolapk.com` 对本机全部返回 403（四种 `X-App-Token` 派生算法都试过），`www.coolapk.com/u/2291337` 返回 JS 空壳，抓不到任何一条历史动态。引用这个号时按未复核处理。

年龄有一条一手记录：`#113`（2026-03-31 01:48 本地 / 2026-03-30 17:48 UTC）写 `Happy birthday to myself lol, just turned 18`。建频道时 17 岁，5 月的大规模产出发生时已满 18。这条只影响时间线的读法，不影响任何技术结论。`#376` 里夹着三句自杀表述（`I wanna kill myself. Maybe ill just go die soon.`），与 12 月的高强度产出并存，属于跟进时需要留意的状态信号。

### 1.2 商业化链条：机器人配额、转介、客服三层

他的解锁生意在 `#485` 里给了完整六步（2026-07-10）：

```text
1. Start @EnneaUnlockBot
2. Download the tools on ur PC and open it
3. Use /lk list to check ur devices LK, and download it with /lk <product> ...
4. Use ur own method to flash the lk inside the devices, like v6 auth (its everywhere and cheap, but i wont provide any service sinces its not an exploit), UFS Programmer or Esclation (E.g. Mi Rec5.0 exploit)
5. Put the devices into Fastboot after flashing my LK and use my exe to get the unlock command, and sent to the bot directly.
   The bot will return a unlock file, where u should import it to the tool downloaded in step 2, and click OEM Unlock button
6. Enjoy Unlock, and dont forget to disable the OTA updater, which the bot has given the commands
```

这是一条"换 LK + 服务端签发解锁文件"的链，客户端拿不到签名能力，解锁文件由他的机器人回。第三层才是人：`#525` 写死了配额惩罚（同一 CPUID 连问三次且不在 `Ennea LK` 名单上，限流 60 分钟并扣两个免费额度），`#527` 直接赶人去付钱（`@Brickkkkkkkkkkk contact and pay him for remote instant unlock`），`#502` 给了两个收款执行方：`@Brickkkkkkkkkkk` 与 `@riyutheflasher`。`#490` 更直接：举报酷安用户能换免费额度。

客服与代理是 `@CRMBuilds`。`#789`（2026-11-18）一句话把 O3 摘出去：

> All enquiries relating to any posts/items etc shown to be dmed to @CRMBuilds except L\*\*\*\*

L\*\*\*\* 是 18 Fold（lhasa，O3）。O3 相关不进商业链，这条与 `#823` 的禁提令是同一套排他逻辑的两个面。

上游被盗卖：`#315`、`#317`（2026-05-28/29）记 8735 方案被中间商挂到 chimera 平台，报价 100 至 300 USDT，他的反应是把文件直接免费放出去（`So I choose to free to chimera also, they can get it directly`）。【频道自称】这是他的单方叙述，chimera 侧没有可核对的商品页留存。

## 2. O1 / O3 时间线

只收有技术内容或改变判定层的条目。判定层指第 3 节的 A/B/C 三层（A = 有实测互证，B = 证据断裂，C = 能力真实但落点在别处）。原文摘句保留他的英文原样。

| id | 本地日期 | UTC 日期 | 主张或动作 | 层 |
| --- | --- | --- | --- | --- |
| `#219` | 2026-04-29 | 04-29 | `Xiaomi 15sPro(dijun) Unlocked Bootloader !!!!!!`，下一行 `Nah, its trolling, this one is a prototype` | A |
| `#267` | 2026-05-18 | 05-17 | `Kirin (60%) + Qualcomm (30%) + MTK (10%,Modem) = Xring O1` | 【推断】 |
| `#299` | 2026-05-26 | 05-26 | `New abl functions added to my QRD8850`：自编 ABL，带 dump 分区、dump 内存、内存表、控 kernel uart | C |
| `#325` | 2026-05-30 | 05-29 | 资产清单：`sm7635 unlock` / 两份 8e5 提权 / `Xiaomi 15sPro prototype` | 【频道自称】 |
| `#348` | 2026-06-06 | 06-06 | `got windows pe boot on xring o1.`（`#349` 31 秒后重发） | 【频道自称】 |
| `#370` | 2026-06-16 | 06-16 | 7 行 `getvar` 全 true，配 `Thx my god friend lol, btw it's very easy to do`；图是三星 SM8350 的 abl 信息页 | B（反向证据） |
| `#376` | 2026-06-18 | 06-18 | 交付 `Ennea-gbl.efi`；`im now developing Mu-Xring now for Xiaomi 15sPro, and this will NEVER BE PUBLIC`；`i have submitted some of my exploit and PoC to sec.xiaomi.com, including esclation on xiaomi17max` | A（前半）/ B（后半） |
| `#387` | 2026-06-19 | 06-19 | `No Xring O1 Unlock or UEFI, ill keep all my xring work inside my disk forever` | B（口径反转） |
| `#388` `#389` | 2026-06-19 | 06-19 | 上条置顶；群规第 7 条把"讨论 O1"本身列为违规 | B |
| `#590` | 2026-08-11 | 08-11 | `Waiting for Lhasa now ... if they still design that stuff like O1` | C |
| `#640` | 2026-09-10 | 09-10 | `EnneaO3V1.apk` 与说明：`6.18.21-android17 (xring o1+o3)`，CVE-2026-49881 + CVE-2026-64560，覆盖 violin / jinghu / yingtian / lhasa | C |
| `#646` | 2026-09-11 | 09-11 | 贴第三方 18 Fold 解锁照 `feed/73695124`，配文 `Proof for this Chinese monkey to unlock its 18 fold` | 第三方证据 |
| `#675` | 2026-09-20 | 09-20 | `EnneaO3V2.apk`：加上 4.0.11 与全部 `lhasa yingtian jinghu violin` 版本，条件 `IF THE EXPLOIT STILL EXIST` | C |
| `#688` | 2026-09-25 | 09-24 | `18fold (lhasa) unlock bootloader`，`world lowest security chip` | C |
| `#732` `#739` | 2026-10-15 / 10-17 | 10-15 / 10-17 | O3 上跑 Windows（`Ported by Ennea and Sunflower`）；18 Fold 跑 Win11 `gatekept` | C |
| `#819` | 2026-11-26 | 11-26 | `can unlock Xring O1 Bootloader`，前置条件是人肉白名单（见下） | B |
| `#823` `#824` | 2026-11-26 | 11-26 | 提及 Xring O3 与 Xiaomi L\*\*\*\* 即永久封禁；自认 `World Only Unlocked Ceramic L**** Proto Holder` | B |
| `#826` | 2026-11-27 | 11-27 | `MP can also be unlocked lol, only Xring O1`，配两台无型号无序列号的开机图 | B |
| `#831` | 2026-11-28 | 11-28 | O1 团队把 UFS M-PHY 初始化函数写错，量产之后才发现 | B |
| `#834` | 2026-12-01 | 12-01 | `Stealing critical GBL exploit and disclose before it got patched`，指认窃取者 | C |
| `#837` | 2026-12-02 | 12-01 | `Totally Exploited Xring O1`，`disclose after 90 days of confidential-period`，`they cant fix or even mitigate it` | B |
| `#839` | 2026-12-02 | 12-02 | 顺带评高通 8950/8975 换 upstream mainline 后安全性不如 sm8450 | C |

表里三处标注按来源收紧：`#267` 的 60/30/10 是他自己的估计，不是公开资料，三个分项里只有 MTK modem 一项有 `#219` 图 4 的 `MOLY.NR16.R2.MD800` 基带串旁证，Kirin 与 Qualcomm 两项没有任何旁证；`#325` 是资产自述；`#348` 在导出里只有 `text` 字段、没有配图。后两条只有他的单方措辞。层一栏写 A/B/C 的是判定层，写【推断】【频道自称】的是该条够不上任何一层、只能按来源标注的条目。

`#688` 这句在讨论组里是 `#57432`（09-25，图 `photo_1899`）：设置页"设备解锁状态 → 当前设备已解锁"，打 `LittlenineEnnea` 红水印。三天后群友 Putr4 在 `#58235` 只回了 `ghostlock.` 一个词，他在 `#58249` 回 `Nah`。ghostlock 指只改显示、不改真实锁状态的假解锁，设置页那三行字正是这个手法的产出形态；要驳它只需一条 `fastboot getvar unlocked` 输出，至今没有。

`#819` 的白名单原文值得整段抄，它不是技术条件：

> Fans of Leslie Cheung, Alan Tam and George Lam, can speak fluent Cantonese or residence in Canada or EU, and is good with at least TWO of Ennea's friends
> can unlock Xring O1 Bootloader

张国荣、谭咏麟、林子祥的歌迷，粤语流利或在加拿大/欧盟居住，且与他至少两位朋友相熟。这三条把"技术已具备"与"对谁发放"彻底分开：解锁动作由他执行，发放标准是社交关系。同一条在讨论组里的编号是 `#71636`（见 7.4）。

`#837` 的日期有两个版本在流通，需要盯住。它本地是 2026-12-02T00:30，UTC 是 2026-12-01T16:30，引用时写 12-01 用的是 UTC。同一天夜里他紧跟着 `#838` 把这条置顶。90 天保密期从 2026-12-02 起算，到期日是 2027-03-02。仓内引用这个日期时注意年份，写成 2026-03 会落到已经过去的月份。

## 3. 三层证据判定

这一节是全文的核心。结论先说：O1 工程机在手的证据链闭合，量产机解锁与"BootROM 彻底攻破"没有任何一层闭合。三层分开摆，每层给出支撑与断裂点。

先定义三层，后文按名引用：

| 层 | 定义 | 判定手段 |
| --- | --- | --- |
| A | 有设备侧一手数据，且能与本仓独立采集的样本逐字段互证 | 结构同构、数值逐字符一致 |
| B | 只有他本人的措辞与宣发件，图证可以被同一人的其他能力伪造，或图与主张不符，且外部市场检验为零 | 找断点，一处成立就整条不成立 |
| C | 能力真实、有二进制或命令证据，但证据全部落在高通/联发科生态 | 看件落在哪颗 SoC 上 |

### 3.1 A 层：O1 工程机确实在手

证据全部在 `#219` 的四张图里。

图 1 是 15S Pro 的 fastboot 屏（黑底黄字，小米维修兔），两行：`Device reboot reason: bootloader 1` 与 `MW 0`。这不是锁态字段，小米 fastboot 屏本身不显示锁态。

图 2 是 macOS 终端，逐条 `fastboot getvar`，信息量最大：

```text
littlenine@Littlenines-MacBook-Air ~ fastboot getvar token
token: VQEHKwEQxT33pIwc_NV7JqE_VpZerAMFZGlqdW4CEMSLsUvE_Rwir8EjGjYJ24o
littlenine@Littlenines-MacBook-Air ~ fastboot getvar version
version: EDK2-XRING 1.0 user
littlenine@Littlenines-MacBook-Air ~ fastboot getvar variant
variant: XR_UFS
littlenine@Littlenines-MacBook-Air ~ fastboot getvar kernel
kernel: uefi
…
littlenine@Littlenines-MacBook-Air ~ fastboot getvar unlocked
unlocked: yes
```

图 3 是机身背面，字迹不可读。图 4 是工厂测试 App 的「版本信息测试」页，机房侧的关键行：

```text
Kernel Version: 6.6.30-android15-8-g8eff17a54aa9-abogki407711482-4k
CPU ID: 0xc48bb14bc4fd1c22afc1231a3609db8a
Hardware Version: P2.0
```

token 解出来是本报告最硬的一处。 那个 63 字符的 urlsafe base64 补上 padding 解出 47 字节：

```text
5501072b 0110 c53df7a48c1cfcd57b26a13f56965eac 0305 64696a756e 0210 c48bb14bc4fd1c22afc1231a3609db8a
```

按 TLV（Tag-Length-Value，逐字段自描述的二进制编码）拆：magic `0x5501`、type `0x07`、长度字段 `0x2b`（=43，等于 47 减 4 字节头）、`tag 0x01 len 16` 会话随机数、`tag 0x03 len 5` 机型串 **`dijun`**、`tag 0x02 len 16` 设备 ID `c48bb14bc4fd1c22afc1231a3609db8a`。

把它和本仓 `docs/02-bootchain/uefi-mechanism.md:193-205` 记的 jinghu 串口 token 并排放：

| 字段 | jinghu（本仓，串口 dump） | dijun（`#219`，fastboot） |
| --- | --- | --- |
| 头 4 字节 | `55 01 07 2c` | `55 01 07 2b` |
| 长度字段 | `0x2c` = 44 = 48 − 4 | `0x2b` = 43 = 47 − 4 |
| tag `0x01` | 16 字节随机数，逐会话不同 | 16 字节随机数 |
| tag `0x03` | 字符串 `jinghu`（6 字符） | 字符串 `dijun`（5 字符） |
| tag `0x02` | 16 字节设备 ID `1d62d2cc51561b6601b10e694515a452` | 16 字节设备 ID `c48bb14bc4fd1c22afc1231a3609db8a` |

本仓那侧的偏移记法有一处对不上：`docs/02-bootchain/uefi-mechanism.md:198` 把首个 tag 记在 `0x05`，按 48 字节总量与 `0x2c`=44 推，`tag 0x01` 应从 `0x04` 起，差一字节，存疑待核。

两条样本出自互不相通的采集路径：本仓是 UEFI 串口日志里 `Token:` 那一行，他这边是 Android 起来之后的 `fastboot getvar`。字段顺序、tag 编号、长度口径、机型串插入点全部一致，长度字段的差正好等于机型名长度的差。【实测】两边的相似度到了"同一份 TLV 定义的两个实例"这个程度，已经超出"看起来像"的范围。它同时反向加固了本仓那条结论：`0x5501/0x07` 结构不是 jinghu 独有的产物，是全系玄戒 bootloader 的通用 token 外壳。

第二处独立验证在设备 ID 上。 图 4 工厂页的 `CPU ID` 行是 `0xc48bb14bc4fd1c22afc1231a3609db8a`，左端 `c48b` 四位被机身边框压住，可辨部分 `b14bc4fd1c22afc1231a3609db8a` 是 28 位十六进制，与 token 里 `tag 0x02` 的后 28 位对上：32 位里对上 28 位，前两字节无法核对。【实测】这一条排除"从别处抄一个 token 字符串贴到终端里"的可能：抄来的字符串不会和另一台设备工厂页上的 CPU ID 同值。

第三处是旁证链。 图 4 的 `Hardware Version: P2.0`（红框标出）与 `#219` 同一条消息里的 `this one is a prototype` 自洽；基带 `MOLY.NR16.R2.MD800...` 是联发科 modem，与 `#267` 的 `MTK (10%,Modem)` 判断方向一致；内核 `6.6.30-android15` 与本仓 jinghu 的 `6.18.21-android17` 差两个大版本，正是一台更早的工程件的形状。投票 `#729` 的选项把它写得更明白：`XiaoMi 15S Pro Proto (Unlocked bl,unfused etc)`。unfused 指熔断位未烧，这类机器的锁态本来就可能开放。【推断】

A 层的边界要说清。`unlocked: yes` 是这台机器自家 bootloader 的回答，`version: EDK2-XRING 1.0 user` 这种字段也可以自定。他自己就在编 ABL（`#299`），伪造 getvar 应答对他不构成门槛。A 层能支持的最强结论是：他确实持有一台可引导、token 结构真实的 O1 工程机（dijun，P2.0；unfused 一项只出现在他 `#729` 投票的选项文字里，没有第二来源），并在他自己的措辞里跑起过 Windows PE（`#348`，【频道自称】，该条在导出里只有文字、没有配图）。这个结论到不了量产机，也到不了"攻破"。

### 3.2 B 层：量产机解锁与 BootROM 攻破，四处断裂，市场检验为零

四处断点独立成立，任一处都足以让整条声称失去支撑。

断点一，`#370` 的图不是 O1。 文案给了 7 行 getvar（`Verity mode: true` 到 `WaterMask unlock: Y`），末尾一句 `Thx my god friend lol, btw it's very easy to do`。图里手机屏是三星格式的 bootloader 信息页，白字段名黑底等宽，可读行：

```text
PROJECT NAME - 2S675W
…
CSC VERSION - WU_2S675W_18.1030.2106.112
SECURE BOOT - SB=Y / SBNA=Y
FEATURE ID - 101-AB-SM8350_ES2
…
OEM LOCK - unlocked
DEVICE STATE - unlocked
WATERMARK UNLOCK - Y
```

`SM8350_ES2` 是 2021 年的骁龙 888；`PROJECT NAME`、`KBL VERSION`、`CSC VERSION`、`SSN`、`ISN`、`IMEI1/2` 全是三星 abl 的字段名，不是小米的；`CSC … WU_…` 的 W 后缀是加拿大版三星的惯例。【实测】这是一台三星，`OEM LOCK - unlocked` 是开发者选项里那个开关加 `fastboot oem unlock` 的日常结果，不涉及任何漏洞。在一组以 O1 为主题的叙述里，"最直接的解锁证据"拍的是一台骁龙 888 三星。它同时解释了那句 `btw it's very easy to do`。【已否决】这张图不能作为 O1 解锁证据，且是反向证据。

断点二，`#826` 的两台机器没有身份。 两张图：正面两台亮屏手机各带一个"打开状态的小锁"图标，背面一台银蓝亮面、一台黑色斜纹。图内文字只有 `MI` 与 `Powered by android`，机型、序列号、SoC 一个都没有。背面外观是横向大矩阵影像模组的常规直板旗舰，与平板 7 Ultra（jinghu）不同形，也不像 `#219` 图 3 那台工程机。

更要紧的是那个锁标的来源：开机 logo 上的小锁由 bootloader 绘制。同一个人在图 `#299` 里展示了自己编译的 ABL（终端里打出 `=== Ennea ABL Fastboot Commands ===`），在图 `#98` 里展示了改 bootloader 的单指令补丁（`NOP ; Keypatch modified this from: BL sub_21B5C`）。【实测】由此推论，他能画出来的锁标不能当锁态的独立证据。【推断】

断点三，`#837` 只有一张工单页。 图是网页截图的裁切件，小米安全中心的漏洞详情页，左侧压着他自己的红色衬线水印 `Ennea`。图内文字：

```text
漏洞标题：   Xring O1 BootRom漏洞
漏洞归属：   移动终端安全漏洞
漏洞类型：   其他
危害等级：   严重
处理进度：   审核中
```

它能证明的只有一件事：有一个登录名 `Littlenine` 的账号，在小米 SRC 提交过一条标题含 `Xring O1 BootRom` 的工单，截图时状态是审核中。【实测】它不能证明漏洞存在、不能证明是 BootROM 级、不能证明可利用、不能证明厂商认可。四处缺失同时出现：没有漏洞编号、没有提交时间、没有处理人、没有 CVE。`漏洞类型：其他` 说明提交时没有可用分类或没选分类。"严重"在审核中状态下是自评还是初判，从图上看不出来。

这张图和仓里的 `docs/07-ecosystem/ennea-src-submission-2026-12-02.jpg` 是同一张截图的两次导出：宽高比 1.948 与 1.950，字段位置逐像素一致，水印同为红色衬线 `Ennea`。【实测】同一份素材既进了频道又进了酷安长图，是宣发件。

断点四，52 张图里没有一张能指向 ROM。 逐张看过的 50 张频道配图加仓内 2 张 SRC 截图，没有串口日志、没有 ROM dump、没有 bootrom 阶段的阶段串输出、没有 efuse 读取、没有 9008 之前的任何画面。`BootROM` 这个词在全套图里只出现在他自己填的工单标题里，以及酷安正文的同一句话里。【实测】这个词全部来自他的措辞，没有一处来自图像内容。

补一条语料层面的校正：全语料提到 `sec.xiaomi.com` 或 `submit` 的只有 `#376`（2026-06-18），提到 `disclose` 的只有 `#640`、`#834`、`#837`。没有任何一条消息说他在 2026-12-02 向小米 SRC 提交了 O1 BootROM 漏洞。语料里唯一一次 SRC 提交自述在 6 月，内容是 `esclation on xiaomi17max`。12-02 的说法只能来自那张截图本身。小米 SRC 侧也没有旁证：公开流程是确认后 180 天出 SA、外部发现未确认的出 SN，`trust.mi.com/misrc/response` 上查不到任何玄戒或 XRING 条目；该站首页与 `/honor` 都是 JS 单页，服务端不下发榜单数据，检索日 2026-12-04。

时间线上还有一处口径跨度：2026-06-19 写 `No Xring O1 Unlock or UEFI`（`#387`），2026-11-27 写 `MP can also be unlocked`（`#826`），2026-12-02 写 `Totally Exploited`（`#837`）。五个月里从"永不做"到"彻底攻破"，中间没有任何图像证据填补，唯一的中间态是 `#819` 的人肉白名单。

市场检验这一栏不在图里，它是一组计数。 白名单发布后 8 天，群内 613 条消息里 0 条"我符合条件"、0 条"怎么申请"、0 条"我拿到了"（见 7.4）；讨论组 40,055 条里的 23 个第三方解锁成功案例全在小米 14、K80 Ultra、K70 Ultra、17 Pro 等 MTK 与高通机型上，玄戒 0 台（见 7.6）；他自己在 2026-10-05 把动机写成 `my intention is to larp, showing off to make myself the only UNLOCKable person`（讨论组 `#60324`）。三条并列，结论写到这里为止：这些主张没有任何独立证据支持，间接证据全部指向反方向。它不构成直接证伪（缺一次设备侧的解锁前后分区比对），但证据权重已接近负值。

### 3.3 C 层：能力真实，落点全在高通

这一层不需要怀疑。他有真东西，只是这些东西全部长在骁龙和联发科身上。

| 能力 | 实物 | 证据 |
| --- | --- | --- |
| 自编 ABL 并加命令 | QRD8850 上的自编译 ABL，新增 `oem devinfo <field> <value>`、`oem dumpmem`、内存表、kernel uart 控制 | `#299`，终端与十六进制编辑器截图 |
| 单指令补丁显示原始 BL | `NOP ; Keypatch modified this from: BL sub_21B5C` | `#98` |
| Sahara 多级加载（Sahara 是高通 EDL 下载模式的第一阶段握手协议） | `qsahara_device_programmer.xml` 先加载可信环境再送 `prog_firehose_*.elf` | `#146`/`#147`，对 `strongtz/edl-ng` 与 `bkerler/edl` 的 PR |
| MBN 签名链解析（MBN 是高通签名的引导镜像容器格式） | `qc_inspect.py` v0 至 v2，含 CA 链、pkhash、熔断位、SoC 类型 | `#223`、`#580`、`#745`、`#771` |
| EDL 工具链（EDL 即 Emergency Download，高通芯片的强制下载模式） | 三星 Odin 跨平台版（`EnneaOdin`）、Heimdall 迁移 | `#180` |
| BootROM dump 采集 | EUD SWD 从内存取 PBL/TME | `#273` 起，21 件文件 |
| 内核提权三套 | `preload*.so`（43499）、KGSL 三件、`EnneaO3V1/V2.apk` | 见第 4 节 |

解锁武器链的具体形状如下（这是 C 层的核心，也是与 O1 关系最容易被误读的地方）：

1. **`Ennea-gbl.efi`（16,384 字节，PE32+ EFI AArch64，subsystem 10）** 不是探针。`.data` 第一个 16 字节是协议 GUID `8e5eff91-21b6-47d3-af2b-c15a01e020ec`（`VBRwDeviceState`）。反汇编主流程：`LocateProtocol` 拿接口，用 0xD10 字节栈缓冲做一次读（op=0），把 `buf+0x0D` 与 `buf+0x0E` 两个字节写成 `01 01`（`sturh w2,[sp,#0x15]`，`w2=0x0101`），回写（op=1），再读一次回验，然后打 `Unlock Success, will reboot to bootloader in %us`、倒计时 5 秒、带 `bootloader` 参数重启。UNICODE 串只有三条：`Ennea GBL`、`Unlock Success, will reboot to bootloader in %us`、`bootloader`；构建路径是 `/home/littlenine/poc/edk2/Build/VbStateProbeAppPkg/DEBUG_GCC/AARCH64/VbStateProbeAppPkg/VbStateProbeApp.dll`。包名叫 Probe，行为是解锁。【实测】

2. **`downgrade-abl.7z`（11.2 MB，73 个条目）** 是两段式配方加两块 EFI 拼图。第一段 `1_通用.bat` 全文四行：

```bat
adb reboot bootloader
TIMEOUT /T 1
fastboot.exe oem set-gpu-preemption 0 androidboot.selinux=permissive
fastboot continue
TIMEOUT /T 3
```

第二段 `2_<机型>.bat` 把 ABL 同时写进两个槽：

```bat
adb push k80.elf /data/local/tmp/
adb shell service call  miui.mqsas.IMQSNative 21 i32 1 s16 "dd" i32 1 s16 'if=/data/local/tmp/k80.elf of=/dev/block/by-name/abl_a' s16 '/data/mqsas/log.txt' i32 60
adb shell service call  miui.mqsas.IMQSNative 21 i32 1 s16 "dd" i32 1 s16 'if=/data/local/tmp/k80.elf of=/dev/block/by-name/abl_b' s16 '/data/mqsas/log.txt' i32 60
adb reboot bootloader
```

随包 27 份 ABL（203,820 至 335,672 字节），其中 26 份签名元数据一致：`Hash Table Version 7`、`Software ID 0x1c`、`Anti-Rollback 0x1`、`OEM ID 0x72`、`Bound to Serial Numbers False`、`OEM Signature ECDSA/SHA384/secp384r1`。第 27 份 `note15r.elf` 是唯一异构件：头版本 6、无 QTI 元数据、串号标签写作 `Use Serial Number In Signing = False`、用旧版签名容器。这 26 份里串号不参与签名意味着同型号任意机器可以互刷，这是整套降级方案成立的前提。【实测】

3. **`#76` 里的同一原语，换了个说法**：`fastboot oem set-gpu-preemption-value 0 androidboot.selinux=permissive` 加 `dd if=/data/mqsas/gbl_efi_unlock.efi of=/dev/block/by-name/efisp`。注意参数名差异：`#76` 用 `set-gpu-preemption-value`，`1_通用.bat` 用 `set-gpu-preemption`。两个写法都出自他，前者 3 月，后者 4 月随包发布。【实测】哪个是真实参数名，本仓没有设备侧验证。

关键推断：这条武器链在 O1 上没有落点。 三个理由，各自独立成立：

- `VBRwDeviceState` 与 `VbRwStateApp` 是骁龙 ABL/GBL 生态的部件，`efisp` 是 GBL 的 FAT 分区（AOSP 文档 `source.android.com/docs/core/architecture/bootloader/generic-bootloader/gbl-dev` 要求 `android_esp_a/b` 两块 8 MB 以上 FAT，GBL 放 `/EFI/BOOT/BOOTAA64.EFI`，约 2 MB 未压缩，走 `GBL_EFI_AVB_PROTOCOL` 校验，AVB 即 Android Verified Boot，锁态与系统完整性校验链）。玄戒是自研 SoC，启动链、分区布局、下载模式都不同源。
- O1 没有 `efisp` / `android_esp` 分区。`docs/00-campaign/errata.md:29` 已经把"esp 分区无校验可塞任意内容"这条 lore 判给 O3（lhasa），并写明 jinghu 无此分区。
- 他交付的 27 份 ABL 覆盖 SM8450/8475/8550/8650/8635/8750/8735、一个 `0x9006` 异构件，另有两组没有平台标注、只能按头部值归组的件（`0xa005` 两件、`0xa018` 两件，【推断】），没有一份是玄戒的。第 4 节的 51 件文件里也没有一件玄戒引导链文件。

所以：他成名的解锁路径（改 ABL 或 GBL 到未签名 UEFI 应用写锁状态、再重启进 bootloader）在 O1 上不存在可执行的落脚点。这句话是本报告对"他能不能解 O1"的全部判定的支点。它同时也解释了 `#819` 为什么用社交条件而不是技术条件筛人：技术不在客户端，动作在他手上。

## 4. 51 件投放文件

按用途分组，不按投放时间。全部文件在 `evidence/tg-ennea/desktop-export/files/`。

| 组 | 件数 | 内容 | 与玄戒的关系 |
| --- | --- | --- | --- |
| 玄戒直接相关 | 2 | `EnneaO3V1.apk`（23.3 MB）、`EnneaO3V2.apk`（23.6 MB） | 唯一直接针对 O1/O3 的可执行件 |
| 高通解锁与引导改写 | 8 | `8735_unlock-ennea.exe`（13.1 MB）、`8735_ennea-v4.exe`（13.5 MB）、`Ennea-gbl.efi`（16 KB）、`downgrade-abl.7z`（11.2 MB）、`8550-Ennea.img`、`8550-Ennea-k70.img`、`8635-Ennea.img`、`8735-Ennea.img` | 无 |
| PBL / TME dump | 21 | 240 KB 定长窗口，覆盖 SM8850/8845/8975/8750/8650/8635/7635/6850/4450/8350/850 与 SM8250 | 无 |
| 签名分析工具 | 3 | `qc_inspect.py` 三版（188,870 / 222,600 / 250,089 字节） | 无（工具可读玄戒件，但语料里没有一个玄戒签名件给它读） |
| 内核提权 | 8 | `preload.so`（4.7 MB）、`preload-8e5-Ennea.so`、`preload-8sgen4.so`、`t5m-preload.so`、`k80-exp`、`mi14-exp`、`8635_7675-exp`、`su`（6.7 KB） | 无 |
| 索尼侧参照 | 5 | `xperable`、`newflasher`、`LinuxLoader-p114.pe`、`xfl-o77.mbn`、`bindershell` | 无 |
| 杂项 | 4 | `ubuntu.qcow2`（1.17 GB）、`unlock-wifi-qti.zip`（700 B）、`WifiCountryCode.java`、`samsung.jks` | 无 |

两个 APK 是唯一直接针对玄戒的东西，而它们是纯提权件。 包名 `o3.ennea.pocv1`，目标内核 `6.18.21-android17`，覆盖 violin/jinghu/yingtian/lhasa。`#640` 的说明给了两条 CVE 的分工：CVE-2026-49881 负责切到 `system_server` 上下文（uid 1000，credit 给 LSPosed/LSPromise），CVE-2026-64560 负责 cred 注入拿到 root 与 permissive（修复提交 `torvalds/linux@920f893f735e92ba3a1cd9256899a186b161928d`）。V2 加了 4.0.11 全版本与 shizuku 路线，内嵌 KernelSU v3.3.0 管理器。

二进制层面把"与解锁无关"钉死：`classes.dex` 的 72,625 行字符串导出加五个 native 库的全部可读串，`fastboot`、`bootloader`、`abl`、`xbl`、`lk_a`、`vbmeta`、`avb`、`oem unlock` 全部 0 命中；`unlock` 的 18 次命中全部是 androidx/kotlin 的 `UnlockMethod`、`MutexImpl$UnlockOp`、`isUserUnlocked`。29 个自有类的类名与成员名同样零命中。【实测】

两个 CVE 的归属决定这两个 APK 的定性：CVE-2026-49881 在 Android framework，CVE-2026-64560 在 Linux 内核，两级都不碰 SoC。这解释了它们为何能同时覆盖 violin / jinghu / yingtian / lhasa 四款机型：只认 OS 版本与内核分支。定性写成"通用 Android LPE 适配到玄戒设备"，据此推不出"玄戒有漏洞"。群内实测也支持这个读法：V1 发出后 22 天，讨论组 `#55243`（09-18，7S Pro OS4 beta 上一直失败）与 `#59620`（10-03，`doesnt work for me, it seems to be patched since 4.0.13.0`）两条失败报告，0 条成功报告。

`libennea64560.so` 的手法与本仓关心的内核态有交集，值得单记：它的文件类型是 PIE 可执行文件，JNI 库只是前一个人的读法。走 pipe 页回收加 cross-cache 让一个受控页落到已知内核虚址，再从 `/proc` 侧算出 `memstart` 与 `kimage_voffset`，直接物理读写改 `cred` 与 `selinux_state`。ftrace 与 kprobe 只用于 KASLR 与布局辅助。【实测】

PBL/TME 21 件里有 18 份互不相同，且 `sm8650.bootrom.es2.bin` 不能当"工程片对量产片"的对照。 两份 `sm8650.bootrom` 都是 245,760 字节、熵 3.34、字符串表偏移逐一相同（`TPBL Exit` 在 92,819 与 92,877，`PBL Timestamps` 在 103,347），逐字节只差 67 个字节，聚成 11 段；其中 42 个字节是 `0xFF`/`0x00` 空白填充（0x186d0 的 16 个 `0xFF`、0x1b890 的 26 个 `0x00`），量产版这两处是真实代码与一张 `0x01d8xxxx` 递增偏移表。0.027% 的差异不可能是两颗不同 ROM 的距离。【实测】判定：同一份文件的残缺拷贝或人工改本，来源存疑【推断】。语料里因此没有可用于对照工程片与量产芯片的有效对子。

## 5. 高通生态情报

### 5.1 mqsas 原语：两步，命令级

这是全语料最可复现的一条小米侧利用链，也是 `downgrade-abl.7z` 的技术骨架。

第一步，`fastboot oem set-gpu-preemption` 的参数没有过滤，可以把 `androidboot.selinux=permissive` 塞进内核 cmdline。第二步，`miui.mqsas.IMQSNative` 的第 21 号事务在系统权限下执行任意 `dd`，落点由调用者指定。两步合起来在锁着的手上拿到"写任意分区"这一能力。`#77` 给了同原语的变体，把日志隧道改到 `/dev/kmsg`：

```text
adb shell "service call miui.mqsas.IMQSNative 21 i32 1 s16 dd i32 1 s16 'if=/data/local/tmp/misc.img of=/dev/block/by-name/misc' s16 /dev/kmsg i32 60"
adb logcat -b kernel | findstr dd
```

`#79` 记了小米对 mqsas 打热修，并留了一句判断：`But if the permissive still exists, then its still unfixed`。这条原语对应的漏洞是 CVE-2026-24087（cmdline 注入），`#242` 的投票选项里出现过 `Cmdline Injection (planned CVE-2026-24087)`。

### 5.2 CVE-2026-24088：三方口径互不相容

机制本身没有争议。高通 ABL 加载 GBL 时只检查 `efisp` 分区里有没有 UEFI 应用，不验真伪，于是可以塞进未签名 EFI，进而在 RPMB 里改写锁状态。公告条目写的是 `Missing Authentication for Critical Function in Boot`，CWE-306，CVSS 8.2（`CVSS:3.1/AV:L/AC:L/PR:H/UI:N/S:C/C:H/I:H/A:H`），`Date Reported 01/18/2026`，修复在 2026 年 3 月初。PoC 仓库 `kasnria001/qualcomm_gbl_exploit_poc` 2026-03-04 建立。

归属是另一回事，四份公开材料互不相容：

| 口径 | 原话或出处 |
| --- | --- |
| 频道内 | `#591`（2026-08-14）：`CVE-2026-24088 is the GBL exploit which is discovered by sunf and the loser dogd thief stole it`，同条让他自己去看公告致谢栏 |
| 高通公告 | 致谢表里 `CVE-2026-24088` 一行写 `Kancy Joe`；`24087/24089` 归小米 ShadowBlade Security Lab 的 Chen Runlin、Xu Liangjun、Wu Haitao |
| PoC 作者 | kasnria001 自述 1 月 15 至 17 日解包 ABL 时发现，2 月底在自己的 KT 群里提到，Ennea 主动接触并约定互不公开，随后转发他的消息并反指他抄袭，于是 3 月公开 |
| 高通对外 | Android Authority（2026-03-14）：`We commend the researchers from the Xiaomi ShadowBlade Security Lab ... fixes were made available to our customers in early March 2026` |

`#834`（2026-12-01）把这条争议推到人身攻击（`Stealing critical GBL exploit and disclose before it got patched or assigned CVE numbers`）。本仓不做裁决，只记录两件事：一是致谢人通常等于报告者，不等于首个发现者，这正好是争议焦点；二是"谁先发现"对 O1 研究没有价值，有价值的是机制描述。

还有一处自证式的反讽：`#81`（2026-03-10）那组 8 张 QQ 聊天截图里，Kancy Joe 本人在群里读他的 ABL 代码，说"看起来从 efisp 加载了一个 uefiapp"，同群有人把解锁归因于"工程 abl 泄露"。也就是说，`#591` 指认被窃取的那条漏洞，其致谢人当时正在读他自己写的代码。同一组图里还有 `从8450开始都能解锁` 这类判断。

### 5.3 同行网络

频道里出现过的、有具体技术关联的第三方：

| 对象 | 关联 | 消息 |
| --- | --- | --- |
| `sunf` | `#591` 认定的 24088 发现者 | `#372`、`#438`、`#591` |
| `R0rt1z2` | `lkpatcher` 作者，MTK LK 逆向；他一边转发工具一边骂 `kasnria001/pwnage24mtk` 是 `total thief` | `#438`、`#439`、`#442` |
| `strongtz` | `edl-ng` 作者，Kaanapali qsahara 支持提在他那边 | `#102`、`#146` |
| `bkerler` | `edl` 维护者，PR #776 已合并 | `#147`、`#151` |
| `zhuowei` | `cheese` 作者，CVE-2025-21479 参考实现；他拿这个质问小米为什么不修 | `#302` |
| `Zenofex` | `SoC-BootROMs` 仓库所有者，PR #48 待处理 | `#796` |
| `BigFootACA` / `kancy` | Droid-VM 作者，sm8750/sm8850 上跑虚拟机 | `#126` |
| `Sunflower` | 与他共同移植 O3 上的 Windows | `#372`、`#732` |
| `hicode002` | 先公开 `gbl_efi_unlock.efi`；他的评价是该文件 `will crash ur device randomly` | `#76` |
| `@haoyue0723` | CVE-2026-49881 的 credit 对象 | `#640` |

`hicode002` 那条值得记住：`downgrade-abl.7z` 里那个更完整的 `efisp.img`（40,960 字节，3 个节，`VbRwStateApp`，带 `WRITE_CONFIG success.` 日志）就是另一套实现，与 `Ennea-gbl.efi` 用同一个协议、同一个 op 选择器（0 读 1 写）。两个作者在同一攻击面上各写了一份实现。【实测】两份实现是否各自独立写出，语料里没有可判定的材料。【未解决】

## 6. O3 的第三方独立佐证

这一节单独摆，因为它是全批材料里唯一一个"玄戒设备在野外真的被解开过"的证据，而且不是他做的。

`#641`（2026-09-11）贴酷安 `feed/73689126`，作者 `匿名用户已经存在`，正文 `#玄戒 O3#  已解锁 小米 18 fold 稍后公开 #小米18Fold#`。帖内实拍是折叠机屏幕上的 KernelSU 管理器首页：

```text
工作中 [越狱模式] 版本: 32626-4  LKM ✓
管理器版本 v3.3.0 (32601-2)
内核版本 6.18.21-android17-5-g1d099fcb35e0-abogki538445360-4k
```

LKM 模式显示"工作中"，意味着已刷入修改过的 boot 镜像并成功引导，这要求 bootloader 处于解锁态。评论区里 `The_Herta`、`BL是解不开的` 在质疑，楼主回 `搞出来了 跪下给我道歉😁小鬼` 并贴回同一张图。

`#646`（同一天，图文件名带时间戳 `11-09-2026_14-37-16`）贴 `feed/73695124`，发帖账号是另一个酷安账号 `小丑猫`（帖头机型标签 `iPhone 17 Pro Max`，正文 `在路上了🇨🇳 自主 我们不求做加拿大人公开 不舔任何人 走自己发展的道路😁`，带 `#玄戒 O3#` 与 `#小米 18 Fold` 标签），配图是一台折叠机展开态开机，屏幕上是 AOSP/HyperOS 的解锁警告原文：

```text
The bootloader is unlocked and software integrity cannot be
guaranteed. Your device may be vulnerable to security risks.
```

这一页由系统级代码在非锁定状态下起的 AVB 校验链上绘制，是本批图里唯一一张第三方（无 Ennea 水印）拍摄的玄戒设备解锁照。【实测】两个帖子、两个账号、两张不同画面（`#641` 是 KernelSU 管理器页，`#646` 是开机警告页），互证的是同一台折叠机；账号不同反而让这条第三方佐证更硬。

三件事由此确定：

1. 18 Fold（lhasa，O3）在 2026-09-11 之前已被第三方解开，两条独立证据互证（开机警告页看状态，KernelSU LKM 看系统内 root）。
2. 做这件事的不是 Ennea。他自己的文案是 `This retard fking Chinese monkey is using my exploit to show off`，`#654` 记该账号被封。骂人这句反而承认了动作出自别人。
3. O3 与 O1 共用一条内核线：图里的 `6.18.21-android17-5-g…` 与本仓 jinghu 的 `6.18.21-android17` 同分支。`#640`/`#675` 把 lhasa 与 jinghu 并进同一条提权链，也是同一件事的另一个说法。

他给出的识别特征有取证价值：`my escalation will cause this issue for manager and ksu driver incapable if u installed ur own manager app`，因为他的 cred 注入路径与 KernelSU 驱动冲突。图里那个 `管理器版本 (32601) 与 KernelSU 驱动版本 (32626) 不匹配` 的满屏告警，正好是这个特征的现场。

## 7. 讨论组：40,055 条消息与零个玄戒解锁案例

第 0 节登记的那个缺口现在补上了。讨论组全量导出在 `evidence/tg-ennea/discussion-export/result.json`，导出报告在同目录 `EXPORT-REPORT.md`，频道 673 条正文与讨论组 40,055 条记录两份语料至此齐全。本节只写讨论组带来的新事实，频道侧结论不复述。编号先说清：讨论组的消息 id 自成一套（1 至 73,009），与频道 id 不通用，本节不带前缀的 `#N` 一律指讨论组，引频道条目时会写"频道 `#N`"。

### 7.1 规模与边界

| 项 | 值 |
| --- | --- |
| 类型 / id | `public_supergroup` / 3758522200 |
| 标题 | `[En🇨🇦/Fr🇫🇷] Ennea's Live` |
| 成员 | 3,689（导出当时的资料卡读数；JSON 不含成员字段） |
| 建立 | 2026-05-14 由普通群迁移，`migrate_from_group` 1 条 |
| 记录 | 40,055 = 39,398 正文 + 657 服务，服务里 `invite_members` 643 条 |
| id | 1 至 73,009，空洞 32,954（45.1%） |
| 时间 | 2026-05-14T21:13:54 至 2026-12-04T18:14:08 |
| 作者 | 1,256（含服务消息发言人）；39,398 条正文里 998 个名字，前 10 名占 57.2%，336 人只发过 1 条 |
| 互动 | 回复 17,569、编辑 6,095、表情回应 4,291、投票 4 |
| 媒体 | 引用 5,896，落盘 5,896，缺 0，合计 2,428,286,147 字节 |

来源统一为 `export-summary.json` 与 `EXPORT-REPORT.md`，逐项核过。【实测】

与频道的镜像关系算得清：频道 673 条正文里有 480 条进过群（`forwarded_from` 476 条、`saved_from` 467 条、交集 463 条）；群内 `forwarded_from` 总计 796 条，其余 320 条来自别处。频道 71% 的帖子在群里有回声，读群等于同时读到频道的一部分。【实测】

45.1% 的空洞要压在所有计数上面读。32,954 个 id 从未出现，1,686 条回复指向这些空 id，其中 81 条落进 11 月至 12 月的 id 段（≥66000），原文不可恢复。删帖在这个群是常态操作，本节全部计数是删后残留，只能当下限。【实测】任何"从来没人提过 X"式的反向结论都要按这个折扣读。

每月消息量：5 月 5,966、6 月 7,584、7 月 10,175、8 月 6,065、9 月 4,958、10 月 2,454、11 月 2,478、12 月（4 天）375。7 月是产品化高峰（EnneaUnlockBot 上线），10 月的断崖与频道侧发帖减少同步。

### 7.2 玄戒只占千分之一点五

| 指标 | 值 |
| --- | --- |
| 玄戒家族提及 | 60 条（0.15%），含 19 条规则机器人播报、15 条频道镜像、10 条 Ennea 本人 |
| 第三方提及 | 16 条，全部为提问、玩笑或转发，技术陈述 0 条 |
| Ennea 本人发言 | 5,863 条（14.9%），超过 120 字符的长文 18 条，平均每 326 条才有一段完整论述 |
| 群内投放的不同文件 | 124 个，命名含 xring / o1 / jinghu / lhasa 的 0 个 |

他在这 5,863 条里对玄戒底层给过的技术词只有三个：`edk2`（`#255`，回答 `what bootloader does xring use`）、`not preloader` 与 `only brom`（`#70806`、`#70807`，讲的是高通的 PBL 文件，不是玄戒）。第三方的两句 `Its too similar to mtk`（`#264`）与 `90% similar`（`#272`）出自别人，不是他的表述。O1 的 token 从哪来、校验在哪、他动了哪个分区，5,863 条里一句没有。【实测】

第三方提问与讨论集中在 5 至 6 月：`#117` 的照片配 `#118` 的 `My xring o1 prototype crashed`；`#155` 是群里第一条 O1 技术提问；`#9276`（06-07，Adam J.）是 40,055 条里唯一一次第三方直接索要 O1 解锁（`xring bl unlock wen`），没有回应。9 月 11 日他贴出 `EnneaO3V1.apk` 与四机型列表（`#52411`），换来的唯一一条技术点评是 `#52422`（`Hmm interesting I thought CVE-2026-49881 would only work for aosp roms with stock telecom stack. I never thought that ximi would mainline it`），内容是猜 framework 漏洞为何在 HyperOS 上成立，与玄戒无关。【实测】5 至 6 月之外，玄戒在他自己的群里就退成了一个禁忌词加一个广告位。

### 7.3 禁令：五个半月，六条，执行一次

| id | 日期 | 作者 | 原文 |
| --- | --- | --- | --- |
| `#10702` | 06-11 | XM | `Rules: NEVER ASK FOR: CPID / Xring related / Auth files / Firehose,sigs / FRP bypass / ID bypass.` |
| `#13009` | 06-19 | Littlenine Ennea | `dont send anything related to xring here` |
| `#13506` | 06-21 | Littlenine Ennea | `I'll just gatekeep xring` |
| `#45801` | 08-24 | Littlenine Ennea | `any discussion towards XRING here will lead to immediate ban` |
| `#71722` | 11-27 | 频道镜像 | `mentioning the chip (Xring O3) and the product Xiaomi L**** is ILLEGAL in any Ennea affiliated Groups/Channels will lead to immediate perm BAN` |
| `#71720` | 11-27 | Rose（管理机器人） | `Banned Илья. Reason: chingchong violating RULES for asking this ILLEGAL product which drove ME Crazy` |

六条跨五个半月，从"别问 XRING"升级到"提 O3 与 L\*\*\*\* 永久封禁"，并有一次实际执行。被删的原帖 `#71718` 只剩机器人这一行播报。【实测】

`#71722` 的后半段把动机写出来了，值得抄全：

> Cause im an severe OCD patient, believing in Im the World Only Unlocked Ceramic L**** Proto Holder (aka WorldOnlyUnlocked L***ProtoHolderEnnea), and not ALLOWING anyone to do research on this cause i believe IM the World ONLY

同一句里宣布自己是"世界唯一持有者"，并禁止群内所有人研究这颗芯片。禁令比"O1 可解锁"的宣称早五个半月（第一条 06-11，白名单 11-26），由本人反复重申。

### 7.4 四条宣称与 8 天零申请

| 时间 | 宣称 | 群内回应（按 `reply_to_message_id` 逐条数） |
| --- | --- | --- |
| 11-26 17:22 | `#71636` 白名单：粤语流利或在加拿大/欧盟居住，且与他至少两位朋友相熟 | 4 条：`#71637`、`#71648` 两条玩笑，`#71645` 贴纸、`#71649` 动图 |
| 11-27 20:25 | `#71823` `MP can also be unlocked lol, only Xring O1` | 1 条：`#71868` `Bob` |
| 11-28 22:11 | `#71978` O1 团队的 UFS M-PHY 初始化函数写错 | 1 条：`#71979` `I love you` |
| 12-02 00:30 | `#72633` `Totally Exploited Xring O1` | 5 条，全是贴纸（`#72634`、`#72635`、`#72640`、`#72641`、`#72642`） |

11 条回复里没有一条技术追问。这就是 3,689 人的群对"O1 已攻破"的全部反应。【实测】

再往下读一层：白名单发布后 8 天、613 条消息，0 条"我符合条件"、0 条"怎么申请"、0 条"我拿到了"。11-25 至 12-04 的 635 条消息里，与 O1 有关的群友原创内容只有 3 条：`wen banana unlock`（`#71685`）、`xring o4-1`（`#71727`），以及一条与 O1 无关的 K90 Max 找 LK。【实测】

对照组很硬。7 月 10 日 EnneaUnlockBot 上线当天，群里出现 77 条 `/lk` 命令、来自 20 个不同用户（`#20939` 至 `#21800` 段），次日开始出现成功报告。有真通道时，这个群的响应单位是小时。【实测】

零点应的成因在用户结构，不在态度：这个群的活跃者持有 Redmi、Poco、K 系列与 Turbo 系列（MTK 与高通），与 O1 机型不重叠。18 Fold 与 Pad 系列在群里只出现在"想买"的语境（`#52451` `I suddenly want to buy Xiaomi 18 Fold.`、`#56121` `I shall sell my s26u for a Xiaomi 18 fold`、`#58129` `Is there anyone who can unlock the Xiaomi 18 Fold? The price is negotiable.`）。【推断】

### 7.5 群里说、频道不说的六条碎片

| id | 日期 | 原文 | 用处 |
| --- | --- | --- | --- |
| `#2063` | 05-17 | `To send msg to modify the Devinfo structure inside rpmb` | 解锁点落在 RPMB 里的 devinfo 结构，与 `docs/04-lock/lock-mechanism.md:113-128` 的 RPMB key 模型同向 |
| `#8872` `#8873` | 06-05 | `fastboot oem devinfo is_unlocked 1` / `fastboot oem devinfo is_unlock_critical 1` | 全语料唯一给出的具体解锁命令，语境是工程 ABL |
| `#20139` | 07-10 | `then use my exe to get token and throw to my bot` | 三段式：刷他的 LK → 跑他的 exe 取 token → token 换 `.unlock` 文件 |
| `#70879` `#70883` | 11-21 | `they will re write 0 to devinfo everytime` / `better to get the token from me` | 假锁状态的维持机制：系统每次启动把 devinfo 写回 0，所以必须反复走 token 流程 |
| `#51203` | 09-07 | `Just put hex to a bin stage it and oem edl wtf` | 高通侧：`fastboot stage` 一个 bin 再 `oem edl` 进 9008 |
| `#60324` | 10-05 | `my intention is to larp, showing off to make myself the only UNLOCKable person` | 自述动机 |

前五条按【频道自称】记：全部是他的单方措辞，`#8872` 那条命令没有第二个人复现过，也没有任何一台 O1 的 `getvar` 输出能对上。它们与 `docs/04-lock/lock-mechanism.md:113-128` 的方向一致，同向不等于互证。

`#60324` 要单独看。上下文是他在解释自己为什么卖整机：`i sell it cause i exploited it`（`#59772`）、`because this phone is unlocked by Ennea, so it should be expensive than others`（`#59712`）。把"让别人看起来只有我能解"写成意图，与 `#71722` 的"世界唯一持有者"是同一套自我定位。

larp 是这群里的黑话，指伪造身份或伪造成果。这句话削弱他对 O1 全部能力声称的证据权重：一个把"看起来只有我能解"说成目的的人，其"我解开了"的措辞要先打折扣再读。它不构成对任何单条声称的直接证伪，伪装的意图与某一次具体动作的真假是两件事。本报告的做法不变：逐条找设备侧材料。

另外两次问答把两个身份交了出来：`#66894`（`Why you name pkg after yourself`）与 `#66895`（`cause im the world Only L**** Holder`，附 `photo_2121` 构建日志）解决了 L\*\*\*\*，同一张图解决了 Mu-Xring（见 10.1）；`#57432` 的设置页截图与 `#58235` 的 `ghostlock.` 是一张图的全部争议（见 3.2 补注）。

### 7.6 23 个成功案例，0 台玄戒

用 `unlocked my|unlock(ed)? successfully|i unlocked|now unlocked|successfully unlocked` 过滤，去掉 Ennea 与频道镜像，得 23 条，来自 23 个不同用户。机型全部落在别处：小米 14 / 14 Pro（houji，SM8650）、Redmi K80 Ultra（dali，D9400+）、Turbo 5 Max（dash）、Turbo 4 Pro（onyx）、小米 17 Pro / 17 Max（SM8850）、K70 Ultra（rothko）、K70E（duchamp）、Poco X5 Pro、Note 11T Pro（xaga）、小米 15 Pro+、坚果 R2（SM8250）、Sony PDT-FP1。玄戒设备 0 台。【实测】

四条翻车报告把 EnneaUnlockBot 的原理写清楚了：

- `#23042`（07-11，ArticPorts）：`Mi unlock can't unlock my device after lk.img from ennea flash`
- `#25818`（07-14，yamasaki）：`I successfully unlocked my K80 Ultra (dali). However, after flashing a custom ROM, it overwrote the modified lk partition. Now my phone is relocked and bricked`
- `#53030`（09-12，`1`）：`I unlocked my device using a privileged LK. Following a tutorial, I tried a fake relock by flashing Jiuge's LK, and now my phone is stuck at the Mi logo.`
- `#53686`（09-14，喵喵）：`I unlocked my K70U. After the first reboot, an unlock icon appeared on the screen, but then the device kept rebooting`

刷进去的 LK 只做一件事：让 fastboot 接受 `.unlock` 文件。锁状态记在 devinfo，任何覆盖 lk 分区的动作（刷第三方 ROM、刷回官方）都让假锁失效并留下半砖。这套链在 MTK 上成立，因为 LK 是独立分区、可被 BROM/EDL 重刷；玄戒 O1 上没有任何一条同类报告。【实测】

提权侧有一组可对照的投放：`#23332`（07-11，`Esclation for dali(k80 Ultra) and turner (Kpad / Pad Mini)`，附件 `preload.so`，用法 `adb push` 加 `LD_PRELOAD`）。纯用户态 LPE，与芯片无关。这也解释了 `EnneaO3V1/V2.apk` 为什么能跨四款玄戒设备：打的是 Android 与内核（见第 4 节）。

### 7.7 124 件投放物与 19 小时窗口

去掉重复投放与误入的贴纸，群内实际投放 124 个不同文件：高通 BootROM / PBL / TME 转储 21 件（`sm8650.bootrom.bin`、`pbl4450.bin` 至 `pbl8850.bin`、`8975pbl.bin` 等，每件固定 0.23 MB）、高通与 MTK 的解锁镜像及工具 12 件、玄戒目标 APK 2 件、提权 so 6 件，其余 83 件是 QFIL 排障 PDF、`android_esp.img`、keybox、音频与梗图。命名含 xring / o1 / jinghu / dijun / violin / lhasa 的 0 件。【实测】

时间线上的一处反讽值得记。`pbl4450/6850/7635/8635/8845` 与对应 tme 在 11-26 01:15 至 01:39 投放，`sm8650.bootrom.bin` 三件在 11-26 14:56，`pbl850` 在 11-26 20:44。白名单帖 `#71636` 是 11-26 17:22。从 01:15 到 20:44 这 19 小时（发布前 16 小时到发布后 3 小时），他投进群的是 21 件高通 PBL/TME 转储，没有一件玄戒物件。【实测】

### 7.8 商业化实态

群里没有 O1 的价，因为 O1 不卖。能看到的价全在 MTK 与高通产品线上。

| 项 | 价格 | 出处 |
| --- | --- | --- |
| 机器人免费额度 | 每人 3 次 | `#21901` |
| 额度用尽 | 求加额度，多数无回应 | 至少 10 条 `My bot @EnneaUnlockBot is running low on authorized permissions`（`#53259`、`#56473`、`#58950`、`#58959`、`#59583`、`#60721`、`#62060`、`#62075`、`#63225`、`#64336`） |
| EDL 签名 | 20 USD | `#4573`、`#4919` |
| v6 auth 刷机通道 | 1 至 2 USD | `#20134` |
| 第三方扩展 | 10 USD | `#45507` |
| 整机（已解锁） | 200 至 600 USD | `#5217`、`#11338`、`#5465` |
| 远程解锁（他声称不接） | 100 至 500 USD | `#25544`、`#25943` |

群规第 4 条写 `No paid/remote service provided here, I'm not responsible to property loss`（`#50`、`#13240`），同一批语料里流通着 200 至 600 USD 的整机交易、20 USD 的 EDL 签名，以及"找人付费"的官方建议（`#21965` `OR FIND SOMEONE HERE WHO IS EXPERIENCED AND PAY THEM`）。规则约束的是群，不是他。【实测】

O1 不进入这套定价，因为拿不出可交付物：没有 LK、没有 exe、没有 `.unlock` 文件、没有机器人命令，只有一个人审的"朋友背书"条件。可交付物的缺失与 3,689 人的零申请互相印证。【推断】

### 7.9 人物谱增量

| 对象 | 事实 | 消息 |
| --- | --- | --- |
| `sunflower`（t.me/sunflower2333） | GBL 共同发现者，与他一起移植 O3 上的 Windows | `#1971`、`#2055`、频道 `#372` |
| `ww` | `#2092` 把他列为 GBL 三方共同发现者之一；本群没有他本人的一条发言 | `#366`、`#2092` |
| XM（user8327845218） | 2,459 条，副手兼代言人，写过群规，会 `/tmute`，替他讲 GBL 时间线 | `#2557`、`#10702` |
| `xbl_sec_query_xpu_violation` | 1,075 条，昵称即 XBL 报错串，技术型，会点评漏洞，常与他互怼 | `#66894`、`#72410` |
| `\xad`（软连字符） | 6,656 条，全群第一，懂行，说过 `Maybe I trust ennea too much` | `#49509` |

`#71636` 的 `at least TWO of Ennea's friends` 最可能指 sunflower 与 ww：全语料被他称为共同发现者或朋友的只有这两人加 XM。【推断】这两人在群里都没有发言记录，`ww` 只在 Ennea 口中出现过（`#366` `We will have WW inside here soon`）。

### 7.10 三处互斥

1. **"世界唯一 L\*\*\*\* 持有者"与"18 Fold 已解锁"互斥。** `#66895` 说自己是世界唯一的 L\*\*\*\* 持有者，`#57432` 又说 18 Fold 的 bootloader 已解。若 L\*\*\*\* 就是 18 Fold，"唯一持有"与"已经解锁"指的是两台状态不同的机器还是同一台，语料没有交代；若 L\*\*\*\* 是另一台机，则 `#63164`（`Running Windows on Xiaomi Xring O3 (L**** device)`）与 `#63632`（`Running Windows 11 ( WoA ) on Ennea-Only 18 Fold`）相隔两天的同一事件被写成了两台设备。
2. **禁谈与宣称互斥。** `#45801` 禁止群内讨论 XRING，`#71636` 又在同一个群发布 O1 解锁条件。讨论组是他唯一有听众的地方，他把听众关掉了。
3. **"玄戒提权"与"通用 CVE"互斥。** `#52411` 的两个 CVE 与玄戒无关，能跨 O1 与 O3 使用正说明它不依赖 SoC。这是"能力真实但不在玄戒上"最硬的一条。

三处互斥不指向某一句具体的假话，它们停在同一个缺口上：没有一次设备侧的解锁前后分区比对。

## 8. 与本仓研究的互证与修正

### 8.1 加固：token TLV 有了第二个样本

`docs/02-bootchain/uefi-mechanism.md:193-205` 的结论原先只有 jinghu 一个样本，取自一次快速重启的串口 dump。`#219` 给了第二个样本：不同机型（dijun）、不同采集路径（fastboot 而非串口）、不同设备 ID，TLV 结构逐字段相同，长度字段的差正好等于机型名长度的差（`0x2c` 对 `0x2b`，6 字符对 5 字符）。

由此可以升级两条判断：

- `0x5501` + type `0x07` + tag `01/03/02` 是玄戒 bootloader 的通用 token 外壳，跨机型稳定。【实测】
- 长度字段的口径是"4 字节头之后的全部字节"，不是总长。两个样本互证。【实测】

`docs/04-lock/lock-mechanism.md:113-128` 那张"三把 key"的表不受这条影响：token 外壳在客户端可见、可解析，签名与验签材料仍然只在服务端与 UEFI 镜像里；RPMB key 的派生位置与 token 外壳能不能解析是两件事，多一个样本不会让那张表更稳。第二个样本带来的是"这条结构不是我方 dump 的产物"这一确认，攻击面没有新增。

### 8.2 修正：`ennea-src-submission-2026-12-02.jpg` 的证据等级

仓里现有的表述在 `docs/05-surface/8e5-unlock-analysis.md:222`：

> 另外一条旁证（来自外部情报，未经本仓库验证）：Ennea 本人 2026-12-02 向小米 SRC 提交了「玄戒 O1 BootROM 漏洞」，自评严重、审核中、90 天保密期，并称芯片级问题无法 OTA 修复。如果属实，玄戒的可行通道在 BootROM 层……

按本节的审计，这段需要降级并拆开：

| 原表述 | 实际能支持 | 等级 |
| --- | --- | --- |
| 向 SRC 提交了 BootROM 漏洞 | 有一个 `Littlenine` 账号提交过标题为 `Xring O1 BootRom漏洞` 的工单，类型"其他"，状态"审核中"，无编号无日期 | 【实测】提交动作；【未解决】漏洞本身 |
| 自评严重 | 页面显示"严重"，但审核中状态下无法区分自评与初判 | 【未解决】 |
| 90 天保密期 | 出自 `#837`（2026-12-02 00:30 本地）与酷安正文，是他的单方说法 | 【频道自称】 |
| 芯片级问题无法 OTA 修复 | 同上，`no need to worry of the OTA since they cant fix or even mitigate it` | 【频道自称】 |
| 语料印证 | 语料里没有 12-02 的 SRC 提交帖；唯一的 SRC 自述是 6 月的 `#376`，内容为 17max 提权 | 【实测】 |

结论改写为：这是一张工单页面截图，指向一次提交动作，不指向一个已确认的漏洞。 若要用它支撑"玄戒的可行通道在 BootROM 层"，需要补齐工单编号、提交时间、厂商初判三者之一。本仓的行文里不宜再把"如果属实"挂在后面当免责，应当直接标明它只证明提交。

那张截图的文件名本身就是一处误导：日期 2026-12-02 对应的是 `#837` 与酷安帖，工单提交时间在图上不可见，可能更早。

### 8.3 推论：O1 上没有 GBL 链的落点

三条独立依据合成一句判定：

1. `efisp`/`android_esp` 是 GBL 的前置分区，O1 没有（`docs/00-campaign/errata.md:29`）。
2. `VBRwDeviceState` 是骁龙 ABL 暴露给 UEFI 应用的协议，玄戒 UEFI 是否暴露同名协议的等价物【未解决】，本仓的攻击面账本里没有记录（`docs/02-bootchain/uefi-mechanism.md:238-258` 列的未签名输入面里没有这一条）。
3. 他投放的 51 件文件里没有一件玄戒引导链文件，玄戒侧只有提权 APK。

第 2 条可以一条命令判定，不必停在猜想：`VBRwDeviceState` 的 GUID 按小端字节序落盘是 `91ff5e8eb621d347af2bc15a01e020ec`，ASCII 形式是 `8e5eff91-21b6-47d3-af2b-c15a01e020ec`。从 jinghu 的 `uefi_a`/`uefi_b` 分区里抽出 UEFI 卷，两种形式各搜一遍就能定性：

```bash
python -c "d=open('uefi.img','rb').read();print(d.count(bytes.fromhex('91ff5e8eb621d347af2bc15a01e020ec')), d.count(b'8e5eff91-21b6-47d3-af2b-c15a01e020ec'))"
```

两个计数都是 0，第 2 条就从"未解决"变成"已否决"，C 层的判定也随之完成；任一处大于 0，就找到了一条与 `Ennea-gbl.efi` 完全同构的可移植载荷，值得单独开一条战线。本机没有 O1 的 UEFI 镜像（`evidence/` 只有索引，二进制不在 git 里），这一步留给下一个接手的人。

所以"他用 GBL 那套解了 O1"这条假设【已否决】，否决挂在第 1 条上：O1 没有 `efisp` / `android_esp` 分区，这一条单独就足以毙掉该路径，不需要协议面配合。第 2 条（玄戒 UEFI 是否暴露 `VBRwDeviceState` 的等价物）仍是【未解决】。剩下的可能是 BootROM 级、ABL/内核加载级或纯宣发，三者都没有证据区分（第 10 节第 1 条）。

### 8.4 修正：日期口径与两处素材归属

三处需要在本仓其它文档里取得一致：

- **日期。** 本频道按 UTC 记会与导出差一天。`#837` 是 UTC 2026-12-01 / 本地 2026-12-02；`#688` 是 UTC 2026-09-24 / 本地 2026-09-25。引用时须注明口径，否则会出现"12-01 发帖、12-02 提交"这种看似矛盾的叙述。
- **B 站视频。** `BV18CjpzgEse`（2025-05-23 22:47 发布，12 秒，`小米15s pro 玄戒O1 BL解锁`）的素材属 `mlgmxyysd`，UP 主"下北泽の我"转发并标了自制，热评第一条就是 mlgmxyysd 的"这不我的视频么"，607 赞，被置顶。视频与本频道的 Ennea 无任何关联，早 18 个月，评论里没有出现 Littlenine 或 Ennea。【实测】发布时间取 `api.bilibili.com/x/web-interface/view` 快照里的 `pubdate` 1748011632（`.osint_scratch/bili_view.json:1`），折 UTC+8 是 22:47:12；本文另一处曾记作 22:07，与这个时间戳不符，以 22:47 为准，`docs/07-ecosystem/osint.md:82` 同口径。播放数两次读数不一致：2026-12-03 读数是 87,818（点赞 1,473，评论 420），`osint.md` 先前记录 87,812，差 6 次播放；第三方下载站 xbeibeix 的页面记"约 6.1 万"，是另一个日期的旧读数。取较新的 87,818。
- **bootrom dump 目击。** `docs/07-ecosystem/osint.md:146-152` 记的 2026-11-28 酷安目击（IDA 工程 `franklin_o1_bootrom`，列 `o1_xrse_brom.bin`、`o1_lp_brom.bin`）与本报告 `#831`、`#837` 是同一条线的三个点，但与频道语料无直接对应：频道里从没提过这两个文件名。两处独立来源指向同一批物料，这一点反过来抬高了目击的可信度。【推断】

## 9. 对 jinghu 解锁研究的实操价值

### 9.1 可以直接用

| 材料 | 用法 |
| --- | --- |
| token TLV 双样本 | 补进 `docs/02-bootchain/uefi-mechanism.md:193-205` 当第二个样本，把"通用外壳"从推断抬成实测 |
| 内核版本谱系 | `6.18.21-android17` 覆盖 lhasa/yingtian/jinghu/violin（`#640`、`#675`），`#641` 的第三方截图给出 `6.18.21-android17-5-g1d099fcb35e0-abogki538445360-4k`。任何一条 O3 上的公开战果都可以按内核串平移到 jinghu |
| `EnneaO3V1/V2.apk` | 两个 APK 可逆向。`libennea64560.so` 的 pipe 页回收 + cross-cache + `kimage_voffset` 路线，与本仓 98260 链的触发器不同，是备用入口候选。注意它与 KernelSU 驱动冲突这条已知副作用 |
| mqsas 原语 | `service call miui.mqsas.IMQSNative 21` 是小米侧通用的写分区能力。【未解决】玄戒侧是否有等价的高权限服务，本仓没查过（这是本报告提出的假设，语料与仓内都没有验证过）。这是本报告能给出的最有价值的一条待验证假设 |
| 外部证据的采信规则 | 本报告用的三条件：设备身份（设置里的型号页或 `getvar product`）、锁态（`getvar unlocked` 或开机警告原文）、一个不由被研究方控制的第三方信号（第三方拍摄、Key Attestation 回包、厂商确认）。三者齐了才算可用证据，本节这 52 张图里没有一张满足 |

### 9.2 是死路

- **GBL / efisp 链。** 无分区、无件；协议一项未测（见 8.3）。无分区这一条单独就足以否决该路径。
- **"他有 O1 解锁工具"这条假设。** 51 件投放物里没有，APK 零命中，`#819` 的发放方式也不要求客户端有工具。
- **拿 `#826` 的两台机器当量产机证据。** 无型号无序列号，锁标可由自制 ABL 伪造。

### 9.3 值得跟踪

| 事件 | 时点 | 为什么值得跟 |
| --- | --- | --- |
| 90 天保密期到期 | 2027-03-02 | 到期后若真有披露，是目前唯一可能出现的 O1 引导链细节来源；若到期无声，`#837` 的等级应降到"宣发" |
| chimera 上的玄戒商品 | 不定期 | 100 至 300 USDT 的报价是灰产对"这东西值多少"的定价，比任何声称都接近市场判断 |
| `@Brickkkkkkkkkkk` 与 `@CRMBuilds` 的公开动作 | 不定期 | 下游执行方如果接到 O1 单子，会在频道留下痕迹 |
| 讨论组 `EnneaLiving` | 已全量解析（第 7 节） | 40,055 条、1,256 个作者；剩下能跟的只有 `#71718` 的被删原帖与 45.1% 的 id 空洞 |
| `#831` 的 UFS M-PHY 缺陷 | 未知 | 若成立，是区分工程片与量产片的硬件线索，也可能是一条独立的引导期入口 |

## 10. 未解决

### 10.1 已解决（讨论组补齐）

**L\*\*\*\* = Lhasa = Xiaomi 18 Fold【推断】。** 本节引的讨论组 id 与频道 id 不通用。两种语料里这个词共出现 11 次，全部由他本人或频道镜像发出，没有一次是第三方拼出全名，所以"群友泄漏"这条路是死的。答案由他自己交出来：`#66894`（11-01，`xbl_sec_query_xpu_violation`）问 `Why you name pkg after yourself`，`#66895` 答 `cause im the world Only L**** Holder`，附 `photo_2121` 的 macOS 构建日志，日志里 `TARGET_DEVICE=xiaomi-lhasa`、`FDT=lhasa.dtb`、包名 `EnneaO3Pkg`、工作区 `/Users/littlenine/Desktop/Xring/Mu-Xring`。五条证据链：

1. 那张图是他为"我是 L\*\*\*\* 持有者"主动出示的唯一凭证；
2. 图内构建目标写死 `xiaomi-lhasa` 与 `lhasa.dtb`；
3. `#63164`（10-16，`Running Windows on Xiaomi Xring O3 (L**** device)`）与 `#63632`（10-18，`Running Windows 11 ( WoA ) on Ennea-Only 18 Fold, gatekept`）相隔两天写同一件事，一个用 L\*\*\*\*，一个用 18 Fold；
4. `#71722` 把 `Xring O3` 与 `Xiaomi L****` 并列列为违禁词，同一句称它 `Ceramic L****`，而 18 Fold（Lhasa）是四款 O3 设备里唯一的折叠机；
5. 全语料无第三方拼出该机型名，11 次全部来自他或镜像。

遮罩是一场自我审查表演，被他自己的截图拆穿。两处小的仍然开着：`Ceramic` 是不是独立 SKU、18 Fold 是否另有以 L 开头的零售名。语料里没有 2026 年小米折叠机的官方型号表，这两条闭合不了。

**Mu-Xring = 面向玄戒的 EDK2 UEFI 移植工程【推断】；"解锁工具"【已否决】。** 同一张截图的路径给了答案：`/Users/littlenine/Desktop/Xring/Mu-Xring` 是一棵 EDK2 构建树，目录为 `Platforms/`（含 `AndromedaPkg`）、`Silicon/Arm/MU_TIANO`、`Silicon/XRING`、`MU_BASECORE/`（含 `CryptoPkg`），编译器 CLANGPDB，目标 AARCH64，包名 `EnneaO3Pkg`。底座是 Microsoft MU_BASECORE 加 TianoCore，平台层借用 Surface Duo 的 AndromedaPkg，芯片层是自写的 `Silicon/XRING`。这把 频道 `#376` 的 `im now developing Mu-Xring now for Xiaomi 15sPro`（最初目标是 O1）与 10 月的 Windows on ARM 成果接成同一件事：先有 UEFI，才谈得上引导 Windows。否决"Mu-Xring 是解锁工具"的死因是构建日志里没有任何与解锁、token、devinfo 相关的目标。

### 10.2 仍未解决

1. **O1 的漏洞类型未知。** BootROM 级、ABL/引导加载级、内核级，三条路都没有证据区分。`#837` 只说 `Totally Exploited`；`#831` 只说 UFS M-PHY 初始化函数写错；52 张图里没有一张串口日志或 ROM dump。要区分只能等披露，或拿到一次 `#819` 那种私人解锁的前后分区镜像对比。
2. **UFS M-PHY 缺陷是不是利用入口，未知。** `#831` 是他关于 O1 硬件缺陷的唯一具体断言，没有第二来源，XDA、GitHub、知乎、小米社区、4pda 逐站检索均零命中（2026-12-04）。若有 O1 的 UFS 初始化日志或内核源码，可以核对初始化函数的实际写法，本仓目前没有这份材料。
3. **`#819`/`#826` 的 BL 解锁与 `#640`/`#675` 的 APK 提权之间缺一环。** 前者声称引导态，后者交付内核态，中间那一步（谁在什么权限下改了哪个分区的哪个字节）在语料、图片、文件三处都是空白。这是本报告最想补的一环。
4. **缺失 id 的分布。** 桌面导出缺 166 个 id，网页预览缺 347 个（157 段空洞）。`#841`、`#842` 在两种导出里都没有；`#844` 至 `#850` 只在桌面导出里存在且正文为空（同一时间戳的一组媒体）。若 12-02 有 SRC 相关帖，要么已删要么未抓。要补齐只能重新抓取或拿到频道管理员视角。
5. **O1 与 O3 的 EDL/Firehose 鉴权差异没有记录。** 高通侧他有完整 PBL/TME 与 `qc_inspect`，玄戒侧对应的自研下载协议在语料里完全没有出现。`docs/07-ecosystem/flash64-and-fdt.md` 把工厂通道的下限写清了，上限仍是空白。
6. **酷安 uid 2291337 无法复核。** 本机对 `api.coolapk.com` 全部 403，`www.coolapk.com/u/2291337` 返回 JS 空壳。他的 9 个月酷安动态一条也没取到，`#837` 的那张工单页图（`photo_434`）与仓内 `docs/07-ecosystem/ennea-src-submission-2026-12-02.jpg` 是同一素材的两次导出，是仅有的酷安侧一手材料。
7. **`#370` 那台三星的具体型号未定。** `PROJECT NAME - 2S675W` 这个串在 `KBL VERSION`、`CSC VERSION`、`factory_2S675W_…` 三处重复出现，读法本身可以互证；卡住的是 `2S675W` 对应哪一款三星机型，没有查到对应关系。不影响"它不是 O1"的结论，只影响这条反向证据的精确度。
8. **`EnneaO3V1/V2.apk` 在玄戒真机上的成功率未知。** 讨论组 22 天只有 2 条失败（`#55243`、`#59620`，后者说是 4.0.13.0 起已修复）与 0 条成功，`/data/local/tmp` 层面的日志一条都没有。要定这个数只能在四款机型上各跑一次并收 logcat。
9. **Lhasa 的真实锁态未知。** 讨论组 `#57432` 的设置页截图不能区分真实解锁与 ghostlock，`#58235` 的质疑至今没有反证。缺一条 `fastboot getvar unlocked` 或 `oem device-info` 的输出。
10. **`ww` 的身份与账号未知。** 讨论组 `#2092` 把他列为 GBL 三家共同发现者之一，`#366` 说 `We will have WW inside here soon`，40,055 条里没有他本人的一条消息，也没有指向其 Telegram id 的链接。
11. **45.1% 的 id 空洞里有没有与玄戒相关的被删内容，未知。** 32,954 个 id 从未出现，1,686 条孤儿回复里有 81 条指向 11 月至 12 月的 id 段，原文不可恢复。讨论组 `#71718` 就是这样消失的，只剩 `#71720` 的封禁播报。
12. **Mu-Xring 有没有已经引导到 O1（dijun），未知。** 构建日志只显示 lhasa 目标，没有任何 15S Pro 的构建记录，也没有一件投放物能对应。
