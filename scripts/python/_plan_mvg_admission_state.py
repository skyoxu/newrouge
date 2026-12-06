"""Admission state, repair routing, checkpoint restoration, and selection identity."""

from __future__ import annotations

import re
from copy import deepcopy
from pathlib import Path
from typing import Any

from _plan_mvg_runtime import pm


def segment_route_validation_issues(error: BaseException | str) -> list[dict[str, str]]:
    """Convert a terminal segment routing error into candidate-local issues."""
    text = str(error or "").strip()
    marker = "identity invalid:"
    payload = text.split(marker, 1)[1].strip() if marker in text else text
    issues: list[dict[str, str]] = []
    for code in (part.strip() for part in payload.split(";")):
        if not code or not code.startswith("segment_"):
            continue
        section = "segment.flows" if "flow" in code else "segment"
        issues.append({"code": code, "path": section, "detail": code})
    return issues


def _flow_request_ids(request: dict[str, Any]) -> set[str]:
    if request.get("section") == "flows":
        return {str(request.get("scope_id") or "")}
    return {str(value) for value in request.get("flow_scope_ids", []) if str(value).strip()}


def requirement_route_repair_id(issue: dict[str, Any]) -> str:
    """Reassign ownership only when the review explicitly requests that repair."""
    code = str(issue.get("code") or "")
    if code.startswith("routing_reassign:"):
        return code.rsplit(":", 1)[-1]
    if (code.startswith("semantic_review_blocked:requirement_reviews:")
            and issue.get("repair_action") == "reassign_route"):
        return code.rsplit(":", 1)[-1]
    return ""


def route_candidate_repair_requests(requests: list[dict[str, Any]], issue: dict[str, Any],
                                    proposal: dict[str, Any] | None) -> set[int]:
    """Select only proposal sections that can repair one identified hard issue."""
    code = str(issue.get("code") or "")
    if not code:
        return set(range(1, len(requests) + 1))

    requirement_id = ""
    flow_id = ""
    if code.startswith("semantic_review_blocked:requirement_reviews:"):
        requirement_id = code.rsplit(":", 1)[-1]
    elif code.startswith("semantic_review_blocked:flow_reviews:"):
        flow_id = code.rsplit(":", 1)[-1]
    elif code.startswith(("coverage_", "semantic_review_accounting_")):
        requirement_id = code.rsplit(":", 1)[-1]
    elif code.startswith("segment_flow_change_review_missing:"):
        flow_id = code.split(":", 1)[1]
    elif code.startswith(("flow_requirement_multiple_routes:",
                          "segment_flow_requirement_multiple_routes:")):
        requirement_id = code.rsplit(":", 1)[-1]
    elif "flow" in code and ":" in code:
        suffix = code.rsplit(":", 1)[-1]
        known_flows = {
            str(row.get("id"))
            for row in ((proposal or {}).get("manifest_candidate") or {}).get("flows", [])
            if isinstance(row, dict)
        }
        if suffix in known_flows:
            flow_id = suffix
    if not requirement_id and not flow_id:
        return set(range(1, len(requests) + 1))

    flows = [row for row in (((proposal or {}).get("manifest_candidate") or {}).get("flows", []))
             if isinstance(row, dict)]
    flow_ids: set[str] = set()
    if requirement_id:
        matching = [row for row in flows if requirement_id in {
            str(value) for value in row.get("requirement_ids", [])
        }]
        if len(matching) == 1:
            flow_id = str(matching[0].get("id") or "")
        elif len(matching) > 1 and not flow_id:
            flow_ids = {str(row.get("id") or "") for row in matching}
        else:
            flow_ids = set()
    else:
        flow_ids = set()
    if flow_id:
        flow_ids.add(flow_id)

    routed: set[int] = set()
    for index, request in enumerate(requests, start=1):
        section = str(request.get("section") or "")
        request_requirements = {str(value) for value in request.get("requirement_ids", [])}
        request_flows = pm._flow_request_ids(request)
        if requirement_id and section == "coverage" and requirement_id in request_requirements:
            routed.add(index)
        if flow_ids and request_flows.intersection(flow_ids):
            if section in {"flows", "entrypoints", "tests"}:
                routed.add(index)
            elif section == "coverage" and requirement_id:
                if requirement_id in request_requirements:
                    routed.add(index)
    return routed or set(range(1, len(requests) + 1))


