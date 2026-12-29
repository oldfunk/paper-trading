"""rq_intents 随账本初始化建表（2026-12-29 CI 基线红修复）。

此前 rq_intents 只在 queue.enqueue 时懒建：全新账本 + executor=rqalpha
（v0.12.50 起的缺省）时，m3 daily-check 的 intent_queue 项在任何意图
入队前必红，tests/ci_gate_selfcheck.py 的健康基线因此永远非零。
"""
import sqlite3
from datetime import date

from paper_trading.broker.paper_broker import PaperBroker
from paper_trading.integration.rq_engine import queue
from paper_trading.models import TradingConfig
from paper_trading.utils.m3_verify import check_intent_queue


def _table_info(conn, table):
    return [(r[1], r[2], r[5]) for r in conn.execute(f"PRAGMA table_info({table})")]


def test_fresh_broker_creates_rq_intents(tmp_path):
    acct = tmp_path / "account.db"
    PaperBroker(db_path=str(acct), config=TradingConfig(initial_cash=100000.0))
    with sqlite3.connect(acct) as conn:
        names = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        assert "rq_intents" in names
        item = check_intent_queue(conn, date.today().isoformat(),
                                  executor="rqalpha")
    assert item["status"] == "green"


def test_broker_rq_intents_columns_match_queue_schema(tmp_path):
    acct = tmp_path / "account.db"
    PaperBroker(db_path=str(acct), config=TradingConfig(initial_cash=100000.0))
    ref = tmp_path / "ref.db"
    with sqlite3.connect(ref) as conn:
        conn.executescript(queue._SCHEMA)
        expected = _table_info(conn, "rq_intents")
    with sqlite3.connect(acct) as conn:
        actual = _table_info(conn, "rq_intents")
    assert actual == expected
