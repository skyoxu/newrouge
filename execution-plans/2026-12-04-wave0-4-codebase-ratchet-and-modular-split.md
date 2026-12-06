# Wave 0-4 Codebase Ratchet and Modular Split Execution Plan

- Title: Wave 0-4 Codebase Ratchet, Doc Slimming, Audit-Closure Decoupling, and Modular Split
- Status: active
- Branch: build/cloud-epic2-recovery-20261111
- Git Head: 0e898702
- Goal: Establish a deterministic 3-level code-size and audit-closure ratchet gate in Wave 0, then execute contract-preserving documentation slimming, audit-closure leaf extraction, and modular splits across Waves 1-4 without breaking B-route authority, consumer alignment, or Windows CI gates.
- Scope: Repository-level Python tooling under `scripts/python/` and `scripts/sc/`, gate wiring in `scripts/python/run_gate_bundle.py`, governance docs under `docs/workflows/` and `docs/agents/`, and Wave 3-4 planning/audit modules. Strictly excludes `workflow.md`, `sanguo.md`, `.claude/**`, `.agents/skills/bmad-*`, `_bmad/**`, Lock Set 1, and Story 25 AST-locked files.
- Current step: Wave 4B (plan_mvg.py split)
- Last completed step: Wave 4A (plan_capabilities.py split)
- Stop-loss: Stop immediately if any hard gate regresses, if `check_code_size_ratchet.py` enters `tool_identity` closure, if Lock Set 1 or Story 25 AST-locked files would need edits, or if any newly created Python file exceeds 400 lines or any newly created function exceeds 80 lines.
- Next action: Commit Wave 4A (`scripts/python/plan_capabilities.py` 2,398L -> 308L contract-preserving facade + 11 flat `_plan_capabilities_*.py` modules all <= 400L and all functions <= 80L, CI workflow path sync in `b-route-runtime-deterministic.yml` and `planning-production-acceptance.yml`, ratchet tightened `oversized_files` 271 -> 270 and `oversized_functions` 977 -> 970 with `tool_identity_closure_max` = 166 and `tool_identity_logical_owners` = 151) via parent orchestrator and execute Wave 4B (`plan_mvg.py` modular split + CI path sync + final ratchet tighten).
- Recovery command: `py -3 -B scripts/python/check_code_size_ratchet.py` and `py -3 -B scripts/python/validate_recovery_docs.py`
- Open questions: None for Wave 0-4A; Wave 4B will split `plan_mvg.py` into a `<= 400`-line contract-preserving facade plus flat `_plan_mvg_*.py` helpers under `tool_identity_logical_owners` governance.
- Exit criteria: Wave 0-4 gates green, 3-level ratchet + `tool_identity_logical_owners` active in `run_gate_bundle.py`, `plan_capabilities.py` decoupled from `tool_identity` closure in Wave 3 (`tool_identity_closure_max` locked at 166 Lock Set 1 floor with 151 logical owners), and `plan_capabilities.py` / `plan_mvg.py` split into `<= 400`-line contract-preserving facades plus flat helpers in Wave 4.
- Related ADRs: `docs/adr/ADR-0040-b-route-stages-authority-and-activation.md`, `docs/adr/ADR-0064-b-route-audit-closure-leaf-decoupling.md`
- Related decision logs: n/a (Wave 3 closure governance is formally recorded in `docs/adr/ADR-0064-b-route-audit-closure-leaf-decoupling.md`; no separate decision log required)
- Related task id(s): n/a (repository-level engineering governance and refactoring program spanning multiple B-route tooling modules rather than a single Taskmaster gameplay task)
- Related run id: n/a (deterministic offline governance and modularization work, not tied to a single Chapter 6 pipeline run id)
- Related latest.json: n/a (no Chapter 6 task pipeline `latest.json` artifact applies to Wave 0-4 tooling governance)
- Related pipeline artifacts: `logs/ci/2026-12-04/wave0-ratchet/verify.log`, `logs/ci/2026-12-04/code-size-ratchet/summary.json`, `logs/ci/2026-12-04/wave1-docs/verify.log`, `logs/ci/2026-12-05/wave2a-split/verify.log`, `logs/ci/2026-12-05/wave2a-split/sc-internal-imports.json`, `logs/ci/2026-12-06/wave2b-verify/verify.log`, `logs/ci/2026-12-06/wave2b-verify/sc-imports.json`, `logs/ci/2026-12-06/wave3-closure/closure-blocker-analysis.json`, `logs/ci/2026-12-06/wave3-closure/verify.log`, `logs/ci/2026-12-06/wave4a-capabilities/verify.log`

## Why Rewritten From Original Draft

Ground-truth inspection against HEAD `5ed930a43aac68bb341856a6c709797fed3420f8` surfaced five hard architectural constraints requiring this rewritten plan:

