---
title: 'Story 5.10：在条件成熟后实际撤权并清理A写入兼容'
type: 'feature'
created: '2026-12-01'
status: 'done'
review_loop_iteration: 1
baseline_commit: '2fbe071899a45e2f86ea10641143f0910e504fea'
story_key: '5-10-在条件成熟后实际撤权并清理a写入兼容'
context:
  - '{project-root}/AGENTS.md'
  - '{project-root}/_bmad-output/implementation-artifacts/b-route/epic-5-context.md'
  - '{project-root}/_bmad-output/implementation-artifacts/b-route/spec-5-9-a-exit-eligibility-and-unified-gate.md'
  - '{project-root}/docs/adr/ADR-0040-b-route-stages-authority-and-activation.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** 5.9 已交付只读 A 退出资格统一门禁且真实仓库因活跃/历史未证存量 A 处于 `blocked`，尚缺受审阅策略撤权服务与真实条件未成熟时的有界阻断护栏。
**Approach:** 实现受 5.9 门禁实时前置守护的治理撤权服务 `_b_route_a_revocation.py` 与 `b-route-a-revocation`：在 `allowed` 隔离夹具验证经 journal/receipt/`catalog` 发布 `a_write_allowed: false`、全写入口拒 A 写且保历史只读与后编辑恢复；在真实 `newrouge` 因 5.9 阻断而诚实拒绝实际撤权与源码删除，保持本 Story `blocked` 及默认 B 有效。

## Boundaries & Constraints

**Always:** 实际撤权前实时调用 5.9 门禁复验当前依据、冻结审阅/政策/目标前像及完整适用 scope（禁以夹具、历史盘点或旧缓存替代）；当活跃 A 未完/未迁入或依据未证时保持本 Story `blocked`，列出未满足条件与责任，保留冻结有效 A 的有界实施/恢复及已有消费者的兼容代码，不改 Task `status` 凑退出，不提前实现范围外 Flow，维持 5.8 新增默认 B；在资格与审阅有效的隔离环境经公共 journal/最小 receipt/`catalog` 发布 `a_write_allowed: false`，各真实写入口以撤权原因拒 A 写操作且禁删标识或换入口旁路，策略 journal 绝不充当源码删除器，保 B 来源、成熟 ID/状态/历史与历史只读解释；中断、后编辑或重复执行按前后像与 receipt 恢复或 `no-op`，未知冲突停止且不还原旧 `before` 覆盖后编辑；唯有实际撤权、代码清理与历史读取三者真实满足才可报 5.10 完成，真实仓库本轮必须保持 `5-10: blocked` 且 `epic-5: in-progress`。
**Ask First:** 在真实仓库未满足 5.9 退出条件时强行撤除 A 写权限或删除仍有合法消费者的 A 兼容代码。
**Never:** 把 journal 扩为任意源码删除器；用 5.9 门禁功能验收抵扣 5.10 实际退役；隐藏待办退出责任。

## I/O & Edge-Case Matrix

| Scenario | Input | Expected | Error |
|---|---|---|---|
| LIVE_REPO_BOUNDED_BLOCK | 在当前 `newrouge` 调用 `b-route-a-revocation` | 实时命中 5.9 `blocked`，拒撤权与删码，维持默认 B 与 `5-10: blocked` | 强撤 A、删活跃兼容层或虚报 `done` 阻断 |
| FIXTURE_GOVERNED_REVOKE | 在 5.9 `allowed` 且审阅有效的隔离夹具提交撤权 | 经 journal/receipt/`catalog` 设 `a_write_allowed: false`，全写入口拒 A 写并保只读 | 旁路写入口、删 B 标识或 journal 删源码阻断 |
| INTERRUPT_AND_POST_EDIT | 撤权中断恢复、重复同内容或发生后编辑冲突 | 匹配恢复或 `no-op`，冲突停止并保后编辑与当前 Task 进度 | 用旧 `before` 覆盖后编辑或伪造完成阻断 |
| COMPLETION_TRUTH_GATE | 核对 5.10 完成声明与三要件（撤权/清理/只读） | 缺任一要件即保未完成/blocked，不以 5.9 通过抵扣 5.10 | 部分完成报 A 已退出或关停 Epic 5 阻断 |

</frozen-after-approval>

## Code Map

- `docs/planning/b-route/schemas/a-revocation-operation.schema.json`
- `scripts/python/{_b_route_a_revocation,revoke_b_route_a_compatibility,_b_route_a_exit_gate,tests/test_b_route_a_revocation}.py`
- `scripts/python/{_b_route_task_resolver,_b_route_chapter6_gate,_b_route_chapter6_recovery,plan_mvg,plan_capabilities}.py`
- `scripts/python/{_b_route_commit,_b_route_commit_projection,_planning_apply_journal,_b_route_consumer_alignment,dev_cli,dev_cli_builders}.py`
- `docs/workflows/b-route-a-revocation.md`, `AGENTS.md`, `.github/workflows/b-route-runtime-deterministic.yml`

## Tasks & Acceptance

- [x] 实现受 5.9 实时门禁守护的策略撤权与完成三要件核验服务 `_b_route_a_revocation.py`
- [x] 在隔离夹具验证受治理撤权、全写入口拒 A 写、历史只读保留及中断/后编辑恢复
- [x] 在真实 `newrouge` 验证有界阻断（零撤权、零删码、保默认 B 与 `5-10: blocked`）
- [x] 完成 `b-route-a-revocation`、文档、消费者对齐、单测、Step 4 修复与 CI 接线

**AC:** 隔离夹具撤权闭环与后编辑恢复全绿，真实仓库诚实阻断并保 `5-10: blocked`，门禁全绿。

## Verification

- `dev_cli.py b-route-a-revocation --verify-bounded-block`, `test_b_route_a_revocation.py` & `logs/ci/2026-12-01/story-5-10-step4-verify.log`
