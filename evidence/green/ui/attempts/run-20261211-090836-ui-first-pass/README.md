# 首次 UI 审计存档（20261211-090836，16 检查点 0 findings）

脚本：`/home/node/wc-verify/ui_verify_09.py`（v1，Playwright 1.49.1 + Chromium），
控制台：`ui-v1-console.log`。本目录 `json/` 含 16 个检查点 JSON + 8 个演练面板
JSON + 汇总报告；`shots/` 含 16 张全页截图；根目录另存 `LATEST-UI-REPORT.090836.*`。

## 结论

- **16/16 检查点 `page_api_exact=true`**：底栏 `<pre>` 的 textContent 与浏览器
  直连 `/api/export.文本` 逐字相等；徽章文案/class 与 API 裁决一致；稳定比灯态
  与 API 红态一致（hot 为 `lamp bad`/“红”/`1.6400`）；console error=0、
  pageerror=0；PATH1 计数 15/6/10→20/7/14（+5/+1/+4），PATH2
  20/7/14→25/8/18，均严格上升；四个演练面板标题/核对/口径齐全
  （烫手稳定比=红 `['总通过:过','稳定比红:过']`；其余三个=绿，
  安检净跑含 `['总通过:过','安检净:过']`）。
- 因此“页面摘要与接口导出当轮一字级可对、徽章/灯态锁步、四演练同口径”
  已由本轮真实浏览器证明。

## 已知同步缺口（已由 v2 脚本修复并以新戳重跑取 LATEST）

v1 的 `wait_for_response` 谓词在本环境对每个动作都抛 `AttributeError`
（被脚本捕获、仅告警），退化为固定短等待；而检查点收敛循环在**首次读到
pre===API 时即 break**。PATH2 的“净化安检”动作恰逢宿主机卡顿：服务端该次
ASAN 首次尝试触发 45s 看门狗、被 `_run_bin` 的同参重试接管，第二次 156ms
干净返回——台账 `rounds.jsonl` 中 seq=7 的 `round_asan` 时间戳为
`09:11:27`、`安检净=true 耗时=156.089ms`；而脚本在 `09:10:43` 已写完报告并
关闭浏览器。故 `PATH2-09-asan-hot.json` / `PATH2-99-bed-final.json` 捕获的是
安检挂接**前**的同文稳定态（文本中 `安检：本轮未跑净化安检`、安检计数尚为 8），
并非应用缺陷（服务端最终 200、重试成功、`process_faults=0`、随后 live export
显示该轮 `安检：内存安检未报非法访问`、安检计数=9）。

v2（`/workspace/scripts/ui_verify_wavecage_09.py`）改为动作后按
`/api/status` 计数增量 + `/api/export` 文本谓词确定性 settle（容忍 200s），
检查点要求连续两次相等，并新增 PATH3 安全弦绿态页面序列与精确计数增量断言；
其结果以 `../../LATEST-UI-REPORT.md` 与
`../../UI-VERIFY-REPORT-<新戳>.json` 为准。本目录原样保留，不删改。
