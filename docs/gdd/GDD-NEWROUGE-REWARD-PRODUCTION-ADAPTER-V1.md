# NewRouge 奖励生产命令与原生场景薄适配增量规范

GDD-ID: GDD-NEWROUGE-REWARD-PRODUCTION-ADAPTER-V1
Status: Active-Incremental
Target-Flow: combat-reward-return
Baseline-Source: docs/gdd/GDD-NEWROUGE-TASK-BASELINE.md

本增量规范仅界定既有成熟流程 `combat-reward-return` 的真实生产边界缺口与存量复用要求，不替代 `GDD-NEWROUGE-TASK-BASELINE.md`，也不预创任何实施 Task 或 Chapter 5 readiness 记录。既有任务 `[61, 83, 84, 85, 114, 115, 128]` 仅作为存量盘点参考与复用基准，不代表本次需要重建或重跑的新任务清单。

## 1. 目标流程与存量复用边界

- 本次增量变更必须保留既有 Flow 身份 `combat-reward-return`，不得新建同义奖励 Flow 或替代现有累计 MVG 基线（`docs/testing/mvg/m1-critical.json`、`docs/testing/mvg/m1-full.json`、`docs/testing/mvg/reward-pilot.json`）。
- 既有核心领域服务（`Game.Core/Services/DeterministicOfferService.cs`、`Game.Core/Services/RewardRouteOwnershipService.cs`）与现有 M1 契约和 Overlay（`docs/architecture/overlays/PRD-NEWROUGE-GAME-0001/08/08-Contracts-M1.md`、`08-Feature-Slice-M1-Warrior.md`）必须作为复用起点，禁止因命名包含 `ForTest` 就断言 `combat-reward-return` 整体已失败。
- 本次变更严格禁止扩展为 Combat/Map/Shop 全量重构、全仓 GDScript 迁移或玩法/数值/美术重设计。

## 2. 受控生产命令与不可变只读状态边界

- `Game.Core` 必须拥有奖励领取（confirm）、跳过（skip）及路由返回（route-return）的受控生产命令入口与不可变只读展示快照边界，且 `Game.Core` 与 `Game.Core/Contracts` 必须严格保持纯 C# BCL-only，不得引入任何 `Godot.*` 依赖。
- 生产调用链必须替换当前 `Game.Godot/Scripts/RewardScene.gd` 与 `Game.Godot/Scripts/Main.gd` 中通过 `ResolveRewardForTest`、`SkipRemainingRewardsForTest`、UI `*ForTest` 辅助钩子、`GetRewardOfferSnapshotForScene` 可变字典读取以及 `main.get("_reward_selection_state_by_context")` 内部状态直接访问驱动生产奖励流程的耦合缺口；既有 `*ForTest` 接口仅保留给隔离测试使用，不得继续充当生产入口。
- 公共边界必须优先复用 `OfferItem`、`OfferLockSnapshot`、`OfferProvenance`、`OfferSourceType`、`IOfferService`、`RewardOfferLockedEvent`、`RewardOfferPresentedEvent`、`RewardOfferSelectedEvent` 与 `RewardOfferSkippedEvent`；仅当 Stage 4 证明现有契约无法在不泄露可变字典的前提下表达受控生产命令或只读展示边界时，才允许经审阅补充最小公共契约。
- 本规范仅固定边界责任与不变量，严禁在规划阶段预先冻结未来内部类名、方法签名或 Godot 节点路径。

## 3. 原生 Reward 场景 C# 薄适配责任

- `Game.Godot/Scenes/Reward.tscn` 必须继续作为独立 route-owned 场景资产运行，不得退化为 Combat 内嵌面板或测试替身。
- Godot 侧必须通过必要的 C# 薄适配层桥接原生 `Reward.tscn` 与受控生产命令及不可变只读状态，负责将锁定候选展示映射到原生控件、保持重复提交保护（duplicate-submit guard）并维持单次写回语义。
- 薄适配必须完整保留原生 `Reward.tscn` 的既有布局、资产引用、手工视觉/编辑区域（manual visual/authoring zones）与本地化文本键，不得覆盖人工维护区域，也不得破坏既有的 Map 节点完成返回与 Boss 结算（Settlement）路由归属。

## 4. 确定性重入与 Continue 存档恢复连续性

- 奖励界面的重入与 `Continue` 恢复必须严格遵守 `ADR-0032`：首次展示即锁定候选集合与展示顺序，退出重进或读档后必须保持完全一致的候选身份、顺序与已领取/跳过状态，不得重新抽样。
- 纯 UI 展示、焦点切换、语言刷新或返回预览不得推进任何 RNG 流状态。
- 存档边界必须维持既有规则：战斗中不保存中间态，仅在合法节点/奖励边界写盘；遇到损坏、版本不兼容或校验失败的存档时必须 fail-closed 阻断 `Continue` 并向玩家呈现明确恢复信息。

## 5. 验证与规划前约束

- 领域命令、只读快照与确定性锁定规则必须具备 `Game.Core.Tests` 下的 xUnit 覆盖；原生场景接线、真实引擎输入与幂等返回必须具备 `Tests.Godot` 下的 GdUnit4 覆盖，同时保持独立人工视觉与交互手感验收边界，不得以协议夹具或静态扫描冒充真实运行通过。
- 在进入前置 3A/3B 规划采纳前，不得修改 `.taskmaster/tasks/*.json`，不得删除任何成熟 Task 伪造零 Task 外观，也不得预建假 Task、witness Task 或 Chapter 5 readiness 记录。
