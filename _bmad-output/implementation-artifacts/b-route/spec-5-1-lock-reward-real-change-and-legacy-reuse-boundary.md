---
title: 'Story 5.1：固定奖励真实变更与存量复用边界'
type: 'feature'
created: '2026-11-26'
status: 'done'
review_loop_iteration: 1
baseline_commit: '8fc12b5210235a17af2152e514bfa177291d69c1'
story_key: '5-1-固定奖励真实变更与存量复用边界'
context:
  - '{project-root}/AGENTS.md'
  - '{project-root}/_bmad-output/implementation-artifacts/b-route/epic-5-context.md'
  - '{project-root}/docs/adr/ADR-0040-b-route-stages-authority-and-activation.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** 启动奖励前置 3A/3B 规划前，若不基于当前源码、M1 Overlay、契约、累计 manifest 与存量三联锁定 `combat-reward-return` 的真实生产缺口与复用边界，易滑向 Combat/Map 重构、无依据 DTO/同义 Flow 膨胀或预先篡改成熟 Task。
**Approach:** 新增只读模块 `_b_route_reward_scope_inventory.py` 与 `b-route-reward-scope`，版本化落盘累计来源增量文档 `docs/gdd/GDD-NEWROUGE-REWARD-PRODUCTION-ADAPTER-V1.md`（纳入 `chapter3-source-set.json` 保原累计来源）及最小定义 `docs/planning/b-route/reward-scope-baseline.v1.json`，原证据留 `logs/**`，零预创实施 Task、零改玩法源码。

## Boundaries & Constraints

**Always:** 定位当前仓库与 `combat-reward-return`，保实际分支/输入身份、现有 Requirement/Flow/Task/测试映射及真正需改的生产命令/只读状态/C# 适配责任，固定 `[61,83,84,85,114,115,128]` 仅作盘点参考而非新 Task 清单或必重建数量；针对 `RewardScene.gd`/`Main.gd` 中 `ResolveRewardForTest` 字符串与可变状态读取，明确生产链改用受治理命令、只读状态与必要 C# 薄适配并保留原领域 owner 与路由责任，禁凭命名或旧接口断言整 Flow 已失败，禁预冻未来 API 名/类名/节点路径；保 `combat-reward-return` 身份、独立 route-owned `Reward.tscn`、Map 返回归属、锁定候选及顺序、RNG/存档与人工场景区，禁扩为 Combat/Map 重构、全仓 GDScript 迁移、玩法/美术重设计或同义 Flow；保存新增/变更 Requirement 尚无实施 Task 与 readiness 的规划前证明，旧 Task/实现仅辅助复用，禁删成熟 Task 造零 Task 外观或先建假 Task/witness；优先复用 M1 Overlay 与 `Game.Core/Contracts`（`OfferLockSnapshot`/`OfferProvenance`/奖励事件），仅真实公共变化才列待更新项，禁机械新建 DTO/事件/接口；最小定义入库，原始证据留 `logs/**`。
**Ask First:** 改 `workflow.md`、7 FORMAL、`CONTROL_PLANE_PATHS`、`.taskmaster/tasks/*.json` 或提前改业务源码。
**Never:** 在 5.1 预创/删改三联任务或建假 readiness；凭 `ForTest` 名判整 Flow 失败或预冻类名/API 名；扩玩法/Combat/Map 或建同义 Flow；造无依据 DTO。

## I/O & Edge-Case Matrix

| Scenario | Input | Expected | Error |
|---|---|---|---|
| REUSE_GAP_MAP | 源码、Overlay、契约、manifest 与 7 个存量 Task | 保分支/输入身份、映射与真实替换责任；7 ID 仅作盘点参考 | 当新任务数或改三联阻断 |
| REPLACE_BOUNDARY | `RewardScene.gd`/`Main.gd` 字符串调用与字典读取 | 定受控命令/只读状态/C# 薄适配边界；不判整 Flow 失败、不预冻 API 名 | 判 Flow 失败或硬锁未来 API/节点名阻断 |
| FLOW_SCOPE_GUARD | 战斗进独立 Reward 领取/跳过回 Map | 保 `combat-reward-return`、route-owned、候选锁定、RNG/存档与人工区 | 扩 Combat/Map、改玩法或建同义 Flow 阻断 |
| PRE_TASK_PROOF | 新增奖励适配来源与当前三联/readiness | 证变更尚无实施 Task/readiness，保全部存量 Task 原状 | 删成熟 Task 造零 Task 或先建假 Task 阻断 |
| CONTRACT_MINIMAL | M1 Overlay、`OfferLockSnapshot` 与奖励事件 | 优先复用现有契约，最小定义入库，原始证据排他写 `logs/**` | 机械新增无依据 DTO 或覆写旧报告阻断 |

</frozen-after-approval>

## Code Map

- `_b_route_reward_scope_inventory.py`, `inventory_b_route_reward_scope.py`, `GDD-NEWROUGE-REWARD-PRODUCTION-ADAPTER-V1.md`, `reward-scope-baseline.v1.json`, `chapter3-source-set.json`

## Tasks & Acceptance

- [x] 累计新增 GDD 与 `chapter3-source-set.json`
- [x] `_b_route_reward_scope_inventory.py`, CLI, `dev_cli*.py`, `reward-scope-baseline.v1.json`
- [x] 单测, owner 文档, `AGENTS.md`, CI/入口对齐

**AC:** 锁定真实替换与 7 存量参考边界，不判整 Flow 失败且不预冻 API 名，保 `combat-reward-return` 与人工/存档边界，证变更尚无实施 Task 且三联零改，复用现有契约并最小版本化落盘。

## Verification

- `logs/ci/2026-11-26/story-5-1-step4-triage.md`, `story-5-1-final-verify.log`

## Spec Change Log

- `2026-11-26`: Loop 1 P-01..P-06 (`patch=6`): EOL baseline, 5-group AC-2, 31 tracked+handoffs, 2-level no_reparse (3B plans sep), strict UTF-8, CI/alignment.

## Suggested Review Order

1. GDD/source-set 2. inventory/CLI 3. baseline/tests 4. alignment/CI/docs
