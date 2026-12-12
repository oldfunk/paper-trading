# :8081 母项目价值策略（2026-12-12 定位）

> 两个实例不是“主/实验”关系，而是两种任务：
> - **:8080 独立交易能力**：通用/万能型，AI 自主选股与节奏，不依赖母项目；
> - **:8081 母项目价值策略**：依赖 Stock Dashboard 的筛选、估值与 AI 分析，
>   按价值投资纪律中期持有。
> 代码同一份，差异只在方案（mother vs general）与本机配置。

## 1. 权威输入（母项目）

- `screening_result.ai_trade_strategy`：`signal`（BUY/HOLD/AVOID）、
  `buy_zone`、`stop_loss`、`target_price`、`take_profit`；
- `screening_result`：score、PE/PB/ROE、股息率、reason、strategy_tags、
  score_detail；
- `ai_watchlist` / `thesis`：论点、卖出条件、催化；
- `financial_summary`、`dividend`、`outcomes`、`market_regime`。

缺失/过期一律 `unavailable`，不填 0、不猜；母分析缺失时不买。

## 2. 价值执行手册（`paper_trading/strategy/mother_playbook.py`）

1. **买入**：母 `signal == BUY` 且现价在 `buy_zone` 内；有安全边际
   （相对目标价/估值/股息率）；质量合格（ROE 5y ≥8%、OCF 为正、
   负债率 ≤70%）；ST/停牌/退市整理不碰。
2. **仓位**：单票 ≤25%、总仓 ≤90%、现金 ≥10%、最多 5 只；首笔 1/3–1/2；
   禁止补跌摊薄；单笔受 agent/NAV 上限。
3. **持有**：目标 **6–12 个月起，价值兑现可 3–5 年**；常规调仓只在每周
   复盘时决定（默认周一，遇假日顺延），但每周复盘不等于每周交易；
   非调仓日只做止损/止盈/论点破坏卖出。
4. **卖出**：母 AVOID → 全清；母 stop_loss/论点破坏；母 take_profit/
   target 达到或安全边际消失；每季度复核论点，连续 1–2 年无进展才考虑
   时间止损；不参考 MA 金叉死叉。
5. **证据**：每条买卖给 `basis/thesis/catalyst/risk_stop/
   expected_hold_days/exit_type`；basis 优先引用母库真实字段。
6. **现金**：没有合格标的时持有现金是正确动作；不为了满仓降标准，
   但要定期复核母筛选，避免长期空转。

## 3. 与 :8080 的差异

| 项 | :8080 | :8081 |
|---|---|---|
| 任务 | 独立交易能力 | 母项目价值策略 |
| 方案 | `general`（万能型） | `mother`（母价值） |
| 选股 | 自有池/筛选/AI 提名 | 母筛选 + 母 AI 分析（权威） |
| 节奏 | AI 自主；周频仅建议 | 价值纪律：默认周频/10–30 日 |
| 持仓 | 通用中线/趋势/质量/RS | 价值+安全边际+质量+股息 |
| 依赖 | 不依赖母项目 | 依赖母库可读与信号质量 |
| 失败模式 | 自主策略无 alpha | 母信号缺失/长期空仓（如当前 99% 现金） |

## 4. 配置

- `:8081` 的 `strategy.local.yaml`：`active: mother`（已有）；
- `:8081` 的 `agent.local.yaml`（gitignored）：
  ```yaml
  agent:
    rebalance_enabled: true
    rebalance_weekday: 0
    min_holding_days: 120      # 价值策略最短约 6 个月；止损/论点破坏不受限
  ```
- `:8080` 不创建上述 local 覆盖，保持 `general` + 自主节奏。

## 5. 当前状态与下一步

- 2026-12-12：:8081 仅 002215 100 股、99.3% 现金；这是“没有 BUY/安全边际”
  的结果，不是系统故障；审计见 `docs/mother-signal-audit-20261212.md`：
  最新一轮 1 个 BUY、9 个空信号、5 个买入区间与现价差 1.5 倍以上。
- 子项目侧已加只读价值研究卡（`strategy value-cards`）：PE/PB 池内分位、
  股息、ROE/现金流、目标价折价、`buy_zone_suspect`（区间偏离 >50% 不买）；
  现在还会解析母 `ai_analysis` 的 verdict、`margin_of_safety`、`price_tiers`、
  护城河/管理层/信息充分度/一票否决/镜像测试，而不是只看 signal。
- 新增 `strategy value-scorecard`：母项目 BUY/HOLD/AVOID 的前向 20/60/120 日
  超额/胜率（按 confidence/verdict 分组），用于“周验证、月归因”，不要求
  周交易。
- 价值持有期已改为 **6–12 个月起、可 3–5 年**；周频只做复盘；常规卖出的
  最短持有期在下一版部署时设为 120 个交易日（止损/止盈/论点破坏不受限）。
- 下一步（按优先级）：
  1. 下一版统一发版后，:8081 local 设置 `min_holding_days=120`；
  2. 用 `value-scorecard` 每周记录信号 cohort，月度归因；
  3. 母项目复核 `buy_zone/target_price` 口径（单位/复权/时效），见审计 §5；
  4. 不为了“让账户动起来”放宽安全边际；行业上限暂不加。
