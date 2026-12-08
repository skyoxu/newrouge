# ADR-0064: B 路线 3A 工具身份闭包跨层纯叶解耦与逻辑所有者门禁契约

- Status: Accepted
- Date: 2026-12-06
- Scope: 平面 B 3A 工具身份闭包（`scripts/python/_b_route_source_audit.py`）、纯叶提取模块（`scripts/python/_mvg_capability_validation.py`、`scripts/python/_mvg_snapshot_digest.py`、`scripts/python/_mvg_envelope_paths.py`）、策略摘要同步（`_b_route_planning_runtime.py`、`_b_route_adoption_review.py`）及逻辑所有者棘轮门禁（`scripts/python/check_code_size_ratchet.py`、`docs/workflows/code-size-ratchet.json`）
- Related:
  - `docs/adr/ADR-0038-semantic-delivery-topology.md`
  - `docs/adr/ADR-0038-mvg-candidate-admission.md`
  - `docs/adr/ADR-0040-b-route-stages-authority-and-activation.md`
  - `docs/adr/ADR-0062-3b-deterministic-70k-segmented-runtime.md`
  - `docs/adr/ADR-0063-multi-model-routing-and-gemini-isolated-runner.md`

## Context

`scripts/python/_b_route_source_audit.py` 的 `tool_identity()` 通过对本地 Python 源码执行全文件 `ast.walk` 传递收集静态 `import` / `from ... import` 依赖，以绑定 3A 独立来源审计与 3B 输入准备规则（`_b_route_planning_input.rules_identity`）的工具字节摘要。

经对仓库真实 AST 依赖图核验，当前 165 个 `.py` 文件的闭包由两部分构成：

1. **受冻结基线约束的不可变静态地板（Lock Set 1 与 Story 25 边界）**
   - `_b_route_inventory.py` 的 `rule_identity()` 与 `docs/planning/b-route/protection-input.v1.json` 以字节级 SHA-256 锁定了 `_b_route_inventory.py -> _b_route_initial_legacy.py -> _b_route_records.py` 链条。
   - `_b_route_records.py` 在静态 AST 中引用了 `_b_route_adoption_review.py`、`_planning_apply_journal.py`、`_b_route_protection.py`、`_b_route_operation_scope.py` 与 `_b_route_commit_projection.py`，并经由 Story 25 锁定的 `_b_route_frozen_native_reader.py` 与 `_mvg_capability_worker.py` 传递关联 3B 采纳/补偿运行时及 `plan_mvg.py`。在不破坏历史保护证明与 Story 25 宿主故障边界的前提下，上述静态链条构成了约 `163-166` 个文件的真实闭包地板。

2. **可无损剥离的跨层逆向污染边**
   - `openai_isolated_model_runner.py` 为校验分阶段综合产物直接导入顶层规划入口 `plan_capabilities.py`（`normalize_candidate_output`、`validate_candidate`、`validate_review_report`），将 Capability 规划编排器及其对齐发布辅助模块拉入运行器与 3A 审计闭包。
   - `_mvg_requirement_accounting.py` 为计算 `snapshot_digest` 直接导入 `_project_health_runtime_snapshot.py`，形成核算层向健康检查快照层的跨层耦合。
   - `_mvg_inspection_scope.py` 仅需纯路径与引用提取辅助函数（`_acceptance_refs`、`_reference_path`），却直接导入完整的 `_mvg_input_envelope.py`，使 `_b_route_sources.py` 主链直接挂载重型输入信封模块。

同时，仅依靠文件总数上限（`tool_identity_closure_max`）存在两方面治理缺口：其一，当某模块减少一个内部辅助文件但新增一个无关跨层业务模块时，文件总数不变却放行了跨层污染；其二，后续对闭包内既有大文件（如 `plan_mvg.py`）按职责拆分为扁平同源辅助模块（`scripts/python/_plan_mvg_*.py`）时，需要明确区分合法的同所有者模块拆分与未授权的新增跨层依赖。

## Decision

