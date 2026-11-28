# B 路线无变更 Task 奖励规划正式采纳与复验（Story 5.2）

本文是 Story 5.2 的 owner 说明。共享只读复验服务 `scripts/python/_b_route_reward_no_task_adoption.py`（`newrouge.b-route-reward-no-task-adoption.v1`）与公共 CLI `py -3 -B scripts/python/dev_cli.py b-route-reward-adoption-verify`（直接入口 `scripts/python/verify_b_route_reward_no_task_adoption.py`）用于在无变更实施 Task 与无 Chapter 5 readiness 的前置状态下，复验 Story 5.2 经平面 B 隔离 runner 与共享发布链正式采纳的奖励规划成果（`PLAN-4ce0846fa35f4e91a84e2e32d8817285/1.json`、`OP-reward-52-adopt-20261126`、`catalog.v1.json`、`policy.v1.json`、`task-origins.v1.json`），并对跨会话复验/重规划/篡改阻断、三端一致与 Stage-3B 门禁正反例进行确定性核对。本入口对目标 `--root` 严格只读，不修改 `.taskmaster/tasks/*.json`，不修改 `Game.Core/**` 与 `Game.Godot/**` 玩法源码，不推进 Knowledge canonical 发布指针，不切默认 B，不退役 A 写入兼容，也不把规划采纳说成 readiness 或运行 PASS。

- 公共 CLI：`py -3 -B scripts/python/dev_cli.py b-route-reward-adoption-verify [--root <root>] [--operation-id <id>] [--plan-id <id>] [--strict-pre-3c] [--skip-contract-probes] [--report <logs/**/*.json>]`
- 直接入口：`py -3 -B scripts/python/verify_b_route_reward_no_task_adoption.py [--root <root>] [--operation-id <id>] [--plan-id <id>] [--strict-pre-3c] [--skip-contract-probes] [--report <logs/**/*.json>]`
- 禁止标志：拒绝 `--apply`、`--switch-default-b`、`--retire-a`、`--write-tasks`、`--publish`、`--refresh-knowledge`、`--write`、`--commit`、`--mutate-tasks`、`--set-status`、`--create-tasks`、`--create-readiness`、`--draft`、`--allow-unready`（退出码 `2`）；传入 `--skip-contract-probes` 同样按 fail-closed 退出码 `2` 阻断。
- `--strict-pre-3c`：要求仓库处于严格 3C 前状态（133 条存量 master 任务、`task_origins.tasks == []`、`catalog.revision == 1`、全部 `binding_refs == []`）；默认模式同时兼容 Story 5.3 之后由受治理 3C 合法生成的 `origin == "B"` 任务（`id > 133` 且归属 `PLAN-4ce0846fa35f4e91a84e2e32d8817285`、`catalog.revision > 1`），但任何模式下均拒绝未受治理的 `id > 133` 任务或删减存量 133 任务。
- `--report`：仅允许仓库相对非保留 `logs/**/*.json`（拒绝生产者保留目录、已存在文件、符号链接与 Windows 联接点），经排他原子新建写入，不覆写旧报告。

## 零、权威契约与恢复边界（Contract & Recovery）

