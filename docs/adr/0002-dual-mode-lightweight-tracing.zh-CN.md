---
status: accepted
---

# ADR-0002：用双模轻量链路追踪替代 SkyWalking OAP

English: [0002-dual-mode-lightweight-tracing.md](0002-dual-mode-lightweight-tracing.md) | **简体中文**

我们采用零外部依赖、兼容 W3C `traceparent` 标准的 Span 数据模型来承接 SkyWalking 的链路追踪与耗时剖析职能，同时支持**本地批处理任务分阶段打点**（例如数据拉取、落库写入、校验对账）和**跨进程 HTTP 分布式调用追踪**。Span 遵循既有的三级 `Observability Profile`：内置档落本地 SQLite（7 天 TTL），轻量档导出 OTLP/JSON 至 Jaeger/Tempo，企业档对接 SkyWalking。

## 备选方案评估

- **在边缘节点直接部署 SkyWalking OAP（已拒绝）**：JVM 加上 BanyanDB/Elasticsearch 远超 1 GB 内存物理上限。
- **仅做纯 HTTP 微服务追踪（已拒绝）**：受限 NAS 边缘节点的真实业务负载以定时批处理任务加少量本地 HTTP API 为主；纯 HTTP 追踪只适合演示 Demo，对日常运维排障没有实际价值。
- **仅靠日志里的 `trace_id` 做黑盒关联（已拒绝）**：无法产出分阶段耗时拆解与瀑布流视图，在 APM/链路追踪能力上仍存在真实缺口。

## 架构后果

- 日常边缘批处理任务无需新增任何常驻守护进程，即可在真实硬件上获得阶段级性能瓶颈可视化能力。
- 多服务分布式调用瀑布流开箱即用，采用标准 W3C `traceparent` 请求头，与 OpenTelemetry 生态后端保持天然互通。
