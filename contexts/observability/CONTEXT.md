# Observability

Collects host/service metrics, bounded read-only log tails, and lightweight execution traces; evaluates SLO burn-rate and DAG topology suppression; and executes strictly local, circuit-broken self-healing. Anchored by `sentinel-lite` (see its `GLOSSARY.md` for existing metrics/SLO/remediation terms).

## Language

**Observability Profile**:
The three-tier deployment stack spanning all three pillars—Metrics, Logs, and Traces: `Built-in` (zero-dep SQLite + inline SVG + 64 KB log tail), `Lightweight` (VictoriaMetrics + VictoriaLogs/Fluent Bit + Jaeger/Tempo), and `Enterprise` (Prometheus/Grafana + ELK/Loki + SkyWalking).
_Avoid_: tier, monitoring level, observability tier

**Trace Span**:
A timed unit of work identified by a `trace_id` and `span_id` (with optional `parent_span_id`), representing either a local batch-job phase or a cross-process HTTP hop.
_Avoid_: trace log, profile tick, metric event

**Anomaly-First Sampling**:
A tail-prioritized retention policy that keeps 100% of error and slow spans while sampling normal fast spans at a low rate and dropping oldest normal spans on buffer overflow to protect edge flash storage and memory.
_Avoid_: full tracing, debug sampling, rate limiting
