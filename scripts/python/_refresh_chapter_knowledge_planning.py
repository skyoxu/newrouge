"""Refresh planning artifacts and check publication eligibility."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def copy_planning_artifacts(
    m,
    root: Path,
    source_manifest: dict[str, Any],
    ledger_path: Path,
    semantics_path: Path,
    capabilities_path: Path,
    edges_path: Path,
) -> dict[str, Any]:
    destinations = {
        "source_blocks": root / m.TOPOLOGY_ARTIFACTS["source_blocks"],
        "requirements": root / m.TOPOLOGY_ARTIFACTS["requirements"],
        "capabilities": root / m.TOPOLOGY_ARTIFACTS["capabilities"],
        "edges": root / m.TOPOLOGY_ARTIFACTS["edges"],
    }
    sources = {
        "source_blocks": ledger_path,
        "requirements": semantics_path,
        "capabilities": capabilities_path,
        "edges": edges_path,
    }
    manifest_path = root / m.TOPOLOGY_ARTIFACTS["manifest"]
    snapshots = {
        path: m._snapshot_file(path)
        for path in [*destinations.values(), manifest_path]
    }
    try:
        artifact_hashes = {}
        for key, destination in destinations.items():
            source_path = sources[key]
            if not source_path.is_file():
                raise ValueError(f"missing topology source artifact: {source_path}")
            destination.parent.mkdir(parents=True, exist_ok=True)
            m.shutil.copyfile(source_path, destination)
            copied_bytes = destination.read_bytes()
            canonical_bytes = m.canonical_artifact_bytes(copied_bytes)
            if canonical_bytes != copied_bytes:
                destination.write_bytes(canonical_bytes)
            artifact_hashes[destination.relative_to(root).as_posix()] = "sha256:" + m.sha256_bytes(canonical_bytes)
        manifest = {
            "schema_version": "newrouge.semantic-topology-manifest.v1",
            "source_revision": source_manifest.get("source_revision"),
            "source_manifest_sha256": source_manifest.get("manifest_sha256"),
            "schema_revision": "v1",
            "generator_revision": "chapter3-semantic-conservation-v1",
            "artifacts": artifact_hashes,
        }
        # Do not write repository_revision here: the generated topology is
        # committed after this step, so binding it to the pre-commit HEAD would make
        # the just-committed topology immediately stale. Keep the observed source
        # checkout only as audit metadata; canonical freshness is bound later by KCP
        # publication plus per-source hashes.
        source_repository_revision = source_manifest.get("repository_revision")
        if isinstance(source_repository_revision, str) and source_repository_revision:
            manifest["source_repository_revision"] = source_repository_revision
        m.write_json(manifest_path, manifest)
        return manifest
    except Exception:
        for path, snapshot in snapshots.items():
            try:
                m._restore_file(path, snapshot)
            except OSError:
                pass
        raise


def git_result(m, root: Path, args: list[str]) -> str:
    result = m.subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
        check=True,
    )
    return result.stdout.strip()


def publication_eligibility(m, root: Path) -> tuple[bool, str]:
    try:
        branch = m.git_result(root, ["branch", "--show-current"])
        dirty = m.git_result(root, ["status", "--porcelain"])
        head = m.git_result(root, ["rev-parse", "HEAD"])
        main = m.git_result(root, ["rev-parse", "refs/heads/main"])
    except (OSError, m.subprocess.SubprocessError) as exc:
        return False, f"git_state_unavailable:{exc}"
    if branch != "main":
        return False, f"trusted_ref_required:branch={branch or 'detached'}"
    if dirty:
        return False, "dirty_worktree"
    if head != main:
        return False, "head_not_local_main"
    return True, "eligible"


def current_generation(m, root: Path) -> str | None:
    payload = m.load_json(root / "knowledge/indexes/current.json", {})
    value = payload.get("generation_id") if isinstance(payload, dict) else None
    return str(value) if value else None


def maybe_publish(m, root: Path, requested: bool) -> tuple[str, str]:
    if not requested:
        return "deferred", "not_requested"
    eligible, reason = m.publication_eligibility(root)
    if not eligible:
        return "deferred", reason
    result = m.subprocess.run(
        ["py", "-3", "scripts/python/publish_knowledge_catalog.py", "--publish"],
        cwd=root,
        text=True,
        capture_output=True,
        encoding="utf-8",
        timeout=300,
        check=False,
    )
    if result.returncode != 0:
        return "failed", (result.stderr or result.stdout)[-1200:]
    return "published", "trusted_ref_publication_complete"
