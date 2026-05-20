"""`openapa config` — show / check / init / set / unset."""
from __future__ import annotations

import argparse
import io
import os
import stat
import sys
from pathlib import Path
from typing import Any, Optional

import yaml

from agent_core.cli.config_path import (
    ConfigNotFoundError,
    default_write_path,
    resolve as resolve_config_path,
)


EXIT_OK = 0
EXIT_USAGE = 2
EXIT_RUNTIME = 3


VALID_ENGINES = ('openai', 'anthropic', 'gemini')


def _render_template(values: dict) -> str:
    """Render the YAML template with user-provided values, preserving comments."""
    model = values['model']
    grounding = values['grounding']
    screenshot = values.get('screenshot') or {}
    runner = values['runner']

    sw = screenshot.get('width')
    sh = screenshot.get('height')
    screenshot_block_lines = ["screenshot:"]
    if sw is not None:
        screenshot_block_lines.append(f"  width: {sw}")
    else:
        screenshot_block_lines.append("  # width: 1920    # leave commented to auto-detect at runtime")
    if sh is not None:
        screenshot_block_lines.append(f"  height: {sh}")
    else:
        screenshot_block_lines.append("  # height: 1080")
    screenshot_block = "\n".join(screenshot_block_lines)

    return (
        f"# Open APA configuration. Edit values directly or use `openapa config set`.\n"
        f"\n"
        f"model:\n"
        f"  engine_type: {model['engine_type']}          # openai | anthropic | gemini\n"
        f"  model: {model['model']}\n"
        f"  base_url: {model['base_url']}\n"
        f"  api_key: {model['api_key']}\n"
        f"  temperature: {model['temperature']}\n"
        f"\n"
        f"grounding:\n"
        f"  engine_type: {grounding['engine_type']}\n"
        f"  model: {grounding['model']}\n"
        f"  base_url: {grounding['base_url']}\n"
        f"  api_key: {grounding['api_key']}\n"
        f"  grounding_width: {grounding['grounding_width']}\n"
        f"  grounding_height: {grounding['grounding_height']}\n"
        f"\n"
        f"{screenshot_block}\n"
        f"\n"
        f"runner:\n"
        f"  max_steps: {runner['max_steps']}                # default agent iteration cap if -n is not given\n"
    )


DEFAULTS = {
    'model': {
        'engine_type': 'openai',
        'model': 'gpt-4o',
        'base_url': 'https://api.openai.com/v1',
        'api_key': 'sk-replace-me',
        'temperature': 1.0,
    },
    'grounding': {
        'engine_type': 'openai',
        'model': 'doubao-seed-1-8-251228',
        'base_url': 'https://ark.cn-beijing.volces.com/api/v3',
        'api_key': 'replace-me',
        'grounding_width': 1000,
        'grounding_height': 1000,
    },
    'screenshot': {
        'width': None,
        'height': None,
    },
    'runner': {
        'max_steps': 30,
    },
}


def add_arguments(p: argparse.ArgumentParser) -> None:
    sub = p.add_subparsers(dest='config_action', required=True)

    show = sub.add_parser('show', help='Print the loaded config (api_key masked).')
    show.add_argument('-c', '--config', default=None)

    check = sub.add_parser('check', help='Probe main + grounding models via a tiny LLM call.')
    check.add_argument('-c', '--config', default=None)

    init = sub.add_parser('init', help='Interactively create a config file.')
    init.add_argument('-c', '--config', default=None,
                      help='Target path. Defaults to ~/.openapa/conf.yaml.')
    init.add_argument('--force', action='store_true',
                      help='Overwrite an existing file.')
    init.add_argument('--non-interactive', action='store_true',
                      help='Skip prompts; write a template with placeholder values.')

    set_cmd = sub.add_parser('set', help='Set a single value by dotted key.')
    set_cmd.add_argument('key', help='Dotted key, e.g. model.api_key')
    set_cmd.add_argument('value', help='New value (parsed as YAML scalar; falls back to string).')
    set_cmd.add_argument('-c', '--config', default=None,
                        help='Target path. Defaults to OPENAPA_CONFIG env var or ~/.openapa/conf.yaml.')

    unset_cmd = sub.add_parser('unset', help='Delete a single value by dotted key.')
    unset_cmd.add_argument('key')
    unset_cmd.add_argument('-c', '--config', default=None)


