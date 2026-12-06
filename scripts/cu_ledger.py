#!/usr/bin/env python3
"""Append-only JSONL Compute-Unit (CU) ledger and idle/eviction stoploss summarizer.

Pure Python standard library CLI + importable module:
- ``append``: validate status (``running|idle|hold|reclaimed|stopped|grab_failed_503``)
  and atomically append a compact JSON line to ``.research/cu_ledger.jsonl``.
- ``summary``: compute total CU consumed, per-account ``503`` failures,
  ``IDLE_HOLD_STOPLOSS_ALERT`` when consecutive ``idle``/``hold`` exceeds 10 min,
  ``PRE_EVICTION_DRAIN`` when ``vm_uptime_h >= 21.5``, and optional ``--render-md``.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None  # type: ignore[assignment]

DEFAULT_LEDGER_PATH = ".research/cu_ledger.jsonl"
DEFAULT_IDLE_STOPLOSS_MIN = 10.0
DEFAULT_EVICTION_UPTIME_H = 21.5
VALID_STATUSES = frozenset(
    {"running", "idle", "hold", "reclaimed", "stopped", "grab_failed_503"}
)
IDLE_HOLD_STATUSES = frozenset({"idle", "hold"})
TERMINAL_STATUSES = frozenset({"stopped", "reclaimed"})


def _parse_iso_ts(value: Any) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def _format_utc_iso(ts_val: str | None) -> tuple[str, float]:
    if ts_val is not None:
        parsed = _parse_iso_ts(ts_val)
        if parsed is None:
            raise ValueError(f"Invalid ISO-8601 timestamp: {ts_val!r}")
        dt = datetime.fromtimestamp(parsed, tz=timezone.utc)
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ"), parsed
    now_dt = datetime.now(timezone.utc)
    return now_dt.strftime("%Y-%m-%dT%H:%M:%SZ"), now_dt.timestamp()


def _validate_finite_float(
    value: float | None, name: str, *, allow_negative: bool = False
) -> float | None:
    if value is None:
        return None
    val = float(value)
    if not math.isfinite(val):
        raise ValueError(f"{name} must be a finite number, got {value!r}")
    if not allow_negative and val < 0:
        raise ValueError(f"{name} must be non-negative, got {value!r}")
    return val


def append_entry(
    ledger_path: Path | str = DEFAULT_LEDGER_PATH,
    *,
    account: str,
    gpu: str,
    status: str,
    task: str = "",
    cu_delta: float | None = None,
    cu_remaining: float | None = None,
    vm_uptime_h: float | None = None,
    commit_sha: str = "",
    note: str = "",
    timestamp: str | None = None,
) -> dict[str, Any]:
    """Validate and atomically append a compact JSONL entry to the CU ledger."""
    norm_status = status.strip().lower()
    if norm_status not in VALID_STATUSES:
        raise ValueError(
            f"Invalid status {status!r}; expected one of {sorted(VALID_STATUSES)}"
        )

    iso_ts, _ = _format_utc_iso(timestamp)
    record: dict[str, Any] = {
        "timestamp": iso_ts,
        "account": account.strip(),
        "gpu": gpu.strip(),
        "status": norm_status,
        "task": task.strip(),
        "cu_delta": _validate_finite_float(cu_delta, "cu_delta"),
        "cu_remaining": _validate_finite_float(cu_remaining, "cu_remaining"),
        "vm_uptime_h": _validate_finite_float(vm_uptime_h, "vm_uptime_h"),
        "commit_sha": commit_sha.strip(),
        "note": note.strip(),
    }

    path = Path(ledger_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"

    with path.open("a+", encoding="utf-8") as fh:
        if fcntl is not None:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        try:
            fh.seek(0, os.SEEK_END)
            fh.write(line)
            fh.flush()
            os.fsync(fh.fileno())
        finally:
            if fcntl is not None:
                with contextlib.suppress(OSError):
                    fcntl.flock(fh.fileno(), fcntl.LOCK_UN)

    return {"ok": True, "ledger": str(path), "entry": record}


def _render_markdown(summary: dict[str, Any]) -> str:
    lines = [
        "### CU 台账与风控摘要",
        "",
        f"- 累计记录: `{summary['total_entries']}` 条 | 总消耗 CU: `{summary['total_cu_spent']:.2f}` | `503` 抢卡失败总数: `{summary['total_503_count']}`",
        f"- 告警状态: `{', '.join(summary['alerts']) if summary['alerts'] else 'OK (无告警)'}`",
        "",
        "| 账号 | 累计 CU 消耗 | 最新剩余 CU | `503` 次数 | 当前最高空载/HOLD 时长 (min) | 最新 `vm_uptime_h` |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for acct, info in sorted(summary["by_account"].items()):
        rem = f"{info['latest_cu_remaining']:.2f}" if info["latest_cu_remaining"] is not None else "N/A"
        up = f"{info['max_active_vm_uptime_h']:.2f}" if info["max_active_vm_uptime_h"] is not None else "N/A"
        lines.append(
            f"| `{acct}` | {info['cu_spent']:.2f} | {rem} | {info['count_503']} | {info['max_active_idle_hold_min']:.1f} | {up} |"
        )
    if summary["idle_hold_stoploss_alerts"]:
        lines.append("")
        lines.append(
            "- **IDLE_HOLD_STOPLOSS_ALERT**: "
            + "; ".join(
                f"{a['account']}/{a['gpu']} 已空载 `{a['duration_min']:.1f} min`"
                for a in summary["idle_hold_stoploss_alerts"]
            )
        )
    if summary["pre_eviction_drain_alerts"]:
        lines.append("")
        lines.append(
            "- **PRE_EVICTION_DRAIN**: "
            + "; ".join(
                f"{a['account']}/{a['gpu']} `vm_uptime_h={a['vm_uptime_h']:.2f}h`"
                for a in summary["pre_eviction_drain_alerts"]
            )
        )
    return "\n".join(lines)


def summarize_ledger(
    ledger_path: Path | str = DEFAULT_LEDGER_PATH,
    *,
    idle_stoploss_min: float = DEFAULT_IDLE_STOPLOSS_MIN,
    eviction_uptime_h: float = DEFAULT_EVICTION_UPTIME_H,
    now_ts: float | None = None,
    render_md: bool = False,
) -> dict[str, Any]:
    """Summarize CU spend, 503 counts, idle/hold stoploss alerts, and 21.5h eviction drains."""
    path = Path(ledger_path)
    entries: list[dict[str, Any]] = []
    if path.is_file():
        for lineno, raw_line in enumerate(
            path.read_text(encoding="utf-8").splitlines(), start=1
        ):
            stripped = raw_line.strip()
            if not stripped:
                continue
            try:
                obj = json.loads(stripped)
            except (json.JSONDecodeError, ValueError) as exc:
                raise ValueError(f"Corrupt JSON on line {lineno} of {path}: {exc}") from exc
            if not isinstance(obj, dict):
                raise ValueError(f"Non-object JSON on line {lineno} of {path}")
            entries.append(obj)

    total_cu_spent = 0.0
    total_503 = 0
    by_account: dict[str, dict[str, Any]] = {}
    session_states: dict[tuple[str, str], dict[str, Any]] = {}

    indexed_entries: list[tuple[tuple[int, float, int], dict[str, Any]]] = []
    for idx, entry in enumerate(entries):
        ts_val = _parse_iso_ts(entry.get("timestamp"))
        sort_key = (0 if ts_val is not None else 1, ts_val if ts_val is not None else 0.0, idx)
        indexed_entries.append((sort_key, entry))
    indexed_entries.sort(key=lambda item: item[0])

    for _, entry in indexed_entries:
        account = str(entry.get("account") or "default")
        gpu = str(entry.get("gpu") or "unknown")
        status = str(entry.get("status") or "").strip().lower()
        ts = _parse_iso_ts(entry.get("timestamp"))
        cu_delta = entry.get("cu_delta")
        cu_remaining = entry.get("cu_remaining")
        vm_uptime_h = entry.get("vm_uptime_h")

        acct_stats = by_account.setdefault(
            account,
            {
                "cu_spent": 0.0,
                "latest_cu_remaining": None,
                "count_503": 0,
                "max_active_idle_hold_min": 0.0,
                "max_active_vm_uptime_h": None,
            },
        )

        if isinstance(cu_delta, (int, float)) and not isinstance(cu_delta, bool):
            val = float(cu_delta)
            total_cu_spent += val
            acct_stats["cu_spent"] += val

        if isinstance(cu_remaining, (int, float)) and not isinstance(cu_remaining, bool):
            acct_stats["latest_cu_remaining"] = float(cu_remaining)

        if status == "grab_failed_503":
            total_503 += 1
            acct_stats["count_503"] += 1
            continue

        sess_key = (account, gpu)
        st = session_states.setdefault(
            sess_key,
            {
                "account": account,
                "gpu": gpu,
                "latest_status": status,
                "idle_start_ts": None,
                "idle_end_ts": None,
                "latest_vm_uptime_h": None,
                "historical_streaks_min": [],
            },
        )
        st["latest_status"] = status
        if status in TERMINAL_STATUSES:
            st["latest_vm_uptime_h"] = None
        elif isinstance(vm_uptime_h, (int, float)) and not isinstance(vm_uptime_h, bool):
            st["latest_vm_uptime_h"] = float(vm_uptime_h)

        if status in IDLE_HOLD_STATUSES:
            if ts is not None:
                if st["idle_start_ts"] is None:
                    st["idle_start_ts"] = ts
                st["idle_end_ts"] = ts
        else:
            if st["idle_start_ts"] is not None and st["idle_end_ts"] is not None:
                st["historical_streaks_min"].append(
                    max(0.0, (st["idle_end_ts"] - st["idle_start_ts"]) / 60.0)
                )
            st["idle_start_ts"] = None
            st["idle_end_ts"] = None

    idle_hold_alerts: list[dict[str, Any]] = []
    pre_eviction_alerts: list[dict[str, Any]] = []

    for (_, _), st in sorted(session_states.items()):
        account = st["account"]
        gpu = st["gpu"]
        acct_stats = by_account[account]
        latest_status = st["latest_status"]

        if latest_status in IDLE_HOLD_STATUSES and st["idle_start_ts"] is not None:
            end_ts = st["idle_end_ts"]
            if now_ts is not None and (end_ts is None or now_ts > end_ts):
                end_ts = now_ts
            duration_min = max(0.0, ((end_ts or st["idle_start_ts"]) - st["idle_start_ts"]) / 60.0)
            if duration_min > acct_stats["max_active_idle_hold_min"]:
                acct_stats["max_active_idle_hold_min"] = duration_min
            if duration_min > idle_stoploss_min:
                idle_hold_alerts.append(
                    {
                        "code": "IDLE_HOLD_STOPLOSS_ALERT",
                        "account": account,
                        "gpu": gpu,
                        "status": latest_status,
                        "duration_min": round(duration_min, 2),
                        "threshold_min": idle_stoploss_min,
                    }
                )

        uptime_h = st["latest_vm_uptime_h"]
        if latest_status not in TERMINAL_STATUSES and uptime_h is not None:
            cur_max = acct_stats["max_active_vm_uptime_h"]
            if cur_max is None or uptime_h > cur_max:
                acct_stats["max_active_vm_uptime_h"] = uptime_h
            if uptime_h >= eviction_uptime_h:
                pre_eviction_alerts.append(
                    {
                        "code": "PRE_EVICTION_DRAIN",
                        "account": account,
                        "gpu": gpu,
                        "status": latest_status,
                        "vm_uptime_h": uptime_h,
                        "threshold_h": eviction_uptime_h,
                    }
                )

    alerts: list[str] = []
    if idle_hold_alerts:
        alerts.append("IDLE_HOLD_STOPLOSS_ALERT")
    if pre_eviction_alerts:
        alerts.append("PRE_EVICTION_DRAIN")

    summary: dict[str, Any] = {
        "ok": True,
        "ledger": str(path),
        "total_entries": len(entries),
        "total_cu_spent": round(total_cu_spent, 4),
        "total_503_count": total_503,
        "by_account": by_account,
        "alerts": alerts,
        "idle_hold_stoploss_alerts": idle_hold_alerts,
        "pre_eviction_drain_alerts": pre_eviction_alerts,
    }
    if render_md:
        summary["markdown"] = _render_markdown(summary)
    return summary


def _build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--ledger", default=DEFAULT_LEDGER_PATH, help="JSONL ledger path")
    common.add_argument("--json", action="store_true", help="Emit JSON output")

    parser = argparse.ArgumentParser(
        description="Append-only JSONL CU ledger and idle/eviction stoploss analyzer"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_app = sub.add_parser("append", parents=[common], help="Append a single CU ledger entry")
    p_app.add_argument("--account", required=True)
    p_app.add_argument("--gpu", required=True)
    p_app.add_argument("--status", required=True, choices=sorted(VALID_STATUSES))
    p_app.add_argument("--task", default="")
    p_app.add_argument("--cu-delta", type=float, default=None)
    p_app.add_argument("--cu-remaining", type=float, default=None)
    p_app.add_argument("--vm-uptime-h", type=float, default=None)
    p_app.add_argument("--commit-sha", default="")
    p_app.add_argument("--note", default="")
    p_app.add_argument("--timestamp", default=None, help="Optional UTC ISO-8601 timestamp")

    p_sum = sub.add_parser("summary", parents=[common], help="Summarize CU ledger and alerts")
    p_sum.add_argument("--render-md", action="store_true", help="Render concise Markdown summary")
    p_sum.add_argument("--idle-stoploss-min", type=float, default=DEFAULT_IDLE_STOPLOSS_MIN)
    p_sum.add_argument("--eviction-uptime-h", type=float, default=DEFAULT_EVICTION_UPTIME_H)
    p_sum.add_argument("--now", default=None, help="Optional UTC ISO-8601 clock override")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        if args.command == "append":
            res = append_entry(
                args.ledger,
                account=args.account,
                gpu=args.gpu,
                status=args.status,
                task=args.task,
                cu_delta=args.cu_delta,
                cu_remaining=args.cu_remaining,
                vm_uptime_h=args.vm_uptime_h,
                commit_sha=args.commit_sha,
                note=args.note,
                timestamp=args.timestamp,
            )
            print(json.dumps(res, ensure_ascii=False, allow_nan=False))
            return 0

        if args.command == "summary":
            now_ts = _parse_iso_ts(args.now) if args.now else None
            res = summarize_ledger(
                args.ledger,
                idle_stoploss_min=args.idle_stoploss_min,
                eviction_uptime_h=args.eviction_uptime_h,
                now_ts=now_ts,
                render_md=args.render_md,
            )
            if args.render_md and not args.json:
                print(res["markdown"])
            else:
                print(json.dumps(res, ensure_ascii=False, allow_nan=False))
            return 0
    except (ValueError, OSError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
