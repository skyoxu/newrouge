"""Adapter test reverification."""

from __future__ import annotations

from _b_route_reward_thin_adapter_adapter_gdunit_summary import _reverify_adapter_gdunit_json
from _b_route_reward_thin_adapter_adapter_gdunit_xml import _reverify_adapter_gdunit_xml
from _b_route_reward_thin_adapter_adapter_reverification_summary import _verify_adapter_chapter7_and_evidence
from pathlib import Path
from typing import Any


def _verify_ac3(_owner, root: Path, sources: dict[str, str], wiring: dict[str, Any], gdunit_report: str | None, chapter7_report: str | None, diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    start_len = len(diagnostics)
    adapter_clean = _owner.reward_core._strip_cs_comments(sources.get(_owner.THIN_ADAPTER_PATH, ""))

    guard_tokens = (
        "IsBindingValid",
        "BindingErrorCode",
        "missing_control:",
        "control_type_mismatch:",
        "ValidateControl<",
        "adapter_lifecycle_ended",
        "DisconnectAllControls",
    )
    missing_guards = [tok for tok in guard_tokens if tok not in adapter_clean]
    if missing_guards:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.THIN_ADAPTER_PATH, list(guard_tokens), {"missing_guards": missing_guards}, _owner.THIN_ADAPTER_PATH))

    # Reject fake node fabrication inside complete BindScene / ValidateControl method bodies
    fake_node_re = _owner.re.compile(r"\bnew\s+(?:Control|Button|Label|TextureButton|PanelContainer|VBoxContainer|GridContainer)\s*\(")
    bind_region = _owner._extract_cs_method_body(adapter_clean, "public bool BindScene(")
    val_region = _owner._extract_cs_method_body(adapter_clean, "private bool ValidateControl<")
    if not bind_region or not val_region:
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.THIN_ADAPTER_PATH, "balanced BindScene and ValidateControl method bodies", {"bind_found": bool(bind_region), "validate_found": bool(val_region)}, _owner.THIN_ADAPTER_PATH))
    elif fake_node_re.search(bind_region) or fake_node_re.search(val_region):
        diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.THIN_ADAPTER_PATH, "no fake control node fabrication in BindScene/ValidateControl", "fake_node_instantiation_found", _owner.THIN_ADAPTER_PATH))

    # Optional external evidence reports validation (never upgrades top-level runtime_verified!)
    gdunit_info: dict[str, _owner.Any] = {"supplied": False, "status": "not_supplied"}
    if gdunit_report is not None:
        norm_gd, target_gd = _owner._validate_optional_log_report(root, gdunit_report, "gdunit_report", allow_xml=True)
        gdunit_info = {"supplied": True, "path": norm_gd, "status": "blocked"}
        if norm_gd.endswith(".xml"):
            gdunit_info = _reverify_adapter_gdunit_xml(_owner, diagnostics, gdunit_info, norm_gd, target_gd)
        else:
            gdunit_info = _reverify_adapter_gdunit_json(_owner, diagnostics, gdunit_info, norm_gd, root)

    return _verify_adapter_chapter7_and_evidence(
        _owner, start_len, diagnostics, missing_guards, gdunit_info, root, chapter7_report, wiring,
    )