1. **剥离三条跨层逆向导入边并沉降为扁平纯叶模块**
   - 新增 `scripts/python/_mvg_capability_validation.py`（仅依赖标准库与 `_planning_skill_common.load_json`），承载 `CANDIDATE_SCHEMA`、`REVIEW_SCHEMA`、`normalize_candidate_output`、`validate_candidate` 与 `validate_review_report`；`openai_isolated_model_runner.py` 改为直接导入该纯叶模块，`plan_capabilities.py` 原名重导出以保持全部外部调用与单测兼容，使 `plan_capabilities.py` 与 `_capability_alignment.py` 彻底移出 `tool_identity` 闭包。
   - 新增 `scripts/python/_mvg_snapshot_digest.py`（仅依赖标准库 `hashlib` 与 `json`），承载 `snapshot_digest`；`_mvg_requirement_accounting.py` 改为导入该纯叶模块，`_project_health_runtime_snapshot.py` 原名重导出以保持既有消费方一致。
   - 新增 `scripts/python/_mvg_envelope_paths.py`（仅依赖标准库 `pathlib` 与 `re`），承载 `ENVELOPE_SCHEMA`、`TOPOLOGY_MANIFEST`、`TOPOLOGY_EDGES`、`_reference_path`、`_looks_like_path`、`_is_log_template` 与 `_acceptance_refs`；`_mvg_inspection_scope.py` 改为直接导入该纯叶模块，切断 `_b_route_sources.py -> _mvg_evidence_transport.py -> _mvg_inspection_scope.py` 对 `_mvg_input_envelope.py` 的直接依赖，同时由 `_mvg_input_envelope.py` 原名重导出。
   - 所有新增扁平辅助模块严格置于 `scripts/python/_mvg_*.py`，遵守单文件 `<= 400` 行、单函数 `<= 80` 行红线及 `_b_route_migration_closeout.py` 扁平拷贝契约。

2. **同步 3B 运行时规则与采纳策略摘要绑定**
   - 将 `_mvg_capability_validation.py`、`_mvg_snapshot_digest.py` 与 `_mvg_envelope_paths.py` 同步纳入 `scripts/python/_b_route_planning_runtime.py` 的 `rules_identity()` 以及 `scripts/python/_b_route_adoption_review.py` 的 `policy_observations()` 字节摘要列表，确保被提取的校验与摘要逻辑继续受 3B 运行时与采纳策略完整性保护。
   - `.github/workflows/b-route-runtime-deterministic.yml` 通过既有 `'scripts/python/_mvg_*.py'` 触发器自动覆盖全部新增纯叶模块。

3. **升级 `check_code_size_ratchet.py` 第三层门禁：数量上限 + 逻辑所有者白名单双锁**
   - 在 `docs/workflows/code-size-ratchet.json` 中除保留 `tool_identity_closure_max` 外，新增有序白名单 `tool_identity_logical_owners`。
   - 对闭包内模块路径实施逻辑所有者归一化：凡形如 `scripts/python/_<owner>_*.py`（或同目录子模块）且其父级 `scripts/python/<owner>.py` 或 `scripts/python/_<owner>.py` 已属于受批逻辑所有者的拆分辅助模块，统一归一化至该父级逻辑所有者标识；任何未在 `tool_identity_logical_owners` 注册的新逻辑所有者一旦进入任一 `RUNNER_SEEDS` 闭包，门禁即使在文件总数未超标时也立即以 `tool_identity_unexpected_owner` 阻断（Fail-Closed）。
   - 该机制同时满足两项不变式：永久封堵 `plan_capabilities.py` 及其他外部业务模块回流污染 3A 闭包，同时允许后续阶段对已登记所有者（如 `plan_mvg.py`）实施受控的 `scripts/python/_plan_mvg_*.py` 职责拆分并显式更新基线计数。

## Consequences

- **Positive**：在不触碰任何 Lock Set 1 字节摘要文件与 Story 25 AST 锁定文件的前提下，将 `plan_capabilities.py` 彻底剥离出 3A `tool_identity` 闭包，消除后续拆分 `plan_capabilities.py` 对隔离运行器身份的影响，并通过 `tool_identity_logical_owners` 封死平替式跨层渗入漏洞。
- **Negative / Trade-offs**：因 `_b_route_records.py` 历史字节锁定的存在，闭包文件计数维持在约 `166` 的真实静态地板；新增 3 个纯叶模块增加了少量策略摘要登记项。
- **Governance Boundary**：本契约仅治理 Python 工具链模块边界与静态代码门禁，不改变 `docs/adr/ADR-0038-semantic-delivery-topology.md`、`docs/adr/ADR-0038-mvg-candidate-admission.md`、`docs/adr/ADR-0040-b-route-stages-authority-and-activation.md`、`docs/adr/ADR-0062-3b-deterministic-70k-segmented-runtime.md` 与 `docs/adr/ADR-0063-multi-model-routing-and-gemini-isolated-runner.md` 规定的语义权威、模型隔离与路线准入规则。
