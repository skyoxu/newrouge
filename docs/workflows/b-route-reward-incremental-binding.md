# B 路线奖励增量任务承接与 Stage-4/5 实施绑定复验（Story 5.3）

本文是 Story 5.3 的 owner 说明。共享只读复验服务 `scripts/python/_b_route_reward_incremental_binding.py`（`newrouge.b-route-reward-incremental-binding.v1`）与公共 CLI `py -3 -B scripts/python/dev_cli.py b-route-reward-binding-verify`（直接入口 `scripts/python/verify_b_route_reward_incremental_binding.py`）用于在 Story 5.2 无变更 Task 正式采纳基线上，复验成熟 `combat-reward-return` Flow 经受治理 `3.1 -> 3.2 -> 3.4 -> 3.6 -> 3.7 -> 3.8` 管线完成的真实缺口三联增量编译（Task `134` Producer 与 Task `135` Consumer）、存量 133 任务与累计 MVG 基线保护、双路径谱系可追溯、Stage-4 现有 M1 BCL-only 契约复用与 `Reward.tscn` 人工保护区、Stage-5 义务绑定、Chapter 5 readiness 与 Chapter 6 门禁放行，以及重复发布幂等保活状态、中断前像恢复与防直写 `tasks.json` 隔离探针。本入口对目标 `--root` 严格只读，不修改 `.taskmaster/tasks/*.json`，不推进 Knowledge canonical 发布指针，不切默认 B，不退役 A 写入兼容，也不把绑定或门禁通过冒充运行验证 PASS。

- 公共 CLI：`py -3 -B scripts/python/dev_cli.py b-route-reward-binding-verify [--root <root>] [--plan-id <id>] [--adoption-operation-id <id>] [--compile-operation-id <id>] [--chapter4-operation-id <id>] [--stage5-operation-id <id>] [--skip-contract-probes] [--report <logs/**/*.json>]`
- 直接入口：`py -3 -B scripts/python/verify_b_route_reward_incremental_binding.py [--root <root>] [--plan-id <id>] [--adoption-operation-id <id>] [--compile-operation-id <id>] [--chapter4-operation-id <id>] [--stage5-operation-id <id>] [--skip-contract-probes] [--report <logs/**/*.json>]`
- 禁止标志：拒绝 `--apply`、`--switch-default-b`、`--retire-a`、`--write-tasks`、`--publish`、`--refresh-knowledge`、`--write`、`--commit`、`--mutate-tasks`、`--set-status`、`--create-tasks`、`--create-readiness`、`--draft`、`--allow-unready`（退出码 `2`）；传入 `--skip-contract-probes` 同样按 fail-closed 退出码 `2` 阻断。
- 前向兼容：同时支持本地保留 `logs/ci/chapter5/readiness/task-{134,135}.json` 环境与 clean-clone 无 `logs/` CI 环境，并前向兼容后续 Story 5.4–5.11 中增量任务状态推进（`pending` -> `in-progress` -> `done`）、新增 `Game.Core/**` / `Game.Godot/**` 实现文件及受治理默认路由切换。
- `--report`：仅允许仓库相对非保留 `logs/**/*.json`（拒绝生产者保留目录、已存在文件、符号链接与 Windows 联接点），经排他原子新建写入，不覆写旧报告。

## 零、权威契约与恢复边界（Contract & Recovery）

- `input_contract`：只读消费正式发布链（`docs/planning/b-route/{catalog.v1.json,policy.v1.json,task-origins.v1.json,plans/PLAN-4ce0846fa35f4e91a84e2e32d8817285/1.json,bindings/PLAN-4ce0846fa35f4e91a84e2e32d8817285/{1,2,3}.json,commits/OP-reward-52-adopt-20261126.json,commits/OP-reward-53-{3c,ch4,s5}-20261128.json}`）、Taskmaster 三联（`.taskmaster/tasks/{tasks,tasks_back,tasks_gameplay}.json`）、累计 MVG 基线（`m1-critical.json`、`m1-full.json`、`reward-pilot.json`）、M1 Overlay 与 `Game.Core/Contracts/**` BCL 契约及 `Game.Godot/Scenes/Reward.tscn`；全部 JSON 解码统一走 `_b_route_codec.strict_json_loads` 并执行祖先与目标 `no_reparse` 校验。
- `output_contract`：标准输出与可选 `--report` 均发射 `newrouge.b-route-reward-incremental-binding.v1` 结构化报告，固定包含 `ok`、`status`、`reason_code`、五大 AC 分项回执、`diagnostics` 六字段列表及恒假不变量（`runtime_verified=false`、`default_b_enabled=false`、`a_write_compatibility_retired=false`、`second_state_machine_created=false`、`speed_or_cost_gate_used=false`、`old_done_satisfies_new_obligations=false`）。
- `identity_preservation`：完整保留单一奖励 Flow 身份 `combat-reward-return`（正式 ID `FLOW-52ab5bfcaf7946d99fa3b303b262a8a8`）、全部 133 条存量任务（含 `[61, 83, 84, 85, 114, 115, 128]` 的 ID、状态、历史与验收）及累计 MVG 测试；仅针对真实生产边界缺口分配非机械四拆的 B 起源任务（`134` Producer 与 `135` Consumer），严禁重建旧 `done` 或令旧 `done` 自动抵消新增义务。
- `recovery_procedure`：跨会话或 clean-clone 环境直接执行 `py -3 -B scripts/python/dev_cli.py b-route-reward-binding-verify` 与 `b-route-task-origin --task-id 134|135`、`b-route-input-set --task-id 134|135`；若本地 `3C`/`4`/`5` 提交中断，统一通过公共入口 `--stage recover-inspect` 与 `--stage recover` 校验原始前像后前滚收敛，已完成操作重放返回 `noop=true` 且不回写已推进的 `tasks.json` 活状态，任何绕过 `b-route-task-compile` 直写 `tasks.json` 的行为均 fail-closed 阻断。

