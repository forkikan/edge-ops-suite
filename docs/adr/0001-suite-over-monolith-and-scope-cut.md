---
status: accepted
---

# Suite Over Monolith and Edge Scope Cut

We represent a typical enterprise operations stack on a 1 GB RAM ARM64 edge host as a loosely coupled suite of physically isolated privilege domains rather than a single monolithic web platform, keeping total resident memory under 40 MB. Observability stays in `sentinel-lite` (~25–27 MB RSS), while Access & Change Guard (lightweight JumpServer + Archery) runs as on-demand CLI/SSH wrappers with zero resident memory overhead.

## Considered Options

- **Monolithic edge ops platform (rejected)**: One unified web control plane for metrics, logs, traces, bastion audit, SQL review, and config push. Rejected because it breaks physical privilege isolation (violating `sentinel-lite` ADR-0001 and the "separate proposal from execution" guardrail) and inflates resident memory and web attack surface.
- **Full enterprise stack reimplementation (rejected)**: Rebuilding lightweight GitLab, Harbor, Kubernetes, or heavy big-data suites on a 1 GB edge node. Rejected because those workloads belong to upstream GitHub, host init (`procd`/`systemd`), or Docker; reimplementing them adds maintenance drag with no real edge value.

## Consequences

- `sentinel-lite` retains its < 40 MB zero-dependency boundary and never gains remote command execution capabilities.
- New guardrails (command audit, SQL read-only/dry-run gate) consume memory only during invocation and can be enforced at the OS/SSH boundary independently of whether the observability control plane is up.
- Cross-context visibility relies on explicit read-only contracts (`trace_id`, `/metrics`, append-only audit logs) instead of shared mutable databases.
