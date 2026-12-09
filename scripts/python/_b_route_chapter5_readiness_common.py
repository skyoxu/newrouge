"""Read readiness diagnostics, input paths, and stored identities."""

from __future__ import annotations

import _b_route_codec as codec

from pathlib import Path
from typing import Any


def _diag(
    m,
    code: codec.ReasonCode,
    *,
    stage: codec.Stage = codec.Stage.BUNDLE,
    entity_id: str | None = None,
    expected: Any = None,
    actual: Any = None,
    resume_ref: str | None = None,
) -> dict[str, Any]:
    return m.codec.Diagnostic(
        code,
        stage,
        entity_id,
        expected,
        actual,
        resume_ref,
    ).to_dict()


def _fail(
    m,
    code: codec.ReasonCode,
    *,
    stage: codec.Stage = codec.Stage.BUNDLE,
    entity_id: str | None = None,
    expected: Any = None,
    actual: Any = None,
    resume_ref: str | None = None,
) -> None:
    raise m.codec.CodecError(
        m.codec.Diagnostic(code, stage, entity_id, expected, actual, resume_ref)
    )


def _canonical_sha(m, payload: Any) -> str:
    raw = m.json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return m.hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _sha_text(m, text: str) -> str:
    return m.hashlib.sha256(text.encode("utf-8")).hexdigest()


def _is_substantive_text(m, value: Any) -> bool:
    if type(value) is not str:
        return False
    stripped = value.strip()
    if len(stripped) < 4:
        return False
    return m._NA_ONLY_RE.fullmatch(stripped) is None


def _earliest_stage(m, stages: list[str | None]) -> str | None:
    valid = [s for s in stages if s in m.STAGE_RANK]
    if not valid:
        return None
    return min(valid, key=lambda s: m.STAGE_RANK[s])


