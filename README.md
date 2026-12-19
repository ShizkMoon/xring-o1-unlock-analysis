# XRING O1 Unlock Analysis

Security research on the bootloader unlock path of the **Xiaomi Pad 7 Ultra (codename jinghu)**, powered by Xiaomi's first in-house SoC, the **XRING O1 (玄戒O1)**.

> 中文说明见下方。

> **当前研究已经停止，转向密码学相关的研究。设备已经解锁，但解锁方式无法复现。**
> **Research has stopped and shifted to cryptography-related research. The device is unlocked, but through a method that cannot be reproduced.**

## Status

**Research halted — the device has been unlocked, but through a method that cannot be reproduced.** This repository is a research reference only. It documents an agent-automated security analysis of a single device model. Many lines of investigation remain open; several are dead ends recorded for completeness. Further work has shifted to cryptography-related research.

## Scope

- **One device only**: Xiaomi Pad 7 Ultra (jinghu, model 25032RP42C), HyperOS OS4.x, kernel 6.18.21-android17.
- Everything here is specific to this device/SoC unless explicitly marked otherwise. Do not assume results transfer to XRING O3 (lhasa), dijun, violin, or other Xiaomi devices — the security architectures differ materially.

## Methodology

This analysis is produced almost entirely by an automated agent workflow (Pi + subagent workers): live-device probing over adb on a temporarily-rooted unit (CVE-2026-98260 chain, KernelSU), offline reverse engineering of the boot-chain containers, kernel source audit (micode-dijun-v-oss), and black-box oracles (fastboot, TEE invocations, factory-download protocol).

## Layout

- `docs/` — the document matrix: one fact, one home. Each finding is tagged PROVEN / REFUTED / UNKNOWN.
- `tools/` — scanners, loaders, protocol clients, fuzz harnesses.
- `native/` — kernel-module probes (freestanding, kCFI/BTI-patched for 6.18).
- `evidence/` — index (name + SHA256) of the large binary artifacts (partition dumps, DRAM sweeps, TEE carveout). The binaries themselves are not in git; the index says what exists and how it was produced.

## Legal & intent

Research on a personally-owned device for interoperability/security understanding. No exploit for third parties is shipped; nothing here unlocks a device by itself.

---

## 中文

本仓库是对 **小米平板7 Ultra（代号 jinghu，玄戒O1 芯片）** 解锁引导加载程序路径的安全研究。

- **当前状态：设备已经解锁，但解锁方式无法复现；当前研究已经停止，转向密码学相关的研究。** 本仓库仅作研究参考，记录一条由 Agent 自动化执行的安全分析的证据与判词。
- **仅针对这一个机型**：小米平板7 Ultra（25032RP42C），HyperOS OS4.x，内核 6.18.21-android17。除非明确标注，所有结论不可外推到玄戒O3（lhasa）、dijun、violin 或其他机型。
- 方法：实机 adb 探查（CVE-2026-98260 临时 root + KernelSU）、引导链容器离线逆向、内核源码审计、黑盒 oracle（fastboot / TEE 调用 / 工厂下载协议）。
- 文档矩阵原则：一个事实一个家，每条结论标注 已证 / 已否 / 未知。