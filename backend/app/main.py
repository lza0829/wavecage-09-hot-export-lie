# -*- coding: utf-8 -*-
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .catalog import CASES, DRILLS
from .verdict import adjudicate
from .workspace import WaveWorkspace

ROOT = Path(
    os.environ.get("弦笼目录")
    or os.environ.get("WAVECAGE_ROOT")
    or str(Path(__file__).resolve().parents[2])
)
SOLVE_MS_LIMIT = float(os.environ.get("求解耗时上限毫秒") or 15000)
ASAN_MS_LIMIT = float(os.environ.get("安检耗时上限毫秒") or 30000)

app = FastAPI(title="弦笼")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

ws = WaveWorkspace(ROOT)

CASE_IDS = {c["编号"] for c in CASES}
DRILL_IDS = {d["编号"] for d in DRILLS}


class CaseBody(BaseModel):
    编号: str = Field(min_length=1)


class DrillBody(BaseModel):
    编号: str = Field(min_length=1)


class SummaryBody(BaseModel):
    编号: str | None = None


def _counters() -> dict[str, int]:
    return {
        "求解次数": ws.stats.solve_count,
        "安检次数": ws.stats.asan_count,
        "演练次数": ws.stats.drill_count,
        "摘要写出次数": ws.stats.summary_writes,
    }


def _gates(solve: dict[str, Any] | None, asan: dict[str, Any] | None) -> dict[str, Any]:
    """Build the right gate column for ONE anchored round (explicit pair)."""
    s = solve or {}
    a = asan or None
    solve_ms = float(s.get("耗时毫秒") or 0)
    asan_ms = float((a or {}).get("耗时毫秒") or 0) if a else 0.0
    asan_clean = (a or {}).get("安检净")
    solve_fault = bool(s.get("进程异常"))
    return {
        "进程异常": {
            "通过": not solve_fault,
            "实际": "异常" if solve_fault else "正常",
            "上限": 0,
            "说明": "求解/安检不得异常退出",
        },
        "稳定比": {
            "通过": bool(s.get("稳定比通过")),
            "实际": s.get("稳定比"),
            "上限": 1.0,
            "说明": "稳定比须落在门内",
        },
        "能量漂移": {
            "通过": bool(s.get("能量通过")),
            "实际": s.get("能量漂移"),
            "说明": "能量漂移须落在门内",
        },
        "对照误差": {
            "通过": bool(s.get("对照通过")),
            "实际": s.get("最大对照误差"),
            "说明": "与参考解最大误差须落在门内",
        },
        "求解耗时": {
            "通过": (solve_ms <= SOLVE_MS_LIMIT) if s else False,
            "实际毫秒": round(solve_ms, 2),
            "上限毫秒": SOLVE_MS_LIMIT,
            "说明": "单次求解耗时",
        },
        "内存安检": {
            "通过": bool(asan_clean) if asan_clean is not None else False,
            "实际": "净" if asan_clean else ("未跑" if asan_clean is None else "红"),
            "说明": "净化编译下不得非法访问",
        },
        "安检耗时": {
            "通过": (asan_ms <= ASAN_MS_LIMIT) if a else False,
            "实际毫秒": round(asan_ms, 2) if a else None,
            "上限毫秒": ASAN_MS_LIMIT,
            "说明": "单次安检耗时",
        },
    }


def _round_payload(rec: dict[str, Any] | None) -> dict[str, Any] | None:
    if rec is None:
        return None
    return {
        "序号": rec.get("seq"),
        "工况编号": rec.get("case_id"),
        "标题": rec.get("title"),
        "写出次数": int(rec.get("write_count") or 0),
        "开始时刻": rec.get("started_at"),
        "更新时刻": rec.get("updated_at"),
    }


@app.on_event("startup")
def _startup() -> None:
    ws.ensure_builds()


@app.get("/api/health")
def health():
    return {"状态": "正常", "服务": "弦笼"}


@app.get("/api/status")
def status():
    tools = ws.tool_status()
    rec = ws.current_round
    return {
        "求解次数": ws.stats.solve_count,
        "安检次数": ws.stats.asan_count,
        "演练次数": ws.stats.drill_count,
        "摘要写出次数": ws.stats.summary_writes,
        "进程异常": ws.stats.process_faults,
        "工况数": len(CASES),
        "编译器就绪": tools["编译器"],
        "构建器就绪": tools["构建器"],
        "普通二进制就绪": tools["普通二进制"],
        "净化二进制就绪": tools["净化二进制"],
        "当前轮次": int(rec["seq"]) if rec else 0,
        "当前工况": rec.get("case_id") if rec else None,
        "当前工况标题": rec.get("title") if rec else None,
        "当前轮写出次数": int(rec.get("write_count") or 0) if rec else 0,
        "说明": "弦笼实验台运行中。左侧弦册选工况，中间弦床看轮廓，右侧闸列看裁决，底栏跑演练与摘要。",
    }


@app.get("/api/catalog")
def catalog():
    return {"工况": CASES, "演练": DRILLS}