- `input_contract`：只读消费正式发布链（`docs/planning/b-route/{catalog.v1.json,policy.v1.json,task-origins.v1.json,plans/PLAN-4ce0846fa35f4e91a84e2e32d8817285/1.json,commits/OP-reward-52-adopt-20261126.json,reward-scope-baseline.v1.json}`）、累计与奖励来源集（`docs/workflows/chapter3-source-set.json`、`docs/workflows/b-route-reward-source-set.json`、`docs/gdd/GDD-NEWROUGE-REWARD-PRODUCTION-ADAPTER-V1.md`）、MVG 累计基线（`m1-critical.json`、`m1-full.json`、`reward-pilot.json`）及 `.taskmaster/tasks/{tasks,tasks_back,tasks_gameplay}.json`；全部 JSON 解码统一走 `_b_route_codec.strict_json_loads` 并执行 `no_reparse` 校验。
- `output_contract`：标准输出与可选 `--report` 均发射 `newrouge.b-route-reward-no-task-adoption.v1` 结构化报告，固定包含 `ok`、`status`、`reason_code`、六大 AC 分项回执、`diagnostics` 六字段列表及恒假不变量（`readiness=false`、`runtime_verified=false`、`default_b_enabled=false`、`a_write_compatibility_retired=false`、`second_state_machine_created=false`、`speed_or_cost_gate_used=false`）。
- `identity_preservation`：完整保留既有单一奖励 Flow 逻辑身份 `combat-reward-return`（正式 ID `FLOW-52ab5bfcaf7946d99fa3b303b262a8a8`）、累计来源 `docs/gdd/GDD-NEWROUGE-TASK-BASELINE.md`、3 条退役声明与存量 Taskmaster 三联（133 master / 89 back / 124 gameplay），严禁预分配 `task_id`、严禁预冻未来内部 C# 类名/方法名/节点路径、严禁创建第二同义奖励 Flow。
- `recovery_procedure`：跨会话或 clean-clone 环境优先执行 `py -3 -B scripts/python/dev_cli.py b-route-adoption --stage read --operation-id OP-reward-52-adopt-20261126 --context` 与 `b-route-reward-adoption-verify`；当本地保留 `logs/ci/b-route-operations` 存在时可通过 `--stage recover-inspect` 只读核对 `committed_noop` 状态，若存在残留 `*.pending.json` 或源文档/正式记录摘要漂移则一律 fail-closed 阻断，不回写原 receipt、不重置运行预算。

## 一、3A 全量来源记账与独立来源审计（AC-1）

- 核对 [chapter3-source-set.json](chapter3-source-set.json) 保留累计来源 `docs/gdd/GDD-NEWROUGE-TASK-BASELINE.md`、增量来源 [GDD-NEWROUGE-REWARD-PRODUCTION-ADAPTER-V1.md](../gdd/GDD-NEWROUGE-REWARD-PRODUCTION-ADAPTER-V1.md) 与全部 3 条历史退役声明，同时核对 [b-route-reward-source-set.json](b-route-reward-source-set.json)。
- 核对正式计划 [1.json](../planning/b-route/plans/PLAN-4ce0846fa35f4e91a84e2e32d8817285/1.json) 的 `source_identity.source_manifest_digest`、全部 9 条 `RQ-*` Requirement、来源块 `SB-*` 覆盖、`prior_requirement_ids`、非任务去向（`governance:b-route-reward-scope-verify`、`manual:reward-visual-and-feel-signoff`）与 `coverage_table` 全覆盖（零首轮裁剪、零未决缺口当满足、零预创 Task/readiness）。
- 当本地保留 `logs/**` 存在时，额外逐字节复验 3A 记账（`14` 块、`9` 提议、`unresolved=[]`）与真实模型独立审计/复验报告（`evidence_class="real_model"`、`actual_model_identity="google/gemini-4-carbon-high"`、`synthetic_dispatch_count=0`、`planning_eligible=true`、`termination_reason="verified"`）；在无 gitignored `logs/` 的 clean-clone/CI 环境中自动以 `log_retention_mode="clean_clone_formal_only"` 核验入库正式记录与 `authority` 摘要。

## 二、3B 正式语义规划与独立准入（AC-2）

- 核对 `PLAN-4ce0846fa35f4e91a84e2e32d8817285/1.json` 仅含单一 Flow `FLOW-52ab5bfcaf7946d99fa3b303b262a8a8` 并 1 对 1 映射到既有 `combat-reward-return`（零第二同义奖励 Flow），完整覆盖四部分（`domain_rules`、`csharp_adapter`、`binding`、`scene`）、受控生产命令（`reward-confirm-command`、`reward-skip-command`、`reward-route-return-command` 等）、不可变只读状态、独立场景 `Game.Godot/Scenes/Reward.tscn`、三类分支（`failure`/`cancel`/`return` 与确认/跳过前置条件）及四类验证目标（`xUnit`、`GdUnit4`、静态检查、`manual:reward-visual-and-feel-signoff`）。
- 核对 Stage-3B 合同边界：计划内零 `task_id` 预分配、`draft_or_allow_unready_used=false`、`fake_interface_used=false`、`internal_names_prefrozen=false`；当本地 3B 日志存在时，逐字节校验 `adoption_proof_refs`、`native_candidate_ref` 与全局审计（`status="passed"`、`complete_chain=true`、`total_invocations=61`、3 候选 `21/26/11` 及合法 `availability="planned"` 对象）。

