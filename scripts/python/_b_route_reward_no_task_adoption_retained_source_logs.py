"""Retained source logs."""

from __future__ import annotations

from typing import Any


def _read_retained_source_and_accounting_evidence(_owner, diagnostics, root):
    acc_doc, acc_dg, _ = _owner._safe_read_json(
        root, _owner.RETAINED_3A_ACCOUNT_REPORT, diagnostics, allow_logs=True, optional=True
    )
    aud_doc, aud_dg, _ = _owner._safe_read_json(
        root, _owner.RETAINED_3A_AUDIT_REPORT, diagnostics, allow_logs=True, optional=True
    )
    ver_doc, ver_dg, _ = _owner._safe_read_json(
        root, _owner.RETAINED_3A_VERIFY_REPORT, diagnostics, allow_logs=True, optional=True
    )

    retained_logs_present = any(d is not None for d in (acc_doc, aud_doc, ver_doc))
    log_retention_mode = "retained_local_logs" if retained_logs_present else "clean_clone_formal_only"

    retained_3a_summary: dict[str, _owner.Any] = {
        "log_retention_mode": log_retention_mode,
        "account_report_present": acc_doc is not None,
        "audit_report_present": aud_doc is not None,
        "verify_report_present": ver_doc is not None,
    }
    return acc_doc, acc_dg, aud_doc, aud_dg, ver_doc, ver_dg, retained_logs_present, log_retention_mode, retained_3a_summary


def _verify_retained_accounting_record(_owner, diagnostics, acc_doc, acc_dg, retained_3a_summary):
    if not isinstance(acc_doc, dict) or not (
        acc_doc.get("accounting_complete") is True
        and acc_doc.get("satisfied") is False
        and acc_doc.get("formal_adoption") is False
        and acc_doc.get("unresolved") == []
        and acc_doc.get("source_block_count") == 14
        and acc_doc.get("proposal_count") == 9
        and acc_doc.get("exit_code") == 0
    ):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            _owner.RETAINED_3A_ACCOUNT_REPORT,
            "valid completed 3A account report (14 blocks, 9 proposals, unresolved=[], satisfied=false)",
            acc_doc if isinstance(acc_doc, dict) else "missing_or_invalid",
            _owner.RETAINED_3A_ACCOUNT_REPORT,
        ))
    else:
        retained_3a_summary["account_report"] = {
            "path": _owner.RETAINED_3A_ACCOUNT_REPORT,
            "raw_digest": acc_dg,
            "source_block_count": acc_doc["source_block_count"],
            "proposal_count": acc_doc["proposal_count"],
            "unresolved_count": len(acc_doc["unresolved"]),
            "satisfied": acc_doc["satisfied"],
        }


def _verify_retained_source_audit_and_verdict(
    _owner, diagnostics, aud_doc, aud_dg, ver_doc, ver_dg, retained_3a_summary,
):
    if not isinstance(aud_doc, dict) or not (
        aud_doc.get("execution_complete") is True
        and aud_doc.get("independent_audit") is True
        and aud_doc.get("planning_eligible") is True
        and aud_doc.get("formal_adoption") is False
        and aud_doc.get("semantic_blockers") == []
        and aud_doc.get("evidence_class") == "real_model"
        and aud_doc.get("actual_model_identity") == "google/gemini-4-carbon-high"
        and aud_doc.get("synthetic_dispatch_count") == 0
        and aud_doc.get("source_block_count") == 14
        and aud_doc.get("billed_cost") == "unknown"
        and aud_doc.get("budget_is_billing") is False
    ):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            _owner.RETAINED_3A_AUDIT_REPORT,
            "valid real_model 3A independent audit report (google/gemini-4-carbon-high, planning_eligible=true)",
            aud_doc if isinstance(aud_doc, dict) else "missing_or_invalid",
            _owner.RETAINED_3A_AUDIT_REPORT,
        ))
    else:
        retained_3a_summary["audit_report"] = {
            "path": _owner.RETAINED_3A_AUDIT_REPORT,
            "raw_digest": aud_dg,
            "evidence_class": aud_doc["evidence_class"],
            "actual_model_identity": aud_doc["actual_model_identity"],
            "synthetic_dispatch_count": aud_doc["synthetic_dispatch_count"],
            "model_dispatch_count": aud_doc.get("model_dispatch_count"),
            "active_elapsed_seconds": aud_doc.get("active_elapsed_seconds"),
        }

    if not isinstance(ver_doc, dict) or not (
        ver_doc.get("execution_complete") is True
        and ver_doc.get("independent_audit") is True
        and ver_doc.get("planning_eligible") is True
        and ver_doc.get("termination_reason") == "verified"
        and ver_doc.get("evidence_class") == "real_model"
        and ver_doc.get("actual_model_identity") == "google/gemini-4-carbon-high"
        and ver_doc.get("synthetic_dispatch_count") == 0
    ):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            _owner.RETAINED_3A_VERIFY_REPORT,
            "valid 3A verify-01 report (termination_reason='verified', real_model)",
            ver_doc if isinstance(ver_doc, dict) else "missing_or_invalid",
            _owner.RETAINED_3A_VERIFY_REPORT,
        ))
    else:
        retained_3a_summary["verify_report"] = {
            "path": _owner.RETAINED_3A_VERIFY_REPORT,
            "raw_digest": ver_dg,
            "termination_reason": ver_doc["termination_reason"],
            "reuse_reason": ver_doc.get("reuse_reason"),
        }
