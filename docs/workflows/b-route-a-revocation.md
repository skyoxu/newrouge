# B 路线条件成熟后受治理 A 写入撤权与有界阻断（Story 5.10）

本文是 Story 5.10 的 owner 说明。本能力在实际撤权应用边界实时复用 Story 5.9 统一 A 退出资格门禁（`_b_route_a_exit_gate.evaluate_a_exit_eligibility(..., require_scope_leases=True)`），结合公共 journal（`_planning_apply_journal.py`）、共享提交与恢复所有者（`_b_route_commit.py`）和辅助 schema `docs/planning/b-route/schemas/a-revocation-operation.schema.json`，在资格真正为 `allowed` 且审阅有效的隔离工作区中经最小形式回执与 `catalog.v1.json` 末推发布 `a_write_allowed: false` 并核对全写入口拒 A 写、历史只读与中断/后编辑恢复；而在当前真实 `newrouge` 仓库因 Story 5.9 实测 `blocked`（`133` 个存量冻结 A 任务未清责）诚实拒绝实际撤权与源码删除，保持新增默认 B、存量有界运行以及 `5-10: blocked` 与 `epic-5: in-progress`。

- 稳定公共入口：`py -3 -B scripts/python/dev_cli.py b-route-a-revocation [--root <root>] [--inspect|--verify-bounded-block|--verify-readiness|--completion-check|--apply|--compensate|--recover|--recover-inspect] [--operation-id <id>] [--prior-eligibility <path>] [--compensates-operation-id <id>] [--require-scope-leases] [--require-complete] [--report <logs/**/*.json>]`
- 直接脚本入口：`py -3 -B scripts/python/revoke_b_route_a_compatibility.py [--root <root>] [--inspect|--verify-bounded-block|--verify-readiness|--completion-check|--apply|--compensate|--recover|--recover-inspect] [--operation-id <id>] [--prior-eligibility <path>] [--compensates-operation-id <id>] [--require-scope-leases] [--require-complete] [--report <logs/**/*.json>]`
- 禁止标志：拒绝 `--force`、`--use-cached-allow`、`--bypass-59-gate`、`--delete-code`、`--delete-source`、`--mutate-tasks`、`--write-tasks`、`--set-status`、`--draft`、`--allow-unready`、`--refresh-knowledge`、`--mark-done` 及任意 `--skip-*` 标志（退出码 `2`）。
- 明确边界：真实 `newrouge` 在 Story 5.9 前置未满足期间严禁强撤 A 写权限或删除仍有合法消费者的兼容代码，本轮保持 `a_write_allowed=true`、`default_route="B"`、`a_write_compatibility_retired=false`、`story_5_10_completed=false`、`5-10: blocked` 与 `epic-5: in-progress`；策略 journal 绝不充当源码删除器（`journal_deletes_source_code=false`），策略补偿绝不宣称自动恢复源码（`automatic_source_code_restoration=false`），Story 5.9 门禁通过绝不抵扣 Story 5.10 实际完成（`gate_5_9_pass_substitutes_for_5_10=false`）。

## 零、权威契约与恢复边界（Contract & Recovery）

- `input_contract`：只读与受治理写边界统一读取 `.taskmaster/tasks/{tasks,tasks_back,tasks_gameplay}.json`、`docs/planning/b-route/{policy.v1.json,task-origins.v1.json,catalog.v1.json}`、`docs/adr/ADR-0040-b-route-stages-authority-and-activation.md`、`_bmad-output/implementation-artifacts/b-route/sprint-status.yaml` 及可选 `--prior-eligibility` 报告；全部 JSON 走 `_b_route_codec.strict_json_loads` 与 `no_reparse` 校验，零私有 `json.loads`，并禁止 `--report` 写入保留目录（`logs/b-route/`、`logs/ci/b-route-protection/`、`logs/ci/capability-planning/` 等）或覆写既有文件。
- `output_contract`：发射 `newrouge.b-route-a-revocation.v1`（或完成门禁 `newrouge.b-route-story-5-10-completion.v1`）单行 JSON，包含 `revocation_status`、`applied`、`published`、`noop`、`eligibility_status`、`gate_allowed`、`unmet_conditions`、`completion_truth`（三要件明细：`policy_revocation_committed`、`legacy_write_code_cleanup_verified`、`historical_read_access_verified`）、六字段 `diagnostics` 与静态安全不变量。
- `identity_preservation`：受治理撤权仅允许修改 `docs/planning/b-route/policy.v1.json`（`a_write_allowed: false`、`allowed_a_operations: ["resume-task", "chapter6-route"]`），并在 `catalog.v1.json` 末推前封存最小回执；绝不修改 B 来源任务（如 `134`/`135`）身份、Taskmaster 三联、Knowledge canonical 发布指针或 `.py`/`.cs`/`.gd` 源码文件。
- `recovery_procedure`：重复同内容已提交操作返回 `noop=true`；中断的撤权操作经 `--recover-inspect` / `--recover` 按 journal 与最小回执恢复；若检测到 `policy.v1.json` 未知后编辑或同 `operation_id` 不同请求，立即以 `conflict`/`input_stale` 停止且绝不用旧 `before` 覆盖后编辑或实时 Task 进度；`--compensate` 仅执行显式引用原 `operation_id` 的策略补偿。

## 一、实时 5.9 前置守护与真实仓库有界阻断（AC-1 / AC-2）

- `--apply` 在共享 `policy:default` 业务 scope 租约下实时重跑 Story 5.9 门禁（支持 `--prior-eligibility` 漂移复验）；当门禁返回 `blocked`、`unknown`、`stale` 或 `lock_contended=true` 时，直接退出码 `2` 并保证 `policy.v1.json`、`catalog.v1.json`、`task-origins.v1.json`、三联与发布指针零改动。
- `--verify-bounded-block` 与 `--verify-readiness` 在当前真实 `newrouge` 只读验证：Story 5.9 实测未放行、新增默认 B 完好、`a_write_allowed` 保持 `true`、三要件完成门禁为 `false`、`sprint-status.yaml` 维持 `5-10: blocked` 与 `epic-5: in-progress`，并完整列出 `unmet_conditions` 与交接责任。

## 二、隔离夹具撤权闭环、全写入口拒 A 与完成三要件（AC-3 / AC-4 / AC-5 / AC-6）

- 在满足 Story 5.9 `allowed` 的隔离工作区提交撤权后，`verify_post_revocation_enforcement` 核验 `resolve_task_origin`、`evaluate_chapter6_gate`、`handle_page_b_route_trigger` 与 `execute_planning_page_action` 全部拒绝旧 A 写操作并返回显式撤权诊断，同时保持历史只读起源解释、Knowledge 投影与 B 来源任务完好。
- `evaluate_story_5_10_completion` 要求三要件同时为真：`policy_revocation_committed`（`a_write_allowed=false` 经回执与 `catalog.v1.json` 发布）、`legacy_write_code_cleanup_verified`（经正常代码审阅清除了活跃旧 A 写兼容分支）与 `historical_read_access_verified`（历史记录与证据只读访问完好）；缺任一要件即返回 `story_5_10_completed=false` 与 `story_5_10_status="blocked"`。
- 验证套件：`scripts/python/tests/test_b_route_a_revocation.py`，已纳入 `scripts/python/run_gate_bundle.py`、`scripts/python/tests/test_b_route_runtime_ci.py` 与 `.github/workflows/b-route-runtime-deterministic.yml`。
