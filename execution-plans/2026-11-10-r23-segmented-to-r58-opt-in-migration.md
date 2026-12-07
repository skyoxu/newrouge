# R23 segmented to R58 opt-in migration

- Title: r23-segmented-to-r58-opt-in-migration
- Status: paused
- Branch: build/b-route-segmented-fiscal-foundation-2026-11-10
- Git Head: e568f1ff
- Goal: migrate R23 opt-in segmented planning modules, tests, docs, and R59 financial-prefix foundation into R58/R59 without weakening shared validation
- Scope: 21 mapped opt-in segmented files, ADR-0042/ADR-0054, R59 financial DATA prefix validator, CI test selectors
- Current step: paused after R59 pure financial-prefix validation pending real fiscal/native admission and segmented-proof consumer work
- Last completed step: validated R58 10-method seam suite, CI selector checks, and R59 8-method pure financial-prefix suite
- Stop-loss: preserve 83 paid-or-unknown / 181 guard / 290 cap / released 0 and 70k/96k limits; no model/native/funding execution without explicit admission
- Next action: resume only from real Root receipts and exact source pins when real fiscal/native admission is authorized
- Recovery command: n/a (historical migration checkpoint; resume requires explicit Root receipts rather than a single CLI rerun)
- Open questions: actual graph/lease/CAS/grant/born/proof/callback integration and paid segmented qualification remain pending
- Exit criteria: genuine segmented producer/consumer qualification and real fiscal/native admission verified without weakening shared validation
- Related ADRs: ADR-0042, ADR-0054
- Related decision logs: n/a (migration decisions recorded in ADR-0042 and ADR-0054 rather than a separate decision log)
- Related task id(s): n/a (B-route segmented planning migration spanning R23/R58/R59; not tied to one Taskmaster task)
- Related run id: n/a (multiple Root validation units recorded below; no single Chapter 6 pipeline run id)
- Related latest.json: n/a (offline Root validation units write result.json artifacts rather than a task-scoped latest.json)
- Related pipeline artifacts: `logs/ci/2026-11-10/story23-r58-current-seams10-Root-close-01/result.json`, `logs/ci/2026-11-10/story23-r59-financial-prefix8-Root-01/result.json`

Status: planned, not installed or validated by this author; not formally enabled.
Intended repository path: `execution-plans/2026-11-10-r23-segmented-to-r58-opt-in-migration.md`.
Root created isolated R58, branch `build/b-route-shared-segmented-2026-11-10`, from committed R57 `49c4abfb79c5b249de3e7c44387893a3c0bcef91`; this author did not inspect Git or R58.

Reuse Accepted ADR-0042 and the four R23 segmented owner documents. AGENTS.md:23 requires an ExecutionPlan for cross-session coordination/migration; :118 requires ADR coverage for threshold/contract/security changes. This migration changes none of ADR-0042's thresholds. Existing Task `story36-segmented-integration-readonly-01/report.json` T0–T4 supplies the sequence. No dedicated segmented plan was found in R23/execution-plans; the historical shared-segmented-final-request-design proposal/freeze notes are references, not a substitute current execution record.

1. Root verifies mapped source raws/target absences and adds the eight modules plus eight tests. Keep every current shared foundation. Add the four original owner docs and ADR-0042 with the scoped R58-unvalidated appendix, this short plan and one ADR index row. Preserve workflow EOL dirty and other unrelated files. No R56/R57/target/ledger mutation. This isolated offline implementation does not depend on the active 2.7 public chain's terminal.
2. Freeze the actual combined source and run the ten affected-seam methods in targeted-tests.json once, first wire sample first in the same failfast suite. Preserve all old results/epochs. Fix concrete fixture/producer incompatibilities without weakening shared validation. CI uses its existing selector/workflow; no new control stack.
3. Genuine segmented work remains separately admitted by existing Root fiscal/native/source owners. Preserve current 83 paid-or-unknown / 181 guard / 290 cap / released 0 and all unknown/pending liabilities. Before each real action close the original current source/plan/born/claim/locks/budget, full 70k input plus 26k output within 96k and any stricter actual configured limit, official one-call/high/no-tools runtime and exact protocol. No hardcoded usage, new pool, refund, automatic retry or authority dictionary.
4. New segmented candidate-proof adoption is separate versioned consumer work after genuine producer evidence. Do not disguise it as old native/v2/v3/history proof. Current 2.8 history still depends independently on genuine 2.7 publication/read and its own actual Root authority/proof binding. Missing real prerequisites block those actions, not honest offline source delivery. This plan grants no formal Story completion, readiness/default B or provider identity claim.

