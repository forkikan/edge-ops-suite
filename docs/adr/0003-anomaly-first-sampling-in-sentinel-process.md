---
status: accepted
---

# Anomaly-First Sampling Inside the Sentinel-Lite Process

Trace ingestion and 7-day SQLite storage run inside the existing `sentinel-lite` Control Plane process (using a dedicated `spans` table and `/api/traces/ingest`) rather than a separate daemon, paired with `Anomaly-First Sampling` (100% retention for error/slow spans, low-rate sampling for normal fast spans, bounded batch flush).

## Considered Options

- **Dedicated trace collector daemon (rejected)**: Adds ~20 MB of resident memory on a 1 GB host, threatening the ≤ 40 MB total resident budget without meaningful privilege separation since traces belong to the same `Observability` context.
- **100% synchronous span persistence (rejected)**: Causes SQLite lock contention and flash wear amplification during traffic bursts or retry storms.

## Consequences

- Zero additional resident daemon memory; `sentinel-lite` can directly link alerts, slow-span waterfalls, `/api/logs/tail?q=<trace_id>`, and offline RCA reports.
- Normal fast requests may be dropped under burst load, which is an explicit trade-off to guarantee zero OOM and 100% capture of anomalous and slow traces.
