#!/usr/bin/env python3
"""Chapter 5 independent Extraction B, bidirectional reconciliation, and readiness gate."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from functools import partial as _bind_ch5
import _chapter5_semantic_reconciliation_support as _ch5_support
import _chapter5_semantic_reconciliation_extraction as _ch5_extraction
import _chapter5_semantic_reconciliation_task_data as _ch5_task_data
import _chapter5_semantic_reconciliation_authority as _ch5_authority
import _chapter5_semantic_reconciliation_reconcile as _ch5_reconcile
import _chapter5_semantic_reconciliation_corrections as _ch5_corrections
import _chapter5_semantic_reconciliation_freshness as _ch5_freshness
import _chapter5_semantic_reconciliation_cli as _ch5_cli
from _plan_mvg_runtime import _LiveModuleProxy

_M = _LiveModuleProxy()
_M.bind(globals())

DEFAULT_SOURCE_MANIFEST = Path("logs/ci/task-generation/source-manifest.v1.json")
DEFAULT_SOURCE_LEDGER = Path("logs/ci/task-generation/source-blocks.v1.json")
DEFAULT_CH3_SEMANTICS = Path("logs/ci/task-generation/semantic-requirements.v1.json")
DEFAULT_EXTRACTION_CANDIDATE = Path("logs/ci/chapter5/extraction-b.candidate.json")
DEFAULT_EXTRACTION_SNAPSHOT = Path("logs/ci/chapter5/extraction-b.snapshot.json")
DEFAULT_RECONCILIATION_DIR = Path("logs/ci/chapter5/reconciliation")
DEFAULT_READINESS_DIR = Path("logs/ci/chapter5/readiness")
DEFAULT_TASK_VIEWS = (
    Path(".taskmaster/tasks/tasks_back.json"),
    Path(".taskmaster/tasks/tasks_gameplay.json"),
)
PARSER_REVISION = "chapter3-source-ledger-v2"
EXTRACTOR_REVISION = "chapter5-independent-extraction-b-v1"
SNAPSHOT_SCHEMA = "newrouge.independent-extraction-b.v1"
RECONCILIATION_SCHEMA = "newrouge.semantic-reconciliation.v1"
READINESS_SCHEMA = "newrouge.chapter5-readiness.v1"
ALLOWED_DISPOSITIONS = {
    "context", "rationale", "duplicate", "superseded", "deferred",
    "out_of_scope", "adr_owned",
}
ALLOWED_MATCH_STATUS = {
    "equivalent", "partial", "missing_in_ch3", "invented_in_ch3",
    "superseded", "conflict_with_adr", "out_of_task_scope",
    "needs_human_decision",
}
ALLOWED_OVERLAP_DECISIONS = {
    "keep_separate", "merge_recommended", "overlap_justified",
}
ALLOWED_DEPENDENCY_RELATIONS = {
    "producer_consumer", "contract", "schema", "state", "asset_scene_availability",
}
ALLOWED_AUTHORITY_STATUS = {"compatible", "conflict", "out_of_scope"}
BLOCKING_FINDINGS = {
    "invented_in_ch3", "conflict_with_adr", "unsupported_task_claim",
    "orphan_acceptance", "partial_acceptance", "untraceable_acceptance",
    "out_of_task_scope", "invalid_dependency",
}
REFS_RE = re.compile(r"\bRefs:\s*([^\n]+)$", re.IGNORECASE)


def _load_json(path: Path, default: Any = None) -> Any:
    if not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8"))
_write_json = _bind_ch5(_ch5_support._write_json, _M)
_sha_bytes = _bind_ch5(_ch5_support._sha_bytes, _M)
_sha_file = _bind_ch5(_ch5_support._sha_file, _M)
_sha_text = _bind_ch5(_ch5_support._sha_text, _M)
_canonical_sha = _bind_ch5(_ch5_support._canonical_sha, _M)
_canonical_task_id = _bind_ch5(_ch5_support._canonical_task_id, _M)
_source_slice = _bind_ch5(_ch5_support._source_slice, _M)


def source_scope(
    root: Path,
    manifest: dict[str, Any],
    ledger: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, str], list[str]]:
    return _ch5_extraction.source_scope(_M, root, manifest, ledger)


def build_cache_key(
    manifest_path: Path,
    ledger_path: Path,
    manifest: dict[str, Any],
    *,
    parser_revision: str,
    extractor_revision: str,
) -> dict[str, str]:
    return _ch5_extraction.build_cache_key(
        _M, manifest_path, ledger_path, manifest, parser_revision=parser_revision, extractor_revision=extractor_revision,
    )


def prepare_extraction_b(
    root: Path,
    *,
    manifest_path: Path,
    ledger_path: Path,
    candidate_path: Path,
    snapshot_path: Path,
    parser_revision: str = PARSER_REVISION,
    extractor_revision: str = EXTRACTOR_REVISION,
) -> dict[str, Any]:
    return _ch5_extraction.prepare_extraction_b(
        _M, root, manifest_path=manifest_path, ledger_path=ledger_path, candidate_path=candidate_path, snapshot_path=snapshot_path, parser_revision=parser_revision, extractor_revision=extractor_revision,
    )


def compile_extraction_b(
    root: Path,
    *,
    manifest_path: Path,
    ledger_path: Path,
    candidate_path: Path,
    snapshot_path: Path,
    parser_revision: str = PARSER_REVISION,
    extractor_revision: str = EXTRACTOR_REVISION,
) -> dict[str, Any]:
    return _ch5_extraction.compile_extraction_b(
        _M, root, manifest_path=manifest_path, ledger_path=ledger_path, candidate_path=candidate_path, snapshot_path=snapshot_path, parser_revision=parser_revision, extractor_revision=extractor_revision,
    )
_semantic_tokens = _bind_ch5(_ch5_task_data._semantic_tokens, _M)


def semantic_similarity(left: str, right: str) -> float:
    return _ch5_task_data.semantic_similarity(_M, left, right)
_load_task_rows = _bind_ch5(_ch5_task_data._load_task_rows, _M)
_task_dependency_maps = _bind_ch5(_ch5_task_data._task_dependency_maps, _M)
_resolve_dependency_id = _bind_ch5(_ch5_task_data._resolve_dependency_id, _M)
_task_bundle = _bind_ch5(_ch5_task_data._task_bundle, _M)



_line_for_token = _bind_ch5(_ch5_task_data._line_for_token, _M)


from _chapter5_contract_bindings import resolve_contract


def build_task_authority_scope(root: Path, task: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Bind Chapter 5 task reconciliation to real Chapter 4/ADR/Contract authority bytes."""
    return _ch5_authority.build_task_authority_scope(_M, root, task)



