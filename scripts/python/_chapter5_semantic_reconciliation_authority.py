"""Evaluate task authority, explicit reviews, and fingerprints."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _review_decisions_by_ref(decisions):
    raw = decisions.get("authority_decisions", [])
    if not isinstance(raw, list):
        raw = []
    by_ref: dict[str, dict[str, Any]] = {}
    ambiguous_refs: set[str] = set()
    for row in raw:
        if not isinstance(row, dict):
            continue
        ref = str(row.get("authority_ref") or "").strip()
        if not ref:
            continue
        normalized = {
            "status": str(row.get("status") or "").strip(),
            "rationale": str(row.get("rationale") or "").strip(),
        }
        if ref in by_ref and by_ref[ref] != normalized:
            ambiguous_refs.add(ref)
        else:
            by_ref[ref] = normalized
    return by_ref, ambiguous_refs


def build_task_authority_scope(m, root: Path, task: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Bind Chapter 5 task reconciliation to real Chapter 4/ADR/Contract authority bytes."""
    errors: list[str] = []
    overlays: list[dict[str, Any]] = []
    contracts: list[dict[str, Any]] = []
    adrs: dict[str, dict[str, Any]] = {}

    for value in task.get("overlay_refs", []):
        rel = str(value or "").replace("\\", "/").strip()
        if not rel:
            continue
        path = root / rel
        if not path.is_file():
            errors.append(f"overlay_missing:{rel}")
            continue
        text = path.read_text(encoding="utf-8")
        overlays.append({
            "ref": rel,
            "sha256": "sha256:" + m._sha_text(text),
        })
        for token in sorted(set(m.re.findall(r"\bADR-\d{3,5}\b", text, m.re.IGNORECASE))):
            canonical = token.upper()
            matches = sorted((root / "docs/adr").glob(canonical + "*.md"))
            if not matches:
                errors.append(f"adr_missing:{canonical}")
                continue
            adr_path = matches[0]
            adr_text = adr_path.read_text(encoding="utf-8")
            rel_adr = adr_path.relative_to(root).as_posix()
            adrs[canonical] = {
                "ref": canonical,
                "path": rel_adr,
                "sha256": "sha256:" + m._sha_text(adr_text),
            }

    for contract_ref in task.get("contract_refs", []):
        token = str(contract_ref or "").strip()
        if not token:
            continue
        binding = m.resolve_contract(root, token)
        if binding is None:
            errors.append(f"contract_missing:{token}")
        else:
            contracts.append(binding)

    return {
        "overlays": overlays,
        "contracts": contracts,
        "adrs": [adrs[key] for key in sorted(adrs)],
    }, sorted(set(errors))


def augment_authority_scope_from_acceptance_links(
    m,
    root: Path,
    authority_scope: dict[str, Any],
    decisions: dict[str, Any],
) -> dict[str, Any]:
    scope = {
        "overlays": list(authority_scope.get("overlays", [])),
        "contracts": list(authority_scope.get("contracts", [])),
        "adrs": list(authority_scope.get("adrs", [])),
    }
    existing = {
        str(item.get("ref") or "")
        for kind in ("contracts", "adrs")
        for item in scope.get(kind, [])
        if isinstance(item, dict)
    }
    refs: set[str] = set()
    for row in decisions.get("acceptance_links", []) if isinstance(decisions.get("acceptance_links"), list) else []:
        if isinstance(row, dict):
            refs.update(str(value).strip().replace("\\", "/") for value in row.get("authority_refs", []) if str(value).strip())

    for value in sorted(refs - existing):
        if m.re.fullmatch(r"ADR-\d{3,5}", value, m.re.IGNORECASE):
            matches = sorted((root / "docs/adr").glob(value.upper() + "*.md"))
            if matches:
                path = matches[0]
                text = path.read_text(encoding="utf-8")
                scope["adrs"].append({
                    "ref": value.upper(),
                    "path": path.relative_to(root).as_posix(),
                    "sha256": "sha256:" + m._sha_text(text),
                })
            continue
        direct = root / value
        if value.startswith("docs/adr/") and direct.is_file():
            text = direct.read_text(encoding="utf-8")
            scope["adrs"].append({
                "ref": value,
                "path": value,
                "sha256": "sha256:" + m._sha_text(text),
            })
            continue
        binding = m.resolve_contract(root, value)
        if binding is not None:
            scope["contracts"].append(binding)
    scope["contracts"] = sorted(scope["contracts"], key=lambda row: (str(row.get("ref") or ""), str(row.get("path") or "")))
    scope["adrs"] = sorted(scope["adrs"], key=lambda row: (str(row.get("ref") or ""), str(row.get("path") or "")))
    return scope


