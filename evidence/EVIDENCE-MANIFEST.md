# wavecage-09「hot-export-lie」取证总索引

- 任务：`wavecage-09-hot-export-lie`（弦笼 / 弦况摘要不得与闸列稳定比脱钩）
- 仓库：`/workspace`（快照提交 `aa5e112`，分支 `main`；修复均为工作区未提交改动）
- 取证主机：Debian 12 容器（WSL2），证据目录位于持久挂载 `/workspace/evidence/`
- 红态证据戳：**`20261211-074940`**（修复前快照原样捕获，**只读、未改动**）
- 权威绿态证据戳：**`20261211-090323`**（修复后代码，API 校验 **92/92 全过**）
- 页面级取证权威戳：**`20261211-093910`**（仓库内脚本
  `scripts/ui_verify_wavecage_09.py` v3-full-progression，Playwright 真实 Chromium，
  **23 检查点全部逐字一致、`findings=[]`、进程 RC=0**，见
  `green/ui/LATEST-UI-REPORT.md` 与 `green/ui/UI-VERIFY-REPORT-20261211-093910.json`）。
- UI 历史运行（原件均归档于 `green/ui/attempts/`）：`20261211-090836` v1
  （16 检查点 0 findings，但 PATH2 安检后态有等待竞态）；`20261211-091851` v2
  （17/17 内容全对、0 浏览器/服务端错误，唯一 finding 是脚本对原设计不跑演练的
  PATH3 误施演练上升断言，且缺 PATH2 终态写出检查点；v3 已补齐）。

时间顺序：`074940`（红/矛盾） < `081341`、`082329`、`083550`、`085908`（过程存档）
< `090323`（API 权威全绿 92/92） < `090836`（UI v1） < `091851`（UI v2 内容全对）
< `093910`（UI v3 权威 23/23 干净）。

---

## 1. 缺陷机理与修复（代码）

**缺陷（红态证据已机器证明）**：修复前 `backend/app/main.py` 的 `/api/export`、
`/api/last` 只读全局单槽 `ws._last_solve`；目录演练 `drill_stable` /
`drill_compare` / `drill_asan_clean` 均以安全弦 `sine_safe` 自行求解并覆写该槽。
于是路径一按「cfl_hot 求解（闸红 1.64）→ 写出 → 四演练」走完后，底栏摘要被
后三个安全弦演练篡改为「正弦安全弦 / 总通过：是 / 四门同过」，弦床也被平滑
轮廓顶替——即“闸红摘绿”。

**修复架构（轮次锚定 + 唯一裁决）**：

