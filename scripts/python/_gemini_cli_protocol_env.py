"""Environment, command, settings, and auth helpers for Gemini/Antigravity CLI protocol."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping


def gemini_command_impl(
    m: Any,
    executable: str,
    model: str,
    *,
    has_schema: bool = False,
) -> list[str]:
    exact_model = m._valid_exact_model(model)
    if m.cli_flavor(executable) == "agy":
        args = [
            "--sandbox",
            "--disable-slash-commands",
            "--model",
            exact_model,
            "--input-format",
            "stream-json",
            "--output-format",
            "stream-json",
        ]
        if has_schema:
            args.extend(["--json-schema", "../schema.json"])
    else:
        args = [
            "-m",
            exact_model,
            "--output-format",
            "stream-json",
            "--raw-output",
            "--accept-raw-output-risk",
            "--skip-trust",
        ]
    if executable.casefold().endswith(".py"):
        return [m.sys.executable, "-B", executable, *args]
    return [executable, *args]


def _candidate_user_homes_impl(m: Any, env: Mapping[str, str] | None = None) -> list[Path]:
    source_env = m.os.environ if env is None else env
    homes: list[Path] = []
    seen: set[str] = set()

    def add(raw: str | Path | None) -> None:
        if not raw:
            return
        text = str(raw).strip()
        if not text:
            return
        path = Path(text)
        key = str(path)
        if key not in seen:
            seen.add(key)
            homes.append(path)

    add(source_env.get("HOME"))
    if m.os.name == "nt":
        add(source_env.get("USERPROFILE"))
    else:
        try:
            import pwd

            add(pwd.getpwuid(m.os.getuid()).pw_dir)
        except (ImportError, KeyError, AttributeError, OSError):
            pass
    try:
        add(Path.home())
    except RuntimeError:
        pass
    return homes


def _locate_auth_source_dir_impl(m: Any, env: Mapping[str, str] | None = None) -> Path | None:
    source_env = m.os.environ if env is None else env
    explicit = str(source_env.get("NEWROGUE_GEMINI_AUTH_SRC") or "").strip()
    if explicit:
        explicit_path = Path(explicit)
        dot_dir = explicit_path if explicit_path.name == ".gemini" else (explicit_path / ".gemini")
        return dot_dir if dot_dir.is_dir() else None
    for home_dir in m._candidate_user_homes(source_env):
        dot_dir = home_dir / ".gemini"
        if dot_dir.is_dir():
            return dot_dir
    return None


def find_gemini_executable_impl(m: Any, env: Mapping[str, str] | None = None) -> str:
    source_env = m.os.environ if env is None else env
    override = str(source_env.get("NEWROGUE_GEMINI_BIN") or "").strip()
    if override:
        override_path = Path(override)
        if override_path.is_file():
            return str(override_path.resolve())
        found_override = m.shutil.which(override, path=source_env.get("PATH"))
        if found_override:
            return found_override
        raise ValueError("Gemini CLI override in NEWROGUE_GEMINI_BIN does not exist")

    auth_dir = m._locate_auth_source_dir(source_env)
    prefer_agy = bool(
        auth_dir is not None
        and (auth_dir / "antigravity-cli" / "antigravity-oauth-token").is_file()
    )

    path_arg = source_env.get("PATH")
    agy_names = ("agy.exe", "agy.cmd", "agy") if m.os.name == "nt" else ("agy",)
    gemini_names = ("gemini.cmd", "gemini") if m.os.name == "nt" else ("gemini", "gemini.cmd")
    ordered_names = (*agy_names, *gemini_names) if prefer_agy else (*gemini_names, *agy_names)
    for name in ordered_names:
        found = m.shutil.which(name, path=path_arg)
        if found:
            return found

    agy_homes: list[Path] = []
    gemini_homes: list[Path] = []
    for home_dir in m._candidate_user_homes(source_env):
        if m.os.name == "nt":
            agy_homes.append(home_dir / "AppData" / "Local" / "agy" / "bin" / "agy.exe")
            agy_homes.append(home_dir / ".local" / "bin" / "agy.exe")
            gemini_homes.append(home_dir / "AppData" / "Roaming" / "npm" / "gemini.cmd")
            gemini_homes.append(home_dir / ".local" / "bin" / "gemini.cmd")
        else:
            agy_homes.append(home_dir / ".local" / "bin" / "agy")
            gemini_homes.append(home_dir / ".local" / "bin" / "gemini")
    ordered_candidates = [*agy_homes, *gemini_homes] if prefer_agy else [*gemini_homes, *agy_homes]
    for candidate in ordered_candidates:
        if candidate.is_file():
            return str(candidate)
    raise ValueError("Gemini CLI is unavailable; set NEWROGUE_GEMINI_BIN or add agy/gemini to PATH")


def build_isolated_settings_impl(m: Any, runtime_reasoning_effort: str) -> dict[str, Any]:
    m._require(runtime_reasoning_effort in ("low", "high"), "unsupported_runtime_reasoning_effort")
    thinking_budget = 24576 if runtime_reasoning_effort == "high" else 1024
    thinking_level = "HIGH" if runtime_reasoning_effort == "high" else "LOW"
    return {
        "security": {
            "auth": {
                "selectedType": "oauth-personal",
            },
        },
        "tools": {
            "core": [],
            "allowed": [],
        },
        "mcpServers": {},
        "admin": {
            "extensions": {"enabled": False},
            "mcp": {"enabled": False},
        },
        "context": {
            "fileName": [],
        },
        "general": {
            "checkpointing": {"enabled": False},
        },
        "modelConfigs": {
            "customOverrides": [
                {
                    "match": {"model": "chat-base-2.5"},
                    "modelConfig": {
                        "generateContentConfig": {
                            "thinkingConfig": {
                                "thinkingBudget": thinking_budget,
                            },
                        },
                    },
                },
                {
                    "match": {"model": "chat-base-3"},
                    "modelConfig": {
                        "generateContentConfig": {
                            "thinkingConfig": {
                                "thinkingLevel": thinking_level,
                            },
                        },
                    },
                },
            ],
        },
    }


def build_system_markdown_impl(
    m: Any,
    system_instruction: str,
    schema: dict[str, Any] | None,
) -> bytes:
    base = system_instruction.strip()
    m._require(bool(base), "system_instruction_missing")
    if schema is None:
        return (base + "\n").encode("utf-8")
    schema_json = m._canonical_bytes(schema).decode("utf-8")
    return (base + "\n\nRequested JSON Schema:\n" + schema_json + "\n").encode("utf-8")


def _copy_oauth_credentials_impl(
    m: Any,
    gemini_dot_dir: Path,
    *,
    env: Mapping[str, str] | None = None,
    include_agy: bool = False,
) -> None:
    auth_src = m._locate_auth_source_dir(env)
    if auth_src is not None:
        for filename in ("oauth_creds.json", "google_accounts.json"):
            src_file = auth_src / filename
            if src_file.is_file():
                dst_file = gemini_dot_dir / filename
                dst_file.write_bytes(src_file.read_bytes())
                try:
                    m.os.chmod(dst_file, 0o600)
                except OSError:
                    pass
        if include_agy:
            agy_tok_src = auth_src / "antigravity-cli" / "antigravity-oauth-token"
            if agy_tok_src.is_file():
                agy_dir = gemini_dot_dir / "antigravity-cli"
                agy_dir.mkdir(parents=True, exist_ok=True)
                agy_tok_dst = agy_dir / "antigravity-oauth-token"
                agy_tok_dst.write_bytes(agy_tok_src.read_bytes())
                try:
                    m.os.chmod(agy_tok_dst, 0o600)
                except OSError:
                    pass
    if include_agy:
        agy_dir = gemini_dot_dir / "antigravity-cli"
        agy_dir.mkdir(parents=True, exist_ok=True)
        (agy_dir / "settings.json").write_bytes(
            m._canonical_bytes({"toolPermission": "request-review"}) + b"\n"
        )


def _build_child_env_impl(
    m: Any,
    *,
    gemini_home: Path,
    system_settings_path: Path,
    system_md_path: Path,
    executable: str,
    base_env: Mapping[str, str] | None = None,
) -> dict[str, str]:
    raw_env = m.os.environ if base_env is None else base_env
    scrub_upper = {key.upper() for key in m.SCRUBBED_CHILD_ENV_KEYS}
    source_env = {
        key: val
        for key, val in raw_env.items()
        if key not in m.SCRUBBED_CHILD_ENV_KEYS and key.upper() not in scrub_upper
    }

    path_entries = [p for p in str(source_env.get("PATH") or "").split(m.os.pathsep) if p]
    exe_parent = str(Path(executable).resolve().parent)
    if exe_parent and exe_parent not in path_entries:
        path_entries.insert(0, exe_parent)
    if m.os.name != "nt":
        for std_dir in ("/usr/local/bin", "/usr/bin", "/bin"):
            if Path(std_dir).is_dir() and std_dir not in path_entries:
                path_entries.append(std_dir)
    source_env["PATH"] = m.os.pathsep.join(path_entries)
    source_env["HOME"] = str(gemini_home)
    source_env["USERPROFILE"] = str(gemini_home)
    source_env["GEMINI_CLI_HOME"] = str(gemini_home)
    source_env["GEMINI_CLI_SYSTEM_SETTINGS_PATH"] = str(system_settings_path)
    source_env["GEMINI_SYSTEM_MD"] = str(system_md_path)
    source_env["NO_COLOR"] = "1"
    source_env["CI"] = "1"
    source_env["PYTHONDONTWRITEBYTECODE"] = "1"
    return source_env
