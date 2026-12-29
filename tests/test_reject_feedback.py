"""T218：结构化拒绝回执 + 提示词编号 + require_basis/stop 默认开启。

- `_recent_rejected_from_ops`：从 op_log 抽被系统拒绝的动作/条件，
  喂回下一轮上下文（此前只有 recent_ops 截断文本，模型可能重犯，
  如 volume=0 条件单 11-16 与 12-22 两度被拒）。
- TRADER_SYSTEM 规则编号必须顺序 1..14（此前 7 后跳 10/11 再回 8/9）。
- config.yaml 默认 require_basis/require_stop=true（生产两实例已实测
  买入合规率 93%+，开启硬门禁的误杀面可控）。
"""
import json
import re
from pathlib import Path

import yaml

from paper_trading.agent.prompts import TRADER_SYSTEM
from paper_trading.cli import _recent_rejected_from_ops

ROOT = Path(__file__).resolve().parents[1]


def _op(action, result, day="2026-12-16"):
    return {"action": action, "timestamp": f"{day}T09:31:00",
            "result": result if isinstance(result, str) else json.dumps(result)}


def test_extract_decide_rejected_by_status_prefix():
    ops = [_op("ai:decide", {"decisions": [
        {"action": "buy", "symbol": "600519", "volume": 100,
         "status": "拒绝：缺 basis（未说明依据的数据字段）"},
        {"action": "hold", "symbol": "000426", "volume": 500,
         "status": "持有不动"},
    ]})]
    out = _recent_rejected_from_ops(ops)
    assert len(out) == 1
    assert out[0]["symbol"] == "600519"
    assert out[0]["action"] == "buy"
    assert "缺 basis" in out[0]["reason"]
    assert out[0]["date"] == "2026-12-16"


def test_extract_conditions_rejected_and_parse_rejected():
    ops = [_op("ai:decide", {
        "decisions": [],
        "conditions": {
            "rejected": [{"symbol": "603986", "side": "buy", "why": "手数为 0"}],
            "parse_rejected": [{"symbol": "002192", "side": "sell",
                                "reason": "无可卖持仓（T+1 或空仓）"}],
        }})]
    out = _recent_rejected_from_ops(ops)
    assert [o["symbol"] for o in out] == ["603986", "002192"]
    assert out[0]["reason"] == "手数为 0"
    assert "无可卖持仓" in out[1]["reason"]


def test_extract_plan_conditions_and_actions_rejected():
    ops = [_op("ai:plan", {
        "conditions_rejected": [{"symbol": "600519", "side": "buy",
                                 "why": "cond_value 偏离现价超尺度闸"}],
        "summary_meta": {"actions_rejected": [
            {"action": "buy", "symbol": "000858", "reject_reason": "不在股票池"}]},
    })]
    out = _recent_rejected_from_ops(ops)
    assert len(out) == 2
    assert out[0]["symbol"] == "600519"
    assert out[1] == {"date": "2026-12-16", "action": "buy",
                      "symbol": "000858", "volume": None,
                      "reason": "不在股票池"}


def test_extract_skips_bad_json_and_respects_cap():
    ops = [_op("ai:decide", "不是JSON"),
           _op("ai:decide", {"decisions": [
               {"action": "buy", "symbol": "600519", "volume": 100,
                "status": "拒绝：数量须为100倍数"},
               {"action": "buy", "symbol": "000858", "volume": 50,
                "status": "拒绝：数量须为100倍数"},
               {"action": "buy", "symbol": "601899", "volume": 10,
                "status": "拒绝：数量须为100倍数"},
           ]})]
    out = _recent_rejected_from_ops(ops, limit=2)
    assert [o["symbol"] for o in out] == ["600519", "000858"]
    assert _recent_rejected_from_ops([], limit=10) == []
    assert _recent_rejected_from_ops(None) == []


def test_trader_system_rule_numbers_sequential():
    nums = [int(m.group(1)) for m in re.finditer(r"^(\d+)\.\s", TRADER_SYSTEM, re.M)]
    assert nums == list(range(1, 15)), nums


def test_config_require_basis_and_stop_enabled():
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    agent = cfg["agent"]
    assert agent["require_basis"] is True
    assert agent["require_stop"] is True
