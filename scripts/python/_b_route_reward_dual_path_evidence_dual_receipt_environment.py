"""Dual receipt environment."""

from __future__ import annotations

def _verify_receipt_runtime_and_tests(_owner, diagnostics, rec_rel, rec_doc):
    rec_dir_rel = rec_rel.rsplit("/", 1)[0] if "/" in rec_rel else ""
    r_env = rec_doc.get("environment") if isinstance(rec_doc.get("environment"), dict) else {}
    r_pf = r_env.get("protocol_fixture_only")
    r_rt = rec_doc.get("runtime_verified")
    r_auth = r_env.get("evidence_authenticity")
    r_status = rec_doc.get("status")
    r_auto = rec_doc.get("automated_scope_passed")
    r_si = rec_doc.get("state_isolation") if isinstance(rec_doc.get("state_isolation"), dict) else {}
    if r_pf is True and r_rt is True:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            rec_rel,
            "protocol_fixture_only=true must NEVER claim runtime_verified=true",
            {"protocol_fixture_only": r_pf, "runtime_verified": r_rt},
            rec_rel,
        ))
    if (
        r_status != "passed"
        or r_auto is not True
        or r_pf is not False
        or r_rt is not True
        or r_auth != "real_runtime"
        or r_si.get("pollution_detected") is not False
        or r_si.get("per_test_dirs_isolated") is not True
        or r_env.get("godot_genuine") is not True
        or r_env.get("dotnet_genuine") is not True
        or "windows" not in str(r_env.get("os_platform") or "").lower()
        or not str(r_env.get("godot_version") or "").startswith("4.5.1")
    ):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            rec_rel,
            "passed real Windows + Godot 4.5.1 + .NET receipt with automated_scope_passed=true, runtime_verified=true, pollution_detected=false",
            {
                "status": r_status,
                "automated_scope_passed": r_auto,
                "protocol_fixture_only": r_pf,
                "runtime_verified": r_rt,
                "evidence_authenticity": r_auth,
                "state_isolation": r_si,
                "godot_version": r_env.get("godot_version"),
            },
            rec_rel,
        ))

    exec_tests = rec_doc.get("executed_tests")
    if not isinstance(exec_tests, list) or not exec_tests:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            f"{rec_rel}:executed_tests",
            "nonempty executed_tests list in coverage-receipt.json",
            exec_tests,
            rec_rel,
        ))
        exec_tests = []
    return rec_dir_rel, r_pf, r_rt, exec_tests
