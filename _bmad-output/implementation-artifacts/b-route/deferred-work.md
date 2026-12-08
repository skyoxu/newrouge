
- source_spec: `_bmad-output/implementation-artifacts/b-route/spec-2-2-independent-cumulative-source-audit.md`
  summary: 恢复的既有BMAD架构lint_spine以子串代替显式字段标签，可能漏报Binds/Prevents缺失。
  evidence: `_bmad/bmm/plan/bmad-architecture/scripts/lint_spine.py:142` 对正文做 `f in low`；只有Rule且含unbinds/prevents的正文即可通过。来源为58b7d6e恢复的运行时资产，当前Story未修改该linter；需后续工具维护中补显式标签识别及负例，避免架构Reviewer Gate错误放行。

- source_spec: `_bmad-output/implementation-artifacts/b-route/spec-2-3-task-independent-planning-workspace.md`
  summary: 补充合格真实3A proof通过只读验证、正式3B准备及当前load重验的阳性集成证据。
  evidence: 原始真实audit04均有blocking findings且当前工具身份已漂移；成功单测显式使用assembly seam。用户目前暂停新的真实模型调用，不得伪造real资格；待有当前合格原始proof后补测。

- source_spec: `_bmad-output/implementation-artifacts/b-route/spec-2-7-public-commit.md`
  summary: B1：defer：原有中断消歧边界，交 2.8
  evidence: 硬退出可留下原子临时文件，严格 inventory 会安全阻断。原 AC 明确自动 recover 属于 2.8；不忽略或删除残留，不宣称该窗口已恢复。独立 Astra 范围评判确认不新增 2.7 自动恢复前置。

- source_spec: `_bmad-output/implementation-artifacts/b-route/spec-2-7-public-commit.md`
  summary: B8：defer：原有配置风险，未证实 medium
  evidence: 基线已使用同一 git status，未取得本工作实际 fsmonitor 配置或执行证据；需实际配置和可达调用证据才能判断影响。本轮不修改 Git 或主机安全配置。

- source_spec: `_bmad-output/implementation-artifacts/b-route/spec-2-7-public-commit.md`
  summary: G2：defer：历史 v3 维护覆盖限制
  evidence: 旧公开 v3 正向渲染接线缺直接维护断言，原 26 方法只按实际覆盖复用。独立 Astra 确认当前默认 2.7 已拒绝 fresh v3，此历史消费属于 2.8，不能倒加为当前 2.7 前置；真实 proof3 仍待完成。

- source_spec: `_bmad-output/implementation-artifacts/b-route/spec-2-7-public-commit.md`
  summary: G3：defer：历史 OP03 维护覆盖限制
  evidence: 原七方法确实执行过，但不能宣称全部验证成功 binding 构造。当前 2.8 历史消费者不重构旧 binding；不移植旧实现或改冻结 R56。当前 15 方法 DATA/接口适配器已注册并通过，但不充当真实恢复验收。

- source_spec: `spec-2-9-completed-planning-reuse.md`
  summary: 闭包外新增实际Requirement分母后的自动完成项重基尚未证明属于当前无关元数据复用合同，不新增交付阻塞。
  evidence: B3为maybe-false/medium；当前完整分母不兼容明确miss/fresh。若扩展，须证明治理闭包、原单项语义和全部验证分母的相容性；不伪称已支持。

## Deferred from: code review of Epic 1 Stories 1.1-1.6 (2026-11-19)

- source_spec: `_bmad-output/implementation-artifacts/b-route/spec-1-1-*.md` .. `spec-1-6-*.md`
  summary: Inventory 与 codec 的路径规范化设计边界：inventory 观测层与 codec 内容身份层各自规范化，统一需跨 Story 1.1/1.3 的合同修订，非本轮引入。
  evidence: `logs/ci/2026-11-19/epic1-review/`；既有跨 Story 设计边界，非本轮引入，不新增 Epic 1 交付阻塞。

