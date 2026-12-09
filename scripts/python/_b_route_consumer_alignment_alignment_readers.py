"""Alignment readers."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _diag(_owner, code: codec.ReasonCode, stage: codec.Stage, entity_id: str | None, expected: Any, actual: Any, resume_ref: str | None) -> dict[str, Any]:
    return _owner.codec.Diagnostic(code, stage, entity_id, expected, actual, resume_ref).to_dict()


def _sha256_bytes(_owner, raw: bytes) -> str:
    return "sha256:" + _owner.hashlib.sha256(raw).hexdigest()


def _safe_read_bytes(_owner, root: Path, rel: str, *, allow_logs: bool) -> bytes:
    """Safely read a repository-relative file via safe_input + ancestor no_reparse + lexists."""
    target = _owner.inventory.safe_input(root, rel, allow_logs=allow_logs)
    _owner.observability._check_ancestors_no_reparse(root, target)
    if not _owner.os.path.lexists(target):
        raise FileNotFoundError(rel)
    _owner.inventory.no_reparse(target)
    if target.is_dir():
        raise IsADirectoryError(rel)
    return target.read_bytes()


def _safe_existing_file(_owner, root: Path, rel: str, *, allow_logs: bool) -> tuple[bool, codec.ReasonCode | None, str | None]:
    """Check whether rel is an existing non-reparse regular file under root."""
    try:
        target = _owner.inventory.safe_input(root, rel, allow_logs=allow_logs)
        _owner.observability._check_ancestors_no_reparse(root, target)
        if not _owner.os.path.lexists(target):
            return False, _owner.codec.ReasonCode.FILE_NOT_FOUND, f"missing: {rel}"
        _owner.inventory.no_reparse(target)
        if not target.is_file():
            return False, _owner.codec.ReasonCode.READ_ERROR, f"not a regular file: {rel}"
        return True, None, None
    except ValueError as exc:
        return False, _owner.codec.ReasonCode.UNSAFE_PATH, str(exc)[:200]
    except OSError as exc:
        return False, _owner.codec.ReasonCode.READ_ERROR, str(exc)[:200]


def _classify_read_exc(_owner, exc: Exception) -> codec.ReasonCode:
    if isinstance(exc, ValueError):
        return _owner.codec.ReasonCode.UNSAFE_PATH
    if isinstance(exc, FileNotFoundError):
        return _owner.codec.ReasonCode.FILE_NOT_FOUND
    if isinstance(exc, UnicodeDecodeError):
        return _owner.codec.ReasonCode.INVALID_UTF8
    return _owner.codec.ReasonCode.READ_ERROR


def _safe_dir_ready(_owner, root: Path, rel_dir: str) -> tuple[Path | None, dict[str, Any] | None]:
    """Validate a repo-relative directory via safe_input + ancestor no_reparse before listing."""
    try:
        target = _owner.inventory.safe_input(root, rel_dir, allow_logs=False)
        _owner.observability._check_ancestors_no_reparse(root, target)
        if not _owner.os.path.lexists(target):
            return None, None
        _owner.inventory.no_reparse(target)
        if not target.is_dir():
            return None, _owner._diag(
                _owner.codec.ReasonCode.READ_ERROR,
                _owner.codec.Stage.PATH,
                rel_dir,
                f"regular directory {rel_dir}",
                "not_a_directory",
                rel_dir,
            )
        return target, None
    except ValueError as exc:
        return None, _owner._diag(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            _owner.codec.Stage.PATH,
            rel_dir,
            f"safe directory {rel_dir} without symlink/reparse",
            str(exc)[:200],
            rel_dir,
        )
    except OSError as exc:
        return None, _owner._diag(
            _owner.codec.ReasonCode.READ_ERROR,
            _owner.codec.Stage.PATH,
            rel_dir,
            f"readable directory {rel_dir}",
            str(exc)[:200],
            rel_dir,
        )


def _extract_python_ast_info(_owner, raw: bytes) -> tuple[set[str], set[str], set[str], set[str], int]:
    """Return (top_and_nested_defs, imported_modules, identifiers, string_literals, stmt_count)."""
    dg = _owner.codec.raw_digest(raw)
    with _owner._ALIGN_CACHE_LOCK:
        cached = _owner._PY_AST_INFO_CACHE.get(dg)
    if cached is not None:
        c_defs, c_imp, c_names, c_strs, c_cnt = cached
        return set(c_defs), set(c_imp), set(c_names), set(c_strs), c_cnt
    tree = _owner.ast.parse(raw.decode("utf-8-sig"))
    defs: set[str] = set()
    imports: set[str] = set()
    names: set[str] = set()
    strings: set[str] = set()
    non_doc_stmts = 0

    for node in tree.body:
        if isinstance(node, _owner.ast.Expr) and isinstance(node.value, _owner.ast.Constant) and isinstance(node.value.value, str):
            continue
        if isinstance(node, _owner.ast.Pass):
            continue
        non_doc_stmts += 1

    for node in _owner.ast.walk(tree):
        if isinstance(node, (_owner.ast.FunctionDef, _owner.ast.AsyncFunctionDef, _owner.ast.ClassDef)):
            defs.add(node.name)
            names.add(node.name)
        elif isinstance(node, _owner.ast.ImportFrom):
            if node.module:
                imports.add(node.module.split(".")[0])
                imports.add(node.module)
                names.add(node.module.split(".")[0])
            for alias in node.names:
                names.add(alias.name)
                if alias.asname:
                    names.add(alias.asname)
        elif isinstance(node, _owner.ast.Import):
            for alias in node.names:
                imports.add(alias.name.split(".")[0])
                imports.add(alias.name)
                names.add(alias.name.split(".")[0])
        elif isinstance(node, _owner.ast.Name):
            names.add(node.id)
        elif isinstance(node, _owner.ast.Attribute):
            names.add(node.attr)
        elif isinstance(node, _owner.ast.Constant) and isinstance(node.value, str):
            strings.add(node.value)
            if node.value in _owner.PUBLIC_CONTRACT_MODULES:
                imports.add(node.value)
    with _owner._ALIGN_CACHE_LOCK:
        if len(_owner._PY_AST_INFO_CACHE) >= 256:
            _owner._PY_AST_INFO_CACHE.clear()
        _owner._PY_AST_INFO_CACHE[dg] = (frozenset(defs), frozenset(imports), frozenset(names), frozenset(strings), non_doc_stmts)
    return defs, imports, names, strings, non_doc_stmts
