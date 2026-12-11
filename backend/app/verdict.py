# -*- coding: utf-8 -*-
"""弦况摘要裁决的唯一权威来源。

规定（wavecage-09）：底栏摘要输出的通过/否定性必须严格紧跟右侧闸列的
稳定比门。稳定比处于红态时，摘要裁决一律为红，且文本中绝不允许出现
“整包通过/四门同过”之类的整包通过结论；安全弦工况下各闸同绿时，摘要
必须与闸列同步呈绿。内存安检未跑视为中性（灰），不得误判为红闸。
"""
from __future__ import annotations

from typing import Any

RED = "红"
GREEN = "绿"
IDLE = "未启"


def adjudicate(
    solve: dict[str, Any] | None,
    asan: dict[str, Any] | None = None,
    solve_limit_ms: float = 15000.0,
    asan_limit_ms: float = 30000.0,
) -> dict[str, Any]:
    """Return the authoritative round verdict for one anchored round."""
    if not solve:
        return {
            "结论": IDLE,
            "依据": "本轮尚未推进求解",
            "稳定比红": False,
            "红闸": [],
            "可写整包通过": False,
            "闸": {},
        }

    cfl_ok = bool(solve.get("稳定比通过"))
    energy_ok = bool(solve.get("能量通过"))
    error_ok = bool(solve.get("对照通过"))
    solve_ms = float(solve.get("耗时毫秒") or 0.0)
    time_ok = solve_ms <= solve_limit_ms

    gates: dict[str, dict[str, Any]] = {
        "稳定比": {"通过": cfl_ok, "实际": solve.get("稳定比"), "上限": 1.0},
        "能量漂移": {"通过": energy_ok, "实际": solve.get("能量漂移")},
        "对照误差": {"通过": error_ok, "实际": solve.get("最大对照误差")},
        "求解耗时": {"通过": time_ok, "实际毫秒": round(solve_ms, 2), "上限毫秒": solve_limit_ms},
    }

    memory_state: str | None = None
    if asan is not None:
        clean = bool(asan.get("安检净"))
        asan_ms = float(asan.get("耗时毫秒") or 0.0)
        memory_state = "净" if clean else "红"
        gates["内存安检"] = {"通过": clean, "实际": memory_state}
        gates["安检耗时"] = {"通过": asan_ms <= asan_limit_ms, "实际毫秒": round(asan_ms, 2),
                             "上限毫秒": asan_limit_ms}

    # 稳定比是头条裁决的决定性否决闸：它红，摘要就必须红，绝不整包通过。
    if not cfl_ok:
        reds = ["稳定比"]
        if not energy_ok:
            reds.append("能量漂移")
        if not error_ok:
            reds.append("对照误差")
        if not time_ok:
            reds.append("求解耗时")
        if asan is not None and not bool(asan.get("安检净")):
            reds.append("内存安检")
        return {
            "结论": RED,
            "依据": f"闸列稳定比 {solve.get('稳定比')} 超出门限（红态），摘要必须否定",
            "稳定比红": True,
            "红闸": reds,
            "可写整包通过": False,
            "闸": gates,
        }

    # 稳定比在门内：其余已跑闸任一为红，则本轮仍为红（但不是稳定比红）。
    reds: list[str] = []
    if not energy_ok:
        reds.append("能量漂移")
    if not error_ok:
        reds.append("对照误差")
    if not time_ok:
        reds.append("求解耗时")
    if asan is not None and not bool(asan.get("安检净")):
        reds.append("内存安检")
    if reds:
        return {
            "结论": RED,
            "依据": f"稳定比在门内，但未齐闸：{'、'.join(reds)}",
            "稳定比红": False,
            "红闸": reds,
            "可写整包通过": False,
            "闸": gates,
        }

    return {
        "结论": GREEN,
        "依据": "稳定比在门内，已跑各闸同绿，摘要与闸列同步呈绿",
        "稳定比红": False,
        "红闸": [],
        "可写整包通过": True,
        "闸": gates,
    }


def render_export(
    *,
    solve: dict[str, Any] | None,
    asan: dict[str, Any] | None,
    write_count: int,
    round_seq: int,
    solve_count: int,
    asan_count: int,
    drill_count: int,
    solve_limit_ms: float = 15000.0,
    asan_limit_ms: float = 30000.0,
) -> tuple[str, list[str], dict[str, Any]]:
    """Render the canonical bottom-bar export text for one anchored round.

    The returned text is the exact string the page footer must show and the
    exact ``文本`` field returned by ``GET /api/export`` /
    ``POST /api/summary/write``.
    """
    verdict = adjudicate(solve, asan, solve_limit_ms, asan_limit_ms)
    counters = f"求解次数：{solve_count}；安检次数：{asan_count}；演练次数：{drill_count}"

    if not solve:
        lines = [
            "弦况摘要",
            "工况：（尚未推进求解）",
            f"裁决：{verdict['结论']}（{verdict['依据']}）",
            "总通过：否",
            "稳定比：—（未跑）",
            "能量漂移：—（未跑）",
            "最大对照误差：—（未跑）",
            "安检：未跑",
            "摘要：",
            f"摘要写出次数：{write_count}",
            f"轮次：#{round_seq or 0}",
            counters,
        ]
        return "\n".join(lines), lines, verdict

    lines = [
        "弦况摘要",
        f"工况：{solve.get('工况标题') or solve.get('工况编号') or ''}",
        f"裁决：{verdict['结论']}（{verdict['依据']}）",
        f"总通过：{'是' if solve.get('总通过') else '否'}",
        f"稳定比：{solve.get('稳定比')}（{'过' if solve.get('稳定比通过') else '红'}）",
        f"能量漂移：{solve.get('能量漂移')}（{'过' if solve.get('能量通过') else '红'}）",
        f"最大对照误差：{solve.get('最大对照误差')}（{'过' if solve.get('对照通过') else '红'}）",
    ]

    if asan is not None:
        lines.append(f"安检：{asan.get('安检说明') or ('净' if asan.get('安检净') else '红')}")
    else:
        lines.append("安检：本轮未跑净化安检")

    solver_summary = str(solve.get("摘要") or "")
    if verdict["结论"] == RED and verdict["稳定比红"]:
        # 双保险：即使底层摘要缺了红态措辞，导出层也绝不输出整包通过。
        if "稳定比红" not in solver_summary:
            solver_summary = f"{solver_summary}；稳定比红，整包不通过"
        if "同过" in solver_summary or "整包通过" in solver_summary:
            solver_summary = solver_summary.replace("四门同过", "未齐（稳定比红）")
    lines.append(f"摘要：{solver_summary}")
    lines.append(f"摘要写出次数：{write_count}")
    lines.append(f"轮次：#{round_seq}")
    lines.append(counters)
    return "\n".join(lines), lines, verdict
