---
status: accepted
---

# ADR-0003：在 Sentinel-Lite 进程内实施异常优先采样

English: [0003-anomaly-first-sampling-in-sentinel-process.md](0003-anomaly-first-sampling-in-sentinel-process.md) | **简体中文**

链路追踪的采集写入与 7 天 SQLite 存储直接运行在现有 `sentinel-lite` 控制平面进程内（新增独立 `spans` 表与 `/api/traces/ingest` 接口），不再额外拉起独立的 Collector 守护进程；同时配合 `Anomaly-First Sampling`（异常优先采样：报错与慢请求 Span 100% 留存，正常快请求按低比例采样，有界批量刷盘）。

## 备选方案评估

- **独立部署 Trace Collector 守护进程（已拒绝）**：在 1 GB 宿主机上会额外增加约 20 MB 常驻内存，逼近 ≤ 40 MB 的总常驻预算红线；且链路追踪本就归属 `Observability` 上下文，拆分独立进程并不能带来实质性的权限隔离收益。
- **100% 同步落盘所有 Span（已拒绝）**：在突发流量或重试风暴期间会引发 SQLite 写锁竞争与边缘闪存写放大。

## 架构后果

- 新增常驻守护进程内存为 0 MB；`sentinel-lite` 能够原生打通告警、慢链路瀑布流、`/api/logs/tail?q=<trace_id>` 日志跳转以及离线 RCA 根因报告。
- 在突发高负载下允许主动丢弃部分正常快请求，这是为了保证零 OOM 风险与 100% 捕获异常及慢链路所做的显式权衡。