def resolve_acceptance_authority_ref(
    m,
    root: Path,
    authority: str,
    authority_scope: dict[str, Any],
) -> tuple[str | None, str | None]:
    value = str(authority or "").strip().replace("\\", "/")
    if not value:
        return None, None
    for item in authority_scope.get("contracts", []):
        if value in {str(item.get("ref") or ""), str(item.get("path") or "")}:
            return "contract", str(item.get("ref") or value)
    for item in authority_scope.get("adrs", []):
        if value in {str(item.get("ref") or ""), str(item.get("path") or "")}:
            return "adr", str(item.get("ref") or value)

    direct = root / value
    if direct.is_file() and value.startswith("docs/adr/"):
        return "adr", value
    if direct.is_file() and value.startswith("Game.Core/Contracts/"):
        return "contract", value

    if m.re.fullmatch(r"ADR-\d{3,5}", value, m.re.IGNORECASE):
        matches = sorted((root / "docs/adr").glob(value.upper() + "*.md"))
        if matches:
            return "adr", value.upper()
    return None, None


def _all_task_sinks(m, rows: list[dict[str, Any]]) -> dict[str, set[str]]:
    sinks: dict[str, set[str]] = {}
    for item in rows:
        row = item["row"]
        for rid in row.get("semantic_refs", row.get("requirement_ids", [])):
            sinks.setdefault(str(rid), set()).add(item["task_id"])
    return sinks


def _decision_by_id(m, decisions: dict[str, Any], key: str, id_field: str) -> dict[str, dict[str, Any]]:
    values = decisions.get(key, [])
    if not isinstance(values, list):
        return {}
    return {
        str(row.get(id_field) or ""): row
        for row in values
        if isinstance(row, dict) and str(row.get(id_field) or "").strip()
    }


def _parse_acceptance_test_refs(m, text: str) -> list[str]:
    match = m.REFS_RE.search(str(text or "").strip())
    if not match:
        return []
    return sorted({
        value.strip().replace("\\", "/")
        for value in m.re.split(r"[,;]", match.group(1))
        if value.strip()
    })


def _task_semantic_surface(m, task: dict[str, Any]) -> dict[str, Any]:
    return {
        "task_id": str(task.get("task_id") or ""),
        "semantic_refs": list(task.get("semantic_refs") or []),
        "capability_refs": list(task.get("capability_refs") or []),
        "depends_on": list(task.get("depends_on") or []),
        "unresolved_dependencies": list(task.get("unresolved_dependencies") or []),
        "dependency_identity_errors": list(task.get("dependency_identity_errors") or []),
        "acceptance": list(task.get("acceptance") or []),
        "implementation_overlap_candidates": list(task.get("implementation_overlap_candidates") or []),
        "overlay_refs": list(task.get("overlay_refs") or []),
        "contract_refs": list(task.get("contract_refs") or []),
    }


def _extraction_b_content_digest(m, snapshot: dict[str, Any]) -> str:
    """Hash the semantic Extraction B content while ignoring generation timestamp noise."""
    payload = {
        "schema_version": snapshot.get("schema_version"),
        "status": snapshot.get("status"),
        "source_revision": snapshot.get("source_revision"),
        "extraction_b_snapshot_id": snapshot.get("extraction_b_snapshot_id"),
        "cache_key": snapshot.get("cache_key"),
        "source_scope": snapshot.get("source_scope", []),
        "source_scope_errors": snapshot.get("source_scope_errors", []),
        "source_accounting": snapshot.get("source_accounting", []),
        "semantic_inventory": snapshot.get("semantic_inventory", []),
        "errors": snapshot.get("errors", []),
    }
    return "sha256:" + m._canonical_sha(payload)


