---
title: 'Story 5.6：使奖励重入与Continue沿既有存档边界恢复'
type: 'feature'
created: '2026-11-30'
status: 'done'
review_loop_iteration: 1
baseline_commit: '190530d118caaa717f4262c5ac4140d5c664559a'
story_key: '5-6-使奖励重入与continue沿既有存档边界恢复'
context:
  - '{project-root}/AGENTS.md'
  - '{project-root}/_bmad-output/implementation-artifacts/b-route/epic-5-context.md'
  - '{project-root}/_bmad-output/implementation-artifacts/b-route/spec-5-5-native-reward-scene-csharp-thin-adapter.md'
  - '{project-root}/docs/adr/ADR-0032-save-resume-determinism.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** 5.4 与 5.5 已交付受控命令和 `Reward.tscn` C# 薄适配，但退出重入与跨会话主菜单 `Continue`（`user://autosave_slot.json`）尚未贯通 `ValidateAndRestoreContinue` 与 ADR-0032 双边界原子存档恢复。
**Approach:** 将受控状态与薄适配生命周期接入 `RewardProductionSessionBridge`、`MainMenu.cs` 及 `Main.gd` 单槽自动存档/Continue 链，按 ADR-0032 回归锁定候选恢复、结算幂等、原子写失败保旧档与坏档 fail-closed 阻断，并交付 xUnit/GdUnit4 回归与 `b-route-reward-continue-verify`。

## Boundaries & Constraints

**Always:** 守 ADR-0032 单槽自动存档与双奖励边界（边界 1 `reward_lock:<contextId>` 首锁落盘、边界 2 `reward_settled:<contextId>` 单次确认/跳过落盘），禁新增战斗中间态保存（`combat*` 仍回战斗初态）；重入或经真实 `Continue` 读 `reward_lock:*` 时重建 `RewardSceneThinAdapter` 并读同一 `RewardProductionStateOwner`，保 `stable_ids`、`display_order`、`provenance` 与未决条目一致，可重选但零重抽/零重滚，纯 UI 零推进 RNG 且不改 `run`/`combat`/`event`/`loot` 流；结算后重入或读 `reward_settled:*` 零重复发奖或写回，幂等回 `Map`/`Settlement`，适配重建不获新权限且零可变字典恢复；原子写失败保上一有效 autosave；`Continue` 遇 `Corrupt`、`VersionIncompatible` 或 `ValidationFailed` 按门禁 fail-closed 阻断，不改磁盘原档并暴露错误类别与 `ReturnToTitle`/`StartNewRun`；保既有 Offer/Save 测试，区分引擎动作与夹具证据，留 5.7 整合与人工责任，恒 `runtime_verified=false` 且零刷 Knowledge。
**Ask First:** 改全游戏保存 schema、改 `Reward.tscn` 字节、改 Combat/Map 规则或关闭安全/迁移测试。
**Never:** 增战斗检查点；用可变字典恢复状态；坏档静默回退或拼异快照报告冒充累计 PASS。

## I/O & Edge-Case Matrix

| Scenario | Input | Expected | Error |
|---|---|---|---|
| REENTRY_CONTINUE_LOCK | 首锁后重入或经 `Continue` 读 `reward_lock:*` | 重建薄适配恢复一致候选、顺序与 provenance，可重选且零重抽/改 RNG | 候选漂移、顺序改变或纯 UI 推进 RNG 阻断 |
| SETTLED_IDEMPOTENT | 结算重复请求、适配重建或读 `reward_settled:*` | 零重复发奖与额外写回，幂等回 `Map`/`Settlement`，无新权限 | 二次发牌/加金或字典恢复阻断 |
| BOUNDARY_AND_ATOMIC | 战斗中断、奖励回 Map 或模拟写失败 | `combat*` 回初态，奖励仅写双边界，写失败保留上一有效 autosave | 战斗中间态落盘或半写覆盖有效档阻断 |
| CORRUPT_FAIL_CLOSED | `Continue` 读损坏、不兼容或篡改存档 | 分类门禁阻断，不改磁盘坏档，展示错误与回主菜单/新开局 | 伪成功进场、覆盖坏档或关测试阻断 |

</frozen-after-approval>

## Code Map
- `Game.Godot/Scripts/{Reward/{RewardProductionSessionBridge,RewardSceneThinAdapter},UI/MainMenu}.cs`, `Main.gd`
- `Game.Core.Tests/Services/Reward/RewardContinueBoundaryRecoveryTests.cs`, `Tests.Godot/tests/Scenes/Reward/test_reward_continue_and_reentry_boundary.gd`
- `scripts/python/{_b_route_reward_continue_recovery,verify_b_route_reward_continue_recovery,tests/test_b_route_reward_continue_recovery}.py`, `docs/workflows/b-route-reward-continue-recovery.md`

## Tasks & Acceptance
- [x] 贯通 `RewardProductionSessionBridge`/`MainMenu.cs`/`Main.gd` 双边界原子存档与 `Continue` 门禁
- [x] 原子保存失败保旧档，坏档/不兼容/篡改 fail-closed 阻断且零覆写原档
- [x] xUnit (`45/45`) 与 GdUnit4 (`29/29`) 正常/反例及既有 Offer/Save 测试全绿
- [x] 交付 `b-route-reward-continue-verify`、单测、文档及消费者/CI 对齐

**AC:** 重入与 `Continue` 沿 ADR-0032 恢复一致候选与单次结算，坏档 fail-closed 阻断，xUnit/GdUnit4 与复验门禁全绿。

## Verification
- `logs/ci/2026-11-30/{story-5-6-step4-triage.md,story-5-6-step4-verify.log}`
- `logs/ci/2026-11-30/story-5-6/{continue-handoff-step4.json,xunit-step4.trx}` & `report_130/results.xml`

## Spec Change Log
- 2026-11-30: Loop 1 fix-through (`patch=7`, `defer=0`, `dismiss=3`).

## Suggested Review Order
1. Bridge/MainMenu/Adapter/`Main.gd` 2. xUnit/GdUnit4 3. verifier/tests 4. CI/triage
