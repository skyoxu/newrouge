"""Verify declared UI requirements and bound manifests."""

from __future__ import annotations

from typing import Any


def _collect_declared_ui(m, selection, inputs, semantic):
    matched_flow_docs = selection.matched_flow_docs
    declared_ui: dict[str, Any] = {
        "scene_entry": [],
        "return_path": [],
        "real_engine_input": [],
        "feedback": [],
        "four_part_bindings": {},
        "manual_obligations": [],
    }
    any_flow_has_explicit_ui_block = False
    for fid, (_pid, fdoc) in sorted(matched_flow_docs.items()):
        if isinstance(fdoc.get("ui"), dict):
            any_flow_has_explicit_ui_block = True
            ui_blk = fdoc["ui"]
            declared_ui["scene_entry"].extend(str(x).strip() for x in (ui_blk.get("scene_entry") or []) if str(x).strip())
            declared_ui["return_path"].extend(str(x).strip() for x in (ui_blk.get("scene_return") or []) if str(x).strip())
            declared_ui["real_engine_input"].extend(str(x).strip() for x in (ui_blk.get("inputs") or []) if str(x).strip())
            declared_ui["feedback"].extend(str(x).strip() for x in (ui_blk.get("feedback") or []) if str(x).strip())

        hv = fdoc.get("human_verification") if isinstance(fdoc.get("human_verification"), dict) else {}
        if hv.get("applicability") == "applicable":
            for resp in hv.get("responsibilities") or []:
                if str(resp).strip():
                    declared_ui["manual_obligations"].append(
                        {"zone": "human_verification", "description": str(resp).strip(), "source": f"flow:{fid}", "flow_id": fid}
                    )
    _collect_binding_ui_semantics(m, semantic.target_bindings, semantic.stage4_semantics_list, declared_ui)
    if inputs.bucket_cfg and inputs.profile_is_explicit and not any_flow_has_explicit_ui_block:
        _supplement_ui_from_explicit_profile(m, inputs.bucket_cfg, declared_ui)
    return declared_ui


def _collect_binding_ui_semantics(m, target_bindings, stage4_semantics_list, declared_ui):
    for bdoc in target_bindings:
        for part in bdoc.get("parts") or []:
            if isinstance(part, dict) and part.get("kind"):
                declared_ui["four_part_bindings"][part["kind"]] = {
                    "applicability": part.get("applicability"),
                    "rationale": part.get("rationale"),
                    "responsibilities": list(part.get("responsibilities") or []),
                }
                ui_meta = m.ch4_binding._parse_prefixed_json(str(part.get("rationale") or ""), m.ch4_binding.STAGE4_UI_PREFIX)
                if isinstance(ui_meta, dict):
                    for key_src, key_dst in (
                        ("scene_entry", "scene_entry"),
                        ("scene_return", "return_path"),
                        ("inputs", "real_engine_input"),
                        ("feedback", "feedback"),
                    ):
                        val = ui_meta.get(key_src)
                        if isinstance(val, list):
                            declared_ui[key_dst].extend(str(x).strip() for x in val if str(x).strip())
                        elif isinstance(val, str) and val.strip():
                            declared_ui[key_dst].append(val.strip())
                    for z in ui_meta.get("human_owned_zones") or []:
                        declared_ui["manual_obligations"].append(
                            {"zone": str(z), "description": f"Human-owned UI zone: {z}", "source": "stage4:ui"}
                        )
    for sem4 in stage4_semantics_list:
        for z in (sem4.get("ui_manual_zones") or []):
            z_str = str(z) if not isinstance(z, dict) else str(z.get("zone") or z.get("name") or z)
            declared_ui["manual_obligations"].append(
                {"zone": z_str, "description": f"Stage-4 human-owned zone: {z_str}", "source": "stage4:semantics"}
            )



