# Observability（可观测性域）

English: [CONTEXT.md](CONTEXT.md) | **简体中文**

负责采集主机与服务指标、有界只读日志尾部（log tail）以及轻量级执行链路追踪；评估多窗口 SLO Burn-Rate 与 DAG 拓扑级联抑制；并在严格本地化、带熔断保护的边界内执行自愈。由兄弟仓库 `sentinel-lite` 承载（已有指标/SLO/自愈领域术语详见其 `GLOSSARY.md`）。

## 统一语言（Ubiquitous Language）

**Observability Profile（可观测性档位）**：
横跨指标（Metrics）、日志（Logs）与追踪（Traces）三大支柱的三级部署技术栈：
- `Built-in`（内置档）：零依赖 SQLite + 内联 SVG + 64 KB 日志尾部；
- `Lightweight`（轻量档）：VictoriaMetrics + VictoriaLogs/Fluent Bit + Jaeger/Tempo；
- `Enterprise`（企业档）：Prometheus/Grafana + ELK/Loki + SkyWalking。
_避免使用_：tier、monitoring level、observability tier

**Trace Span（追踪跨度）**：
由 `trace_id` 和 `span_id`（及可选 `parent_span_id`）标识的一段带耗时记录的工作单元，既可代表本地批处理任务的内部阶段，也可代表跨进程 HTTP 调用跳点。
_避免使用_：trace log、profile tick、metric event

**Anomaly-First Sampling（异常优先采样）**：
尾延迟与异常优先的留存策略：对报错和慢请求 Span 保持 100% 留存，对正常快请求按低比例采样，并在缓冲区溢出时优先丢弃最旧的正常 Span，从而保护边缘设备的闪存寿命与内存安全。
_避免使用_：full tracing、debug sampling、rate limiting
