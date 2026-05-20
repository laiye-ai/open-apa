"""Library API for executing a KlickAgent task end-to-end.

Extracted from scripts/klick_runner.py so the CLI and other callers can reuse
the same control flow without going through the demo script's __main__ block.
"""
import io
import logging
import os
import platform as sys_platform
import sys
import time
import traceback
from typing import Any, Callable, Dict, List, Optional

import yaml

from agent_core.agents.klick_agent import KlickAgent
from agent_core.agents.klick_executor import ExecuteType
from agent_core.cli.logging_setup import configure_logging
from agent_core.observer.runtime import RuntimeInfo


logger = logging.getLogger("openapa.runner")


def load_model_config(config_path: str = "conf/conf.yaml") -> Dict[str, Any]:
    """Load configuration from YAML.

    Returns a dict with four sub-configs:
      - main_lmm_engine_config
      - grounding_lmm_engine_config
      - screenshot_config
      - runner_config  (new in CLI version; missing 'runner:' section -> {})
    """
    with open(config_path, "r", encoding="utf-8") as f:
        config_data = yaml.safe_load(f) or {}

    return {
        'main_lmm_engine_config': config_data.get('model') or {},
        'grounding_lmm_engine_config': config_data.get('grounding') or {},
        'screenshot_config': config_data.get('screenshot') or {},
        'runner_config': config_data.get('runner') or {},
    }


def _capture_screenshot(output_path: str) -> None:
    from mss import mss
    from PIL import Image

    with mss() as sct:
        monitor_1 = sct.monitors[1]
        sct_img = sct.grab(monitor_1)
        screenshot = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")
    screenshot.save(output_path, format="PNG")


def run_klick_agent_task(
    task_instruction: str,
    runtime_info: RuntimeInfo,
    output_dir: str,
    config_path: str = "conf/conf.yaml",
    max_steps: int = 30,
    task_image_attachments: Optional[List[str]] = None,
    setup_logging: bool = True,
    log_level: str = "INFO",
    on_step: Optional[Callable[[int, Dict[str, Any]], None]] = None,
) -> List[Dict[str, Any]]:
    """Run a KlickAgent task end-to-end.

    Args:
        task_instruction: Plain-text task description.
        runtime_info: Pre-built RuntimeInfo (log_dir typically == output_dir).
        output_dir: Where runner.log, step_*.png, llm_call_log.jsonl land.
        config_path: YAML config path. Defaults to conf/conf.yaml.
        max_steps: Hard cap on iteration count.
        task_image_attachments: Optional list of image file paths to attach
            to the planning LMM's first user message (multimodal).
        setup_logging: When True (default) configures the root logger via
            cli.logging_setup. Pass False if the caller has already
            configured logging (e.g. a parent CLI command).
        log_level: Console log level when setup_logging is True.
        on_step: Optional callback fired at the end of each step with
            (step_index, action_info_wrapper).

    Returns:
        agent.work_history (list of per-step records).
    """
    os.makedirs(output_dir, exist_ok=True)

    log_file_path: Optional[str] = None
    if setup_logging:
        log_file_path = configure_logging(output_dir, level=log_level)

    model_config = load_model_config(config_path)

    screenshot_config = model_config.get('screenshot_config', {}) or {}
    screen_width = screenshot_config.get('width')
    screen_height = screenshot_config.get('height')

    if screen_width is None or screen_height is None:
        from mss import mss
        with mss() as sct:
            monitor_1_size = sct.monitors[1]
            screen_width = screen_width or monitor_1_size['width']
            screen_height = screen_height or monitor_1_size['height']
    logger.info(f"Screen size: {screen_width}x{screen_height}")

    main_lmm_engine_config = model_config.get('main_lmm_engine_config', {})
    grounding_config = dict(model_config.get('grounding_lmm_engine_config', {}))
    grounding_config['screen_width'] = screen_width
    grounding_config['screen_height'] = screen_height

    current_os = sys_platform.system().lower()

    agent = KlickAgent(
        main_lmm_engine_config=main_lmm_engine_config,
        grounding_lmm_engine_config=grounding_config,
        runtime_info=runtime_info,
        platform=current_os,
    )

    initial_screenshot_path = os.path.join(output_dir, "step_0.png")
    _capture_screenshot(initial_screenshot_path)
    obs = {'screenshot_path': initial_screenshot_path}

    logger.info(f"[*] Initializing KlickAgent for task: {task_instruction[:200]}{'...' if len(task_instruction) > 200 else ''}")
    if task_image_attachments:
        logger.info(f"[*] Task carries {len(task_image_attachments)} image attachment(s).")

    agent.initialize_agent(
        task_instruction=task_instruction,
        obs=obs,
        task_image_attachments=task_image_attachments,
    )

    step = 0
    while step < max_steps:
        logger.info(f"[{'-'*10} Step {step + 1} / {max_steps} {'-'*10}]")

        try:
            action_type, action_code, action_info = agent.generate_next_action(obs)
        except Exception as e:
            logger.error(f"[!] Error generating action: {e}")
            traceback.print_exc()
            break

        logger.info(f"[*] Action Type: {action_type}")

        if action_type == ExecuteType.UI:
            logger.info("[*] Executing UI interaction code...")
            try:
                exec(action_code, globals(), {})
            except Exception as e:
                logger.error(f"[!] Failed to execute UI action: {e}")
                traceback.print_exc()
        elif action_type == ExecuteType.ACTION:
            safe_code = str(action_code).strip().upper()
            if "DONE" in safe_code:
                logger.info("[+] Task marked as DONE by agent!")
                if on_step:
                    on_step(step, action_info)
                break
            elif "FAIL" in safe_code:
                logger.warning("[-] Task marked as FAIL by agent.")
                if on_step:
                    on_step(step, action_info)
                break
            else:
                logger.warning(f"[?] Unknown ACTION code: {action_code}")

        time.sleep(3)

        screenshot_path = os.path.join(output_dir, f"step_{step + 1}.png")
        _capture_screenshot(screenshot_path)
        obs['screenshot_path'] = screenshot_path

        if on_step:
            on_step(step, action_info)

        step += 1

    if step >= max_steps:
        logger.warning(f"[-] Reached max steps ({max_steps}) but task did not emit DONE.")

    _log_usage_summary(agent)

    return agent.work_history


def _log_usage_summary(agent: KlickAgent) -> None:
    total_usage = agent.get_total_usage()
    logger.info("=" * 50)
    logger.info("TASK FINISHED - USAGE SUMMARY")
    for model_name, usage_dict in total_usage.items():
        logger.info(f"--- Model: {model_name} ---")
        logger.info(f"  Input tokens:        {usage_dict.get('input_tokens', 0)}")
        logger.info(f"  Output tokens:       {usage_dict.get('output_tokens', 0)}")
        logger.info(f"  Cached Input tokens: {usage_dict.get('cached_input_tokens', 0)}")
        logger.info(f"  Cache Creation:      {usage_dict.get('cache_creation_input_tokens', 0)}")
        logger.info(f"  Reasoning tokens:    {usage_dict.get('reasoning_tokens', 0)}")
    logger.info("=" * 50)


def task_outcome_from_history(history: List[Dict[str, Any]]) -> str:
    """Inspect the last action to determine outcome: 'done' / 'fail' / 'max_steps'."""
    if not history:
        return 'max_steps'
    last = history[-1].get('action_generate', {})
    action = str(last.get('action-code') or last.get('action') or '').strip().upper()
    if 'DONE' in action:
        return 'done'
    if 'FAIL' in action:
        return 'fail'
    return 'max_steps'
