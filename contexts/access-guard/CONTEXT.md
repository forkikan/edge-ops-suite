# Access & Change Guard

Enforces physical privilege boundaries, command auditing, high-risk command blocking, read-only database access, and dry-run change proposals for both human operators and AI agents on low-memory edge hosts.

## Language

**Execution Wrapper**:
An on-demand CLI or SSH `ForceCommand` entrypoint that intercepts shell invocations, evaluates physical deny rules before execution, and records immutable audit metadata without running a resident daemon.
_Avoid_: bastion server, agent runner, remote executor

**Audit Trail**:
An append-only record of every intercepted command or database request (actor, origin tag, command/query, decision, exit status, duration) stored where the invoking operator or agent has no write or truncate permission.
_Avoid_: bash history, command log, debug log

**Read-Only DB Gate**:
A database query entrypoint that enforces read-only connections and table/column allowlists so operators and agents can inspect state without risking mutation or sensitive-field leakage.
_Avoid_: SQL client, DB proxy, query helper

**Change Proposal**:
A structured, non-executing artifact produced for any requested database or configuration mutation—containing the statement, dry-run/EXPLAIN output, blast radius, and rollback path—requiring explicit human approval before a separate executor applies it.
_Avoid_: migration script, auto-fix, patch

**Restricted SSH Key**:
A dedicated SSH key bound via `authorized_keys` `ForceCommand` to the `Execution Wrapper` with port/X11 forwarding disabled, ensuring agents and routine operators cannot bypass command interception or auditing.
_Avoid_: service account key, shared key, deploy key

**Break-Glass Key**:
A separate, human-held emergency SSH key that bypasses the `Execution Wrapper` so an operator can recover the edge host if guard configuration fails, never exposed to agents or routine automation.
_Avoid_: root key, admin key, backdoor

**Shadow Dry-Run**:
Executing a proposed SQL mutation inside a transaction against a hot-copied temporary replica of the target SQLite database to measure exact affected rows and constraint errors before human approval.
_Avoid_: syntax check, static lint, regex filter

**Pre-Apply Snapshot**:
An automatic SQLite `.backup` copy taken immediately before an approved `Change Proposal` is applied to production, guaranteeing a deterministic rollback point.
_Avoid_: periodic backup, dump file, checkpoint