def main(args: argparse.Namespace) -> int:
    action = args.config_action
    if action == 'show':
        return _cmd_show(args.config)
    if action == 'check':
        return _cmd_check(args.config)
    if action == 'init':
        return _cmd_init(args.config, force=args.force, non_interactive=args.non_interactive)
    if action == 'set':
        return _cmd_set(args.config, args.key, args.value)
    if action == 'unset':
        return _cmd_unset(args.config, args.key)
    print(f"error: unknown config action: {action}", file=sys.stderr)
    return EXIT_USAGE


def _resolve_read_path(cli_value):
    """Resolve to an existing config, printing the helpful error if none."""
    try:
        return resolve_config_path(cli_value)
    except ConfigNotFoundError as e:
        print(f"error: {e}", file=sys.stderr)
        return None


def _cmd_show(path) -> int:
    resolved = _resolve_read_path(path)
    if resolved is None:
        return EXIT_USAGE
    print(f"# source: {resolved}")
    data = _load_yaml(str(resolved))
    if data is None:
        return EXIT_USAGE
    masked = _mask_secrets(data)
    print(yaml.safe_dump(masked, sort_keys=False, allow_unicode=True))
    return EXIT_OK


def _cmd_check(path) -> int:
    try:
        from agent_core.runner import load_model_config
        from agent_core.lmms.session import LMMSession
    except Exception as e:
        print(f"error: {e}", file=sys.stderr)
        return EXIT_RUNTIME

    resolved = _resolve_read_path(path)
    if resolved is None:
        return EXIT_USAGE
    print(f"# source: {resolved}")
    cfg = load_model_config(str(resolved))
    failures = 0

    for name, key in [('main', 'main_lmm_engine_config'),
                      ('grounding', 'grounding_lmm_engine_config')]:
        engine_cfg = cfg.get(key) or {}
        if not engine_cfg:
            print(f"[{name}] missing section, skipping.")
            continue
        try:
            session = LMMSession(name=f'check-{name}', engine_params=engine_cfg,
                                 system_prompt='You answer in one short word.')
            session.add_message(role='user', text_content='Reply with the single word: ok')
            from agent_core.observer.runtime import RuntimeInfo
            tmp_dir = os.path.join('test_outputs', '_config_check')
            os.makedirs(tmp_dir, exist_ok=True)
            rt = RuntimeInfo(log_dir=tmp_dir)
            answer, _thoughts, _usage = session.call_lmm(runtime_info=rt)
            print(f"[{name}] OK -> {answer!r}")
        except Exception as e:
            print(f"[{name}] FAIL: {e}", file=sys.stderr)
            failures += 1

    return EXIT_OK if failures == 0 else EXIT_RUNTIME


def _cmd_init(path, force: bool, non_interactive: bool = False) -> int:
    target = default_write_path(path)
    if target.exists() and not force:
        print(f"error: {target} already exists. Pass --force to overwrite.", file=sys.stderr)
        return EXIT_USAGE

    if non_interactive or not sys.stdin.isatty():
        if not non_interactive:
            print("note: stdin is not a TTY; falling back to non-interactive template.",
                  file=sys.stderr)
        values = DEFAULTS
    else:
        try:
            values = _interactive_prompt(target)
        except (KeyboardInterrupt, EOFError):
            print("\naborted.", file=sys.stderr)
            return EXIT_USAGE

    content = _render_template(values)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding='utf-8')

    # Tighten perms because api_key is now in this file.
    if os.name != 'nt':
        try:
            os.chmod(target, stat.S_IRUSR | stat.S_IWUSR)
        except OSError as e:
            print(f"warning: could not chmod 0600 {target}: {e}", file=sys.stderr)

    print(f"\nwrote {target}")
    print("Inspect with:  openapa config show")
    print("Verify with:   openapa config check")
    return EXIT_OK


