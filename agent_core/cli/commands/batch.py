"""`openapa batch` — execute a manifest of tasks sequentially."""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from agent_core.cli.commands.run import (
    EXIT_DONE,
    EXIT_TASK_FAILED,
    EXIT_USAGE,
    execute_spec,
)
from agent_core.cli.task_loader import TaskLoaderError, TaskSpec, load_manifest


logger = logging.getLogger("openapa.cli.batch")


def add_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument('task_list', help='Path to manifest YAML/JSON.')
    p.add_argument('-o', '--output-base',
                   help='Base directory; per-task log dirs become <base>/<name>/.')
    p.add_argument('-c', '--config', default=None,
                   help='Path to YAML config file. Defaults to OPENAPA_CONFIG env var or ~/.openapa/conf.yaml.')
    p.add_argument('--continue-on-error', action='store_true',
                   help='Keep going after a task fails instead of aborting the batch.')
    p.add_argument('--only', help='Comma-separated task names to run; skip the rest.')
    p.add_argument('--allow-prepare', action='store_true')
    p.add_argument('--keep-output', action='store_true')
    p.add_argument('--log-level', default='INFO',
                   choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'])
    p.add_argument('--dry-run', action='store_true')


def main(args: argparse.Namespace) -> int:
    try:
        specs = load_manifest(args.task_list)
    except TaskLoaderError as e:
        print(f"error: {e}", file=sys.stderr)
        return EXIT_USAGE

    if args.only:
        wanted = {s.strip() for s in args.only.split(',') if s.strip()}
        filtered = [s for s in specs if s.name in wanted]
        missing = wanted - {s.name for s in specs if s.name}
        if missing:
            print(f"warning: --only requested unknown names: {', '.join(sorted(missing))}",
                  file=sys.stderr)
        specs = filtered

    if not specs:
        print("error: no tasks to run", file=sys.stderr)
        return EXIT_USAGE

    output_base = Path(args.output_base).resolve() if args.output_base else \
        Path(os.getcwd()) / 'test_outputs' / f'batch_{datetime.now().strftime("%Y%m%d_%H%M%S")}'
    output_base.mkdir(parents=True, exist_ok=True)

    started_at = datetime.now().isoformat(timespec='seconds')
    results = []
    aggregate_exit = EXIT_DONE

    for idx, spec in enumerate(specs):
        task_name = spec.name or f'task_{idx:03d}'
        if not spec.name:
            spec.name = task_name  # ensure resolution uses a stable name

        print(f"\n=== [{idx + 1}/{len(specs)}] {task_name} ===")
        code = execute_spec(
            spec=spec,
            config_path=args.config,
            cli_log_output_dir=None,
            cli_max_steps=None,
            cli_prepare_files=[],
            allow_prepare=args.allow_prepare,
            keep_output=args.keep_output,
            log_level=args.log_level,
            dry_run=args.dry_run,
            default_log_output_base=output_base,
        )

        status = _exit_to_status(code)
        results.append({
            'name': task_name,
            'status': status,
            'exit_code': code,
        })

        if code != EXIT_DONE:
            aggregate_exit = EXIT_TASK_FAILED
            if not args.continue_on_error:
                print(f"\nbatch aborted at task {task_name} (exit {code}). "
                      f"Use --continue-on-error to keep going.", file=sys.stderr)
                break

    summary = {
        'started_at': started_at,
        'finished_at': datetime.now().isoformat(timespec='seconds'),
        'output_base': str(output_base),
        'results': results,
    }
    summary_path = output_base / 'batch_summary.json'
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f"\nbatch summary written to {summary_path}")

    return aggregate_exit


def _exit_to_status(code: int) -> str:
    if code == EXIT_DONE:
        return 'done'
    if code == EXIT_TASK_FAILED:
        return 'fail'
    if code == EXIT_USAGE:
        return 'usage_error'
    return 'runtime_error'
