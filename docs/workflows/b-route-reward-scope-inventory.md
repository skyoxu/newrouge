# B 路线固定奖励真实变更与存量复用边界（Story 5.1）

本文是 Story 5.1 的 owner 说明。共享只读盘点服务 `scripts/python/_b_route_reward_scope_inventory.py`（`newrouge.b-route-reward-scope-baseline.v1`）与公共 CLI `py -3 -B scripts/python/dev_cli.py b-route-reward-scope`（直接入口 `scripts/python/inventory_b_route_reward_scope.py`）用于在进入无变更 Task 前置 3A/3B 规划前，基于当前源码、累计来源集合、Taskmaster 三联、累计 MVG manifest、M1 Overlay 与 `Game.Core`/`Game.Godot` 既有资产锁定 `combat-reward-return` 的真实生产替换缺口与存量复用边界。本入口对目标 `--root` 严格只读，不修改 `.taskmaster/tasks/*.json`，不预创实施 Task 或 Chapter 5 readiness，不修改 `Game.Core/**` 与 `Game.Godot/**` 玩法源码，不切默认 B，不退役 A 写入兼容。

- 公共 CLI：`py -3 -B scripts/python/dev_cli.py b-route-reward-scope [--root <root>] [--verify-committed] [--baseline <path>] [--proposal <path>] [--report <logs/**/*.json>]`
- 直接入口：`py -3 -B scripts/python/inventory_b_route_reward_scope.py [--root <root>] [--verify-committed] [--baseline <path>] [--proposal <path>] [--report <logs/**/*.json>]`
- 禁止标志：拒绝 `--apply`、`--switch-default-b`、`--retire-a`、`--write-tasks`、`--publish`、`--refresh-knowledge`、`--write`、`--commit`、`--mutate-tasks`、`--set-status`、`--create-tasks`、`--create-readiness`（退出码 `2`）。
- `--verify-committed`：实时重算确定性基线并比对入库版本 `docs/planning/b-route/reward-scope-baseline.v1.json` 及其 `content_digest`；缺失或漂移时以 `digest_mismatch`/`file_not_found` 确定性退出 `2`。
- `--report`：仅允许仓库相对非保留 `logs/**/*.json`（拒绝生产者保留目录、已存在文件、符号链接与 Windows 联接点），采用排他原子新建写入，不覆写旧报告。

## 一、累计来源与存量复用边界（AC-1）

- 版本化新增累计来源增量规范 [GDD-NEWROUGE-REWARD-PRODUCTION-ADAPTER-V1.md](../gdd/GDD-NEWROUGE-REWARD-PRODUCTION-ADAPTER-V1.md)，并在 [chapter3-source-set.json](chapter3-source-set.json) 中保留原累计来源 `docs/gdd/GDD-NEWROUGE-TASK-BASELINE.md` 及全部 3 条既有 `retirements`。
- 盘点实时 Git 分支/HEAD/脏状态及 31 个权威与源码文件（含累计来源、三联、MVG manifest、M1 Overlay、9 个可复用契约、4 个核心领域服务、5 个 Godot 奖励资产与 2 个存档边界契约）的 `raw_digest` 与 `normalized_digest`（入库基线仅保留换行无关的 `normalized_digest`），映射既有 Flow `combat-reward-return`、`handoffs`、Requirement、盘上已校验的测试文件（`reward-core`、`reward-input`、`reward-idempotency`、`reward-route` 等）与 7 个存量 Task 参考 `[61, 83, 84, 85, 114, 115, 128]`。
- 固定 `[61, 83, 84, 85, 114, 115, 128]` 严格标记为 `role="inspection_reference_only"`、`is_new_task_allocation=false`、`mandatory_rebuild_or_rerun_count=null`，任何将其当作新任务分配或必重建数量的提案均以 `conflict` 阻断。

## 二、真实生产替换边界与反预冻结约束（AC-2）

