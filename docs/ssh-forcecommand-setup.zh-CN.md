# SSH `ForceCommand` 与 `Break-Glass Key` 应急通道配置指南（ADR-0004）

English: [ssh-forcecommand-setup.md](ssh-forcecommand-setup.md) | **简体中文**

本指南用于在边缘 Linux / OpenWrt 宿主机上配置 SSH 物理层强制拦截，确保 AI Agent 与日常运维无法绕过 `ops-exec` 或篡改 `Audit Trail`（防篡改审计链），同时为人类保留显式的应急逃生通道。

## 1. 生成两把相互独立的 SSH 密钥

在运维工作站上生成两把独立的 Ed25519 密钥：

- **`Restricted SSH Key`（受限密钥）**（`~/.ssh/id_ed25519_agent`）：供 AI Agent 与日常自动化任务使用，强绑定到 `ops-exec --ssh-forced`。
- **`Break-Glass Key`（应急逃生密钥）**（`~/.ssh/id_ed25519_breakglass`）：设置强口令保护、仅限人类应急抢修使用（绝不写入任何 Agent 配置或环境变量）。

## 2. 在 `~/.ssh/authorized_keys` 中绑定 `Restricted SSH Key`

在边缘宿主机上，为 `Restricted SSH Key` 这一行添加 OpenSSH `command=` 前缀及转发禁用选项：

```text
command="/usr/bin/python3 /opt/edge-ops-suite/access_guard/ops_exec.py --ssh-forced --actor agent --audit-path /var/log/edge-ops/audit.jsonl",no-port-forwarding,no-X11-forwarding,no-agent-forwarding,no-pty ssh-ed25519 AAAA... agent-restricted
```

将人类专用的 `Break-Glass Key` 单独写在另一行（不加 `command=`）：

```text
ssh-ed25519 AAAA... human-breakglass-only
```

## 3. 保护追加式 `Audit Trail` 防篡改审计链

创建专用审计日志目录，确保仅包装器可写，并禁止截断或删除：

```sh
sudo mkdir -p /var/log/edge-ops
sudo touch /var/log/edge-ops/audit.jsonl
sudo chmod 0640 /var/log/edge-ops/audit.jsonl
# 在 ext4/xfs 文件系统的 Linux 宿主机上（可选物理只追加锁）：
sudo chattr +a /var/log/edge-ops/audit.jsonl
```

可随时校验审计日志的哈希链完整性：

```sh
PYTHONPATH=/opt/edge-ops-suite python3 -m access_guard.ops_exec --verify-audit --audit-path /var/log/edge-ops/audit.jsonl
```
