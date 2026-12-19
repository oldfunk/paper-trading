# 引擎边界与后续迭代执行计划（2026-12-19 重构）

> 用户 2026-12-19 再次明确原则，本文件以此为准，旧文档中“零自研/纠结占比”的措辞
> 按本文件解释（不删除历史，只更新当前口径）：
>
> 1. **用开源引擎（rqalpha）的目的是降低开发难度，不是追求开源占比或零自研**；
> 2. 本项目（A 股本地事件驱动纸盘 + 母项目价值分析 + AI 交易员）市面上没有
>    现成替代品，**该自研的业务层/策略层/风控安全门禁/数据适配/审计必须继续自研**；
> 3. **最终目标 = 稳定运行 + 盈利**；不为了“看起来纯开源”删掉有价值的自研，
>    也不为了省事重复造撮合/账本/回测轮子；判断标准是“是否降低长期维护成本、
>    是否更可靠、是否服务盈利”，不是比例；
> 4. 已完成的 rqalpha 迁移继续作为 L1 权威来源（撮合/成交价/费用/持仓数量/可卖
>    数量/回测数值来自 rqalpha API 或快照）；自研只做适配、审计投影、成本元数据、
>    风控门禁、策略与运维。

## 0. 当前基线（2026-12-19，v0.12.52）

- `:8080` / `:8081` 均 `engine.executor=rqalpha`、版本 **0.12.52**；各自独立 rq tick
  cron（`:8081` 另有全池 raw 拉取 cron）；`verify-instance` PASS、`m3 daily-check`
  red=0、`ops check` red=[]（:8080 已知 qfq warn）。
- 生产路径：agent 计划/规则/条件单/手动 CLI 单 → `rq_intents` → `rq tick` 分钟会话
  → rqalpha 撮合/费用/T+1/成交回执 → 账本镜像落 SQLite（`post_session`）。
- 仍有自研残留（本次处理）：
  - `engine/optimize.py` 内部函数默认 `engine="legacy"`（生产调用方虽显式传 rqalpha，
    直接调用仍可落 legacy）；
  - `PaperBroker.apply_external_fill/_execute_buy/_execute_sell/unfreeze_t1/get_nav`
    仍用自研公式重新计算现金/持仓/T+1 可用量/NAV，只是价格与费用来自 rqalpha；
  - legacy `Backtester`、旧 `run_daily`/`main.py`/`submit_order` 分支仍在代码里
    （rqalpha 下已被互锁挡住，只作显式回滚）；
  - `runner`/`mod_entry` 每跳拿到的 rqalpha 会话快照（`_snap`）未作为账本落账的
    权威依据，只用于门禁/测试。

## 1. 执行路线（三项并行推进，按依赖排序）

### Phase L1：先堵默认口子（低风险，立即做）

- [ ] L1-A `engine/optimize.py`：`_evaluate` / `grid_search` / `walk_forward` 默认
  `engine="rqalpha"`；仅显式 `"legacy"` 才走自研回测；非法值直接报错。
- [ ] L1-B 补测试：默认参数必须 rqalpha；未知 engine fail-closed；直接调用 legacy
  测试显式传参。
- [ ] L1-C 新增只读边界审计工具 `scripts/legacy_boundary_audit.py`（列出默认值、
  legacy 可达出口、`submit_order` 调用点），纳入关键测试/常看证据。
- [ ] L1-D 文档同步：AGENTS / founding-mandate / ROADMAP / development-plan 记录
  2026-12-19 用户原则与本计划。

**验收**：全量测试通过；`optimize` 默认 rqalpha；无未解释的生产默认 legacy 路径。

### Phase L2：账本从“自己算”改为“抄 rqalpha 会话快照”（核心）

目标：rqalpha 会话结束时（POST_SETTLEMENT）在 evidence 写入权威账户快照；
`post_session` 落账时以该快照为准写入 `account.cash`、`positions.total_volume`、
`positions.available_volume`、冻结信息；`orders/fills` 仍逐笔审计落库，成本价/
建仓日/峰值等元数据由成交审计维护（rqalpha `init_positions` 不带历史成本，这部分
是必要的 L2 成本元数据，不参与撮合/拒单）。

- [ ] L2-A `mod_entry.py`：在 `POST_SETTLEMENT` 采集 `account_snapshot`
  （`cash/frozen_cash/total_value/positions[{quantity,closable,avg_price,last_price}]`）
  写进 evidence；无事件时 fail-loud 留痕（不悄悄缺快照）。
- [ ] L2-B `ledger.post_session`：evidence 带 `account_snapshot` 时走快照投影：
  先验费用分量/幂等/审计 orders+fills，再调用 `PaperBroker.apply_rqalpha_snapshot`；
  快照缺失/字段非法/与成交后预期不一致 → 告警/fail-closed，禁止半本账。
