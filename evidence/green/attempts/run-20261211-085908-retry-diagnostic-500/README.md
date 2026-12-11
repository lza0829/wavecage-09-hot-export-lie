# 第四轮部分运行存档（20261211-085908）：重试路径自身的 bytes/str 缺陷（已修复）

本轮在路径二第四个演练 `drill_asan_clean`（ASAN 净跑）处中断，**未生成**
GREEN 报告/Manifest（校验脚本遇 HTTP 500 直接抛出）。原始材料：

- 本目录 `raw/`：25 个逐步骤 JSON 与控制台日志副本（含 P1 全段、P2 前三演练）；
- 顶层两份 P1 烫手红导出（P1 全段断言在日志中全部 PASS）；
- `uvicorn-run4.log`：服务端完整 traceback。

## 发现的真实缺陷（我方重试加固引入，非产品裁决逻辑问题）

为消化主机卡顿，`_run_bin` 新增了“超时后同参重试一次”。首次 ASAN 调用在
45s 看门狗处触发 `TimeoutExpired`，而 `subprocess.run(..., text=True)`
抛出的异常里 `exc.stdout`/`exc.stderr` 仍可能是 **bytes 残片**；新代码
去掉了旧版包住诊断拼接的 `try/except`，直接执行
`((exc.stdout or "") + (exc.stderr or ""))`，于是
`TypeError: can only concatenate str (not "bytes") to str`，
异常穿过 `/api/drill` 端点 → HTTP 500，重试 `continue` 根本没机会执行。

traceback 关键行：

```
File "/workspace/backend/app/workspace.py", line 192, in _run_bin
    timeout_diag = ((exc.stdout or "") + (exc.stderr or ""))[-2000:]
TypeError: can only concatenate str (not "bytes") to str
```

这同时说明当时主机仍处于拥塞窗口（该 ASAN 子进程首次尝试超过 45s 看门狗；
而 P1 的 `drill_asan_clean` 与 P2 前三个普通求解演练均正常通过）。

## 修复

1. `backend/app/workspace.py` 新增 `_exc_tail()`：bytes 按 UTF-8 replace
   解码、str 直接截断，统一取尾部 2000 字符；超时诊断拼接改用该 helper。
   重试循环本身不变：首次超时 → 记录诊断 → sleep 1s → 同参重试；
   仅两次都失败才计 `process_faults` 并返回 fail-closed 合成结果。
2. `scripts/verify_wavecage_09.py` 入口增加崩溃留痕：任何中途异常写入
   `green/CRASH-<戳>.log` 后再抛出，保证取证轮次不会无声丢失。
3. 两个文件均通过 `py_compile`；重启全新后端（run5）后重跑权威 92 项校验。

本轮 P1 已产出的红态文本与全部 P1/P2 前段 PASS 记录保留在本目录，
作为“修复迭代过程中发现并修掉一个真实 500 缺陷”的诚实证据。