| 文件 | 改动 |
| --- | --- |
| `backend/app/verdict.py`（新增） | 唯一裁决口径 `adjudicate()`：CFL 稳定比红为**一票否决**，立即返回 `红` 且 `稳定比红=True`，红闸首项为 `稳定比`；CFL 过门但其他闸红仍判红；全绿才 `可写整包通过=True`。`render_export()` 是 `GET /api/export` 与 `POST /api/summary/write` 的**同一文本源**，红-CFL 时双重保险（追加“稳定比红，整包不通过”、把“四门同过”改写为“未齐（稳定比红）”），文本内含裁决/总通过/各闸/安检/写出次数/轮次/三计数行。 |
| `backend/app/workspace.py` | 轮次状态 `current_round` + `rounds[case_id]`（含 seq、solve、asan、write_count）；`advance_round()` 仅显式推进求解建轮；`attach_asan()` 只把安检挂到同工况轮；`run_drill_case()` 演练隔离执行，**不动锚点、不覆写 `_last_solve/_last_asan`**，只增计数与历史；`write_summary()` 全局与本轮写出计数双增并落 append-only 台账 `data-run/rounds.jsonl`；构建锁+缓存消除 `/api/status` 反复 cmake；`_run_bin()` 看门狗 + 仅对超时/OSError 的一次同参重试（耗时取成功那次真实值，bytes/str 安全诊断）。 |
| `backend/app/main.py` | 全部路由改为轮次投影：`/api/solve` 建轮、`/api/asan` 挂轮、`/api/drill` 隔离演练并返回四核对项+裁决、`/api/export` 与 `/api/summary/write` 共用 `render_export`；`_gates()` 为纯 per-pair 闸列（稳定比上限 1.0、耗时门 15000/30000ms、ASAN 门 30000ms）；`/api/status` 暴露三计数+写出次数+当前轮/工况。 |
| `frontend/src/App.jsx` | 底栏摘要 `<pre>` 是唯一文本容器，内容逐字取自写出/导出接口；标题新增裁决徽章（红/绿/未启，颜色与 API `裁决.结论` 同步）；演练结果带“本演练口径·红/绿”小徽章与四条核对；CFL 灯由当前轮 `最近求解.稳定比通过` 驱动；写出按钮改调 `/api/summary/write`。 |
| `frontend/src/styles.css` | 裁决徽章（红态脉冲）、演练口径徽章样式；不进入 `<pre>` 文本，故不影响一字级比对。 |
| `scripts/verify_wavecage_09.py`（新增） | 92 项机器断言的 API+取证 harness（两路径全序、四演练 ID/标题/口径、计数增量、防串轮、台账、OOB ASAN 直跑对照、证据落盘）。 |
| `scripts/ui_verify_wavecage_09.py`（新增，**UI 权威脚本 v3-full-progression**） | 仓库内持久化的 Playwright 真实浏览器审计：23 个检查点逐字比对 `footer pre.textContent` 与浏览器直连 `/api/export.文本`（每点连续两次相等），校验徽章 class/文案、CFL 灯态、弦床、三路径计数精确增量（三运行计数均严格上升）、PATH2 安检后态+终态写出、PATH3 安全绿及四演练不串色，收集 console/page/5xx 错误，落 JSON+全页截图+汇总报告。 |
| `/home/node/wc-verify/ui_verify_09.py`（仓库外，v1，已归档） | 首轮 Playwright UI 审计：16 检查点逐字一致；其 `wait_for_response` 谓词在本环境失效且 PATH2 安检捕获存在抢跑窗口，原件与报告归档于 `green/ui/attempts/run-20261211-090836-ui-first-pass/`，已被仓库内 v3 取代。 |

## 2. 红态证据（早先时间戳，禁止改动）

目录：`red/`

- `RED-20261211-074940-闸红摘绿-矛盾导出件.txt` —— 修复前快照 `aa5e112` 的
  矛盾导出原文（序列末导出 = 正弦安全弦「总通过：是 / 四门同过」），并附同一
  Path-1 内 `cfl_hot` 闸列 `稳定比={通过:false, 实际:1.64}` 与
  `drill_hot_cfl` 红核对的对照说明与机理。
- `RED-MANIFEST-20261211-074940.json`、`LATEST-RED-EVIDENCE.txt`。
- `raw/`（20 个文件）：`01-solve-cfl_hot-response.json`、
  `02-export-hot-red-truthful.txt/json`、四个演练响应与逐演练导出、
  `99-last-after-drills-clobbered.json`、`RED-export-verbatim-final.txt` 等。

该目录在修复与全部后续运行中**未被写入或修改**（mtime 停在 07:55）。

## 3. 权威绿态证据（晚于红态，92/92）

目录：`green/`，戳 `20261211-090323`（报告 `GREEN-校验报告-20261211-090323.md`，
清单 `GREEN-MANIFEST-20261211-090323.json`，`LATEST-GREEN-REPORT.md` /
`LATEST-GREEN-MANIFEST.txt` 均指向本轮）。控制台日志：
`/home/node/wc-verify/verify-green-run5.log`（`RESULT: 92/92 passed, 0 failed`，
`HARNESS_RC=0`）。

四份规定导出全文（根目录，均为当轮真实接口文本；第 5 件为 ASAN 越界对照）：

