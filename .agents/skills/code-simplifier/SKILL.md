---
name: code-simplifier
description: >-
  Run Anthropic's official code-simplifier pass on recently modified code or a
  git diff to remove unnecessary complexity, redundant abstractions, deep
  nesting, and duplicated logic while strictly preserving behavior. Use when
  the user asks to simplify code, clean up a diff, reduce bloat, or run
  code-simplifier standalone (without BMAD).
---

# Code Simplifier (Official Anthropic Specification)

Run a disciplined, behavior-preserving simplification pass grounded in
Anthropic's official `code-simplifier` specification:
[anthropic-official-code-simplifier.md](./references/anthropic-official-code-simplifier.md).

## Operating Rules

1. **Read the Upstream Spec First**: Load
   `./references/anthropic-official-code-simplifier.md` so all five official
   pillars (`Preserve Functionality`, `Apply Project Standards`, `Enhance
   Clarity`, `Maintain Balance`, `Focus Scope`) are followed faithfully.
2. **Adapt Project Standards to the Active Repository**:
   - Read the active repository's `AGENTS.md`, `CLAUDE.md`, or `GEMINI.md` (if
     present) and enforce the repository's real language and style rules
     (Python, C#, GDScript, TypeScript, Go, Rust, etc.).
   - Treat the JS/TS/React examples under upstream item 2 as JS/TS-only
     examples; do not force JS conventions onto non-JS codebases.
3. **Never Compromise Safety or Contracts**:
   - Never delete or weaken trust-boundary validation, security/path checks,
     type/schema enforcement, error handling, anti-bypass invariants,
     zero-touch/locked files, or test assertions.
   - Never sacrifice clarity for clever one-liners or nested ternaries.
4. **Respect Session Role Constraints**:
   - If the active session is a parent orchestrator restricted from direct code
     edits or test execution, delegate edits and verification to a leaf
     subagent rather than editing directly.

## Mode Selection

- **Review-Only Mode** (default when the user asks to "review", "audit", or
  "check for bloat"): Inspect the diff and surrounding call sites; report
  concrete, actionable simplification findings with `file:line`, what to
  simplify/reuse, and why behavior is unchanged. Do not modify files.
- **Apply Mode** (when the user explicitly asks to "simplify", "refactor", or
  "apply simplifications"): Apply refinements strictly within the target scope
  and verify existing tests still pass.

## Procedure

1. **Pin Scope**: Inspect the target `git diff` (staged + unstaged, or branch
   diff / user-named files). Do not perform drive-by refactors on untouched
   files.
2. **Read Surrounding Context**: Before proposing or applying any
   simplification, read enough surrounding code and call sites to verify
   behavior, error paths, and existing helpers that can be reused.
3. **Evaluate Against the 5 Official Pillars**:
   - Flatten deep nesting with guard clauses / early returns where clearer.
   - Consolidate duplicated logic introduced in the diff or reuse existing
     repository helpers.
   - Remove speculative abstractions, pass-through wrappers, dead code, and
     comments that only restate obvious code.
   - Keep explicit, readable names and control flow (no nested ternaries, no
     code-golf one-liners).
4. **Apply (Apply Mode Only) and Verify**:
   - Make minimal, clean edits strictly inside scope.
   - Run targeted tests/checks covering the touched files. If any check fails,
     revert the offending simplification rather than weakening a test.
5. **Report Concisely**: Summarize each applied or proposed simplification
   (`file:line`, reason, behavior-preservation basis), any skipped items kept
   for safety/contracts, net line change, and verification result.
