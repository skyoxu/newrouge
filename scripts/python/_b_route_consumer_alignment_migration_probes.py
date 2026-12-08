"""Migration probes."""

from __future__ import annotations

def _probe_new_b_state(_owner, diagnostics, probes, root, tmp_base):
    b_root = tmp_base / "new_b"
    b_root.mkdir()
    built = _owner._build_minimal_committed_b_repo(
        b_root, root, include_task_bindings=True, multi_plan_shared_task=True,
    )
    plan_path, plan_doc = built["plans"][0]
    rec_val = _owner.records.validate_record(plan_doc, path=plan_path)
    bundle_val = _owner._validate_probe_bundle(b_root)
    origin_b = _owner.task_resolver.resolve_task_origin(b_root, 101, operation="implement")
    applicable_plans = origin_b.get("applicable_plans") or origin_b.get("plan_refs") or []
    state_new_ok = (
        bool(rec_val.ok)
        and bool(bundle_val.ok)
        and origin_b.get("ok") is True
        and origin_b.get("route") == "B"
        and len(applicable_plans) == 2
        and origin_b.get("runtime_verified") is False
        and origin_b.get("default_b_enabled") is False
    )
    probes["new_b_format"] = {
        "ok": state_new_ok,
        "route": origin_b.get("route"),
        "shared_task_applicable_plan_count": len(applicable_plans),
        "runtime_verified": origin_b.get("runtime_verified"),
        "default_b_enabled": origin_b.get("default_b_enabled"),
    }
    if not state_new_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "probe:new_b_format",
            "valid v1 B-route bundle with shared Task route=B and 2 applicable plans",
            probes["new_b_format"],
            None,
        ))
    return b_root, built, plan_path, plan_doc


def _probe_legacy_a_state(_owner, diagnostics, probes, root, tmp_base, b_root):
    not_en_root = tmp_base / "legacy_not_enabled"
    not_en_root.mkdir()
    _owner._put_file(not_en_root, _owner.task_resolver.ADR_0040, _owner._safe_read_bytes(root, _owner.task_resolver.ADR_0040, allow_logs=False))
    _owner._put_file(not_en_root, _owner.task_resolver.TRIPLET["master"], _owner._encoded_json({
        "master": {"tasks": [{"id": 1, "title": "Legacy Task", "status": "pending", "dependencies": []}]},
    }))
    _owner._put_file(not_en_root, _owner.task_resolver.TRIPLET["back"], _owner._encoded_json([
        {"id": "NG-0001", "taskmaster_id": 1, "title": "Legacy Task", "status": "pending"},
    ]))
    _owner._put_file(not_en_root, _owner.task_resolver.TRIPLET["gameplay"], _owner._encoded_json([]))
    origin_not_en = _owner.task_resolver.resolve_task_origin(not_en_root, 1, operation="implement")

    # Policy with explicit frozen_a_refs restricting legacy A to Task 201 only -> Task 202 must block!
    frozen_policy_root = tmp_base / "frozen_a_policy"
    frozen_policy_root.mkdir()
    _owner._build_minimal_committed_b_repo(
        frozen_policy_root,
        root,
        include_task_bindings=True,
        multi_plan_shared_task=False,
        frozen_a_scope_ids=[201],
    )
    origin_outside_frozen = _owner.task_resolver.resolve_task_origin(frozen_policy_root, 202, operation="implement")
    origin_unreg = _owner.task_resolver.resolve_task_origin(b_root, 202, operation="implement")
    origin_forbid_op = _owner.task_resolver.resolve_task_origin(b_root, 202, operation="replan")
    scope_ids = _owner.chapter3_task_scope.allowed_ids({
        "schema_version": "chapter3.task-scope.v1",
        "mode": "reconcile-existing-only",
        "master_path": _owner.task_resolver.TRIPLET["master"],
        "expected_master_task_count": 1,
        "allowed_numeric_task_ids": [1],
    })
    legacy_a_ok = (
        origin_not_en.get("ok") is True
        and origin_not_en.get("route") == "explicit_not_enabled_a"
        and origin_outside_frozen.get("ok") is False
        and origin_outside_frozen.get("route") == "blocked"
        and origin_unreg.get("ok") is False
        and origin_unreg.get("route") == "blocked"
        and origin_forbid_op.get("ok") is False
        and origin_forbid_op.get("route") == "blocked"
        and scope_ids == {1}
    )
    probes["legacy_a_format"] = {
        "ok": legacy_a_ok,
        "explicit_not_enabled_route": origin_not_en.get("route"),
        "outside_frozen_a_refs_route": origin_outside_frozen.get("route"),
        "unbounded_non_frozen_route": origin_unreg.get("route"),
        "forbidden_a_op_route": origin_forbid_op.get("route"),
        "legacy_a_bounded_to_frozen_scope": legacy_a_ok,
    }
    if not legacy_a_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "probe:legacy_a_format",
            "explicit_not_enabled_a for clean A repo and blocked for tasks outside frozen_a_refs",
            probes["legacy_a_format"],
            None,
        ))