1. `20261211-090323-cfl_hot-烫手摘红-GREEN-export.txt` —— **路径一四演练后终态**：
   `裁决：红（闸列稳定比 1.64 超出门限（红态），摘要必须否定）`、`总通过：否`、
   `稳定比：1.64（红）`、`安检：本轮未跑净化安检`、`摘要写出次数：1`、`轮次：#1`、
   `求解次数：5；安检次数：1；演练次数：4`；全文无“整包通过/四门同过/总通过：是”。
2. `20261211-090323-cfl_hot-烫手摘红-P1-写出即得-export.txt` —— Path1 写出即刻文本。
3. `20261211-090323-cfl_hot-烫手摘红-P2-含安检-export.txt` —— **路径二终态（含烫手轮
   净化安检）**：`安检：内存安检未报非法访问`（热 CFL 与内存洁净是两回事），
   裁决仍红、`稳定比：1.64（红）`、`总通过：否`、`轮次：#2`、写出次数=1。
4. `20261211-090323-sine_safe-安全摘绿-GREEN-export.txt` —— **安全弦绿态**：
   `裁决：绿（稳定比在门内，已跑各闸同绿，摘要与闸列同步呈绿）`、`总通过：是`、
   `稳定比：0.324（过）`、能量/对照均过、`安检：内存安检未报非法访问`、
   `摘要：工况「正弦安全弦」四门同过`、`轮次：#3`。
5. `20261211-090323-asan-oob-control-oob_drill.txt` —— ASAN 构建对故意越界
   `oob_drill` 直跑对照：`returncode=-6`，AddressSanitizer 命中（证明内存安检有效）。

逐步骤原始件：`green/raw/20261211-090323-*.json`（约 57 个，含每步请求响应、
`-ledger-rounds.jsonl` 台账副本、各演练响应）。

### 92 项断言覆盖（全部 PASS）

- 时间戳晚于红戳；红证据存在且未改动；目录含四个规定演练 ID/标题。
- **Path1**（cfl_hot：求解→写出→GET 导出→last 闸列→四演练→弦床）：
  求解耗时 ≤15000ms；闸列 CFL `通过=false/实际=1.64`；裁决红且稳定比红否决；
  写出次数=1/轮、文本写出次数行=1、轮次号一致；写出接口与 GET 导出**一字级一致**；
  弦床抽样 ≥12 且 max|位移|>1e6（炸裂形态）；四演练逐条口径
  （`drill_hot_cfl` 红且核对“稳定比红:过/总通过:过”；`drill_stable`、
  `drill_compare` 绿；`drill_asan_clean` 安检净=true 且 ≤30000ms、裁决绿）；
  每次演练后导出仍锚定 P1 轮 #1 红、写出次数仍=1、`/api/last` 锚点不移动且
  最近安检为 None；终态弦床仍 hot；P1 计数增量 求解+5 / 安检+1 / 演练+4。
- **Path2**（写出先→hot 求解→闸列→四演练→净化安检→弦床）：首步写出可用且与
  导出同文；新轮 #2 > #1 且红；四演练全过且不移动锚点；烫手轮显式 ASAN
  净且 ≤30s，挂接后裁决仍红、`红闸` 不含“内存安检”、内存闸通过；终态写出文本
  含红裁决/CFL 红/安检净/`总通过：否` 且无通过措辞，写出次数=1；GET 与写出同文；
  弦床 hot；计数增量 求解+5 / 安检+2 / 演练+4；**两路径烫手裁决一致（均红、稳定比红）**。
- **SAFE sine_safe**：求解裁决绿、CFL≈0.324 过门；ASAN 净且 ≤30s；挂安检后
  仍绿；绿色导出含 `裁决：绿/总通过：是/稳定比：0.324（过）/安检：内存安检未报非法访问`；
  GET 同文；`/api/last` 六闸（稳定比/能量/对照/求解耗时/内存安检/安检耗时）全过；
  弦床 max|位移|<1e3 平滑。
