# Context Map

`edge-ops-suite` maps a typical enterprise operations stack onto a 1 GB RAM ARM64 edge host by splitting responsibilities into physically isolated privilege domains rather than building a monolithic operations platform.

## Contexts

- [Observability](./contexts/observability/CONTEXT.md): collects metrics, read-only log tails, and lightweight traces, evaluates SLO topology suppression, and performs bounded local-only self-healing (backed by `sentinel-lite`)
- [Access & Change Guard](./contexts/access-guard/CONTEXT.md): enforces physical command auditing, high-risk command blocking, read-only database access, and dry-run change proposals for human operators and AI agents (lightweight JumpServer + Archery)
- **Config & Delivery** *(placeholder)*: governs offline preflight quality gates, business-window change freezes, fast-forward-only deployment, and future configuration drift detection (placeholder for lightweight config-drift tooling)

## Relationships

- **Observability → Access & Change Guard**: strictly read-only correlation. Observability may ingest or display summary counters and read-only audit references, and MUST NEVER invoke command execution or database mutation through Access & Change Guard.
- **Observability ↔ Config & Delivery**: shared read-only contracts (`trace_id`, Prometheus `/metrics`, and recent `git log` release markers for RCA).
- **Access & Change Guard → Config & Delivery**: Access & Change Guard blocks direct out-of-band mutations that bypass fast-forward-only delivery or violate active business-window freezes.
