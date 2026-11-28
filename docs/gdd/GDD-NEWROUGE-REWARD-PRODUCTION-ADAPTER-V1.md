# NewRouge 奖励生产命令与原生场景薄适配增量规范

GDD-ID: GDD-NEWROUGE-REWARD-PRODUCTION-ADAPTER-V1
Status: Active-Incremental
Target-Flow: combat-reward-return
Baseline-Source: docs/gdd/GDD-NEWROUGE-TASK-BASELINE.md

本增量规范仅界定既有成熟流程 `combat-reward-return` 的真实生产边界缺口与存量复用要求，不替代 `GDD-NEWROUGE-TASK-BASELINE.md`，也不预创任何实施 Task 或 Chapter 5 readiness 记录。既有任务 `[61, 83, 84, 85, 114, 115, 128]` 仅作为存量盘点参考与复用基准，不代表本次需要重建或重跑的新任务清单。

## 1. 目标流程与存量复用边界

（a）本次增量变更必须保留既有 Flow 身份 `combat-reward-return`，不得新建同义奖励 Flow 或替代现有累计 MVG 基线（`docs/testing/mvg/m1-critical.json`、`docs/testing/mvg/m1-full.json`、`docs/testing/mvg/reward-pilot.json`）；（b）既有核心领域服务（`Game.Core/Services/DeterministicOfferService.cs`、`Game.Core/Services/RewardRouteOwnershipService.cs`）与现有 M1 契约和 Overlay（`docs/architecture/overlays/PRD-NEWROUGE-GAME-0001/08/08-Contracts-M1.md`、`08-Feature-Slice-M1-Warrior.md`）必须作为复用起点，禁止因命名包含 `ForTest` 就断言 `combat-reward-return` 整体已失败；（c）本次变更严格禁止扩展为 Combat/Map/Shop 全量重构、全仓 GDScript 迁移或玩法/数值/美术重设计。

## 2. 受控生产命令与不可变只读状态边界

（a）`Game.Core` 必须拥有奖励领取（confirm）、跳过（skip）及路由返回（route-return）的受控生产命令入口与不可变只读展示快照边界，且 `Game.Core` 与 `Game.Core/Contracts` 必须严格保持纯 C# BCL-only，不得引入任何 `Godot.*` 依赖，也不得引入任何非 BCL 第三方包或外部项目依赖。（b）奖励交互的成功领取、失败拒绝、取消/未结算退出、主动放弃与路由返回分支语义固定如下：（1）成功领取（confirm）：要求当前奖励上下文尚未完成单次结算且已提供有效范围内的候选索引，校验通过后精确提交 1 次奖励领取写回并经既有路由归属返回；（2）失败拒绝（failure / rejection）：当对 confirm 提交缺失候选选择或越界候选索引，或对 confirm、skip 在当前奖励已完成单次结算后重复提交时，受控命令确定性拒绝执行，保持奖励状态与完整玩家构筑状态零变更、不触发路由迁移，并返回明确拒绝状态供 UI 呈现提示；（3）取消/未结算退出（cancel / uncommitted exit）：本流程不设销毁或重置候选池的独立 cancel 命令，玩家在提交 confirm 或 skip 前取消当前高亮选择或执行未结算退出/返回预览时，仅清除未提交的本地 UI 选择态或退出当前视图，保持 OfferLockSnapshot 已锁定候选身份、顺序与未结算状态完全不变，零奖励写回且零推进任何 RNG 流；（4）主动放弃（skip）：仅要求当前奖励上下文尚未完成单次结算，不要求预先选中任何候选（无论当前无选择或存在本地高亮选择均直接生效，且若调用方传入附带索引参数亦不改变跳过语义、不领取任何候选），永久放弃本轮奖励，精确提交 1 次已跳过状态写回（零卡牌发放且完整玩家构筑状态零变更），并经既有路由归属幂等返回普通节点 Map 或 Boss 节点 Settlement。（c）生产调用链必须替换当前 `Game.Godot/Scripts/RewardScene.gd` 与 `Game.Godot/Scripts/Main.gd` 中通过 `ResolveRewardForTest`、`SkipRemainingRewardsForTest`、UI `*ForTest` 辅助钩子、`GetRewardOfferSnapshotForScene` 可变字典读取以及 `main.get("_reward_selection_state_by_context")` 内部状态直接访问驱动生产奖励流程的耦合缺口；既有 `*ForTest` 接口仅保留给隔离测试使用，不得继续充当生产入口。（d）公共边界必须优先直接复用 OfferItem、OfferLockSnapshot、OfferProvenance、OfferSourceType、IOfferService、RewardOfferLockedEvent、RewardOfferPresentedEvent、RewardOfferSelectedEvent 与 RewardOfferSkippedEvent；是否补充最小公共契约作为显式有界设计选择委派给 B 路线 Stage 4 契约绑定负责人（b-route-chapter4-binding owner）核验、记录并审阅批准：若既有 M1 契约已能完整表达受控生产命令与不可变只读展示边界且不泄露可变字典，则直接复用且零新增公共契约；仅当 Stage 4 书面核验记录证明既有契约确有表达缺口时，才由 b-route-chapter4-binding 审阅批准在 Game.Core/Contracts 与 docs/architecture/overlays/PRD-NEWROUGE-GAME-0001/08/08-Contracts-M1.md 中补充最小纯 C# BCL-only 公共契约，并由后续实施任务一致落地。（e）本规范仅固定边界责任与不变量，严禁在 3A/3B 规划阶段预先冻结未来内部类名、方法签名或具体 Godot 节点路径；具体内部实现命名作为有界实现选择委派至后续 Stage 4/6 实施负责人在既有 Game.Core 与 Game.Godot 边界内确定、记录并一致实现。

