"""Stage5 obligations repository manifests."""

from __future__ import annotations

from typing import Any


def _collect_repo_manifests(_owner, bound_manifests, cumulative_manifests, root, snapshot, triplet, virtual_files):
    repo_manifests: dict[str, dict[str, Any]] = {}
    mvg_dir = root / "docs/testing/mvg"
    discovered_rels: set[str] = set()
    if mvg_dir.is_dir():
        for child in sorted(mvg_dir.glob("*.json")):
            if child.is_file() and not child.is_symlink():
                discovered_rels.add(child.relative_to(root).as_posix())
    for vrel in virtual_files:
        if vrel.startswith("docs/testing/mvg/") and vrel.endswith(".json") and vrel.count("/") == 3:
            discovered_rels.add(vrel)
    for m_rel in sorted(discovered_rels):
        if m_rel in bound_manifests:
            repo_manifests[m_rel] = bound_manifests[m_rel][2]
            continue
        if m_rel in cumulative_manifests:
            repo_manifests[m_rel] = cumulative_manifests[m_rel][2]
            continue
        if m_rel in virtual_files:
            m_raw = virtual_files[m_rel]
        else:
            m_raw = snapshot.read(m_rel, optional=True)
        if m_raw is None:
            continue
        try:
            cand_doc = _owner.codec.strict_json_loads(m_raw)
        except _owner.codec.CodecError:
            continue
        if type(cand_doc) is not dict or cand_doc.get("schema_version") != _owner.mvg_manifest.SCHEMA:
            continue
        m_doc, _m_sha = _owner._validate_manifest_decoupled(
            root=root,
            manifest_rel=m_rel,
            manifest_raw=m_raw,
            master_tasks=triplet["master"],
            entity_id=m_rel,
            virtual_files=virtual_files,
        )
        repo_manifests[m_rel] = m_doc

    all_manifests: dict[str, dict[str, Any]] = {
        **repo_manifests,
        **{m_rel: tup[2] for m_rel, tup in cumulative_manifests.items()},
        **{m_rel: tup[2] for m_rel, tup in bound_manifests.items()},
    }
    bound_manifest_docs: dict[str, dict[str, Any]] = {m_rel: tup[2] for m_rel, tup in bound_manifests.items()}
    return all_manifests, bound_manifest_docs
