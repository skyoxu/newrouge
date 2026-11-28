---
title: 'Story 5.2：在无变更Task时正式采纳奖励规划'
type: 'feature'
created: '2026-11-26'
status: 'done'
review_loop_iteration: 1
baseline_commit: '9a061e4d09466e6f03ab09717cd8fdb91451fce1'
story_key: '5-2-在无变更task时正式采纳奖励规划'
context:
  - '{project-root}/AGENTS.md'
  - '{project-root}/_bmad-output/implementation-artifacts/b-route/epic-5-context.md'
  - '{project-root}/_bmad-output/implementation-artifacts/b-route/spec-2-10-formal-entrypoint.md'
  - '{project-root}/docs/adr/ADR-0040-b-route-stages-authority-and-activation.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** 若奖励生产命令与原生场景薄适配增量在前置 3A/3B 时依赖预创 Task、readiness 或 `draft`/`allow_unready` 旁路，便无法证明 B 路线无变更 Task 前置采纳成立。
**Approach:** 基于 5.1 累计来源与无变更 Task 基线，经正式平面 B 隔离 runner 执行 3A 全量记账与真实独立审计、3B `combat-reward-return` 语义规划与独立准入、Stage 6b 审阅及共享发布（`plan`/`policy`/`origins`/`receipt`/`catalog`），并交付只读复验与门禁正反例入口 `b-route-reward-adoption-verify`，保三联与玩法代码零改。

## Boundaries & Constraints

**Always:** 在 5.1 范围无实施 Task/readiness 且累计来源有效时执行 3A 记账与真实独立审计，确保奖励变化、既有约束与交接均有可定位 Requirement/验收意图或累计去向，全量不受首轮裁剪且缺口不当满足；执行 3B 规划与独立 admission，在同一 `combat-reward-return` 下明确受控命令、只读状态、C# 薄适配、绑定、独立 `Reward.tscn`、领取/拒绝/跳过/返回与验证目标，合法处理循环、`planned` 与无 Task，禁借 `draft`/`allow_unready` 或假接口过检；经共享服务发布 `plan`/`policy`/`origins`/`receipt`/`catalog`，保无 Task 输入身份、时序与旧 Flow 追溯，不造同义 Flow，不称 readiness 或运行 PASS；跨会话 `read --context` 与重复请求复验/no-op，重规划保差异与对齐，漂移/篡改/后编辑阻断且不改预算与原 proof；CLI、页面与观测一致展示已采纳范围（`3b_adopted_awaiting_3c`）、后续责任、恢复点与真实耗时/dispatch/复用/`unknown` 成本（禁提速/降本门槛，`workspace_preview` 零推进指针）；记录本次 3B 必需输入闭包并在隔离样本核对缺可选 Task 放行而缺来源/独立审计/治理或挪用历史 proof 阻断，零清空真实三联。
**Ask First:** 改 `workflow.md`、7 `FORMAL`、`CONTROL_PLANE_PATHS`、`.taskmaster/tasks/*.json` 或提前改业务源码。
**Never:** 创/改三联任务或 readiness；用 `draft`/`allow_unready` 或合成样本代真实采纳；并发平面 B runner 与 `agy`；切默认 B 或称运行 PASS。

## I/O & Edge-Case Matrix

| Scenario | Input | Expected | Error |
|---|---|---|---|
| SOURCE_3A_AUDIT | 累计来源与全量记账提议 | 覆盖全量块与去向，真实隔离审计通过 | 首轮裁剪、缺口当满足或阻断退出非零 |
| NATIVE_3B_ADMIT | 有效 3A 审计与 3B 合同 | 明确四部分、四分支、`planned` 与验证目标 | 掺 `task_id`/`allow_unready_draft` 阻断 |
| SHARED_PUBLISH | 准入候选、host review 与快照 | 发布 `plan`/`policy`/`origins`/`receipt`/`catalog` | 造同义 Flow、改三联或称 PASS 阻断 |
| REPLAY_AND_DRIFT | `read --context`、重复、重规划或篡改 | 同输入复验/no-op，重规划对齐，篡改阻断 | 覆写原 proof 或重置预算阻断 |
| CLI_PAGE_CLOSURE | 三端查询与隔离 3B 门禁正反例 | 状态与计量一致；缺可选 Task 放行，缺审计阻断 | 清空三联、推进指针或挪用 proof 阻断 |

</frozen-after-approval>

## Code Map

- `docs/planning/b-route/{catalog,policy,task-origins,plans/**,commits/**}`, `b-route-reward-source-set.json`, `_b_route_reward_no_task_adoption.py`, `verify_b_route_reward_no_task_adoption.py`, `test_b_route_reward_no_task_adoption.py`, `b-route-reward-no-task-adoption.md`

## Tasks & Acceptance

- [x] 平面 B 隔离 runner 完成 3A 全量记账/独立审计与 3B 规划及独立准入
- [x] Stage 6b host review 与共享 `prepare..publish` 及跨会话 `read --context`
- [x] `_b_route_reward_no_task_adoption.py`、CLI、`dev_cli*.py` 与三端一致性核验
- [x] `test_b_route_reward_no_task_adoption.py`、owner 文档、路由与 CI 对齐

**AC:** 无变更 Task 3A 审计、3B 准入与共享发布，跨会话/篡改阻断、三端一致与 3B 闭包通过，三联与玩法零改。

## Verification

- `logs/ci/2026-11-26/story-5-2-step4-triage.md`, `logs/ci/2026-11-26/story-5-2-step4-verify.log`, `logs/ci/2026-11-26/b-route-reward-adoption/live-verify-step4.json`

## Spec Change Log

- 2026-11-28: Loop 1 review fix-through (patch=6, defer=1, dismiss=1).

## Suggested Review Order

1. 3A/3B records 2. verifier/CLI 3. projection/tests 4. CI/docs