def _probe_legal_nonflow_absence(_owner, diagnostics, probes, root, tmp_base):
    pre3c_root = tmp_base / "pre_3c"
    pre3c_root.mkdir()
    built_3b = _owner._build_minimal_committed_b_repo(
        pre3c_root, root, include_task_bindings=False, multi_plan_shared_task=False, include_non_flow_req=True,
    )
    proj_3b = _owner.projection.build_b_route_knowledge_projection(pre3c_root, mode="workspace_preview")
    proj_3b_text = _owner.json.dumps(proj_3b, ensure_ascii=True)
    ch6_3b = _owner.ch6_gate.evaluate_chapter6_gate(pre3c_root, 101)

    bad_nf_no_rationale = _owner.copy.deepcopy(built_3b["plans"][0][1])
    for row in bad_nf_no_rationale["applicability"]:
        if row["disposition"] == "other_verification":
            row["rationale"] = ""
    res_no_rat = _owner.records.validate_record(bad_nf_no_rationale, path=built_3b["plans"][0][0])

    bad_nf_no_refs = _owner.copy.deepcopy(built_3b["plans"][0][1])
    for row in bad_nf_no_refs["applicability"]:
        if row["disposition"] == "other_verification":
            row["other_verification_refs"] = []
    res_no_refs = _owner.records.validate_record(bad_nf_no_refs, path=built_3b["plans"][0][0])

    legal_abs_ok = (
        proj_3b.get("ok") is True
        and "3b_adopted_awaiting_3c" in proj_3b_text
        and ch6_3b.get("ok") is False
        and not res_no_rat.ok
        and not res_no_refs.ok
    )
    probes["legal_absence"] = {
        "ok": legal_abs_ok,
        "pre_3c_projection_ok": proj_3b.get("ok"),
        "pre_3c_marker_present": "3b_adopted_awaiting_3c" in proj_3b_text,
        "pre_3c_ch6_blocked": ch6_3b.get("ok") is False,
        "non_flow_missing_rationale_rejected": not res_no_rat.ok,
        "non_flow_missing_refs_rejected": not res_no_refs.ok,
    }
    if not legal_abs_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            _owner.codec.Stage.SCHEMA,
            "probe:legal_absence",
            "pre-3C allowed in projection without inventing Tasks; non-Flow requires rationale + other_verification_refs",
            probes["legal_absence"],
            None,
        ))


