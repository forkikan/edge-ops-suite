"""Append-only hash-chained Audit Trail for Access & Change Guard (zero external deps)."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Tuple
import uuid

GENESIS_HASH = "0" * 64


def _canonical_json(obj: Dict[str, Any]) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def compute_entry_hash(entry_without_hash: Dict[str, Any]) -> str:
    return hashlib.sha256(_canonical_json(entry_without_hash).encode("utf-8")).hexdigest()


def _read_last_hash(audit_path: Path) -> str:
    if not audit_path.exists() or audit_path.stat().st_size == 0:
        return GENESIS_HASH
    last_line = ""
    with open(audit_path, "rb") as f:
        f.seek(0, os.SEEK_END)
        pos = f.tell()
        chunk_size = min(pos, 8192)
        f.seek(pos - chunk_size)
        lines = f.read(chunk_size).decode("utf-8", errors="replace").splitlines()
        for ln in reversed(lines):
            if ln.strip():
                last_line = ln.strip()
                break
    if not last_line:
        return GENESIS_HASH
    try:
        return str(json.loads(last_line).get("entry_hash") or GENESIS_HASH)
    except Exception:
        return GENESIS_HASH


def append_audit_entry(
    audit_path: Path,
    tool: str,
    actor: str,
    action: str,
    decision: str,
    detail: Dict[str, Any],
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """Append a tamper-evident hash-chained JSONL entry using O_APPEND."""
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    prev_hash = _read_last_hash(audit_path)
    ts = float(now_ts if now_ts is not None else time.time())
    actor_norm = (actor or "agent").strip().lower()
    entry: Dict[str, Any] = {
        "event_id": uuid.uuid4().hex[:16],
        "ts": round(ts, 6),
        "tool": tool,
        "actor": actor_norm,
        "tag": f"# from {actor_norm}",
        "action": action,
        "decision": decision,
        "detail": detail,
        "prev_hash": prev_hash,
    }
    entry["entry_hash"] = compute_entry_hash(entry)
    line = (_canonical_json(entry) + "\n").encode("utf-8")
    fd = os.open(str(audit_path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o640)
    try:
        os.write(fd, line)
    finally:
        os.close(fd)
    return entry


def verify_audit_chain(audit_path: Path) -> Tuple[bool, int, Optional[str]]:
    """Verify hash-chain integrity of an Audit Trail JSONL file.

    Returns (valid, entry_count, error_reason).
    """
    if not audit_path.exists():
        return True, 0, None
    expected_prev = GENESIS_HASH
    count = 0
    with open(audit_path, "r", encoding="utf-8") as f:
        for lineno, raw in enumerate(f, start=1):
            ln = raw.strip()
            if not ln:
                continue
            count += 1
            try:
                obj = json.loads(ln)
            except json.JSONDecodeError as exc:
                return False, count, f"line {lineno}: invalid JSON ({exc})"
            if obj.get("prev_hash") != expected_prev:
                return False, count, f"line {lineno}: prev_hash mismatch (chain broken or deleted entry)"
            claimed = obj.get("entry_hash")
            body = {k: v for k, v in obj.items() if k != "entry_hash"}
            actual = compute_entry_hash(body)
            if claimed != actual:
                return False, count, f"line {lineno}: entry_hash mismatch (tampered entry)"
            expected_prev = actual
    return True, count, None


def read_audit_entries(audit_path: Path, limit: int = 50) -> List[Dict[str, Any]]:
    if not audit_path.exists():
        return []
    out: List[Dict[str, Any]] = []
    with open(audit_path, "r", encoding="utf-8") as f:
        for raw in f:
            ln = raw.strip()
            if ln:
                try:
                    out.append(json.loads(ln))
                except json.JSONDecodeError:
                    continue
    return out[-max(1, limit):]