def augment_authority_scope_from_acceptance_links(
    root: Path,
    authority_scope: dict[str, Any],
    decisions: dict[str, Any],
) -> dict[str, Any]:
    return _ch5_authority.augment_authority_scope_from_acceptance_links(_M, root, authority_scope, decisions)


def resolve_acceptance_authority_ref(
    root: Path,
    authority: str,
    authority_scope: dict[str, Any],
) -> tuple[str | None, str | None]:
    return _ch5_authority.resolve_acceptance_authority_ref(_M, root, authority, authority_scope)
_all_task_sinks = _bind_ch5(_ch5_authority._all_task_sinks, _M)
_decision_by_id = _bind_ch5(_ch5_authority._decision_by_id, _M)
_parse_acceptance_test_refs = _bind_ch5(_ch5_authority._parse_acceptance_test_refs, _M)



_task_semantic_surface = _bind_ch5(_ch5_authority._task_semantic_surface, _M)
_extraction_b_content_digest = _bind_ch5(_ch5_authority._extraction_b_content_digest, _M)


def build_chapter5_input_fingerprint(
    root: Path,
    *,
    manifest_path: Path,
    ledger_path: Path,
    snapshot: dict[str, Any],
    semantics_path: Path,
    task: dict[str, Any],
    authority_scope: dict[str, Any],
    authority_reconciliation: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return _ch5_authority.build_chapter5_input_fingerprint(
        _M, root, manifest_path=manifest_path, ledger_path=ledger_path, snapshot=snapshot, semantics_path=semantics_path, task=task, authority_scope=authority_scope, authority_reconciliation=authority_reconciliation,
    )
_authority_decisions = _bind_ch5(_ch5_authority._authority_decisions, _M)


def reconcile(
    root: Path,
    *,
    task_id: str,
    snapshot_path: Path,
    semantics_path: Path,
    decisions_path: Path | None,
    out_path: Path,
    readiness_path: Path,
    manifest_path: Path | None = None,
    ledger_path: Path | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    return _ch5_reconcile.reconcile(
        _M, root, task_id=task_id, snapshot_path=snapshot_path, semantics_path=semantics_path, decisions_path=decisions_path, out_path=out_path, readiness_path=readiness_path, manifest_path=manifest_path, ledger_path=ledger_path,
    )


def apply_task_corrections(
    root: Path,
    task_id: str,
    reconciliation: dict[str, Any],
    readiness: dict[str, Any],
    decisions: dict[str, Any],
) -> list[str]:
    return _ch5_corrections.apply_task_corrections(_M, root, task_id, reconciliation, readiness, decisions)


def readiness_path_for_task(root: Path, task_id: str) -> Path:
    return _ch5_corrections.readiness_path_for_task(_M, root, task_id)


def reconciliation_path_for_task(root: Path, task_id: str) -> Path:
    return _ch5_corrections.reconciliation_path_for_task(_M, root, task_id)
_maybe_b_route_readiness_module = _bind_ch5(_ch5_corrections._maybe_b_route_readiness_module, _M)


def _validate_current_b_evidence(root, task_id, reconciliation, readiness):
    b_ch5 = _maybe_b_route_readiness_module()
    if b_ch5 is not None:
        presence = b_ch5.detect_repo_b_route_presence(
            root,
            task_id,
            reconciliation=reconciliation,
            readiness=readiness,
        )
        if presence["has_b_traces"]:
            if presence["artifact_is_b_route"]:
                return b_ch5.validate_b_route_readiness_freshness(
                    root,
                    task_id=task_id,
                    reconciliation=reconciliation,
                    readiness=readiness,
                )
            tid_str = _canonical_task_id(task_id)
            if re.fullmatch(r"[1-9][0-9]*", tid_str) is None:
                return False, "b_route_task_id_invalid:return_stage=5"
            import _b_route_task_resolver as task_resolver
            origin = task_resolver.resolve_task_origin(root, int(tid_str))
            if origin.get("route") in ("B", "blocked") or not origin.get("ok") or not origin.get("stable"):
                return b_ch5.validate_b_route_readiness_freshness(
                    root,
                    task_id=task_id,
                    reconciliation=reconciliation,
                    readiness=readiness,
                )
    return None



def validate_chapter5_evidence_freshness(
    root: Path,
    *,
    task_id: str,
    reconciliation: dict[str, Any],
    readiness: dict[str, Any],
    manifest_path: Path | None = None,
    ledger_path: Path | None = None,
    snapshot_path: Path | None = None,
    semantics_path: Path | None = None,
) -> tuple[bool, str]:
    return _ch5_freshness.validate_chapter5_evidence_freshness(
        _M, root, task_id=task_id, reconciliation=reconciliation, readiness=readiness, manifest_path=manifest_path, ledger_path=ledger_path, snapshot_path=snapshot_path, semantics_path=semantics_path,
    )


def load_task_readiness(root: Path, task_id: str) -> tuple[bool, dict[str, Any], str]:
    return _ch5_freshness.load_task_readiness(_M, root, task_id)
_paths = _bind_ch5(_ch5_cli._paths, _M)


def build_parser() -> argparse.ArgumentParser:
    return _ch5_cli.build_parser(_M, __doc__)


def main(argv: list[str] | None = None) -> int:
    return _ch5_cli.main(_M, argv)


if __name__ == "__main__":
    raise SystemExit(main())