@app.post("/api/solve")
def solve(body: CaseBody):
    if body.编号 not in CASE_IDS:
        raise HTTPException(400, "未知工况")
    r = ws.advance_round(body.编号, SOLVE_MS_LIMIT)
    rec = ws.current_round
    verdict = adjudicate(r, None, SOLVE_MS_LIMIT, ASAN_MS_LIMIT)
    return {
        "结果": r,
        "门闩": _gates(r, None),
        "裁决": verdict,
        "轮次": _round_payload(rec),
        "班次": _counters(),
    }


@app.post("/api/asan")
def asan(body: CaseBody):
    if body.编号 not in CASE_IDS:
        raise HTTPException(400, "未知工况")
    a = ws.asan_run(body.编号, ASAN_MS_LIMIT)
    rec = ws.attach_asan(body.编号, a)
    # 门闩与裁决一律取被安检所挂接的那一轮（同工况当前轮），绝不读取旁侧演练槽。
    solve_r = rec.get("solve") if rec is not None else ws._last_solve
    verdict = adjudicate(solve_r, a, SOLVE_MS_LIMIT, ASAN_MS_LIMIT) if solve_r else \
        adjudicate(None, a, SOLVE_MS_LIMIT, ASAN_MS_LIMIT)
    return {
        "结果": a,
        "门闩": _gates(solve_r, a),
        "裁决": verdict,
        "轮次": _round_payload(rec),
        "班次": _counters(),
    }


@app.post("/api/drill")
def drill(body: DrillBody):
    d = next((x for x in DRILLS if x["编号"] == body.编号), None)
    if not d:
        raise HTTPException(400, "未知演练")
    case_id = d["工况"]
    # 演练在隔离工况上执行：计数照增，但不移动当前轮锚点、不覆写底栏轮次。
    solve_r, asan_r = ws.run_drill_case(
        case_id, SOLVE_MS_LIMIT, ASAN_MS_LIMIT, bool(d.get("要安检"))
    )
    ws.stats.drill_count += 1

    checks: list[dict[str, Any]] = []
    if "期望总通过" in d:
        checks.append(("总通过", bool(solve_r.get("总通过")) == bool(d["期望总通过"])))
    if d.get("期望稳定比红"):
        checks.append(("稳定比红", not bool(solve_r.get("稳定比通过"))))
    if "期望安检净" in d and asan_r is not None:
        checks.append(("安检净", bool(asan_r.get("安检净")) == bool(d["期望安检净"])))
    passed = all(ok for _, ok in checks) if checks else bool(solve_r.get("总通过"))

    verdict = adjudicate(solve_r, asan_r, SOLVE_MS_LIMIT, ASAN_MS_LIMIT)
    ws.record_drill(d, passed, [{"项": k, "通过": v} for k, v in checks],
                     solve_r, asan_r, verdict)
    anchor = ws.current_round
    return {
        "演练": d,
        "求解": solve_r,
        "安检": asan_r,
        "核对": [{"项": k, "通过": v} for k, v in checks],
        "演练通过": passed,
        "裁决": verdict,
        "口径": {
            "结论": verdict["结论"],
            "稳定比红": verdict["稳定比红"],
            "红闸": verdict["红闸"],
            "依据": verdict["依据"],
        },
        "门闩": _gates(solve_r, asan_r),
        "锚点轮次": int(anchor["seq"]) if anchor else 0,
        "锚点工况": anchor.get("case_id") if anchor else None,
        "班次": _counters(),
    }


@app.get("/api/drill/history")
def drill_history():
    return {"演练记录": ws.drill_history, "台账": str(ws.ledger_path)}


@app.get("/api/last")
def last():
    """当前锚定轮的完整视图：闸列、弦床、安检与裁决同属一轮。"""
    rec = ws.current_round
    if rec is not None:
        s = rec.get("solve")
        a = rec.get("asan")
        verdict = adjudicate(s, a, SOLVE_MS_LIMIT, ASAN_MS_LIMIT)
        return {
            "最近求解": s,
            "最近安检": a,
            "门闩": _gates(s, a),
            "裁决": verdict,
            "轮次": _round_payload(rec),
            "班次": _counters(),
        }
    verdict = adjudicate(ws._last_solve, ws._last_asan, SOLVE_MS_LIMIT, ASAN_MS_LIMIT)
    return {
        "最近求解": ws._last_solve,
        "最近安检": ws._last_asan,
        "门闩": _gates(ws._last_solve, ws._last_asan),
        "裁决": verdict,
        "轮次": None,
        "班次": _counters(),
    }


@app.get("/api/export")
def export(编号: str | None = None):
    """页面底栏与取证共用的唯一导出文本（当前锚定轮或显式指定工况轮）。"""
    return ws.export_view(编号)


@app.post("/api/summary/write")
def write_summary(body: SummaryBody | None = None):
    """显式“写出弦况摘要”：本轮写出次数 +1，返回与 GET /api/export 同构的全文。"""
    case_id = body.编号 if body is not None else None
    if case_id is not None and case_id not in CASE_IDS:
        raise HTTPException(400, "未知工况")
    return ws.write_summary(case_id)
