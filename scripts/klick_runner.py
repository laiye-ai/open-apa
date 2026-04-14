import time
import io
import sys
import traceback
import yaml
import logging
import os
import textwrap

# Add project root to sys.path to allow direct execution of this file without ModuleNotFoundError
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from typing import Dict, Any, Callable, List

from agent_core.agents.klick_agent import KlickAgent
from agent_core.observer.runtime import RuntimeInfo
from agent_core.agents.klick_executor import ExecuteType

def load_model_config(config_path: str = "conf/conf.yaml") -> Dict[str, Any]:
    """
    Load basic LMM configuration parameters via YAML configuration
    """
    with open(config_path, "r", encoding="utf-8") as f:
        config_data = yaml.safe_load(f) or {}
        
    return {
        'main_lmm_engine_config': config_data.get('model') or {},
        'grounding_lmm_engine_config': config_data.get('grounding') or {},
        'screenshot_config': config_data.get('screenshot') or {}
    }

def run_klick_agent_task(
    task_instruction: str, 
    runtime_info: RuntimeInfo,
    output_dir: str,
    config_path: str = "conf/conf.yaml",
    max_steps: int = 30
) -> List[Dict[str, Any]]:
    """
    Full execution control flow encapsulation for KlickAgent
    
    Args:
        task_instruction (str): Specific description of the task to be completed
        runtime_info (RuntimeInfo): Current system runtime environment information
        output_dir (str): Directory path for saving run logs and screenshots
        config_path (str): Path to configuration file, default is agent_core/conf/conf.yaml
        max_steps (int): Maximum number of iterations to prevent infinite loops
        
    Returns:
        Work history record (List[Dict])
    """
    from mss import mss
    from PIL import Image

    # Ensure output directory exists
    os.makedirs(output_dir, exist_ok=True)
    
    # Initialize Logger for file and console output
    # Configure root logger to capture output from all submodules
    file_formatter = logging.Formatter('%(asctime)s - [FILE] - %(name)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s')
    console_formatter = logging.Formatter('%(asctime)s - [SCREEN] - %(name)s - %(levelname)s - %(message)s')
    
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(console_formatter)
    
    log_file_path = os.path.join(output_dir, "runner.log")
    file_handler = logging.FileHandler(log_file_path, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(file_formatter)

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    
    # Avoid redundant Handlers
    if not root_logger.handlers:
        root_logger.addHandler(console_handler)
        root_logger.addHandler(file_handler)
    
    logger = logging.getLogger("klick_runner")
    logger.setLevel(logging.DEBUG)
    
    # Suppress low-level logs from third-party libraries
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("anthropic").setLevel(logging.WARNING)
    logging.getLogger("PIL").setLevel(logging.WARNING)
    
    # Load model configuration
    model_config = load_model_config(config_path)

    # Get screen size; if null, get native resolution of the first screen
    screenshot_config = model_config.get('screenshot_config', {})
    screen_width = screenshot_config.get('width')
    screen_height = screenshot_config.get('height')
    
    if screen_width is None or screen_height is None:
        with mss() as sct:
            monitor_1_size = sct.monitors[1]  # Get information for the first screen
            screen_width = screen_width or monitor_1_size['width']
            screen_height = screen_height or monitor_1_size['height']
    logger.info(f"Screen size: {screen_width}x{screen_height}")

    # Organize the two sets of model configurations needed by KlickAgent
    main_lmm_engine_config = model_config.get('main_lmm_engine_config', {})
    grounding_config = model_config.get('grounding_lmm_engine_config', {})
    # Write actual screen dimensions into engine_config, which KlickAgent will later pass to KlickExecutor for GroundingAgent initialization
    grounding_config['screen_width'] = screen_width
    grounding_config['screen_height'] = screen_height
    
    # Resolve the operating system platform of the current machine (windows/linux/darwin)
    import platform as sys_platform
    current_os = sys_platform.system().lower()
    
    # Instantiate Agent and inject model configs, runtime info, and platform type
    agent = KlickAgent(
        main_lmm_engine_config=main_lmm_engine_config,
        grounding_lmm_engine_config=grounding_config,
        runtime_info=runtime_info,
        platform=current_os
    )
    
    # Capture initial observation (screenshot for step 0, screen 1 only)
    initial_screenshot_path = os.path.join(output_dir, "step_0.png")
    with mss() as sct:
        monitor_1 = sct.monitors[1]
        sct_img = sct.grab(monitor_1)
        screenshot = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")
    screenshot.save(initial_screenshot_path, format="PNG")
    
    obs = {
        'screenshot_path': initial_screenshot_path
    }
    
    # Initialize agent
    logger.info(f"[*] Initializing KlickAgent for task: {task_instruction}")
    agent.initialize_agent(
        task_instruction=task_instruction,
        obs=obs
    )
    
    
    step = 0
    # Main loop: call generate_next_action repeatedly until completion
    while step < max_steps:
        logger.info(f"[{'-'*10} Step {step + 1} / {max_steps} {'-'*10}]")
        
            
        try:
            # Get the next action
            action_type, action_code, action_info = agent.generate_next_action(obs)
        except Exception as e:
            logger.error(f"[!] Error generating action: {e}")
            traceback.print_exc()
            break
            
        logger.info(f"[*] Action Type: {action_type}")
        
        # Handle UI-type operations: execute generated pyautogui code to advance physical system UI
        if action_type == ExecuteType.UI:
            logger.info("[*] Executing UI interaction code...")
            try:
                exec(action_code, globals(), {})
            except Exception as e:
                logger.error(f"[!] Failed to execute UI action: {e}")
                traceback.print_exc()
                
        # Handle ACTION-level system operations
        elif action_type == ExecuteType.ACTION:
            safe_code = str(action_code).strip().upper()
            if "DONE" in safe_code:
                logger.info("[+] Task marked as DONE by agent!")
                break
            elif "FAIL" in safe_code:
                logger.warning("[-] Task marked as FAIL by agent.")
                break
            else:
                logger.warning(f"[?] Unknown ACTION code: {action_code}")
        
        # Ensure response time for physical system UI and operations
        time.sleep(5)  
        
        # Take screenshot for the current step to update the page view (screen 1 only)
        screenshot_path = os.path.join(output_dir, f"step_{step + 1}.png")
        with mss() as sct:
            monitor_1 = sct.monitors[1]
            sct_img = sct.grab(monitor_1)
            screenshot = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")
        screenshot.save(screenshot_path, format="PNG")
        
        obs['screenshot_path'] = screenshot_path
        
        step += 1
        
    if step >= max_steps:
        logger.warning(f"[-] Reached max steps ({max_steps}) but task did not emit DONE.")
        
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

    return agent.work_history

if __name__ == "__main__":
    # Simple test entry point
    from agent_core.observer.runtime import RuntimeInfo

    task_list = [
        {
            'task': "Open Notepad, type 'Hello Klick Agent', and save it to the desktop as 'test.txt'",
            'output_dir': os.path.join(os.getcwd(), "test_outputs/task-01/"),
            'max_steps': 20,
            'prepare_code': [
                "import pyautogui; import time; pyautogui.hotkey('win'); time.sleep(1); pyautogui.write('notepad'); time.sleep(1); pyautogui.press('enter'); ",
                textwrap.dedent("""
                import pyautogui; 
                try:
                    import pyperclip
                except ImportError:
                    subprocess.run('echo "password" | sudo -S apt-get install -y xclip xsel', shell=True, check=True)
                    subprocess.check_call([subprocess.sys.executable, '-m', 'pip', 'install', 'pyperclip'])
                    import pyperclip

                pyautogui.click(x=720, y=810); import time; time.sleep(0.1); pyperclip.copy('Hello Klick Agent'); import time; time.sleep(0.5); pyautogui.hotkey('ctrl', 'v'); import time; time.sleep(1);
                """),
                "import pyautogui; pyautogui.hotkey('ctrl', 's');"
            ]
        },
        {
            'task': "Divide my image tilearray.png which is on desktop vertically into three equal sections. Then rearrange them in order with a gradient of warm tones, progressively becoming warmer from right to left as a new image \"rearranged.png\" on desktop.",
            'output_dir': os.path.join(os.getcwd(), "test_outputs/task-02/"),
            'max_steps': 20
        },
        {
            'task': "Highlight the text span starting with 'Hello' and ending with 'Agent' in the currently open notepad document.",
            'output_dir': os.path.join(os.getcwd(), "test_outputs/task-03/"),
            'max_steps': 1,
            'prepare_code': [
                "import pyautogui; import time; pyautogui.hotkey('win'); time.sleep(1); pyautogui.write('notepad'); time.sleep(1); pyautogui.press('enter'); ",
                textwrap.dedent("""
                import pyautogui; 
                try:
                    import pyperclip
                except ImportError:
                    subprocess.run('echo "password" | sudo -S apt-get install -y xclip xsel', shell=True, check=True)
                    subprocess.check_call([subprocess.sys.executable, '-m', 'pip', 'install', 'pyperclip'])
                    import pyperclip

                pyautogui.click(x=720, y=810); import time; time.sleep(0.1); pyperclip.copy('Hello Klick Agent, this is a test. Just a test.'); import time; time.sleep(0.5); pyautogui.hotkey('ctrl', 'v'); import time; time.sleep(1);
                """),
                # "import pyautogui; pyautogui.moveTo(408, 353); pyautogui.dragTo(555, 486, duration=1., button='left'); pyautogui.mouseUp();",
            ]
        },
    ]

    test_idx = 0
    
    # Assume a test task and runtime environment
    test_task = task_list[test_idx]['task']
    test_output_dir = task_list[test_idx]['output_dir']
    test_max_steps = task_list[test_idx].get('max_steps', 10)
    prepare_code = task_list[test_idx].get('prepare_code', None)
    if prepare_code:
        for code in prepare_code:
            print(code)
            exec(code, globals(), {})
            time.sleep(2)

    # Delete the log directory if it already exists
    if os.path.exists(test_output_dir):
        import shutil
        shutil.rmtree(test_output_dir)
    
    test_runtime = RuntimeInfo(log_dir=test_output_dir)
    
    # Alternatively, specify an absolute config_path; defaults to agent_core/conf/conf.yaml
    history = run_klick_agent_task(
        task_instruction=test_task,
        runtime_info=test_runtime,
        output_dir=test_output_dir,
        max_steps=test_max_steps
    )
    
    print("\n[+] Task execution completed. Total steps:", len(history))