def _interactive_prompt(target: Path) -> dict:
    print()
    print(f"Open APA — interactive config setup")
    print(f"Target file: {target}")
    print("Press Enter to accept the default shown in (parens).")
    print()

    out = {
        'model': {},
        'grounding': {},
        'screenshot': {},
        'runner': {},
    }

    print("== main model (planning, code generation) ==")
    out['model']['engine_type'] = _prompt_choice(
        "  engine_type", VALID_ENGINES, DEFAULTS['model']['engine_type'])
    out['model']['model'] = _prompt_str(
        "  model", DEFAULTS['model']['model'])
    out['model']['base_url'] = _prompt_str(
        "  base_url", DEFAULTS['model']['base_url'])
    out['model']['api_key'] = _prompt_secret(
        "  api_key", DEFAULTS['model']['api_key'])
    out['model']['temperature'] = _prompt_float(
        "  temperature", DEFAULTS['model']['temperature'])

    print()
    print("== grounding model (UI element coordinate lookup) ==")
    out['grounding']['engine_type'] = _prompt_choice(
        "  engine_type", VALID_ENGINES, DEFAULTS['grounding']['engine_type'])
    out['grounding']['model'] = _prompt_str(
        "  model", DEFAULTS['grounding']['model'])
    out['grounding']['base_url'] = _prompt_str(
        "  base_url", DEFAULTS['grounding']['base_url'])
    out['grounding']['api_key'] = _prompt_secret(
        "  api_key", DEFAULTS['grounding']['api_key'])
    out['grounding']['grounding_width'] = _prompt_int(
        "  grounding_width", DEFAULTS['grounding']['grounding_width'])
    out['grounding']['grounding_height'] = _prompt_int(
        "  grounding_height", DEFAULTS['grounding']['grounding_height'])

    print()
    print("== screenshot (leave blank to auto-detect at runtime) ==")
    out['screenshot']['width'] = _prompt_optional_int("  width")
    out['screenshot']['height'] = _prompt_optional_int("  height")

    print()
    print("== runner defaults ==")
    out['runner']['max_steps'] = _prompt_int(
        "  max_steps", DEFAULTS['runner']['max_steps'])

    return out


def _prompt_str(label: str, default) -> str:
    while True:
        raw = input(f"{label} ({default}): ").strip()
        value = raw if raw else default
        if value:
            return str(value)
        print("  -> value required")


def _prompt_secret(label: str, default) -> str:
    import getpass
    while True:
        prompt = f"{label} (input hidden; press Enter to keep current default): "
        try:
            raw = getpass.getpass(prompt).strip()
        except Exception:
            # getpass falls back to plaintext on some terminals — accept it.
            raw = input(prompt).strip()
        value = raw if raw else default
        if not value:
            print("  -> value required")
            continue
        if value == default and 'replace' in str(default):
            print(f"  -> still placeholder ({default!r}). You'll need to set it before running.")
        return str(value)


def _prompt_choice(label: str, choices, default) -> str:
    options = '|'.join(choices)
    while True:
        raw = input(f"{label} [{options}] ({default}): ").strip()
        value = raw if raw else default
        if value in choices:
            return value
        print(f"  -> must be one of: {options}")


def _prompt_int(label: str, default) -> int:
    while True:
        raw = input(f"{label} ({default}): ").strip()
        if not raw:
            return int(default)
        try:
            v = int(raw)
            if v < 1:
                print("  -> must be a positive integer")
                continue
            return v
        except ValueError:
            print("  -> not a valid integer")


def _prompt_optional_int(label: str):
    while True:
        raw = input(f"{label} (blank = auto): ").strip()
        if not raw:
            return None
        try:
            v = int(raw)
            if v < 1:
                print("  -> must be a positive integer or blank")
                continue
            return v
        except ValueError:
            print("  -> not a valid integer")


def _prompt_float(label: str, default) -> float:
    while True:
        raw = input(f"{label} ({default}): ").strip()
        if not raw:
            return float(default)
        try:
            return float(raw)
        except ValueError:
            print("  -> not a valid number")


