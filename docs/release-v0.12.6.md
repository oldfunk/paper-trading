# v0.12.6 发布说明

> 发布：2026-12-01。补丁版本：修复 legacy/auto 实例的 `ops check` 行情红灯
> ——检查了 local raw，但实例实际执行源是 `auto`（母库优先）。

## 问题

`v0.12.5` 把行情闸的宇宙改成“持仓 ∪ 计划买卖 ∪ 启用规则”后，`:8081`
仍可能红：计划买入 `002215`，但该标的在本地 `daily_bars_raw` 里没有记录；
旧 quote 闸仍按 local raw 判红。

实际执行源是 `data.daily_source=auto`：

- `bridge.get_bars("002215")` → 2026-12-01（母库）；
- `bridge.get_bars("000848")` → 2026-12-01（母库/本地）；
- 本地 raw 缺失/滞后不影响 AI 计划的执行价。

## 修复

`paper_trading/utils/ops_status.py`：

- **engine.enabled=false / executor=legacy**（AI 纸盘实例）：
  quote 闸按 `bridge.get_bars()` 的**实际执行源**检查有效宇宙的末日；
  缺/落后才红；
- **engine.enabled=true / executor=rqalpha**：仍走 `raw_gate`（M3 引擎吃
  本地 raw，必须保持原口径）；
- 空宇宙 skip；`daily_source` 写进 detail，便于判断用的是哪路数据。

## 证据（用 v0.12.6 代码对 :8081 只读跑）

```text
ok True red [] warn ['qfq']
quote green 2 只全部新鲜（daily_source=auto）
qfq warn 锚点不一致：['000848', '002215']
```

即：红项消除；黄项只剩已知的 qfq 锚点差异（监控，不自动改）。

## 测试

- 新增 `_effective_quote_check` 3 条：新鲜→green、缺失/落后→red、空宇宙→skip；
- 全量：**1139 passed / 13 skipped**。

## 边界

- 不改交易/账本/撮合；只改巡检取数源；
- 真正用 local raw 的实例（engine/rqalpha）仍会被 raw_gate 拦；
- qfq 黄灯不在本版本处理（策略：只监控，不自动改）。

## 回滚

- 回 `v0.12.5` 并重启 dashboard；legacy/auto 实例会重新按 local raw 报红。
