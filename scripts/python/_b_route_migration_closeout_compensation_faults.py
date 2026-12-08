"""Compensation faults."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _verify_replay_noop_and_malformed_evidence(_owner, iso):
    audit_dgs = _owner._seed_prior_audit_and_budget_evidence(iso)
    op_noop = "OP-comp-noop-511"
    req_noop = _owner._build_comp_request(iso, op_noop)
    lc_noop = _owner.default_switch._execute_commit_lifecycle(iso, op_noop, req_noop)
    pol_after_noop = (iso / _owner.POLICY_PATH).read_bytes()
    cat_after_noop = (iso / _owner.CATALOG_PATH).read_bytes()
    replay_pub = _owner.commit.execute(iso, operation_id=op_noop, stage="publish")
    replay_noop_ok = (
        lc_noop["publish"]["published"] is True
        and replay_pub.get("published") is True
        and replay_pub.get("noop") is True
        and replay_pub.get("runtime_verified") is False
        and (iso / _owner.POLICY_PATH).read_bytes() == pol_after_noop
        and (iso / _owner.CATALOG_PATH).read_bytes() == cat_after_noop
        and _owner._verify_prior_audit_and_budget_evidence(iso, audit_dgs)
    )

    # (4) Corrupt operation envelope AND corrupt commit receipt bytes halt fail-closed preserving audit/budget.
    env_path = iso / _owner.journal._operation_ref(op_noop)
    env_path.write_bytes(b"{corrupt-compensation-envelope")
    corrupt_env_code: str | None = None
    try:
        _owner.journal.read_operation(iso, operation_id=op_noop)
    except _owner.codec.CodecError as err:
        corrupt_env_code = err.diagnostic.reason_code.value
    rcpt_path = iso / f"docs/planning/b-route/commits/{op_noop}.json"
    rcpt_path.write_bytes(b"{corrupt-commit-receipt")
    corrupt_rcpt_code: str | None = None
    try:
        _owner.records.published_bundle(iso, task_join=_owner.commit._task_join(iso))
    except _owner.codec.CodecError as err:
        corrupt_rcpt_code = err.diagnostic.reason_code.value
    corrupt_evidence_halted_ok = (
        corrupt_env_code is not None
        and corrupt_rcpt_code is not None
        and _owner._verify_prior_audit_and_budget_evidence(iso, audit_dgs)
    )
    return replay_noop_ok, corrupt_env_code, corrupt_rcpt_code, corrupt_evidence_halted_ok


def _verify_windows_contention_and_recovery(_owner, scripts_py, tpl, iso):
    _owner._restore_mutable_dirs(tpl, iso)
    audit_dgs = _owner._seed_prior_audit_and_budget_evidence(iso)
    pol_before_lock = (iso / _owner.POLICY_PATH).read_bytes()
    cat_before_lock = (iso / _owner.CATALOG_PATH).read_bytes()
    lock_code: str | None = None
    with _owner.tempfile.TemporaryDirectory(prefix="nr-s511-lock-") as lock_td:
        ready_file = _owner.Path(lock_td) / "ready.txt"
        release_file = _owner.Path(lock_td) / "release.txt"
        child_code = (
            "import pathlib, sys, time\n"
            f"sys.path.insert(0, {scripts_py!r})\n"
            "import _b_route_operation_scope as op_scope\n"
            f"iso = pathlib.Path({str(iso)!r})\n"
            f"ready = pathlib.Path({str(ready_file)!r})\n"
            f"release = pathlib.Path({str(release_file)!r})\n"
            "with op_scope.business_guard(iso, ('policy:default',), review_only=True):\n"
            "    ready.write_text('LOCKED', encoding='utf-8')\n"
            "    deadline = time.monotonic() + 30.0\n"
            "    while not release.exists() and time.monotonic() < deadline:\n"
            "        time.sleep(0.05)\n"
        )
        proc = _owner.subprocess.Popen(
            [_owner.sys.executable, "-B", "-c", child_code],
            cwd=str(iso),
            stdout=_owner.subprocess.PIPE,
            stderr=_owner.subprocess.PIPE,
            text=True,
        )
        try:
            deadline = _owner.time.monotonic() + 15.0
            while not ready_file.exists() and _owner.time.monotonic() < deadline:
                if proc.poll() is not None:
                    break
                _owner.time.sleep(0.05)
            if ready_file.exists():
                op_lock = "OP-comp-lock-511"
                req_lock = _owner._build_comp_request(iso, op_lock)
                try:
                    _owner.default_switch.prepare(iso, operation_id=op_lock, request=req_lock)
                except _owner.codec.CodecError as err:
                    lock_code = err.diagnostic.reason_code.value
        finally:
            release_file.write_text("GO", encoding="utf-8")
            try:
                proc.communicate(timeout=10)
            except _owner.subprocess.TimeoutExpired:
                proc.kill()
                proc.communicate(timeout=5)
    lock_contention_ok = (
        lock_code == _owner.codec.ReasonCode.CONFLICT.value
        and (iso / _owner.POLICY_PATH).read_bytes() == pol_before_lock
        and (iso / _owner.CATALOG_PATH).read_bytes() == cat_before_lock
        and _owner._verify_prior_audit_and_budget_evidence(iso, audit_dgs)
    )
    return lock_code, lock_contention_ok


def _verify_interrupted_compensation_preserves_post_edit(_owner, tpl, iso):
    _owner._restore_mutable_dirs(tpl, iso)
    audit_dgs = _owner._seed_prior_audit_and_budget_evidence(iso)
    op_int = "OP-comp-interrupt-511"
    req_int = _owner._build_comp_request(iso, op_int)
    _owner.default_switch.prepare(iso, operation_id=op_int, request=req_int)
    _owner.default_switch.reserve(iso, operation_id=op_int)
    mid_app = _owner.commit.execute(iso, operation_id=op_int, stage="apply")
    with _owner.tempfile.TemporaryDirectory(prefix="nr-s511-mid-") as mid_td:
        mid_snap = _owner.Path(mid_td)
        _owner.shutil.copytree(iso / "docs/planning/b-route", mid_snap / "b-route")
        _owner.shutil.copytree(iso / "logs", mid_snap / "logs")
        rec_ver = _owner.commit.execute(iso, operation_id=op_int, stage="verify")
        rec_pub = _owner.commit.execute(iso, operation_id=op_int, stage="publish")
        interrupted_recovery_ok = (
            mid_app.get("published") is False
            and rec_ver.get("published") is False
            and rec_pub.get("published") is True
            and rec_pub.get("runtime_verified") is False
            and _owner._verify_prior_audit_and_budget_evidence(iso, audit_dgs)
        )
        _owner.shutil.rmtree(iso / "docs/planning/b-route")
        _owner.shutil.rmtree(iso / "logs")
        _owner.shutil.copytree(mid_snap / "b-route", iso / "docs/planning/b-route")
        _owner.shutil.copytree(mid_snap / "logs", iso / "logs")

    pol_p = iso / _owner.POLICY_PATH
    tampered_pol = _owner.codec.strict_json_loads(pol_p.read_bytes())
    tampered_pol["policy_revision"] = 99
    tampered_pol_bytes = _owner.projection.serialized(tampered_pol)
    pol_p.write_bytes(tampered_pol_bytes)
    interrupt_postedit_code: str | None = None
    try:
        _owner.commit.execute(iso, operation_id=op_int, stage="publish")
    except _owner.codec.CodecError as err:
        interrupt_postedit_code = err.diagnostic.reason_code.value
    interrupted_postedit_halt_ok = (
        interrupt_postedit_code in (_owner.codec.ReasonCode.INPUT_STALE.value, _owner.codec.ReasonCode.CONFLICT.value)
        and pol_p.read_bytes() == tampered_pol_bytes
        and _owner._verify_prior_audit_and_budget_evidence(iso, audit_dgs)
    )
    return interrupted_recovery_ok, interrupt_postedit_code, interrupted_postedit_halt_ok


def _verify_same_id_conflict(_owner, tpl, iso):
    _owner._restore_mutable_dirs(tpl, iso)
    audit_dgs = _owner._seed_prior_audit_and_budget_evidence(iso)
    op_same = "OP-comp-same-id-diff-511"
    req_a = _owner._build_comp_request(iso, op_same)
    _owner.default_switch.prepare(iso, operation_id=op_same, request=req_a)
    orig_env_bytes = (iso / _owner.journal._operation_ref(op_same)).read_bytes()
    req_b = _owner.deepcopy(req_a)
    req_b["candidate_policy"]["policy_revision"] = int(req_b["candidate_policy"]["policy_revision"]) + 7
    req_b["candidate_policy_digest"] = _owner.codec.canonical_digest(req_b["candidate_policy"])
    same_id_diff_code: str | None = None
    try:
        _owner.default_switch.prepare(iso, operation_id=op_same, request=req_b)
    except _owner.codec.CodecError as err:
        same_id_diff_code = err.diagnostic.reason_code.value
    same_id_diff_content_ok = (
        same_id_diff_code == _owner.codec.ReasonCode.CONFLICT.value
        and (iso / _owner.journal._operation_ref(op_same)).read_bytes() == orig_env_bytes
        and _owner._verify_prior_audit_and_budget_evidence(iso, audit_dgs)
    )
    return same_id_diff_code, same_id_diff_content_ok


def _summarize_compensation_fault_guards(
    _owner, replay_noop_ok, corrupt_env_code, corrupt_rcpt_code, corrupt_evidence_halted_ok, lock_code,
    lock_contention_ok, interrupted_recovery_ok, interrupt_postedit_code, interrupted_postedit_halt_ok,
    same_id_diff_code, same_id_diff_content_ok,
):
    checks = {
        "identical_compensation_replay_noop": replay_noop_ok,
        "msvcrt_lock_contention_fail_closed": lock_contention_ok,
        "interrupted_compensation_recovery_preserves_audit_and_budgets": interrupted_recovery_ok,
        "interrupted_compensation_post_edit_halts_without_overwrite": interrupted_postedit_halt_ok,
        "corrupt_envelope_and_receipt_halt_fail_closed": corrupt_evidence_halted_ok,
        "same_operation_id_different_content_conflict": same_id_diff_content_ok,
        "zero_budget_epoch_reopen_reset_or_fake_runtime_pass": (
            replay_noop_ok
            and lock_contention_ok
            and interrupted_recovery_ok
            and interrupted_postedit_halt_ok
            and corrupt_evidence_halted_ok
            and same_id_diff_content_ok
        ),
    }
    return {
        "ok": all(checks.values()),
        "checks": checks,
        "details": {
            "lock_contention_code": lock_code,
            "interrupted_postedit_code": interrupt_postedit_code,
            "corrupt_envelope_code": corrupt_env_code,
            "corrupt_receipt_code": corrupt_rcpt_code,
            "same_id_different_content_code": same_id_diff_code,
            "runtime_verified": False,
            "fake_model_admission": False,
        },
    }


def verify_compensation_fault_and_conflict_guards(_owner, root: Path | str, *, _template_root: Path | None, _work_root: Path | None) -> dict[str, Any]:
    """AC-2: Verify noop replay, msvcrt lock contention, mid-commit interruption, corrupt bytes, and same-ID conflict."""
    root_path = _owner.observability._validate_root(root)
    scripts_py = str(_owner.Path(_owner.__file__).resolve().parent)
    own_td = None
    try:
        if _template_root is not None and _work_root is not None:
            tpl, iso = _template_root, _work_root
            _owner._restore_mutable_dirs(tpl, iso)
        else:
            own_td = _owner.tempfile.TemporaryDirectory(prefix="nr-s511-ac2-")
            tpl = _owner.Path(own_td.name) / "tpl"
            iso = _owner.Path(own_td.name) / "work"
            tpl.mkdir()
            iso.mkdir()
            _owner._materialize_isolated_closeout_workspace(root_path, tpl)
            _owner._restore_mutable_dirs(tpl, iso)

        # (1) Identical completed compensation replays as noop=True (+ corrupt bytes guard right after).
        replay_noop_ok, corrupt_env_code, corrupt_rcpt_code, corrupt_evidence_halted_ok = _verify_replay_noop_and_malformed_evidence(
            _owner, iso,
        )

        # (2) Real Windows msvcrt lock contention blocks compensation fail-closed with zero writes.
        lock_code, lock_contention_ok = _verify_windows_contention_and_recovery(
            _owner, scripts_py, tpl, iso,
        )

        # (3) Mid-commit interruption: clean recovery AND unknown post-edit halt both preserve audit/budget/epoch.
        interrupted_recovery_ok, interrupt_postedit_code, interrupted_postedit_halt_ok = _verify_interrupted_compensation_preserves_post_edit(
            _owner, tpl, iso,
        )

        # (5) Same operation_id with different request content halts with CONFLICT preserving original envelope & audit.
        same_id_diff_code, same_id_diff_content_ok = _verify_same_id_conflict(_owner, tpl, iso)

        return _summarize_compensation_fault_guards(
            _owner, replay_noop_ok, corrupt_env_code, corrupt_rcpt_code, corrupt_evidence_halted_ok,
            lock_code, lock_contention_ok, interrupted_recovery_ok, interrupt_postedit_code,
            interrupted_postedit_halt_ok, same_id_diff_code, same_id_diff_content_ok,
        )
    finally:
        if own_td is not None:
            own_td.cleanup()
