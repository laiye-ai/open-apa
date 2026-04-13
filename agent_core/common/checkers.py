from agent_core.common.common_utils import extract_agent_functions, create_pyautogui_code

# 用于检查是否只包含一个agent函数调用
single_action_check = (
    lambda code: len(extract_agent_functions(code)) == 1
)
single_action_error_msg = (
    "Incorrect code: There must be a single agent action in the code response."
)
SINGLE_ACTION_CHECKER = lambda code: (
    single_action_check(code),
    single_action_error_msg,
)

# 用于检查是否成功创建了pyautogui代码
action_code_check = (
    lambda agent, code: create_pyautogui_code(agent, code, dry_run=True)[0] is not None
)
action_code_error_msg = (
    "Incorrect code: The agent action must be a valid function and use valid parameters from the docstring list."
)
ACTION_CODE_CHECKER = lambda agent, code: (
    action_code_check(agent, code),
    action_code_error_msg,
)
