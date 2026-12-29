# SSH `ForceCommand` & `Break-Glass Key` Setup (ADR-0004)

This guide configures physical SSH-layer enforcement on an edge Linux/OpenWrt host so that agents and routine operators cannot bypass `ops-exec` or tamper with the `Audit Trail`, while preserving an explicit human emergency path.

## 1. Two Separate SSH Keys

Generate two distinct Ed25519 keys on the operator workstation:

- **`Restricted SSH Key`** (`~/.ssh/id_ed25519_agent`): used by AI agents and routine automation. Bound to `ops-exec --ssh-forced`.
- **`Break-Glass Key`** (`~/.ssh/id_ed25519_breakglass`): passphrase-protected, human-only emergency key (never exposed to agent configs or environment variables).

## 2. Bind `Restricted SSH Key` in `~/.ssh/authorized_keys`

On the edge host, prefix the `Restricted SSH Key` line with OpenSSH `command=` and forwarding restrictions:

```text
command="/usr/bin/python3 /opt/edge-ops-suite/access_guard/ops_exec.py --ssh-forced --actor agent --audit-path /var/log/edge-ops/audit.jsonl",no-port-forwarding,no-X11-forwarding,no-agent-forwarding,no-pty ssh-ed25519 AAAA... agent-restricted
```

Add the human-only `Break-Glass Key` on a separate line (without `command=`):

```text
ssh-ed25519 AAAA... human-breakglass-only
```

## 3. Protect the Append-Only `Audit Trail`

Create a dedicated audit log directory writable by the wrapper and protected from truncation/deletion:

```sh
sudo mkdir -p /var/log/edge-ops
sudo touch /var/log/edge-ops/audit.jsonl
sudo chmod 0640 /var/log/edge-ops/audit.jsonl
# On ext4/xfs Linux hosts (optional physical append-only lock):
sudo chattr +a /var/log/edge-ops/audit.jsonl
```

Verify hash-chain integrity at any time:

```sh
PYTHONPATH=/opt/edge-ops-suite python3 -m access_guard.ops_exec --verify-audit --audit-path /var/log/edge-ops/audit.jsonl
```
