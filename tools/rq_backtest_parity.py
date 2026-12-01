"""G1 P1：自研 Backtester vs rqalpha 适配器 同日线/同规则对照。

只读、隔离：不接生产、不写账本。

用法（生产机 rq-engine venv）：
    cd /tmp/pt-g1
    /home/nec/venvs/rq-engine/bin/python tools/rq_backtest_parity.py \
      --symbol 000858 --start 2026-11-03 --end 2026-11-27 \
      --db /home/nec/paper-trading/data.db \
      --bundle /home/nec/.rqalpha/bundle --json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _emit(obj: dict) -> None:
    os.write(1, (json.dumps(obj, ensure_ascii=False, indent=1) + "\n").encode())


def _trade_key(t: dict) -> tuple:
    return (str(t.get("day")), str(t.get("symbol")), str(t.get("side")),
            int(t.get("volume") or 0))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbol", required=True)
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--db", default="data.db")
    ap.add_argument("--bundle", default="/home/nec/.rqalpha/bundle")
    ap.add_argument("--short", type=int, default=5)
    ap.add_argument("--long", type=int, default=20)
    ap.add_argument("--value", type=float, default=10000.0)
    ap.add_argument("--cash", type=float, default=100000.0)
    ap.add_argument("--source", default="raw", choices=["raw", "qfq"],
                    help="raw=引擎同源对照（默认）；qfq=数据口径对照")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    from paper_trading.data.db_manager import DataDBManager
    from paper_trading.engine.backtest import Backtester, FeeModel, metrics
    from paper_trading.engine.rq_backtest import RqBacktester
    from paper_trading.utils.config import load_config

    db = DataDBManager(args.db)
    if args.source == "raw":
        bars_all = db.get_raw_bars(args.symbol, limit=400)
    else:
        bars_all = db.get_bars(args.symbol, limit=400)
    bars_all = [b for b in bars_all
                if b.timestamp.date().isoformat() <= args.end]
    days = sorted({b.timestamp.date().isoformat() for b in bars_all
                   if args.start <= b.timestamp.date().isoformat() <= args.end})
    if len(days) < 2:
        _emit({"ok": False, "error": f"{args.symbol} 区间数据不足：{len(days)} 天"})
        return 3
    bars_by_sym = {args.symbol: bars_all}

    cfg = {
        "enabled": False, "universe": "list",
        "min_ticket_cny": 5000.0,
        "max_orders_per_day": 6,
        "max_turnover_per_day": 60000.0,
        "rules": [{
            "id": f"ma{args.short}-{args.long}",
            "type": "ma_cross",
            "symbols": [args.symbol],
            "params": {"short": args.short, "long": args.long},
            "action": {"value": args.value},
            "once": False,
        }],
    }
    full = load_config("config.yaml")
    tcfg = full["trading_config"]
    fee = FeeModel.from_trading_config(tcfg)
    risk_cfg = full.get("risk")

    legacy = Backtester(
        cfg, fee=fee, slippage_pct=0.0,
        slippage_fixed=float(tcfg.slippage_fixed),
        risk=risk_cfg).run(bars_by_sym, days, initial_cash=args.cash)
    rq = RqBacktester(
        cfg, fee=fee, fee_cfg=tcfg, slippage_pct=0.0,
        slippage_fixed=float(tcfg.slippage_fixed), risk=risk_cfg,
        data_db=args.db, bundle=args.bundle).run(
            bars_by_sym, days, initial_cash=args.cash)

    lt = [_trade_key(t) for t in legacy.trades]
    rt = [_trade_key(t) for t in rq.trades]
    only_legacy = [k for k in lt if k not in set(rt)]
    only_rq = [k for k in rt if k not in set(lt)]
    price_mismatch = []
    for a, b in zip(legacy.trades, rq.trades):
        if _trade_key(a) == _trade_key(b):
            d = round(float(a["price"]) - float(b["price"]), 4)
            if abs(d) > 0.0001:
                price_mismatch.append({"key": _trade_key(a),
                                       "legacy": a["price"],
                                       "rqalpha": b["price"], "diff": d})
    nav_diff = 0.0
    for a, b in zip(legacy.equity_curve, rq.equity_curve):
        nav_diff = max(nav_diff, abs(float(a["equity"]) - float(b["equity"])))
    # 固定滑点在集合竞价不叠加：价格差 ≤0.01 时，NAV 允许累积到
    # “总成交股数 × 0.01”，否则 1100 股的单子会被 1 元容差误判。
    slip_tol = sum(int(t.get("volume") or 0)
                   for t in legacy.trades) * 0.01
    nav_tol = max(1.0, float(args.cash) * 0.0001, slip_tol)
    out = {
        "ok": True,
        "symbol": args.symbol, "start": args.start, "end": args.end,
        "days": len(days), "source": args.source,
        "legacy": {
            "final_equity": round(legacy.final_equity, 2),
            "trades": len(legacy.trades),
            "total_fees": legacy.total_fees,
            "metrics": metrics(legacy, len(days)),
            "trades_head": legacy.trades[:5],
            "signals": legacy.signals,
            "skipped": legacy.skipped[:5],
        },
        "rqalpha": {
            "final_equity": round(rq.final_equity, 2),
            "trades": len(rq.trades),
            "total_fees": rq.total_fees,
            "metrics": metrics(rq, len(days)),
            "trades_head": rq.trades[:5],
            "signals": rq.signals,
            "skipped": rq.skipped[:5],
        },
        "diff": {
            "final_equity_abs": round(abs(legacy.final_equity - rq.final_equity), 2),
            "max_nav_abs": round(nav_diff, 2),
            "nav_tolerance": round(nav_tol, 2),
            "slippage_tolerance": round(slip_tol, 2),
            "price_mismatch": price_mismatch,
            "trade_count_legacy": len(lt),
            "trade_count_rqalpha": len(rt),
            "only_legacy": only_legacy,
            "only_rqalpha": only_rq,
            "explained": ("rqalpha 集合竞价成交价=open，不再叠加固定滑点；"
                          "legacy 在 open 上 ±0.01。价格差 ≤0.01 视为已解释"),
        },
    }
    _emit(out)
    ok = (len(only_legacy) == 0 and len(only_rq) == 0
          and nav_diff <= nav_tol
          and all(abs(x["diff"]) <= 0.0101 for x in price_mismatch))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
