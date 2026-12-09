"""Governed impact closure manifest ingestion."""

from __future__ import annotations

from pathlib import Path
import _b_route_impact_closure_manifest_flows as _manifest_flows


def _scan_test_imports(_owner, root: Path, rel: str) -> list[str]:
    """Transitive Godot ``res://`` imports (preload/load) over shared test helpers, reparse-safe."""
    found: set[str] = set()
    seen = {rel}
    queue = _owner.deque([rel])
    while queue:
        current = queue.popleft()
        if not current.endswith((".gd", ".cs")):
            continue
        try:
            raw = _owner._read_bytes(root, current)
        except _owner.codec.CodecError:
            continue
        if raw is None:
            continue
        for match in _owner.RES_RE.findall(raw.decode("utf-8", errors="replace")):
            for candidate in (match, "Tests.Godot/" + match):
                path = _owner._try_path(candidate)
                if path and _owner._file_exists(root, path):
                    if path not in seen:
                        seen.add(path)
                        found.add(path)
                        if path.startswith(_owner.TEST_INFRA_PREFIXES) and len(seen) < _owner.MAX_IMPORT_SCAN:
                            queue.append(path)
                    break
    found.discard(rel)
    return sorted(found)


def _process_manifest(_owner, graph: _Graph, root: Path, rel: str, doc: dict, raw: bytes) -> None:
    mvg_id = doc.get("mvg_id") if type(doc.get("mvg_id")) is str and doc.get("mvg_id").strip() else Path(rel).stem
    part = f"manifest:{mvg_id}"
    auth = f"manifest:{rel}"
    graph.manifests[mvg_id] = rel
    mk = graph.node("manifest", mvg_id, partition=part, authority=auth)
    graph.add_input("manifest", rel, [part], raw, doc, "canonical_json")
    tests = _manifest_flows._link_manifest_tests(_owner, graph, root, doc, part, auth)
    _manifest_flows._link_manifest_flows(_owner, graph, root, doc, part, auth, mk, tests)


def _contract_index(_owner, graph: _Graph, root: Path) -> dict[str, set[str]]:
    if graph.contract_index is not None:
        return graph.contract_index
    index: dict[str, set[str]] = {}
    pending = [_owner.CONTRACTS_DIR]
    while pending:
        current = pending.pop()
        files, dirs, _safe = _owner._safe_listdir(root, current)
        pending.extend(f"{current}/{name}" for name in reversed(dirs))
        for name in files:
            if not name.endswith(".cs"):
                continue
            rel = f"{current}/{name}"
            try:
                raw = _owner._read_bytes(root, rel)
            except _owner.codec.CodecError:
                continue
            if raw is None:
                continue
            stem = name[:-3]
            index.setdefault(stem, set()).add(rel)
            match = _owner.NAMESPACE_RE.search(raw.decode("utf-8", errors="replace"))
            if match:
                index.setdefault(f"{match.group(1)}.{stem}", set()).add(rel)
    graph.contract_index = index
    return index


def _resolve_contract_symbol(_owner, graph: _Graph, root: Path, value: str) -> list[str]:
    symbol = value.strip()
    if symbol.endswith(".cs"):
        symbol = symbol[:-3]
    if not _owner.SYMBOL_RE.fullmatch(symbol):
        return []
    index = _owner._contract_index(graph, root)
    hits = index.get(symbol)
    if not hits and "." in symbol:
        hits = index.get(symbol.rsplit(".", 1)[-1])
    return sorted(hits or [])
