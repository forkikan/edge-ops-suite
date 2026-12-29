#!/usr/bin/env python3
"""ops-sql: Read-Only DB Gate + SQLite Shadow Dry-Run + Checksummed Change Proposal & Pre-Apply Snapshot."""

from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import tempfile
import time
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple
import uuid

from access_guard.audit import append_audit_entry

DEFAULT_AUDIT_PATH = Path(os.environ.get("OPS_AUDIT_PATH", str(Path.home() / ".edge-ops" / "audit.jsonl")))

_READONLY_START_RE = re.compile(r"^\s*(SELECT|WITH|EXPLAIN|PRAGMA\s+table_info|PRAGMA\s+index_list)\b", re.IGNORECASE)
_WRITE_KEYWORD_RE = re.compile(
    r"\b(INSERT|UPDATE|DELETE|REPLACE|DROP|ALTER|CREATE|ATTACH|DETACH|VACUUM|REINDEX|BEGIN|COMMIT|ROLLBACK)\b",
    re.IGNORECASE,
)
_LIMIT_RE = re.compile(r"\bLIMIT\s+(\d+)\b", re.IGNORECASE)
_TABLE_REF_RE = re.compile(r"\b(?:FROM|JOIN)\s+[`\"'\[]?([a-zA-Z_][a-zA-Z0-9_]*)[`\"'\]]?", re.IGNORECASE)
_DEFAULT_MASKED_COLUMNS: Set[str] = {"password", "passwd", "token", "secret", "api_key", "private_key", "phone"}


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def compute_proposal_sha256(proposal_id: str, target_db: str, sql: str) -> str:
    payload = json.dumps(
        {"proposal_id": proposal_id, "target_db": target_db, "sql": sql},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return _sha256_bytes(payload)


def _strip_trailing_semicolon(sql: str) -> str:
    return sql.strip().rstrip(";").strip()


def _validate_readonly_sql(sql: str, allowed_tables: Optional[Sequence[str]] = None) -> str:
    cleaned = _strip_trailing_semicolon(sql)
    if not cleaned:
        raise ValueError("empty SQL query")
    if ";" in cleaned:
        raise ValueError("multiple SQL statements are not allowed in read-only gate")
    if not _READONLY_START_RE.match(cleaned):
        raise ValueError("only SELECT / WITH / EXPLAIN read-only queries are permitted")
    if _WRITE_KEYWORD_RE.search(cleaned):
        raise ValueError("write or DDL keywords are forbidden in Read-Only DB Gate")
    if allowed_tables:
        allowed_set = {t.lower() for t in allowed_tables}
        referenced = {m.group(1).lower() for m in _TABLE_REF_RE.finditer(cleaned)}
        disallowed = sorted(referenced - allowed_set)
        if disallowed:
            raise ValueError(f"table(s) not in allowlist: {', '.join(disallowed)}")
    return cleaned


def _enforce_limit(sql: str, max_rows: int) -> str:
    if re.match(r"^\s*(EXPLAIN|PRAGMA)\b", sql, re.IGNORECASE):
        return sql
    m = _LIMIT_RE.search(sql)
    if m:
        requested = int(m.group(1))
        if requested > max_rows:
            return _LIMIT_RE.sub(f"LIMIT {max_rows}", sql, count=1)
        return sql
    return f"{sql} LIMIT {max_rows}"


def _connect_readonly(db_path: Path, timeout_sec: float) -> sqlite3.Connection:
    resolved = db_path.resolve()
    if not resolved.exists():
        raise FileNotFoundError(f"database not found: {resolved}")
    uri = f"file:{resolved}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=min(5.0, max(0.5, timeout_sec)))
    conn.row_factory = sqlite3.Row
    deadline = time.monotonic() + max(0.05, float(timeout_sec))

    def _progress() -> int:
        return 1 if time.monotonic() > deadline else 0

    conn.set_progress_handler(_progress, 1000)
    return conn


def run_readonly_query(
    db_path: Path,
    sql: str,
    max_rows: int = 200,
    timeout_sec: float = 3.0,
    allowed_tables: Optional[Sequence[str]] = None,
    masked_columns: Optional[Sequence[str]] = None,
    actor: str = "agent",
    audit_path: Optional[Path] = None,
    bypass_lexical_check: bool = False,
) -> Dict[str, Any]:
    """Execute a read-only SQL query under physical `?mode=ro`, LIMIT cap, timeout, and column masking."""
    mask_set = {c.lower() for c in (masked_columns if masked_columns is not None else _DEFAULT_MASKED_COLUMNS)}
    if bypass_lexical_check:
        effective_sql = _strip_trailing_semicolon(sql)
    else:
        validated = _validate_readonly_sql(sql, allowed_tables=allowed_tables)
        effective_sql = _enforce_limit(validated, max_rows=max(1, int(max_rows)))

    t0 = time.monotonic()
    conn = _connect_readonly(db_path, timeout_sec=timeout_sec)
    try:
        cur = conn.execute(effective_sql)
        cols = [d[0] for d in (cur.description or [])]
        raw_rows = cur.fetchmany(max(1, int(max_rows)))
        rows: List[Dict[str, Any]] = []
        for r in raw_rows:
            item: Dict[str, Any] = {}
            for col in cols:
                item[col] = "***MASKED***" if col.lower() in mask_set else r[col]
            rows.append(item)
    finally:
        conn.close()

    dur_ms = round((time.monotonic() - t0) * 1000.0, 2)
    if audit_path is not None:
        append_audit_entry(
            audit_path=audit_path,
            tool="ops-sql",
            actor=actor,
            action="readonly_query",
            decision="allowed",
            detail={"db": str(db_path.resolve()), "sql": effective_sql[:300], "row_count": len(rows), "duration_ms": dur_ms},
        )
    return {"columns": cols, "row_count": len(rows), "duration_ms": dur_ms, "rows": rows}


def _snapshot_table_counts(conn: sqlite3.Connection) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    tables = [
        r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
    ]
    for tbl in tables:
        safe_tbl = tbl.replace('"', '""')
        counts[tbl] = int(conn.execute(f'SELECT COUNT(*) FROM "{safe_tbl}"').fetchone()[0])
    return counts


def _sqlite_hot_backup(src_path: Path, dst_path: Path) -> None:
    """Create a consistent SQLite hot copy using the native Online Backup API."""
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    src_uri = f"file:{src_path.resolve()}?mode=ro"
    src = sqlite3.connect(src_uri, uri=True, timeout=5.0)
    dst = sqlite3.connect(str(dst_path), timeout=5.0)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()


def propose_change(
    db_path: Path,
    sql: str,
    out_path: Optional[Path] = None,
    actor: str = "agent",
    audit_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Run SQLite Shadow Dry-Run on a hot-copied temporary replica and emit a SHA-256 Change Proposal."""
    resolved = db_path.resolve()
    if not resolved.exists():
        raise FileNotFoundError(f"database not found: {resolved}")
    sql_clean = sql.strip()
    if not sql_clean:
        raise ValueError("empty change SQL")

    with tempfile.TemporaryDirectory(prefix="ops_sql_shadow_") as tmpdir:
        shadow_db = Path(tmpdir) / "shadow.sqlite"
        _sqlite_hot_backup(resolved, shadow_db)
        conn = sqlite3.connect(str(shadow_db), timeout=5.0)
        try:
            before_counts = _snapshot_table_counts(conn)
            before_changes = conn.total_changes
            t0 = time.monotonic()
            conn.executescript(sql_clean)
            dur_ms = round((time.monotonic() - t0) * 1000.0, 2)
            affected_rows = conn.total_changes - before_changes
            after_counts = _snapshot_table_counts(conn)
        finally:
            conn.close()

    all_tables = sorted(set(before_counts) | set(after_counts))
    table_diff: Dict[str, Dict[str, int]] = {}
    for tbl in all_tables:
        b, a = before_counts.get(tbl, 0), after_counts.get(tbl, 0)
        if b != a or tbl not in before_counts or tbl not in after_counts:
            table_diff[tbl] = {"before": b, "after": a, "delta": a - b}

    proposal_id = f"prop-{uuid.uuid4().hex[:12]}"
    proposal: Dict[str, Any] = {
        "proposal_id": proposal_id,
        "created_ts": round(time.time(), 6),
        "actor": (actor or "agent").strip().lower(),
        "target_db": str(resolved),
        "sql": sql_clean,
        "dry_run_summary": {
            "passed": True,
            "affected_rows": affected_rows,
            "duration_ms": dur_ms,
            "table_diff": table_diff,
        },
        "status": "pending_approval",
        "sha256": compute_proposal_sha256(proposal_id, str(resolved), sql_clean),
    }

    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(proposal, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if audit_path is not None:
        append_audit_entry(
            audit_path=audit_path,
            tool="ops-sql",
            actor=actor,
            action="shadow_dry_run_propose",
            decision="proposed",
            detail={
                "proposal_id": proposal_id,
                "target_db": str(resolved),
                "affected_rows": affected_rows,
                "sha256": proposal["sha256"],
            },
        )
    return proposal


def _is_in_freeze_window(freeze_window: Optional[str], now_dt: Optional[datetime] = None) -> bool:
    if not freeze_window or "-" not in freeze_window:
        return False
    start_s, end_s = [p.strip() for p in freeze_window.split("-", 1)]
    sh, sm = [int(x) for x in start_s.split(":", 1)]
    eh, em = [int(x) for x in end_s.split(":", 1)]
    dt = now_dt or datetime.now()
    cur_m = dt.hour * 60 + dt.minute
    start_m = sh * 60 + sm
    end_m = eh * 60 + em
    if start_m <= end_m:
        return start_m <= cur_m < end_m
    return cur_m >= start_m or cur_m < end_m


def apply_proposal(
    proposal_path: Path,
    approver: str,
    snapshot_dir: Optional[Path] = None,
    freeze_window: Optional[str] = None,
    force_break_glass: bool = False,
    now_dt: Optional[datetime] = None,
    audit_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Verify SHA-256 Change Proposal, take automatic Pre-Apply Snapshot, and apply SQL."""
    approver_norm = (approver or "").strip()
    if not approver_norm or approver_norm.lower() == "agent":
        raise PermissionError("apply requires an explicit human --approver (cannot be 'agent')")

    proposal = json.loads(proposal_path.read_text(encoding="utf-8"))
    expected_sha = compute_proposal_sha256(
        str(proposal["proposal_id"]),
        str(proposal["target_db"]),
        str(proposal["sql"]),
    )
    if proposal.get("sha256") != expected_sha:
        if audit_path is not None:
            append_audit_entry(
                audit_path=audit_path,
                tool="ops-sql",
                actor=approver_norm,
                action="apply_proposal",
                decision="blocked",
                detail={"proposal_id": proposal.get("proposal_id"), "reason": "sha256_mismatch"},
            )
        raise ValueError("Change Proposal SHA-256 mismatch: file was tampered after dry-run")

    if not force_break_glass and _is_in_freeze_window(freeze_window, now_dt=now_dt):
        if audit_path is not None:
            append_audit_entry(
                audit_path=audit_path,
                tool="ops-sql",
                actor=approver_norm,
                action="apply_proposal",
                decision="blocked",
                detail={"proposal_id": proposal["proposal_id"], "reason": f"freeze_window:{freeze_window}"},
            )
        raise PermissionError(f"blocked by business freeze window ({freeze_window}); retry outside window or use --force-break-glass")

    target_db = Path(proposal["target_db"])
    if not target_db.exists():
        raise FileNotFoundError(f"target database not found: {target_db}")

    snap_root = snapshot_dir or (target_db.parent / ".snapshots")
    snap_path = snap_root / f"{target_db.stem}.{proposal['proposal_id']}.preapply.sqlite"
    _sqlite_hot_backup(target_db, snap_path)
    snap_sha = _sha256_file(snap_path)

    conn = sqlite3.connect(str(target_db), timeout=5.0)
    try:
        before_changes = conn.total_changes
        t0 = time.monotonic()
        conn.executescript(proposal["sql"])
        dur_ms = round((time.monotonic() - t0) * 1000.0, 2)
        affected_rows = conn.total_changes - before_changes
    finally:
        conn.close()

    proposal["status"] = "applied"
    proposal["applied_ts"] = round(time.time(), 6)
    proposal["approver"] = approver_norm
    proposal["pre_apply_snapshot"] = {"path": str(snap_path), "sha256": snap_sha}
    proposal["applied_affected_rows"] = affected_rows
    proposal_path.write_text(json.dumps(proposal, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if audit_path is not None:
        append_audit_entry(
            audit_path=audit_path,
            tool="ops-sql",
            actor=approver_norm,
            action="apply_proposal",
            decision="applied",
            detail={
                "proposal_id": proposal["proposal_id"],
                "target_db": str(target_db),
                "affected_rows": affected_rows,
                "duration_ms": dur_ms,
                "snapshot_path": str(snap_path),
                "snapshot_sha256": snap_sha,
            },
        )
    return {
        "proposal_id": proposal["proposal_id"],
        "status": "applied",
        "affected_rows": affected_rows,
        "duration_ms": dur_ms,
        "pre_apply_snapshot": str(snap_path),
        "snapshot_sha256": snap_sha,
    }


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ops-sql", description="Edge Read-Only DB Gate + SQLite Shadow Dry-Run")
    p.add_argument("--audit-path", default=str(DEFAULT_AUDIT_PATH))
    sub = p.add_subparsers(dest="command", required=True)

    pq = sub.add_parser("query", help="Run a read-only SQL query (?mode=ro + LIMIT + timeout + masking)")
    pq.add_argument("--db", required=True)
    pq.add_argument("--sql", required=True)
    pq.add_argument("--max-rows", type=int, default=200)
    pq.add_argument("--timeout", type=float, default=3.0)
    pq.add_argument("--allow-tables", default="", help="Comma-separated table allowlist")
    pq.add_argument("--actor", default=os.environ.get("OPS_ACTOR", "agent"))

    pp = sub.add_parser("propose", help="Run Shadow Dry-Run on hot-copied replica and write Change Proposal")
    pp.add_argument("--db", required=True)
    pp.add_argument("--sql", required=True)
    pp.add_argument("--out", required=True, help="Output path for Change Proposal JSON")
    pp.add_argument("--actor", default=os.environ.get("OPS_ACTOR", "agent"))

    pa = sub.add_parser("apply", help="Verify Change Proposal SHA-256, take Pre-Apply Snapshot, and apply")
    pa.add_argument("--proposal", required=True)
    pa.add_argument("--approver", required=True, help="Human approver name (cannot be 'agent')")
    pa.add_argument("--snapshot-dir", default=None)
    pa.add_argument("--freeze-window", default=os.environ.get("OPS_SQL_FREEZE_WINDOW", ""))
    pa.add_argument("--force-break-glass", action="store_true")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    audit_path = Path(args.audit_path)
    try:
        if args.command == "query":
            allowed = [t.strip() for t in args.allow_tables.split(",") if t.strip()] or None
            res = run_readonly_query(
                db_path=Path(args.db),
                sql=args.sql,
                max_rows=args.max_rows,
                timeout_sec=args.timeout,
                allowed_tables=allowed,
                actor=args.actor,
                audit_path=audit_path,
            )
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return 0
        if args.command == "propose":
            res = propose_change(
                db_path=Path(args.db),
                sql=args.sql,
                out_path=Path(args.out),
                actor=args.actor,
                audit_path=audit_path,
            )
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return 0
        if args.command == "apply":
            res = apply_proposal(
                proposal_path=Path(args.proposal),
                approver=args.approver,
                snapshot_dir=Path(args.snapshot_dir) if args.snapshot_dir else None,
                freeze_window=args.freeze_window or None,
                force_break_glass=args.force_break_glass,
                audit_path=audit_path,
            )
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return 0
    except Exception as exc:
        sys.stderr.write(f"[ops-sql ERROR] {type(exc).__name__}: {exc}\n")
        return 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
