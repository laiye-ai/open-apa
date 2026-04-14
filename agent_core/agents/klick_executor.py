from agent_core.agents.code_agent import CodeAgent, CodeAgentStatus
from agent_core.agents.grounding_agent import GroundingAgent
from agent_core.agents.executor_preset_code import *
from agent_core.observer.runtime import RuntimeInfo
from typing import Dict, List, Optional, Tuple, Any, Callable, Union
from enum import Enum
import logging

logger = logging.getLogger(__name__)

# Agent action decorator
def agent_action(func):
    func.is_agent_action = True
    return func

class ExecuteType(Enum):
    ACTION = 1
    UI = 2
    CODE = 3
    BASH = 4

class KlickExecutor:
    def __init__(self, task: str, code_engine_params: dict, grounding_engine_params: dict, runtime_info: RuntimeInfo):
        self.task = task
        self.screenshot_path = ''
        self.runtime_info = runtime_info

        # Code-agent
        self.code_agent = CodeAgent(code_engine_params)
        self.last_code_agent_result: Optional[str] = None  # Used to record the execution results of CodeAgent
        self.last_code_agent_full_result: Optional[dict] = None  # Used to record the full execution results of CodeAgent

        # grounding
        screen_width = grounding_engine_params.get("screen_width", 1920)
        screen_height = grounding_engine_params.get("screen_height", 1080)
        self.grounding_agent = GroundingAgent(self.runtime_info, grounding_engine_params, screen_width=screen_width, screen_height=screen_height)

        # Dry run flag
        # When True, skip actual LLM calls and other operations to save time and token costs
        # Usually used for simulation to check if actions are valid
        self.dry_run = False

        # Used to record important information
        self.information_notes = []
        
        self.platform = "linux"

    def set_platform(self, platform: str):
        platform = platform.lower()
        if platform in ["win32", "windows"]:
            self.platform = "windows"
        elif platform in ["darwin", "macos", "mac"]:
            self.platform = "macos"
        elif platform in ["linux", "ubuntu"]:
            self.platform = "linux"
        else:
            self.platform = platform
            
        if self.platform == "windows":
            self.scroll.__func__.__doc__ = """Scroll the element in the specified direction
        Args:
            element_description:str, a very detailed description of which element to enter scroll in. This description should be at least a full sentence.
            clicks:int, the number of clicks to scroll can be positive (up) or negative (down). The basic unit for a single scroll is 120.
            shift:bool, whether to use shift+scroll for horizontal scrolling
        """
        else:
            self.scroll.__func__.__doc__ = """Scroll the element in the specified direction
        Args:
            element_description:str, a very detailed description of which element to enter scroll in. This description should be at least a full sentence.
            clicks:int, the number of clicks to scroll can be positive (up) or negative (down).
            shift:bool, whether to use shift+scroll for horizontal scrolling
        """
            
    def _reset_subagents(self):
        pass

    def get_token_usage(self) -> dict:
        merged_usage = {}
        for agent_attr in ['code_agent', 'grounding_agent']:
            if hasattr(self, agent_attr):
                agent = getattr(self, agent_attr)
                if agent:
                    agent_usage = agent.get_token_usage()
                    for model, usage in agent_usage.items():
                        if model not in merged_usage:
                            merged_usage[model] = {
                                "input_tokens": 0, "output_tokens": 0,
                                "cached_input_tokens": 0, "cache_creation_input_tokens": 0,
                                "reasoning_tokens": 0
                            }
                        for k, v in usage.items():
                            merged_usage[model][k] += v
        return merged_usage


    def set_dry_run_flag(self, dry_run: bool):
        self.dry_run = dry_run

    def set_screenshot_path(self, screenshot_path: str):
        self.screenshot_path = screenshot_path
        
    def get_element_coordinate(self, element_description: str) -> List[int]:
        if self.dry_run:
            logger.info(f"Get element coordinate, description: {element_description}, dry run mode, return [0, 0]")
            return [0, 0]
        else:
            logger.info(f"Get element coordinate, description: {element_description}, screenshot_path: {self.screenshot_path}")
            return self.grounding_agent.get_element_coordinate(element_description, self.screenshot_path)
    
    def get_text_span_coords(self, starting_phrase: str, alignment: str, screenshot_path: str = None, ocr_table: str = None, ocr_elements: List[Dict] = None) -> List[int]:
        target_screenshot = screenshot_path if screenshot_path else self.screenshot_path
        if self.dry_run:
            logger.info(f"Get text span coordinates, starting_phrase: {starting_phrase}, alignment: {alignment}, dry run mode, return [0, 0]")
            return [0, 0]
        else:
            logger.info(f"Get text span coordinates, starting_phrase: {starting_phrase}, alignment: {alignment}, screenshot_path: {target_screenshot}")
            return self.grounding_agent.get_text_span_coords(starting_phrase, target_screenshot, alignment, ocr_table=ocr_table, ocr_elements=ocr_elements)
    
    def get_color_hex_by_llm(self, color_description: str, target_app: str = None):
        if self.dry_run:
            logger.info(f"Get color hex, color_description: {color_description}, target_app: {target_app}, dry run mode, return #000000")
            return "#000000"
        else:
            logger.info(f"Get color hex, color_description: {color_description}, target_app: {target_app}")
            return self.grounding_agent.get_color_hex(color_description, target_app)

    def get_saved_knowledge(self) -> str:
        return ','.join(self.information_notes)

    # Check if any sub-agent is currently running
    # If so, return True to indicate interception is needed
    # If not, return False to indicate no interception is needed
    def get_last_code_agent_result(self) -> Optional[str]:
        """Retrieve and clear the recorded CodeAgent execution result."""
        res = self.last_code_agent_result
        self.last_code_agent_result = None
        return res

    def is_intercepted_by_subagent(self):
        return False
    

    @agent_action
    def click(self, element_description: str, num_clicks: int = 1, button_type: str = "left", hold_keys: Union[str, List] = []):
        """Click on the element
        Args:
            element_description: str, a detailed descriptions of which element to click on.
            num_clicks: int, number of times to click the element
            button_type: str, which mouse button to press can be "left", "middle", or "right"
            hold_keys: str or list of keys to hold while clicking
        """
        if isinstance(hold_keys, str):
            hold_keys = [hold_keys]

        x, y = self.get_element_coordinate(element_description)
        
        pycode = "import pyautogui; "
        for key in hold_keys:
            pycode += f"pyautogui.keyDown({repr(key)}); "
        pycode += f"pyautogui.click(x={x}, y={y}, clicks={num_clicks}, button={repr(button_type)}); "
        for key in hold_keys:
            pycode += f"pyautogui.keyUp({repr(key)}); "
        return ExecuteType.UI, pycode

    # @agent_action
    # def click_multiple(self, element_descriptions: List[str], num_clicks: int = 1, button_type: str = "left", interval: float = 0.5, hold_keys: Union[str, List] = []):
    #     """Click on multiple elements sequentially
    #     Args:
    #         element_descriptions: List[str], a list of detailed descriptions of which elements to click on.
    #         num_clicks: int, number of times to click each element
    #         button_type: str, which mouse button to press
    #         interval: float, time to wait between clicks in seconds
    #         hold_keys: str or list of keys to hold while clicking
    #     """
    #     if isinstance(hold_keys, str):
    #         hold_keys = [hold_keys]

    #     pycode = "import pyautogui; import time; "
    #     for key in hold_keys:
    #         pycode += f"pyautogui.keyDown({repr(key)}); "

    #     for i, desc in enumerate(element_descriptions):
    #         x, y = self.get_element_coordinate(desc)
    #         pycode += f"pyautogui.click(x={x}, y={y}, clicks={num_clicks}, button={repr(button_type)}); "
    #         if i < len(element_descriptions) - 1 and interval > 0:
    #             pycode += f"time.sleep({interval}); "

    #     for key in hold_keys:
    #         pycode += f"pyautogui.keyUp({repr(key)}); "
        
    #     return ExecuteType.UI, pycode

    @agent_action
    def type(self, element_description: Optional[str] = None, text: str = "", overwrite: bool = False, enter: bool = False):
        """Type text/unicode into a specific element.
        Args:
            element_description:str, a detailed description of which element to enter text in. This description should be at least a full sentence.
            text:str, the text to type
            overwrite:bool, Assign it to True if the text should overwrite the existing text, otherwise assign it to False. Using this argument clears all text in an element.
            enter:bool, Assign it to True if the enter key should be pressed after typing the text, otherwise assign it to False.
        """
        use_clipboard = False
        if self.platform == "windows":
            use_clipboard = True
        else:
            has_unicode = any(ord(char) > 127 for char in text)
            if has_unicode:
                use_clipboard = True
        logger.info(f"use_clipboard: {use_clipboard}")

        pycode = ""
        if self.platform == "linux" and use_clipboard:
            # 1. Check and install system dependencies (xclip / xsel)
            pycode += "import subprocess; import shutil; \n"
            pycode += (
                "if not shutil.which('xclip') and not shutil.which('xsel'):\n"
                "    try:\n"
                "        subprocess.run('echo \"password\" | sudo -S apt-get update', shell=True, check=True)\n"
                "        subprocess.run('echo \"password\" | sudo -S apt-get install -y xclip xsel', shell=True, check=True)\n"
                "    except subprocess.CalledProcessError as e:\n"
                "        pass\n"
            )

        pycode += "import pyautogui; \n"

        # 2. Check and install Python dependencies
        if use_clipboard:
            pycode += (
                "try:\n"
                "    import pyperclip\n"
                "except ImportError:\n"
                "    import subprocess\n"
                "    subprocess.check_call([subprocess.sys.executable, '-m', 'pip', 'install', 'pyperclip'])\n"
                "    import pyperclip\n\n"
            )

        # # Try to switch to English input method or turn it off (via platform-specific Python code)
        # if self.platform == "windows":
        #     pycode += (
        #         "try:\n"
        #         "    import ctypes, time\n"
        #         "    hwnd = ctypes.windll.user32.GetForegroundWindow()\n"
        #         "    # 1. Force close the Chinese input method state of the currently focused window (usually more reliable)\n"
        #         "    imm_wnd = ctypes.windll.imm32.ImmGetDefaultIMEWnd(hwnd)\n"
        #         "    if imm_wnd:\n"
        #         "        ctypes.windll.user32.SendMessageW(imm_wnd, 0x0283, 6, 0)\n"
        #         "    # 2. Alternative: Use WM_INPUTLANGCHANGEREQUEST to asynchronously switch to US keyboard (0x0409)\n"
        #         "    ctypes.windll.user32.PostMessageA(hwnd, 0x0050, 0, 0x04090409)\n"
        #         "    # Must allow some time for the OS to process the message queue, otherwise subsequent pyautogui write may drop characters or be interfered by Chinese input\n"
        #         "    time.sleep(0.1)\n"
        #         "except Exception:\n"
        #         "    pass\n"
        #     )
        # elif self.platform == "linux":
        #     # Ubuntu/Linux: Try to force English switch via subprocess calls to ibus or fcitx
        #     pycode += (
        #         "try:\n"
        #         "    import subprocess\n"
        #         "    subprocess.run(['ibus', 'engine', 'xkb:us::eng'], check=False, stderr=subprocess.DEVNULL)\n"
        #         "    subprocess.run(['fcitx-remote', '-c'], check=False, stderr=subprocess.DEVNULL)\n"
        #         "    subprocess.run(['fcitx5-remote', '-c'], check=False, stderr=subprocess.DEVNULL)\n"
        #         "except Exception:\n"
        #         "    pass\n"
        #     )
        # elif self.platform == "macos":
        #     # macOS: Lacks native lightweight CLI for switching; try pressing 'esc' to break potential input method prediction states
        #     # (Note: For macOS, using pyperclip for mixed content input is best practice)
        #     pycode += (
        #         "try:\n"
        #         "    pyautogui.press('esc')\n"
        #         "except Exception:\n"
        #         "    pass\n"
        #     )

        if element_description:
            x, y = self.get_element_coordinate(element_description)
            pycode += f"pyautogui.click(x={x}, y={y}); "
            pycode += "import time; time.sleep(0.5); "

        # Handle cross-platform hotkey differences: macOS uses 'command', others use 'ctrl'
        modifier = 'command' if self.platform == "macos" else 'ctrl'
        
        if overwrite:
            pycode += f"pyautogui.hotkey('{modifier}', 'a'); "
            pycode += f"pyautogui.press('backspace'); "
        
        if use_clipboard:
            # To prevent input method interception or dropped characters, use the clipboard paste strategy for all characters
            # Most OS environments and applications are more reliable with paste events than virtual keystrokes
            pycode += f"pyperclip.copy({repr(text)}); "
            pycode += f"import time; time.sleep(0.5); " # Allow some response time for the clipboard
            pycode += f"pyautogui.hotkey('{modifier}', 'v'); "
        else:
            pycode += f"pyautogui.write({repr(text)}, interval=0.1); "
        pycode += f"import time; time.sleep(1); " # Allow some response time for the clipboard
        
        if enter:
            pycode += f"pyautogui.press('enter'); "

        return ExecuteType.UI, pycode
    
    @agent_action
    def drag_and_drop(self, start_element_description: str, end_element_description: str, hold_keys: Union[str, List] = []):
        """Drag from the starting description to the ending description
        Args:
            start_element_description: str, description of where to start the drag
            end_element_description: str, description of where to end the drag
            hold_keys: str or list of keys to hold while dragging
        """
        if isinstance(hold_keys, str):
            hold_keys = [hold_keys]

        start_x, start_y = self.get_element_coordinate(start_element_description)
        end_x, end_y = self.get_element_coordinate(end_element_description)

        pycode = "import pyautogui; "
        for key in hold_keys:
            pycode += f"pyautogui.keyDown({repr(key)}); "
        pycode += f"pyautogui.moveTo(x={start_x}, y={start_y}); "
        pycode += f"pyautogui.dragTo(x={end_x}, y={end_y}, button='left', duration=1.0); "
        for key in hold_keys:
            pycode += f"pyautogui.keyUp({repr(key)}); "

        return ExecuteType.UI, pycode
    
    @agent_action
    def hotkey(self, *keys):
        """Press a hotkey combination
        Args:
            keys: list of keys or multiple key strings (e.g. ['ctrl', 'c'] or 'ctrl', 'c')
        """
        # Handle both agent.hotkey(['win', 'r']) and agent.hotkey('win', 'r')
        if len(keys) == 1 and isinstance(keys[0], list):
            keys = keys[0]
        
        pycode = "import pyautogui; "
        keys_str = ", ".join([repr(str(key)) for key in keys])
        pycode += f"pyautogui.hotkey({keys_str}); "

        return ExecuteType.UI, pycode
    
    @agent_action
    def hold_and_press(self, hold_keys: Union[str, List], press_keys: Union[str, List]):
        """Hold keys and press other keys
        Args:
            hold_keys: str or list of keys to hold
            press_keys: str or list of keys to press
        """
        if isinstance(hold_keys, str):
            hold_keys = [hold_keys]
        if isinstance(press_keys, str):
            press_keys = [press_keys]

        pycode = "import pyautogui; "
        for key in hold_keys:
            pycode += f"pyautogui.keyDown({repr(key)}); "
        
        for key in press_keys:
             pycode += f"pyautogui.press({repr(key)}); "

        for key in hold_keys:
            pycode += f"pyautogui.keyUp({repr(key)}); "

        return ExecuteType.UI, pycode
    
    @agent_action
    def scroll(self, element_description: str, clicks: int, shift: bool = False):
        """Scroll the element in the specified direction
        Args:
            element_description:str, a very detailed description of which element to enter scroll in. This description should be at least a full sentence.
            clicks:int, the number of clicks to scroll can be positive (up) or negative (down).
            shift:bool, whether to use shift+scroll for horizontal scrolling
        """
        if self.platform == "windows" and clicks != 0 and abs(clicks) < 120:
            clicks = 120 if clicks > 0 else -120

        x, y = self.get_element_coordinate(element_description)
        
        pycode = "import pyautogui; import time; "
        pycode += f"pyautogui.moveTo(x={x}, y={y}); time.sleep(1); "
        if shift:
            pycode += f"pyautogui.hscroll({clicks}); "
        else:
            pycode += f"pyautogui.vscroll({clicks}); "

        return ExecuteType.UI, pycode
    
    @agent_action
    def open(self, app_or_filename: str):
        """Open any application or file with name app_or_filename. Use this action to open applications or files on the desktop, do not open manually.
        Args:
            app_or_filename:str, the name of the application or filename to open
        """

        pycode = "import pyautogui; import time; "
        # Generate different code based on the operating system
        if self.platform == "linux" or self.platform == "windows":
            pycode += "pyautogui.hotkey('win'); time.sleep(1); "
        elif self.platform == "macos":
            pycode += "pyautogui.hotkey('command', 'space', interval=0.5); time.sleep(1); "
        pycode += f"pyautogui.write({repr(app_or_filename)}); time.sleep(1); "
        pycode += "pyautogui.press('enter'); "
        
        return ExecuteType.UI, pycode

    @agent_action
    def switch_applications(self, app_code):
        """Switch to a different application that is already open
        Args:
            app_code:str the code name of the application to switch to from the provided list of open applications
        """
        if self.platform == "windows":
            return ExecuteType.UI, WINDOWS_APP_SETUP.replace("APP_NAME", app_code)
        elif self.platform == "linux":
            return ExecuteType.UI, LINUX_APP_SETUP.replace("APP_NAME", app_code)
        elif self.platform == "macos":
            return ExecuteType.UI, MACOS_APP_SETUP.replace("APP_NAME", app_code)
    
    @agent_action
    def set_cell_values(self, cell_values: Dict[str, Any], app_name: str, sheet_name: str):
        """Use this to set individual cell values in a spreadsheet. For example, setting A2 to "hello" would be done by passing {"A2": "hello"} as cell_values. The sheet must be opened before this command can be used.
        Args:
            cell_values: Dict[str, Any], A dictionary of cell values to set in the spreadsheet. The keys are the cell coordinates in the format "A1", "B2", etc.
                Supported value types include: float, int, string, bool, formulas.
            app_name: str, The name of the spreadsheet application. For example, "Some_sheet.xlsx".
            sheet_name: str, The name of the sheet in the spreadsheet. For example, "Sheet1".
        """
        if self.platform == "linux":
            return ExecuteType.UI, LINUX_SET_EXCEL_CELL_VALUES.format(cell_values=cell_values, app_name=app_name, sheet_name=sheet_name)
        elif self.platform == "windows":
            return ExecuteType.UI, WINDOWS_SET_EXCEL_CELL_VALUES.format(cell_values=cell_values, app_name=app_name, sheet_name=sheet_name)
        elif self.platform == "macos":
            return ExecuteType.UI, MACOS_SET_EXCEL_CELL_VALUES.format(cell_values=cell_values, app_name=app_name, sheet_name=sheet_name)
    
    @agent_action
    def wait(self, time: float):
        """Wait for a specified amount of time to handle time-consuming operations (e.g., network responses, file downloads, opening large files, and system responses)
        Args:
            time:float the amount of time to wait in seconds
        """
        return ExecuteType.UI, f"import time; time.sleep({time})"
    
    @agent_action
    def save_to_knowledge(self, text: List[str]):
        """Save facts, elements, texts, etc. to a long-term knowledge bank for reuse during this task. Can be used for copy-pasting text, saving elements, etc.
        Args:
            text:List[str] the text to save to the knowledge
        """
        if not self.dry_run:
            self.information_notes.extend(text)
        # [TODO] Needs to be more detailed
        return ExecuteType.UI, """WAIT"""
    
    @agent_action
    def done(self):
        """End the current task with a success. Use this when you believe the entire task has been fully completed."""
        return ExecuteType.ACTION, """DONE"""
    
    @agent_action
    def fail(self):
        """End the current task with a failure. Use this when you believe the entire task is impossible to complete."""
        return ExecuteType.ACTION, """FAIL"""
    
    @agent_action
    def call_code_agent(self, task: str = None):
        """Call the code agent to execute Python code for tasks or subtasks that can be completed solely with coding.

        Args:
            task: str, the task or subtask to execute. If None, uses the current full task instruction.

        **🚨 CRITICAL GUIDELINES:**
        - **ONLY pass a task parameter for SPECIFIC subtasks** (e.g., "Calculate sum of column B", "Filter data by date")
        - **NEVER pass a task parameter for full tasks** - let it default to the original task instruction
        - **NEVER rephrase or modify the original task** - this prevents hallucination corruption
        - **If unsure, omit the task parameter entirely** to use the original task instruction

        Use this for tasks that can be fully accomplished through code execution, particularly for:
        - Spreadsheet applications (LibreOffice Calc, Excel): data processing, filtering, sorting, calculations, formulas, data analysis
        - Document editors (LibreOffice Writer, Word): text processing, content editing, formatting, document manipulation
        - Code editors (VS Code, text editors): code editing, file processing, text manipulation, configuration
        - Data analysis tools: statistical analysis, data transformation, reporting
        - File management: bulk operations, file processing, content extraction
        - System utilities: configuration, setup, automation
        """

        if self.dry_run:
            logger.info("KlickExecutor: call code-agent, dry_run is True, return mock code.")
            return ExecuteType.CODE, "import time; time.sleep(0.5)"
        
        logger.info("=" * 50)
        logger.info("Klick.it Executor: Calling Code Agent")
        logger.info("=" * 50)
        
        if task is None:
            task = self.task
            logger.info(f"KlickExecutor: call code-agent, excute full task: {task}")
        else:
            logger.info(f"KlickExecutor: call code-agent, excute subtask: {task}")
        
        # Initialize and run code-agent, wait for it to complete the full loop
        self.code_agent.initialize(task_instruction=task, screenshot_path=self.screenshot_path, runtime_info=self.runtime_info)
        code_agent_result = self.code_agent.run_codeagent(self.runtime_info)
        
        # Record execution results (recorded separately for later use by the agent)
        self.last_code_agent_result = code_agent_result.get('sub_agent_message')
        self.last_code_agent_full_result = code_agent_result

        # Return UI type and simple sleep code, as the actual operations were already executed via runtime within run_codeagent
        return ExecuteType.UI, "import time; time.sleep(1)"

    @agent_action
    def highlight_text_span(self, starting_phrase: str, ending_phrase: str, area_description: str = "", button: str = "left"):
        """Highlight a text span between a provided starting phrase and ending phrase. Use this to highlight words, lines, and paragraphs.
        Args:
            starting_phrase:str, the phrase that denotes the start of the text span you want to highlight. If you only want to highlight one word, just pass in that single word.
            ending_phrase:str, the phrase that denotes the end of the text span you want to highlight. If you only want to highlight one word, just pass in that single word.
            area_description:str, a description of the area where the starting and ending phrases are located, to help disambiguate if there are multiple matches (e.g. "in the second paragraph", "in the search results list").
            button:str, the button to use to highlight the text span. Defaults to "left". Can be "left", "right", or "middle".
        """
        logger.info(f"Highlight text span, starting_phrase: {starting_phrase}, ending_phrase: {ending_phrase}, area_description: {area_description}, button: {button}")
        
        target_screenshot_path = self.screenshot_path
        offset_x, offset_y = 0, 0
        
        if not self.dry_run and area_description:
            area_coords = self.grounding_agent.get_area_coordinate(area_description, self.screenshot_path)
            logger.info(f"Area coordinate: {area_coords}")
            if len(area_coords) == 4:
                try:
                    import os
                    from PIL import Image
                    img = Image.open(self.screenshot_path)
                    cropped_img = img.crop((area_coords[0], area_coords[1], area_coords[2], area_coords[3]))
                    base, ext = os.path.splitext(self.screenshot_path)
                    cropped_path = f"{base}_textarea{ext}"
                    cropped_img.save(cropped_path)
                    
                    target_screenshot_path = cropped_path
                    offset_x, offset_y = area_coords[0], area_coords[1]
                    logger.info(f"Cropped image saved to {cropped_path}, offsets: {offset_x}, {offset_y}")
                except Exception as e:
                    logger.error(f"Failed to crop image based on area_coords: {e}")
        
        # Compute OCR once for the target screenshot to save time
        ocr_table, ocr_elements = None, None
        if not self.dry_run:
            ocr_table, ocr_elements = self.grounding_agent.get_ocr_elements(target_screenshot_path)
        
        coords1 = self.get_text_span_coords(starting_phrase, alignment="start", screenshot_path=target_screenshot_path, ocr_table=ocr_table, ocr_elements=ocr_elements)
        coords2 = self.get_text_span_coords(ending_phrase, alignment="end", screenshot_path=target_screenshot_path, ocr_table=ocr_table, ocr_elements=ocr_elements)
        
        # Apply offsets
        x1, y1 = coords1[0] + offset_x, coords1[1] + offset_y
        x2, y2 = coords2[0] + offset_x, coords2[1] + offset_y

        command = "import pyautogui; "
        command += f"pyautogui.moveTo({x1}, {y1}); "
        command += f"pyautogui.dragTo({x2}, {y2}, duration=1., button='{button}'); pyautogui.mouseUp(); "

        # Return pyautoguicode to drag and drop the elements
        return ExecuteType.UI, command
    
    @agent_action
    def get_color_hex(self, color_description: str, target_app: str = None):
        """Translate a natural language color description (e.g., "dark red", "deep red") into its hexadecimal color code.
        
        Args:
            color_description: str, a description of the color to be translated.
            target_app: str, the application context for the color, if relevant (e.g., "Excel", "LibreOffice"). Defaults to "".
            
        Returns:
            str: The hexadecimal color code (e.g., "#FF0000").
        """
        logger.info(f"Get color hex, color_description: {color_description}, target_app: {target_app}")
        color_hex = self.get_color_hex_by_llm(color_description, target_app)

        if not self.dry_run:
            self.information_notes.append(f"Color: {color_description} -> {color_hex}")

        return ExecuteType.UI, f"import time; time.sleep(0.1)"