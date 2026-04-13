import os
import json
from typing import Optional, Dict, Any

class RuntimeInfo:
    def __init__(self, log_dir: str, env: Any = None):
        self.step_num: int = 0
        self.log_dir: str = log_dir
        self.env = env
        self.llm_call_log_path: str = os.path.join(log_dir, "llm_call_log.jsonl")

        # 初始化日志文件夹
        os.makedirs(self.log_dir, exist_ok=True)

        # 如果llm调用日志已经存在，则清理
        if os.path.exists(self.llm_call_log_path):
            os.remove(self.llm_call_log_path)
        
        self.important_information_notes = None
    
    def increment_step(self):
        """Increment the step number by 1."""
        self.step_num += 1

    def log_llm_call(self, session_name, model, prompt, response, response_thinking, usage, use_thinking=False):
        """Log an LLM call to the log file."""
        llm_call = {
            "step_num": self.step_num,
            "session_name": session_name,
            "model": model,
            "prompt": prompt,
            "use_thinking": use_thinking,
            "thinking": response_thinking,
            "response": response,
            "usage": usage,
        }
        with open(self.llm_call_log_path, "a", encoding='utf-8') as f:
            f.write(json.dumps(llm_call, ensure_ascii=False) + "\n")

    def execute_python(self, code: str) -> str:
        """Execute python code, OSWorld assessment or local execution."""
        if self.env:
            # OSWorld evaluation part
            try:
                # Based on lib_run_single.py, OSWorld uses env.controller.run_python_script
                result = self.env.controller.run_python_script(code)
                
                exec_result = ""
                if result: 
                    exec_result += f"STDOUT:\n{result}\n"
                if not exec_result.strip():
                    exec_result = "Code executed successfully with no output."
                return exec_result
            except Exception:
                import traceback
                error_msg = traceback.format_exc()
                return f"Error during code execution:\n{error_msg}"
        else:
            # Local execution part
            import sys
            import io
            import traceback
            
            # Replicate the logic from klick_runner.py
            # 捕获 stdout 和 stderr 来获得 Python 执行产生的结果
            old_stdout, old_stderr = sys.stdout, sys.stderr
            redirected_out, redirected_err = io.StringIO(), io.StringIO()
            sys.stdout, sys.stderr = redirected_out, redirected_err
            
            try:
                # 在独立空间执行代码以避免环境污染
                local_vars = {}
                global_vars = globals().copy()
                if code is not None and isinstance(code, str):
                    exec(code, global_vars, local_vars)
                else:
                    print("No executable code provided.", file=sys.stderr)
                
                # 重新恢复系统的控制台输出
                sys.stdout, sys.stderr = old_stdout, old_stderr
                
                stdout_str = redirected_out.getvalue()
                stderr_str = redirected_err.getvalue()
                
                # 重组运行结果传给下一轮
                exec_result = ""
                if stdout_str: exec_result += f"STDOUT:\n{stdout_str}\n"
                if stderr_str: exec_result += f"STDERR:\n{stderr_str}\n"
                
                if not exec_result.strip():
                    exec_result = "Code executed successfully with no output."
                    
                return exec_result
            except Exception:
                # 发生异常也需作为结果回传
                sys.stdout, sys.stderr = old_stdout, old_stderr
                error_msg = traceback.format_exc()
                return f"Error during code execution:\n{error_msg}"

    def execute_bash(self, code: str) -> str:
        """Execute bash command, OSWorld assessment or local execution."""
        if self.env:
            # OSWorld evaluation part
            try:
                # Based on lib_run_single.py, OSWorld uses env.controller.execute_python_command 
                # followed by env.controller.get_terminal_output() for BASH
                self.env.controller.execute_python_command(code)
                result = self.env.controller.get_terminal_output()
                
                return result
            except Exception:
                import traceback
                error_msg = traceback.format_exc()
                return f"Error during bash execution:\n{error_msg}"
        else:
            # Local execution part
            import subprocess
            import traceback
            if code is not None and isinstance(code, str):
                try:
                    # 确保是在命令解释器中执行
                    process = subprocess.Popen(
                        code, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
                    )
                    stdout_str, stderr_str = process.communicate()
                    
                    exec_result = ""
                    if stdout_str: exec_result += f"STDOUT:\n{stdout_str}\n"
                    if stderr_str: exec_result += f"STDERR:\n{stderr_str}\n"
                    if not exec_result.strip():
                        exec_result = "Bash code executed successfully with no output."
                        
                    return exec_result
                except Exception:
                    error_msg = traceback.format_exc()
                    return f"Error during bash execution:\n{error_msg}"
            else:
                return "No executable bash code provided."