def admission_issue_id(code: str, path: str = "") -> str:
    """Return a stable identity for one ordered candidate hard issue."""
    return f"{str(code).strip()}@{str(path).strip()}"


def candidate_has_unfinished_repair(state: dict[str, Any], candidate: str) -> bool:
    """Return whether a candidate has a current hard issue below its repair cap."""
    admissions = state.get("candidate_admissions")
    admission = admissions.get(candidate) if isinstance(admissions, dict) else None
    if not isinstance(admission, dict) or admission.get("status") in {"retired", "admitted", "execution-failed"}:
        return False
    issues = admission.get("issues") if isinstance(admission.get("issues"), list) else []
    current = admission.get("current_issue") if isinstance(admission.get("current_issue"), dict) else None
    if current is None and issues and isinstance(issues[0], dict):
        current = issues[0]
    if not current:
        return False
    issue_id = pm.admission_issue_id(str(current.get("code") or "issue"),
                                  str(current.get("path") or ""))
    attempts = admission.get("issue_attempts")
    used = int(attempts.get(issue_id, 0) or 0) if isinstance(attempts, dict) else 0
    return used < pm.MVG_REPAIR_ATTEMPT_LIMIT


def admission_repair_prompt(base_prompt: str, strict_contract: str,
                            admission_state: dict[str, Any]) -> str:
    """Build a focused repair prompt from the durable current-issue checkpoint."""
    issue = admission_state.get("current_issue")
    if not isinstance(issue, dict):
        issues = admission_state.get("issues")
        issue = issues[0] if isinstance(issues, list) and issues else {}
    code = str(issue.get("code") or "issue")
    path = str(issue.get("path") or "")
    detail = str(issue.get("detail") or "").strip()
    target = f"{code}:{path}" if path else code
    if detail:
        target += f": {detail}"
    return base_prompt + "\n" + strict_contract + "\n" + pm.correction_prompt([target])


def advance_admission_state(state: dict[str, Any], issue_codes: list[Any], *,
                            repaired: bool, count_repair: bool = True) -> dict[str, Any]:
    """Advance one candidate's ordered repair queue after a focused recheck."""
    result = deepcopy(state)
    issues = result.get("issues") if isinstance(result.get("issues"), list) else []
    normalized = []
    for item in issue_codes:
        if isinstance(item, dict):
            code, path = str(item.get("code") or "issue"), str(item.get("path") or "")
            detail = str(item.get("detail") or "").strip()
        else:
            code, path = str(item), ""
            detail = ""
        if not path:
            prior = next((row for row in issues if isinstance(row, dict)
                          and str(row.get("code") or "") == code), None)
            if prior is not None:
                path = str(prior.get("path") or "")
                detail = detail or str(prior.get("detail") or "").strip()
        normalized_issue = {"code": code, "path": path}
        if isinstance(item, dict):
            for key in ("repair_action", "findings"):
                if item.get(key):
                    normalized_issue[key] = str(item[key])
        if detail:
            normalized_issue["detail"] = detail
        normalized.append(normalized_issue)
    current_id = (pm.admission_issue_id(str(issues[0].get("code") or "issue"),
                                     str(issues[0].get("path") or ""))
                  if issues and isinstance(issues[0], dict) else "")
    attempts = result.setdefault("issue_attempts", {})
    normalized_ids = {
        pm.admission_issue_id(row["code"], row["path"])
        for row in normalized
    }
    # Callers may only claim a repair when the prior issue is absent from the
    # fresh deterministic/semantic issue set.  This prevents issue reordering
    # from silently deleting an issue that is still present.
    repaired = bool(repaired and current_id and current_id not in normalized_ids)
    if current_id and not repaired:
        current_row = next((row for row in normalized
                            if pm.admission_issue_id(row["code"], row["path"]) == current_id), None)
        if current_row is not None:
            normalized = [current_row] + [row for row in normalized if row is not current_row]
    for row in normalized:
        attempts.setdefault(pm.admission_issue_id(row["code"], row["path"]), 0)
    if not current_id:
        result["issues"] = normalized
    else:
        attempts[current_id] = int(attempts.get(current_id, 0)) + int(count_repair)
        if repaired:
            result["issues"] = [row for row in normalized
                                 if pm.admission_issue_id(row["code"], row["path"]) != current_id]
        else:
            result["issues"] = normalized
        if not repaired and attempts[current_id] >= pm.MVG_REPAIR_ATTEMPT_LIMIT:
            result.update(status="retired", retirement_reason="repair_attempt_limit_exhausted")
            return result
    if result.get("issues"):
        result["status"] = "repairing"
        result["current_issue"] = result["issues"][0]
    else:
        result["status"] = "admitted"
        result["current_issue"] = None
    return result


