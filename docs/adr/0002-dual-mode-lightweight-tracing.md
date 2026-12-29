---
status: accepted
---

# Dual-Mode Lightweight Tracing Over SkyWalking OAP

We cover SkyWalking's tracing and latency-profiling role using a zero-dependency, W3C `traceparent`-compatible span model that instruments both local batch job phases (e.g., data ingestion, storage write, reconciliation) and cross-process HTTP calls. Spans follow the existing three-tier Observability Profile: local SQLite with 7-day TTL for Built-in, and OTLP/JSON export to Jaeger/Tempo (Lightweight) or SkyWalking (Enterprise).

## Considered Options

- **Run SkyWalking OAP on the edge host (rejected)**: JVM + BanyanDB/Elasticsearch far exceeds the 1 GB RAM ceiling.
- **HTTP-only microservice tracing (rejected)**: Real edge workloads on a constrained NAS host are mostly scheduled batch jobs plus a few local HTTP APIs; HTTP-only tracing would only be useful in mock demos and useless in daily operations.
- **Black-box `trace_id` log correlation only (rejected)**: Cannot produce phase-by-phase latency breakdowns or waterfall views, leaving a genuine gap in APM/tracing capability.

## Consequences

- Daily edge batch jobs immediately gain phase-level bottleneck visibility on real hardware without adding a resident daemon.
- Multi-service distributed waterfall demos work out of the box using standard W3C `traceparent` headers and remain interoperable with OpenTelemetry backends.
