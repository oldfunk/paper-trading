"""价值信号成绩单（只读）：母项目 BUY/HOLD/AVOID 的前向 20/60/120 日表现。

用途：价值策略持有期长，不能靠“周交易”快速证明；用母项目已有
`analysis_outcome` 做周度信号 cohort，几周就能看信号有没有信息量。
不写账本、不生成订单。
"""
from __future__ import annotations

from typing import Any, Optional


def _num(v: Any) -> Optional[float]:
    if v is None or v == "":
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f and abs(f) != float("inf") else None


def _mean(xs: list[Optional[float]]) -> Optional[float]:
    vals = [x for x in xs if x is not None]
    return round(sum(vals) / len(vals), 4) if vals else None


def _agg(rows: list[dict], key: str) -> dict:
    groups: dict[str, list[dict]] = {}
    for r in rows:
        k = str(r.get(key) or "unknown").strip() or "unknown"
        groups.setdefault(k, []).append(r)
    out = {}
    for k, rs in sorted(groups.items()):
        ex20 = [_num(r.get("excess_20")) for r in rs]
        ex60 = [_num(r.get("excess_60")) for r in rs]
        ex120 = [_num(r.get("excess_120")) for r in rs]
        have20 = [x for x in ex20 if x is not None]
        out[k] = {
            "n": len(rs),
            "excess_20_mean": _mean(ex20),
            "excess_60_mean": _mean(ex60),
            "excess_120_mean": _mean(ex120),
            "win_rate_20": (round(sum(1 for x in have20 if x > 0) / len(have20), 4)
                            if have20 else None),
            "n_with_20": len(have20),
        }
    return out


def build_value_scorecard(*, since: Optional[str] = None,
                          benchmark: str = "sh000300",
                          mother=None) -> dict:
    """母项目信号成绩单：按 signal/confidence/verdict 聚合前向超额。"""
    try:
        if mother is None:
            from paper_trading.integration import mother as mother
        block = mother.outcome_samples(benchmark=benchmark, since=since)
    except Exception as exc:                    # noqa: BLE001
        return {"available": False, "reason": f"{type(exc).__name__}: {exc}"}
    if not block.get("available"):
        return {"available": False, "reason": block.get("note") or "无成绩样本"}
    try:
        scr = mother.screening_detail()
    except Exception as exc:                    # noqa: BLE001
        scr = {"available": False, "reason": f"{type(exc).__name__}: {exc}"}
    rows = (block.get("data") or {}).get("rows") or []
    if not rows:
        return {"available": False, "reason": "成绩样本为空"}
    latest = {}
    if scr.get("available"):
        srows = (scr.get("data") or {}).get("rows") or []
        signals = {}
        ai_failed = 0
        with_zone = 0
        for r in srows:
            raw = r.get("ai_trade_strategy")
            sig = ""
            if isinstance(raw, dict):
                sig = str(raw.get("signal") or "").upper()
            elif isinstance(raw, str) and raw.strip():
                try:
                    import json
                    sig = str((json.loads(raw) or {}).get("signal") or "").upper()
                except ValueError:
                    sig = ""
            signals[sig or "EMPTY"] = signals.get(sig or "EMPTY", 0) + 1
            if r.get("ai_failed"):
                ai_failed += 1
            if isinstance(raw, str) and raw.strip():
                try:
                    import json
                    with_zone += 1 if (json.loads(raw) or {}).get("buy_zone") else 0
                except ValueError:
                    pass
            elif isinstance(raw, dict) and raw.get("buy_zone"):
                with_zone += 1
        latest = {"n": len(srows), "signals": signals,
                  "ai_failed": ai_failed, "with_buy_zone": with_zone,
                  "asof": scr.get("asof")}
    return {
        "available": True,
        "asof": block.get("asof"),
        "since": since,
        "benchmark": benchmark,
        "source": block.get("source"),
        "n": len(rows),
        "by_signal": _agg(rows, "signal"),
        "by_confidence": _agg(rows, "confidence"),
        "by_verdict": _agg(rows, "verdict"),
        "latest_signal_shape": latest,
        "basis": ("母库 analysis_outcome 的 ret/excess 20/60/120；"
                  "同一 analysis 去重；excess 为相对 benchmark 的超额；"
                  "样本不足时 win_rate 为 None，不填 0"),
        "note": "只读信号 cohort；不写账本、不生成订单",
    }
