import logging
from agent_core.lmms.session import LMMSession
from agent_core.agents.system_prompts import SYSTEM_PROMPTS
from agent_core.observer.runtime import RuntimeInfo
from agent_core.lmms.engines import LMMEngine
from enum import Enum
import textwrap

logger = logging.getLogger(__name__)

# enum, code-agent status
class CodeAgentStatus(Enum):
    STANDBY = 0
    DONE = 1
    FAIL = 2
    RET_PYTHON = 3
    RET_BASH = 4

class CodeAgent:
    def __init__(self, engine_params: dict, budget: int = 20):
        if not engine_params:
            raise ValueError("CodeAgent: engine_params cannot be empty")

        self.engine_params = engine_params
        self.budget = budget

        self.lmm_session = LMMSession(
            name="CodeAgent",
            engine_params=engine_params,
            system_prompt=SYSTEM_PROMPTS.CODE_AGENT_PROMPT,
            num_images=-1,
            num_thoughts=2
        )
        self.summary_lmm_session = LMMSession(
            name="CodeAgentSummary",
            engine_params=engine_params,
            system_prompt=SYSTEM_PROMPTS.CODE_SUMMARY_AGENT_PROMPT,
        )

        self.task_instruction = None
        self.screenshot_path = None
        self.step_counter = 0

        self.agent_status = CodeAgentStatus.STANDBY
        self.code_excute_history = []

    def reset(self):
        self.lmm_session.reset()
        self.step_counter = 0
        self.agent_status = CodeAgentStatus.STANDBY
        self.code_excute_history = []
        self.task_instruction = None
        self.screenshot_path = None

    def _parse_code_from_response(self, response: str):
        rsp_upper = response.upper().strip()
        if rsp_upper.startswith("DONE"):
            return "DONE", "import time; time.sleep(1)"
        elif rsp_upper.startswith("FAIL"):
            return "FAIL", "import time; time.sleep(2)"

        """Extract code and determine type from action string."""
        if "```python" in response:
            code_type = "python"
            code = response.split("```python")[1].split("```")[0].strip()
        elif "```bash" in response:
            code_type = "bash"
            code = response.split("```bash")[1].split("```")[0].strip()
        elif "```" in response:
            code_type = None
            code = response.split("```")[1].split("```")[0].strip()
        else:
            code_type = None
            code = None

        logger.debug(
            f"Extracted code block: type={code_type}, length={len(code) if code else 0}"
        )
        return code_type, code
    
    def _process_bash2pycode(self, bash_code: str):
        lines = [line.strip() for line in bash_code.split('\n') if line.strip() and not line.strip().startswith('#')]
        # Concat all commands into one, separated by &&, to ensure sequential execution and stop on error.
        combined_cmd = " && ".join(lines)
            
        # Construct the pyautogui code
        pyautogui_code = "import pyautogui; import time; "
        
        # Open terminal shortcut (Ctrl+Alt+T is common for Linux)
        pyautogui_code += "pyautogui.hotkey('ctrl', 'alt', 't'); time.sleep(4); "
        
        # Type the combined command
        pyautogui_code += f"pyautogui.write({repr(combined_cmd)}, interval=0.01); "
        pyautogui_code += "pyautogui.press('enter'); "
        pyautogui_code += "time.sleep(2); "
        
        return pyautogui_code

    def initialize(self, task_instruction: str, screenshot_path: str, runtime_info: RuntimeInfo):
        self.reset()
        
        self.task_instruction = task_instruction
        self.screenshot_path = screenshot_path

        saved_knowledge = runtime_info.important_information_notes
        if saved_knowledge is not None and saved_knowledge != "":
            code_agent_system_prompt = SYSTEM_PROMPTS.CODE_AGENT_PROMPT + "\n\nImportant Information:\n" + saved_knowledge
            self.lmm_session.set_system_prompt(code_agent_system_prompt)

        self.lmm_session.add_message(
            role="user",
            text_content=f"Task: {task_instruction}\n\nCurrent screenshot is provided for context.",
            image_content=screenshot_path,
        )

        logger.info("=" * 60)
        logger.info("STARTING CodeAgent")
        logger.info("Code task: %s", task_instruction)
        logger.info("Code budget: %d", self.budget)
        logger.info("Screenshot path: %s", screenshot_path)
        logger.info("\n")

    def _generate_next_step(self, runtime_info: RuntimeInfo, prev_execution_result: str = None):
        """Pure generation and parsing logic, extracted from generate_code."""
        if self.step_counter > 0:
            logger.info("CodeAgent: Previous execution result: %s", prev_execution_result)
            self.lmm_session.add_message(
                role="user",
                text_content=prev_execution_result if prev_execution_result else "No previous execution result",
            )
            
        # Call LMM to generate code
        response, thinking, usage = self.lmm_session.call_lmm(runtime_info=runtime_info, temperature=1.0, use_thinking=True)
        self.lmm_session.add_message(
            role="assistant",
            text_content=response,
        )
        self.code_excute_history.append(
            {
                "step": self.step_counter,
                "thinking": thinking,
                "response": response,
                "usage": usage,
            }
        )

        # Extract thoughts from response
        response_text, thoughts_in_response = LMMEngine.split_thinking_response(response)
        if thoughts_in_response:
            thinking = thoughts_in_response

        # Parse code from results
        code_type, code = self._parse_code_from_response(response_text)
        logger.info("CodeAgent parse_code: Code type: %s", code_type)
        
        # Process based on code_type (retain existing conversion logic)
        if code_type == "bash":
            # OSWorld has issues with bash, convert to pyautogui code for execution first.
            code = self._process_bash2pycode(code)
        
        return {
            "code_type": code_type,
            "code": code,
            "thinking": thinking,
            "usage": usage,
            "response": response_text
        }

    def run_codeagent(self, runtime_info: RuntimeInfo):
        """Automated loop to generate and execute code until completion or budget limit."""
        logger.info("CodeAgent: Starting run_codeagent loop")
        pre_code_execute_result = None
        complete_reason = ''
        
        last_step_result = None

        while self.step_counter < self.budget:
            logger.info("=" * 10)
            logger.info("CodeAgent: Step %d/%d", self.step_counter + 1, self.budget)
            
            # 1. Generate next step
            try:
                last_step_result = self._generate_next_step(runtime_info, pre_code_execute_result)
            except Exception as e:
                import traceback
                logger.error("CodeAgent: Error during generation: %s", e)
                logger.error(traceback.format_exc())
                self.agent_status = CodeAgentStatus.FAIL
                complete_reason = 'GENERATION_ERROR'
                break
                
            code_type = last_step_result["code_type"]
            code = last_step_result["code"]
            
            # Record step count
            self.step_counter += 1
            
            # 2. Check for completion or failure signals from LLM
            if code_type == "DONE":
                self.agent_status = CodeAgentStatus.DONE
                complete_reason = 'DONE'
                logger.info("CodeAgent: Task marked as DONE")
                break
            elif code_type == "FAIL":
                self.agent_status = CodeAgentStatus.FAIL
                complete_reason = 'FAIL'
                logger.info("CodeAgent: Task marked as FAIL")
                break
            elif code_type is None:
                self.agent_status = CodeAgentStatus.FAIL
                complete_reason = 'NO_CODE_EXTRACTED'
                logger.error("CodeAgent: No code extracted from response")
                break
            
            # 3. Execute code via RuntimeInfo
            logger.info("CodeAgent: Executing %s code...", code_type)
            if code_type == "python":
                self.agent_status = CodeAgentStatus.RET_PYTHON
                pre_code_execute_result = runtime_info.execute_python(code)
            elif code_type == "bash":
                self.agent_status = CodeAgentStatus.RET_BASH
                # Even if converted to python, execute via execute_bash per requirement
                pre_code_execute_result = runtime_info.execute_bash(code)
            else:
                logger.error("CodeAgent parse_code: Unknown code type: %s", code_type)
                self.agent_status = CodeAgentStatus.FAIL
                complete_reason = f'UNKNOWN_CODE_TYPE_{code_type}'
                break
            
            logger.info("CodeAgent: Execution result length: %d", len(pre_code_execute_result) if pre_code_execute_result else 0)

        # 4. Handle budget exceeded
        if self.step_counter >= self.budget and self.agent_status not in [CodeAgentStatus.DONE, CodeAgentStatus.FAIL]:
            logger.info("CodeAgent: Budget exceeded")
            self.agent_status = CodeAgentStatus.FAIL
            complete_reason = 'BUDGET_EXCEEDED'
            
        # 5. Generate and save action summary
        summary_thinking, summary_response, summary_usage = self._generate_codeagent_summary(runtime_info)
        logger.info("CodeAgent: Summary: %s", summary_response)
        
        # Organize execution results as part of the final output
        sub_agent_message = '\nCODE AGENT RESULT:\n'
        sub_agent_message += f"Task/Subtask Instruction: {self.task_instruction}\n"
        sub_agent_message += f"Steps Completed: {self.step_counter}, Max Steps: {self.budget}\n"
        sub_agent_message += f"Complete Reason: {complete_reason}\n"
        sub_agent_message += f"Summary: {summary_response}\n"

        # Consistent return format with generate_code
        return {
            "status": self.agent_status,
            "complete_reason": complete_reason,
            "code_type": last_step_result.get("code_type") if last_step_result else None,
            "code": last_step_result.get("code") if last_step_result else None,
            "thinking": last_step_result.get("thinking") if last_step_result else None,
            "usage": last_step_result.get("usage") if last_step_result else None,
            "summary_thinking": summary_thinking,
            "summary_response": summary_response,
            "summary_usage": summary_usage,
            "sub_agent_message": sub_agent_message,  # Added formatted result string
            "step_counter": self.step_counter,
            "budget": self.budget,
            'task': self.task_instruction,
            "total_usage": self.get_token_usage()
        }

    def generate_code(self, runtime_info: RuntimeInfo, prev_execution_result: str = None):
        complete_reason = ''
        code_type = ''
        code, thinking, usage = None, None, None
        summary_thinking, summary_response, summary_usage = None, None, None

        if self.step_counter < self.budget:
            logger.info("=" * 10)
            logger.info("CodeAgent: Step %d/%d", self.step_counter + 1, self.budget)

            # Set initial or history messages based on step count
            if self.step_counter == 0:
                logger.info("CodeAgent: Initializing with task instruction: %s", self.task_instruction)
            else:
                logger.info("CodeAgent: Previous execution result: %s", prev_execution_result)
                self.lmm_session.add_message(
                    role="user",
                    text_content=prev_execution_result if prev_execution_result else "No previous execution result",
                )

            # Call LMM to generate code
            response, thinking, usage = self.lmm_session.call_lmm(runtime_info=runtime_info, temperature=1.0, use_thinking=True)
            self.lmm_session.add_message(
                role="assistant",
                text_content=response,
            )
            self.code_excute_history.append(
                {
                    "step": self.step_counter,
                    "thinking": thinking,
                    "response": response,
                    "usage": usage,
                }
            )

            # Extract thoughts from response
            response, thoughts_in_response = LMMEngine.split_thinking_response(response)
            if thoughts_in_response:
                thinking = thoughts_in_response

            # logger.debug("CodeAgent generate_code: Thinking: %s", thinking)
            # logger.debug("CodeAgent generate_code: Response: %s", response)
            # logger.debug("CodeAgent generate_code: Usage: %s", usage)

            # Parse code from results
            code_type, code = self._parse_code_from_response(response)
            logger.info("CodeAgent parse_code: Code type: %s", code_type)
            logger.info("CodeAgent parse_code: Code: %s", code)

            # Record step count
            self.step_counter += 1

            # Process based on code_type
            is_finished = False
            if code_type == "DONE":
                self.agent_status = CodeAgentStatus.DONE
                complete_reason = 'DONE'
                code = "import time; time.sleep(1)"
                logger.info("CodeAgent: DONE")
                is_finished = True
            elif code_type == "FAIL":
                self.agent_status = CodeAgentStatus.FAIL
                complete_reason = 'FAIL'
                code = "import time; time.sleep(2)"
                logger.info("CodeAgent: FAIL")
                is_finished = True
            elif code_type == "bash":
                self.agent_status = CodeAgentStatus.RET_BASH
                # OSWorld has issues with bash, convert to pyautogui code for execution first.
                code = self._process_bash2pycode(code)
                logger.info("CodeAgent: RET_BASH")
            elif code_type == "python":
                self.agent_status = CodeAgentStatus.RET_PYTHON
                logger.info("CodeAgent: RET_PYTHON")
            else:
                logger.error("CodeAgent parse_code: Unknown code type: %s", code_type)
                raise ValueError(f"CodeAgent parse_code: Unknown code type: {code_type}")

            if is_finished:
                summary_thinking, summary_response, summary_usage = self._generate_codeagent_summary(runtime_info)
                logger.info("CodeAgent: Summary: %s", summary_response)
        else:
            logger.info("CodeAgent: Budget exceeded, generating summary")
            self.agent_status = CodeAgentStatus.FAIL
            complete_reason = 'BUDGET_EXCEEDED'
            code = "import time; time.sleep(3)"
            summary_thinking, summary_response, summary_usage = self._generate_codeagent_summary(runtime_info)
            
        code_agent_result = {
            "status": self.agent_status,
            "complete_reason": complete_reason,
            "code_type": code_type,
            "code": code,
            "thinking": thinking,
            "usage": usage,
            "summary_thinking": summary_thinking,
            "summary_response": summary_response,
            "summary_usage": summary_usage,
            "step_counter": self.step_counter,
            "budget": self.budget,
            'task': self.task_instruction,
        }
        
        return code_agent_result

    def _generate_codeagent_summary(self, runtime_info: RuntimeInfo):
        self.summary_lmm_session.reset()

        # Concatenate execution history
        summary_text = f"Task: {self.task_instruction}\n\nExecution Steps:\n"
        for step in self.code_excute_history:
            summary_text += f"Step {step['step']}:\n"
            summary_text += f"Thinking: {step['thinking']}\n"
            summary_text += f"Code: {step['response']}\n"
        summary_text += SYSTEM_PROMPTS.CODE_SUMMARY_AGENT_USER_PROMPT_SUFFIX
        
        self.summary_lmm_session.add_message(
            role="user",
            text_content=summary_text,
        )

        response, thinking, usage = self.summary_lmm_session.call_lmm(runtime_info=runtime_info, temperature=0.0, use_thinking=False)
        return thinking, response, usage

    def get_token_usage(self) -> dict:
        merged_usage = {}
        for session in [self.lmm_session, self.summary_lmm_session]:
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
        return merged_usage
