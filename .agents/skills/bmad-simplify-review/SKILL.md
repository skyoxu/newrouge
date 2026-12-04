---
name: bmad-simplify-review
description: >-
  Non-invasive bridge combining any repository's untouched original BMAD code
  review (bmad-code-review or bmad-review) with Anthropic's official
  code-simplifier subtractive review. Use when the user wants BMAD adversarial
  review paired with code-simplifier bloat/complexity reduction, or says
  "bmad simplify review", "combined review", or "additive and subtractive
  code review".
---

# BMAD + Official `code-simplifier` Bridge Review

Connect any repository's untouched original BMAD review workflow (additive
defect, edge-case, verification-gap, and acceptance auditing) with Anthropic's
official `code-simplifier` (subtractive clarity, deduplication, and
anti-over-engineering review) in one coordinated workflow.

## Non-Negotiable Boundaries

1. **Zero Modification to Original BMAD**:
   - NEVER edit, patch, override, or write to `.agents/skills/bmad-*` or
     `_bmad/**` in any repository.
   - Consume the active repository's existing BMAD skill files strictly
     read-only, exactly as installed in that repo.
2. **Audit-Only During Phase 2**:
   - The official Anthropic `code-simplifier` prompt normally acts
     autonomously; inside this bridge workflow, Phase 2 MUST run it in
     **read-only audit mode** so zero files are mutated before unified triage
     and human confirmation.
3. **Safety & Contracts Always Beat Brevity**:
   - Any `code-simplifier` suggestion that weakens a security check, boundary
     validation, schema/contract rule, anti-bypass guard, locked/zero-touch
     file rule, or BMAD acceptance requirement is automatically vetoed.
4. **Respect Session Role Constraints**:
   - If the active session is a parent orchestrator restricted from direct code
     edits or test execution, keep orchestration/triage in the parent and
     delegate Phase 4 code edits and test runs to a leaf subagent.

---

## Step 1: Discover Workspace Setup & Review Scope

1. Determine the review target:
   - Default: current working-tree diff (`git diff` + staged + untracked files
     in scope) or the branch/commit range or story/spec file specified by the
     user.
   - Record `{spec_file}` if a BMAD story/spec file is provided (`full` mode);
     otherwise `no-spec` mode.
2. Locate the active repository's untouched BMAD review skill (check in order):
   - Primary: `<repo>/.agents/skills/bmad-code-review/SKILL.md`
   - Fallback (or when explicitly requested): `<repo>/.agents/skills/bmad-review/SKILL.md`
   - If neither exists in the workspace, tell the user BMAD is not installed in
     this repository and run Track B (`code-simplifier` audit) alone.
3. Load the official Anthropic `code-simplifier` reference from the sibling
   skill:
   `../code-simplifier/references/anthropic-official-code-simplifier.md`
   (and follow `../code-simplifier/SKILL.md` operating rules).
4. Read the active repository's local standards (`AGENTS.md`, `CLAUDE.md`,
   `GEMINI.md`, or `**/project-context.md` if present) and pass them to Track B
   so repo-specific language rules override the JS/TS examples in the upstream
   `code-simplifier` text.

---

## Step 2: Run Dual-Track Parallel Review

Execute Track A and Track B in parallel whenever subagents are available (or
sequentially if subagents are unavailable), both inspecting the exact same
diff `{diff_output}`:

### Track A — Original BMAD Review (Additive)

- Follow the active repository's untouched `bmad-code-review` Steps 1 and 2
  verbatim (resolving its own `customize.toml` and launching its parallel
  layers: `blind-hunter`, `edge-case-hunter`, `verification-gap`, and when
  `{spec_file}` is present, `acceptance-auditor`).
- If using `bmad-review` instead, run its applicable code lenses verbatim.
- Tag every Track A finding with its original BMAD layer `id`.

### Track B — Official Anthropic `code-simplifier` (Subtractive, Audit-Only)

Launch one context-isolated reviewer subagent (using the session's inherited
model policy — never hardcode forbidden or downgraded models) with:

- The full verbatim specification from
  `../code-simplifier/references/anthropic-official-code-simplifier.md`;
