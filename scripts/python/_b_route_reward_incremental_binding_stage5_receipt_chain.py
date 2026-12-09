"""Stage5 receipt chain."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _collect_retained_receipt_refs(_owner, plan_id, ws_root):
    ref_logs: set[str] = set()
    for formal_rel in (
        f"docs/planning/b-route/plans/{plan_id}/1.json",
        _owner.POLICY_PATH,
        _owner.ORIGINS_PATH,
    ):
        fp = ws_root / formal_rel
        if fp.is_file():
            try:
                _owner._collect_log_refs_in_formal_doc(_owner.codec.strict_json_loads(fp.read_bytes()), ref_logs)
            except _owner.codec.CodecError:
                pass
    bindings_dir = ws_root / f"docs/planning/b-route/bindings/{plan_id}"
    if bindings_dir.is_dir():
        for bf in sorted(bindings_dir.glob("*.json")):
            try:
                _owner._collect_log_refs_in_formal_doc(_owner.codec.strict_json_loads(bf.read_bytes()), ref_logs)
            except _owner.codec.CodecError:
                pass
    return ref_logs


def _rewrite_compacted_binding_receipt_chain(_owner, ref_logs, ws_root, commit_docs):
    digest_remap: dict[str, str] = {
        crel: _owner.codec.raw_digest((ws_root / crel).read_bytes()) for crel in commit_docs
    }
    for _ in range(len(commit_docs) + 1):
        for crel, cdoc in commit_docs.items():
            auth_list = cdoc.get("authority")
            if isinstance(auth_list, list):
                filtered_auth: list[dict[str, _owner.Any]] = []
                for pin in auth_list:
                    if not isinstance(pin, dict) or type(pin.get("path")) is not str:
                        continue
                    pnorm = _owner._norm_rel(pin["path"])
                    if pnorm.startswith("logs/") and pnorm not in ref_logs:
                        continue
                    pin_copy = dict(pin)
                    if pnorm in digest_remap:
                        pin_copy["before_digest"] = digest_remap[pnorm]
                        pin_copy["after_digest"] = digest_remap[pnorm]
                    filtered_auth.append(pin_copy)
                cdoc["authority"] = filtered_auth
            digest_remap[crel] = _owner.codec.raw_digest(_owner.commit_projection.serialized(cdoc))

    for crel, cdoc in commit_docs.items():
        (ws_root / crel).write_bytes(_owner.commit_projection.serialized(cdoc))

    cat_path = ws_root / _owner.CATALOG_PATH
    if cat_path.is_file():
        try:
            cat_doc = _owner.codec.strict_json_loads(cat_path.read_bytes())
            if isinstance(cat_doc, dict) and isinstance(cat_doc.get("scope_heads"), list):
                keep_exact = {
                    _owner.EXPECTED_LOGICAL_FLOW_KEY,
                    f"task:{_owner.EXPECTED_PRODUCER_TASK_ID}",
                    f"task:{_owner.EXPECTED_CONSUMER_TASK_ID}",
                    "policy:default",
                }
                trimmed_heads = []
                for sh in cat_doc["scope_heads"]:
                    if not isinstance(sh, dict):
                        continue
                    sid = str(sh.get("scope_id") or "")
                    rpath_orig = _owner._norm_rel(str(((sh.get("receipt_ref") or {}).get("path")) or ""))
                    if (
                        sid in keep_exact
                        or sid.startswith(("plan:", "flow:", "policy:"))
                        or rpath_orig == "docs/planning/b-route/commits/OP-b-route-default-switch-58.json"
                    ):
                        sh_copy = _owner.copy.deepcopy(sh)
                        if isinstance(sh_copy.get("receipt_ref"), dict):
                            rpath = _owner._norm_rel(str(sh_copy["receipt_ref"].get("path") or ""))
                            if rpath in digest_remap:
                                sh_copy["receipt_ref"]["digest"] = digest_remap[rpath]
                        trimmed_heads.append(sh_copy)
                if trimmed_heads:
                    cat_doc["scope_heads"] = trimmed_heads
                cat_path.write_bytes(_owner.commit_projection.serialized(cat_doc))
        except _owner.codec.CodecError:
            pass


def _collect_log_refs_in_formal_doc(_owner, node: Any, out: set[str]) -> None:
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "files" and isinstance(v, list):
                for item in v:
                    if isinstance(item, dict) and type(item.get("path")) is str:
                        norm = _owner._norm_rel(item["path"])
                        if norm.startswith("logs/"):
                            out.add(norm)
            _owner._collect_log_refs_in_formal_doc(v, out)
    elif isinstance(node, list):
        for item in node:
            _owner._collect_log_refs_in_formal_doc(item, out)


def _compact_receipt_chain_in_workspace(_owner, ws_root: Path, plan_id: str) -> None:
    """Compact unreferenced historical logs/ authority pins ONLY inside an isolated temp workspace."""
    ref_logs = _collect_retained_receipt_refs(_owner, plan_id, ws_root)

    commits_dir = ws_root / "docs/planning/b-route/commits"
    if not commits_dir.is_dir():
        return
    commit_rels = [f"docs/planning/b-route/commits/{p.name}" for p in sorted(commits_dir.glob("*.json"))]
    commit_docs: dict[str, dict[str, _owner.Any]] = {}
    for crel in commit_rels:
        try:
            doc = _owner.codec.strict_json_loads((ws_root / crel).read_bytes())
            if isinstance(doc, dict) and doc.get("schema_version") == "newrouge.b-route-commit.v1":
                commit_docs[crel] = doc
        except _owner.codec.CodecError:
            pass
    if not commit_docs:
        return

    _rewrite_compacted_binding_receipt_chain(_owner, ref_logs, ws_root, commit_docs)
