# MVG 路由与原子修复执行计划

- Title: mvg-routing-atomic-repair
- Status: done
- Branch: main
- Git Head: c8db15a8
- Goal: fix MVG routing allocation spread, patch pollution, and projection mismatch with candidate-level routing and atomic acceptance
- Scope: `_bmad-output/implementation-artifacts/spec-mvg-routing-atomic-repair.md`, MVG planning routing/repair scripts, four owning docs
- Current step: archived after route repair admission state commit
- Last completed step: reproduced routing defects, implemented candidate-level routing and atomic acceptance, and synced owning docs
- Stop-loss: do not run full model workflows, mutate upstream authority/runtime state, or restart services
- Next action: none (historical execution plan completed and committed in c8db15a8)
- Recovery command: n/a (historical completed plan; no live run to resume)
- Open questions: none (closed upon commit c8db15a8)
- Exit criteria: targeted GREEN regression and independent review recorded under `logs/ci/2026-10-10/mvg-routing-repair/`
- Related ADRs: ADR-0005
- Related decision logs: n/a (historical MVG repair note; no separate decision log created)
- Related task id(s): n/a (MVG routing harness repair across planning pipeline; not tied to a single Taskmaster task)
- Related run id: n/a (historical fixture-driven repair without a single Chapter 6 pipeline run id)
- Related latest.json: n/a (historical MVG routing repair; no task-scoped latest.json generated)
- Related pipeline artifacts: `logs/ci/2026-10-10/mvg-routing-repair/`

用户已批准 `_bmad-output/implementation-artifacts/spec-mvg-routing-atomic-repair.md` 的范围。

1. 自包含 fixture 复现分配扩散、补丁污染和投影失配，保存 RED。
2. 候选级 LLM 路由与 CLI schema 强制分段边界。
3. 最终结构投影前置，原子接纳受限修复，统一修复计数。
4. 即时独立补位及硬调用预算，保存定向 GREEN 并审查。

当前阶段：已复现路由遗漏、重复、越界与旧哈希补丁问题，实施候选级路由及原子接纳；四处 owning 文档已同步，等待代码回归与独立审查。按 ADR-0005 和 run-protocol 保存证据到 `logs/ci/2026-10-10/mvg-routing-repair/`。

不执行完整模型工作流；不更改任何上游权威或运行时状态；不提交、不重启服务。