def _write_json_atomic(m, path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(
            m.json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        tmp.replace(path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _parse_acceptance_refs(m, text: str) -> list[str]:
    refs: list[str] = []
    for match in m._REFS_RE.finditer(str(text or "")):
        for token in m.re.split(r"[\s,;]+", match.group(1).strip()):
            cleaned = token.strip().strip("`'\"").replace("\\", "/")
            if cleaned and cleaned not in refs:
                refs.append(cleaned)
    return refs


def _stable_finding_id(m, prefix: str, category: str, message: str, entity_id: str) -> str:
    digest = m.hashlib.sha256(f"{prefix}\0{category}\0{entity_id}\0{message}".encode("utf-8")).hexdigest()[:16]
    return f"{prefix}-{digest}"


def _canonical_task_id_str(m, value: Any) -> str:
    if value is None or isinstance(value, bool):
        return ""
    text = str(value).strip()
    if m._FLOAT_INT_RE.fullmatch(text):
        return text[:-2]
    return text


def _readiness_path_for_task(m, root: Path, task_id: int) -> Path:
    return root / m.DEFAULT_READINESS_DIR / f"task-{task_id}.json"


def _reconciliation_path_for_task(m, root: Path, task_id: int) -> Path:
    return root / m.DEFAULT_RECONCILIATION_DIR / f"task-{task_id}.json"


def _validate_log_path(m, root: Path, raw_path: str | Path, *, require_logs: bool) -> tuple[Path, str]:
    """Validate repository-contained path with reparse/symlink protection and Windows 8.3 safety."""
    root_resolved = Path(root).resolve()
    text = str(raw_path).replace("\\", "/").strip()
    if not text:
        m._fail(
            m.codec.ReasonCode.UNSAFE_PATH,
            stage=m.codec.Stage.PATH,
            expected="nonempty repository-relative path" + (" under logs/" if require_logs else ""),
            actual=str(raw_path),
        )
    candidate = Path(text)
    if candidate.is_absolute():
        try:
            for ancestor in reversed((candidate, *candidate.parents)):
                m.inventory.no_reparse(ancestor)
            resolved = candidate.resolve()
            rel = resolved.relative_to(root_resolved).as_posix()
        except (ValueError, OSError) as exc:
            m._fail(
                m.codec.ReasonCode.UNSAFE_PATH,
                stage=m.codec.Stage.PATH,
                expected="safe non-reparse path inside repository" + (" under logs/" if require_logs else ""),
                actual=str(exc) if str(exc) else str(raw_path),
            )
    else:
        rel = m.preflight.path(text)
    if require_logs and (not rel.startswith("logs/") or rel == "logs/"):
        m._fail(
            m.codec.ReasonCode.UNSAFE_PATH,
            stage=m.codec.Stage.PATH,
            expected="output path inside logs/",
            actual=rel,
        )
    try:
        target = m.inventory.safe_input(root_resolved, rel, allow_logs=True)
    except (ValueError, OSError) as exc:
        m._fail(
            m.codec.ReasonCode.UNSAFE_PATH,
            stage=m.codec.Stage.PATH,
            expected="safe non-reparse path inside repository",
            actual=str(exc),
        )
    return target, rel


def _validate_log_output_path(m, root: Path, raw_path: str | Path) -> Path:
    target, _rel = m._validate_log_path(root, raw_path, require_logs=True)
    return target


def _artifact_has_b_route_marker(m, payload: Any) -> bool:
    if type(payload) is not dict:
        return False
    return bool(
        payload.get("route") == "B"
        or payload.get("b_route_schema_version") == m.B_ROUTE_SCHEMA
        or isinstance(payload.get("b_route_readiness"), dict)
        or (
            type(payload.get("input_set_digest")) is str
            and m._DIGEST_RE.fullmatch(payload["input_set_digest"]) is not None
        )
        or (
            type(payload.get("input_fingerprint")) is str
            and m._DIGEST_RE.fullmatch(payload["input_fingerprint"]) is not None
        )
    )


def detect_repo_b_route_presence(
    m,
    root: Path | str,
    task_id: int | str | None,
    *,
    reconciliation: dict[str, Any] | None,
    readiness: dict[str, Any] | None,
) -> dict[str, Any]:
    """Pure read-only zero-write detector of B-route traces in repo or artifacts."""
    root_path = Path(root).resolve()
    reasons: list[str] = []
    artifact_is_b = m._artifact_has_b_route_marker(reconciliation) or m._artifact_has_b_route_marker(readiness)
    if artifact_is_b:
        reasons.append("artifact_has_b_route_marker")

    repo_has_b = False
    b_dir = root_path / "docs/planning/b-route"
    if b_dir.is_dir():
        for path in b_dir.rglob("*"):
            if not path.is_file():
                continue
            rel = path.relative_to(root_path).as_posix()
            # Ignore static committed schema definitions under docs/planning/b-route/schemas/**.
            if rel.casefold().startswith("docs/planning/b-route/schemas/"):
                continue
            if rel in m.task_resolver.GOVERNANCE or m.records._managed_candidate(rel) or rel.startswith("docs/planning/b-route/"):
                repo_has_b = True
                reasons.append("b_route_governance_dir_present")
                break
    if _has_operation_records(m, root_path / m.task_resolver.OP_STORE):
        repo_has_b = True
        reasons.append("b_route_operations_present")

    if not repo_has_b and _has_triplet_traces(m, root_path):
        repo_has_b = True
        reasons.append("triplet_b_route_traces_present")

    return {
        "has_b_traces": bool(artifact_is_b or repo_has_b),
        "artifact_is_b_route": artifact_is_b,
        "repo_has_b_traces": repo_has_b,
        "task_id": m._canonical_task_id_str(task_id) if task_id is not None else None,
        "reasons": reasons,
    }


def _has_operation_records(m, op_dir: Path) -> bool:
    if not op_dir.is_dir():
        return False
    for entry in op_dir.iterdir():
        if entry.name.casefold() != "locks" and entry.is_file() and entry.suffix.casefold() == ".json":
            return True
    ops_sub = op_dir / "operations"
    if not ops_sub.is_dir():
        return False
    for child in ops_sub.iterdir():
        if child.is_file() and child.suffix.casefold() == ".json":
            return True
        if child.is_dir():
            for sub in child.iterdir():
                if sub.is_file() and sub.suffix.casefold() == ".json":
                    return True
    return False


def _has_triplet_traces(m, root_path: Path) -> bool:
    triplet_docs: dict[str, Any] = {}
    for name, rel in m.task_resolver.TRIPLET.items():
        path = root_path / rel
        if not path.is_file():
            return False
        try:
            triplet_docs[name] = m.codec.strict_json_loads(path.read_text(encoding="utf-8"))
        except Exception:
            return False
    try:
        traces, _per_task = m.task_resolver._scan_triplet_traces(triplet_docs)
        return bool(traces)
    except Exception:
        return False
