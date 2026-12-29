---
status: accepted
---

# ADR-0004：OpenSSH ForceCommand 强制拦截与 SQLite 影子演练

English: [0004-ssh-forced-command-and-shadow-dry-run.md](0004-ssh-forced-command-and-shadow-dry-run.md) | **简体中文**

针对 AI Agent 与日常运维人员的命令拦截在 SSH 物理层强制执行：通过将 `Restricted SSH Key`（受限密钥）绑定至 `Execution Wrapper`（`ForceCommand`），并将 `Audit Trail`（防篡改审计链）写入调用方无法删除或截断的追加式路径；同时为人类保留独立的应急 `Break-Glass Key`（逃生密钥）。任何数据库写变更绝不经由 `Read-Only DB Gate` 直接执行，而是先在热拷贝的临时 SQLite 副本上运行 `Shadow Dry-Run`（影子演练）并生成带校验和的 `Change Proposal`（变更提案），再由独立审批人在自动生成 `Pre-Apply Snapshot`（变更前快照）后落地执行。

## 备选方案评估

- **不绑定 SSH `ForceCommand` 的软性 CLI 包装器（已拒绝）**：极易被直接执行的 Shell 命令绕过，违背「平台强制护栏」设计原则。
- **仅靠正则静态扫描的 SQL 审核（已拒绝）**：无法发现真实的表结构/外键约束冲突，也无法报告精确受影响行数；而边缘节点上的 SQLite 数据库体积通常在 KB 到几十 MB 级，在真实副本上跑一遍演练仅需毫秒级耗时。

## 架构后果

- 即使 AI Agent 遭遇提示词注入（Prompt Injection），也无法绕过命令审计或直接篡改生产 SQLite 文件。
- 人类运维人员保留了清晰的应急抢修通道（`Break-Glass Key`），且不会削弱日常 Agent 隔离强度。
- 提案内置 SHA-256 校验和，彻底杜绝「审批时看的内容」与「实际执行语句」之间被篡改的可能。