- source_spec: `_bmad-output/implementation-artifacts/b-route/spec-1-1-*.md` .. `spec-1-6-*.md`
  summary: 载体文件删除的表示：当前以缺失诊断阻断而非显式删除记录，属跨 Story 载体合同设计，留待后续 Epic 定义。
  evidence: `logs/ci/2026-11-19/epic1-review/`；既有跨 Story 设计边界，非本轮引入，不新增 Epic 1 交付阻塞。

- source_spec: `_bmad-output/implementation-artifacts/b-route/spec-1-1-*.md` .. `spec-1-6-*.md`
  summary: 非 UTF-8 二进制登记来源：当前按 raw bytes 绑定并在文本解码处阻断，二进制来源的正式支持需新合同。
  evidence: `logs/ci/2026-11-19/epic1-review/`；既有跨 Story 设计边界，非本轮引入，不新增 Epic 1 交付阻塞。

- source_spec: `_bmad-output/implementation-artifacts/b-route/spec-1-1-*.md` .. `spec-1-6-*.md`
  summary: 历史带日期 `story-1-*-windows.yml` 分支触发器：持续 Windows 回归已由 `scripts/python/run_gate_bundle.py` 登记五个 B 路线 suite 取代，旧 workflow 清理另行处理。
  evidence: `logs/ci/2026-11-19/epic1-review/`；既有跨 Story 设计边界，非本轮引入，不新增 Epic 1 交付阻塞。

- source_spec: `_bmad-output/implementation-artifacts/b-route/spec-1-1-*.md` .. `spec-1-6-*.md`
  summary: `protection-input.v1.json` 与 `epic1-handoff.v1.json` 中原环境 `logs/ci/2026-11-03..04` 路径：属历史证据引用，按原字节保留，不在本轮重写。
  evidence: `logs/ci/2026-11-19/epic1-review/`；既有跨 Story 设计边界，非本轮引入，不新增 Epic 1 交付阻塞。

## Deferred from: code review of Epic 2 Stories 2.1-2.7 (2026-11-19)

- source_spec: `_bmad-output/implementation-artifacts/b-route/spec-2-1-*.md` .. `spec-2-7-*.md`
  summary: Story 25 AST/字节锁保护文件（`_b_route_planning_input.py`、`_b_route_planning_runtime.py`、`_b_route_execution_transition.py`、`_b_route_issue_accounts.py`、`_planning_skill_common.py`、`_codex_app_server.py`、`_mvg_worker_lifetime.py`、`_b_route_frozen_native_reader.py`）中的非阻塞历史边界留待专门 source-epoch 过渡升级处理。
  evidence: `logs/ci/2026-11-19/epic2-review/epic2-verification-summary.json`；受 `test_01_story25_ast_and_semantic_lock_guard` 锁护，本轮严禁改动锁护文件，不新增 Epic 2 交付阻塞。

- source_spec: `_bmad-output/implementation-artifacts/b-route/spec-2-1-*.md` .. `spec-2-7-*.md`
  summary: CI `push` 快速子集与旧 `story-2-1-windows.yml` 工作流后续统一清理。
  evidence: `.github/workflows/b-route-runtime-deterministic.yml` 与 `logs/ci/2026-11-19/epic2-review/`；当前确定性回归已由 `run_gate_bundle.py` 与 `b-route-runtime-deterministic.yml` 覆盖，历史分支触发器清理另行排期。

- source_spec: `_bmad-output/implementation-artifacts/b-route/spec-2-6-frozen-adoption-operation.md`
  summary: `origin_profile` v2 扩展负向单测增强。
  evidence: `logs/ci/2026-11-19/epic2-review/`；当前 `origin-prepare` 与默认 profile 路径已覆盖，v2 扩展字段与更多异常组合负向用例列为后续测试增强项。

## Deferred from: code review of Story 2.8 (2026-11-20)

