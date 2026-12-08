# B 路线新增需求默认入口切换与补偿演练（Story 5.8）

本文是 Story 5.8 的 owner 说明。在 Story 4.9 消费者对齐、Story 4.10 Windows 故障恢复矩阵与 Story 5.7 奖励双路径真实 Windows + Godot 4.5.1 + C# 取证全部齐备的前提下，先在隔离临时工作区完成绑定候选策略、目标 scope（`policy:default`）与合同版本（`newrouge.b-route-policy.v1`）的切换与受控补偿演练，再经共享 `_planning_apply_journal` + `_b_route_commit` + `catalog.v1.json` 末推发布 `OP-b-route-default-switch-58`（`policy.v1.json` `policy_revision: 2`、`default_route: "B"`、`a_write_allowed: true`），并将紧凑版本化切换摘要落盘至 `docs/planning/b-route/default-switch-record.v1.json`，原始演练回执与验证日志留在 `logs/**`。共享服务位于 `scripts/python/_b_route_default_switch.py`，辅助 schema 为 `docs/planning/b-route/schemas/policy-switch-operation.schema.json`（仅注册于 `_b_route_schema_resources.AUXILIARY`，7 个 `FORMAL` schema 零变更）。

- 受治理切换入口：`py -3 -B scripts/python/dev_cli.py b-route-default-switch [--root <root>] [--stage inspect|rehearsal|switch|apply] [--operation-id <id>] [--rehearsal-log <logs/**/*.json>] [--report <logs/**/*.json>]`
- 只读核验入口：`py -3 -B scripts/python/dev_cli.py b-route-default-switch-verify [--root <root>] [--record <path>] [--report <logs/**/*.json>]`
- 直接脚本入口：`py -3 -B scripts/python/verify_b_route_default_switch.py [--root <root>] [--record <path>] [--report <logs/**/*.json>]`
- 禁止标志：`b-route-default-switch-verify` 严格只读，拒绝 `--apply`、`--write`、`--commit`、`--publish`、`--mutate-tasks`、`--enable-b`、`--switch-default`、`--switch-default-b`、`--retire-a`、`--write-tasks`、`--refresh-knowledge`、`--set-status`、`--create-tasks`、`--create-readiness`、`--draft`、`--allow-unready` 及任意 `--skip-*` 标志（退出码 `2`）。
- 明确边界：默认切换不等于 A 写入兼容已退役（`a_write_compatibility_retired=false`，独立 A 退出门禁与撤权留待 Story 5.9/5.10），也不等于整游戏已完成运行时验收（`runtime_verified=false`、`whole_game_accepted=false`），更不触发远端推送或推进 Knowledge canonical 发布指针（`publish_pointer_mutated=false`）。

## 零、权威契约与恢复边界（Contract & Recovery）

- `input_contract`：只读或受治理消费 `docs/planning/b-route/{policy.v1.json,task-origins.v1.json,catalog.v1.json,reward-dual-path-evidence.v1.json,default-switch-record.v1.json}`、`docs/planning/b-route/commits/OP-b-route-default-switch-58.json`、`docs/adr/ADR-0040-b-route-stages-authority-and-activation.md`、`docs/workflows/chapter3-task-scope.json`、`.taskmaster/tasks/{tasks,tasks_back,tasks_gameplay}.json`、8 份受治理 Skill 与 `AGENTS.md`；全部 JSON 解码统一走 `_b_route_codec.strict_json_loads` 并执行 `no_reparse` 校验。
- `output_contract`：`b-route-default-switch-verify` 发射 `newrouge.b-route-default-switch-verify.v1` 结构化报告，固定包含 `ok`、`status`、`reason_code`、`formal_chain_ok`、`switch_record_ok`、`consumer_alignment_post_switch_ok`、`reward_dual_path_post_switch_ok`、`frozen_a_and_b_origin_boundary`、`post_switch_compensation_probe`、`post_switch_enforcement`、`docs_and_skills_sync`、`diagnostics` 及全部不变量（`default_b_enabled=true`、`a_write_compatibility_retired=false`、`a_exit_blocked=true`、`runtime_verified=false`、`whole_game_accepted=false`、`publish_pointer_mutated=false`）。
- `identity_preservation`：完整保留存量 133 个冻结 A 任务边界（`policy.frozen_a_refs`、`allowed_a_operations: ["resume-task", "chapter6-route", "run-single-task-chapter6"]`、`a_write_allowed: true`）、全部 B 起源任务（`134`/`135` 及其 `plan_refs`/`binding_refs`/`source_refs` 与实时 `"done"` 状态）、历史提交回执与后编辑；严禁删 B 标识将 B 任务降回 A，补偿演练与正式补偿均单调推进 `policy_revision` 而不覆盖后编辑或旧状态。
- `recovery_procedure`：clean-clone CI 直接运行 `py -3 -B scripts/python/dev_cli.py b-route-default-switch-verify --root .`；若中断或需核验演练，先跑 `py -3 -B scripts/python/dev_cli.py b-route-default-switch --stage rehearsal` 在隔离工作区验证候选/补偿绑定，再经同一 `operation_id` 重复执行（同内容返回 `noop=true`，同 ID 异内容或未知后编辑按 `conflict`/`input_stale` 阻断，不借删日志或改旧状态求切换）。

## 一、前置门禁、冻结边界与隔离演练（AC-1 / AC-2 / AC-3）

- 前置门禁逐项复验 Story 4.9 消费者对齐、Story 4.10 Windows 故障恢复就绪、Story 5.7 真实 Windows + Godot 4.5.1 + C# 双路径证据（`protocol_fixture_only=false`、`evidence_authenticity="real_runtime"`，绝不接受仅文档/图/schema 或协议夹具）、零未决重叠 pending 操作，以及 `policy.v1.json`/`task-origins.v1.json`/`catalog.v1.json` 精确前像摘要。
- 隔离演练仅在临时工作区副本中执行切换、模拟合法 Task `status` 推进与人工后编辑、再通过同一共享 journal/commit 管道执行受控补偿并核对候选/合同漂移导致 `rehearsal_binding_digest` 失效；演练全程不修改真实仓库 `catalog.v1.json`、策略文件或 Knowledge 发布指针。

## 二、受治理提交、切换后强制路由与文档对齐（AC-4 / AC-5 / AC-6 / AC-7）

- 正式切换经 `OP-b-route-default-switch-58` 写入 `policy.v1.json`（`policy_revision: 2`、`default_route: "B"`、`a_write_allowed: true`）、正式回执 `docs/planning/b-route/commits/OP-b-route-default-switch-58.json`、`catalog.v1.json`（`policy:default` head 指向该回执）及最小摘要 `docs/planning/b-route/default-switch-record.v1.json`。
- 切换后任意未纳管新增任务（如合成 Task `999`）或缺失来源/绑定/manifest 的 B 任务在 CLI、直接 Chapter 6、`resume-task`/`chapter6-route` 与规划页面统一返回 `route_required: "B"` 并拒绝，绝不退回先定 Task 的 A 路线，标签（`N/A`）、空字段或过期 readiness 不得旁路；合法非 Flow（`other_verification_refs`）与专用集成 owner 保持无自身 `done` 死锁放行；冻结存量 A 任务（如 `84`）在 `allowed_a_operations` 边界内继续受控运行。

验证套件：`scripts/python/tests/test_b_route_default_switch.py`，已纳入 `scripts/python/run_gate_bundle.py`、`scripts/python/tests/test_b_route_runtime_ci.py` 与 `.github/workflows/b-route-runtime-deterministic.yml`。