def _supplement_ui_from_explicit_profile(m, bucket_cfg, declared_ui):
    def _non_placeholder(val: Any) -> str:
        s = str(val or "").strip()
        return "" if s in m._DEFAULT_PROFILE_PLACEHOLDERS else s

    ui_entry_v = _non_placeholder(bucket_cfg.get("ui_entry"))
    if ui_entry_v:
        declared_ui["scene_entry"].append(ui_entry_v)
    screen_state = bucket_cfg.get("screen_state") if isinstance(bucket_cfg.get("screen_state"), dict) else {}
    rec_exit_v = _non_placeholder(screen_state.get("recovery_exit"))
    if rec_exit_v:
        declared_ui["return_path"].append(rec_exit_v)
    player_act_v = _non_placeholder(bucket_cfg.get("player_action"))
    if player_act_v:
        declared_ui["real_engine_input"].append(player_act_v)
    sys_resp_v = _non_placeholder(bucket_cfg.get("system_response"))
    if sys_resp_v:
        declared_ui["feedback"].append(sys_resp_v)


def _read_slice_manifests(m, root_path, selection, semantic, result, declared_ui):
    manifest_paths = semantic.manifest_paths
    primary_binding_ref = selection.primary_binding_ref
    primary_tid = selection.primary_tid
    primary_flow_id = selection.primary_flow_id
    default_declaring_candidates = selection.default_declaring_candidates
    return_stages = result.return_stages
    all_diagnostics = result.all_diagnostics
    blocked_items = result.blocked_items
    manifest_docs: dict[str, dict[str, Any]] = {}
    for raw_mrel in sorted(set(manifest_paths)):
        mfile, canon_mrel, merr = m._resolve_contained_path(
            root_path, raw_mrel, label="manifest_ref", entity_id=raw_mrel
        )
        if merr is not None or mfile is None or canon_mrel is None:
            return_stages.append("5")
            all_diagnostics.append(
                merr
                or m._diag(
                    m.codec.ReasonCode.UNSAFE_PATH,
                    stage=m.codec.Stage.PATH,
                    entity_id=raw_mrel,
                    expected="safe repository-contained MVG manifest path",
                    actual={"path": raw_mrel, "return_stage": "5"},
                    resume_ref=raw_mrel,
                )
            )
            blocked_items.append(
                m._make_item(
                    item_id=f"blocked:unsafe-manifest:{raw_mrel}",
                    category="manifest_integrity",
                    status="blocked",
                    binding_ref=primary_binding_ref,
                    task_id=primary_tid,
                    flow_id=primary_flow_id,
                    evidence_ref=m._declaring_evidence_ref(root_path, default_declaring_candidates),
                    summary=f"Bound MVG manifest path is unsafe: {raw_mrel}",
                    details={"manifest_path": raw_mrel, "return_stage": "5"},
                )
            )
            continue
        if mfile.is_file():
            try:
                m.inventory.no_reparse(mfile)
                mdoc = m.codec.strict_json_loads(mfile.read_bytes())
                if isinstance(mdoc, dict):
                    manifest_docs[canon_mrel] = mdoc
                    for claim in (mdoc.get("coverage") or {}).get("excluded_claims") or []:
                        if str(claim).strip():
                            declared_ui["manual_obligations"].append(
                                {"zone": "visual_feel_manual", "description": str(claim).strip(), "source": canon_mrel}
                            )
            except (m.codec.CodecError, OSError):
                pass
    return manifest_docs


def _check_declared_ui_requirements(m, root_path, selector, selection, inputs, semantic, result, declared_ui):
    _, norm_slice, _ = selector
    missing_ui_fields = _missing_slice_ui_fields(m, declared_ui)
    invalid_claims = _find_invalid_non_ui_claims(m, root_path, selection, inputs, semantic)
    if invalid_claims:
        _append_invalid_non_ui_claims(m, root_path, selection, result, norm_slice, invalid_claims)
    if missing_ui_fields:
        _append_missing_ui_fields(m, root_path, selection, result, norm_slice, missing_ui_fields)


def _missing_slice_ui_fields(m, declared_ui):
    missing_ui_fields: list[str] = []
    if not declared_ui["scene_entry"]:
        missing_ui_fields.append("scene_entry")
    if not declared_ui["return_path"]:
        missing_ui_fields.append("return_path")
    if not declared_ui["feedback"]:
        missing_ui_fields.append("feedback")
    if not declared_ui["real_engine_input"]:
        missing_ui_fields.append("real_engine_input")
    return missing_ui_fields