def build_chapter5_input_fingerprint(
    m,
    root: Path,
    *,
    manifest_path: Path,
    ledger_path: Path,
    snapshot: dict[str, Any],
    semantics_path: Path,
    task: dict[str, Any],
    authority_scope: dict[str, Any],
    authority_reconciliation: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    payload = {
        "source_manifest_sha": "sha256:" + m._sha_file(manifest_path) if manifest_path.is_file() else None,
        "source_block_ledger_sha": "sha256:" + m._sha_file(ledger_path) if ledger_path.is_file() else None,
        "extraction_b_snapshot_id": snapshot.get("extraction_b_snapshot_id"),
        "extraction_b_cache_key": snapshot.get("cache_key"),
        "extraction_b_content_sha256": m._extraction_b_content_digest(snapshot),
        "semantic_requirements_sha": "sha256:" + m._sha_file(semantics_path) if semantics_path.is_file() else None,
        "task_semantic_surface": m._task_semantic_surface(task),
        "authority_scope": authority_scope,
        "authority_reconciliation": list(authority_reconciliation or []),
    }
    return {
        "schema_version": "newrouge.chapter5-input-fingerprint.v1",
        "payload": payload,
        "sha256": "sha256:" + m._canonical_sha(payload),
    }


def _authority_decisions(
    m,
    decisions: dict[str, Any],
    authority_scope: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    by_ref, ambiguous_refs = _review_decisions_by_ref(decisions)
    reviews: list[dict[str, Any]] = []
    # Never let array order resolve competing reviews, even outside the inferred scope.
    findings: list[dict[str, Any]] = [
        {
            "finding_type": "authority",
            "status": "needs_human_decision",
            "authority_ref": ref,
            "reason_code": "conflicting_authority_decisions",
            "reason": "Multiple authority reviews disagree; submit one resolved status and rationale.",
            "priority": "P1",
            "action": "resolve_duplicate_authority_reviews",
        }
        for ref in sorted(ambiguous_refs)
    ]
    required = []
    for kind in ("contracts", "adrs"):
        for item in authority_scope.get(kind, []):
            if isinstance(item, dict) and str(item.get("ref") or "").strip():
                required.append((kind[:-1] if kind.endswith("s") else kind, item))
    for authority_type, item in required:
        ref = str(item.get("ref") or "")
        decision = by_ref.get(ref, {})
        status = str(decision.get("status") or "").strip()
        rationale = str(decision.get("rationale") or "").strip()
        if ref in ambiguous_refs:
            status = "needs_human_decision"
            rationale = "Conflicting duplicate authority reviews require explicit resolution."
        if status not in m.ALLOWED_AUTHORITY_STATUS or not rationale:
            status = "needs_human_decision"
        review = {
            "authority_type": authority_type,
            "authority_ref": ref,
            "authority_sha256": item.get("sha256"),
            "status": status,
            "rationale": rationale,
        }
        reviews.append(review)
        if status == "conflict":
            findings.append({
                "finding_type": "authority",
                "status": "conflict_with_adr",
                "authority_type": authority_type,
                "authority_ref": ref,
                "authority_sha256": item.get("sha256"),
                "reason": rationale,
                "action": "route_to_chapter5_or_source_owner",
            })
        elif status == "needs_human_decision":
            findings.append({
                "finding_type": "authority",
                "status": "needs_human_decision",
                "authority_type": authority_type,
                "authority_ref": ref,
                "authority_sha256": item.get("sha256"),
                "reason": "authority compatibility has not been explicitly reviewed",
                "priority": "P1",
                "action": "review_authority_compatibility",
            })
    return reviews, findings
