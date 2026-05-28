"""`openapa` CLI entry point."""
from __future__ import annotations

import argparse
import sys

from agent_core import __version__
from agent_core.cli.commands import batch as cmd_batch
from agent_core.cli.commands import config as cmd_config
from agent_core.cli.commands import run as cmd_run


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='openapa',
        description='Open APA CLI — run KlickAgent tasks from the command line.',
    )
    parser.add_argument('--version', action='version', version=f'openapa {__version__}')

    sub = parser.add_subparsers(dest='command', required=True)

    run_p = sub.add_parser('run', help='Run a single task.')
    cmd_run.add_arguments(run_p)

    batch_p = sub.add_parser('batch', help='Run a manifest of tasks.')
    cmd_batch.add_arguments(batch_p)

    config_p = sub.add_parser('config', help='Inspect or modify the YAML config.')
    cmd_config.add_arguments(config_p)

    version_p = sub.add_parser('version', help='Print version.')
    version_p.set_defaults(_handler=lambda _args: (print(f"openapa {__version__}"), 0)[1])

    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if hasattr(args, '_handler'):
        return args._handler(args)

    if args.command == 'run':
        return cmd_run.main(args)
    if args.command == 'batch':
        return cmd_batch.main(args)
    if args.command == 'config':
        return cmd_config.main(args)

    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == '__main__':
    sys.exit(main())