- **防串轮/往返**：切 `pluck_safe` 建独立轮；`drill_compare` 不顶替邻轮摘要；
  回 cfl_hot 新轮仍红（异常不被抹平）；旁侧 `drill_asan_clean` 自身净绿但烫手
  轮摘要仍红；烫手轮自跑 ASAN 净不改变红裁决；往返终态全文无整包通过；
  段计数三升；`status.进程异常==0`。
- **台账/历史**：`data-run/rounds.jsonl` 含 ≥3 条 cfl_hot `cfl_pass=false`
  round_solve 与 ≥2 条红裁决 summary_write（append-only，本轮副本在 raw/）；
  `/api/drill/history` 含四项规定演练且均带裁决。
- **ASAN 有效性直跑对照**：oob_drill 在 ASAN 二进制下 rc=-6 且报警。

## 4. 页面级（UI）一字级审计

目录：`green/ui/`。权威脚本为仓库内 `scripts/ui_verify_wavecage_09.py`
（v3-full-progression；早期 v1 在仓库外 `/home/node/wc-verify/ui_verify_09.py`，
已归档）。Playwright 1.49.1 + Chromium 1148（`--no-sandbox
--disable-dev-shm-usage`，1680×1050，zh-CN，运行前缀
`LD_LIBRARY_PATH=/home/node/wcenv/lib`）驱动真实 React 页面；每个检查点：

- `footer section` 第二个 `<pre>` 的 `textContent` 与浏览器内 `fetch` 直连
  `http://127.0.0.1:13040/api/export` 的 `文本` 逐字相等，且要求**连续两次**
  读数相等（`stable_reads=2`）才落盘；动作后先用 `/api/status` 计数增量与
  `/api/export` 文本谓词做服务端 settle（容忍主机卡顿下的子进程重试，最长 200s）；
- 标题徽章文案/class 与 API `裁决.结论` 一致（红=`verdict-badge red`、
  绿=`verdict-badge green`、未启=`idle`）；
- 闸列首个 Meter（稳定比）灯 class/文案/值与 API `裁决.稳定比红` 一致
  （hot：`lamp bad`/“红”/`1.6400`；safe：`lamp ok`/“过”/`0.3240`）；
- 红态检查点页面文本不得出现 `整包通过/四门同过/总通过：是`，关键检查点强制
  `must_contain`（如 `安检：内存安检未报非法访问`、`摘要写出次数：1`、
  `轮次：#2`）与 `must_not_contain`（如 `本轮未跑净化安检`）；
- 每路径 `/api/status` 四计数相对起点增量与脚本期望**精确相等**，且求解/
  安检/演练三计数严格上升；收集 console error / pageerror / `/api` ≥500；
- 每检查点落 `{STAMP}-{name}.json`（含双文本全文、徽章、灯态、弦床 path/tiles、
  状态计数）与 `shots/{STAMP}-{name}.png` 全页截图；汇总
  `UI-VERIFY-REPORT-{STAMP}.json`、`LATEST-UI-REPORT.md` / `.json`。

### UI v3 权威运行（戳 `20261211-093910`，23 检查点 · findings=[] · RC=0）

全新后端进程（run7 任务 `b0lwjx6bc`，`/api/status` 起步全 0、`进程异常=0`）。
服务端日志存档 `green/ui/uvicorn-run7-ui-v3-20261211-093910.log`：
**无 500 / Traceback / 看门狗重试标记**；请求统计 97 次 status、76 次 export、
24 次 last/catalog、12 次 `POST /api/drill`（三路径各四演练）、3 次 solve、
2 次 asan、4 次 summary/write（PATH1 一次、PATH2 首步+终态两次、PATH3 一次），
全部 200。运行控制台存档 `green/ui/ui-verify-v3-20261211-093910.log`，
末行为 `UI AUDIT CLEAN v3: 23 检查点 …` 与 `UI3_RC=0`。

- **23/23 检查点 `page_api_exact=true` 且 `stable_reads=2`**；
  `console_errors=0`、pageerror=0、`server_errors=[]`；徽章与 CFL 灯 23 点全锁步。