Resume only from real Root receipts and exact source pins. No new model/native/funding execution is authorized by this document. Actual source counts and validation outcomes are supplied by Root, never inferred here.

## Root execution checkpoint

Root installed the 21 mapped opt-in files and this plan in isolated R58. Combined-source tests, CI registration, real model/fiscal admission and formal enablement remain pending. All current shared owners and the active R56/R57 work are preserved.

## Root current-combination validation

The original ten directed offline methods passed on source checkpoint 6cfdc5b8 (913 managed files, 27 directories and 80 dependency pins). The original worker returned held OS exit 0, source/dependency and codec-FD closure completed, and stderr was empty. Root join: logs/ci/2026-11-10/story23-r58-current-seams10-Root-close-01/result.json (SHA-256 55e51912df7f7a33458a947fb73a3bd158aa90bf966c98ced0d712a8d806f79d). The protocol case used explicit synthetic upstream/OS facts; no actual model, native or financial call occurred. This is not real segmented qualification or a relabelled current 31-test run.

The three CI/index hunks now register the eight opt-in test modules and their two previously uncovered paths. Two existing lightweight selector/path checks remain pending. Real fiscal/native admission, segmented-proof consumers and formal/default enablement remain independent prerequisites.

## Root selector/path maintenance

The two existing read-only selector/path methods passed against the 69-entry registration and its exact YAML path rules. Unit: logs/ci/2026-11-10/story23-r58-ci2-Root-02/result.json (SHA-256 e2f26dbb8627cf794c02fce2a415a3b8feb4579161c09739a8ffce9c73c812c5). No registered suite was executed. The first two-method attempt passed its assertions but its control failed on the final owned-result hash read; that original failure remains archived. Only the exact owned-output read rule was corrected and these two cheap methods repeated; the ten business/protocol methods were not repeated. This read-only maintenance result grants no genuine segmented qualification, financial authority, Story acceptance or default activation.


## R59 financial DATA foundation

Root created isolated R59 on `build/b-route-segmented-fiscal-foundation-2026-11-10`
from R58 checkpoint `56ae5cd2e7d73f3f4819ed9313d61762afc0cdd5`.
The pure versioned financial-prefix validator and neutral tests are installed,
with one maintained CI selector and ADR-0054. The eight current-checkout pure
prefix tests passed, with unchanged source bytes and no denied audit action:
`logs/ci/2026-11-10/story23-r59-financial-prefix8-Root-01/result.json`
(SHA-256 `0ef194c647a8ba51741998f149197cb2d28d2d07d27781fd13541a2e13d8e5af`).
The two existing selector/path checks also passed against all 70 registrations;
registered business suites were not executed:
`logs/ci/2026-11-10/story23-r59-ci2-Root-01/result.json`
(SHA-256 `01ff17d56c3855763e892f5c3d6804a8fe4906cf2e67ca3108132d1bbbd2539d`).
Both helper processes returned OS exit 0. Old R58 ten-method and two-method results retain their own
source epochs. No R56/R57 source, active apply, live target, ledger, model or
financial namespace is changed. Actual graph/lease/CAS/grant/born/proof/callback
integration and paid segmented qualification remain pending; existing unsupported
financial entrypoints are not enabled by this library.
