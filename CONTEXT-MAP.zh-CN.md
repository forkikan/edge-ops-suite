# 上下文映射（Context Map）

English: [CONTEXT-MAP.md](CONTEXT-MAP.md) | **简体中文**

`edge-ops-suite` 将典型的企业级运维体系映射到一台 1 GB 内存的 ARM64 边缘宿主机上，通过按**物理权限边界**拆分职责域来实现，而非构建重量级单体运维平台。

## 限界上下文

- [Observability（可观测性域）](./contexts/observability/CONTEXT.zh-CN.md)：负责主机/服务指标采集、有界只读日志尾部读取与轻量链路追踪，执行多窗口 SLO 拓扑级联抑制，并在本地护栏内实施有界自愈（由 `sentinel-lite` 承载）。
- [Access & Change Guard（访问与变更护栏域）](./contexts/access-guard/CONTEXT.zh-CN.md)：面向人工运维与 AI Agent 强制实施物理级命令审计、高危命令拦截、只读数据库访问与变更影子演练提案（轻量级 JumpServer + Archery）。
- **Config & Delivery（配置与发布域）** *（预留）*：负责离线前置质量门禁、业务窗口封板冻结、仅快进（fast-forward-only）发布以及未来的轻量级配置漂移检测。

## 上下文关系

- **Observability → Access & Change Guard**：严格**只读关联**。Observability 可以采集或展示聚合计数与只读审计引用，但**绝不允许**通过 Access & Change Guard 触发命令执行或数据库变更。
- **Observability ↔ Config & Delivery**：共享只读契约（`trace_id`、Prometheus `/metrics` 以及用于 RCA 根因分析的近期 `git log` 发布标记）。
- **Access & Change Guard → Config & Delivery**：Access & Change Guard 拦截绕过仅快进发布流程或违反当前业务封板窗口的带外直接变更操作。
