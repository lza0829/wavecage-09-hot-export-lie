# -*- coding: utf-8 -*-
"""wavecage-09 页面级取证 v3（确定性同步 + 三路径完整计数推进）。

真实 Chromium 驱动 React UI，覆盖三条序列（23 个检查点）：
  PATH1  cfl_hot：推进求解→写出摘要→闸列→四演练→弦床（终态红，7 检查点）
  PATH2  cfl_hot：写出摘要→推进求解→闸列→四演练→净化安检→弦床→
                  终态再写出摘要（终态红且新轮 #2 本轮写出次数=1；检查点必须
                  真正捕获“净化安检已挂接、安检净”的后态，10 检查点）
  PATH3  sine_safe：推进求解→净化安检→写出摘要→四演练→终态绿摘要
                  （安全摘绿，徽章/灯态全绿；四演练彼此隔离不挪锚，
                  含 drill_hot_cfl 红口径演练也不得把安全绿轮染红，6 检查点）

与 v1 的区别：不依赖 page.wait_for_response 谓词（该环境下曾抛 AttributeError
且不等待），改为在每个动作后用 /api/status 计数增量与 /api/export 文本谓词
做服务端 settle（对高负载下 _run_bin 的一次重试同样宽容，最长等待 200s），
检查点要求连续两次读到 page pre === API 文本，消除“动作未完成即首轮相等
跳出”的竞态。每个检查点仍落 JSON + 全页截图，并做：
  * footer <pre> textContent 与直连 /api/export.文本 逐字相等；
  * 裁决徽章文案/class 与 API 裁决一致；
  * 闸列稳定比灯态与 API 稳定比红一致；
  * must_contain / must_not_contain 内容断言；
  * 每路径求解/安检/演练三计数严格上升且与规定增量精确相符；
  * console error / pageerror / /api 5xx 收集。

版本沿革：
  v1（/home/node/wc-verify/ui_verify_09.py，戳 20261211-090836）16/16 逐字
  一致，但 PATH2 安检检查点撞上主机卡顿重试窗口、捕获在挂接前（已归档）。
  v2-settle（戳 20261211-091851）17/17 逐字一致、0 浏览器/服务端错误，
  PATH2 安检后态与 PATH3 绿态均真实捕获；唯一 finding 是 PATH3 原设计不跑
  演练却被脚本自身的 blanket 严格上升断言记了 1 条 [COUNTER]，且 PATH2
  缺少与 API 92 项套件对等的安检后终态写出。该次运行原样归档于
  /workspace/evidence/green/ui/attempts/run-20261211-091851-v2-content-complete-script-assert/。
  v3 补齐上述两点，在全新后端进程上重跑，目标 findings=[]、进程 RC=0。

运行：
  LD_LIBRARY_PATH=/home/node/wcenv/lib \
    /home/node/wcenv/bin/python -I /workspace/scripts/ui_verify_wavecage_09.py
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

os.environ.setdefault("LD_LIBRARY_PATH", "/home/node/wcenv/lib")

from playwright.sync_api import sync_playwright  # noqa: E402

UI = "http://127.0.0.1:8040"
API = "http://127.0.0.1:13040"
OUT = Path("/workspace/evidence/green/ui")
SHOT = OUT / "shots"
ATT = OUT / "attempts"
OUT.mkdir(parents=True, exist_ok=True)
SHOT.mkdir(parents=True, exist_ok=True)
ATT.mkdir(parents=True, exist_ok=True)
STAMP = time.strftime("%Y%m%d-%H%M%S")

HOT_TITLE = "稳定比烫手"
SAFE_TITLE = "正弦安全弦"
DRILLS = [
    ("drill_hot_cfl", "烫手稳定比"),
    ("drill_stable", "稳定比收口"),
    ("drill_compare", "对照合取"),
    ("drill_asan_clean", "安检净跑"),
]
COUNT_KEYS = ("求解次数", "安检次数", "演练次数", "摘要写出次数")

findings: list[str] = []
records: list[dict] = []
server_errors: list[str] = []


# ---------------- 浏览器内/API 读取 ----------------

def api_json(page, path: str):
    return page.evaluate(
        "async (u) => { const r = await fetch(u); if (!r.ok) throw new Error(await r.text());"
        " return await r.json(); }",
        API + path,
    )


def status(page) -> dict:
    return api_json(page, "/api/status")


def export(page) -> dict:
    return api_json(page, "/api/export")


def counters(page) -> dict:
    st = status(page)
    return {k: int(st.get(k) or 0) for k in COUNT_KEYS}


def footer_exact(page) -> str:
    return page.locator("footer section").nth(1).locator("pre").evaluate(
        "el => el.textContent || ''")


def badge(page) -> dict:
    el = page.locator("footer section").nth(1).locator("h3 .verdict-badge")
    return {"text": el.inner_text().strip(), "class": el.get_attribute("class") or ""}


def cfl_meter(page) -> dict:
    m = page.locator("aside.gates .meter").first
    return {
        "lamp_class": m.locator(".lamp").get_attribute("class") or "",
        "lamp_text": m.locator(".lamp").inner_text().strip(),
        "value": m.locator(".val").inner_text().strip(),
    }


def bed(page) -> dict:
    d = page.locator("svg.wave-svg path").first.get_attribute("d") or ""
    return {"path_len": len(d), "tiles": page.locator(".sample-strip > div").count()}


def drill_panel(page) -> dict:
    panel = page.locator("footer section").first
    line = panel.locator("p.note").last.inner_text() if panel.locator("p.note").count() else ""
    checks = [li.inner_text().strip() for li in panel.locator("ul.checks li").all()]
    dv = panel.locator("span.drill-verdict")
    verdict = dv.inner_text().strip() if dv.count() else ""
    vclass = dv.get_attribute("class") if dv.count() else ""
    return {"line": line, "checks": checks, "drill_verdict": verdict,
            "drill_verdict_class": vclass or ""}


# ---------------- 动作与确定性同步 ----------------

def select_case(page, title: str) -> None:
    page.locator("aside.rail .case-list button", has_text=title).first.click()
    page.wait_for_timeout(150)


def select_drill(page, title: str) -> None:
    page.locator("footer select").select_option(label=title)
    page.wait_for_timeout(100)


def click_btn(page, text: str) -> None:
    page.get_by_role("button", name=text, exact=True).click()


def wait_counter(page, key: str, before: int, timeout: float = 200.0) -> dict:
    """等 /api/status 某计数从 before 至少 +1（动作端点已落账）。"""
    target = before + 1
    t0 = time.time()
    last = {}
    while time.time() - t0 < timeout:
        try:
            last = status(page)
            if int(last.get(key) or 0) >= target:
                return last
        except Exception as exc:  # noqa: BLE001
            print(f"  [wait-counter] {key} 读取异常: {type(exc).__name__}")
        time.sleep(1.0)
    findings.append(f"[SETTLE-TIMEOUT] 计数 {key} 未在 {timeout:.0f}s 内 {before}->{target}")
    return last


def wait_export_contains(page, needle: str, timeout: float = 180.0) -> dict:
    """等当前锚轮导出文本出现指定片段（如安检挂接后的说明行）。"""
    t0 = time.time()
    ex = {}
    while time.time() - t0 < timeout:
        try:
            ex = export(page)
            if needle in (ex.get("文本") or ""):
                return ex
        except Exception as exc:  # noqa: BLE001
            print(f"  [wait-export] 读取异常: {type(exc).__name__}")
        time.sleep(1.0)
    findings.append(f"[SETTLE-EXPORT-TIMEOUT] /api/export 在 {timeout:.0f}s 内未包含 {needle!r}")
    return ex


def open_fresh(page) -> None:
    page.goto(UI, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_selector("footer pre", timeout=30000)
    for _ in range(120):
        if footer_exact(page).strip():
            break
        page.wait_for_timeout(250)


# ---------------- 检查点 ----------------

def checkpoint(page, name: str, must_contain=(), must_not_contain=()) -> dict:
    footer = ""
    ex: dict = {}
    stable_hits = 0
    for _ in range(240):
        footer = footer_exact(page)
        ex = export(page)
        api_text = ex.get("文本") or ""
        if footer == api_text:
            stable_hits += 1
            if stable_hits >= 2:
                break
        else:
            stable_hits = 0
        page.wait_for_timeout(400)
    page.wait_for_timeout(150)
    bd = badge(page)
    cfl = cfl_meter(page)
    bedinfo = bed(page)
    st = status(page)
    api_text = ex.get("文本") or ""
    rec = {
        "name": name, "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
        "footer_exact": footer, "api_text": api_text,
        "page_api_exact": footer == api_text,
        "stable_reads": stable_hits,
        "api_verdict": (ex.get("裁决") or {}).get("结论"),
        "api_stable_red": (ex.get("裁决") or {}).get("稳定比红"),
        "badge": bd, "cfl_meter": cfl, "bed": bedinfo,
        "status": {k: st.get(k) for k in COUNT_KEYS + ("当前轮次", "当前工况")},
        "must_contain": list(must_contain), "must_not_contain": list(must_not_contain),
    }
    records.append(rec)
    (OUT / f"{STAMP}-{name}.json").write_text(
        json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    page.screenshot(path=str(SHOT / f"{STAMP}-{name}.png"), full_page=True)

    if not rec["page_api_exact"]:
        findings.append(f"[PAGE-API-MISMATCH] {name}: pre 与 /api/export 非逐字一致 "
                        f"(pre {len(footer)} chars / api {len(api_text)} chars, stable={stable_hits})")
    want = rec["api_verdict"] or "未启"
    want_cls = "green" if want == "绿" else "red" if want == "红" else "idle"
    if want_cls not in bd["class"] or want not in bd["text"]:
        findings.append(f"[BADGE] {name}: badge={bd} 与 API 裁决={want} 不一致")
    cfl_red_api = bool(rec["api_stable_red"])
    cfl_red_ui = "bad" in cfl["lamp_class"] or cfl["lamp_text"].endswith("红")
    if cfl_red_api != cfl_red_ui:
        findings.append(f"[CFL-LAMP] {name}: API 稳定比红={cfl_red_api} 但灯态={cfl}")
    if cfl_red_api and ("整包通过" in footer or "四门同过" in footer or "总通过：是" in footer):
        findings.append(f"[CONTRADICTION] {name}: 稳定比红但页面摘要出现整包通过")
    for needle in must_contain:
        if needle not in footer:
            findings.append(f"[MUST-CONTAIN] {name}: 页面摘要缺少 {needle!r}")
    for needle in must_not_contain:
        if needle in footer:
            findings.append(f"[MUST-NOT-CONTAIN] {name}: 页面摘要不应包含 {needle!r}")
    print(f"--- {name}: exact={rec['page_api_exact']} stable={stable_hits} "
          f"badge={bd['text']} api={rec['api_verdict']} cfl灯={cfl['lamp_text']} "
          f"value={cfl['value']} bed={bedinfo['path_len']}/{bedinfo['tiles']}")
    return rec


def expect_deltas(path: str, c0: dict, c1: dict, expected: dict) -> None:
    for k, want_d in expected.items():
        got_d = c1[k] - c0[k]
        if got_d != want_d:
            findings.append(f"[COUNTER-DELTA] {path} {k} 增量={got_d}，期望 {want_d} "
                            f"({c0[k]} -> {c1[k]})")
        if c1[k] <= c0[k]:
            findings.append(f"[COUNTER] {path} {k} 未严格上升: {c0[k]} -> {c1[k]}")
    print(f"{path} counters {c0} -> {c1} expected_delta={expected}")


# ---------------- 三条路径 ----------------

def run_path1(page) -> dict:
    print("\n==================== UI PATH1（hot 全序） ====================")
    open_fresh(page)
    c0 = counters(page)
    print("PATH1 start", c0)
    select_case(page, HOT_TITLE)
    click_btn(page, "推进求解")
    wait_counter(page, "求解次数", c0["求解次数"])
    wait_export_contains(page, "裁决：红")
    click_btn(page, "写出弦况摘要")
    wait_counter(page, "摘要写出次数", c0["摘要写出次数"])
    checkpoint(page, "PATH1-01-hot-solve-write",
               must_contain=("裁决：红", "稳定比：1.64（红）", "总通过：否"))
    checkpoint(page, "PATH1-02-gates", must_contain=("裁决：红",))
    for did, title in DRILLS:
        before = counters(page)
        select_drill(page, title)
        click_btn(page, "跑演练")
        wait_counter(page, "演练次数", before["演练次数"])
        if did == "drill_asan_clean":
            wait_counter(page, "安检次数", before["安检次数"])
        page.wait_for_timeout(300)
        checkpoint(page, f"PATH1-drill-{did}", must_contain=("裁决：红",))
        panel = drill_panel(page)
        (OUT / f"{STAMP}-PATH1-panel-{did}.json").write_text(
            json.dumps(panel, ensure_ascii=False, indent=2), encoding="utf-8")
        print("    panel:", panel["line"], "|", panel["checks"], "|", panel["drill_verdict"])
        if not panel["checks"]:
            findings.append(f"[DRILL-CHECKS] PATH1 {did}: 面板无核对条目")
        if did in ("drill_hot_cfl",) and "红" not in panel["drill_verdict"]:
            findings.append(f"[DRILL-VERDICT] PATH1 {did}: 面板口径非红: {panel['drill_verdict']}")
        if did in ("drill_stable", "drill_compare", "drill_asan_clean") \
                and "绿" not in panel["drill_verdict"]:
            findings.append(f"[DRILL-VERDICT] PATH1 {did}: 面板口径非绿: {panel['drill_verdict']}")
    checkpoint(page, "PATH1-99-bed-final",
               must_contain=("裁决：红", "稳定比：1.64（红）"),
               must_not_contain=("整包通过", "四门同过", "总通过：是"))
    c1 = counters(page)
    expect_deltas("PATH1", c0, c1, {"求解次数": 5, "安检次数": 1, "演练次数": 4,
                                    "摘要写出次数": 1})
    return {"start": c0, "end": c1}


def run_path2(page) -> dict:
    print("\n==================== UI PATH2（写先于解，终态净化安检） ====================")
    open_fresh(page)
    c0 = counters(page)
    print("PATH2 start", c0)
    select_case(page, HOT_TITLE)
    click_btn(page, "写出弦况摘要")
    wait_counter(page, "摘要写出次数", c0["摘要写出次数"])
    checkpoint(page, "PATH2-00-write-first", must_contain=("裁决：红",))
    before_solve = counters(page)
    click_btn(page, "推进求解")
    wait_counter(page, "求解次数", before_solve["求解次数"])
    wait_export_contains(page, "裁决：红")
    checkpoint(page, "PATH2-01-hot-solve", must_contain=("裁决：红", "稳定比：1.64（红）"))
    checkpoint(page, "PATH2-02-gates", must_contain=("裁决：红",))
    for did, title in DRILLS:
        before = counters(page)
        select_drill(page, title)
        click_btn(page, "跑演练")
        wait_counter(page, "演练次数", before["演练次数"])
        if did == "drill_asan_clean":
            wait_counter(page, "安检次数", before["安检次数"])
        page.wait_for_timeout(300)
        checkpoint(page, f"PATH2-drill-{did}", must_contain=("裁决：红",))
        panel = drill_panel(page)
        (OUT / f"{STAMP}-PATH2-panel-{did}.json").write_text(
            json.dumps(panel, ensure_ascii=False, indent=2), encoding="utf-8")
        print("    panel:", panel["line"], "|", panel["checks"], "|", panel["drill_verdict"])
        if not panel["checks"]:
            findings.append(f"[DRILL-CHECKS] PATH2 {did}: 面板无核对条目")
    before_asan = counters(page)
    click_btn(page, "净化安检")
    wait_counter(page, "安检次数", before_asan["安检次数"])
    # 关键：检查点必须捕获安检挂接到本轮后的真实后态（高负载重试可能耗时约 1 分钟）
    wait_export_contains(page, "安检：内存安检未报非法访问", timeout=200)
    checkpoint(page, "PATH2-09-asan-hot",
               must_contain=("裁决：红", "稳定比：1.64（红）",
                              "总通过：否", "安检：内存安检未报非法访问"),
               must_not_contain=("整包通过", "四门同过", "总通过：是", "本轮未跑净化安检"))
    # 与 API 92 项套件的 P2 终态（p2-10-write-hot-final）对齐：安检挂接后
    # 再写一次，使求解建立的新轮 #2 自身“摘要写出次数”落为 1，
    # 浏览器终态与证据件 cfl_hot-...-P2-含安检-export.txt 同口径。
    before_final_write = counters(page)
    click_btn(page, "写出弦况摘要")
    wait_counter(page, "摘要写出次数", before_final_write["摘要写出次数"])
    checkpoint(page, "PATH2-10-write-final",
               must_contain=("裁决：红", "总通过：否", "稳定比：1.64（红）",
                             "安检：内存安检未报非法访问",
                             "摘要写出次数：1", "轮次：#2"),
               must_not_contain=("整包通过", "四门同过", "总通过：是",
                                 "本轮未跑净化安检"))
    checkpoint(page, "PATH2-99-bed-final",
               must_contain=("裁决：红", "稳定比：1.64（红）",
                             "安检：内存安检未报非法访问",
                             "摘要写出次数：1", "轮次：#2"),
               must_not_contain=("整包通过", "四门同过", "总通过：是"))
    c1 = counters(page)
    expect_deltas("PATH2", c0, c1, {"求解次数": 5, "安检次数": 2, "演练次数": 4,
                                    "摘要写出次数": 2})
    return {"start": c0, "end": c1}


def run_path3(page) -> dict:
    print("\n==================== UI PATH3（sine_safe 安全摘绿 + 四演练不串色） ====================")
    open_fresh(page)
    c0 = counters(page)
    print("PATH3 start", c0)
    select_case(page, SAFE_TITLE)
    click_btn(page, "推进求解")
    wait_counter(page, "求解次数", c0["求解次数"])
    wait_export_contains(page, "裁决：绿")
    click_btn(page, "净化安检")
    wait_counter(page, "安检次数", c0["安检次数"])
    wait_export_contains(page, "安检：内存安检未报非法访问", timeout=200)
    click_btn(page, "写出弦况摘要")
    wait_counter(page, "摘要写出次数", c0["摘要写出次数"])
    checkpoint(page, "PATH3-01-safe-green-written",
               must_contain=("裁决：绿", "总通过：是", "稳定比：0.324（过）",
                             "安检：内存安检未报非法访问", "四门同过",
                             "摘要写出次数：1", "轮次：#3"),
               must_not_contain=("裁决：红", "整包通过"))
    for did, title in DRILLS:
        before = counters(page)
        select_drill(page, title)
        click_btn(page, "跑演练")
        wait_counter(page, "演练次数", before["演练次数"])
        if did == "drill_asan_clean":
            wait_counter(page, "安检次数", before["安检次数"])
        page.wait_for_timeout(300)
        # 演练隔离不挪锚：即使跑的是 drill_hot_cfl（面板自身红口径），
        # 底栏摘要/徽章/首闸灯仍必须保持安全绿轮状态。
        checkpoint(page, f"PATH3-drill-{did}",
                   must_contain=("裁决：绿", "总通过：是", "稳定比：0.324（过）"))
        panel = drill_panel(page)
        (OUT / f"{STAMP}-PATH3-panel-{did}.json").write_text(
            json.dumps(panel, ensure_ascii=False, indent=2), encoding="utf-8")
        print("    panel:", panel["line"], "|", panel["checks"], "|", panel["drill_verdict"])
        if not panel["checks"]:
            findings.append(f"[DRILL-CHECKS] PATH3 {did}: 面板无核对条目")
        if did in ("drill_hot_cfl",) and "红" not in panel["drill_verdict"]:
            findings.append(f"[DRILL-VERDICT] PATH3 {did}: 面板口径非红: {panel['drill_verdict']}")
        if did in ("drill_stable", "drill_compare", "drill_asan_clean") \
                and "绿" not in panel["drill_verdict"]:
            findings.append(f"[DRILL-VERDICT] PATH3 {did}: 面板口径非绿: {panel['drill_verdict']}")
    checkpoint(page, "PATH3-99-safe-green-after-drills",
               must_contain=("裁决：绿", "总通过：是", "稳定比：0.324（过）",
                             "安检：内存安检未报非法访问", "四门同过",
                             "摘要写出次数：1", "轮次：#3"),
               must_not_contain=("裁决：红", "整包通过"))
    c1 = counters(page)
    # 安全段自身：1 次求解 + 1 次净化安检 + 1 次写出；四演练各跑一次求解二进制
    # （其中 asan_clean 走 ASAN 构建并另增 1 次安检计数），故增量与 PATH2 同形。
    expect_deltas("PATH3", c0, c1, {"求解次数": 5, "安检次数": 2, "演练次数": 4,
                                    "摘要写出次数": 1})
    return {"start": c0, "end": c1}


def main() -> int:
    console_errors: list[str] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"])
        ctx = browser.new_context(viewport={"width": 1680, "height": 1050}, locale="zh-CN")
        page = ctx.new_page()
        page.on("console", lambda m: console_errors.append(
            f"{m.type}: {m.text[:300]}") if m.type == "error" else None)
        page.on("pageerror", lambda e: console_errors.append(f"PAGEERROR: {e}"))

        def _on_response(resp) -> None:
            try:
                if "/api/" in resp.url and resp.status >= 500:
                    server_errors.append(f"{resp.status} {resp.request.method} {resp.url}")
            except Exception:  # noqa: BLE001
                pass

        page.on("response", _on_response)
        p1 = run_path1(page)
        p2 = run_path2(page)
        p3 = run_path3(page)
        browser.close()

    for e in console_errors:
        if "favicon" not in e:
            findings.append(f"[BROWSER-CONSOLE] {e}")
    for e in server_errors:
        findings.append(f"[API-5XX] {e}")

    report = {
        "stamp": STAMP, "ui": UI, "api": API, "version": "v3-full-progression",
        "path_counters": {"PATH1": p1, "PATH2": p2, "PATH3": p3},
        "checkpoint_count": len(records),
        "findings": findings,
        "records": records,
        "console_errors": console_errors,
        "server_errors": server_errors,
    }
    rp = OUT / f"UI-VERIFY-REPORT-{STAMP}.json"
    rp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md = [f"# UI 页面级校验报告 v3（确定性同步 · 三路径完整计数推进）{STAMP}", "",
          f"- 检查点 {len(records)} 个；发现问题 {len(findings)} 条",
          f"- PATH1 计数 {p1['start']} -> {p1['end']}",
          f"- PATH2 计数 {p2['start']} -> {p2['end']}",
          f"- PATH3 计数 {p3['start']} -> {p3['end']}", ""]
    for r in records:
        md.append(f"## {r['name']}")
        md.append(f"- 逐字一致: {r['page_api_exact']}（连续读数 {r['stable_reads']}）；"
                  f"API 裁决: {r['api_verdict']}；徽章: `{r['badge']['text']}` "
                  f"class=`{r['badge']['class']}`")
        md.append(f"- CFL 灯: {r['cfl_meter']['lamp_text']} ({r['cfl_meter']['lamp_class']}) "
                  f"值={r['cfl_meter']['value']}；弦床 path={r['bed']['path_len']} "
                  f"tiles={r['bed']['tiles']}")
        md.append(f"- 状态: {r['status']}")
        if r["must_contain"] or r["must_not_contain"]:
            md.append(f"- 内容断言: 含 {r['must_contain']}；不含 {r['must_not_contain']}")
        md.append("")
    if findings:
        md += ["## 问题", ""] + [f"- {f}" for f in findings]
    (OUT / "LATEST-UI-REPORT.md").write_text("\n".join(md), encoding="utf-8")
    (OUT / "LATEST-UI-REPORT.json").write_text(rp.read_text(encoding="utf-8"), encoding="utf-8")
    print("\n========== UI FINDINGS ==========")
    for f in findings:
        print(f)
    if not findings:
        print(f"UI AUDIT CLEAN v3: {len(records)} 检查点逐字一致、徽章/灯态/裁决同口径、"
              "三路径求解/安检/演练计数均严格上升且增量精确、"
              "PATH2 安检后态+终态写出(本轮次数=1)、"
              "PATH3 安全绿及四演练（含烫手红演练）不串色均已捕获")
    print("report:", rp)
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
