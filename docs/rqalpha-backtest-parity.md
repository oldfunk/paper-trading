# rqalpha 回测 parity（G1 / M1 架构缺口）

> 状态：**待执行**（2026-11-28 立项）。
> 目标：回答“rqalpha 能不能接管日线回测”，不是先改生产。
> 未完成前，不把 M1 称为“回测已换框架”；也不进入 G2 撮合代码。

## 1. 背景事实

- 路线图 §5 的原目标：rqalpha 接管日线回测，与旧 Backtester 做 parity。
- 现状（2026-11-28，代码事实）：
  - 实盘/模拟执行：rqalpha 队列模式（`engine --once` 入队 → `rq tick` 消费）；
  - 回测/参数网格/研究：仍是自研 `paper_trading/engine/backtest.py::Backtester`；
  - `strategy compare`、`strategy research`、`engine optimize/walkforward` 都走自研回测。
- 结论：**执行换了框架，回测没有**。这是一个显式架构缺口，不是测试数量能覆盖的。

## 2. 范围

### 做

- 同一份**冻结日线快照**（含 `bars_hash`/`days_hash`）；
- 同一套规则（`engine/rules.py` 的 Intent 语义）、费用（佣金/印花税/过户费）、
  滑点、T+1、涨跌停、最低手续费；
- 旧 `Backtester` vs rqalpha 回测入口，逐笔与汇总对照；
- 输出差异表 + 容差 + 是否可替换的书面结论。

### 不做

- 不接券商实盘、不做 tick/HFT；
- 不在 parity 未通过时改生产默认回测入口；
- 不把“收益差不多”当作 parity（必须看成交/费用/现金/持仓）。

## 3. 方法

1. **冻结数据**：选 3 个标的 × 2 个窗口（如 60/120 交易日），保存
   `bars_by_sym`、交易日列表、`data_fingerprint`；
2. **同一配置**：规则集、初始资金、费率、滑点、风控参数完全相同；
3. **旧引擎**：`Backtester(...).run(...)`；
4. **新引擎**：rqalpha `run_func` + 本地数据适配（复用/扩展现有
   `integration/rq_engine` 的 data provider，不写第二套行情读取）；
5. **逐笔对照**：
   - 成交日期/标的/方向/数量/价格；
   - 佣金/印花税/过户费；
   - 期末现金/持仓/NAV；
   - 收益、回撤、换手、成交笔数；
6. **差异归因**：每一笔不一致必须归因到以下之一：
   - 撮合时点（T+1 开盘/收盘）；
   - 价格口径（qfq/raw/滑点）；
   - 费用/最低佣金；
   - 涨跌停/停牌/一字板；
   - 规则语义（once/方向/仓位）；
   - 无法归因 ⇒ **不允许拍板替换**。

## 4. 容差（先写死，后按证据调整）

| 项 | 初版容差 | 说明 |
|---|---|---|
| 成交笔数 | 0 笔差异，或每笔书面归因 | 不接受“差不多” |
| 单笔成交价 | ≤ 0.01 元或 0.1% | 取更严 |
| 费用 | 分位一致（±0.01 元） | 最低佣金/印花税/过户费逐项 |
| 期末现金 | ±0.01 元 | 钱类 |
| 期末持仓 | 股数完全一致 | 钱类 |
| 总收益/回撤 | 差异需由逐笔差异解释 | 不设“收益容差”掩盖 |

## 5. 交付物

- 本文件填上“数据/窗口/命令/差异表/归因/结论”；
- parity 脚本或测试（可放 `tools/` 或 `tests/parity/`，不联网）；
- `docs/development-plan-20261128.md` G1 状态更新；
- `docs/WORKER.md` 交付证据；
- 若替换：开关、默认值、回滚步骤、CI 门禁；
- 若保留：`docs/founding-mandate.md` 增补显式例外（为什么 L1 回测继续自研）。

## 5.1 2026-11-30 首轮探针（G1-1）

工具：`tools/rqalpha_backtest_probe.py`（隔离脚本，不接生产）。

```bash
cd /home/nec/paper-trading
PYTHONPATH=/home/nec/paper-trading \
/home/nec/venvs/rq-engine/bin/python /tmp/rqalpha_backtest_probe.py \
  --symbol 000858 --start 2026-11-03 --end 2026-11-27 \
  --db data.db --bundle /home/nec/.rqalpha/bundle --json
```

结果（rqalpha 6.4.2 / PaperDataSource + RawDayBarStore）：

- 多日事件正常：19 个交易日 BEFORE_TRADING/AUCTION/BAR/AFTER_TRADING/SETTLEMENT 各 19 次；
- 策略首根下单产生了成交：000858.XSHE 100 股 @75.55，佣金 5.00，过户费 0.07555；
- 75.55 是 2026-11-03 收盘价（本地日线 11-03 close=75.55，11-04 open=75.54）；
- 即：`matching_type=next_bar` 在该路径下仍表现为**当根收盘成交**，与自研
  `Backtester` 的“T 收盘信号 → T+1 开盘成交”不同口径。

**结论（G1-1 部分完成）**：数据适配 + 多日回放可行；但撮合时点尚未对齐。
直接原因（rqalpha 6.4.2 源码事实）：

- `rqalpha/mod/rqalpha_mod_sys_simulation/mod.py:59-62`：
  **`frequency == '1d'` 时 `next_bar` 会被强制改成 `current_bar`**，
  即日线回测只能在当根收盘成交；
- 自研 `Backtester` 是“T 收盘信号 → T+1 开盘成交”，两者不是同一语义。

下一步 G1-2 必须先解决/记录：
1. 是否接受“日线回测改为当根收盘”的语义变化（大概率不可接受，会改变收益/回撤）；
2. 或在 rqalpha 策略层用 `before_trading`/下一交易日下单模拟 T+1 开盘；
3. 或改走 rqalpha 分钟回测（需要分钟数据覆盖）；
4. 若都不行，G1-3 必须书面决定“保留自研回测”的立项偏差例外，不能默认。

## 6. 决策模板（G1-3）

```text
结论：替换 / 保留（二选一）
依据：差异表 + 归因 + 容差
风险：
回滚：
生效版本：
```

**未填此模板 = G1 未完成。**
