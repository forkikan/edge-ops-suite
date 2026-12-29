# edge-ops-suite

**English** | [简体中文](README.zh-CN.md)

Lightweight, zero-dependency operations suite mapped from enterprise SRE tooling onto constrained edge hardware (e.g., 1 GB RAM ARM64 NAS), split by physical privilege boundaries (see [CONTEXT-MAP.md](./CONTEXT-MAP.md)).

## Architecture & Bounded Contexts

1. **Observability** ([CONTEXT.md](./contexts/observability/CONTEXT.md)) — Implemented in sibling repo `sentinel-lite`:
   - Metrics (Prometheus + SVG trends), Read-Only Logs, SLO Burn-Rate + Topology Suppression, Guardrailed Tier 0/1/2 Remediation.
   - Dual-mode lightweight Tracing (`sentinel_core/tracing.py`, `spans` SQLite table with 7d TTL, `Anomaly-First Sampling`, inline SVG waterfall, `/api/logs/tail?q=<trace_id>` jump, and offline RCA trace attachment).
   - Resident footprint: ~27 MB RSS (< 40 MB budget).
2. **Access & Change Guard** ([CONTEXT.md](./contexts/access-guard/CONTEXT.md)) — Implemented in `access_guard/` (0 MB resident memory):
   - **`ops-exec`** (`access_guard/ops_exec.py`): On-demand `Execution Wrapper` & OpenSSH `ForceCommand` guardrail with high-risk command deny list, `# from agent` tagging, and hash-chained append-only `Audit Trail`.
   - **`ops-sql`** (`access_guard/ops_sql.py`): `Read-Only DB Gate` (physical SQLite `?mode=ro`, `LIMIT` cap, timeout, table allowlist & column masking), SQLite `Shadow Dry-Run` on hot-copied replica emitting SHA-256 `Change Proposal`, and human-approved `apply` with automatic `Pre-Apply Snapshot` and freeze-window check.
3. **Config & Delivery** *(placeholder)* — Reserved for lightweight config drift detection; Git/CI/container registries stay off-host (GitHub + OS `procd`/`systemd` + Docker).

## Quick Usage (Access & Change Guard)

```sh
# 1. Guarded command execution with hash-chained audit trail
PYTHONPATH=. python3 -m access_guard.ops_exec --actor agent -- uname -a
PYTHONPATH=. python3 -m access_guard.ops_exec --verify-audit

# 2. Read-only SQLite query (?mode=ro + LIMIT + masking)
PYTHONPATH=. python3 -m access_guard.ops_sql query --db /path/to/app.db --sql "SELECT * FROM orders" --max-rows 50

# 3. Shadow Dry-Run -> SHA-256 Change Proposal (prod DB untouched)
PYTHONPATH=. python3 -m access_guard.ops_sql propose --db /path/to/app.db --sql "UPDATE orders SET status='cancelled' WHERE id=1;" --out /tmp/change.json

# 4. Human-approved apply (verifies SHA-256, checks freeze window, takes Pre-Apply Snapshot)
PYTHONPATH=. python3 -m access_guard.ops_sql apply --proposal /tmp/change.json --approver ops-admin --freeze-window "09:00-18:00"
```

## ADRs & Docs

- [ADR-0001: Suite Over Monolith and Scope Cut](./docs/adr/0001-suite-over-monolith-and-scope-cut.md)
- [ADR-0002: Dual-Mode Lightweight Tracing](./docs/adr/0002-dual-mode-lightweight-tracing.md)
- [ADR-0003: Anomaly-First Sampling in Sentinel Process](./docs/adr/0003-anomaly-first-sampling-in-sentinel-process.md)
- [ADR-0004: SSH ForceCommand and Shadow Dry-Run](./docs/adr/0004-ssh-forced-command-and-shadow-dry-run.md)
- [SSH ForceCommand & Break-Glass Setup](./docs/ssh-forcecommand-setup.md)
