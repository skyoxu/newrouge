---
title: 'Story 5.3：以存量增量路径承接真实任务和实施绑定'
type: 'feature'
created: '2026-11-28'
status: 'done'
review_loop_iteration: 1
baseline_commit: 'fa7f0cdb6b6bfbe116cf8436aa7174201b159d95'
story_key: '5-3-以存量增量路径承接真实任务和实施绑定'
context:
  - '{project-root}/AGENTS.md'
  - '{project-root}/_bmad-output/implementation-artifacts/b-route/epic-5-context.md'
  - '{project-root}/_bmad-output/implementation-artifacts/b-route/spec-5-2-formally-adopt-reward-plan-without-change-tasks.md'
  - '{project-root}/docs/adr/ADR-0040-b-route-stages-authority-and-activation.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** 5.2 完成无 Task 采纳后，若无法在保留 133 存量任务与累计 MVG 测试下仅针对真实缺口编译三联并走通 3C、Stage-4/5、Chapter 5 readiness 与 Chapter 6 门禁，便无法证明成熟 Flow 增量承接与前置采纳双路径衔接成立。
**Approach:** 基于 `PLAN-4ce0846fa35f4e91a84e2e32d8817285` 与 5.1 基线，经 `b-route-task-preview`、`b-route-task-compile`、`b-route-chapter4-binding`、`b-route-stage5-obligations`、`b-route-chapter5-readiness` 与 `b-route-chapter6-gate` 完成增量编译与绑定，并交付只读复验入口 `b-route-reward-binding-verify`。

## Boundaries & Constraints

**Always:** 仅为受控命令/只读状态/薄适配/绑定/验证新责任按真实 producer/consumer 边界生成或复用任务，保 `[61,83,84,85,114,115,128]` 及 133 存量 ID、状态、历史与累计测试，不预设任务数、不机械四拆、不重建旧 `done` 或令旧 `done` 抵新义务；经共享提交发布三联、`stage="3C"`/`"4"`/`"5"` binding、`origins`、receipt 与 `catalog`，保 `combat-reward-return`、验证 owner/路线成员键与适用计划集一致，使采纳前零 Task（rev 1）与增量承接（rev >= 2）双可追溯；Stage-4 按 M1 契约与 Overlay 核定受控命令、只读状态、唯一状态 owner、薄适配生命周期、`Reward.tscn` 人工区（`layout`/`art`/`animation`）、真实输入与测试责任，仅确有缺口才原始字节同步改 `Game.Core/Contracts` 与 Overlay，保 BCL-only 且禁无依据造 DTO；Stage-5 与 Chapter 5/6 合法处理 `planned`、未 `done` 与集成 owner（无自锁、不造假 API/节点），绑累计 manifest 与非 Flow 依据产有效 readiness；重复、恢复、状态推进或后编辑经公共服务复验（已完 `noop` 保活状态，未完查前像，禁直写 `tasks.json`）。
**Ask First:** 改 `workflow.md`、7 `FORMAL`、`CONTROL_PLANE_PATHS`、提前写 5.4/5.5 业务代码或减 MVG 义务。
**Never:** 改/删存量任务状态或历史；四拆或造同义 Task/Flow；直写 `tasks.json`；将 `planned` 当实现或切默认 B。

## I/O & Edge-Case Matrix

| Scenario | Input | Expected | Error |
|---|---|---|---|
| GAP_PREVIEW_3C | `1.json`、3A proof 与 5.1 盘点 | 复用 7 存量参考，仅为缺口产非四拆三联与 `3C` 绑定 | 改旧 ID/状态、四拆或旧 `done` 抵新义务阻断 |
| DUAL_LINEAGE | 发布 `3C` binding、`origins` 与 `catalog` | 保 `combat-reward-return` 与成员键，双路径可追溯 | 造同义 Flow/Task 或直写三联阻断 |
| STAGE4_ADEQUACY | M1 契约、Overlay 与四部分责任 | 核定 BCL-only 复用、唯一 owner、`planned` 与人工区 | 无依据造 DTO、掺 `Godot.*` 或侵人工区阻断 |
| STAGE5_CH5_GATE | `stage="4"`、manifest 与未 `done` 任务 | 发 `stage="5"`，产 readiness 并过 `b-route-chapter6-gate` | 自锁、逼先 `done`、`planned` 冒充或缺绑定阻断 |
| REPLAY_RECOVER | 重复、推进、中断或后编辑 | 已完 `noop` 保活状态，未完查前像前滚，篡改阻断 | 回写旧状态、跳前像或丢累计义务阻断 |

</frozen-after-approval>

## Code Map
- `.taskmaster/tasks/{tasks.json,tasks_gameplay.json}`, `docs/planning/b-route/{catalog.v1.json,task-origins.v1.json,bindings/**,commits/**}`
- `{_,verify_,test_}b_route_reward_incremental_binding.py`, `docs/workflows/b-route-reward-incremental-binding.md`

## Tasks & Acceptance
- [x] 5.1 兼容与 3.1/3.2 编译
- [x] 3.4/3.6 Stage-4/5 绑定
- [x] 3.7 readiness 与 3.8 Ch6 门禁
- [x] verifier/CLI/单测/文档/CI

**AC:** 保 133 存量，缺口编译、双路径、Stage-4/5、readiness、Ch6 及反例全绿。

## Verification
- `logs/ci/2026-11-28/story-5-3-step4-triage.md`
- `logs/ci/2026-11-28/story-5-3/subphase-4a-verify.log`
- `logs/ci/2026-11-28/story-5-3/subphase-4b-tail.log`
- `logs/ci/2026-11-28/b-route-reward-binding/live-verify-step4.json`

## Spec Change Log
- 2026-11-29: Loop 1 review fix-through (patch=13, defer=0, dismiss=1).

## Suggested Review Order
1. 3C/Stage-4/5 records & triplet 2. verifier/CLI 3. unit tests 4. CI/docs
