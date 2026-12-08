"""Dual receipt test reports."""

from __future__ import annotations

def _reverify_dual_receipt_test_reports(
    _owner, diagnostics, root, raw_report_reverified_count, rec_rel, rec_dir_rel, test_entry, tid,
    rpaths,
):
    trx_xml_reverified_for_test = 0
    for rp in rpaths:
        rel_rp = _owner._normalize_report_path_to_rel(
            root, rp, diagnostics, f"{rec_rel}:{tid}:report_paths", receipt_dir_rel=rec_dir_rel
        )
        if not rel_rp:
            continue
        if rel_rp.endswith((".trx", ".xml")):
            rev = _owner._reverify_xml_or_trx_under_logs(root, rel_rp, diagnostics)
            if rev.get("ok"):
                raw_report_reverified_count += 1
                trx_xml_reverified_for_test += 1
        else:
            try:
                rp_target = _owner.reward_core._safe_path(root, rel_rp, allow_logs=True)
                if not _owner.os.path.lexists(rp_target) or not rp_target.is_file():
                    diagnostics.append(_owner._diag(
                        _owner.codec.ReasonCode.FILE_NOT_FOUND,
                        _owner.codec.Stage.PATH,
                        rel_rp,
                        "existing regular report file referenced by coverage-receipt.json",
                        "missing",
                        rel_rp,
                    ))
            except (OSError, ValueError) as exc:
                diagnostics.append(_owner._diag(
                    _owner.reward_core._classify_read_exc(exc),
                    _owner.codec.Stage.PATH,
                    rel_rp,
                    "safe non-reparse report path",
                    str(exc)[:200],
                    rel_rp,
                ))
    needs_trx_or_xml = (
        test_entry.get("kind") in {"dotnet", "gdunit"}
        or test_entry.get("evidence_level") in {"domain-xunit", "domain-integration", "engine-input", "scene-method", "godot-gdunit"}
    )
    if needs_trx_or_xml and trx_xml_reverified_for_test == 0:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            f"{rec_rel}:{tid}:report_paths",
            "at least one passing re-verified .trx/.xml report for dotnet/gdunit test",
            rpaths,
            rec_rel,
        ))
    return raw_report_reverified_count


def _verify_dual_runtime_challenges(
    _owner, diagnostics, receipt_runtime_checks, challenge_verified_in_receipt, rec_rel, rec_doc, r_pf,
    r_rt, engine_input_tests,
):
    challenges = rec_doc.get("challenges")
    if isinstance(challenges, list) and challenges:
        if all(isinstance(c, dict) and c.get("defect_detected") is True for c in challenges):
            challenge_verified_in_receipt = True
        else:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                f"{rec_rel}:challenges",
                "passing --challenge-input disconnected-binding negative proof with defect_detected=true",
                challenges,
                rec_rel,
            ))

    receipt_runtime_checks.append({
        "receipt_path": rec_rel,
        "manifest": rec_doc.get("manifest"),
        "engine_input_tests": engine_input_tests,
        "runtime_verified": r_rt,
        "protocol_fixture_only": r_pf,
    })
    return challenge_verified_in_receipt
