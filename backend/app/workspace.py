# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any


@dataclass
class Stats:
    solve_count: int = 0
    asan_count: int = 0
    drill_count: int = 0
    summary_writes: int = 0
    process_faults: int = 0
    last_solve_ms: float = 0.0
    last_asan_ms: float = 0.0


def _now_iso() -> str:
    return datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %z")


def _exc_tail(value: Any, limit: int = 2000) -> str:
    """从 TimeoutExpired 的 stdout/stderr（text=True 下仍可能是 bytes 残片）取尾部文本。"""
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")[-limit:]
    return str(value)[-limit:]


@dataclass
class WaveWorkspace:
    root: Path
    stats: Stats = field(default_factory=Stats)
    _last_solve: dict[str, Any] | None = None
    _last_asan: dict[str, Any] | None = None
    _bin_normal: Path | None = None
    _bin_asan: Path | None = None

    def __post_init__(self) -> None:
        self.root = Path(self.root)
        self.data = self.root / "data-run"
        self.data.mkdir(parents=True, exist_ok=True)
        self.cpp = self.root / "cpp"
        self.build_n = self.cpp / "build-normal"
        self.build_a = self.cpp / "build-asan"
        # 轮次锚定：底栏摘要/闸列/弦床只跟随“当前轮次”（显式推进求解建立），
        # 旁侧演练自带工况结果，不得覆写当前轮次的裁决。
        self.current_round: dict[str, Any] | None = None
        self.rounds: dict[str, dict[str, Any]] = {}
        self.round_seq = 0
        self.drill_history: list[dict[str, Any]] = []
        # 构建只在启动/缺失时执行一次；/api/status 不得反复触发 cmake。
        self._build_lock = threading.Lock()
        self._build_cache: dict[str, bool] | None = None
        self.ledger_path = self.data / "rounds.jsonl"

    def _append_ledger(self, record: dict[str, Any]) -> None:
        """Append-only round ledger; a red anomaly record is never smoothed."""
        try:
            record = {"ts": _now_iso(), **record}
            with self.ledger_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError:
            pass

    def ensure_builds(self, force: bool = False) -> dict[str, bool]:
        with self._build_lock:
            if not force and self._build_cache is not None:
                # 二进制若被外部删除则重建
                if (self._bin_normal is None or self._bin_normal.exists()) and (
                    self._bin_asan is None or self._bin_asan.exists()
                ):
                    return dict(self._build_cache)
            ok_n = self._cmake_build(self.build_n, asan=False)
            ok_a = self._cmake_build(self.build_a, asan=True)
            self._bin_normal = self.build_n / "wavecage_run"
            self._bin_asan = self.build_a / "wavecage_run"
            self._build_cache = {"普通编译": ok_n, "净化编译": ok_a}
            return dict(self._build_cache)

    def _cmake_build(self, build_dir: Path, asan: bool) -> bool:
        build_dir.mkdir(parents=True, exist_ok=True)
        bin_path = build_dir / "wavecage_run"
        if bin_path.exists() and bin_path.stat().st_mtime >= (self.cpp / "CMakeLists.txt").stat().st_mtime:
            # still rebuild if any src newer — simple always configure once
            pass
        cmake = [
            "cmake",
            "-S",
            str(self.cpp),
            "-B",
            str(build_dir),
            f"-DWAVECAGE_ASAN={'ON' if asan else 'OFF'}",
        ]
        r1 = subprocess.run(cmake, capture_output=True, text=True)
        if r1.returncode != 0:
            return False
        r2 = subprocess.run(
            ["cmake", "--build", str(build_dir), "-j"],
            capture_output=True,
            text=True,
        )
        return r2.returncode == 0 and bin_path.exists()

    def tool_status(self) -> dict[str, bool]:
        gpp = subprocess.run(["g++", "--version"], capture_output=True, text=True)
        cmake = subprocess.run(["cmake", "--version"], capture_output=True, text=True)
        built = self.ensure_builds()
        return {
            "编译器": gpp.returncode == 0,
            "构建器": cmake.returncode == 0,
            "普通二进制": built["普通编译"],
            "净化二进制": built["净化编译"],
        }

    def _parse_kv(self, text: str) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for line in text.splitlines():
            if "=" not in line:
                continue
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
        disp = out.get("位移表", "")
        samples: list[dict[str, Any]] = []
        if disp:
            vals = [float(x) for x in disp.split(",") if x != ""]
            # sample up to 24 points evenly
            n = len(vals)
            step = max(1, n // 24)
            for i in range(0, n, step):
                samples.append({"序号": i, "位移": round(vals[i], 8)})
        yes = lambda s: s == "是"
        return {
            "工况编号": out.get("工况编号", ""),
            "工况标题": out.get("工况标题", ""),
            "总通过": yes(out.get("总通过", "否")),
            "空间步": float(out.get("空间步") or 0),
            "时间步": float(out.get("时间步") or 0),
            "稳定比": float(out.get("稳定比") or 0),
            "稳定比通过": yes(out.get("稳定比通过", "否")),
            "初能量": float(out.get("初能量") or 0),
            "末能量": float(out.get("末能量") or 0),
            "能量漂移": float(out.get("能量漂移") or 0),
            "能量通过": yes(out.get("能量通过", "否")),
            "最大对照误差": float(out.get("最大对照误差") or 0),
            "二范对照误差": float(out.get("二范对照误差") or 0),
            "对照通过": yes(out.get("对照通过", "否")),
            "耗时毫秒": float(out.get("耗时毫秒") or 0),
            "耗时通过": yes(out.get("耗时通过", "否")),
            "净化编译": yes(out.get("净化编译", "否")),
            "越界写": yes(out.get("越界写", "否")),
            "格点数": int(float(out.get("格点数") or 0)),
            "摘要": out.get("摘要", ""),
            "位移抽样": samples,
            "原始退出码": None,
        }

    def _run_bin(self, asan: bool, case_id: str, time_limit_ms: float) -> dict[str, Any]:
        self.ensure_builds()
        bin_path = self._bin_asan if asan else self._bin_normal
        assert bin_path is not None
        env = os.environ.copy()
        if asan:
            env["ASAN_OPTIONS"] = "halt_on_error=1:abort_on_error=1:detect_leaks=0"
        argv = [
            str(bin_path),
            "--case",
            case_id,
            "--format",
            "kv",
            "--time-limit-ms",
            str(time_limit_ms),
        ]
        # 看门狗只防真正死锁。共享高负载主机上（内存换页 / 9p D 态）偶发一次性
        # 调度停顿，会让平时 0.1~0.5s 的二进制超过看门狗；对超时/启动失败做一次
        # 同参重试。耗时合规仍以“成功那次”的真实毫秒对照 15s/30s 门限裁决，
        # 重试不改变 KV 解析、闸列与摘要口径；仅最终失败才计 process_faults。
        guard_s = max(20.0, time_limit_ms / 1000.0 + 15.0)
        proc: subprocess.CompletedProcess[str] | None = None
        timeout_diag = ""
        attempts = 0
        t0 = time.perf_counter()
        for attempt in range(2):
            attempts = attempt + 1
            t0 = time.perf_counter()
            try:
                proc = subprocess.run(
                    argv, capture_output=True, text=True, env=env, timeout=guard_s)
                break
            except subprocess.TimeoutExpired as exc:
                timeout_diag = (_exc_tail(exc.stdout) + _exc_tail(exc.stderr))[-2000:]
                if attempt == 0:
                    time.sleep(1.0)
                    continue
                self.stats.process_faults += 1
                return {
                    "总通过": False,
                    "摘要": "求解超时（看门狗，已重试）",
                    "耗时毫秒": (time.perf_counter() - t0) * 1000,
                    "稳定比通过": False,
                    "能量通过": False,
                    "对照通过": False,
                    "耗时通过": False,
                    "安检净": False if asan else None,
                    "进程异常": True,
                    "超时诊断": timeout_diag,
                    "子进程重试次数": 1,
                    "位移抽样": [],
                }
            except OSError:
                if attempt == 0:
                    time.sleep(1.0)
                    continue
                self.stats.process_faults += 1
                return {
                    "总通过": False,
                    "摘要": "进程未能启动（已重试）",
                    "耗时毫秒": (time.perf_counter() - t0) * 1000,
                    "稳定比通过": False,
                    "能量通过": False,
                    "对照通过": False,
                    "耗时通过": False,
                    "安检净": False if asan else None,
                    "进程异常": True,
                    "子进程重试次数": 1,
                    "位移抽样": [],
                }
        assert proc is not None

        ms = (time.perf_counter() - t0) * 1000
        text = (proc.stdout or "") + "\n" + (proc.stderr or "")
        asan_hit = bool(
            re.search(r"ERROR: AddressSanitizer|AddressSanitizer:", text)
            or proc.returncode in (66, 1)
            and asan
            and "AddressSanitizer" in text
        )
        # OOB drill: asan should catch
        if asan and ("AddressSanitizer" in text or proc.returncode < 0):
            asan_hit = True

        parsed = self._parse_kv(proc.stdout or "")
        parsed["耗时毫秒"] = round(ms, 3)
        parsed["原始退出码"] = proc.returncode
        if attempts > 1:
            parsed["子进程重试次数"] = attempts - 1
        parsed["进程异常"] = proc.returncode < 0
        if parsed["进程异常"]:
            self.stats.process_faults += 1

        if asan:
            # clean means no asan report and process not aborted by asan
            clean = (not asan_hit) and proc.returncode >= 0 and "AddressSanitizer" not in text
            # for oob case, clean should be False
            if "越界写" in (proc.stdout or "") and "越界写=是" in (proc.stdout or ""):
                # if asan didn't fire (unlikely with -fsanitize), still mark unclean when oob flag set and returncode!=0
                if asan_hit or proc.returncode != 0:
                    clean = False
            parsed["安检净"] = clean
            parsed["安检说明"] = "内存安检未报非法访问" if clean else "内存安检发现异常或进程非正常结束"
            if asan_hit:
                parsed["总通过"] = False
                parsed["摘要"] = (parsed.get("摘要") or "") + "；安检红"
        else:
            parsed["安检净"] = None
            parsed["安检说明"] = "本次为普通编译，未跑净化安检"

        return parsed

    def solve(self, case_id: str, time_limit_ms: float) -> dict[str, Any]:
        r = self._run_bin(False, case_id, time_limit_ms)
        self.stats.solve_count += 1
        self.stats.last_solve_ms = float(r.get("耗时毫秒") or 0)
        self._last_solve = r
        return r

    def asan_run(self, case_id: str, time_limit_ms: float) -> dict[str, Any]:
        r = self._run_bin(True, case_id, time_limit_ms)
        self.stats.asan_count += 1
        self.stats.last_asan_ms = float(r.get("耗时毫秒") or 0)
        self._last_asan = r
        return r

    # —— 轮次锚定与摘要写出（wavecage-09） ——

    def advance_round(self, case_id: str, time_limit_ms: float) -> dict[str, Any]:
        """Explicit 推进求解：建立/切换当前轮次，新轮次的安检结果清空。"""
        r = self.solve(case_id, time_limit_ms)
        self.round_seq += 1
        rec: dict[str, Any] = {
            "seq": self.round_seq,
            "case_id": case_id,
            "title": r.get("工况标题") or case_id,
            "solve": r,
            "asan": None,
            "write_count": 0,
            "started_at": _now_iso(),
            "updated_at": _now_iso(),
        }
        self.rounds[case_id] = rec
        self.current_round = rec
        self._append_ledger({
            "kind": "round_solve", "seq": self.round_seq, "case_id": case_id,
            "title": rec["title"], "cfl": r.get("稳定比"),
            "cfl_pass": r.get("稳定比通过"), "overall": r.get("总通过"),
            "summary": r.get("摘要"),
        })
        return r

    def attach_asan(self, case_id: str, a: dict[str, Any]) -> dict[str, Any] | None:
        """把净化安检结果挂到同工况轮次；旁侧演练不走这里，故不会串轮。"""
        target: dict[str, Any] | None = None
        if self.current_round is not None and self.current_round.get("case_id") == case_id:
            target = self.current_round
        elif case_id in self.rounds:
            target = self.rounds[case_id]
        if target is not None:
            target["asan"] = a
            target["updated_at"] = _now_iso()
            self.current_round = target
            self._append_ledger({
                "kind": "round_asan", "seq": target.get("seq"), "case_id": case_id,
                "安检净": a.get("安检净"), "耗时毫秒": a.get("耗时毫秒"),
                "说明": a.get("安检说明"),
            })
        return target

    def run_drill_case(
        self, case_id: str, solve_limit_ms: float, asan_limit_ms: float, need_asan: bool
    ) -> tuple[dict[str, Any], dict[str, Any] | None]:
        """演练专用执行：计数照增，但不覆写当前轮次锚点与最近槽。"""
        solve_r = self._run_bin(False, case_id, solve_limit_ms)
        self.stats.solve_count += 1
        self.stats.last_solve_ms = float(solve_r.get("耗时毫秒") or 0)
        asan_r: dict[str, Any] | None = None
        if need_asan:
            asan_r = self._run_bin(True, case_id, asan_limit_ms)
            self.stats.asan_count += 1
            self.stats.last_asan_ms = float(asan_r.get("耗时毫秒") or 0)
        return solve_r, asan_r

    def record_drill(self, drill: dict[str, Any], passed: bool, checks: list[dict[str, Any]],
                     solve_r: dict[str, Any], asan_r: dict[str, Any] | None,
                     verdict: dict[str, Any]) -> dict[str, Any]:
        rec = {
            "ts": _now_iso(),
            "编号": drill.get("编号"),
            "标题": drill.get("标题"),
            "工况": drill.get("工况"),
            "演练通过": passed,
            "核对": checks,
            "裁决": verdict.get("结论"),
            "稳定比红": verdict.get("稳定比红"),
            "求解摘要": solve_r.get("摘要"),
            "安检净": (asan_r or {}).get("安检净") if asan_r else None,
        }
        self.drill_history.append(rec)
        self._append_ledger({"kind": "drill", **rec})
        return rec

    def target_round(self, case_id: str | None = None) -> dict[str, Any] | None:
        if case_id:
            return self.rounds.get(case_id) or self.current_round
        return self.current_round

    def export_view(self, case_id: str | None = None) -> dict[str, Any]:
        from .verdict import render_export

        rec = self.target_round(case_id)
        if rec is not None:
            text, lines, verdict = render_export(
                solve=rec.get("solve"), asan=rec.get("asan"),
                write_count=int(rec.get("write_count") or 0), round_seq=int(rec.get("seq") or 0),
                solve_count=self.stats.solve_count, asan_count=self.stats.asan_count,
                drill_count=self.stats.drill_count,
            )
            return {
                "文本": text, "行": lines, "裁决": verdict,
                "写出次数": int(rec.get("write_count") or 0),
                "轮次序号": int(rec.get("seq") or 0),
                "工况编号": rec.get("case_id"),
            }
        text, lines, verdict = render_export(
            solve=None, asan=None, write_count=0, round_seq=0,
            solve_count=self.stats.solve_count, asan_count=self.stats.asan_count,
            drill_count=self.stats.drill_count,
        )
        return {"文本": text, "行": lines, "裁决": verdict, "写出次数": 0,
                "轮次序号": 0, "工况编号": None}

    def write_summary(self, case_id: str | None = None) -> dict[str, Any]:
        """“写出弦况摘要”：写出次数 +1（全局与本轮各记一次），返回当轮导出全文。"""
        self.stats.summary_writes += 1
        rec = self.target_round(case_id)
        if rec is not None:
            rec["write_count"] = int(rec.get("write_count") or 0) + 1
            rec["updated_at"] = _now_iso()
        view = self.export_view(case_id)
        self._append_ledger({
            "kind": "summary_write",
            "writes_total": self.stats.summary_writes,
            "round_seq": view.get("轮次序号"),
            "case_id": view.get("工况编号"),
            "写出次数": view.get("写出次数"),
            "裁决": (view.get("裁决") or {}).get("结论"),
        })
        return view
