# v0.12.13 发布说明

> 发布：2026-12-04。补丁版本：修复 v0.12.12 默认切 rqalpha 后
> `engine optimize` 在无 `--split` 参数时 `args.split` 不存在。

## 问题

v0.12.12 把 `engine.backtest_engine` 默认切到 rqalpha 后，`engine optimize`
走 `rq_client.run_optimize`，代码直接读 `args.split`；optimize 子命令没有
`--split`（只有 walkforward 有），报：

```text
AttributeError: 'Namespace' object has no attribute 'split'
```

## 修复

- optimize/walkforward 路由统一用 `getattr(args, "split", 0.6)`；
- 不改变默认引擎、不改变回测口径。

## 测试

- `engine optimize --grid ma_cross --symbols 601899 603998 --days 60`
  通过 worker 返回 top3；
- `strategy research` 通过 worker 返回 `decision`；
- 全量：**1145 passed / 13 skipped**。

## 说明

v0.12.12 的 P5 默认切换、`bars_override`、OHLC 0.01、open_auction 滑点、
P4 影子 5/5 等证据不变；本版只是 CLI 参数修复。
