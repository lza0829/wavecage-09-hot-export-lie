# 首次绿态运行存档（20261211-081341）

本次运行 86/92 断言通过，6 项失败同源于一次**环境性看门狗超时**，非修复逻辑缺陷：

- 路径二对 `cfl_hot` 的第一次 `POST /api/asan` 中，ASAN 二进制子进程在宿主机高负载
  （`load average` 约 11–16，共享 WSL2 主机）下超过当时 35s 看门狗，`_run_bin`
  走 TimeoutExpired 合成“求解超时”，该轮安检被 fail-closed 记为红，并累计 1 次进程故障。
- 约 1 分钟后同一用例的第二次 ASAN 调用（cross-05）86.7ms 干净返回（rc=1 是程序对
  烫手工况“闸未齐”的正常退出码，非 ASAN 报错）。
- 事后直跑 `/workspace/cpp/build-asan/wavecage_run --case cfl_hot` 三次：
  545ms / 269ms / 320ms，均 `稳定比=1.64` 且无 AddressSanitizer 输出。
  见本目录 `20261211-081341-asan-oob-control-oob_drill.txt`（oob_drill 对照 rc=-6，ASAN 有效）。

处置：
1. 看门狗余量由 `limit+5s` 放宽为 `max(30s, limit+30s)`，看门狗只防死锁；
   耗时合规仍以真实 `耗时毫秒` 对照 15s/30s 门限裁决（`backend/app/workspace.py`）。
2. 重启后端取得干净计数，重新运行 `/workspace/scripts/verify_wavecage_09.py`，
   权威绿态报告以 `../../GREEN-校验报告-<新戳>.md` 与 `../../LATEST-GREEN-REPORT.md` 为准。
3. 本目录保留全部原始 JSON/TXT 与报告，作为过程的诚实记录，不删除、不改写。

本次运行中除该超时连锁项外的关键结论均成立：路径一四演练全程烫手锚定不被串轮、
安全弦全绿、计数增量、台账红记录、ASAN 越界检测有效。