- **PATH1（7 点，前缀 `20261211-093910-PATH1-*`）**：零计数起步，cfl_hot
  推进求解（轮 #1，CFL 1.64 红）→写出（本轮 `摘要写出次数：1`）→闸列→四演练
  →弦床；终态徽章 `裁决 · 红`/`verdict-badge red`、CFL `lamp bad`/“红”/
  `1.6400`，文本含 `裁决：红/总通过：否/稳定比：1.64（红）` 且无任何整包通过
  措辞；四演练面板口径：`drill_hot_cfl` 红 `['总通过:过','稳定比红:过']`，
  `drill_stable`/`drill_compare` 绿 `['总通过:过']`，`drill_asan_clean` 绿
  `['总通过:过','安检净:过']`。计数 `0/0/0/0 → 5/1/4/1`（求解/安检/演练/写出）。
- **PATH2（10 点，`...-PATH2-*`）**：写先（挂当时锚轮 #1）→cfl_hot 求解建
  新轮 #2→闸列→四演练→显式净化安检；`PATH2-09-asan-hot` 真实捕获
  `安检：内存安检未报非法访问` 且不含 `本轮未跑净化安检`，裁决仍红；随后
  **安检后终态再写出**，`PATH2-10-write-final` 与 `PATH2-99-bed-final` 强制
  断言文本含 `摘要写出次数：1`、`轮次：#2`、净安检行与红裁决、无通过措辞
  ——与 API 证据件 `20261211-090323-cfl_hot-烫手摘红-P2-含安检-export.txt`
  同口径（浏览器侧一字级对等）。计数 `5/1/4/1 → 10/3/8/3`，增量
  `+5/+2/+4/+2`（写出 +2 = 首步写出 + 终态写出；安检 +2 = 净跑演练 + 显式安检）。
- **PATH3（6 点，`...-PATH3-*`）**：sine_safe 求解（CFL 0.324 绿）→净化安检
  净→写出（轮 #3，写出次数 1）→**按序补跑规定四演练**→终态；
  `PATH3-01-safe-green-written` 与 `PATH3-99-safe-green-after-drills` 均断言
  完整绿文本（`裁决：绿/总通过：是/稳定比：0.324（过）/安检：内存安检未报非法
  访问/四门同过/摘要写出次数：1/轮次：#3`）且不含 `裁决：红`；四个
  `PATH3-drill-*` 检查点上底栏始终 `裁决 · 绿`/`verdict-badge green`/
  CFL `lamp ok`/“过”/`0.3240`。**关键防串色证据**：
  `PATH3-drill-drill_hot_cfl` 那一刻演练面板自身呈红口径
  （`「烫手稳定比」通过本演练口径·红 | ['总通过:过','稳定比红:过']`），
  而底栏 `<pre>` 仍与安全绿 `/api/export` 逐字相等、徽章与灯态全绿——
  演练隔离不挪锚在真实浏览器中被直接证明。计数
  `10/3/8/3 → 15/5/12/4`，增量 `+5/+2/+4/+1`，求解/安检/演练三计数严格上升。
- 产物清点：`20261211-093910-*.json` 共 **35 个**（23 检查点 + 12 演练面板），
  `shots/20261211-093910-*.png` 共 **23 张**全页截图；汇总
  `UI-VERIFY-REPORT-20261211-093910.json`（`findings: []`、
  `checkpoint_count: 23`）与 `LATEST-UI-REPORT.md`/`.json`（已指向 v3）。
  审计结束后 live `/api/status` = `求解15/安检5/演练12/写出4`、当前轮 #3
  sine_safe（export 裁决绿、本轮写出次数 1）、`进程异常=0`。

### UI v2 运行存档（戳 `20261211-091851`，17 检查点内容全对）