- source_spec: `_bmad-output/implementation-artifacts/b-route/spec-2-8-public-recovery.md`
  summary: 未发布失败补偿之上的多跳补偿链（multi-hop compensation chains on failed unpublished compensation）。
  evidence: `logs/ci/2026-11-20/story-2-8-review/`；当前合同约束每个原 claim 仅允许单一受审阅补偿接续，多跳未发布补偿链需新 ADR 与状态机协议，不阻塞 Story 2.8 收口。

- source_spec: `_bmad-output/implementation-artifacts/b-route/spec-2-8-public-recovery.md`
  summary: 单路径 `task-origins.v1.json` 正式 schema 合约收敛。
  evidence: `logs/ci/2026-11-20/story-2-8-review/`；当前 `origins` 与六正式 schema 保持 Epic 1/2 兼容性，单路径正式 schema 修订留待后续治理 Story 统一变更。

- source_spec: `_bmad-output/implementation-artifacts/b-route/spec-2-8-public-recovery.md`
  summary: 分段审阅实时模型派发期间长期持有 `business_guard` 的锁粒度优化。
  evidence: `logs/ci/2026-11-20/story-2-8-review/`；当前 `business_guard` 仅锁定当前操作业务 scope 而不持有全局 `metadata/WRITER`，无关 scope 可继续推进；将实时模型调用移出业务锁并改为无锁提交重验留待后续并发优化。

- source_spec: `_bmad-output/implementation-artifacts/b-route/spec-2-8-public-recovery.md`
  summary: 历史 `ADR-0060` 83-pin `LEGACY_POLICY` 修复纪元（`_b_route_compensation_review_repair.py`）。
  evidence: `logs/ci/2026-11-20/story-2-8-review/`；该 83-pin 与 `LEGACY_POLICY` 刻意锚定已发布的 ADR-0060 历史纪元以保障原始字节复验，不得在无专门纪元退役 ADR 下改动或删除。

## Deferred from: bmad-simplify-review of 19339ad1..2cd0ddc2 (2026-12-04)

- source_spec: `_bmad-output/implementation-artifacts/b-route/spec-1-6-migration-preflight.md` .. `spec-4-8-process-observability.md`
  summary: `[W1]` 共享工作流基线文件上的只读缓存扩展（如 `test_b_route_performance_optimizations` 之外的更大范围只读路径预热）与长生命周期子进程外部锁粒度优化。
  evidence: `logs/ci/2026-12-04/bmad-simplify-review/`；当前阶段保持现有 `business_guard` 业务 scope 锁与确定性只读缓存边界不变，避免跨 Story 引入额外状态机或放宽锁保护，留待后续性能治理周期评估。

- source_spec: `docs/agents/12-execution-rules.md` / `AGENTS.md`（代码体量棘轮原则豁免登记）
  summary: `[D3]` 既有超标存量模块在本轮 Epic 1-5 性能优化中的最小必要增量豁免记录（所有新增模块与新增测试文件均已拆至 `<= 400` 行且新增函数 `<= 80` 行）。
  evidence: `logs/ci/2026-12-04/bmad-simplify-review/`；`_b_route_fast_cache.py`（拆出 `_b_route_fast_cache_bundle.py`）、`_b_route_segmented_runner.py`（拆出 `_b_route_segmented_runner_evidence.py`）与性能测试套件（拆为 4 个测试模块 + 2 个辅助模块）均满足 `<= 400` 行与函数 `<= 80` 行红线，`_mvg_capability_selection.py` 通过顺序/并发去重实现净减行；其余既有超标模块（如 `_b_route_3b_segmented_runtime.py`、`_b_route_consumer_alignment.py`、`_b_route_planning_runtime.py` 等）中为线程安全锁、消费者登记与策略引脚保留的少量必要净增已按用户 `[D3]` 方案 A 确认登记豁免，后续拆解留待独立重构排期。