## 一、存量复用保护与非四拆真实缺口三联（AC-1）

- 核对 `.taskmaster/tasks/{tasks,tasks_back,tasks_gameplay}.json` 完整保留 `1..133` 存量任务（`127 done`、`6 cancelled`）及 `[61, 83, 84, 85, 114, 115, 128]` 奖励参考基线，无状态重置、无历史删减、无伪造见证标记。
- 核对累计 MVG manifest（`m1-critical.json`、`m1-full.json`、`reward-pilot.json`）完整保留 `combat-reward-return` 既有测试集合。
- 核对新增 B 起源任务仅为真实缺口生成 `2` 条任务（`count == 2 != 4`，非机械四拆）：Task `134`（`back` Producer，依赖 `[84, 114]`，承接 `Game.Core` BCL-only 受控命令、只读快照与双边界持久化规则）与 Task `135`（`gameplay` Consumer，依赖 `[61, 83, 85, 115, 128, 134]`，承接独立 `Reward.tscn` C# 薄适配、去 `*ForTest`/可变字典耦合、防重提交、Continue 失败恢复提示与非 Flow 去向），且 `old_done_satisfies_new_obligations == False`。

## 二、共享发布一致性与前置/增量双路径可追溯（AC-2）

- 逐件校验 `catalog.v1.json`、`task-origins.v1.json`、`bindings/PLAN-4ce0846fa35f4e91a84e2e32d8817285/{1,2,3}.json`（`stage="3C"`/`"4"`/`"5"`）及对应提交回执，确认单一 `combat-reward-return`（`FLOW-52ab5bfcaf7946d99fa3b303b262a8a8`）、9 条 Requirement 验证去向与 6 条路线成员键跨阶段一致，零第二同义 Flow。
- 经 `resolve_task_origin` 核对 `134` 与 `135` 均解析为 `route="B"`，反向 `catalog.task_index` 与 `applicable_set_digest` 完全一致。
- 同时证明两条可追溯路径：rev `1`（`OP-reward-52-adopt-20261126` 采纳前零变更 Task、零 `task:*` scope）与 rev `2..4`（`OP-reward-53-{3c,ch4,s5}-20261128` 在成熟存量成果上增量承接 `134`/`135`）。

## 三、Stage-4 生产边界、M1 BCL-only 复用与人工区保护（AC-3）

- 经 `extract_stage4_semantics` 核对受控生产命令（`reward-enter-and-lock-offers`、`reward-confirm-command`、`reward-skip-command`、`reward-route-return-command`、`reward-continue-load-validation-command`）、不可变只读状态与唯一状态 owner `RewardProductionStateOwner`（禁止 `adapter`/`ui` 直写）。
- 核对薄适配器 `ADP-REWARD-THIN-SCENE` 生命周期、`forbidden_arbitration=true`、独立场景 `Game.Godot/Scenes/Reward.tscn` 控件接线与 `layout`/`art`/`animation` 人工保护区（`modified_zones=[]`、`direct_state_writes=[]`）。
- 核对 `Game.Core/Game.Core.csproj` 与 `Game.Core/Contracts/**/*.cs` 严格保持 BCL-only（零 `Godot.*` 引用），并优先直接复用既有 M1 奖励与存档契约，零无依据新建 DTO。

## 四、Stage-5 义务、Chapter 5 readiness 与 Chapter 6 门禁（AC-4）

- 经 `extract_stage5_semantics` 与 `resolve_input_set` 核对 `existing_required`、`current_new` 及合法 `3b_applicability` 非 Flow 义务（`governance:b-route-reward-scope-verify`、`manual:reward-visual-and-feel-signoff`），保留 `STAGE4_OBL_PREFIX`、`FLOW-52ab5bfcaf7946d99fa3b303b262a8a8 -> combat-reward-return` 映射及 `producer`（`134`）-> `consumer`（`135`）角色关系，零自锁、零将 `planned` 冒充已实现。
- 本地保留 `logs/ci/chapter5/readiness` 时直接复验 `134`/`135` 的 Chapter 5 readiness 与 `b-route-chapter6-gate`（`ok=true`、`route="B"`、`self_done_required=false`、`model_invocation_count=0`、`source_audit_reused=true`）；clean-clone 无 `logs/` 时在隔离目录复验未 `done` / `planned` / `integration_only_owner` 放行及缺失绑定、过期摘要、未知绑定/自锁阻断反例。

## 五、重复幂等保活状态、中断前像恢复与防直写阻断（AC-5）

- 在隔离临时目录内通过公共服务验证三项合同保证：已完成 `3C` 操作在 `tasks.json` 状态推进为 `in-progress` 后重复 `publish` 返回 `noop=true` 且保留 `in-progress` 活状态；中断的未完成操作经 `recover-inspect` / `recover` 严查原始前像（篡改前像阻断、合法前像前滚完成）；绕过 `b-route-task-compile` 直写 `tasks.json` 被确定性阻断。

验证套件：`scripts/python/tests/test_b_route_reward_incremental_binding.py`，已纳入 `scripts/python/run_gate_bundle.py`、`scripts/python/tests/test_b_route_runtime_ci.py` 与 `.github/workflows/b-route-runtime-deterministic.yml`。
