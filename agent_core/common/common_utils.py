import re
import logging

logger = logging.getLogger(__name__)

def extract_agent_functions(code):
    """Extracts all agent function calls from the given code.

    Args:
        code (str): The code string to search for agent function calls.

    Returns:
        list: A list of all agent function calls found in the code.
    """
    pattern = r"(agent\.\w+\(\s*.*\))"  # Matches
    return re.findall(pattern, code)

def create_pyautogui_code(agent, code: str, dry_run: bool = False) -> str:
    """
    Attempts to evaluate the code into a pyautogui code snippet with grounded actions using the observation screenshot.

    Args:
        agent (ACI): The grounding agent to use for evaluation.
        code (str): The code string to evaluate.
        dry_run (bool): Whether to run in dry run mode (skipping grounding calls).

    Returns:
        exec_code (str): The pyautogui code to execute the grounded action.

    Raises:
        Exception: If there is an error in evaluating the code.
    """
    try:
        agent.set_dry_run_flag(dry_run)
        exec_type, exec_code = eval(code)
        return exec_type, exec_code
    except Exception as e:
        logger.error(f"Failed to evaluate code: {e}")
        return None, None