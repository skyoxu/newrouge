# ADR-0065: B-Route Host Fault Source Boundaries v4

- Status: Accepted
- Date: 2026-12-07
- Scope: Host-fault AST boundary policy (`scripts/python/_b_route_execution_transition.py`), observability policy allowlist (`scripts/python/_b_route_observability.py`), and portable source-only guard tests (`scripts/python/tests/test_b_route_story25_host_fault_guard.py`)
- Related:
  - `docs/adr/ADR-0040-b-route-stages-authority-and-activation.md`
  - `docs/adr/ADR-0041-b-route-review-hardening-resource-and-metadata-boundaries.md`
  - `docs/adr/ADR-0046-b-route-host-fault-source-boundaries.md`
  - `docs/adr/ADR-0064-b-route-audit-closure-leaf-decoupling.md`

## Context

`scripts/python/_b_route_execution_transition.py` enforces exact AST-level host-fault source boundaries (`_HOST_FAULT_POLICY`) against the frozen Story 2.5 base fixture (`10398b4179cd15342b2c0db02111136180654025`, pinned in `scripts/python/tests/fixtures/story25_host_fault_base_sources.json`). Under policy `newrouge.b-route-host-fault-source-boundaries.v3`, the Story 2.5 r47 (`589a6c97`) baseline of `scripts/python/_planning_skill_common.py` was pinned to SHA-256 `0190d35946e087c34c71301a8a771670087d8ef7808786263b5d5bac1755a9e2`.

Two already-merged, Lock Set 1 changes in `scripts/python/_planning_skill_common.py` (current SHA-256 `4c95be65c4948bafbde70fee9a941c28fc42a7765210486303d49257676ae808`) landed after the r47 baseline and caused `test_b_route_story25_host_fault_guard.py` to reject the current working tree:

1. `e568f1ff` (R52 Win32 `atomic_json` path-length & transient-retry / exclusive-temp ownership hardening): added unaliased `import errno` and `import stat`, constant assignment `_ATOMIC_JSON_WIN32_UNITS`, helpers `atomic_json_temp_path` and `atomic_json_win32_paths_fit`, and hardened `atomic_json`.
2. `7c820200`: added `reasoning_effort` keyword argument and `NEWROGUE_CODEX_REASONING_EFFORT` environment pass-through (enforcing `high`) in `run_isolated_model`.

Reverting or altering `scripts/python/_planning_skill_common.py` is forbidden because it is a Lock Set 1 file. Loosening the guard to a whole-file or whole-function mask is equally unacceptable because unreviewed changes in `scripts/python/_planning_skill_common.py` must continue to fail closed.

## Decision

1. **Advance `_HOST_FAULT_POLICY` from `v3` to `v4` with Exact AST Pinning**
   - Update `_HOST_FAULT_POLICY` in `scripts/python/_b_route_execution_transition.py` from `newrouge.b-route-host-fault-source-boundaries.v3` to `newrouge.b-route-host-fault-source-boundaries.v4`.
   - Update `_HOST_REVIEWED_AST["common.runner"]` to the exact AST digest of `run_isolated_model` (`aeaf23002e7f8de9e7d2e988e656d8a5468aef76a4bc9ba9ffe1b1a87b1a274d`).
   - Add `_host_common_atomic_projection` invoked inside `_host_common_projection` when `loop2=True` (leaving `loop2=False` / `historical-runner-only` untouched) to pin every audited `e568f1ff` AST node by exact digest or exact unaliased import shape:
     - Exact single unaliased `import errno` and `import stat` in `current` (rejected if aliased, combined, missing, or present in `original`).
     - Exact AST digest of `_ATOMIC_JSON_WIN32_UNITS` assignment (`common.atomic_units`: `b0d33a7be989a44c94646f2ac9c045e3784c62038e077a4794d9954afb54d93d`) in `current` (rejected if absent, modified, duplicated, or present in `original`).
     - Exact AST digests of `atomic_json_temp_path` (`common.atomic_temp`: `394428556a7f99410bb9ccdfe1fe3c99f754a4f20c40bec71e836f57ebbdad05`) and `atomic_json_win32_paths_fit` (`common.atomic_fit`: `a3496e617af9bbbaeaa1b208fd7db703f45c62011c240cb1ae2a688587dde585`) in `current` (rejected if modified, missing, or present in `original`).
     - Exact AST digests of `atomic_json` in both `current` (`_HOST_REVIEWED_AST["common.atomic_json"]`: `5bd87bb34a783819b8bf94131fa4cadc2124efde3122059e67a80c5e32bf6033`) and `original` (`_HOST_BASE_AST["common.atomic_json"]`: `8a5dcde97610259bce1b8b20dafa81e8becef4456044d23fd31a3a19b1e0cf1e`), replacing `atomic_json` in-place with `_host_marker("common.atomic_json")` in both trees.
   - Maintain strict code-size ratchet compliance (`scripts/python/_b_route_execution_transition.py <= 1333` lines; every function `<= 80` lines).

2. **Preserve Historical Observability Compatibility**
   - Retain `"newrouge.b-route-host-fault-source-boundaries.v3"` alongside `"newrouge.b-route-host-fault-source-boundaries.v4"` in `scripts/python/_b_route_observability.py` (`<= 3706` lines) so historical v3 receipts and logs continue to parse without re-signing or rewriting prior evidence.

3. **Expand Negative Tamper Coverage**
   - Update `scripts/python/tests/test_b_route_story25_host_fault_guard.py` to assert policy `newrouge.b-route-host-fault-source-boundaries.v4` and the current `_planning_skill_common.py` SHA-256 (`4c95be65c4948bafbde70fee9a941c28fc42a7765210486303d49257676ae808`).
   - Keep all existing negative tamper assertions intact and add explicit negative tamper tests proving that modifying `atomic_json`, `atomic_json_temp_path`, `atomic_json_win32_paths_fit`, `_ATOMIC_JSON_WIN32_UNITS`, or aliasing `errno` / `stat` imports in `current[COMMON]` fails closed with `TransitionError`.

## Consequences

- **Zero Lock Set 1 Mutations**: `scripts/python/_planning_skill_common.py` remains byte-for-byte untouched.
- **Unchanged Tool Identity Closure**: `tool_identity_closure_max=203` remains unchanged because no new modules enter the 3A transitive closure; the 3A `tool_identity` digest refreshes cleanly for `_b_route_execution_transition.py`.
- **Restored Guard Coverage**: Story 2.5 host-fault source boundary checks return to 100% green on PR and full verification runs while preserving strict fail-closed AST pinning on every host-fault slot.
- **Governance Boundary**: This ADR governs only the Story 2.5 host-fault source boundary policy revision (`v3` -> `v4`) and does not alter Lock Set 1 files, model budgets, semantic authority, or default B-route activation rules.
