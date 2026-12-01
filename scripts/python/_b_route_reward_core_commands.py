#!/usr/bin/env python3
"""Read-only Story 5.4 Reward controlled production commands & read-only state verifier.

Verifies all five Story 5.4 acceptance criteria against Task 134 B-route origin,
Stage-4/5 binding semantics, pure C# BCL-only Game.Core services, immutable
ReadOnlyCollection snapshots, M1 contract preservation, xUnit test coverage, and
Story 5.5 handoff boundaries without modifying any repository file.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import os
from pathlib import Path
import re
import sys
from typing import Any
import xml.etree.ElementTree as ET

sys.dont_write_bytecode = True

import _b_route_chapter4_binding as ch4_binding
import _b_route_codec as codec
import _b_route_consumer_alignment as alignment
import _b_route_inventory as inventory
import _b_route_observability as observability
import _b_route_task_resolver as task_resolver

SCHEMA_VERSION = "newrouge.b-route-reward-core-commands.v1"
STORY_KEY_ID = "5-4-实现奖励受控生产命令与只读状态边界"

DEFAULT_PLAN_ID = "PLAN-4ce0846fa35f4e91a84e2e32d8817285"
EXPECTED_PRODUCER_TASK_ID = 134
EXPECTED_CONSUMER_TASK_ID = 135
EXPECTED_FLOW_ID = "FLOW-52ab5bfcaf7946d99fa3b303b262a8a8"
EXPECTED_LOGICAL_FLOW_KEY = "combat-reward-return"

CORE_CSPROJ_PATH = "Game.Core/Game.Core.csproj"
REWARD_SCOPE_BASELINE_PATH = "docs/planning/b-route/reward-scope-baseline.v1.json"
OVERLAY_CONTRACTS_PATH = "docs/architecture/overlays/PRD-NEWROUGE-GAME-0001/08/08-Contracts-M1.md"

REWARD_STATE_OWNER_PATH = "Game.Core/Services/Reward/RewardProductionStateOwner.cs"
REWARD_SNAPSHOT_PATH = "Game.Core/Services/Reward/RewardPresentationSnapshot.cs"
REWARD_COMMAND_SERVICE_PATH = "Game.Core/Services/Reward/RewardProductionCommandService.cs"
REWARD_CORE_TESTS_PATH = "Game.Core.Tests/Services/Reward/RewardProductionCommandServiceTests.cs"

PRESERVED_STABLE_TESTS = (
    "Game.Core.Tests/Services/RewardSelectionServiceTests.cs",
    "Game.Core.Tests/Services/OfferServiceDeterminismTests.cs",
    "Game.Core.Tests/Services/RewardOfferLockingServiceTests.cs",
    "Game.Core.Tests/Integration/MvgRewardOfferIntegrationTests.cs",
)

M1_PRESERVED_CONTRACTS = (
    "Game.Core/Contracts/Offers/OfferItem.cs",
    "Game.Core/Contracts/Offers/OfferLockSnapshot.cs",
    "Game.Core/Contracts/Offers/OfferProvenance.cs",
    "Game.Core/Contracts/Offers/OfferSourceType.cs",
    "Game.Core/Contracts/Interfaces/IOfferService.cs",
    "Game.Core/Contracts/Events/RewardOfferLockedEvent.cs",
    "Game.Core/Contracts/Events/RewardOfferPresentedEvent.cs",
    "Game.Core/Contracts/Events/RewardOfferSelectedEvent.cs",
    "Game.Core/Contracts/Events/RewardOfferSkippedEvent.cs",
    "Game.Core/Contracts/Save/AutosaveSnapshot.cs",
    "Game.Core/Contracts/Save/ContinueMetadata.cs",
)

EXPECTED_OFFER_CONTRACT_FILES = frozenset({
    "OfferItem.cs",
    "OfferLockSnapshot.cs",
    "OfferProvenance.cs",
    "OfferSourceType.cs",
})

EXPECTED_REWARD_EVENT_CONTRACT_FILES = frozenset({
    "RewardOfferLockedEvent.cs",
    "RewardOfferPresentedEvent.cs",
    "RewardOfferSelectedEvent.cs",
    "RewardOfferSkippedEvent.cs",
})

STORY_55_THIN_ADAPTER_PATH = "Game.Godot/Scripts/Reward/RewardSceneThinAdapter.cs"

STORY_55_UNTOUCHED_FILES = (
    "Game.Godot/Scenes/Reward.tscn",
    "Game.Godot/Scripts/RewardScene.gd",
    "Game.Godot/Scripts/Main.gd",
)

KNOWLEDGE_POINTER_CANDIDATES = (
    "knowledge/current",
    "knowledge/last-known-good",
    "knowledge/latest.json",
)

REQUIRED_COMMAND_METHODS = (
    "EnterAndLockOffers",
    "GetPresentationSnapshot",
    "PreviewSelectionOrReturn",
    "Confirm",
    "Skip",
    "ResolveRouteReturn",
    "ValidateAndRestoreContinue",
)

REQUIRED_OWNER_READONLY_METHODS = (
    "GetSnapshot",
    "TryGetSnapshot",
    "GetAutosaveHistory",
)

INVARIANTS: dict[str, bool] = {
    "local_command_scope_only": True,
    "runtime_verified": False,
    "flow_completed": False,
    "default_b_enabled": False,
    "a_write_compatibility_retired": False,
    "second_state_machine_created": False,
    "speed_or_cost_gate_used": False,
}

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_GODOT_USING_RE = re.compile(r"^\s*using\s+(?:static\s+)?Godot(?:\b|\.)", re.MULTILINE)
_GODOT_SYMBOL_RE = re.compile(r"\bGodot\.")
_PUBLIC_FOR_TEST_RE = re.compile(r"\bpublic\s+[^;{\n]*\b[A-Za-z0-9_]*ForTest\s*\(")
_PUBLIC_CANCEL_RE = re.compile(r"\bpublic\s+[^;{\n]*\bCancel[A-Za-z0-9_]*\s*\(")
_PUBLIC_MUTABLE_PROP_RE = re.compile(
    r"\bpublic\s+(?:Dictionary|List|HashSet|ObservableCollection)<[^>]+>\s+[A-Za-z0-9_]+\s*\{"
)
_PUBLIC_SETTER_RE = re.compile(r"\bpublic\s+[^;{\n]+\{\s*get;\s*(?:public\s+)?set;\s*\}")
_FACT_METHOD_RE = re.compile(
    r"\[Fact\]\s*(?://[^\n]*\n\s*)*public\s+(?:async\s+)?(?:void|Task)\s+([A-Za-z0-9_]+)\s*\("
)
_STRICT_SHOULD_WHEN_RE = re.compile(r"^Should[A-Z][a-zA-Z0-9]*_When[A-Z][a-zA-Z0-9]*$")
_GRATUITOUS_CONTRACT_RE = re.compile(
    r"\b(RewardPresentation|RewardProduction|RewardCommand|RewardContinueValidation)\w*\b"
)
_BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_THIN_ADAPTER_CLASS_RE = re.compile(r"\bclass\s+RewardSceneThinAdapter\b")


def _diag(
    code: codec.ReasonCode,
    stage: codec.Stage,
    entity_id: Any,
    expected: Any,
    actual: Any,
    resume_ref: str | None = None,
) -> dict[str, Any]:
    return codec.Diagnostic(code, stage, entity_id, expected, actual, resume_ref).to_dict()


def _classify_read_exc(exc: BaseException) -> codec.ReasonCode:
    if isinstance(exc, FileNotFoundError):
        return codec.ReasonCode.FILE_NOT_FOUND
    if isinstance(exc, UnicodeDecodeError):
        return codec.ReasonCode.INVALID_UTF8
    if isinstance(exc, ValueError):
        return codec.ReasonCode.UNSAFE_PATH
    return codec.ReasonCode.READ_ERROR


def validate_id_arg(value: Any, name: str) -> str:
    if type(value) is not str or not value.strip() or value != value.strip() or not _ID_RE.fullmatch(value):
        raise codec.CodecError(codec.Diagnostic(
            codec.ReasonCode.INVALID_ARGUMENT,
            codec.Stage.TARGET,
            name,
            f"safe nonempty identifier for --{name.replace('_', '-')}",
            value,
            None,
        ))
    return value


def _safe_path(root: Path, rel: str, *, allow_logs: bool = False) -> Path:
    target = inventory.safe_input(root, rel, allow_logs=allow_logs)
    observability._check_ancestors_no_reparse(root, target)
    if os.path.lexists(target):
        inventory.no_reparse(target)
    return target


def _safe_read_bytes(root: Path, rel: str, *, allow_logs: bool = False) -> bytes:
    target = _safe_path(root, rel, allow_logs=allow_logs)
    if not os.path.lexists(target):
        raise FileNotFoundError(rel)
    if not target.is_file():
        raise OSError(f"not a regular file: {rel}")
    return target.read_bytes()


def _safe_read_text(root: Path, rel: str, diagnostics: list[dict[str, Any]], *, allow_logs: bool = False) -> str | None:
    try:
        raw = _safe_read_bytes(root, rel, allow_logs=allow_logs)
    except (OSError, ValueError) as exc:
        diagnostics.append(_diag(
            _classify_read_exc(exc),
            codec.Stage.PATH,
            rel,
            "readable non-reparse UTF-8 file",
            str(exc)[:200],
            rel,
        ))
        return None
    try:
        return raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        diagnostics.append(_diag(
            codec.ReasonCode.INVALID_UTF8,
            codec.Stage.CONTENT,
            rel,
            "valid UTF-8 text",
            str(exc)[:200],
            rel,
        ))
        return None


def _safe_read_json(
    root: Path,
    rel: str,
    diagnostics: list[dict[str, Any]],
    *,
    allow_logs: bool = False,
) -> dict[str, Any] | None:
    try:
        raw = _safe_read_bytes(root, rel, allow_logs=allow_logs)
    except (OSError, ValueError) as exc:
        diagnostics.append(_diag(
            _classify_read_exc(exc),
            codec.Stage.PATH,
            rel,
            "readable non-reparse JSON file",
            str(exc)[:200],
            rel,
        ))
        return None
    try:
        parsed = codec.strict_json_loads(raw)
    except codec.CodecError as exc:
        d = exc.diagnostic.to_dict()
        if d.get("entity_id") is None:
            d["entity_id"] = rel
        if d.get("resume_ref") is None:
            d["resume_ref"] = rel
        diagnostics.append(d)
        return None
    if type(parsed) is not dict:
        diagnostics.append(_diag(
            codec.ReasonCode.SCHEMA_MISMATCH,
            codec.Stage.CONTENT,
            rel,
            "JSON object",
            type(parsed).__name__,
            rel,
        ))
        return None
    return parsed


def _normalized_text_digest(raw: bytes) -> str:
    raw.decode("utf-8-sig", errors="strict")
    lf_bytes = raw.replace(b"\r\n", b"\n")
    return "sha256:" + hashlib.sha256(lf_bytes).hexdigest()


def _strip_cs_comments(text: str) -> str:
    no_block = _BLOCK_COMMENT_RE.sub("", text)
    return "\n".join(line.split("//", 1)[0] for line in no_block.splitlines())


def _walk_cs_files_no_reparse(root: Path, rel_dir: str, diagnostics: list[dict[str, Any]]) -> list[tuple[str, str]]:
    results: list[tuple[str, str]] = []
    try:
        base_dir = _safe_path(root, rel_dir, allow_logs=False)
    except (OSError, ValueError) as exc:
        diagnostics.append(_diag(
            _classify_read_exc(exc),
            codec.Stage.PATH,
            rel_dir,
            "safe non-reparse directory",
            str(exc)[:200],
            rel_dir,
        ))
        return results
    if not base_dir.is_dir():
        diagnostics.append(_diag(
            codec.ReasonCode.FILE_NOT_FOUND,
            codec.Stage.PATH,
            rel_dir,
            "existing directory",
            "missing",
            rel_dir,
        ))
        return results

    for dirpath, dirnames, filenames in os.walk(base_dir, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if d not in {"bin", "obj", ".git"})
        current_dir = Path(dirpath)
        try:
            inventory.no_reparse(current_dir)
        except ValueError as exc:
            diagnostics.append(_diag(
                codec.ReasonCode.UNSAFE_PATH,
                codec.Stage.PATH,
                current_dir.relative_to(root).as_posix(),
                "directory without reparse point",
                str(exc)[:200],
                rel_dir,
            ))
            dirnames[:] = []
            continue
        for fname in sorted(filenames):
            if not fname.endswith(".cs"):
                continue
            fpath = current_dir / fname
            rel_posix = fpath.relative_to(root).as_posix()
            text = _safe_read_text(root, rel_posix, diagnostics, allow_logs=False)
            if text is not None:
                results.append((rel_posix, text))
    return results


def _snapshot_knowledge_pointers(root: Path) -> dict[str, str | None]:
    snap: dict[str, str | None] = {}
    for rel in KNOWLEDGE_POINTER_CANDIDATES:
        try:
            raw = _safe_read_bytes(root, rel, allow_logs=False)
            snap[rel] = codec.raw_digest(raw)
        except (OSError, ValueError):
            snap[rel] = None
    return snap


# ---------------------------------------------------------------------------
# AC-1: Task 134 Origin, Game.Core BCL Purity, and Stage-4 Type Alignment
# ---------------------------------------------------------------------------

def _verify_ac1_origin_bcl_and_stage4_types(
    root: Path,
    plan_id: str,
    diagnostics: list[dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, str]]:
    start_len = len(diagnostics)

    cat_doc = _safe_read_json(root, task_resolver.CATALOG_PATH, diagnostics)
    pol_doc = _safe_read_json(root, task_resolver.POLICY_PATH, diagnostics)
    orig_doc = _safe_read_json(root, task_resolver.ORIGINS_PATH, diagnostics)
    master_doc = _safe_read_json(root, task_resolver.TRIPLET["master"], diagnostics)

    plan_rel = f"docs/planning/b-route/plans/{plan_id}/1.json"
    binding_rel = f"docs/planning/b-route/bindings/{plan_id}/3.json"
    if isinstance(cat_doc, dict):
        for sh in cat_doc.get("scope_heads") or []:
            if not isinstance(sh, dict):
                continue
            for pref in sh.get("plan_refs") or []:
                if (
                    isinstance(pref, dict)
                    and pref.get("entity_id") == plan_id
                    and type(pref.get("path")) is str
                ):
                    plan_rel = pref["path"]
                    break
            for bref in sh.get("binding_refs") or []:
                if (
                    isinstance(bref, dict)
                    and bref.get("entity_id") == plan_id
                    and type(bref.get("path")) is str
                ):
                    binding_rel = bref["path"]
                    break

    plan_doc = _safe_read_json(root, plan_rel, diagnostics)
    binding_doc = _safe_read_json(root, binding_rel, diagnostics)

    master_tasks = (
        ((master_doc.get("master") or {}).get("tasks") or [])
        if isinstance(master_doc, dict) and isinstance(master_doc.get("master"), dict)
        else []
    )
    in_master = any(
        isinstance(t, dict) and t.get("id") == EXPECTED_PRODUCER_TASK_ID
        for t in master_tasks
    )
    orig_row = next(
        (
            r for r in ((orig_doc or {}).get("tasks") or [])
            if isinstance(r, dict) and r.get("task_id") == EXPECTED_PRODUCER_TASK_ID
        ),
        None,
    ) if isinstance(orig_doc, dict) else None
    cat_row = next(
        (
            r for r in ((cat_doc or {}).get("task_index") or [])
            if isinstance(r, dict) and r.get("task_id") == EXPECTED_PRODUCER_TASK_ID
        ),
        None,
    ) if isinstance(cat_doc, dict) else None
    b_map_row = next(
        (
            m for m in ((binding_doc or {}).get("task_mappings") or [])
            if isinstance(m, dict) and m.get("task_id") == EXPECTED_PRODUCER_TASK_ID
        ),
        None,
    ) if isinstance(binding_doc, dict) else None

    orig_plan_ids = [
        p.get("entity_id")
        for p in ((orig_row or {}).get("plan_refs") or [])
        if isinstance(p, dict) and type(p.get("entity_id")) is str
    ]
    policy_ok = (
        isinstance(pol_doc, dict)
        and pol_doc.get("schema_version") == "newrouge.b-route-policy.v1"
        and isinstance(pol_doc.get("switch_boundary"), dict)
        and (
            pol_doc["switch_boundary"].get("default_route") == "A"
            or (
                pol_doc["switch_boundary"].get("default_route") == "B"
                and type(pol_doc.get("policy_revision")) is int
                and pol_doc["policy_revision"] >= 2
            )
        )
    )
    origin_ok = (
        in_master
        and policy_ok
        and orig_row is not None
        and cat_row is not None
        and b_map_row is not None
        and plan_id in orig_plan_ids
        and orig_row.get("plan_refs") == cat_row.get("plan_refs")
        and orig_row.get("binding_refs") == cat_row.get("binding_refs")
        and "producer" in (b_map_row.get("roles") or [])
    )
    resolved_route = "B" if origin_ok else "blocked"
    if not origin_ok:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            f"task:{EXPECTED_PRODUCER_TASK_ID}",
            {"ok": True, "route": "B", "plan_id": plan_id},
            {
                "in_master": in_master,
                "policy_ok": policy_ok,
                "in_origins": orig_row is not None,
                "in_catalog": cat_row is not None,
                "in_binding": b_map_row is not None,
                "origin_plan_ids": orig_plan_ids,
            },
            task_resolver.ORIGINS_PATH,
        ))

    stage4_sem: dict[str, Any] = {}
    if isinstance(plan_doc, dict) and isinstance(binding_doc, dict):
        try:
            stage4_sem = ch4_binding.extract_stage4_semantics(plan_doc, binding_doc)
        except codec.CodecError as exc:
            diagnostics.append(exc.diagnostic.to_dict())

    expected_types = sorted({
        obj.get("expected_type")
        for obj in (binding_doc.get("implementation_objects") or [])
        if type(obj) is dict
        and EXPECTED_PRODUCER_TASK_ID in (obj.get("responsible_task_ids") or [])
        and type(obj.get("expected_type")) is str
        and obj["expected_type"].startswith("Game.Core.Services.Reward.")
    }) if isinstance(binding_doc, dict) else []

    stage4_types_expected = [
        "Game.Core.Services.Reward.RewardPresentationSnapshot",
        "Game.Core.Services.Reward.RewardProductionCommandService",
    ]
    stage4_owner_expected = "RewardProductionStateOwner"
    state_owners = sorted({
        str(meta.get("single_owner") or "")
        for meta in (stage4_sem.get("read_only_states") or [])
        if type(meta) is dict
        and EXPECTED_PRODUCER_TASK_ID in (meta.get("responsible_task_ids") or [])
        and meta.get("single_owner")
    })
    stage4_binding_ok = (
        expected_types == stage4_types_expected
        and state_owners == [stage4_owner_expected]
    )
    if not stage4_binding_ok:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            binding_rel,
            {"expected_types": stage4_types_expected, "single_owner": [stage4_owner_expected]},
            {"expected_types": expected_types, "single_owner": state_owners},
            binding_rel,
        ))

    # Check Game.Core/Game.Core.csproj XML for zero Godot and zero third-party packages.
    csproj_text = _safe_read_text(root, CORE_CSPROJ_PATH, diagnostics)
    csproj_bcl_only = False
    package_refs: list[str] = []
    godot_in_csproj = False
    if csproj_text is not None:
        try:
            xml_root = ET.fromstring(csproj_text)
            for elem in xml_root.iter():
                tag = elem.tag.rsplit("}", 1)[-1]
                if tag == "PackageReference":
                    package_refs.append(elem.attrib.get("Include", ""))
            godot_in_csproj = "godot" in csproj_text.lower()
            csproj_bcl_only = (not godot_in_csproj) and (len(package_refs) == 0)
        except ET.ParseError as exc:
            diagnostics.append(_diag(
                codec.ReasonCode.INVALID_JSON,
                codec.Stage.CONTENT,
                CORE_CSPROJ_PATH,
                "valid XML Game.Core.csproj",
                str(exc)[:200],
                CORE_CSPROJ_PATH,
            ))
    if not csproj_bcl_only:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            CORE_CSPROJ_PATH,
            {"godot_referenced": False, "package_references": []},
            {"godot_referenced": godot_in_csproj, "package_references": package_refs},
            CORE_CSPROJ_PATH,
        ))

    # Walk all Game.Core/**/*.cs with no_reparse and confirm zero Godot.* references.
    core_cs_files = _walk_cs_files_no_reparse(root, "Game.Core", diagnostics)
    godot_violations: list[str] = []
    for rel_cs, cs_text in core_cs_files:
        stripped = _strip_cs_comments(cs_text)
        if _GODOT_USING_RE.search(stripped) or _GODOT_SYMBOL_RE.search(stripped):
            godot_violations.append(rel_cs)
    if godot_violations:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "Game.Core",
            "zero Godot.* references in Game.Core/**/*.cs",
            godot_violations,
            godot_violations[0],
        ))

    # Verify the three Story 5.4 C# service files exist and declare expected namespace/types.
    loaded_sources: dict[str, str] = {}
    expected_decls = {
        REWARD_STATE_OWNER_PATH: "class RewardProductionStateOwner",
        REWARD_SNAPSHOT_PATH: "class RewardPresentationSnapshot",
        REWARD_COMMAND_SERVICE_PATH: "class RewardProductionCommandService",
    }
    type_matches: dict[str, bool] = {}
    for rel_path, decl_token in expected_decls.items():
        text = _safe_read_text(root, rel_path, diagnostics)
        if text is None:
            type_matches[rel_path] = False
            continue
        loaded_sources[rel_path] = text
        stripped_text = _strip_cs_comments(text)
        ns_ok = "namespace Game.Core.Services.Reward;" in stripped_text
        decl_ok = decl_token in stripped_text
        type_matches[rel_path] = ns_ok and decl_ok
        if not type_matches[rel_path]:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                rel_path,
                {"namespace": "Game.Core.Services.Reward", "declaration": decl_token},
                {"namespace_ok": ns_ok, "declaration_ok": decl_ok},
                rel_path,
            ))

    ac1 = {
        "ok": len(diagnostics) == start_len,
        "task_id": EXPECTED_PRODUCER_TASK_ID,
        "route": resolved_route,
        "plan_id": plan_id,
        "stage4_expected_types": expected_types,
        "stage4_single_owner": state_owners,
        "csproj_bcl_only": csproj_bcl_only,
        "game_core_cs_count": len(core_cs_files),
        "godot_violations": godot_violations,
        "service_type_matches": type_matches,
    }
    return ac1, loaded_sources


# ---------------------------------------------------------------------------
# AC-2: Immutable Read-Only Snapshot & Controlled Production Commands
# ---------------------------------------------------------------------------

def _verify_ac2_readonly_state_and_commands(
    sources: dict[str, str],
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    start_len = len(diagnostics)

    snapshot_src = _strip_cs_comments(sources.get(REWARD_SNAPSHOT_PATH, ""))
    owner_src = _strip_cs_comments(sources.get(REWARD_STATE_OWNER_PATH, ""))
    cmd_src = _strip_cs_comments(sources.get(REWARD_COMMAND_SERVICE_PATH, ""))

    uses_readonly_collection = (
        ("ReadOnlyCollection" in snapshot_src or "Array.AsReadOnly" in snapshot_src)
        and "Array.AsReadOnly" in snapshot_src
    )
    mutable_snapshot_props = _PUBLIC_MUTABLE_PROP_RE.findall(snapshot_src)
    public_snapshot_setters = _PUBLIC_SETTER_RE.findall(snapshot_src)
    snapshot_immutable_ok = (
        uses_readonly_collection
        and len(mutable_snapshot_props) == 0
        and len(public_snapshot_setters) == 0
    )
    if not snapshot_immutable_ok:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            REWARD_SNAPSHOT_PATH,
            {
                "uses_readonly_collection": True,
                "mutable_props": 0,
                "public_setters": 0,
            },
            {
                "uses_readonly_collection": uses_readonly_collection,
                "mutable_props": len(mutable_snapshot_props),
                "public_setters": len(public_snapshot_setters),
            },
            REWARD_SNAPSHOT_PATH,
        ))

    for_test_hits: list[str] = []
    cancel_hits: list[str] = []
    for rel_path, src_text in (
        (REWARD_SNAPSHOT_PATH, snapshot_src),
        (REWARD_STATE_OWNER_PATH, owner_src),
        (REWARD_COMMAND_SERVICE_PATH, cmd_src),
    ):
        if _PUBLIC_FOR_TEST_RE.search(src_text):
            for_test_hits.append(rel_path)
        if _PUBLIC_CANCEL_RE.search(src_text):
            cancel_hits.append(rel_path)
    if for_test_hits:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "public_for_test_backdoor",
            "zero public *ForTest methods on production reward services",
            for_test_hits,
            for_test_hits[0],
        ))
    if cancel_hits:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "destructive_cancel_command",
            "zero public Cancel* methods on production reward services",
            cancel_hits,
            cancel_hits[0],
        ))

    missing_cmd_methods = [
        m for m in REQUIRED_COMMAND_METHODS
        if not re.search(rf"\bpublic\s+[^;{{\n]*\b{re.escape(m)}\s*\(", cmd_src)
    ]
    missing_owner_methods = [
        m for m in REQUIRED_OWNER_READONLY_METHODS
        if not re.search(rf"\bpublic\s+[^;{{\n]*\b{re.escape(m)}\s*\(", owner_src)
    ]
    if missing_cmd_methods:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            REWARD_COMMAND_SERVICE_PATH,
            list(REQUIRED_COMMAND_METHODS),
            missing_cmd_methods,
            REWARD_COMMAND_SERVICE_PATH,
        ))
    if missing_owner_methods:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            REWARD_STATE_OWNER_PATH,
            list(REQUIRED_OWNER_READONLY_METHODS),
            missing_owner_methods,
            REWARD_STATE_OWNER_PATH,
        ))

    return {
        "ok": len(diagnostics) == start_len,
        "uses_readonly_collection": uses_readonly_collection,
        "mutable_snapshot_prop_count": len(mutable_snapshot_props),
        "public_snapshot_setter_count": len(public_snapshot_setters),
        "public_for_test_hits": for_test_hits,
        "public_cancel_hits": cancel_hits,
        "missing_command_methods": missing_cmd_methods,
        "missing_owner_methods": missing_owner_methods,
    }


# ---------------------------------------------------------------------------
# AC-3: M1 Contract Reuse & Zero Gratuitous DTOs under Game.Core/Contracts
# ---------------------------------------------------------------------------

def _verify_ac3_m1_contracts_preserved(
    root: Path,
    baseline_digests: dict[str, str],
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    start_len = len(diagnostics)

    contract_mismatches: list[dict[str, Any]] = []
    for rel in (*M1_PRESERVED_CONTRACTS, OVERLAY_CONTRACTS_PATH):
        expected_dg = baseline_digests.get(rel)
        if not expected_dg:
            contract_mismatches.append({"path": rel, "error": "missing_in_baseline"})
            continue
        try:
            raw = _safe_read_bytes(root, rel, allow_logs=False)
            actual_dg = _normalized_text_digest(raw)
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
        diagnostics.append(_diag(
            codec.ReasonCode.DIGEST_MISMATCH,
            codec.Stage.CONTENT,
            "m1_contracts_preserved",
            "all 11 M1 reward/save contracts and 08-Contracts-M1.md unchanged from Story 5.1 baseline",
            contract_mismatches,
            contract_mismatches[0]["path"],
        ))

    # Detect gratuitous new .cs files in Offers/, *Reward*.cs in Events/, or unreviewed reward command DTOs in Contracts/.
    contract_cs_files = _walk_cs_files_no_reparse(root, "Game.Core/Contracts", diagnostics)
    unexpected_contract_files: list[str] = []
    for rel_cs, cs_text in contract_cs_files:
        name = Path(rel_cs).name
        if rel_cs.startswith("Game.Core/Contracts/Offers/") and name not in EXPECTED_OFFER_CONTRACT_FILES:
            unexpected_contract_files.append(rel_cs)
            continue
        if (
            rel_cs.startswith("Game.Core/Contracts/Events/")
            and "reward" in name.lower()
            and name not in EXPECTED_REWARD_EVENT_CONTRACT_FILES
        ):
            unexpected_contract_files.append(rel_cs)
            continue
        if rel_cs.startswith("Game.Core/Contracts/Reward/"):
            unexpected_contract_files.append(rel_cs)
            continue
        if _GRATUITOUS_CONTRACT_RE.search(_strip_cs_comments(cs_text)):
            unexpected_contract_files.append(rel_cs)

    if unexpected_contract_files:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "Game.Core/Contracts",
            "zero gratuitous new reward/offer DTOs under Game.Core/Contracts/**",
            unexpected_contract_files,
            unexpected_contract_files[0],
        ))

    return {
        "ok": len(diagnostics) == start_len,
        "verified_m1_contracts_count": len(M1_PRESERVED_CONTRACTS),
        "contract_mismatches": contract_mismatches,
        "unexpected_contract_files": unexpected_contract_files,
    }


# ---------------------------------------------------------------------------
# AC-4: xUnit Coverage, Strict Naming, Preserved Tests & Optional Dotnet Summary
# ---------------------------------------------------------------------------

def _verify_ac4_tests_and_summary(
    root: Path,
    dotnet_summary_rel: str | None,
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    start_len = len(diagnostics)

    test_src = _safe_read_text(root, REWARD_CORE_TESTS_PATH, diagnostics)
    fact_methods: list[str] = []
    naming_violations: list[str] = []
    if test_src is not None:
        fact_methods = _FACT_METHOD_RE.findall(test_src)
        naming_violations = [m for m in fact_methods if not _STRICT_SHOULD_WHEN_RE.fullmatch(m)]
        if len(fact_methods) < 14:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                REWARD_CORE_TESTS_PATH,
                "at least 14 [Fact] test methods",
                len(fact_methods),
                REWARD_CORE_TESTS_PATH,
            ))
        if naming_violations:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                REWARD_CORE_TESTS_PATH,
                "all [Fact] methods match ^Should[A-Z][a-zA-Z0-9]*_When[A-Z][a-zA-Z0-9]*$",
                naming_violations,
                REWARD_CORE_TESTS_PATH,
            ))

    missing_preserved_tests: list[str] = []
    for rel_test in PRESERVED_STABLE_TESTS:
        try:
            target = _safe_path(root, rel_test, allow_logs=False)
            if not target.is_file():
                missing_preserved_tests.append(rel_test)
        except (OSError, ValueError):
            missing_preserved_tests.append(rel_test)
    if missing_preserved_tests:
        diagnostics.append(_diag(
            codec.ReasonCode.FILE_NOT_FOUND,
            codec.Stage.PATH,
            "preserved_stable_tests",
            list(PRESERVED_STABLE_TESTS),
            missing_preserved_tests,
            missing_preserved_tests[0],
        ))

    dotnet_summary_info: dict[str, Any] | None = None
    if dotnet_summary_rel is not None:
        norm_rel = _validate_logs_input_path(root, dotnet_summary_rel, "dotnet_summary")
        summary_doc = _safe_read_json(root, norm_rel, diagnostics, allow_logs=True)
        if isinstance(summary_doc, dict):
            exit_code = summary_doc.get("exit_code")
            failed = summary_doc.get("failed")
            skipped = summary_doc.get("skipped")
            passed = summary_doc.get("passed")
            summary_ok = (
                type(exit_code) is int and exit_code == 0
                and type(failed) is int and failed == 0
                and type(skipped) is int and skipped == 0
                and type(passed) is int and passed >= 14
            )
            dotnet_summary_info = {
                "path": norm_rel,
                "ok": summary_ok,
                "exit_code": exit_code,
                "passed": passed,
                "failed": failed,
                "skipped": skipped,
            }
            if not summary_ok:
                diagnostics.append(_diag(
                    codec.ReasonCode.CONFLICT,
                    codec.Stage.CONTENT,
                    norm_rel,
                    {"exit_code": 0, "failed": 0, "skipped": 0, "passed_min": 14},
                    dotnet_summary_info,
                    norm_rel,
                ))

    return {
        "ok": len(diagnostics) == start_len,
        "new_test_file": REWARD_CORE_TESTS_PATH,
        "fact_count": len(fact_methods),
        "strict_naming_violations": naming_violations,
        "preserved_stable_tests_count": len(PRESERVED_STABLE_TESTS) - len(missing_preserved_tests),
        "missing_preserved_tests": missing_preserved_tests,
        "dotnet_summary": dotnet_summary_info,
    }


# ---------------------------------------------------------------------------
# AC-5: Local Handoff Boundaries, Story 5.5 Untouched, Knowledge Unchanged
# ---------------------------------------------------------------------------

def _verify_ac5_handoff_boundaries(
    root: Path,
    baseline_digests: dict[str, str],
    before_knowledge: dict[str, str | None],
    diagnostics: list[dict[str, Any]],
) -> dict[str, Any]:
    start_len = len(diagnostics)

    thin_adapter_present = False
    try:
        adapter_target = _safe_path(root, STORY_55_THIN_ADAPTER_PATH, allow_logs=False)
        if os.path.lexists(adapter_target):
            raw_adapter = _safe_read_bytes(root, STORY_55_THIN_ADAPTER_PATH, allow_logs=False)
            adapter_text = raw_adapter.decode("utf-8", errors="strict")
            stripped_adapter = _strip_cs_comments(adapter_text)
            if _THIN_ADAPTER_CLASS_RE.search(stripped_adapter):
                thin_adapter_present = True
            else:
                diagnostics.append(_diag(
                    codec.ReasonCode.CONFLICT,
                    codec.Stage.CONTENT,
                    STORY_55_THIN_ADAPTER_PATH,
                    "class RewardSceneThinAdapter declaration outside comments",
                    "missing class RewardSceneThinAdapter declaration",
                    STORY_55_THIN_ADAPTER_PATH,
                ))
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        diagnostics.append(_diag(
            _classify_read_exc(exc),
            codec.Stage.PATH,
            STORY_55_THIN_ADAPTER_PATH,
            "absent or readable non-reparse UTF-8 RewardSceneThinAdapter.cs",
            str(exc)[:200],
            STORY_55_THIN_ADAPTER_PATH,
        ))

    story55_mismatches: list[dict[str, Any]] = []
    if not thin_adapter_present:
        for rel in STORY_55_UNTOUCHED_FILES:
            expected_dg = baseline_digests.get(rel)
            if not expected_dg:
                story55_mismatches.append({"path": rel, "error": "missing_in_baseline"})
                continue
            try:
                raw = _safe_read_bytes(root, rel, allow_logs=False)
                actual_dg = _normalized_text_digest(raw)
            except (OSError, ValueError, UnicodeDecodeError) as exc:
                story55_mismatches.append({"path": rel, "error": str(exc)[:160]})
                continue
            if actual_dg != expected_dg:
                story55_mismatches.append({
                    "path": rel,
                    "expected": expected_dg,
                    "actual": actual_dg,
                })

        if story55_mismatches:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                "story_5_5_untouched_boundary",
                "Reward.tscn, RewardScene.gd, and Main.gd must remain untouched during Story 5.4",
                story55_mismatches,
                story55_mismatches[0]["path"],
            ))
    else:
        for rel in STORY_55_UNTOUCHED_FILES:
            try:
                raw = _safe_read_bytes(root, rel, allow_logs=False)
                raw.decode("utf-8", errors="strict")
            except (OSError, ValueError, UnicodeDecodeError) as exc:
                story55_mismatches.append({"path": rel, "error": str(exc)[:160]})

        if story55_mismatches:
            diagnostics.append(_diag(
                codec.ReasonCode.CONFLICT,
                codec.Stage.CONTENT,
                "story_5_5_scene_scripts_utf8",
                "Reward.tscn, RewardScene.gd, and Main.gd must remain readable non-reparse UTF-8 in Story 5.5+ mode",
                story55_mismatches,
                story55_mismatches[0]["path"],
            ))

    after_knowledge = _snapshot_knowledge_pointers(root)
    knowledge_unchanged = before_knowledge == after_knowledge
    if not knowledge_unchanged:
        diagnostics.append(_diag(
            codec.ReasonCode.CONFLICT,
            codec.Stage.CONTENT,
            "knowledge_pointers",
            before_knowledge,
            after_knowledge,
            None,
        ))

    adapter_obligation = {
        "id": "ADP-REWARD-THIN-SCENE",
        "task_id": EXPECTED_CONSUMER_TASK_ID,
        "story": "5-5",
        "status": "implemented_downstream" if thin_adapter_present else "pending_downstream",
        "owner": "Game.Godot.Scripts.Reward.RewardSceneThinAdapter",
    }
    manual_obligation = {
        "id": "manual:reward-visual-and-feel-signoff",
        "task_id": EXPECTED_CONSUMER_TASK_ID,
        "story": "5-7",
        "status": "pending_manual_signoff",
        "owner": "human_qa",
    }
    if thin_adapter_present:
        handoff_mode = "story_5_5_plus_adapter_present"
        implemented_downstream_obligations = [adapter_obligation]
        pending_downstream_obligations = [manual_obligation]
    else:
        handoff_mode = "story_5_4_pre_adapter"
        implemented_downstream_obligations = []
        pending_downstream_obligations = [adapter_obligation, manual_obligation]

    return {
        "ok": len(diagnostics) == start_len,
        "handoff_mode": handoff_mode,
        "story_5_5_thin_adapter_path": STORY_55_THIN_ADAPTER_PATH,
        "story_5_5_thin_adapter_present": thin_adapter_present,
        "story_5_5_untouched_files": list(STORY_55_UNTOUCHED_FILES),
        "story_5_5_mismatches": story55_mismatches,
        "knowledge_pointers_unchanged": knowledge_unchanged,
        "implemented_downstream_obligations": implemented_downstream_obligations,
        "pending_downstream_obligations": pending_downstream_obligations,
        "local_command_scope_only": True,
        "runtime_verified": False,
        "flow_completed": False,
        "default_b_enabled": False,
    }


# ---------------------------------------------------------------------------
# Public Entrypoints & Report Helpers
# ---------------------------------------------------------------------------

def _validate_logs_input_path(root: Path, rel: Any, name: str) -> str:
    if type(rel) is not str or not rel.strip() or rel != rel.strip():
        raise codec.CodecError(codec.Diagnostic(
            codec.ReasonCode.INVALID_ARGUMENT,
            codec.Stage.PATH,
            name,
            "nonempty repository-relative logs/**/*.json path",
            rel,
            None,
        ))
    norm = rel.replace("\\", "/")
    if not (norm.startswith("logs/") and norm.endswith(".json")):
        raise codec.CodecError(codec.Diagnostic(
            codec.ReasonCode.UNSAFE_PATH,
            codec.Stage.PATH,
            name,
            "repository-relative logs/**/*.json path",
            rel,
            None,
        ))
    target = _safe_path(root, norm, allow_logs=True)
    if not target.is_file():
        raise codec.CodecError(codec.Diagnostic(
            codec.ReasonCode.FILE_NOT_FOUND,
            codec.Stage.PATH,
            norm,
            "existing dotnet summary JSON under logs/**",
            "missing",
            norm,
        ))
    return norm


def validate_core_report_path(root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Validate non-reserved logs/**/*.json report path with ancestor no_reparse and no overwrite."""
    return alignment.validate_alignment_report_path(root, report_rel)


