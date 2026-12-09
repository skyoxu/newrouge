"""Governance audit."""

from __future__ import annotations

from _b_route_consumer_alignment_governance_scans import _append_governance_text_diagnostics
from _b_route_consumer_alignment_governance_scans import _audit_governance_cli_lines
from _b_route_consumer_alignment_governance_scans import _audit_governance_file_links
from _b_route_consumer_alignment_governance_scans import _audit_skill_declarations
from _b_route_consumer_alignment_governance_scans import _collect_governance_paths
from pathlib import Path
from typing import Any


def _verify_governance_boundaries(_owner, diagnostics, doc_texts):
    combined_gov_text = "\n".join(
        doc_texts.get(p, "")
        for p in ("AGENTS.md", _owner.MIGRATION_DOC_PATH, *_owner.GOVERNED_SKILLS)
    )
    boundaries = {
        "3A_3B_3C_vs_4_to_7_boundary": (
            "b-route-sources" in combined_gov_text
            and "b-route-adoption" in combined_gov_text
            and "b-route-task-compile" in combined_gov_text
            and "b-route-chapter4-binding" in combined_gov_text
            and "b-route-chapter6-gate" in combined_gov_text
            and "b-route-chapter7-slice" in combined_gov_text
        ),
        "model_resume_vs_journal_recovery_boundary": (
            "journal" in combined_gov_text.lower()
            and ("public-sync-journal" in combined_gov_text or "apply-journal.json" in combined_gov_text)
            and "resume" in combined_gov_text.lower()
        ),
        "task_vs_flow_vs_cumulative_milestone_completion_boundary": (
            "b-route-completion-verdict" in combined_gov_text
            and "full-MVG" in combined_gov_text
            and "b-route-verification-scope" in combined_gov_text
        ),
        "workspace_preview_attempt_vs_main_publication_boundary": (
            "workspace_preview" in combined_gov_text
            and "current.json" in combined_gov_text
            and "last-known-good.json" in combined_gov_text
            and "refs/heads/main" in combined_gov_text
        ),
    }
    for b_name, b_ok in boundaries.items():
        if not b_ok:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
                _owner.codec.Stage.CONTENT,
                b_name,
                "explicit governance boundary distinction preserved in docs and skills",
                False,
                _owner.MIGRATION_DOC_PATH,
            ))
    return boundaries


def _audit_actual_adr_status(_owner, diagnostics, root):
    adr_statuses: dict[str, str] = {}
    adr_anomalies: list[dict[str, str]] = []
    adr_dir, adr_dir_err = _owner._safe_dir_ready(root, "docs/adr")
    if adr_dir_err is not None:
        diagnostics.append(adr_dir_err)
    elif adr_dir is not None:
        for adr_file in sorted(adr_dir.glob("ADR-*.md")):
            rel = f"docs/adr/{adr_file.name}"
            try:
                raw = _owner._safe_read_bytes(root, rel, allow_logs=False)
                st = _owner._extract_adr_body_status(raw.decode("utf-8-sig"))
                adr_statuses[rel] = st
                if st in {"conflict", "unrecognized", "missing"}:
                    adr_anomalies.append({"file": rel, "status": st})
                    diagnostics.append(_owner._diag(
                        _owner.codec.ReasonCode.CONFLICT if st == "conflict" else _owner.codec.ReasonCode.SEMANTIC_ERROR,
                        _owner.codec.Stage.CONTENT,
                        rel,
                        "single recognized ADR status (Accepted/Proposed/Superseded/Deprecated/Rejected/Draft)",
                        st,
                        rel,
                    ))
            except (OSError, ValueError, UnicodeDecodeError) as exc:
                adr_statuses[rel] = "unreadable"
                adr_anomalies.append({"file": rel, "status": "unreadable"})
                diagnostics.append(_owner._diag(
                    _owner._classify_read_exc(exc),
                    _owner.codec.Stage.PATH,
                    rel,
                    "readable UTF-8 ADR file without reparse",
                    str(exc)[:200],
                    rel,
                ))

    dual_0038_present_list: list[str] = []
    for rel_38 in _owner.DUAL_ADR_0038_FILES:
        ok_38, code_38, msg_38 = _owner._safe_existing_file(root, rel_38, allow_logs=False)
        if ok_38:
            dual_0038_present_list.append(rel_38)
        else:
            diagnostics.append(_owner._diag(
                code_38 or _owner.codec.ReasonCode.FILE_NOT_FOUND,
                _owner.codec.Stage.PATH,
                rel_38,
                "existing non-reparse ADR-0038 file",
                msg_38,
                rel_38,
            ))
    dual_0038_present = len(dual_0038_present_list) == len(_owner.DUAL_ADR_0038_FILES)

    adr_0040_status = adr_statuses.get(_owner.task_resolver.ADR_0040, "missing")
    if adr_0040_status != "accepted":
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            _owner.task_resolver.ADR_0040,
            "accepted",
            adr_0040_status,
            _owner.task_resolver.ADR_0040,
        ))
    return adr_statuses, adr_anomalies, dual_0038_present, adr_0040_status


