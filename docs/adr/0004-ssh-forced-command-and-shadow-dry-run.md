---
status: accepted
---

# SSH ForceCommand Enforcement and SQLite Shadow Dry-Run

Command interception for agents and routine operators is physically enforced at the SSH layer via a `Restricted SSH Key` bound to `Execution Wrapper` (`ForceCommand`), with `Audit Trail` written to an append-only path the caller cannot delete or truncate, while retaining a separate human-only `Break-Glass Key`. Database mutations are never executed directly by `Read-Only DB Gate`; instead, they undergo a `Shadow Dry-Run` against a hot-copied temporary SQLite replica to produce a checksummed `Change Proposal`, which a separate approver applies only after taking a `Pre-Apply Snapshot`.

## Considered Options

- **Advisory CLI wrapper without SSH `ForceCommand` (rejected)**: Easily bypassed by direct shell commands, violating the platform-enforced guardrail principle.
- **Static regex SQL review without dry-run (rejected)**: Misses real constraint failures and cannot report exact affected row counts; SQLite edge databases are small enough (KB to tens of MB) that real replica execution completes in milliseconds.

## Consequences

- Agents cannot bypass command auditing or directly mutate production SQLite files even if prompt-injected.
- Human operators retain an explicit emergency recovery path (`Break-Glass Key`) without weakening day-to-day agent isolation.
- Proposal checksums (SHA-256) prevent tampering between review and execution.