def _probe_corrupted_material(_owner, diagnostics, probes, tmp_base, b_root, plan_path):
    corrupt_codes: dict[str, str | None] = {}
    for label, payload in (
        ("truncated", b'{"schema_version":'),
        ("nan", b'{"value": NaN}'),
        ("duplicate_key", b'{"a": 1, "a": 2}'),
    ):
        try:
            _owner.codec.strict_json_loads(payload)
            corrupt_codes[label] = None
        except _owner.codec.CodecError as err:
            corrupt_codes[label] = err.diagnostic.reason_code.value

    tamper_root = tmp_base / "tamper"
    _owner.shutil.copytree(b_root, tamper_root)
    target_plan = tamper_root / plan_path
    target_plan.write_bytes(target_plan.read_bytes() + b" ")
    origin_tampered = _owner.task_resolver.resolve_task_origin(tamper_root, 101, operation="implement")
    tamper_codes = [d.get("reason_code") for d in origin_tampered.get("diagnostics", [])]
    corrupt_ok = (
        corrupt_codes["truncated"] == _owner.codec.ReasonCode.INVALID_JSON.value
        and corrupt_codes["nan"] == _owner.codec.ReasonCode.NON_FINITE_NUMBER.value
        and corrupt_codes["duplicate_key"] == _owner.codec.ReasonCode.DUPLICATE_KEY.value
        and origin_tampered.get("ok") is False
        and origin_tampered.get("route") == "blocked"
        and _owner.codec.ReasonCode.DIGEST_MISMATCH.value in tamper_codes
    )
    probes["corrupted_input"] = {
        "ok": corrupt_ok,
        "json_error_codes": corrupt_codes,
        "tampered_route": origin_tampered.get("route"),
        "tampered_reason_codes": tamper_codes,
    }
    if not corrupt_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.INVALID_JSON,
            _owner.codec.Stage.DECODE,
            "probe:corrupted_input",
            "deterministic rejection of truncated/NaN/duplicate JSON and digest mismatch",
            probes["corrupted_input"],
            None,
        ))


def _probe_unknown_record_versions(_owner, diagnostics, probes, b_root, built, plan_path, plan_doc):
    bad_plan_ver = dict(plan_doc)
    bad_plan_ver["schema_version"] = "newrouge.b-route-plan.v999"
    res_bad_plan = _owner.records.validate_record(bad_plan_ver, path=plan_path)

    bad_cat_ver = dict(built["catalog_doc"])
    bad_cat_ver["schema_version"] = "newrouge.b-route-catalog.v999"
    res_bad_cat = _owner.records.validate_record(bad_cat_ver, path=_owner.task_resolver.CATALOG_PATH)

    bad_scope_res = _owner.verification_scope.validate_verification_scope(
        b_root, {"schema_version": "newrouge.b-route-verification-scope.v999"},
    )
    bad_scope_codes = {
        d.get("reason_code") for d in bad_scope_res.get("diagnostics", []) if isinstance(d, dict)
    }
    if isinstance(bad_scope_res.get("reason_code"), str):
        bad_scope_codes.add(bad_scope_res["reason_code"])
    unknown_ver_ok = (
        not res_bad_plan.ok
        and not res_bad_cat.ok
        and bad_scope_res.get("ok") is False
        and res_bad_plan.diagnostic.reason_code == _owner.codec.ReasonCode.UNKNOWN_SCHEMA
        and res_bad_cat.diagnostic.reason_code == _owner.codec.ReasonCode.UNKNOWN_SCHEMA
        and _owner.codec.ReasonCode.UNKNOWN_SCHEMA.value in bad_scope_codes
    )
    probes["unknown_schema_version"] = {
        "ok": unknown_ver_ok,
        "plan_v999_rejected": not res_bad_plan.ok,
        "catalog_v999_rejected": not res_bad_cat.ok,
        "scope_v999_rejected": bad_scope_res.get("ok") is False,
        "scope_v999_reason_codes": sorted(c for c in bad_scope_codes if c),
    }
    if not unknown_ver_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.UNKNOWN_SCHEMA,
            _owner.codec.Stage.SCHEMA,
            "probe:unknown_schema_version",
            "deterministic rejection of unknown schema_version v999 with unknown_schema",
            probes["unknown_schema_version"],
            None,
        ))


