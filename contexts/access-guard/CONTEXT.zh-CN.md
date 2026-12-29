# Access & Change Guard（访问与变更护栏域）

English: [CONTEXT.md](CONTEXT.md) | **简体中文**

在低内存边缘宿主机上，面向人工运维与 AI Agent 强制执行物理权限边界、命令审计、高危命令拦截、只读数据库门禁以及变更影子演练提案。

## 统一语言（Ubiquitous Language）

**Execution Wrapper（受控执行包装器）**：
按需唤起的 CLI 或 OpenSSH `ForceCommand` 入口，在真正执行前拦截 Shell 调用、评估物理级黑名单拒绝规则，并记录不可篡改的审计元数据，且不常驻任何后台守护进程。
_避免使用_：bastion server、agent runner、remote executor

**Audit Trail（防篡改审计链）**：
针对每一条被拦截的命令或数据库请求生成的追加式记录（包含执行者、来源标记、命令/查询内容、判定决策、退出码、耗时），存储在调用方（运维人员或 Agent）无权修改或截断的路径中。
_避免使用_：bash history、command log、debug log

**Read-Only DB Gate（只读数据库门禁）**：
强制使用只读连接及表/列白名单的数据库查询入口，使运维人员和 Agent 可以排查状态，同时杜绝误写篡改或敏感字段泄露风险。
_避免使用_：SQL client、DB proxy、query helper

**Change Proposal（变更提案）**：
针对任何数据库或配置写操作生成的结构化、非执行型制品——包含待执行语句、影子演练/EXPLAIN 输出、影响面评估与回滚路径，必须经过明确人工审批后，由独立的执行器负责落地。
_避免使用_：migration script、auto-fix、patch

**Restricted SSH Key（受限 SSH 密钥）**：
在 `authorized_keys` 中通过 `ForceCommand` 强绑定到 `Execution Wrapper` 且禁用端口转发/X11 转发的专用 SSH 密钥，确保 Agent 与日常运维无法绕过命令拦截与审计。
_避免使用_：service account key、shared key、deploy key

**Break-Glass Key（应急逃生密钥）**：
仅由人类持有、绕过 `Execution Wrapper` 的独立应急 SSH 密钥，用于在护栏配置故障时抢修边缘宿主机，绝不暴露给 Agent 或日常自动化脚本。
_避免使用_：root key、admin key、backdoor

**Shadow Dry-Run（影子演练）**：
将目标 SQLite 数据库热拷贝出一份临时副本，在副本事务内真实执行待变更 SQL，从而在人工审批前精确测量受影响行数与约束报错。
_避免使用_：syntax check、static lint、regex filter

**Pre-Apply Snapshot（变更前快照）**：
在已审批的 `Change Proposal` 正式写入生产库前瞬间自动生成的 SQLite `.backup` 副本，确保拥有确定性的秒级回滚点。
_避免使用_：periodic backup、dump file、checkpoint
