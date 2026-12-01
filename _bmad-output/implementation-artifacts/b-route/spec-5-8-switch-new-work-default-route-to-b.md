---
title: 'Story 5.8：在证据齐备后切换新增需求默认入口为B'
type: 'feature'
created: '2026-11-30'
status: 'done'
review_loop_iteration: 1
baseline_commit: '1bb9a4089d96b926d7280e958cce0a3d15a7b3df'
story_key: '5-8-在证据齐备后切换新增需求默认入口为b'
context:
  - '{project-root}/AGENTS.md'
  - '{project-root}/_bmad-output/implementation-artifacts/b-route/epic-5-context.md'
  - '{project-root}/_bmad-output/implementation-artifacts/b-route/spec-5-7-windows-real-input-reward-dual-path-evidence.md'
  - '{project-root}/docs/adr/ADR-0040-b-route-stages-authority-and-activation.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** 4.9 消费者对齐、4.10 Windows 故障矩阵与 5.7 奖励双路径实测已齐备，但 `policy.v1.json` 仍为 `default_route: "A"`，新增需求尚未默认受治理走 B。
**Approach:** 复验切换前置与冻结 A 边界，先在隔离工作区完成绑定候选与合同版本的切换/补偿演练，再经共享 journal/receipt/`catalog.v1.json` 提交 `policy_revision: 2`（`default_route: "B"`、`a_write_allowed: true`），同步全部生产者/消费者/文档/Skill 并交付 `b-route-default-switch-verify`。

## Boundaries & Constraints

**Always:** 实际切换前逐项复验 5.7 Windows/Godot/C# 双路径实证、4.10 故障恢复矩阵、4.9 消费者/格式/文档一致性与治理审阅并绑定当前输入/前像摘要；复验冻结 A 边界（`policy.frozen_a_refs`、`task-origins.v1.json`、有界 `allowed_a_operations`），保合法 `status` 推进与完整 `origins` 反向映射，禁 B 对象删标识降回 A；先在隔离工作区对规范化候选策略、目标 scope 与合同版本执行切换/补偿演练（证补偿保留后编辑、当前 Task 状态与 B 来源，演练不推进真实 `catalog` 或发布指针）；经公共提交服务发布 `policy.v1.json`（`default_route: "B"`、`a_write_allowed: true`），重复同内容 `no-op`，同 ID 异内容或未知后编辑阻断；新增需求在 CLI/页面/Skill/生产者默认走 B，缺 B 依据统一拒绝，合法非 Flow 按有效采纳与其他验证及实际影响处理，不给当前 Task 或专用集成 owner 加自身 `done` 死锁；同步 `AGENTS.md`、CLI help、Skill 与版本化迁移说明，预览零推发布指针，诚实声明 `a_write_compatibility_retired=false` 且不宣称整游戏已验收。
**Ask First:** 撤除存量冻结 A 写兼容、修改 7 个 `FORMAL` schema、修改 `workflow.md` 或执行远端发布。
**Never:** 未演练或前置缺失强切默认 B；借删日志/改旧状态求切换；把默认 B 等同 A 已退役。

## I/O & Edge-Case Matrix

| Scenario | Input | Expected | Error |
|---|---|---|---|
| PRE_SWITCH_REHEARSAL | 复验 4.9/4.10/5.7 后在隔离区跑切换与补偿演练 | 绑定候选/scope/合同版本，补偿保后编辑与 B 来源，零动真实指针 | 缺前置、演练失败或候选漂移阻断切换 |
| GOVERNED_POLICY_COMMIT | 经 journal/receipt/`catalog` 提交 `default_route: "B"` | 发布 `policy_revision: 2`，旧冻结 A 保有界运行，重放同内容 `no-op` | 同 ID 异内容、锁冲突或未知后编辑阻断 |
| POST_SWITCH_ENFORCEMENT | 新增需求或缺源/缺绑定/缺 manifest B 对象经各入口执行 | 统一默认走 B 并缺证拒绝；合法非 Flow 与集成 owner 正常放行 | 退回先定 Task、标签旁路或自依赖死锁阻断 |
| SURFACE_AND_DOC_SYNC | 读取 CLI/页面/Skill/`AGENTS.md`/消费者对齐 | 展示已切 B 与仍活跃 A 边界，`a_write_compatibility_retired=false` | 宣称 A 已退役、推进 main 指针或口径不符阻断 |

</frozen-after-approval>

## Code Map

- `docs/planning/b-route/{policy.v1.json,default-switch-record.v1.json,schemas/policy-switch-operation.schema.json}`
- `scripts/python/{_b_route_default_switch,verify_b_route_default_switch,tests/test_b_route_default_switch}.py`
- `scripts/python/{_b_route_consumer_alignment,_b_route_commit,_planning_apply_journal,dev_cli,dev_cli_builders}.py`
- `AGENTS.md`, `.agents/skills/**/SKILL.md`, `docs/workflows/b-route-default-switch.md`

## Tasks & Acceptance

- [x] 实现受控策略切换/补偿演练与前置复验服务 `_b_route_default_switch.py`
- [x] 在隔离区完成演练并经公共 journal/receipt/`catalog` 发布 `policy.v1.json`（`default_route: "B"`）
- [x] 同步生产者/消费者门禁、`AGENTS.md`、Skills、文档与前向兼容状态标志
- [x] 交付 `b-route-default-switch-verify`、单测及 CI 接线

**AC:** 新增需求默认走 B，冻结存量 A 有界保留，切换/补偿演练与全入口一致性核验全绿。

## Verification

- `dev_cli.py b-route-default-switch-verify`, `b-route-consumer-alignment`, `logs/ci/2026-11-30/story-5-8-step3-verify.log`, `logs/ci/2026-12-01/story-5-8-step4-verify.log`

## Review Summary

- Step 4 multi-lens review (`[PATCH-1..5]`, `[DEFER]`, `[DISMISS]`) closed in `logs/ci/2026-12-01/story-5-8-step4-triage.md` and verified green in `logs/ci/2026-12-01/story-5-8-step4-verify.log`.