def _find_invalid_non_ui_claims(m, root_path, selection, inputs, semantic):
    matched_flow_docs = selection.matched_flow_docs
    target_tids = selection.target_tids
    b_ctx = inputs.b_ctx
    bucket_cfg = inputs.bucket_cfg
    all_impl_objects = semantic.all_impl_objects
    invalid_not_applicable_claims: list[str] = []
    for fid, (pid, fdoc) in sorted(matched_flow_docs.items()):
        ui_blk = fdoc.get("ui") if isinstance(fdoc.get("ui"), dict) else None
        if ui_blk and ui_blk.get("applicability") == "not_applicable":
            ok_proof, why = m._plan_non_ui_proof_valid(
                root_path,
                plan_doc=b_ctx["plans"][pid],
                binding_doc=b_ctx["bindings"][pid],
                flow_doc=fdoc,
                bucket_cfg=bucket_cfg,
                impl_objects=all_impl_objects,
                target_tids=target_tids,
            )
            if not ok_proof:
                invalid_not_applicable_claims.append(f"{fid}:{why.get('reason')}")
    return invalid_not_applicable_claims



def _append_invalid_non_ui_claims(m, root_path, selection, result, norm_slice, invalid_not_applicable_claims):
    primary_binding_ref = selection.primary_binding_ref
    primary_tid = selection.primary_tid
    primary_flow_id = selection.primary_flow_id
    default_declaring_candidates = selection.default_declaring_candidates
    primary_plan_ref = selection.primary_plan_ref
    return_stages = result.return_stages
    all_diagnostics = result.all_diagnostics
    blocked_items = result.blocked_items
    return_stages.append("3B")
    diag = m._diag(
        m.codec.ReasonCode.SEMANTIC_ERROR,
        stage=m.codec.Stage.CONTENT,
        entity_id=primary_flow_id or norm_slice,
        expected="committed non-UI proof without player-facing UI contradiction",
        actual={"invalid_not_applicable_claims": invalid_not_applicable_claims, "return_stage": "3B"},
        resume_ref=primary_plan_ref or primary_binding_ref,
    )
    all_diagnostics.append(diag)
    blocked_items.append(
        m._make_item(
            item_id=f"blocked:invalid-non-ui:{primary_flow_id or norm_slice}",
            category="ui_applicability",
            status="blocked",
            binding_ref=primary_binding_ref,
            task_id=primary_tid,
            flow_id=primary_flow_id,
            evidence_ref=m._declaring_evidence_ref(root_path, [primary_plan_ref, *default_declaring_candidates]),
            summary=f"Invalid non-UI skip claim rejected fail-closed: {', '.join(invalid_not_applicable_claims)}",
            details={"return_stage": "3B"},
        )
    )



def _append_missing_ui_fields(m, root_path, selection, result, norm_slice, missing_ui_fields):
    primary_binding_ref = selection.primary_binding_ref
    primary_tid = selection.primary_tid
    primary_flow_id = selection.primary_flow_id
    default_declaring_candidates = selection.default_declaring_candidates
    return_stages = result.return_stages
    all_diagnostics = result.all_diagnostics
    blocked_items = result.blocked_items
    rstage = "3B" if any(f in {"scene_entry", "return_path", "feedback"} for f in missing_ui_fields) else "4"
    return_stages.append(rstage)
    diag = m._diag(
        m.codec.ReasonCode.MISSING_REQUIRED_FIELD,
        stage=m.codec.Stage.CONTENT,
        entity_id=primary_flow_id or norm_slice or str(primary_tid),
        expected={"declared_ui_fields": ["scene_entry", "return_path", "real_engine_input", "feedback"]},
        actual={"missing_ui_fields": missing_ui_fields, "return_stage": rstage},
        resume_ref=primary_binding_ref,
    )
    all_diagnostics.append(diag)
    blocked_items.append(
        m._make_item(
            item_id=f"blocked:missing-ui-fields:{primary_flow_id or norm_slice or primary_tid}",
            category="ui_declaration",
            status="blocked",
            binding_ref=primary_binding_ref,
            task_id=primary_tid,
            flow_id=primary_flow_id,
            evidence_ref=m._declaring_evidence_ref(root_path, default_declaring_candidates),
            summary=f"Required UI obligations undeclared/blank (cannot auto-skip): {', '.join(missing_ui_fields)}",
            details={"missing_ui_fields": missing_ui_fields, "return_stage": rstage},
        )
    )