- [ ] L2-C `PaperBroker`：新增权威快照落库（现金/数量/可卖量/冻结行）；保留
  `avg_cost`（含费成本）/`entry_day`/`peak_price` 作为成本元数据；现金/数量/可卖量
  不再由自研公式决定。`apply_external_fill` 旧路径仅保留给显式 legacy 回滚/旧测试。
- [ ] L2-D T+1 边界：`ledger_init_state` 支持按业务日计算有效冻结（已到解冻日的
  `t1_freeze` 不再注入框架），防止跨日重新冻结；补跨日/状态丢失测试。
- [ ] L2-E 收盘 NAV：`record_close_nav` 与持仓数量/现金取自快照投影后的账本；
  金额口径保持与历史 NAV 连续（并说明报表估值公式与 L1 持仓/现金来源的边界）。
- [ ] L2-F 测试与对账：
  - 单元：快照投影现金/数量/可卖/冻结/成本元数据/幂等/非法快照拒绝/无快照回退；
  - 副本 parity：真实 `:8081` 账本副本 rqalpha 1m 会话买入/卖出双场景，比较
    快照现金/持仓/可卖/T+1/费用/NAV 与旧账本逐项一致；
  - 崩溃/重启/state 丢失/`ledger reset-state` 演练；
  - 影子观察至少 2-3 个交易日或周末副本+周一开盘核对后再全量切换。

**验收**：`:8080`/`:8081` 都为 rqalpha 快照投影落账；`verify-instance` PASS、
`m3 daily-check` red=0、`ops check` red=[]；旧账本数值对照差异 0 或全部有归因；
回滚 = 退回 v0.12.52 tag + 备注新会话。

### Phase L3：回滚窗口后拆除旧自研引擎（保稳定，不背永久包袱）

稳定运行 2 周 / 至少 10 个交易日、无未归因事故后（或在用户指定更早窗口）：

- [ ] L3-A 删除/归档 `engine/backtest.py::Backtester` 旧回测类；
- [ ] L3-B 删除 `engine/optimize.py` legacy 分支；
- [ ] L3-C 删除旧 `TradingBridge.run_daily` / `main.py` / `Portfolio` 旧入口；
- [ ] L3-D 删除 `PaperBroker.submit_order` 与旧撮合辅助方法/旧测试；
  保留纯工具（`FeeModel`/`metrics`/`buy_and_hold`/`round_bars`）并迁移到合适模块；
- [ ] L3-E 回滚策略改为“退旧 tag/Rollback 部署”，不在生产代码永久背 legacy；
- [ ] L3-F 清理文档/测试中旧 legacy 说明，更新架构地图。

## 2. 保留清单（不是引擎，不删）

- `integration/rq_engine/*`：rqalpha 适配层（数据、队列、会话幂等、成交 evidence、
  落账投影）；`runner/mod_entry` 对 rqalpha 6.4.2 的兼容依赖固定版本 + parity 测试。
- `RiskManager`：L2 安全门禁（单笔/单票/总仓位/回撤/日亏/换手/冷却），rqalpha
  `sys_risk` 不覆盖；可未来接第三方风控，但不是本次必须。
- `engine/rules.py` / `conditional.py` / `engine/runner.py` / `engine/state.py`：
  策略规则/条件单/意图编排 L2。
- `agent/*`（AI 计划、母策略、事件复盘）、`data/*`、`integration/mother.py`、
  `dashboard.py`、`report.py`、`utils/*`（daily_check/m3_verify/ heartbeat/ops）、
  `strategy/*`（含通用参考信号/母方案/价值研究卡）：L2，服务稳定运行与盈利。
- `PaperBroker` 的成本元数据（含费 `avg_cost`、`entry_day`、`peak_price`）：
  rqalpha `init_positions` 不携带历史成本，保留为审计/展示/策略元数据（不参与撮合）。

## 3. 后续继续迭代的既定路线（不因引擎收口停摆）

按 `docs/development-plan-20261128.md` 与 `ROADMAP.md` 继续：

1. **稳定运行**：两实例每日巡检、rq tick/心跳/执行链、:`8081` 计划质量（Issue #21
   已修，观察周一实际计划）；`daily_check`/`ops check` 降噪；故障演练。
2. **数据/归因（G3）**：继续 G3-4 母库 NAV 缺口只读记录；执行/成本/仓位归因；
   研究数据口径不反向限制 :8081 执行。
3. **盈利研究（不自动改生产）**：价值周验证门（`value-gate` 当前 reject，120 日
   样本仍 0）、影子组合成本/容量、通用策略 OOS；研究结论只反馈，任何生产参数
   变更须用户拍板 + 前向观察。
4. **运维/安全（G4）→ v0.13（G5）**：按周节奏推进；发布仍走
   release-gate / tag / vendor / verify。

## 4. 执行记录

- 2026-12-19：本计划立项（用户批准 L1/L2/L3 全部开始，周末尽量推进）。