- 逐行定位 `Game.Godot/Scripts/RewardScene.gd` 与 `Game.Godot/Scripts/Main.gd` 中 5 类真实生产耦合证据：`ResolveRewardForTest`、`SkipRemainingRewardsForTest`、UI `*ForTest` 辅助钩子、`GetRewardOfferSnapshotForScene` 可变字典状态读取以及 `_reward_selection_state_by_context` 内部状态直接访问。
- 明确三项替换责任：`controlled_production_command`（`Game.Core` BCL-only 受控命令）、`immutable_readonly_state`（`Game.Core` 不可变只读状态）与 `thin_csharp_scene_adapter`（独立 `Reward.tscn` 必要 C# 薄适配）。
- 实测核验 4 个既有核心领域服务（`DeterministicOfferService.cs`、`RewardRouteOwnershipService.cs`、`OfferPreviewService.cs`、`RewardEntryModifierPipeline.cs`）与路由归属；恒定 `existing_flow_declared_failed_by_naming_alone=false` 与 `future_api_class_or_node_names_prefrozen=false`，拒绝凭 `ForTest` 命名断言整 Flow 已失败或预先冻结未来内部类名、方法签名与节点路径。

## 三、流程范围护栏（AC-3）

- 固定目标 Flow 为 `combat-reward-return`、独立 route-owned 场景为 `Game.Godot/Scenes/Reward.tscn`，实测核验 `AutosaveSnapshot.cs` 与 `ContinueMetadata.cs` 存档边界（`save_boundary_preserved=true`），保留 Map 返回归属、锁定候选集合与顺序、UI 不推进 RNG 与原生场景人工区域。
- 明确拒绝四类范围外扩张：`combat_or_map_full_refactor`、`whole_repo_gdscript_migration`、`gameplay_or_balance_or_art_redesign`、`second_synonymous_reward_flow`。

## 四、规划前零变更任务证明（AC-4）

- 核对 `.taskmaster/tasks/tasks.json` 全部 133 个既有 master 任务（`127 done`、`6 cancelled`）、`tasks_back.json`（89 条）、`tasks_gameplay.json`（124 条）及 `[61, 83, 84, 85, 114, 115, 128]` 的 `done` 状态与视图回链完整原样保留，严禁删除成熟任务制造零 Task 外观。
- 扫描三联文件（任意 `id > 133` 或增量标记）、有界 Chapter 5 readiness/reconciliation 目录与两级 `docs/planning/b-route/bindings/**`，证明针对 `GDD-NEWROUGE-REWARD-PRODUCTION-ADAPTER-V1.md` 尚无专用实施 Task 与 Chapter 5 readiness（`dedicated_change_task_exists=false`、`dedicated_change_readiness_exists=false`、`fake_witness_task_created=false`、`pre_planning_zero_change_task_proven=true`）；同时按 ADR-0040 将无 Task 的 3B `docs/planning/b-route/plans/**` 单独报告于实时 `adopted_3b_plan_hits`，不误判为 Chapter 5 readiness。

## 五、现有契约复用与最小版本化落盘（AC-5）

- 核对 9 个既有 Reward/Offer 契约文件与 [08-Contracts-M1.md](../architecture/overlays/PRD-NEWROUGE-GAME-0001/08/08-Contracts-M1.md) 回链，确认全部保持纯 C# BCL-only 且无 `Godot.*` 引用。
- `public_boundary_proposal` 固定优先复用既有 M1 契约与 Overlay（`gratuitous_dto_or_event_creation_rejected=true`），仅列条件性 Stage-4 待评估边界，拒绝机械新建无依据 DTO 或事件。
- 最小换行无关确定性定义落盘至 [reward-scope-baseline.v1.json](../planning/b-route/reward-scope-baseline.v1.json)，原始时间戳、字节摘要与实时 Git 报告排他落盘于 `logs/**`。

验证套件：`scripts/python/tests/test_b_route_reward_scope_inventory.py`，已纳入 `scripts/python/run_gate_bundle.py`、`scripts/python/tests/test_b_route_runtime_ci.py` 与 `.github/workflows/b-route-runtime-deterministic.yml`。