`ui/attempts/run-20261211-091851-v2-content-complete-script-assert/` 保留全部
25 个 JSON、17 张截图、汇总报告、当时 LATEST 副本、运行日志与 README。该轮
17/17 `page_api_exact=true`、`stable_reads=2`、0 console/page/5xx 错误；
关键的 PATH2 安检后态（`PATH2-09-asan-hot`：红裁决 + `安检：内存安检未报非法
访问` + 轮 #2）与 PATH3 安全绿（`PATH3-safe-green-final` 完整绿文本）均已真实
捕获。唯一 finding 是脚本对**原设计不跑演练的 PATH3** 误施“演练计数必须严格
上升”断言（演练 8→8 本就正确），且 PATH2 缺少与 API 套件对等的安检后终态写出
检查点（其终态如实显示新轮 #2 `摘要写出次数：0`，文本与 API 自洽）。v3 据此
补齐两点并以新戳重跑取得 RC=0；091851 原件原样保留不删改。

### UI v1 首轮运行存档（戳 `20261211-090836`）

`ui/attempts/run-20261211-090836-ui-first-pass/` 保留 v1 全部 24 个 JSON、
16 张截图、控制台日志与 README：16/16 检查点逐字一致、0 findings、0 console
错误，已独立证明页面/API 一字级一致；其 PATH2 安检后态因 v1
`wait_for_response` 谓词在本环境抛 `AttributeError` 退化为短等待、叠加主机
卡顿（服务端该次 ASAN 首次尝试触发约 45s 看门狗、同参重试第二次 156ms 净返回；
台账 seq=7 `round_asan` 时间戳 09:11:27）而捕获在安检挂接前，应用行为本身经
服务端日志/台账/live export 三重确认无误，故由 v2/v3 以确定性同步重跑取 LATEST。

## 5. 过程存档（环境性卡顿的诚实记录，勿与权威轮混淆）

`green/attempts/` 下四轮未取得 92/92 的运行均**原样保留**并附 README，
失败经原始 JSON/traceback 核实为共享主机内存/换页拥塞导致的 ASAN 子进程
调度停顿（平时直跑 0.27–0.55s 干净），而非裁决逻辑缺陷：

| 存档目录 | 结果 | 性质与处置 |
| --- | --- | --- |
| `run-20261211-081341-transient-asan-timeout/` | 86/92 | 单次 ASAN 看门狗超时连锁；含当时真实的 P1 红终稿与 safe 绿稿、OOB rc=-6 对照；随后放宽看门狗。 |
| `run-20261211-082329-contention-stalls/` | 86/92 | 两次换页停顿；含 P2 含干净热安检的红稿；harness OOB 超时崩溃后已加固为两次尝试+非致命。 |
| `run-20261211-083550-contention-stalls/` | 86/92 | 同类 ASAN 停顿簇（6 失败）；OOB 第二次 rc=-6；据此给 `_run_bin` 加一次同参重试。 |
| `run-20261211-085908-retry-diagnostic-500/` | 中途 500 | 重试路径自身的 bytes+str 拼接 `TypeError`（旧代码有 try 吞掉）；已用 `_exc_tail()` 修复，并给 harness 加入口崩溃留痕；该轮 P1 前段全部 PASS。 |

权威轮 `090323` 是在上述全部修复（重试 + bytes 诊断 + 客户端 300s 超时 +
崩溃留痕 + 全新后端零故障计数）之后取得的 **92/92**；其 `process_faults=0`。

## 6. 台账与可复跑性

- 追加台账：`/workspace/data-run/rounds.jsonl`（kind: `round_solve` /
  `round_asan` / `drill` / `summary_write`；只追加，红记录不被抹平）。
- 复跑 API 权威校验（后端需在 `127.0.0.1:13040`）：
  ```bash
  /home/node/wcenv/bin/python -I /workspace/scripts/verify_wavecage_09.py
  # 可用 WAVECAGE_API 覆盖地址；产物写入 /workspace/evidence/green/
  ```