def write_core_report(root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Atomically write an exclusive JSON report under non-reserved logs/**/*.json."""
    return alignment.write_alignment_report(root, report_rel, payload)


def verify_reward_core_commands(
    root: Path | str,
    *,
    plan_id: str = DEFAULT_PLAN_ID,
    dotnet_summary: str | None = None,
) -> dict[str, Any]:
    """Execute fast read-only Story 5.4 verification covering AC-1 through AC-5."""
    root_resolved = observability._validate_root(root)
    pl_id = validate_id_arg(plan_id, "plan_id")
    diagnostics: list[dict[str, Any]] = []

    before_knowledge = _snapshot_knowledge_pointers(root_resolved)
    baseline_doc = _safe_read_json(root_resolved, REWARD_SCOPE_BASELINE_PATH, diagnostics)
    baseline_digests: dict[str, str] = {}
    if isinstance(baseline_doc, dict):
        rgm = baseline_doc.get("reuse_gap_map")
        if isinstance(rgm, dict) and isinstance(rgm.get("tracked_file_digests"), list):
            for entry in rgm["tracked_file_digests"]:
                if isinstance(entry, dict) and isinstance(entry.get("path"), str) and isinstance(entry.get("normalized_digest"), str):
                    baseline_digests[entry["path"]] = entry["normalized_digest"]

    ac1, sources = _verify_ac1_origin_bcl_and_stage4_types(root_resolved, pl_id, diagnostics)
    ac2 = _verify_ac2_readonly_state_and_commands(sources, diagnostics)
    ac3 = _verify_ac3_m1_contracts_preserved(root_resolved, baseline_digests, diagnostics)
    ac4 = _verify_ac4_tests_and_summary(root_resolved, dotnet_summary, diagnostics)
    ac5 = _verify_ac5_handoff_boundaries(root_resolved, baseline_digests, before_knowledge, diagnostics)

    ok = len(diagnostics) == 0
    invariants_out = {
        "core_commands_verified": bool(ok),
        **INVARIANTS,
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "story_key": STORY_KEY_ID,
        "ok": ok,
        "status": "passed" if ok else "blocked",
        "reason_code": None if ok else diagnostics[0]["reason_code"],
        "captured_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "plan_id": pl_id,
        "producer_task_id": EXPECTED_PRODUCER_TASK_ID,
        "consumer_task_id": EXPECTED_CONSUMER_TASK_ID,
        "flow_id": EXPECTED_FLOW_ID,
        "logical_flow_key": EXPECTED_LOGICAL_FLOW_KEY,
        "ac1_task134_origin_bcl_purity_and_stage4_types": ac1,
        "ac2_immutable_readonly_state_and_controlled_commands": ac2,
        "ac3_m1_contract_reuse_and_no_gratuitous_dtos": ac3,
        "ac4_xunit_coverage_and_stable_tests_preserved": ac4,
        "ac5_local_handoff_boundaries_and_story55_untouched": ac5,
        "diagnostics": diagnostics,
        **invariants_out,
        "invariants": dict(invariants_out),
    }