def fresh_replacement_lineage(retired: dict[str, Any], candidate: str) -> dict[str, Any]:
    """Create a replacement identity with no retired proposal or findings."""
    prior = str(retired.get("lineage") or f"{candidate}-r1")
    match = re.search(r"-r(\d+)$", prior)
    revision = int(match.group(1)) + 1 if match else 2
    return {"candidate": candidate, "lineage": f"{candidate}-r{revision}",
            "status": "pending", "issues": [], "issue_attempts": {},
            "replacement_of": prior}


def candidate_attempt_numbers(record_count: int, *, segmented: bool) -> range:
    """Return a non-expanding attempt range for one persisted lineage."""
    if segmented:
        return range(record_count + 1, pm.MVG_CANDIDATE_ATTEMPT_LIMIT + 1)
    return range(record_count + 1, pm.MVG_REPAIR_ATTEMPT_LIMIT + 1)


def candidate_resume_attempt_numbers(record_count: int, *, segmented: bool) -> list[int]:
    """Scan persisted attempt slots before allocating the remaining bounded slots."""
    limit = pm.MVG_CANDIDATE_ATTEMPT_LIMIT if segmented else pm.MVG_REPAIR_ATTEMPT_LIMIT
    persisted = min(max(int(record_count), 0), limit)
    return [*range(1, persisted + 1), *range(persisted + 1, limit + 1)]


def reserve_replacement_round(state: dict[str, Any]) -> int | None:
    """Persist one replacement round or return None after the stop-loss."""
    used = int(state.get("replacement_rounds_used", 0) or 0)
    if used >= pm.MVG_REPLACEMENT_ROUND_LIMIT:
        return None
    state["replacement_rounds_used"] = used + 1
    return used + 1


def restore_admission_checkpoint(prior: dict[str, Any], events: list[Any], *,
                                 candidate: str, lineage: str) -> dict[str, Any]:
    """Restore the latest issue queue/counters for one non-terminal lineage."""
    result = deepcopy(prior)
    for event in reversed(events):
        if not isinstance(event, dict) or str(event.get("candidate") or "") != candidate:
            continue
        if str(event.get("lineage") or lineage) != lineage:
            continue
        event_name = str(event.get("event") or "")
        if event_name == "admission-execution-failed":
            result.update(status="execution-failed", execution_error=deepcopy(event.get("error") or {}))
            return result
        if event_name in {"candidate-retired", "candidate-admitted"}:
            if isinstance(event.get("admission"), dict):
                result.update(deepcopy(event["admission"]))
            result["status"] = "retired" if event_name == "candidate-retired" else "admitted"
            if isinstance(event.get("issues"), list):
                result["issues"] = [dict(row) for row in event["issues"] if isinstance(row, dict)]
            if isinstance(event.get("issue_attempts"), dict):
                result["issue_attempts"] = dict(event["issue_attempts"])
            if event.get("retirement_reason"):
                result["retirement_reason"] = event["retirement_reason"]
            return result
        if event_name != "admission-issue":
            continue
        if not result.get("issues") and isinstance(event.get("issue"), dict):
            result["issues"] = [dict(event["issue"])]
        if isinstance(event.get("issue_attempts"), dict):
            result["issue_attempts"] = dict(event["issue_attempts"])
        if event.get("status"):
            result["status"] = event["status"]
        break
    return result