def _probe_failed_downgrade_attempts(_owner, diagnostics, probes, root, tmp_base, b_root, built):
    strip_origins_root = tmp_base / "strip_origins"
    _owner.shutil.copytree(b_root, strip_origins_root)
    (strip_origins_root / _owner.task_resolver.ORIGINS_PATH).unlink()
    origin_stripped = _owner.task_resolver.resolve_task_origin(strip_origins_root, 101, operation="implement")
    gate_stripped = _owner.ch6_gate.evaluate_chapter6_gate(strip_origins_root, 101)

    strip_manifest_root = tmp_base / "strip_manifest"
    _owner.shutil.copytree(b_root, strip_manifest_root)
    (strip_manifest_root / built["manifest_rel"]).unlink()
    origin_manifest_stripped = _owner.task_resolver.resolve_task_origin(strip_manifest_root, 101, operation="implement")
    gate_manifest_stripped = _owner.ch6_gate.evaluate_chapter6_gate(strip_manifest_root, 101)

    strip_trace_root = tmp_base / "strip_trace"
    _owner.shutil.copytree(b_root, strip_trace_root)
    (strip_trace_root / built["receipt_rel"]).unlink()
    origin_trace_stripped = _owner.task_resolver.resolve_task_origin(strip_trace_root, 101, operation="implement")
    gate_trace_stripped = _owner.ch6_gate.evaluate_chapter6_gate(strip_trace_root, 101)

    trace_only_root = tmp_base / "trace_only"
    trace_only_root.mkdir()
    _owner._put_file(trace_only_root, _owner.task_resolver.ADR_0040, _owner._safe_read_bytes(root, _owner.task_resolver.ADR_0040, allow_logs=False))
    _owner._put_file(trace_only_root, _owner.task_resolver.TRIPLET["master"], _owner._encoded_json({
        "master": {"tasks": [{"id": 101, "title": "Traced Task", "status": "pending", "dependencies": [], "plan_refs": ["plan-alpha"]}]},
    }))
    _owner._put_file(trace_only_root, _owner.task_resolver.TRIPLET["back"], _owner._encoded_json([
        {"id": "NG-0101", "taskmaster_id": 101, "title": "Traced Task", "status": "pending"},
    ]))
    _owner._put_file(trace_only_root, _owner.task_resolver.TRIPLET["gameplay"], _owner._encoded_json([]))
    origin_trace_only = _owner.task_resolver.resolve_task_origin(trace_only_root, 101, operation="implement")

    anti_downgrade_ok = (
        origin_stripped.get("ok") is False
        and origin_stripped.get("route") == "blocked"
        and gate_stripped.get("ok") is False
        and origin_manifest_stripped.get("ok") is False
        and origin_manifest_stripped.get("route") == "blocked"
        and gate_manifest_stripped.get("ok") is False
        and origin_trace_stripped.get("ok") is False
        and origin_trace_stripped.get("route") == "blocked"
        and gate_trace_stripped.get("ok") is False
        and origin_trace_only.get("ok") is False
        and origin_trace_only.get("route") == "blocked"
    )
    probes["anti_downgrade"] = {
        "ok": anti_downgrade_ok,
        "stripped_origins_route": origin_stripped.get("route"),
        "stripped_origins_gate_ok": gate_stripped.get("ok"),
        "stripped_manifest_route": origin_manifest_stripped.get("route"),
        "stripped_manifest_gate_ok": gate_manifest_stripped.get("ok"),
        "stripped_trace_route": origin_trace_stripped.get("route"),
        "stripped_trace_gate_ok": gate_trace_stripped.get("ok"),
        "residual_trace_without_governance_route": origin_trace_only.get("route"),
    }
    if not anti_downgrade_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "probe:anti_downgrade",
            "stripping origins/manifest/trace must return blocked and never downgrade to legacy A",
            probes["anti_downgrade"],
            None,
        ))
