from typing import Dict, List, Optional, Tuple, Callable
import logging
import time
import re
from functools import partial
import textwrap

from agent_core.observer.runtime import RuntimeInfo
from agent_core.agents.system_prompts import SYSTEM_PROMPTS
from agent_core.agents.klick_executor import KlickExecutor, ExecuteType
from agent_core.common.checkers import SINGLE_ACTION_CHECKER, ACTION_CODE_CHECKER
from agent_core.lmms.session import LMMSession
from agent_core.common.common_utils import create_pyautogui_code

logger = logging.getLogger(__name__)

class KlickAgent:
    def __init__(
        self,
        main_lmm_engine_config: Dict,
        grounding_lmm_engine_config: Dict,
        runtime_info: RuntimeInfo,
        platform: str = 'ubuntu'
    ):
        self.task_instruction = ''
        self.runtime_info = runtime_info
        self.platform = platform
        self.use_thinking = True

        self.step_counter = 0
    
        self.task_plan_lmm = None
        self.generate_action_lmm = None
        self.reflection_lmm = None

        self.executor = None
        self.plan = ''

        self.main_lmm_engine_config = main_lmm_engine_config
        self.grounding_lmm_engine_config = grounding_lmm_engine_config

        self.work_history = []

    
    def _generate_task_plan(self, obs: Dict) -> Tuple[str, str]:
        text_content = textwrap.dedent(
            f"""
            Task Description: {self.task_instruction}
            """
        )
        self.task_plan_lmm.add_message(role='user', text_content=text_content)

        plan, plan_thoughts, plan_usage = self.task_plan_lmm.call_lmm(self.runtime_info, use_thinking=self.use_thinking)

        # 提取执行计划
        if "(Execution Plan)" in plan:
            plan = plan[plan.find("(Execution Plan)"):]
        plan = plan.strip()

        logger.info(f"Generated task plan: {plan}")
        logger.info(f"Generated task plan thoughts: {plan_thoughts}")

        return plan, plan_thoughts

    def _parse_action_from_response(self, input_string: str):
        """Parses a string to extract each line of code enclosed in triple backticks (```)

        Args:
            input_string (str): The input string containing code snippets.

        Returns:
            str: The last code snippet found in the input string, or an empty string if no code is found.
        """
        input_string = input_string.strip()

        # This regular expression will match both ```code``` and ```python code```
        # and capture the `code` part. It uses a non-greedy match for the content inside.
        pattern = r"```(?:\w+\s+)?(.*?)```"

        # Find all non-overlapping matches in the string
        matches = re.findall(pattern, input_string, re.DOTALL)
        if len(matches) == 0:
            # return []
            return ""
        relevant_code = matches[
            -1
        ]  # We only care about the last match given it is the grounded action
        return relevant_code

    
    def _generate_reflection(self, obs: Dict) -> Tuple[str, str]:
        if self.step_counter == 0:
            self.reflection_lmm.add_message(
                role='user', 
                text_content='The initial screen is provided. No action has been taken yet.',
                image_content=obs['screenshot_path']
            )

            return '', ''
        else:
            pre_action = self.work_history[-1]['action_generate']['action-rsp']
            self.reflection_lmm.add_message(
                role='user', 
                image_content=obs['screenshot_path'],
                text_content=pre_action
            )

            reflection, reflection_thoughts, reflection_usage = self.reflection_lmm.call_lmm(self.runtime_info, use_thinking=self.use_thinking)
            logger.info(f"Step {self.step_counter}: Generated reflection: {reflection}")
            logger.info(f"Step {self.step_counter}: Generated reflection thoughts: {reflection_thoughts}")
            logger.info(f"Step {self.step_counter}: Generated reflection usage: {reflection_usage}")

            return reflection, reflection_thoughts

    def _generate_action(self, lmm_result_checkers: List[Tuple[Callable, str]]):
        max_retries = 3
        generate_action_error_feedback_msgs = []
        for attempt in range(max_retries):
            response, thinking, usage = self.generate_action_lmm.call_lmm(self.runtime_info, use_thinking=self.use_thinking, temp_messages=generate_action_error_feedback_msgs)
            action = self._parse_action_from_response(response)
            
            err_msgs = []
            for checker in lmm_result_checkers:
                is_success, error_message = checker(action)
                if not is_success:
                    logger.error(f"Step {self.step_counter}: attempt {attempt} check failed, err-msg: {error_message}")
                    err_msgs.append(error_message)
            
            if not err_msgs:
                logger.debug(f"Step {self.step_counter}: attempt {attempt} check passed")
                return action, response, thinking
            
            logger.error(f"Step {self.step_counter}: attempt {attempt} check failed, err-msgs: {err_msgs}")

            generate_action_error_feedback_msgs.append(
                self.generate_action_lmm.create_message(
                    role='assistant',
                    text_content=response,
                    thoughts=thinking
                )
            )

            # 将错误信息以“- feedback\n”的方式进行拼接
            feedback_msg = ""
            for err_msg in err_msgs:
                feedback_msg += f"- feedback\n{err_msg}\n"
            
            generate_action_error_feedback_msgs.append(
                self.generate_action_lmm.create_message(
                    role='user',
                    text_content=SYSTEM_PROMPTS.FORMATTING_FEEDBACK_PROMPT.replace('FORMATTING_FEEDBACK', feedback_msg)
                )
            )

            time.sleep(1)
        
        logger.error(f"Step {self.step_counter}: attempt {max_retries} check failed, err-msgs: {err_msgs}")
        raise ValueError(f"Step {self.step_counter}: attempt {max_retries} check failed, err-msgs: {err_msgs}")
        
    def initialize_agent(self, task_instruction: str, obs: Dict):
        self.task_instruction = task_instruction

        # 对任务进行规划
        plan_system_prompt = SYSTEM_PROMPTS.PLANNING_ON_TRAJECTORY
        plan_system_prompt = plan_system_prompt.replace('CURRENT_OS', self.platform)

        self.task_plan_lmm = LMMSession(name='TaskPlan', engine_params=self.main_lmm_engine_config, system_prompt=plan_system_prompt)
        self.plan, plan_thoughts = self._generate_task_plan(obs)

        # 初始化执行者
        self.executor = KlickExecutor(
            task=self.task_instruction,
            code_engine_params=self.main_lmm_engine_config,
            grounding_engine_params=self.grounding_lmm_engine_config,
            runtime_info=self.runtime_info
        )
        self.executor.set_platform(self.platform)

        # 初始化动作生成lmm
        generate_action_system_prompt = SYSTEM_PROMPTS.construct_simple_worker_procedural_memory(
            type(self.executor), skipped_actions=[]
        )
        generate_action_system_prompt = generate_action_system_prompt.replace('CURRENT_OS', self.platform)
        generate_action_system_prompt = generate_action_system_prompt.replace('TASK_DESCRIPTION', self.task_instruction)
        generate_action_system_prompt = generate_action_system_prompt.replace('$$TASK_EXECUTION_PLAN$$', self.plan)

        self.generate_action_lmm = LMMSession(name='GenerateAction', engine_params=self.main_lmm_engine_config, system_prompt=generate_action_system_prompt, num_images=2, num_thoughts=2)

        # 初始化反思lmm
        reflection_system_prompt = SYSTEM_PROMPTS.REFLECTION_ON_TRAJECTORY + textwrap.dedent(
            f"""\n
            Task Description: {self.task_instruction}
            Execution Plan: {self.plan}
            Current Trajectory below:
            """
        )
        self.reflection_lmm = LMMSession(name='Reflection', engine_params=self.main_lmm_engine_config, system_prompt=reflection_system_prompt, num_images=2, num_thoughts=2)

        self.step_counter = 0

    def generate_next_action(self, obs: Dict) -> Tuple[ExecuteType, str, Dict]:
        # 设置执行者的截图路径
        self.executor.set_screenshot_path(obs['screenshot_path'])

        # 反思之前的运行内容
        reflection, reflection_thoughts = self._generate_reflection(obs)

        # 准备本轮生成动作的用户消息
        user_message = None
        if self.step_counter == 0:
            user_message = 'The initial screen is provided. No action has been taken yet.'
        else:
            user_message = f"REFLECTION: You may use this reflection on the previous action and overall trajectory:\n{reflection}\n"
        
        # 将保存的需要关注的信息添加到消息中
        saved_knowledge = self.executor.get_saved_knowledge()
        if saved_knowledge:
            logger.info(f"Step {self.step_counter}: Get Saved knowledge: {saved_knowledge}")
            user_message += f"\nCurrent Text Buffer = [{saved_knowledge}]\n"
            self.runtime_info.important_information_notes = saved_knowledge
        
        # 整理code-agent的结果
        sub_agent_message = self.executor.get_last_code_agent_result()
        if sub_agent_message:
            user_message += sub_agent_message

        # 准备结果检查器
        lmm_result_checkers = [
            SINGLE_ACTION_CHECKER,
            partial(ACTION_CODE_CHECKER, self.executor),
        ]

        # 添加用户消息，生成下一个动作
        self.generate_action_lmm.add_message(
            role='user',
            image_content=obs['screenshot_path'],
            text_content=user_message
        )

        # 调用大模型生成下一个动作，并且对结果进行检查
        action, lmm_response, lmm_thoughts = self._generate_action(lmm_result_checkers)

        self.generate_action_lmm.add_message(
            role='assistant',
            text_content=lmm_response,
            thoughts=lmm_thoughts
        )
        
        logger.info(f"Step {self.step_counter}: Generated action: {action}")
        logger.info(f"Step {self.step_counter}: Generated action thoughts: {lmm_thoughts}")
        logger.debug(f"Step {self.step_counter}: Generated action response: {lmm_response}")
        
        # 将action展开成真正的代码
        action_type, action_code = create_pyautogui_code(self.executor, action)
        logger.info(f"Step {self.step_counter}: Generated action type: {action_type}")
        logger.info(f"Step {self.step_counter}: Generated action code: {action_code}")

        # 记录运行记录
        self.work_history.append({
            'reflection': {
                'reflection': reflection,
                'thoughts': reflection_thoughts
            },
            'action_generate': {
                'action-rsp': lmm_response,
                'action-thoughts': lmm_thoughts,
                'action': action,
                'action-type': action_type,
                'action-code': action_code
            },
        })

        # 封装结果
        action_info_wrapper = {
            'action_type': action_type,
            'action_code': action_code,
            'ori_action': action,
            'reflection': reflection,
            'reflection_thoughts': reflection_thoughts,
            'action_generate_response': lmm_response,
            'action_generate_thoughts': lmm_thoughts,
            'sub_agent_result': None
        }

        self.step_counter += 1
        self.runtime_info.step_num = self.step_counter

        return action_type, action_code, action_info_wrapper

    def get_total_usage(self) -> dict:
        merged_usage = {}
        for session_attr in ['task_plan_lmm', 'generate_action_lmm', 'reflection_lmm']:
            session = getattr(self, session_attr, None)
            if session:
                s_u = session.get_token_usage()
                for model, usage in s_u.items():
                    if model not in merged_usage:
                        merged_usage[model] = {
                            "input_tokens": 0, "output_tokens": 0,
                            "cached_input_tokens": 0, "cache_creation_input_tokens": 0,
                            "reasoning_tokens": 0
                        }
                    for k, v in usage.items():
                        merged_usage[model][k] += v
        if hasattr(self, 'executor') and self.executor:
            ex_usage = self.executor.get_token_usage()
            for model, usage in ex_usage.items():
                if model not in merged_usage:
                    merged_usage[model] = {
                        "input_tokens": 0, "output_tokens": 0,
                        "cached_input_tokens": 0, "cache_creation_input_tokens": 0,
                        "reasoning_tokens": 0
                    }
                for k, v in usage.items():
                    merged_usage[model][k] += v
        return merged_usage
        
            
