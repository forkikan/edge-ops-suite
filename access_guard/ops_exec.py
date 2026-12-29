#!/usr/bin/env python3
"""ops-exec: On-demand Execution Wrapper & SSH ForceCommand guardrail (0 MB resident)."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from typing import List, Optional, Tuple

from access_guard.audit import append_audit_entry, verify_audit_chain

DEFAULT_AUDIT_PATH = Path(os.environ.get("OPS_AUDIT_PATH", str(Path.home() / ".edge-ops" / "audit.jsonl")))

# High-risk command deny rules (pattern, human-readable reason)
DENY_RULES: List[Tuple[re.Pattern[str], str]] = [
    (re.compile(r"(^|[;&|\s])rm\s+-[a-zA-Z]*r[a-zA-Z]*f[a-zA-Z]*\s+(/($|\s)|/\*|\*|\.\.)"), "destructive recursive delete"),
    (re.compile(r"(^|[;&|\s])rm\s+-[a-zA-Z]*f[a-zA-Z]*r[a-zA-Z]*\s+(/($|\s)|/\*|\*|\.\.)"), "destructive recursive delete"),
    (re.compile(r"(^|[;&|\s])(mkfs(\.[a-z0-9]+)?|fdisk|parted|wipefs)\b"), "disk formatting / partition mutation"),
    (re.compile(r"(^|[;&|\s])dd\s+.*\bof=/dev/"), "raw block device overwrite"),
    (re.compile(r"(^|[;&|\s])(shutdown|reboot|halt|poweroff|init\s+[06])\b"), "host power-state change"),
    (re.compile(r"(^|[;&|\s])chmod\s+.*-R\s+777\s+/"), "recursive root permission wipe"),
    (re.compile(r"(^|[;&|\s])kill\s+-9\s+1(\s|$)"), "kill PID 1"),
    (re.compile(r"(curl|wget)\b[^|]*\|\s*(sh|bash|zsh|python3?)\b"), "remote pipe-to-shell execution"),
    (re.compile(r"authorized_keys|sshd_config"), "SSH key/daemon configuration tampering"),
    (re.compile(r"(^|[;&|\s])sqlite3\b.*\b(insert|update|delete|drop|alter|vacuum|replace)\b", re.IGNORECASE), "direct SQLite mutation (must use ops-sql propose/apply)"),
    (re.compile(r":\(\)\s*\{\s*:\|:\s*&\s*\}\s*;"), "fork bomb"),
]


def check_command_policy(
    command: str,
    audit_path: Optional[Path] = None,
    extra_deny_patterns: Optional[List[str]] = None,
) -> Tuple[bool, str]:
    """Validate a shell command against high-risk deny rules and audit-log self-protection.

    Returns (allowed, reason).
    """
    cmd = (command or "").strip()
    if not cmd:
        return False, "empty command"

    # Protect the audit trail file itself from truncation/deletion/overwrite
    if audit_path is not None:
        audit_str = str(audit_path)
        audit_name = audit_path.name
        if audit_str in cmd or (audit_name in cmd and re.search(r"\b(rm|mv|truncate|sed\s+-i|tee)\b|>", cmd)):
            return False, f"tampering with Audit Trail ({audit_name}) is forbidden"

    for pat, reason in DENY_RULES:
        if pat.search(cmd):
            return False, f"blocked by high-risk deny rule: {reason}"

    for raw_pat in extra_deny_patterns or []:
        if re.search(raw_pat, cmd):
            return False, f"blocked by custom deny pattern: {raw_pat}"

    return True, "allowed"


def execute_guarded(
    command: str,
    actor: str = "agent",
    audit_path: Path = DEFAULT_AUDIT_PATH,
    timeout_sec: float = 30.0,
    dry_run: bool = False,
    cwd: Optional[str] = None,
) -> Tuple[int, str, str, dict]:
    """Check policy, write tamper-evident Audit Trail entry, and run command if allowed."""
    actor_norm = (actor or "agent").strip().lower()
    tag = f"# from {actor_norm}"
    tagged_cmd = command if tag in command else f"{command} {tag}"
    allowed, reason = check_command_policy(command, audit_path=audit_path)

    if not allowed:
        entry = append_audit_entry(
            audit_path=audit_path,
            tool="ops-exec",
            actor=actor_norm,
            action="exec",
            decision="blocked",
            detail={"command": tagged_cmd, "reason": reason, "cwd": cwd or os.getcwd(), "exit_code": 126},
        )
        return 126, "", f"[ops-exec BLOCKED] {reason}\n", entry

    if dry_run:
        entry = append_audit_entry(
            audit_path=audit_path,
            tool="ops-exec",
            actor=actor_norm,
            action="exec_dry_run",
            decision="allowed",
            detail={"command": tagged_cmd, "reason": "dry_run", "cwd": cwd or os.getcwd(), "exit_code": 0},
        )
        return 0, f"[ops-exec DRY-RUN] would run: {tagged_cmd}\n", "", entry

    t0 = time.monotonic()
    try:
        proc = subprocess.run(
            command,
            shell=True,
            cwd=cwd or None,
            capture_output=True,
            text=True,
            timeout=timeout_sec,
        )
        rc, out, err = proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as exc:
        rc = 124
        out = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = f"[ops-exec TIMEOUT] exceeded {timeout_sec}s\n"
    dur_ms = round((time.monotonic() - t0) * 1000.0, 2)

    entry = append_audit_entry(
        audit_path=audit_path,
        tool="ops-exec",
        actor=actor_norm,
        action="exec",
        decision="allowed",
        detail={
            "command": tagged_cmd,
            "reason": reason,
            "cwd": cwd or os.getcwd(),
            "exit_code": rc,
            "duration_ms": dur_ms,
        },
    )
    return rc, out, err, entry


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ops-exec", description="Edge Execution Wrapper & SSH ForceCommand guardrail")
    p.add_argument("--actor", default=os.environ.get("OPS_ACTOR", "agent"), help="Caller identity: agent | human")
    p.add_argument("--audit-path", default=str(DEFAULT_AUDIT_PATH), help="Append-only Audit Trail JSONL path")
    p.add_argument("--timeout", type=float, default=30.0, help="Command timeout in seconds")
    p.add_argument("--dry-run", action="store_true", help="Check policy & audit without executing")
    p.add_argument("--ssh-forced", action="store_true", help="Read command from SSH_ORIGINAL_COMMAND (for ForceCommand)")
    p.add_argument("--verify-audit", action="store_true", help="Verify hash-chain integrity of the Audit Trail and exit")
    p.add_argument("cmd", nargs=argparse.REMAINDER, help="Command to execute (when not using --ssh-forced)")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    audit_path = Path(args.audit_path)

    if args.verify_audit:
        ok, cnt, err = verify_audit_chain(audit_path)
        print(json.dumps({"valid": ok, "entries": cnt, "error": err}, ensure_ascii=False))
        return 0 if ok else 2

    if args.ssh_forced:
        command = os.environ.get("SSH_ORIGINAL_COMMAND", "").strip()
        if not command:
            sys.stderr.write("[ops-exec BLOCKED] interactive shell disabled for Restricted SSH Key (no SSH_ORIGINAL_COMMAND)\n")
            append_audit_entry(
                audit_path=audit_path,
                tool="ops-exec",
                actor=args.actor,
                action="ssh_interactive_shell",
                decision="blocked",
                detail={"reason": "interactive shell disabled under ForceCommand"},
            )
            return 126
    else:
        raw_parts = list(args.cmd)
        if raw_parts and raw_parts[0] == "--":
            raw_parts = raw_parts[1:]
        command = " ".join(raw_parts).strip()

    rc, out, err, _ = execute_guarded(
        command=command,
        actor=args.actor,
        audit_path=audit_path,
        timeout_sec=args.timeout,
        dry_run=args.dry_run,
    )
    if out:
        sys.stdout.write(out)
    if err:
        sys.stderr.write(err)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
