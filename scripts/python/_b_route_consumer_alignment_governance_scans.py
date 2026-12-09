"""Governance scans."""

from __future__ import annotations

def _collect_governance_paths(_owner, diagnostics, root):
    b_route_owning_docs: list[str] = []
    wf_dir, wf_dir_err = _owner._safe_dir_ready(root, "docs/workflows")
    if wf_dir_err is not None:
        diagnostics.append(wf_dir_err)
    elif wf_dir is not None:
        for item in sorted(wf_dir.glob("b-route-*.md")):
            b_route_owning_docs.append(f"docs/workflows/{item.name}")

    example_docs: list[str] = []
    ex_dir, ex_dir_err = _owner._safe_dir_ready(root, "examples")
    if ex_dir_err is not None:
        diagnostics.append(ex_dir_err)
    elif ex_dir is not None:
        for item in sorted(ex_dir.rglob("*.md")):
            example_docs.append(item.relative_to(root).as_posix())

    checked_docs: list[str] = [
        "AGENTS.md",
        "docs/workflows/stable-public-entrypoints.md",
        "docs/workflows/script-entrypoints-index.md",
        "docs/workflows/mvg-integration-acceptance.md",
        *b_route_owning_docs,
        *_owner.GOVERNED_SKILLS,
        *example_docs,
    ]
    seen_docs: list[str] = []
    for doc_rel in checked_docs:
        if doc_rel not in seen_docs:
            seen_docs.append(doc_rel)
    return seen_docs


def _audit_governance_file_links(_owner, root, doc_rel, broken_links, text):
    base_dir = _owner.Path(doc_rel).parent
    for match in _owner._MD_LINK_RE.finditer(text):
        href = match.group(1).strip()
        if not href or href.startswith(("http://", "https://", "mailto:", "file://", "#")):
            continue
        if any(ch in href for ch in ("<", ">", "*", "{", "}")):
            continue
        resolved_rel = _owner.Path(_owner.os.path.normpath((base_dir / href).as_posix())).as_posix()
        if resolved_rel.startswith(".."):
            broken_links.append({"doc": doc_rel, "link": href, "reason": "escapes_repo"})
            continue
        try:
            is_log_link = resolved_rel == "logs" or resolved_rel.startswith("logs/")
            target = _owner.inventory.safe_input(root, resolved_rel, allow_logs=is_log_link)
            _owner.observability._check_ancestors_no_reparse(root, target)
            if not is_log_link:
                if not _owner.os.path.lexists(target):
                    broken_links.append({"doc": doc_rel, "link": href, "resolved": resolved_rel, "reason": "missing"})
                else:
                    _owner.inventory.no_reparse(target)
        except (ValueError, OSError) as exc:
            broken_links.append({"doc": doc_rel, "link": href, "reason": str(exc)[:120]})


def _audit_governance_cli_lines(_owner, subparsers, doc_rel, invalid_cli_flags, text):
    for line_no, line in enumerate(text.splitlines(), 1):
        if _owner._FORBIDDEN_FLAG_LINE_RE.search(line):
            continue
        for cmd_match in _owner._DEV_CLI_CMD_RE.finditer(line):
            sub_name = cmd_match.group(1)
            tail = cmd_match.group(2)
            if sub_name not in subparsers:
                invalid_cli_flags.append({
                    "doc": doc_rel,
                    "line": line_no,
                    "subcommand": sub_name,
                    "reason": "unregistered_subcommand",
                })
                continue
            known_flags = subparsers[sub_name]
            segment = _owner.re.split(r"[;。；，]|&&|\|\|", tail, maxsplit=1)[0]
            for flag_match in _owner._FLAG_TOKEN_RE.finditer(segment):
                flag = flag_match.group(1)
                if flag in ("--help", "--"):
                    continue
                if flag not in known_flags:
                    invalid_cli_flags.append({
                        "doc": doc_rel,
                        "line": line_no,
                        "subcommand": sub_name,
                        "flag": flag,
                        "reason": "unknown_flag",
                    })


def _audit_skill_declarations(_owner, doc_rel, bare_adr_0038_hits, fence_errors, per_skill_failures, text):
    for line_no, line in enumerate(text.splitlines(), 1):
        if _owner._BARE_ADR_0038_RE.search(line):
            bare_adr_0038_hits.append({"doc": doc_rel, "line": line_no, "text": line.strip()[:160]})

    # 4. Verify code-fence balance and zero literal escaped '\n' artifacts on Skills and consumer alignment doc.
    if doc_rel in _owner.GOVERNED_SKILLS or doc_rel == _owner.MIGRATION_DOC_PATH:
        fence_count = sum(1 for ln in text.splitlines() if _owner._FENCE_LINE_RE.match(ln))
        if fence_count % 2 != 0:
            fence_errors.append({"doc": doc_rel, "reason": "unbalanced_code_fence", "fence_lines": fence_count})
        for line_no, ln in enumerate(text.splitlines(), 1):
            if _owner._LITERAL_ESCAPED_NEWLINE_RE.search(ln):
                fence_errors.append({
                    "doc": doc_rel,
                    "line": line_no,
                    "reason": "literal_escaped_newline_artifact",
                    "text": ln.strip()[:120],
                })

    # 5. Per-Skill mandatory boundary coverage (emptying/stripping ANY single Skill fails AC-3).
    if doc_rel in _owner.PER_SKILL_REQUIRED_TOKENS:
        missing_skill_tokens = [tok for tok in _owner.PER_SKILL_REQUIRED_TOKENS[doc_rel] if tok not in text]
        if not text.strip() or missing_skill_tokens:
            per_skill_failures.append({
                "skill": doc_rel,
                "empty": not bool(text.strip()),
                "missing_tokens": missing_skill_tokens,
            })


def _append_governance_text_diagnostics(
    _owner, diagnostics, broken_links, invalid_cli_flags, bare_adr_0038_hits, fence_errors,
    per_skill_failures,
):
    for item in broken_links:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
            _owner.codec.Stage.REFERENCE,
            item["doc"],
            "resolvable repository link",
            item,
            item["doc"],
        ))
    for item in invalid_cli_flags:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.INVALID_ARGUMENT,
            _owner.codec.Stage.CONTENT,
            f"{item['doc']}::{item['subcommand']}",
            "registered dev_cli subcommand and argparse flag",
            item,
            item["doc"],
        ))
    for hit in bare_adr_0038_hits:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.INVALID_REFERENCE,
            _owner.codec.Stage.CONTENT,
            hit["doc"],
            "explicit full filenames ADR-0038-semantic-delivery-topology.md and ADR-0038-mvg-candidate-admission.md",
            hit,
            hit["doc"],
        ))
    for err in fence_errors:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            _owner.codec.Stage.CONTENT,
            err["doc"],
            "balanced markdown code fences without literal escaped \\n artifacts",
            err,
            err["doc"],
        ))
    for fail in per_skill_failures:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.CONTENT,
            fail["skill"],
            list(_owner.PER_SKILL_REQUIRED_TOKENS.get(fail["skill"], ())),
            fail,
            fail["skill"],
        ))