def _compare_governance_adr_index(_owner, diagnostics, root, adr_statuses):
    proposed_misclassified: list[dict[str, str]] = []
    index_rel = "docs/architecture/ADR_INDEX_GODOT.md"
    accepted_sections_combined = ""
    parsed_index_sections: list[tuple[str, str]] = []
    try:
        index_text = _owner._safe_read_bytes(root, index_rel, allow_logs=False).decode("utf-8-sig")
        parsed_index_sections = _owner._parse_adr_index_sections(index_text)
        accepted_bodies = [
            body
            for heading, body in parsed_index_sections
            if ("accepted" in heading.casefold() or "已采纳" in heading)
            and "proposed" not in heading.casefold()
            and "待采纳" not in heading
        ]
        accepted_sections_combined = "\n".join(accepted_bodies)
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        diagnostics.append(_owner._diag(
            _owner._classify_read_exc(exc),
            _owner.codec.Stage.PATH,
            index_rel,
            "readable ADR_INDEX_GODOT.md",
            str(exc)[:200],
            index_rel,
        ))

    discovered_proposed_ids = {
        _owner.Path(rel).name.split("-", 2)[0] + "-" + _owner.Path(rel).name.split("-", 2)[1]
        for rel, st in adr_statuses.items()
        if st in {"proposed", "draft"} and len(_owner.Path(rel).name.split("-")) >= 2
    }
    body_proposed_set = set(_owner.BODY_PROPOSED_ADRS) | discovered_proposed_ids
    all_tracked_proposed = sorted(set(_owner.PROPOSED_ADRS) | body_proposed_set)

    for adr_id in all_tracked_proposed:
        if adr_id in body_proposed_set:
            matching_files = [p for p in adr_statuses if _owner.Path(p).name.startswith(adr_id + "-")]
            for rel in matching_files:
                if adr_statuses[rel] == "accepted":
                    proposed_misclassified.append({"adr": adr_id, "file": rel, "where": "adr_body", "status": "accepted"})
        if _owner.re.search(rf"(?<![A-Za-z0-9_-]){_owner.re.escape(adr_id)}(?![A-Za-z0-9_-])", accepted_sections_combined):
            proposed_misclassified.append({"adr": adr_id, "file": index_rel, "where": "adr_index_accepted_section", "status": "accepted"})
    return proposed_misclassified, parsed_index_sections, all_tracked_proposed


def _compare_governance_adr_claims(_owner, diagnostics, doc_texts, proposed_misclassified, all_tracked_proposed):
    accepted_claim_re = _owner.re.compile(r"(?:accepted|已采纳)", _owner.re.IGNORECASE)
    for doc_rel, text in doc_texts.items():
        if doc_rel == _owner.MIGRATION_DOC_PATH:
            continue
        for line_no, line in enumerate(text.splitlines(), 1):
            if "proposed" in line.casefold() or "未采纳" in line or "绝不被当作" in line or "禁当" in line:
                continue
            if not accepted_claim_re.search(line):
                continue
            for adr_id in all_tracked_proposed:
                if _owner.re.search(rf"(?<![A-Za-z0-9_-]){_owner.re.escape(adr_id)}(?![A-Za-z0-9_-])", line):
                    proposed_misclassified.append({
                        "adr": adr_id,
                        "file": f"{doc_rel}:{line_no}",
                        "where": "governance_doc_accepted_claim",
                        "status": "accepted",
                    })

    for item in proposed_misclassified:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            item["adr"],
            "Proposed ADR must never be classified as Accepted",
            item,
            item["file"],
        ))


def _audit_governance_workflow_paths(_owner, diagnostics, root):
    missing_workflows: list[str] = []
    for wf in _owner.REQUIRED_WORKFLOW_PROTECTIONS:
        ok_wf, code_wf, msg_wf = _owner._safe_existing_file(root, wf, allow_logs=False)
        if not ok_wf:
            missing_workflows.append(wf)
            diagnostics.append(_owner._diag(
                code_wf or _owner.codec.ReasonCode.FILE_NOT_FOUND,
                _owner.codec.Stage.PATH,
                wf,
                "existing non-reparse GitHub Actions quality/branch protection workflow",
                msg_wf,
                wf,
            ))

    # 9. Real workflow.md immutability check (read-only CRLF-normalized HEAD comparison + injection scan).
    workflow_md_mutated, wf_diags = _owner._check_workflow_md_immutability(root)
    diagnostics.extend(wf_diags)
    return missing_workflows, workflow_md_mutated, wf_diags