1. **Flat helper layout instead of subdirectories**: `_b_route_migration_closeout.py` (line 350) copies flat `scripts/python/*.py` files only. All extracted helpers MUST use flat `scripts/python/_<owner>_*.py` naming rather than nested subpackages.
2. **Contract-preserving facades (`<= 400` lines) instead of 60-line shells**: `_b_route_consumer_alignment.py` enforces single-hop AST/token checks and tests rely on direct `mock.patch` targets on owner module symbols. Facades must preserve exported symbols, CLI contracts, and patch seams while staying `<= 400` lines.
3. **Gate-bundle wiring instead of harness step counts**: `scripts/python/check_code_size_ratchet.py` wires into `scripts/python/run_gate_bundle.py` (plus `obligations_unittest`) and `docs/workflows/gate-bundle.md`, avoiding brittle step-count assertions in `local_hard_checks_harness.py`.
4. **Anchor-preserving doc slimming**: Slimming `AGENTS.md` and `docs/workflows/script-entrypoints-index.md` must preserve all 5 gate anchor sets (including all 22 `b-route-*` tokens in `AGENTS.md` and 27 tokens in `script-entrypoints-index.md`). `sanguo.md` and `workflow.md` remain untouched.
5. **Wave 3 decoupled strictly before Wave 4**: Extracting pure leaf helpers (`_mvg_capability_validation.py`, `_mvg_snapshot_digest.py`, `_mvg_envelope_paths.py`) to sever cross-layer upward edges (`plan_capabilities.py` exiting `tool_identity`), writing `ADR-0064`, syncing `rules_identity` / `policy_observations`, and adding `tool_identity_logical_owners` alongside `tool_identity_closure_max` (locked at the 166-file Lock Set 1 static floor with 151 logical owners) must land in Wave 3 before touching `plan_capabilities.py` and `plan_mvg.py` in Wave 4.

## Wave Roadmap

### Wave 0: Execution Plan and 3-Level Ratchet Gate
- **Scope**: Author this execution plan; implement `scripts/python/check_code_size_ratchet.py` (Level 1 file lines `<= 400`, Level 2 AST function lines `<= 80`, Level 3 `tool_identity` closure size); wire into `scripts/python/run_gate_bundle.py` and `docs/workflows/gate-bundle.md`; update `docs/agents/12-execution-rules.md`; add `scripts/python/tests/test_code_size_ratchet.py`; generate `docs/workflows/code-size-ratchet.json` last.
- **Stop-loss**: Zero new files in `oversized_files` / `oversized_functions`; `check_code_size_ratchet.py` absent from `tool_identity` closure; fail-closed when baseline is missing in a real repo.
- **Verification**: `test_code_size_ratchet`, `check_code_size_ratchet.py`, `validate_recovery_docs.py`, `check_gate_bundle_consistency.py`, `check_workflow_gate_enforcement.py`, `validate_docs_utf8_no_bom.py`, `check_encoding.py --since-today`, `dev_cli.py b-route-consumer-alignment --root .`, and zero `__pycache__`/`.pyc`.

### Wave 1: Anchor-Preserving Doc Slimming
- **Scope**: Slim `AGENTS.md` and `docs/workflows/script-entrypoints-index.md` by routing detail to owner docs while retaining all 5 gate anchor sets (22 `b-route-*` tokens in `AGENTS.md`, 27 tokens in `script-entrypoints-index.md`). Keep `sanguo.md` and `workflow.md` untouched.
- **Stop-loss**: Abort if any anchor token, routing test, or consumer-alignment check drops or changes meaning.
- **Verification**: `test_agent_context_routing`, `b-route-consumer-alignment`, `validate_docs_utf8_no_bom.py`, `check_code_size_ratchet.py`.

### Wave 2: Low-Risk Non-Closure Oversized Module Splits
- **Scope**: Split oversized modules strictly outside `tool_identity`, Lock Set 1, and Story 25 AST-locked sets into `<= 400`-line contract-preserving facades plus flat `scripts/python/_<owner>_*.py` helpers, monotonically shrinking `docs/workflows/code-size-ratchet.json`.
- **Stop-loss**: Preserve all `mock.patch` seams, CLI signatures, and single-hop AST contracts; never let any baseline ceiling increase.
- **Verification**: Targeted unit suites, `check_code_size_ratchet.py`, `b-route-consumer-alignment`, `run_gate_bundle.py --mode hard`.

### Wave 3: Audit-Closure Leaf Decoupling and Closure Ratchet Tightening
- **Scope**: Extract 3 pure leaf modules (`_mvg_capability_validation.py`, `_mvg_snapshot_digest.py`, `_mvg_envelope_paths.py`) to sever cross-layer upward imports so `plan_capabilities.py` and `_capability_alignment.py` exit `tool_identity`; add `ADR-0064`; synchronize `rules_identity` and `policy_observations`; upgrade `check_code_size_ratchet.py` with `tool_identity_logical_owners` (151 canonical owners) alongside `tool_identity_closure_max` (166-file Lock Set 1 static floor).
- **Stop-loss**: Do not touch Lock Set 1 or Story 25 AST-locked files; preserve proof verification compatibility and deterministic digests.
- **Verification**: Source-audit/recovery/epoch test suites, `check_code_size_ratchet.py`, `b-route-consumer-alignment`, Epic 5 verify CLIs (`b-route-reward-adoption-verify`, `b-route-default-switch-verify`, `b-route-migration-closeout --fast --verify-committed`).

### Wave 4: `plan_capabilities.py` and `plan_mvg.py` Modular Split + CI Path Sync
- **Scope**: Split `scripts/python/plan_capabilities.py` and `scripts/python/plan_mvg.py` into `<= 400`-line contract-preserving facades backed by flat `scripts/python/_plan_capabilities_*.py` and `scripts/python/_plan_mvg_*.py` helpers; synchronize `.github/workflows/*.yml` path triggers for any new flat helpers; tighten `docs/workflows/code-size-ratchet.json`.
- **Stop-loss**: Preserve all CLI flags, artifact schemas, `mock.patch` targets, and `check_workflow_gate_enforcement.py` compliance.
- **Verification**: Capability/MVG/planning test suites, `check_workflow_gate_enforcement.py`, `check_code_size_ratchet.py`, `b-route-consumer-alignment`, and `run_gate_bundle.py --mode hard`.
