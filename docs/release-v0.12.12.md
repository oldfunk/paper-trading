# v0.12.12 发布说明：引擎迁移 P5 默认切换

> 发布：2026-12-04。**默认回测底座从自研 `Backtester` 切到 rqalpha**；
> `legacy` 保留为回滚开关。执行层（rq tick）本来就是 rqalpha，本次完成
> 的是回测/优化/研究/面板的 L1 迁移。

## 改了什么

- `config.yaml`：`engine.backtest_engine: rqalpha`（原 legacy）；
- `RqBacktester` 支持 `bars_override`：回测直接用 `bridge.get_bars`
  （`data.daily_source=auto`，母库 qfq 优先），不再读本地 `daily_bars_raw`；
  回测/执行/研究同源；
- 回测 OHLC 归一到 0.01（A 股最小价位），消除 qfq 浮点导致的
  `0.005~0.015` 价格差；
- 回测 `open_auction` 补固定滑点（rqalpha 默认集合竞价不叠加滑点，
  legacy 是 ±0.01），价格/费用与 legacy 同口径；
- 面板回测/网格/走查、`strategy research`、`engine backtest/optimize/walkforward`
  都按 `backtest_engine` 路由；日内规则仍 fail-closed 到 legacy（P2 未覆盖）；
- `legacy` 保留：`engine.backtest_engine=legacy` 可一键回滚；`Backtester`
  不再默认，代码保留作回滚/审计。

## 证据（2026-12-04 凌晨）

- **3 个月（2026-09-01..11-28，10 标的）**：
  - 44 笔 vs 44 笔；价格差 0；费用 310.66 vs 310.66；
  - NAV 差 **0.01**（容差 24）。
- **6 个月（2026-06-01..11-28，10 标的）**：
  - 44 笔 vs 44 笔；价格差 0；费用一致；
  - NAV 差 **256.0**：已定位为 **rqalpha 处理分红/公司行为**、legacy 不计；
    3 个月窗口无分红时差 0.01。这是新引擎更完整，不是撮合差异。
- **P4 影子**：用最终 qfq/override 代码重跑 5 个历史数据日
  （11-27/11-28/11-30/12-01/12-02/12-03 中 5 个），门禁 5/5，
  `only_legacy=0`、`only_rqalpha=0`。
- 全量：**1145 passed / 13 skipped**。

## 边界与风险

- **默认切换的是回测/研究，不是执行**；执行 rq tick 早已是 rqalpha。
- 12-04 09:30 是 12-02/03 指纹停摆后的首个真实执行跳，仍需验证成交/心跳。
- 日内规则（`vwap_dev`/`intraday_pullback`/`minute_ma_cross`）在 rqalpha
  回测下仍 fail-closed 到 legacy；这是 P2 的剩余项，不阻塞日线默认切换。
- 6 个月 parity 的 256 元是公司行为（分红）差异，已在文档标注；如果要
  逐分对齐，需要在 legacy 侧补分红模型（旧引擎即将退役，不再投入）。
- qfq 黄灯仍按只监控处理。

## 回滚

```yaml
engine:
  backtest_engine: legacy
```

改回后重启 dashboard；不需要迁移账本/数据。自研 `Backtester` 仍保留。