- The active repository's coding standards and safety/zero-touch constraints;
- The target `{diff_output}` and list of touched files;
- Explicit override instructions:
  > **AUDIT-ONLY OVERRIDE**: Do NOT edit any files. Inspect `{diff_output}` and
  > read surrounding code/call sites in touched files. Identify concrete
  > behavior-preserving simplifications under the 5 official `code-simplifier`
  > pillars:
  > 1. Duplicated logic introduced in the diff or code that reimplements an
  >    existing helper in the repository;
  > 2. Unnecessary wrapper layers, speculative abstractions, or dead code;
  > 3. Deep nesting, tangled control flow, nested ternaries, or oversized
  >    newly added functions that can be made clearer and flatter;
  > 4. Redundant comments restating obvious code or needless AI boilerplate.
  >
  > Do NOT suggest deleting security checks, input/contract validation,
  > anti-bypass invariants, or error handling at trust boundaries. Return ONLY
  > a structured Markdown list of findings, each with:
  > - `location` (`file:line-range`)
  > - `title` (one-line summary)
  > - `detail` (exact simplification + why behavior is 100% preserved)
  > - `estimated_delta` (e.g. `-25 lines` or `reuse existing helper X`)
  > Return an empty list if no real simplification opportunity exists.

---

## Step 3: Unified Triage & Conflict Resolution

Perform BMAD Step 3 triage across both tracks — always reading surrounding
source code and call sites before rating any finding:

1. **Normalize & Deduplicate**:
   - Preserve Track A findings with their original BMAD `source` layer IDs.
   - Preserve Track B findings with `source = "code-simplifier"`.
   - Deduplicate only findings with the same claim and same required action.
2. **Resolve Cross-Track Conflicts Explicitly**:
   - **Rule 1 (Safety/Contract Veto)**: If a `code-simplifier` finding would
     remove or relax a check, branch, type check, or test relied on by any BMAD
     finding, repo contract, or existing test, classify it as `dismiss` and
     record `vetoed: required for safety/contract`.
   - **Rule 2 (Patch + Simplify Fusion)**: If a BMAD `patch` finding adds
     missing validation or error handling in multiple duplicated sites that
     `code-simplifier` flagged for consolidation, merge them into one clean
     action: extract/reuse the shared helper once AND apply the BMAD fix there.
   - **Rule 3 (No Speculative Scope Creep)**: Move any `code-simplifier` item
     touching pre-existing code outside the current diff to `defer`.
3. **Bucket Remaining Findings**:
   - `decision-needed` (BMAD; requires user decision before patching)
   - `patch` (BMAD; unambiguous correctness/edge-case/spec fixes)
   - `simplify` (`code-simplifier`; verified behavior-preserving refinements)
   - `defer` (pre-existing out-of-scope findings from either track)
   - Track `dismiss` counts separately (`bmad_dismissed`, `simplifier_vetoed`).

---

## Step 4: Present, Confirm (HALT), and Apply in Order

1. **If a BMAD `{spec_file}` is provided**: Follow original BMAD Step 4
   sections 2–3 for persisting BMAD findings to the story file (do not pollute
   the story's formal review checklist with optional `simplify` items unless
   the user chooses to track them).
2. **Present the Unified Summary**:
   - List `decision-needed`, `patch` (BMAD), `simplify` (`code-simplifier`),
     `defer`, and dismissed/vetoed counts clearly in two labeled sections so
     the user immediately sees additive fixes vs subtractive simplifications.
3. **Human Checkpoint (HALT)**:
   - Resolve any `decision-needed` items first (exact BMAD Step 4 rule).
   - Then ask the user how to proceed (wait for user choice before editing):
     1. **Apply all `patch` + `simplify` items** (recommended balanced pass)
     2. **Apply BMAD `patch` items only** (skip simplifications)
     3. **Apply `simplify` items only**
     4. **Walk through items individually** before choosing
     5. **Leave as report / action items only** (no edits)
4. **Ordered Execution (when edits are approved)**:
   - **Pass 1 (Correctness First)**: Apply all approved BMAD `patch` fixes.
   - **Pass 2 (Behavior-Preserving Simplification)**: Apply all approved
     `simplify` refinements strictly preserving Pass 1's behavior and contracts.
   - **Pass 3 (Regression Verification)**: Run the repository's relevant unit /
     contract / lint checks covering touched files. If a `simplify` edit causes
     any test or contract failure, revert that specific `simplify` edit — never
     weaken a test to accommodate simplification.
   - **Pass 4 (BMAD Status Sync)**: If `{spec_file}` was provided, complete
     original BMAD Step 4 section 6 (`story` status and `sprint-status.yaml`
     sync) based strictly on BMAD finding resolution and verified test results.

---

## Step 5: Completion Summary

Emit a concise final summary containing:
- **BMAD Track**: `decision-needed` / `patch` applied / `defer` / `dismissed`
- **`code-simplifier` Track**: `simplify` applied / `vetoed-for-safety` / `defer`
- **Verification**: exact test/check commands run and pass status
- **Story Sync**: updated status if `{spec_file}` was present, otherwise `N/A`
