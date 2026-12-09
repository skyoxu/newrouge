"""Scope readiness scan."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _collect_legacy_readiness_paths(_owner, candidate_rels, root, diagnostics):
    logs_ci_rel = "logs/ci"
    logs_ci = root / logs_ci_rel
    if _owner.os.path.lexists(logs_ci):
        try:
            _owner.inventory.safe_input(root, logs_ci_rel, allow_logs=True)
            _owner.observability._check_ancestors_no_reparse(root, logs_ci)
            _owner.inventory.no_reparse(logs_ci)
            if logs_ci.is_dir():
                date_entries = sorted(
                    (p for p in logs_ci.iterdir() if _owner._DATE_DIR_RE.fullmatch(p.name)),
                    key=lambda p: p.name,
                    reverse=True,
                )[:60]
                for ddir in date_entries:
                    _owner.inventory.no_reparse(ddir)
                    if not ddir.is_dir():
                        continue
                    for entry in sorted(ddir.iterdir(), key=lambda p: p.name)[:200]:
                        ename = entry.name.lower()
                        if (
                            "chapter5-readiness" in ename
                            or "b-route-chapter5-readiness" in ename
                            or ename == "chapter5"
                        ):
                            _owner.inventory.no_reparse(entry)
                            if entry.is_file() and entry.suffix.lower() == ".json":
                                candidate_rels.append((entry.relative_to(root).as_posix(), True))
                            elif entry.is_dir():
                                for sub in sorted(entry.iterdir(), key=lambda p: p.name)[:200]:
                                    _owner.inventory.no_reparse(sub)
                                    if sub.is_file() and sub.suffix.lower() == ".json":
                                        candidate_rels.append((sub.relative_to(root).as_posix(), True))
                                    elif sub.is_dir():
                                        for sub2 in sorted(sub.iterdir(), key=lambda p: p.name)[:200]:
                                            _owner.inventory.no_reparse(sub2)
                                            if sub2.is_file() and sub2.suffix.lower() == ".json":
                                                candidate_rels.append((sub2.relative_to(root).as_posix(), True))
        except (ValueError, OSError) as exc:
            diagnostics.append(_owner._diag(
                _owner._classify_read_exc(exc),
                _owner.codec.Stage.PATH,
                logs_ci_rel,
                "safe bounded logs/ci date directories",
                str(exc)[:200],
                logs_ci_rel,
            ))


def _match_bounded_readiness_artifacts(
    _owner, hits, governed_hits, post_active, governed_id_set, candidate_rels, root, diagnostics,
):
    for rel, allow_logs in candidate_rels:
        try:
            raw = _owner._safe_read_bytes(root, rel, allow_logs=allow_logs)
            text = raw.decode("utf-8-sig", errors="strict")
            matched = _owner._text_mentions_change_delta(text)
            m_tid = _owner.re.search(r"task-(\d+)\.json$", rel)
            extra_tid = int(m_tid.group(1)) if m_tid else None
            if matched or (extra_tid is not None and extra_tid > _owner.EXPECTED_EXISTING_MASTER_COUNT and "reward" in text.lower()):
                row_hit = {
                    "path": rel,
                    "matched_markers": matched,
                    "task_id": extra_tid,
                }
                if post_active and _owner._is_governed_post_adoption_readiness_or_binding(root, rel, extra_tid, governed_id_set):
                    governed_hits.append(row_hit)
                else:
                    hits.append(row_hit)
        except UnicodeDecodeError as exc:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.INVALID_UTF8,
                _owner.codec.Stage.CONTENT,
                rel,
                "valid UTF-8 encoded readiness or binding JSON",
                str(exc)[:200],
                rel,
            ))
        except (ValueError, OSError) as exc:
            diagnostics.append(_owner._diag(
                _owner._classify_read_exc(exc),
                _owner.codec.Stage.PATH,
                rel,
                "readable readiness or governance JSON without reparse",
                str(exc)[:200],
                rel,
            ))
    return hits, governed_hits


def _scan_bounded_readiness_files(_owner, root: Path, diagnostics: list[dict[str, Any]], *, post_adoption_ctx: dict[str, Any] | None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Bounded scan of Chapter 5 readiness/reconciliation and B-route bindings (never 3B plans)."""
    hits: list[dict[str, _owner.Any]] = []
    governed_hits: list[dict[str, _owner.Any]] = []
    post_active = bool(post_adoption_ctx and post_adoption_ctx.get("active"))
    governed_id_set = set(post_adoption_ctx.get("governed_b_task_ids", [])) if post_active else set()
    candidate_rels: list[tuple[str, bool]] = []

    # 1. Standard logs/ci/chapter5/readiness and reconciliation (*.json and 2-level)
    for ch5_rel in ("logs/ci/chapter5/readiness", "logs/ci/chapter5/reconciliation"):
        candidate_rels.extend(_owner._collect_json_files_two_level(
            root,
            ch5_rel,
            allow_logs=True,
            diagnostics=diagnostics,
            expected_desc="safe bounded chapter5 readiness/reconciliation directory",
        ))

    # 2. Dated logs/ci/<YYYY-MM-DD>/*chapter5* (1-level and 2-level, no_reparse before stat)
    _collect_legacy_readiness_paths(_owner, candidate_rels, root, diagnostics)

    # 3. Versioned docs/planning/b-route/bindings (1-level and 2-level, excluding 3B plans/**)
    candidate_rels.extend(_owner._collect_json_files_two_level(
        root,
        "docs/planning/b-route/bindings",
        allow_logs=False,
        diagnostics=diagnostics,
        expected_desc="safe docs/planning/b-route/bindings governance directory",
    ))

    return _match_bounded_readiness_artifacts(
        _owner, hits, governed_hits, post_active, governed_id_set, candidate_rels, root, diagnostics,
    )


def _scan_adopted_3b_plans(_owner, root: Path, diagnostics: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Observe Task-free 3B plans under docs/planning/b-route/plans/** separately from readiness."""
    hits: list[dict[str, _owner.Any]] = []
    candidate_rels = _owner._collect_json_files_two_level(
        root,
        "docs/planning/b-route/plans",
        allow_logs=False,
        diagnostics=diagnostics,
        expected_desc="safe docs/planning/b-route/plans governance directory",
    )
    for rel, allow_logs in candidate_rels:
        try:
            raw = _owner._safe_read_bytes(root, rel, allow_logs=allow_logs)
            text = raw.decode("utf-8-sig", errors="strict")
            matched = _owner._text_mentions_change_delta(text)
            if matched:
                hits.append({
                    "path": rel,
                    "matched_markers": matched,
                })
        except UnicodeDecodeError as exc:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.INVALID_UTF8,
                _owner.codec.Stage.CONTENT,
                rel,
                "valid UTF-8 encoded 3B plan JSON",
                str(exc)[:200],
                rel,
            ))
        except (ValueError, OSError) as exc:
            diagnostics.append(_owner._diag(
                _owner._classify_read_exc(exc),
                _owner.codec.Stage.PATH,
                rel,
                "readable 3B plan JSON without reparse",
                str(exc)[:200],
                rel,
            ))
    return hits