def _latest_attempt_artifact(paths: Any) -> Path | None:
    """Return the highest numeric attempt artifact, not lexical last."""
    candidates = [path for path in paths if isinstance(path, Path)]
    if not candidates:
        return None
    def key(path: Path) -> tuple[int, str]:
        match = re.search(r"(?:^|/)attempt-(\d+)(?:/|$)", path.as_posix())
        return (int(match.group(1)) if match else -1, path.as_posix())
    return max(candidates, key=key)


def _admission_execution_artifact(workspace: Path, review_key: str) -> Path | None:
    """Return the execution receipt for one isolated semantic-gate review key."""
    safe_review_key = re.sub(r"[^a-zA-Z0-9-]", "-", str(review_key))[:80] or "default"
    published = workspace / f"gate-{safe_review_key}" / "semantic-review-execution.json"
    return published if published.is_file() else None


def _bound_admission_artifacts(root: Path, run_dir: Path,
                               admission: dict[str, Any]) -> tuple[Path, Path, Path]:
    """Resolve a candidate's proposal, proof, and receipt within its workspace."""
    workspace_ref = str(admission.get("workspace") or "")
    if not workspace_ref:
        raise ValueError("candidate admission workspace is missing")
    candidate_root = pm.repo_path(run_dir, workspace_ref)
    proposal = pm.repo_path(candidate_root, "proposal.json")
    proof = pm.repo_path(root, str(admission.get("review_path") or ""))
    execution = pm.repo_path(root, str(admission.get("review_execution_path") or ""))
    if not (proposal.is_relative_to(candidate_root.resolve())
            and proof.is_relative_to(candidate_root.resolve())
            and execution.is_relative_to(candidate_root.resolve())):
        raise ValueError("candidate admission artifact escapes its workspace")
    return proposal, proof, execution


def build_selection_input_identity(analysis_identity_sha256: str,
                                   candidate_hashes: dict[str, str],
                                   candidate_lineages: dict[str, Any], *,
                                   incumbent_present: bool) -> tuple[dict[str, str], str]:
    """Bind comparative selection to every proposal and lineage it evaluates."""
    aliases = ("A", "B", "C", "D") if incumbent_present else ("A", "B", "C")
    identity = {alias: str(candidate_hashes.get(alias) or "") for alias in aliases}
    if any(not value for value in identity.values()):
        raise ValueError("selection input identity is missing a scored proposal hash")
    digest = pm.canonical_sha({
        "analysis_identity_sha256": analysis_identity_sha256,
        "candidates": identity,
        "candidate_lineages": candidate_lineages,
        "incumbent_present": incumbent_present,
    })
    return identity, digest

EXPORTS = ('segment_route_validation_issues', '_flow_request_ids', 'requirement_route_repair_id', 'route_candidate_repair_requests', 'admission_issue_id', 'candidate_has_unfinished_repair', 'admission_repair_prompt', 'advance_admission_state', 'fresh_replacement_lineage', 'candidate_attempt_numbers', 'candidate_resume_attempt_numbers', 'reserve_replacement_round', 'restore_admission_checkpoint', '_latest_attempt_artifact', '_admission_execution_artifact', '_bound_admission_artifacts', 'build_selection_input_identity',)
