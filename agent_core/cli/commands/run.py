"""`openapa run` — execute a single task."""
from __future__ import annotations

import argparse
import logging
import os
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple

from agent_core.cli.attachments import (
    AttachmentError,
    apply_attachments_to_instruction,
    load_attachments,
)
from agent_core.cli.config_path import ConfigNotFoundError, resolve as resolve_config_path
from agent_core.cli.logging_setup import configure_logging, detach_file_handler, set_console_level
from agent_core.cli.prepare import PrepareDeniedError, run_prepare
from agent_core.cli.task_loader import (
    PrepareStep,
    TaskLoaderError,
    TaskSpec,
    load_manifest,
    spec_from_inline,
    spec_from_text_file,
)
from agent_core.observer.runtime import RuntimeInfo
from agent_core.runner import load_model_config, run_klick_agent_task, task_outcome_from_history


logger = logging.getLogger("openapa.cli.run")


EXIT_DONE = 0
EXIT_TASK_FAILED = 1
EXIT_USAGE = 2
EXIT_RUNTIME = 3


def add_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument('task', nargs='?', help='Inline task description.')
    g = p.add_mutually_exclusive_group()
    g.add_argument('-f', '--task-file', help='Path to a plain-text task file. Use "-" for stdin.')
    g.add_argument('-m', '--manifest', help='Structured manifest (YAML/JSON) with attachments, etc.')

    p.add_argument('-o', '--log-output-dir', help='Directory for runner.log, screenshots, llm_call_log.jsonl.')
    p.add_argument('-n', '--max-steps', type=int, help='Max agent iterations.')
    p.add_argument('-c', '--config', default=None,
                   help='Path to YAML config file. Defaults to OPENAPA_CONFIG env var or ~/.openapa/conf.yaml.')
    p.add_argument('-p', '--prepare', action='append', default=[],
                   help='Prepare Python file (repeatable). Executed before agent starts.')
    p.add_argument('--allow-prepare', action='store_true',
                   help='Required when manifest has prepare_code; allows exec() of supplied Python.')
    p.add_argument('--keep-output', action='store_true',
                   help='Do not delete existing log output directory before running.')
    p.add_argument('--log-level', default='INFO',
                   choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'])
    p.add_argument('--dry-run', action='store_true',
                   help='Load config and capture initial screenshot but do not call LLM.')


def main(args: argparse.Namespace) -> int:
    try:
        spec = _resolve_task_spec(args)
    except (TaskLoaderError, FileNotFoundError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return EXIT_USAGE

    return execute_spec(
        spec=spec,
        config_path=args.config,
        cli_log_output_dir=args.log_output_dir,
        cli_max_steps=args.max_steps,
        cli_prepare_files=[Path(p) for p in args.prepare],
        allow_prepare=args.allow_prepare,
        keep_output=args.keep_output,
        log_level=args.log_level,
        dry_run=args.dry_run,
    )


def _resolve_task_spec(args: argparse.Namespace) -> TaskSpec:
    sources = sum(1 for x in (args.task, args.task_file, args.manifest) if x)
    if sources == 0:
        raise TaskLoaderError("Provide a task: positional text, --task-file, or --manifest.")
    if sources > 1:
        raise TaskLoaderError("Only one of: positional task / --task-file / --manifest.")

    if args.manifest:
        specs = load_manifest(args.manifest)
        if len(specs) != 1:
            raise TaskLoaderError(
                f"Manifest {args.manifest} contains {len(specs)} tasks; "
                f"use `openapa batch` for multi-task manifests."
            )
        return specs[0]

    if args.task_file:
        if args.task_file == '-':
            instruction = sys.stdin.read()
            return spec_from_inline(instruction)
        return spec_from_text_file(args.task_file)

    return spec_from_inline(args.task)


def execute_spec(
    spec: TaskSpec,
    config_path: str,
    cli_log_output_dir: Optional[str],
    cli_max_steps: Optional[int],
    cli_prepare_files: List[Path],
    allow_prepare: bool,
    keep_output: bool,
    log_level: str,
    dry_run: bool,
    default_log_output_base: Optional[Path] = None,
) -> int:
    """Shared inner function used by both `run` and `batch`.

    Args:
        spec: Resolved TaskSpec from inline/file/manifest.
        config_path: Path to YAML config.
        cli_log_output_dir: CLI-provided -o override. Wins over spec.log_output_dir.
        cli_max_steps: CLI-provided -n. Resolution order:
            spec.max_steps > cli_max_steps > runner_config.max_steps > 30.
        cli_prepare_files: Additional prepare files from -p (treated as path-based steps).
        allow_prepare: --allow-prepare flag, required for any prepare step.
        keep_output: --keep-output flag.
        log_level: Console log level.
        dry_run: When True, skip LLM call and exit after loading.
        default_log_output_base: Used by batch to root per-task dirs under a shared parent.
    """
    try:
        resolved_config = resolve_config_path(config_path)
    except ConfigNotFoundError as e:
        print(f"error: {e}", file=sys.stderr)
        return EXIT_USAGE

    try:
        model_cfg = load_model_config(str(resolved_config))
    except Exception as e:
        print(f"error: failed to load config {resolved_config}: {e}", file=sys.stderr)
        return EXIT_USAGE

    runner_cfg = model_cfg.get('runner_config', {}) or {}

    max_steps = _resolve_max_steps(spec, cli_max_steps, runner_cfg)

    output_dir = _resolve_output_dir(
        spec=spec,
        cli_log_output_dir=cli_log_output_dir,
        default_log_output_base=default_log_output_base,
    )

    if not keep_output and output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    log_file = configure_logging(str(output_dir), level=log_level)
    set_console_level(log_level)

    try:
        logger.info(f"[*] Task name: {spec.name or '(unnamed)'}")
        logger.info(f"[*] Log output dir: {output_dir}")
        logger.info(f"[*] Max steps: {max_steps}")

        prepare_steps: List[PrepareStep] = list(spec.prepare_code)
        for pf in cli_prepare_files:
            prepare_steps.append(PrepareStep(path=pf))

        if prepare_steps:
            try:
                run_prepare(prepare_steps, allow=allow_prepare)
            except PrepareDeniedError as e:
                logger.error(str(e))
                return EXIT_USAGE
            except Exception as e:
                logger.error(f"[!] prepare_code failed: {e}")
                return EXIT_RUNTIME

        instruction = spec.instruction
        image_attachments: List[str] = []
        if spec.attachments:
            try:
                loaded = load_attachments(spec.attachments)
            except AttachmentError as e:
                logger.error(str(e))
                return EXIT_USAGE
            instruction = apply_attachments_to_instruction(instruction, loaded)
            image_attachments = loaded.image_paths

        if dry_run:
            logger.info("[dry-run] Config loaded; skipping LLM call.")
            logger.info(f"[dry-run] Resolved instruction length: {len(instruction)} chars.")
            logger.info(f"[dry-run] Image attachments: {len(image_attachments)}")
            return EXIT_DONE

        runtime = RuntimeInfo(log_dir=str(output_dir))

        try:
            history = run_klick_agent_task(
                task_instruction=instruction,
                runtime_info=runtime,
                output_dir=str(output_dir),
                config_path=str(resolved_config),
                max_steps=max_steps,
                task_image_attachments=image_attachments or None,
                setup_logging=False,
                log_level=log_level,
            )
        except Exception as e:
            logger.exception(f"[!] Agent run crashed: {e}")
            return EXIT_RUNTIME

        outcome = task_outcome_from_history(history)
        logger.info(f"[+] Outcome: {outcome} | steps={len(history)}")
        return EXIT_DONE if outcome == 'done' else EXIT_TASK_FAILED
    finally:
        if log_file:
            detach_file_handler(log_file)


def _resolve_max_steps(spec: TaskSpec, cli_value: Optional[int], runner_cfg: dict) -> int:
    if spec.max_steps is not None:
        return spec.max_steps
    if cli_value is not None:
        return cli_value
    cfg_value = runner_cfg.get('max_steps')
    if isinstance(cfg_value, int) and cfg_value > 0:
        return cfg_value
    return 30


def _resolve_output_dir(
    spec: TaskSpec,
    cli_log_output_dir: Optional[str],
    default_log_output_base: Optional[Path],
) -> Path:
    if cli_log_output_dir:
        return Path(cli_log_output_dir).resolve()
    if spec.log_output_dir is not None:
        return Path(spec.log_output_dir).resolve()
    if default_log_output_base is not None:
        name = spec.name or _timestamp_name()
        return (default_log_output_base / name).resolve()
    name = spec.name or _timestamp_name()
    return Path(os.getcwd()).joinpath('test_outputs', f'run_{name}').resolve()


def _timestamp_name() -> str:
    return datetime.now().strftime('%Y%m%d_%H%M%S')
