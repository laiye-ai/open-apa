"""TaskSpec definition and manifest parsing (YAML/JSON, single or batch)."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import yaml

from agent_core.cli.attachments import TaskAttachment


class TaskLoaderError(Exception):
    """Raised on malformed manifests."""


@dataclass
class PrepareStep:
    path: Optional[Path] = None       # path-based: read the file and exec
    inline: Optional[str] = None      # inline code block

    def __post_init__(self) -> None:
        if (self.path is None) == (self.inline is None):
            raise TaskLoaderError(
                "Each prepare step must specify exactly one of `path` or `inline`."
            )


@dataclass
class TaskSpec:
    instruction: str
    attachments: List[TaskAttachment] = field(default_factory=list)
    name: Optional[str] = None
    max_steps: Optional[int] = None
    log_output_dir: Optional[Path] = None
    prepare_code: List[PrepareStep] = field(default_factory=list)


def load_manifest(path: Union[str, Path]) -> List[TaskSpec]:
    """Read a YAML/JSON manifest. Returns 1..N TaskSpec items.

    A manifest can be:
      - a single-task mapping with top-level `instruction:` (returns [spec])
      - a batch mapping with `tasks: [...]` (returns one spec per item)
    """
    path = Path(path)
    if not path.exists():
        raise TaskLoaderError(f"Manifest not found: {path}")

    raw = path.read_text(encoding='utf-8')
    ext = path.suffix.lower()
    try:
        if ext == '.json':
            data = json.loads(raw)
        elif ext in ('.yaml', '.yml'):
            data = yaml.safe_load(raw)
        else:
            raise TaskLoaderError(
                f"Unsupported manifest extension: {ext}. Use .yaml/.yml/.json."
            )
    except (yaml.YAMLError, json.JSONDecodeError) as e:
        raise TaskLoaderError(f"Failed to parse manifest {path}: {e}") from e

    if not isinstance(data, dict):
        raise TaskLoaderError("Manifest root must be a mapping.")

    base_dir = path.parent

    if 'tasks' in data:
        tasks = data.get('tasks') or []
        if not isinstance(tasks, list):
            raise TaskLoaderError("`tasks` must be a list.")
        return [_build_spec(t, base_dir, idx) for idx, t in enumerate(tasks)]

    # single-task manifest
    return [_build_spec(data, base_dir, 0)]


def _build_spec(entry: Dict[str, Any], base_dir: Path, idx: int) -> TaskSpec:
    if not isinstance(entry, dict):
        raise TaskLoaderError(f"Task #{idx} is not a mapping.")

    instruction = entry.get('task') or entry.get('instruction')
    if not isinstance(instruction, str) or not instruction.strip():
        raise TaskLoaderError(f"Task #{idx} missing non-empty `task` or `instruction`.")

    name = entry.get('name')
    if name is not None and not isinstance(name, str):
        raise TaskLoaderError(f"Task #{idx} `name` must be a string.")

    max_steps = entry.get('max_steps')
    if max_steps is not None:
        if not isinstance(max_steps, int) or max_steps < 1:
            raise TaskLoaderError(f"Task #{idx} `max_steps` must be a positive int.")

    output_dir_raw = entry.get('log_output_dir') or entry.get('output_dir')
    output_dir = _resolve_path(output_dir_raw, base_dir) if output_dir_raw else None

    attachments = _build_attachments(entry.get('attachments') or [], base_dir, idx)
    prepare_code = _build_prepare(entry.get('prepare_code') or [], base_dir, idx)

    return TaskSpec(
        instruction=instruction,
        attachments=attachments,
        name=name,
        max_steps=max_steps,
        log_output_dir=output_dir,
        prepare_code=prepare_code,
    )


def _build_attachments(items: List[Any], base_dir: Path, task_idx: int) -> List[TaskAttachment]:
    out: List[TaskAttachment] = []
    for i, raw in enumerate(items):
        if isinstance(raw, str):
            out.append(TaskAttachment(path=_resolve_path(raw, base_dir)))
            continue
        if not isinstance(raw, dict):
            raise TaskLoaderError(
                f"Task #{task_idx} attachment #{i} must be a string or mapping."
            )
        p = raw.get('path')
        if not p:
            raise TaskLoaderError(
                f"Task #{task_idx} attachment #{i} missing `path`."
            )
        kind = raw.get('kind') or 'auto'
        if kind not in ('auto', 'image', 'text'):
            raise TaskLoaderError(
                f"Task #{task_idx} attachment #{i} invalid kind: {kind!r}."
            )
        label = raw.get('label')
        out.append(TaskAttachment(
            path=_resolve_path(p, base_dir),
            kind=kind,
            label=label,
        ))
    return out


def _build_prepare(items: List[Any], base_dir: Path, task_idx: int) -> List[PrepareStep]:
    out: List[PrepareStep] = []
    for i, raw in enumerate(items):
        if isinstance(raw, str):
            # Treat bare string as inline code, matching klick_runner.py's task_list style.
            out.append(PrepareStep(inline=raw))
            continue
        if not isinstance(raw, dict):
            raise TaskLoaderError(
                f"Task #{task_idx} prepare_code #{i} must be a string or mapping."
            )
        if 'path' in raw and raw['path']:
            out.append(PrepareStep(path=_resolve_path(raw['path'], base_dir)))
        elif 'inline' in raw and raw['inline']:
            out.append(PrepareStep(inline=str(raw['inline'])))
        else:
            raise TaskLoaderError(
                f"Task #{task_idx} prepare_code #{i} must have `path` or `inline`."
            )
    return out


def _resolve_path(p: Union[str, Path], base_dir: Path) -> Path:
    path = Path(p)
    if not path.is_absolute():
        path = (base_dir / path).resolve()
    return path


def spec_from_inline(instruction: str) -> TaskSpec:
    """Build a TaskSpec from a single inline string (no manifest)."""
    return TaskSpec(instruction=instruction)


def spec_from_text_file(path: Union[str, Path]) -> TaskSpec:
    """Build a TaskSpec from a plain-text file (no manifest)."""
    p = Path(path)
    text = p.read_text(encoding='utf-8')
    return TaskSpec(instruction=text, name=p.stem)
