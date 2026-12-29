# edge-ops-suite

English: [README.md](README.md) | **简体中文**

面向受限边缘硬件（如 1 GB 内存 ARM64 NAS）的轻量级、零外部依赖运维套件。将企业级 SRE 运维体系按**物理权限边界**拆分落地，而非堆砌重量级单体平台（详见 [CONTEXT-MAP.zh-CN.md](./CONTEXT-MAP.zh-CN.md)）。

## 架构与限界上下文

1. **Observability（可观测性域）**（[CONTEXT.zh-CN.md](./contexts/observability/CONTEXT.zh-CN.md)）— 在兄弟仓库 `sentinel-lite` 中实现：
   - 指标采集（Prometheus `/metrics` + 内联 SVG 趋势图）、只读日志尾部抓取、多窗口 SLO Burn-Rate 与拓扑级联抑制、带护栏的 Tier 0/1/2 分级自愈。
   - 双模轻量链路追踪（`sentinel_core/tracing.py`、`spans` SQLite 表配 7 天 TTL、`Anomaly-First Sampling` 异常优先采样、内联 SVG 瀑布流、`/api/logs/tail?q=<trace_id>` 日志关联跳转以及离线 RCA 追踪挂载）。
   - 常驻内存占用：约 27 MB RSS（低于 40 MB 预算红线）。
2. **Access & Change Guard（访问与变更护栏域）**（[CONTEXT.zh-CN.md](./contexts/access-guard/CONTEXT.zh-CN.md)）— 在本仓库 `access_guard/` 中实现（**0 MB 常驻内存**，按需唤起）：
   - **`ops-exec`**（`access_guard/ops_exec.py`）：按需执行的 `Execution Wrapper` 与 OpenSSH `ForceCommand` 护栏，内置高危命令黑名单、`# from agent` 自动化标记以及基于哈希链的追加式防篡改审计日志（`Audit Trail`）。
   - **`ops-sql`**（`access_guard/ops_sql.py`）：只读数据库门禁（物理级 SQLite `?mode=ro`、`LIMIT` 上限、执行超时、表白名单与敏感列脱敏），基于热拷贝副本的 SQLite 影子演练（`Shadow Dry-Run`）并生成带 SHA-256 校验的变更提案（`Change Proposal`），以及人工审批执行（`apply`，自动校验哈希、检查业务封板窗口并先打 `Pre-Apply Snapshot` 快照）。
3. **Config & Delivery（配置与发布域）** *（预留）* — 预留给轻量级配置漂移检测；Git、CI 与容器镜像仓库全部保留在宿主机外（GitHub + 宿主机 `procd`/`systemd` + Docker）。

## 快速上手（Access & Change Guard）

```sh
# 1. 受控命令执行（自动写入哈希链防篡改审计日志）
PYTHONPATH=. python3 -m access_guard.ops_exec --actor agent -- uname -a
PYTHONPATH=. python3 -m access_guard.ops_exec --verify-audit

# 2. 只读 SQLite 查询（物理 ?mode=ro + LIMIT 上限 + 敏感列脱敏）
PYTHONPATH=. python3 -m access_guard.ops_sql query --db /path/to/app.db --sql "SELECT * FROM orders" --max-rows 50

# 3. 影子演练（Shadow Dry-Run）-> 生成带 SHA-256 校验的变更提案（不触碰生产库）
PYTHONPATH=. python3 -m access_guard.ops_sql propose --db /path/to/app.db --sql "UPDATE orders SET status='cancelled' WHERE id=1;" --out /tmp/change.json

# 4. 人工审批执行（校验 SHA-256、检查封板窗口、自动生成 Pre-Apply Snapshot 快照）
PYTHONPATH=. python3 -m access_guard.ops_sql apply --proposal /tmp/change.json --approver ops-admin --freeze-window "09:00-18:00"
```

## 运行测试

```sh
python3 -m unittest discover -s tests -v
```

## 架构决策记录（ADR）与文档

- [ADR-0001：采用套件拆分而非单体平台及边缘范围裁剪](./docs/adr/0001-suite-over-monolith-and-scope-cut.zh-CN.md)
- [ADR-0002：用双模轻量链路追踪替代 SkyWalking OAP](./docs/adr/0002-dual-mode-lightweight-tracing.zh-CN.md)
- [ADR-0003：在 Sentinel-Lite 进程内实施异常优先采样](./docs/adr/0003-anomaly-first-sampling-in-sentinel-process.zh-CN.md)
- [ADR-0004：OpenSSH ForceCommand 强制拦截与 SQLite 影子演练](./docs/adr/0004-ssh-forced-command-and-shadow-dry-run.zh-CN.md)
- [SSH ForceCommand 与应急逃生通道（Break-Glass）配置指南](./docs/ssh-forcecommand-setup.zh-CN.md)
