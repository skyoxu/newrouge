"""Governance text tools."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _collect_dev_cli_subparsers(_owner) -> dict[str, set[str]]:
    """Introspect real dev_cli.build_parser() subcommands and their registered flags."""
    import dev_cli

    parser = dev_cli.build_parser()
    result: dict[str, set[str]] = {}
    for action in parser._actions:
        if hasattr(action, "choices") and isinstance(action.choices, dict):
            for sub_name, sub_parser in action.choices.items():
                if not hasattr(sub_parser, "_actions"):
                    continue
                flags: set[str] = set()
                for sub_act in sub_parser._actions:
                    for opt in getattr(sub_act, "option_strings", ()):
                        flags.add(opt)
                result[str(sub_name)] = flags
    return result


def _extract_adr_body_status(_owner, text: str) -> str:
    """Strictly parse ADR Status lines; preserve conflicts & unrecognized statuses (never as accepted)."""
    declarations: list[str] = []
    for _line_no, line in _owner.inventory.markdown_status_lines(text):
        match = _owner.re.match(r"^\s*(?:[-*]\s+)?(?:\*\*)?(?:status|状态)(?:\*\*)?\s*[:：]\s*(.+?)\s*$", line, _owner.re.I)
        if not match:
            continue
        raw_val = match[1].strip("*` ").casefold()
        token = _owner.re.fullmatch(
            r"(accepted|proposed|superseded|deprecated|rejected|draft)(?:\s*[（(][^）)]*[）)])?",
            raw_val,
        )
        if token:
            declarations.append(token[1])
        else:
            declarations.append("unrecognized")
    if not declarations:
        return "missing"
    states = set(declarations)
    if len(states) > 1:
        return "conflict"
    return next(iter(states))


def _check_workflow_md_immutability(_owner, root: Path) -> tuple[bool, list[dict[str, Any]]]:
    """Read-only verification of workflow.md: CRLF-normalized HEAD comparison + b-route injection scan."""
    diags: list[dict[str, _owner.Any]] = []
    mutated = False
    try:
        wf_raw = _owner._safe_read_bytes(root, "workflow.md", allow_logs=False)
    except (OSError, ValueError) as exc:
        diags.append(_owner._diag(
            _owner._classify_read_exc(exc),
            _owner.codec.Stage.PATH,
            "workflow.md",
            "readable workflow.md without reparse",
            str(exc)[:200],
            "workflow.md",
        ))
        return False, diags

    wf_norm = wf_raw.replace(b"\r\n", b"\n")
    if b"b-route-consumer-alignment" in wf_norm:
        mutated = True
        diags.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "workflow.md",
            "workflow.md must not contain injected b-route-consumer-alignment CLI commands",
            "b_route_cli_injected",
            "workflow.md",
        ))

    git_dir = root / ".git"
    if _owner.os.path.lexists(git_dir):
        try:
            proc = _owner.subprocess.run(
                ["git", "-C", str(root), "show", "HEAD:workflow.md"],
                capture_output=True,
                check=False,
                timeout=15,
            )
            if proc.returncode == 0:
                head_norm = proc.stdout.replace(b"\r\n", b"\n")
                if wf_norm != head_norm:
                    mutated = True
                    diags.append(_owner._diag(
                        _owner.codec.ReasonCode.CONFLICT,
                        _owner.codec.Stage.CONTENT,
                        "workflow.md",
                        _owner._sha256_bytes(head_norm),
                        {"disk_lf_sha256": _owner._sha256_bytes(wf_norm), "reason": "workflow_md_mutated_vs_head"},
                        "workflow.md",
                    ))
        except (OSError, _owner.subprocess.SubprocessError) as exc:
            diags.append(_owner._diag(
                _owner.codec.ReasonCode.READ_ERROR,
                _owner.codec.Stage.CONTENT,
                "workflow.md",
                "readable git HEAD:workflow.md",
                str(exc)[:200],
                "workflow.md",
            ))
    return mutated, diags


def _parse_adr_index_sections(_owner, index_text: str) -> list[tuple[str, str]]:
    """Split ADR_INDEX_GODOT.md into (heading, body) for EVERY '## ' section (including tail sections)."""
    sections: list[tuple[str, str]] = []
    cur_heading: str | None = None
    cur_lines: list[str] = []
    for line in index_text.splitlines():
        if line.startswith("## "):
            if cur_heading is not None:
                sections.append((cur_heading, "\n".join(cur_lines)))
            cur_heading = line[3:].strip()
            cur_lines = []
        elif cur_heading is not None:
            cur_lines.append(line)
    if cur_heading is not None:
        sections.append((cur_heading, "\n".join(cur_lines)))
    return sections
