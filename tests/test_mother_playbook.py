"""方案分工：:8080 通用自主 vs :8081 母项目价值手册。"""
from __future__ import annotations

from paper_trading.strategy.general_playbook import GENERAL_RULES
from paper_trading.strategy.mother_playbook import MOTHER_VALUE_RULES


def test_mother_value_playbook_has_safety_margin_and_signals():
    for kw in ("安全边际", "signal == BUY", "buy_zone", "buy_zone_suspect",
               "ROE", "stop_loss", "take_profit", "6–12", "3–5 年",
               "不参考 MA", "AVOID", "exit_type"):
        assert kw in MOTHER_VALUE_RULES, kw


def test_general_playbook_is_advisory_not_forced():
    assert "节奏建议（默认非强制）" in GENERAL_RULES
    assert "周频调仓（立项口径）" not in GENERAL_RULES
    assert "rebalance_enabled" in GENERAL_RULES
    assert "风格自主" in GENERAL_RULES and "style" in GENERAL_RULES


def test_mother_scheme_uses_value_playbook(monkeypatch):
    import paper_trading.strategy.schemes as s

    monkeypatch.setattr(s, "_mother_ok", lambda: True)
    m = s.mother_scheme()
    assert m is not None
    assert m.rules == MOTHER_VALUE_RULES
    assert "价值投资执行手册" in m.rules
    assert m.universe_source == "screening"