def _cmd_set(path, key: str, value: str) -> int:
    yaml_rt = _load_ruamel()
    if yaml_rt is None:
        return EXIT_USAGE

    # If user passed -c, honor it as-is (create-if-missing semantics).
    # Otherwise: edit the first existing config in the search order, or fall back
    # to the user-global write location if none exist.
    if path:
        target = Path(path)
    else:
        try:
            target = resolve_config_path(None)
        except ConfigNotFoundError:
            target = default_write_path(None)

    if target.exists():
        with target.open('r', encoding='utf-8') as f:
            data = yaml_rt.load(f)
    else:
        data = yaml_rt.load(io.StringIO('{}'))

    if data is None:
        data = yaml_rt.load(io.StringIO('{}'))

    parsed_value = _parse_yaml_scalar(value)
    _set_dotted(data, key, parsed_value)

    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('w', encoding='utf-8') as f:
        yaml_rt.dump(data, f)

    # tighten perms for api_key writes
    if key.endswith('api_key'):
        try:
            if os.name != 'nt':
                os.chmod(target, stat.S_IRUSR | stat.S_IWUSR)
            if sys.stdout.isatty():
                print(f"note: wrote {key} in plaintext to {target}. "
                      f"Check filesystem permissions before sharing.")
        except OSError as e:
            print(f"warning: could not tighten file perms: {e}", file=sys.stderr)

    print(f"set {key} -> {parsed_value!r}  ({target})")
    return EXIT_OK


def _cmd_unset(path, key: str) -> int:
    yaml_rt = _load_ruamel()
    if yaml_rt is None:
        return EXIT_USAGE
    resolved = _resolve_read_path(path)
    if resolved is None:
        return EXIT_USAGE
    target = resolved
    with target.open('r', encoding='utf-8') as f:
        data = yaml_rt.load(f)
    if not _unset_dotted(data, key):
        print(f"error: key {key} not present in {target}.", file=sys.stderr)
        return EXIT_USAGE
    with target.open('w', encoding='utf-8') as f:
        yaml_rt.dump(data, f)
    print(f"unset {key}  ({target})")
    return EXIT_OK


def _load_yaml(path: str) -> Optional[Any]:
    p = Path(path)
    if not p.exists():
        print(f"error: {path} not found.", file=sys.stderr)
        return None
    try:
        return yaml.safe_load(p.read_text(encoding='utf-8')) or {}
    except yaml.YAMLError as e:
        print(f"error: failed to parse {path}: {e}", file=sys.stderr)
        return None


def _load_ruamel():
    try:
        from ruamel.yaml import YAML
    except ImportError:
        print(
            "error: `openapa config set/unset` needs ruamel.yaml.\n"
            "Install it via `pip install -r requirements-cli.txt`.",
            file=sys.stderr,
        )
        return None
    y = YAML()
    y.preserve_quotes = True
    y.indent(mapping=2, sequence=4, offset=2)
    return y


def _parse_yaml_scalar(raw: str) -> Any:
    try:
        loaded = yaml.safe_load(raw)
    except yaml.YAMLError:
        return raw
    return loaded if loaded is not None else raw


def _set_dotted(data: Any, key: str, value: Any) -> None:
    parts = key.split('.')
    if not parts or any(not p for p in parts):
        raise ValueError(f"invalid key: {key!r}")
    cursor = data
    for p in parts[:-1]:
        if not isinstance(cursor, dict) or p not in cursor or cursor[p] is None:
            cursor[p] = {}
        cursor = cursor[p]
    cursor[parts[-1]] = value


def _unset_dotted(data: Any, key: str) -> bool:
    parts = key.split('.')
    if not parts or any(not p for p in parts):
        return False
    cursor = data
    for p in parts[:-1]:
        if not isinstance(cursor, dict) or p not in cursor:
            return False
        cursor = cursor[p]
    if not isinstance(cursor, dict) or parts[-1] not in cursor:
        return False
    del cursor[parts[-1]]
    return True


_MASK_KEYS = {'api_key', 'apikey', 'token', 'secret'}


def _mask_secrets(data: Any) -> Any:
    if isinstance(data, dict):
        return {k: (_mask_value(v) if k.lower() in _MASK_KEYS else _mask_secrets(v))
                for k, v in data.items()}
    if isinstance(data, list):
        return [_mask_secrets(x) for x in data]
    return data


def _mask_value(v: Any) -> Any:
    if not isinstance(v, str) or not v:
        return v
    if len(v) <= 8:
        return '****'
    return f"{v[:4]}…{v[-4:]}"
