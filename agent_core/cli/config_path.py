"""Resolve which YAML config file a CLI command should use.

Search order (first hit wins):
  1. Explicit --config / -c argument
  2. OPENAPA_CONFIG environment variable
  3. ~/.openapa/conf.yaml (user-global)

CWD-relative `./conf/conf.yaml` is intentionally NOT in the search order:
the CLI is installed globally, and reading config from wherever the shell
happens to be is a recipe for surprising behavior. Use `-c` or
$OPENAPA_CONFIG when a project-specific config is needed.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import List, Optional, Tuple


USER_GLOBAL = Path.home() / '.openapa' / 'conf.yaml'


class ConfigNotFoundError(FileNotFoundError):
    """Raised when no config file can be located."""


def candidate_paths(cli_value: Optional[str]) -> List[Tuple[str, Path]]:
    """Return (source_label, path) pairs in priority order."""
    out: List[Tuple[str, Path]] = []
    if cli_value:
        out.append(('--config', Path(cli_value)))
    env = os.environ.get('OPENAPA_CONFIG')
    if env:
        out.append(('OPENAPA_CONFIG env var', Path(env)))
    out.append(('~/.openapa/conf.yaml', USER_GLOBAL))
    return out


def resolve(cli_value: Optional[str]) -> Path:
    """Pick the first existing candidate. Raise ConfigNotFoundError otherwise."""
    candidates = candidate_paths(cli_value)
    for _label, path in candidates:
        if path.exists():
            return path
    raise ConfigNotFoundError(_render_not_found(candidates))


def default_write_path(cli_value: Optional[str]) -> Path:
    """Where `openapa config init` writes when no -c given.

    Defaults to ~/.openapa/conf.yaml so a global install works out of the box.
    If the user passes -c, that wins.
    """
    if cli_value:
        return Path(cli_value)
    return USER_GLOBAL


def _render_not_found(candidates: List[Tuple[str, Path]]) -> str:
    lines = ["config file not found. Tried (in order):"]
    for label, path in candidates:
        lines.append(f"  - {label}: {path}")
    lines.append("")
    lines.append("Create one with:")
    lines.append("  openapa config init             # writes ~/.openapa/conf.yaml")
    lines.append("  openapa config set model.api_key sk-xxxx")
    lines.append("")
    lines.append("Or point -c (or $OPENAPA_CONFIG) at an existing file:")
    lines.append("  openapa run \"...\" -c path/to/conf.yaml")
    return "\n".join(lines)
