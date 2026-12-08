"""Core m1 contract."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _verify_ac3_m1_contracts_preserved(_owner, root: Path, baseline_digests: dict[str, str], diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    start_len = len(diagnostics)

    contract_mismatches: list[dict[str, _owner.Any]] = []
    for rel in (*_owner.M1_PRESERVED_CONTRACTS, _owner.OVERLAY_CONTRACTS_PATH):
        expected_dg = baseline_digests.get(rel)
        if not expected_dg:
            contract_mismatches.append({"path": rel, "error": "missing_in_baseline"})
            continue
        try:
            raw = _owner._safe_read_bytes(root, rel, allow_logs=False)
            actual_dg = _owner._normalized_text_digest(raw)
        except (OSError, ValueError, UnicodeDecodeError) as exc:
            contract_mismatches.append({"path": rel, "error": str(exc)[:160]})
            continue
        if actual_dg != expected_dg:
            contract_mismatches.append({
                "path": rel,
                "expected": expected_dg,
                "actual": actual_dg,
            })

    if contract_mismatches:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.DIGEST_MISMATCH,
            _owner.codec.Stage.CONTENT,
            "m1_contracts_preserved",
            "all 11 M1 reward/save contracts and 08-Contracts-M1.md unchanged from Story 5.1 baseline",
            contract_mismatches,
            contract_mismatches[0]["path"],
        ))

    # Detect gratuitous new .cs files in Offers/, *Reward*.cs in Events/, or unreviewed reward command DTOs in Contracts/.
    contract_cs_files = _owner._walk_cs_files_no_reparse(root, "Game.Core/Contracts", diagnostics)
    unexpected_contract_files: list[str] = []
    for rel_cs, cs_text in contract_cs_files:
        name = _owner.Path(rel_cs).name
        if rel_cs.startswith("Game.Core/Contracts/Offers/") and name not in _owner.EXPECTED_OFFER_CONTRACT_FILES:
            unexpected_contract_files.append(rel_cs)
            continue
        if (
            rel_cs.startswith("Game.Core/Contracts/Events/")
            and "reward" in name.lower()
            and name not in _owner.EXPECTED_REWARD_EVENT_CONTRACT_FILES
        ):
            unexpected_contract_files.append(rel_cs)
            continue
        if rel_cs.startswith("Game.Core/Contracts/Reward/"):
            unexpected_contract_files.append(rel_cs)
            continue
        if _owner._GRATUITOUS_CONTRACT_RE.search(_owner._strip_cs_comments(cs_text)):
            unexpected_contract_files.append(rel_cs)

    if unexpected_contract_files:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "Game.Core/Contracts",
            "zero gratuitous new reward/offer DTOs under Game.Core/Contracts/**",
            unexpected_contract_files,
            unexpected_contract_files[0],
        ))

    return {
        "ok": len(diagnostics) == start_len,
        "verified_m1_contracts_count": len(_owner.M1_PRESERVED_CONTRACTS),
        "contract_mismatches": contract_mismatches,
        "unexpected_contract_files": unexpected_contract_files,
    }
