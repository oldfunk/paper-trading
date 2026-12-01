"""ops check 的有效宇宙：持仓 ∪ 计划买卖 ∪ 启用规则；别拿没用的 stock_pool 报红。"""
import json
import sqlite3
from types import SimpleNamespace

from paper_trading.utils.ops_status import _symbols


def _bridge(tmp_path, pool=("000333",), plan=None, positions=()):
    db = tmp_path / "acct.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE agent_plans (id INTEGER PRIMARY KEY, plan_json TEXT)")
    conn.execute("CREATE TABLE positions (symbol TEXT)")
    if plan is not None:
        conn.execute("INSERT INTO agent_plans(plan_json) VALUES (?)",
                     (json.dumps(plan),))
    for s in positions:
        conn.execute("INSERT INTO positions(symbol) VALUES (?)", (s,))
    conn.commit()
    conn.close()

    class _Broker:
        def __init__(self):
            self.db_path = str(db)

        def get_all_positions(self):
            return [SimpleNamespace(symbol=s) for s in positions]

    return SimpleNamespace(broker=_Broker(), stock_pool=list(pool),
                           config_path=str(tmp_path / "none.yaml"))


def test_plan_actions_override_unused_stock_pool(tmp_path):
    b = _bridge(tmp_path, plan={"actions": [
        {"action": "buy", "symbol": "002215"},
        {"action": "hold", "symbol": "000848"},
    ]})
    assert _symbols(b) == ["002215"]


def test_positions_and_plan_union(tmp_path):
    b = _bridge(tmp_path, plan={"actions": [
        {"action": "buy", "symbol": "002215"},
        {"action": "sell", "symbol": "000848"},
    ]}, positions=["000848"])
    assert _symbols(b) == ["000848", "002215"]


def test_fallback_to_stock_pool_without_plan_or_positions(tmp_path):
    b = _bridge(tmp_path, pool=("000333", "000651"))
    assert _symbols(b) == ["000333", "000651"]


def test_enabled_engine_rules_are_included(tmp_path):
    cfg = tmp_path / "config.yaml"
    cfg.write_text(
        "engine:\n  enabled: true\n  rules:\n    - id: r1\n      symbol: '600000'\n",
        encoding="utf-8")
    b = _bridge(tmp_path, pool=("000333",))
    b.config_path = str(cfg)
    assert "600000" in _symbols(b)
    assert "000333" not in _symbols(b)