## 3. 原生 Reward 场景 C# 薄适配责任

（a）`Game.Godot/Scenes/Reward.tscn` 必须继续作为独立 route-owned 场景资产运行，不得退化为 Combat 内嵌面板或测试替身。（b）Godot 侧必须通过必要的 C# 薄适配层桥接原生 `Reward.tscn` 与受控生产命令及不可变只读状态，负责将锁定候选展示映射到原生控件、保持重复提交保护（duplicate-submit guard）并维持单次写回语义：首次有效提交必须精确提交 1 次写回（`== 1`），重复提交必须产生 `0` 次额外写回。（c）薄适配必须完整保留原生 `Reward.tscn` 的既有布局、资产引用、手工视觉/编辑区域（manual visual/authoring zones）与本地化文本键，不得覆盖人工维护区域，也不得破坏既有的 Map 节点完成返回与 Boss 结算（Settlement）路由归属。

## 4. 确定性重入与 Continue 存档恢复连续性

（a）奖励界面的重入与 `Continue` 恢复必须严格遵守 `ADR-0032`：首次展示即锁定候选集合与展示顺序，退出重进或读档后必须保持完全一致的候选身份、顺序与已领取/跳过状态，不得重新抽样。（b）纯 UI 展示、焦点切换、语言刷新或返回预览不得推进任何 RNG 流状态。（c）存档写盘时机与异常恢复规则固定如下：战斗进行中严禁保存任何中间态；在本奖励流程中，自动存档（autosave）仅允许在两个确定性边界写盘——（1）战斗结算进入奖励并首次生成锁定 OfferLockSnapshot 时，以及（2）单次有效 confirm 或 skip 完成结算写回并准备移交路由返回 Map 或 Settlement 时；纯 UI 浏览、焦点切换、语言刷新、取消高亮选择或未结算退出预览严禁改写已锁定存档。当读档遇到损坏（corrupt）、版本不兼容（version-incompatible）或校验失败（validation-failed）的存档时，必须 fail-closed 阻断 Continue 入口、保留原磁盘存档文件不静默覆盖，并向玩家明确展示具体阻断原因类别（存档损坏/版本不兼容/校验失败）以及返回标题主菜单或开启新局（New Run）的可执行恢复操作提示。

## 5. 验证与规划前约束

领域命令、只读快照与确定性锁定规则必须具备 Game.Core.Tests 下的 xUnit 覆盖；原生场景接线、真实引擎输入以及重复确认/跳过/返回输入仅完成单次路由迁移的幂等返回必须具备 Tests.Godot 下的 GdUnit4 覆盖；独立人工视觉与交互手感验收由人类 QA/操作审阅员（human reviewer）执行，通过标准固定为：（1）原生 Reward.tscn 三卡槽布局、卡牌美术资源引用与手工编辑区域完整呈现且无遮挡或错位，（2）中英文本地化文本键完整解析显示且无裸键名或异常截断，（3）焦点高亮、确认领取、失败拒绝提示、主动跳过与路由返回交互反馈清晰无卡顿，审阅结论必须独立记录至人工验收回执 sink（manual:reward-visual-and-feel-signoff）供完成度裁决消费，严禁以自动化测试、协议夹具或静态扫描替代独立人工签收或冒充真实运行通过。

在进入前置 3A/3B 规划采纳前，不得修改 `.taskmaster/tasks/*.json`，不得删除任何成熟 Task 伪造零 Task 外观，也不得预建假 Task、witness Task 或 Chapter 5 readiness 记录。
