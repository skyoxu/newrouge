"""Adapter typed session contract."""

from __future__ import annotations

def _verify_thin_adapter_and_bridge(_owner, diagnostics, sources, root):
    adapter_text = _owner.reward_core._safe_read_text(root, _owner.THIN_ADAPTER_PATH, diagnostics)
    bridge_text = _owner.reward_core._safe_read_text(root, _owner.SESSION_BRIDGE_PATH, diagnostics)
    adapter_clean = _owner.reward_core._strip_cs_comments(adapter_text) if adapter_text is not None else ""
    bridge_clean = _owner.reward_core._strip_cs_comments(bridge_text) if bridge_text is not None else ""
    if adapter_text is not None:
        sources[_owner.THIN_ADAPTER_PATH] = adapter_text
    if bridge_text is not None:
        sources[_owner.SESSION_BRIDGE_PATH] = bridge_text

    if adapter_clean:
        if "namespace Game.Godot.Scripts.Reward" not in adapter_clean:
            diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.THIN_ADAPTER_PATH, "namespace Game.Godot.Scripts.Reward", "missing_namespace", _owner.THIN_ADAPTER_PATH))
        if not _owner.re.search(r"\[GlobalClass\][\s\r\n]+public\s+partial\s+class\s+RewardSceneThinAdapter\s*:\s*Node\b", adapter_clean):
            diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.THIN_ADAPTER_PATH, "[GlobalClass] public partial class RewardSceneThinAdapter : Node", "missing_class_declaration", _owner.THIN_ADAPTER_PATH))
        missing_methods = [m for m in _owner.REQUIRED_ADAPTER_METHODS if not _owner.re.search(_owner._CS_METHOD_DECL_RE_TMPL.format(name=_owner.re.escape(m)), adapter_clean)]
        if missing_methods:
            diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.THIN_ADAPTER_PATH, list(_owner.REQUIRED_ADAPTER_METHODS), {"missing_methods": missing_methods}, _owner.THIN_ADAPTER_PATH))
        if "RewardProductionSessionBridge" not in adapter_clean:
            diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.THIN_ADAPTER_PATH, "delegation to RewardProductionSessionBridge", "missing_bridge_ref", _owner.THIN_ADAPTER_PATH))
        if _owner.re.search(r"\b(?:DeterministicOfferService|IOfferService|OfferService)\b", adapter_clean):
            diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.THIN_ADAPTER_PATH, "zero OfferService re-implementation in thin adapter", "offer_service_reference_found", _owner.THIN_ADAPTER_PATH))
        fortest_hits = _owner._CS_FOR_TEST_ANY_RE.findall(adapter_clean)
        if fortest_hits:
            diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.THIN_ADAPTER_PATH, "zero *ForTest occurrences in RewardSceneThinAdapter.cs", fortest_hits, _owner.THIN_ADAPTER_PATH))

    if bridge_clean:
        if "RewardProductionCommandService" not in bridge_clean or "RewardProductionStateOwner" not in bridge_clean:
            diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.SESSION_BRIDGE_PATH, "delegation to RewardProductionCommandService and RewardProductionStateOwner", "missing_core_delegation", _owner.SESSION_BRIDGE_PATH))
        bridge_outside_fortest = bridge_clean
        for allowed_sig in (
            "public void ResetForTest()",
            "public void SetSimulateAtomicWriteFailureForTest(bool enabled)",
        ):
            decl = _owner._extract_cs_method_body(bridge_outside_fortest, allowed_sig)
            if decl:
                bridge_outside_fortest = bridge_outside_fortest.replace(decl, "", 1)
        bridge_fortest_hits = _owner._CS_FOR_TEST_ANY_RE.findall(bridge_outside_fortest)
        if bridge_fortest_hits:
            diagnostics.append(_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, _owner.SESSION_BRIDGE_PATH, "zero *ForTest calls outside allowed test-only declarations in RewardProductionSessionBridge.cs", bridge_fortest_hits, _owner.SESSION_BRIDGE_PATH))