## 三、共享发布与身份时序保护（AC-3）

- 经 `_b_route_records` 与 `dev_cli.py b-route-adoption --stage read --operation-id OP-reward-52-adopt-20261126 --context` 复验 [catalog.v1.json](../planning/b-route/catalog.v1.json)、[policy.v1.json](../planning/b-route/policy.v1.json)、[task-origins.v1.json](../planning/b-route/task-origins.v1.json)、[1.json](../planning/b-route/plans/PLAN-4ce0846fa35f4e91a84e2e32d8817285/1.json) 与 [OP-reward-52-adopt-20261126.json](../planning/b-route/commits/OP-reward-52-adopt-20261126.json)。
- 确认 `formal_adoption=true`、`readiness=false`、`runtime_verified=false`、`default_b_enabled=false`、`policy.default_route="A"`、`a_write_allowed=true`、`revision=1` 且提交前零任务映射，同时保留 `m1-critical.json`/`m1-full.json`/`reward-pilot.json` 累计 MVG 基线与 133 条存量 Taskmaster 任务（`127 done`、`6 cancelled`）。

## 四、跨会话复验、重规划谱系与漂移/篡改阻断（AC-4）

- 在目标仓库核对跨会话 `b-route-adoption --stage read --context`（及保留操作目录存在时的 `recover-inspect`）不改写任何正式文件字节。
- 在隔离临时目录内执行四项确定性探针：无 `logs/` 的 clean-clone `read --context` 通过而 `inspect --context` 退出 `2`；重复 `read` 幂等保摘要与原证据；显式 revision `2` 重规划保留 `previous_plan_ref`/`change_summary`/`identity_alignment` 通过校验，而缺谱系或丢 Flow 对齐被拒；篡改 `1.json`/`policy.v1.json` 或源文档漂移均 fail-closed 阻断且不覆写原 receipt 与预算。

## 五、CLI、规划页面、Knowledge 投影与观测一致性（AC-5）

- 统一查询 CLI（`b-route-adoption --stage read --context`）、规划页面（`_b_route_planning_page` `workspace_preview`）、Knowledge 投影（`_b_route_knowledge_projection` `workspace_preview`）与过程观测（`_b_route_observability`），确认三端一致展示 `PLAN-4ce0846fa35f4e91a84e2e32d8817285`、`OP-reward-52-adopt-20261126`、待 3C 状态 `3b_adopted_awaiting_3c`、`resume_ref` 与可定位证据。
- 核对观测记录真实耗时/dispatch/复用并保持 `billed_cost="unknown"`、`budget_is_billing=false`、`speed_or_cost_gate_used=false`；前后快照验证 Knowledge canonical 发布指针（`current`/`last-known-good`/`latest.json`/`refs/heads/main`）零推进。

## 六、Stage-3B 必需输入闭包与正反例门禁矩阵（AC-6）

- 记录 Story 5.2 实际 Stage-3B 必需输入闭包（`GDD-NEWROUGE-REWARD-PRODUCTION-ADAPTER-V1.md`、`b-route-reward-source-set.json`、3A 记账与独立审计、3B 合同与 `input_identity`），明确 `[61, 83, 84, 85, 114, 115, 128]` 仅作可选复用上下文而非准入门槛。
- 在隔离临时目录运行正反例门禁矩阵：缺可选变更 Task 与缺 Chapter 5 readiness 仍放行 3B；缺来源文件、缺或 `planning_eligible=false` 的 3A 审计、`draft`/`allow_unready` 旁路或向 3B 注入 `task_id`、挪用异输入历史 proof、清空真实 Taskmaster 或删除 `policy`/`catalog`/`origins` 均确定性阻断。

验证套件：`scripts/python/tests/test_b_route_reward_no_task_adoption.py`，已纳入 `scripts/python/run_gate_bundle.py`、`scripts/python/tests/test_b_route_runtime_ci.py` 与 `.github/workflows/b-route-runtime-deterministic.yml`。
