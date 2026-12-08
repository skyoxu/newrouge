# B 路线只读统一 A 退出资格门禁（Story 5.9）

本文是 Story 5.9 的 owner 说明。本能力基于当前 Taskmaster 三联、`docs/planning/b-route/policy.v1.json`（含 `frozen_a_refs` 与 `switch_boundary`）、`docs/planning/b-route/task-origins.v1.json`、`docs/planning/b-route/catalog.v1.json`、未决 pending 操作（`_planning_apply_journal.active_operation_inventory` 与旧 Capability/MVG journal）以及 Story 4.9 消费者对齐（`_b_route_consumer_alignment`），严格只读核对旧 A 写入兼容的退出资格，准确区分 `allowed`、`blocked`、`unknown` 与漂移失效 `stale`，并暴露 `evaluate_a_exit_eligibility(root, prior_eligibility=..., require_scope_leases=...)` 供 Story 5.10 受治理写者在实际应用边界复用。

- 稳定公共入口：`py -3 -B scripts/python/dev_cli.py b-route-a-exit-gate [--root <root>] [--reconsume <prior-allow.json>] [--require-scope-leases] [--require-allowed] [--report <logs/**/*.json>]`
- 直接脚本入口：`py -3 -B scripts/python/check_b_route_a_exit_gate.py [--root <root>] [--reconsume <prior-allow.json>] [--require-scope-leases] [--require-allowed] [--report <logs/**/*.json>]`
- 禁止标志：严格只读，拒绝 `--apply`、`--revoke`、`--retire-a`、`--delete-code`、`--write`、`--commit`、`--publish`、`--mutate-tasks`、`--write-tasks`、`--set-status`、`--force`、`--use-cached-allow`、`--draft`、`--allow-unready`、`--refresh-knowledge`、`--create-tasks`、`--create-readiness` 及任意 `--skip-*` 标志（退出码 `2`）。
- 明确边界：本 Story 仅交付并验证只读退出资格门禁与交接证据，绝不实际撤除 A 写权限、不删除任何旧 A 兼容源码、不修改 `policy`/`catalog`/`origins`/Task 状态、不推进 Knowledge 发布指针（`is_revocation_receipt=false`、`actual_revocation_executed=false`、`code_cleanup_proven=false`、`a_write_compatibility_retired=false`、`runtime_verified=false`、`whole_game_accepted=false`）。实际撤权与旧码清理留待 Story 5.10 独立交付；当前真实 `newrouge` 仓库存在 `133` 个存量冻结 A 任务（`46` 个已证 A 与 `87` 个 `historical_evidence_not_proven`），如实报告 `eligibility_status="blocked"` 并将 Story 5.10 交接为 `story_5_10_recommended_status="blocked"`。

## 零、权威契约与恢复边界（Contract & Recovery）

- `input_contract`：只读消费 `.taskmaster/tasks/{tasks,tasks_back,tasks_gameplay}.json`、`docs/planning/b-route/{policy.v1.json,task-origins.v1.json,catalog.v1.json,default-switch-record.v1.json,reward-dual-path-evidence.v1.json}`、`policy.frozen_a_refs` 保护快照、`docs/adr/ADR-0040-b-route-stages-authority-and-activation.md`、`logs/ci/b-route-operations/**` 活跃 pending 清单与 Story 4.9 消费者对齐；全部 JSON 统一走 `_b_route_codec.strict_json_loads` 与 `no_reparse` 校验，严禁私有 `json.loads`。
- `output_contract`：发射 `newrouge.b-route-a-exit-gate.v1` 单行 JSON 报告（可选经 `--report` 排他 `"xb"` 落盘至非保留 `logs/**/*.json`），包含 `eligibility_status`（`allowed`/`blocked`/`unknown`/`stale`）、`allowed`、`reason_code`、`authority_digest`、`authority_digest_map`、`counts`、`classifications`（`b_origin_tasks`、`governed_migrated_to_b`、`completed_with_proven_exit_closure`、`active_a_blocking_exit`、`unknown_or_unproven`）、`pending_operations`、`bounded_live_a_continuation`、`recovery_and_migration_proofs`、`consumer_alignment`、`reconsume`、`unmet_conditions`、`story_5_10_handoff`、六字段 `diagnostics` 与全部不变量。
- `identity_preservation`：把全部非 B 任务与 `policy.frozen_a_refs` 快照交叉比对，防绕过拦截：旧 Task `status == "done"` 单独绝不证明新增 B 义务或清除未迁入 A 范围；相对冻结快照删除任务、删 `task-origins.v1.json` 标识、破坏快照或出现未知/损坏 JSON 立即按 `unknown`/`blocked` 阻断，绝不当零活跃 A 放行。
- `recovery_procedure`：默认检查模式退出码 `0`（传 `--require-allowed` 时非 `allowed` 退出 `2`；传 `--reconsume <prior-allow.json>` 检出任意来源/定义/策略/目录/pending 漂移或 `--require-scope-leases` 锁冲突时以 `input_stale`/`conflict` 退出 `2`）。Story 5.10 受治理写者在实际应用边界必须带 `prior_eligibility` 与 `require_scope_leases=True` 重新调用 `evaluate_a_exit_eligibility`，严禁凭旧缓存、历史列表或刷新时间戳授权实际退出。

## 一、四类存量分类与三态判定（AC-1 / AC-2 / AC-3）

- 逐任务划分四类存量结果：`governed_migrated_to_b`（具备已提交且经 `catalog.v1.json` 回执发布的有效 `plan_refs`/`binding_refs`/`source_refs`）、`completed_with_proven_exit_closure`（在具备可验历史证据与匹配定义投影的前提下拥有显式受治理退出收口证明且零活跃 A 写/恢复义务）、`active_a_blocking_exit`（未迁入且无受治理退出收口证明的活跃 A 任务，沿冻结有效边界继续）与 `unknown_or_unproven`（`historical_evidence_not_proven`、快照缺失/损坏、删任务/孤儿任务、定义漂移或未完整发布）。
- 仅当核心权威与冻结快照完好、`active_a_count == 0`、`unknown_count == 0`、零未决 pending、Story 5.8 默认 B 已启用、恢复/迁移反例证明有效且 Story 4.9 消费者对齐通过时返回 `eligibility_status="allowed"`（绑定精确 `authority_digest`）；不强迫范围外未来 Flow 提前实现，且明确声明该资格结果不是撤权 receipt 或代码清理证明。

## 二、漂移重验、锁保护与 Story 5.10 交接（AC-4 / AC-5）

- `--reconsume` 重新计算当前 `authority_digest_map`（覆盖 `policy`/`catalog`/`origins`/三联原文与定义投影/`frozen_a_refs`/已提交计划绑定/退出收口证明/活跃 pending 状态/恢复与来源摘要）并与先前 `allowed` 报告比对；发生任意漂移即返回 `eligibility_status="stale"` 与 `reason_code="input_stale"`，共享 `policy:default` 业务租约被占用时返回 `reason_code="conflict"`（`lock_contended=true`）。
- 验证套件：`scripts/python/tests/test_b_route_a_exit_gate.py`，已纳入 `scripts/python/run_gate_bundle.py`、`scripts/python/tests/test_b_route_runtime_ci.py` 与 `.github/workflows/b-route-runtime-deterministic.yml`。
