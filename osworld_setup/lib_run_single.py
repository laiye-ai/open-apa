import datetime
import json
import logging
import os
import time
import sys
import traceback
import re
from collections import Counter
from typing import *

# Add project root to sys.path
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from agent_core.agents.klick_agent import KlickAgent
from agent_core.observer.runtime import RuntimeInfo
from agent_core.agents.klick_executor import ExecuteType

logger = logging.getLogger("desktopenv.experiment")


def run_single_example(
    env, 
    example, 
    max_steps, 
    instruction, 
    args, 
    example_result_dir, 
    scores,
    main_lmm_engine_config,
    grounding_lmm_engine_config
):
    
    # Initialize environment
    env.reset(task_config=example)
    time.sleep(60)  # Wait for the environment to be ready
    obs = env._get_obs()  # Get the initial observation

    with open(os.path.join(example_result_dir, "step_0.png"), "wb") as _f:
        _f.write(obs["screenshot"])

    with open(
        os.path.join(example_result_dir, "instruction.txt"), "w", encoding="utf-8"
    ) as f:
        f.write(instruction)

    # Initialize KlickAgent Runtime Environment
    runtime_info = RuntimeInfo(log_dir=example_result_dir, env=env)
    
    # Instantiate the KlickAgent with configs
    agent = KlickAgent(
        main_lmm_engine_config=main_lmm_engine_config,
        grounding_lmm_engine_config=grounding_lmm_engine_config,
        runtime_info=runtime_info,
        platform="ubuntu" # OSWorld runs in Ubuntu
    )
    
    agent_obs = {
        'screenshot_path': os.path.join(example_result_dir, "step_0.png")
    }
    
    logger.info(f"[*] Initializing KlickAgent for task: {instruction}")
    agent.initialize_agent(
        task_instruction=instruction,
        obs=agent_obs
    )

    done = False
    step_idx = 0
    
    reward = 0.0
    info = {}

    action_history = []
    action_log_path = os.path.join(example_result_dir, "action_steps.log")

    while not done and step_idx < max_steps:
        logger.info(f"[{'-'*10} Step {step_idx} / {max_steps} {'-'*10}]")
        
                
        try:
            # Generate the next action
            action_type, action_code, action_info = agent.generate_next_action(agent_obs)
        except Exception as e:
            logger.error(f"[!] Error generating action: {e}")
            traceback.print_exc()
            break
            
        action_timestamp = datetime.datetime.now().strftime("%Y%m%d@%H%M%S")
        logger.info(f"[*] Action Type: {action_type}")
        logger.info(f"[*] Action Text: {action_info['ori_action']}")
        logger.info(f"[*] Action Content: {action_code}")

        # Record action in history and log file
        action_record = {
            "step": step_idx,
            "type": str(action_type),
            "ori_action": action_info.get('ori_action', ''),
            "code": action_code
        }
        action_history.append(action_record)
        
        with open(action_log_path, "a", encoding="utf-8") as f:
            f.write(f"Step {step_idx} - {action_timestamp}\n")
            f.write(f"Type: {action_type}\n")
            f.write(f"Original Action: {action_info['ori_action']}\n")
            f.write(f"Action Code: {action_code}\n")
            f.write("-" * 50 + "\n")
        
        # 1. Handle UI interaction or System Action
        if action_type == ExecuteType.UI or action_type == ExecuteType.ACTION:
            logger.info("[*] Executing action code...")
            try:
                # In OSWorld, env.step() takes python code (pyautogui) or action signals
                obs, reward, env_done, info = env.step(action_code, args.sleep_after_execution)
                logger.info(f"[*] Action executed. reward: {reward}, env_done: {env_done}, info: {info}")
                if env_done:
                    done = True
            except Exception as e:
                logger.error(f"[!] Failed to execute action: {e}")
                traceback.print_exc()
        else:
            logger.warning(f"[?] Unexpected action type: {action_type}")
                
        # # 4. Handle ACTION signals
        # elif action_type == ExecuteType.ACTION:
        #     safe_code = str(action_code).strip().upper()
        #     if "DONE" in safe_code:
        #         logger.info("[+] Task marked as DONE by agent!")
        #         done = True
        #     elif "FAIL" in safe_code:
        #         logger.warning("[-] Task marked as FAIL by agent.")
        #         done = True
        #     else:
        #         logger.warning(f"[?] Unknown ACTION code: {action_code}")

        # Finalize the step and take a screenshot
        # Make sure we have the latest observation if we didn't just call UI step
        screenshot_file = f"step_{step_idx + 1}_{action_timestamp}.png"
        screenshot_path = os.path.join(example_result_dir, screenshot_file)
        with open(screenshot_path, "wb") as _f:
            _f.write(obs["screenshot"])
        agent_obs['screenshot_path'] = screenshot_path
        
        step_idx += 1

        # Record trajectory
        response = {
            "step_num": step_idx,
            "action_timestamp": action_timestamp,
            "action_type": str(action_type),
            "action": str(action_code),
            "reward": reward,
            "done": done,
            "info": info,
            "screenshot_file": f"step_{step_idx}_{action_timestamp}.png",
        }
        
        with open(
            os.path.join(example_result_dir, "traj.jsonl"), "a", encoding="utf-8"
        ) as f:
            f.write(json.dumps(response, ensure_ascii=False))
            f.write("\n")
            
        if done:
            logger.info("The episode is done based on agent status.")
            break

    if step_idx >= max_steps:
        logger.warning(f"[-] Reached max steps ({max_steps}) but task did not emit DONE.")

    # Evaluate the result after the loop
    result = env.evaluate()
    logger.info("Result: %.2f", result)
    scores.append(result)
    with open(
        os.path.join(example_result_dir, "result.txt"), "w", encoding="utf-8"
    ) as f:
        f.write(f"{result}\n")

    # Output total usage to usage.json
    try:
        total_usage = agent.get_total_usage()
        with open(
            os.path.join(example_result_dir, "usage.json"), "w", encoding="utf-8"
        ) as f:
            json.dump(total_usage, f, indent=4, ensure_ascii=False)
        logger.info(f"[+] Total usage saved to usage.json in {example_result_dir}")
    except Exception as e:
        logger.error(f"[!] Failed to save total usage: {e}")

    # Generate and save action summary
    try:
        function_calls = []
        # Regex to match function calls like agent.high_light_text_span(...)
        # Since ori_action content looks like: agent.click("...", 1, "left")
        func_pattern = re.compile(r'(?:agent\.)?(\w+)\s*\(')
        
        for record in action_history:
            ori_action = record['ori_action']
            if isinstance(ori_action, str):
                match = func_pattern.search(ori_action)
                if match:
                    function_calls.append(match.group(1))
        
        call_counts = Counter(function_calls)
        summary_lines = [
            "=== Action Code Function Call Summary ===",
            f"Total Steps: {step_idx}",
            "Function Call Counts:"
        ]
        for func, count in call_counts.most_common():
            summary_lines.append(f"  {func}: {count}")
            
        summary_content = "\n".join(summary_lines)
        logger.info("\n" + summary_content)
        
        with open(os.path.join(example_result_dir, "action_summary.txt"), "w", encoding="utf-8") as f:
            f.write(summary_content)
        logger.info(f"[+] Action summary saved to action_summary.txt in {example_result_dir}")
        
    except Exception as e:
        logger.error(f"[!] Failed to generate action summary: {e}")
        traceback.print_exc()