def _build_governance_alignment_result(
    _owner, diagnostics, seen_docs, broken_links, invalid_cli_flags, bare_adr_0038_hits, fence_errors,
    per_skill_failures, boundaries, adr_anomalies, dual_0038_present, adr_0040_status,
    proposed_misclassified, parsed_index_sections, all_tracked_proposed, missing_workflows,
    workflow_md_mutated,
):
    return {
        "ok": len(diagnostics) == 0,
        "docs_checked_count": len(seen_docs),
        "skills_checked": list(_owner.GOVERNED_SKILLS),
        "broken_links": broken_links,
        "invalid_cli_flags": invalid_cli_flags,
        "bare_adr_0038_hits": bare_adr_0038_hits,
        "fence_errors": fence_errors,
        "per_skill_failures": per_skill_failures,
        "dual_adr_0038_present": dual_0038_present,
        "adr_0040_status": adr_0040_status,
        "adr_anomalies": adr_anomalies,
        "adr_index_sections_parsed": len(parsed_index_sections),
        "tracked_proposed_adrs": all_tracked_proposed,
        "proposed_adrs_misclassified_as_accepted": proposed_misclassified,
        "boundaries": boundaries,
        "workflow_protections_present": len(missing_workflows) == 0,
        "workflow_md_mutated": workflow_md_mutated,
        "diagnostics": diagnostics,
    }


def _audit_docs_skills_and_adrs(_owner, root: Path) -> dict[str, Any]:
    """AC-3: Verify AGENTS.md, entrypoints, owning docs, Skills, 4 boundaries, workflow.md, and ADR status."""
    diagnostics: list[dict[str, _owner.Any]] = []
    subparsers = _owner._collect_dev_cli_subparsers()

    seen_docs = _collect_governance_paths(_owner, diagnostics, root)

    broken_links: list[dict[str, str]] = []
    invalid_cli_flags: list[dict[str, _owner.Any]] = []
    bare_adr_0038_hits: list[dict[str, _owner.Any]] = []
    fence_errors: list[dict[str, _owner.Any]] = []
    per_skill_failures: list[dict[str, _owner.Any]] = []
    doc_texts: dict[str, str] = {}

    for doc_rel in seen_docs:
        try:
            raw = _owner._safe_read_bytes(root, doc_rel, allow_logs=False)
            text = raw.decode("utf-8-sig")
            doc_texts[doc_rel] = text
        except (OSError, ValueError, UnicodeDecodeError) as exc:
            diagnostics.append(_owner._diag(
                _owner._classify_read_exc(exc),
                _owner.codec.Stage.PATH,
                doc_rel,
                "readable UTF-8 governance doc or skill",
                str(exc)[:200],
                doc_rel,
            ))
            continue

        # 1. Verify markdown links resolve to real non-reparse repo files.
        _audit_governance_file_links(_owner, root, doc_rel, broken_links, text)

        # 2. Verify ALL documented dev_cli.py subcommands & flags against real argparse definitions.
        _audit_governance_cli_lines(_owner, subparsers, doc_rel, invalid_cli_flags, text)

        # 3. Check for CJK-safe bare ADR-0038 across ALL scanned docs/skills/examples.
        _audit_skill_declarations(_owner, doc_rel, bare_adr_0038_hits, fence_errors, per_skill_failures, text)

    _append_governance_text_diagnostics(
        _owner, diagnostics, broken_links, invalid_cli_flags, bare_adr_0038_hits, fence_errors,
        per_skill_failures,
    )

    # 6. Verify the 4 mandatory boundary distinctions across governed docs & skills.
    boundaries = _verify_governance_boundaries(_owner, diagnostics, doc_texts)

    # 7. Strict ADR status, full ADR_INDEX_GODOT.md section parsing, and dual ADR-0038 audit.
    adr_statuses, adr_anomalies, dual_0038_present, adr_0040_status = _audit_actual_adr_status(
        _owner, diagnostics, root,
    )

    proposed_misclassified, parsed_index_sections, all_tracked_proposed = _compare_governance_adr_index(
        _owner, diagnostics, root, adr_statuses,
    )

    # Also block any governed doc claiming a Proposed ADR is Accepted on the same line.
    _compare_governance_adr_claims(_owner, diagnostics, doc_texts, proposed_misclassified, all_tracked_proposed)

    # 8. Verify .github/workflows quality/branch protection workflows exist via safe_input + no_reparse.
    missing_workflows, workflow_md_mutated, wf_diags = _audit_governance_workflow_paths(
        _owner, diagnostics, root,
    )

    return _build_governance_alignment_result(
        _owner, diagnostics, seen_docs, broken_links, invalid_cli_flags, bare_adr_0038_hits,
        fence_errors, per_skill_failures, boundaries, adr_anomalies, dual_0038_present, adr_0040_status,
        proposed_misclassified, parsed_index_sections, all_tracked_proposed, missing_workflows,
        workflow_md_mutated,
    )
