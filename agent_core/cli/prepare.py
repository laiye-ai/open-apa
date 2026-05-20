"""Execute task prepare_code (path-based or inline) before agent run."""
from __future__ import annotations

import logging
import time
from typing import List

from agent_core.cli.task_loader import PrepareStep


logger = logging.getLogger("openapa.prepare")


class PrepareDeniedError(Exception):
    """Raised when prepare steps are present but execution was not authorized."""


def run_prepare(
    steps: List[PrepareStep],
    allow: bool,
    inter_step_sleep: float = 2.0,
) -> None:
    """Execute every PrepareStep in order via exec().

    Args:
        steps: List of PrepareStep to run.
        allow: Caller must opt in (default off in CLI) because exec runs arbitrary
            Python supplied by the manifest author.
        inter_step_sleep: Sleep between steps to allow UI to settle.
    """
    if not steps:
        return
    if not allow:
        raise PrepareDeniedError(
            f"Task carries {len(steps)} prepare_code step(s), but `--allow-prepare` "
            f"was not set. Re-run with --allow-prepare to permit exec()."
        )

    for i, step in enumerate(steps):
        code = _step_source(step)
        logger.info(f"[prepare] step {i + 1}/{len(steps)} (chars={len(code)})")
        exec(code, globals(), {})
        time.sleep(inter_step_sleep)


def _step_source(step: PrepareStep) -> str:
    if step.inline is not None:
        return step.inline
    if step.path is not None:
        return step.path.read_text(encoding='utf-8')
    raise ValueError("PrepareStep has neither inline nor path")