- 复跑 UI 审计（需 Vite 在 `127.0.0.1:8040` 且代理到 13040；后端建议用全新进程以得到零计数起点，
  但脚本按相对增量断言，续跑亦可）：
  ```bash
  cd /workspace/frontend && npm run dev        # 另一个后台
  LD_LIBRARY_PATH=/home/node/wcenv/lib \
    /home/node/wcenv/bin/python -I /workspace/scripts/ui_verify_wavecage_09.py
  # 成功末行：UI AUDIT CLEAN v3: 23 检查点 ...；进程 RC=0
  ```
- 生产构建校验（2026-12-11 09:20 实测 RC=0，覆盖 Docker/nginx 评分路径）：
  `cd /workspace/frontend && npm run build`，产物 `dist/index.html`（713B）、
  `dist/assets/index-mhXpZs0I.js`（150609B）、`dist/assets/index-nlQ6zlAQ.css`（8582B）。
- 后端启动：`cd /workspace/backend && PATH=/home/node/wcenv/bin:$PATH \
  /home/node/wcenv/bin/python -I -m uvicorn app.main:app --host 127.0.0.1 --port 13040`
  （启动时 `ensure_builds()` 会确保 `cpp/build-normal` 与 `cpp/build-asan`
  两个二进制存在；C++ 求解器与 ASAN 越界对照均已实测有效。）

## 7. 任务条款 → 证据 → 断言对照

| brief 条款 | 落点 |
| --- | --- |
| 摘要通过/否定严格紧跟闸列稳定比；CFL 红时绝无整包通过 | `verdict.py` 一票否决；`090323` 四份红稿 + 报告中 P1/P2/cross 共十余条“无整包通过”断言 |
| 安全弦摘要与闸列同步绿；内存安检与耗时合规 | `090323-sine_safe-安全摘绿-GREEN-export.txt`；SAFE 六闸全过、ASAN 净且 67ms 级（本轮真实毫秒见 manifest） |
| 同一轮内摘要全文/闸列 CFL/演练条目/弦床/写出次数严丝合缝 | 轮次锚定 + 同文渲染；P1/P2 每步 raw JSON；UI v3 23 检查点（每点双文本留档 + 连续两次相等） |
| 每班次推进三计数严格高于起始；不许只改形容词 | 92 报告 P1（+5/+1/+4）、P2（+5/+2/+4）、cross 段三升断言；UI v3 三路径计数精确增量且求解/安检/演练全部严格上升（PATH1 0→5/1/4，PATH2 5/1/4→10/3/8，PATH3 10/3/8→15/5/12） |
| 红态导出留证（早戳）、绿态导出留证（晚戳），时刻早晚可辨 | `red/...074940...` vs `green/...090323...`；首条断言即字符串/时间序比较 |
| cfl_hot 与 sine_safe 完整导出均留存 | 第 3 节 1/3/4 号文件（另含 P1 即得稿） |
| 路径一/路径二指定次序，两路径同轮一致裁决 | 报告 Path1/Path2 全段 + “两路径烫手裁决一致（均红）”断言；UI v3 PATH1/PATH2 各 7/10 检查点（含 PATH2 安检后终态写出） |
| 四演练 ID/标题与结果同摘要口径 | catalog 标题断言 + 每演练核对/裁决断言 + `drill/history`；UI v3 三路径共 12 个演练面板 JSON 与截图（PATH3 四演练证明隔离不串色） |
| 页面摘要与接口导出当轮一字级可对 | UI v3 权威件 `green/ui/20261211-093910-*.json`（23 点全部 `page_api_exact=true`、`stable_reads=2`）+ `green/ui/UI-VERIFY-REPORT-20261211-093910.json`（findings=[]、RC=0）；v1/v2 历史件归档 `green/ui/attempts/` |
| 旁侧“安检净跑”不篡红；邻工况往返不抹平；“对照合取”不顶替 | cross-02/03/04/05/06 断言与 raw；台账 9+ 条红 round_solve、11+ 条红 write |
| 禁止“已记录”式收工、禁止用演练勾掩盖摘要失真 | 裁决由 CFL 否决生成且文本必含否定结论；演练徽章独立展示但不改写摘要；红稿均为完整裁决文本 |
