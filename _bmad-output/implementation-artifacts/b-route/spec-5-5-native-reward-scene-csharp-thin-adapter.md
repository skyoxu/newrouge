---
title: 'Story 5.5：将原生Reward场景接入必要C#薄适配'
type: 'feature'
created: '2026-11-30'
status: 'done'
review_loop_iteration: 1
baseline_commit: '4eea5a30b95fcc2aa8aeada6dfa7fe120e451402'
story_key: '5-5-将原生reward场景接入必要c-薄适配'
context:
  - '{project-root}/AGENTS.md'
  - '{project-root}/_bmad-output/implementation-artifacts/b-route/epic-5-context.md'
  - '{project-root}/_bmad-output/implementation-artifacts/b-route/spec-5-4-reward-controlled-production-commands-and-readonly-state.md'
  - '{project-root}/docs/gdd/ui-gdd-flow.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** 5.4 已交付 `Game.Core` 生产命令与只读状态，但独立 `Game.Godot/Scenes/Reward.tscn` 及 `RewardScene.gd`/`Main.gd` 生产路径仍经 `*ForTest` 与可变字典读写，尚未通过 C# 薄适配接入同一边界。
**Approach:** 核验 Task `135` 门禁后，实现 `Game.Godot/Scripts/Reward/RewardSceneThinAdapter.cs` 接入原生 `Reward.tscn` 与 `RewardScene.gd`/`Main.gd`，解除生产路径对 `*ForTest` 与可变字典的耦合（保留 `*ForTest` 作测试隔离入口并委托同一权威 owner），保护人工区，补齐 GdUnit4 测试与 `b-route-chapter7-slice` 收口。

## Boundaries & Constraints

**Always:** 核验 Task `135` 门禁；保 `Reward.tscn` 独立 route-owned 场景与字节级人工区（`layout`/`art`/`animation`）、三卡槽、纹理及中英翻译键；`RewardSceneThinAdapter` 仅做原生控件转发、不可变快照渲染、重复提交保护与拒绝反馈，禁复制领域裁决或直写状态；`RewardScene.gd` 与 `Main.gd` 生产链禁调 `ResolveRewardForTest`、`SkipRemainingRewardsForTest`、UI `*ForTest`、`GetRewardOfferSnapshotForScene` 可变字典或 `_reward_selection_state_by_context`，既有 `*ForTest` 仅供测试并共享 `RewardProductionStateOwner`；首次有效 `confirm`/`skip` `1` 次写回，重复提交 `0` 额外写回且回 `Map`/`Settlement` `1` 次跳转，纯 UI 零重抽且零改 RNG；缺连接/类型错配/拒绝显式阻断或反馈；分级存静态、编译、场景方法与真实引擎输入证据，过 `b-route-chapter7-slice`，保 5.6 Continue 与 5.7 整合及人工签收责任，恒 `flow_completed=false` 且零刷 Knowledge。
**Ask First:** 改 `Reward.tscn` 人工区或资源、改 Combat/Map/Shop 非奖励逻辑、改 `Game.Core/Contracts/**` 或删测试。
**Never:** 将 `Reward` 塞入 Combat HUD；全仓迁 GDScript；生产路径留 `*ForTest` 后门或称全 Flow/累计 PASS。

## I/O & Edge-Case Matrix

| Scenario | Input | Expected | Error |
|---|---|---|---|
| NATIVE_ROUTE_BIND | 进入 `Reward.tscn` 挂接薄适配 | 保原生场景与人工区，从只读快照渲染并绑定按钮 | 缺控件/类型错配显式阻断，禁假节点 |
| REAL_UI_CONFIRM_SKIP | 点击选卡、`Confirm`、`Skip` 或 `Back` | 调 5.4 生产命令，首次 `1` 次写回并回 `Map`/`Settlement` | 未选确认或拒绝显式反馈且零写回/跳转 |
| DUP_SUBMIT_GUARD | 完成后重复点击确认、跳过或返回 | 本地保护与幂等生效，`0` 额外写回、零重抽、`1` 次跳转 | 重复发牌、二次记节点或字典绕过阻断 |
| CH7_SLICE_HANDOFF | 跑 GdUnit4、`b-route-chapter7-slice` 与复验 CLI | 分级存静态/编译/真实输入证据，Task `135` 可回链 | 冒充人工签收、提前称 5.6/5.7 完成或刷 Knowledge 阻断 |

</frozen-after-approval>

## Code Map
- `Game.Godot/Scripts/Reward/{RewardSceneThinAdapter,RewardProductionSessionBridge}.cs`, `Scenes/Reward.tscn`, `Scripts/{RewardScene,Main}.gd`
- `Tests.Godot/tests/Scenes/Reward/test_reward_thin_adapter_production_flow.gd`, `scripts/python/{_b_route_reward_thin_adapter,verify_b_route_reward_thin_adapter,tests/test_b_route_reward_thin_adapter}.py`, `docs/workflows/b-route-reward-thin-adapter.md`

## Tasks & Acceptance
- [x] Task `135` 门禁与 `RewardSceneThinAdapter.cs` 接入 `Reward.tscn`
- [x] 解耦 `RewardScene.gd`/`Main.gd` 生产 `*ForTest` 与可变字典，保人工区
- [x] Godot 4.5.1 GdUnit4 4 套件（`21/21`）验证真实控件、防重提与路由返回
- [x] `b-route-chapter7-slice`、`b-route-reward-adapter-verify`、单测、文档与 CI 对齐

**AC:** 原生 `Reward.tscn` 经 C# 薄适配接入 5.4 命令并解耦生产 `*ForTest`，人工区保留，GdUnit4 与 Chapter 7 全绿且 `runtime_verified=false`。

## Verification
- `logs/ci/2026-11-30/story-5-5-step4-triage.md`, `story-5-5-step4-verify.log`
- `logs/ci/2026-11-30/story-5-5/{chapter7-slice-report-step4,adapter-handoff-step4}.json`

## Spec Change Log
- 2026-11-30: Loop 1 review fix-through (`patch=9`, `defer=0`, `dismiss=3`).

## Suggested Review Order
1. `RewardSceneThinAdapter`/`RewardProductionSessionBridge` & `RewardScene`/`Main.gd` 2. GdUnit4 suite 3. verifier/tests 4. CI/triage
