---
title: 'Story 5.4：实现奖励受控生产命令与只读状态边界'
type: 'feature'
created: '2026-11-29'
status: 'done'
review_loop_iteration: 1
baseline_commit: '5ded2a5b4828c5750aeb0b09b040684131069416'
story_key: '5-4-实现奖励受控生产命令与只读状态边界'
context:
  - '{project-root}/AGENTS.md'
  - '{project-root}/_bmad-output/implementation-artifacts/b-route/epic-5-context.md'
  - '{project-root}/_bmad-output/implementation-artifacts/b-route/spec-5-3-incremental-reward-task-and-implementation-binding.md'
  - '{project-root}/docs/adr/ADR-0032-save-resume-determinism.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** 5.3 已发布 Producer Task `134` 与 Stage-4/5 定义，但奖励领取、跳过与返回仍耦合于 GDScript `ResolveRewardForTest` 与可变字典，缺少纯 C# BCL-only 受控命令与不可变只读状态。
**Approach:** 经 Task `134` 门禁放行后，复用 `DeterministicOfferService`、`RewardRouteOwnershipService` 及 M1 契约，在 `Game.Core/Services/Reward/**` 实现唯一 owner `RewardProductionStateOwner`、不可变快照 `RewardPresentationSnapshot` 与受控命令 `RewardProductionCommandService`，并交付 xUnit 测试与局部交接核验入口 `b-route-reward-core-verify`。

## Boundaries & Constraints

**Always:** 核验 Task `134` 门禁资格；`Game.Core` 与 `Game.Core/Contracts` 保持 100% BCL-only（零 `Godot.*`、零三方包）；进入锁定、`confirm`、`skip`、`route-return` 与 Continue 校验沿唯一写入口与单一 owner `RewardProductionStateOwner` 裁决，不复制规则到 UI/适配且不建并行状态；`RewardPresentationSnapshot` 用 `ReadOnlyCollection` 深拷贝封装，防返回引用或字典篡改；分离夹具构造与玩家动作（零 `*ForTest` 生产入口、零破坏性 `cancel`）；满足四分支与幂等（有效未结算 `confirm` `1` 次写回并发 `RewardOfferSelectedEvent`；缺选/越界/重复拒绝且 `0` 额外写回；清高亮或预览保 `OfferLockSnapshot` 与 RNG 不变；未结算 `skip` `1` 次写回、零发牌并发 `RewardOfferSkippedEvent`；已结算返回幂等解析 `Map` 或 Boss `Settlement` `1` 次跳转）；复用 M1 契约、零无依据新 DTO，保稳定测试；局部证据与待实现 5.5 责任存 `logs/**`，恒 `runtime_verified=false` 且零刷 Knowledge。
**Ask First:** 改 `Game.Core/Contracts/**`、`08-Contracts-M1.md`、提前改 `Reward.tscn`/`RewardScene.gd`（属 5.5）或删测试。
**Never:** 在 `Game.Core` 引 `Godot.*`；暴露可变集合；加破坏性 `cancel` 或新奖励数值；称真实引擎输入或 Flow PASS。

## I/O & Edge-Case Matrix

| Scenario | Input | Expected | Error |
|---|---|---|---|
| ENTER_READONLY | `contextId` + `OfferItem[]` + `OfferProvenance`；读快照 | 首锁候选与顺序并写边界 1 快照；重入/读取零重抽与零改 RNG；快照不可变 | 空 `contextId`/空候选/非法 `rng_stream` 拒绝且零半提交 |
| CONFIRM_IDEMPOTENT | 未结算有效索引首次 `confirm`；结算后重复 | 首次 `1` 次写回并发 `RewardOfferSelectedEvent`；重复拒绝（`0` 额外写回） | 越界、缺选或未知 `contextId` 返错误码且状态不变 |
| SKIP_AND_PREVIEW | 未结算 `skip`（无选/高亮/附带索引）；预览 | `skip` `1` 次写回、零发牌并发 `RewardOfferSkippedEvent`；预览零写回与零改 RNG | 已结算重复 `skip` 拒绝且不覆盖原结论 |
| ROUTE_AND_HANDOFF | 已结算/未结算 `route-return` 与局部交接 | 已结算幂等解析唯一 `Map`/`Settlement`（`TotalTransitions == 1`）；记录 5.5 待办 | 未结算强跳阻断；局部单测冒充 Flow PASS 阻断 |

</frozen-after-approval>

## Code Map
- `Game.Core/Services/Reward/{RewardProductionStateOwner,RewardProductionCommandService,RewardPresentationSnapshot}.cs`
- `Game.Core.Tests/{Services/Reward/RewardProductionCommandServiceTests,Domain/RelicContractsBoundaryTests,Tasks/Task0030AcceptanceTests}.cs`
- `scripts/python/{_b_route_reward_core_commands,verify_b_route_reward_core_commands,_b_route_consumer_alignment}.py`, `tests/test_b_route_{reward_core_commands,runtime_ci}.py`
- `.github/workflows/b-route-runtime-deterministic.yml`, `docs/workflows/b-route-reward-core-commands.md`

## Tasks & Acceptance
- [x] Task `134` 门禁与 `RewardProductionStateOwner`/`RewardPresentationSnapshot`
- [x] 纯 BCL-only `RewardProductionCommandService`
- [x] `Game.Core.Tests` xUnit 覆盖（`19/19`，全量 `1385/1385`）
- [x] `b-route-reward-core-verify`、单测、文档及消费者对齐

**AC:** 纯 BCL-only 命令与只读状态过 xUnit 与门禁，四分支幂等、契约复用及交接成立且 `runtime_verified=false`。

## Verification
- `logs/ci/2026-11-29/story-5-4-step4-triage.md`
- `logs/ci/2026-11-29/story-5-4-step4-verify.log`
- `logs/ci/2026-11-29/story-5-4/core-handoff-step4.json`

## Spec Change Log
- 2026-11-29: Loop 1 review fix-through (`patch=7`, `defer=0`, `dismiss=4`).

## Suggested Review Order
1. `Game.Core/Services/Reward/*` 2. xUnit tests 3. verifier/tests 4. CI/alignment/triage
