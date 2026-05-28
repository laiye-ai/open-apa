"""Demo runner: hard-coded task list executed against KlickAgent.

The runtime engine logic now lives in `agent_core.runner`; this script is just
a sample driver. For ad-hoc tasks, prefer the CLI: `openapa run "..."` or
`openapa batch tasks.yaml`.
"""
import os
import sys
import textwrap
import time

# Add project root to sys.path so this file can be executed directly.
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from agent_core.observer.runtime import RuntimeInfo
from agent_core.runner import load_model_config, run_klick_agent_task  # re-exported for back-compat


if __name__ == "__main__":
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
            ]
        },
        {
            'task': "请在易快报上帮我提交一份报销单。易快报的地址是：https://wx2.ekuaibao.com/web/thirdparty.html?lang=zh-CN&open_in_browser=true&accessToken=geXdJLICXxqPmWd13IICr0&ekbCorpId=8uoInFL1u4frPM&pageType=home&overdueTokenRedirect=https%3A%2F%2Fwww.ekuaibao.com&noPathCache=true#/bills。报销类别为“财务报销”下的“其他费用报销单”，公司主体选择“来也科技（北京）有限公司”，标题设置为“OpenAPA-2605141427”，描述为“OpenRouter充值”，收款信息保持默认。请使用 C:\\Users\\Moss\\Desktop\\openrouter账单 目录下的6个文件添加费用明细：同名的PDF（海外发票）和JPG（实际支付截图）为一组。每组分别添加一条电子发票明细，要求币种与PDF发票保持一致，但报销金额和日期必须提取自对应的JPG截图信息。",
            'max_steps': 400,
            'output_dir': os.path.join(os.getcwd(), "test_outputs/task-11/"),
        },
        {
            'task': '''Please open the Dalian Commodity Exchange website at http://www.dce.com.cn/ and, from its 数据中心 (Data Center), export the **single-day quote text data (日行情)** for the **2026-05-07** trading day for each of these five futures — 玉米淀粉, 生猪, 焦炭, 聚氯乙烯, 液化石油气 — saving each export as a separate text file to my d:\\dec-datas directory (one file per commodity).

Each saved file should be the **raw text export the exchange returns** —
a UTF-8, tab-separated table that includes the column header row and
**every listed contract month for that commodity** (not just the
front-month). Don't reformat the values into prose; keep the cells as
they appear on the exchange (e.g. thousand-separator commas preserved).''',
            'max_steps': 200,
            'output_dir': os.path.join(os.getcwd(), "test_outputs/task-12/"),
        }
    ]

    test_idx = -1

    test_task = task_list[test_idx]['task']
    test_output_dir = task_list[test_idx]['output_dir']
    test_max_steps = task_list[test_idx].get('max_steps', 10)
    prepare_code = task_list[test_idx].get('prepare_code', None)
    if prepare_code:
        for code in prepare_code:
            print(code)
            exec(code, globals(), {})
            time.sleep(2)

    if os.path.exists(test_output_dir):
        import shutil
        shutil.rmtree(test_output_dir)

    test_runtime = RuntimeInfo(log_dir=test_output_dir)

    history = run_klick_agent_task(
        task_instruction=test_task,
        runtime_info=test_runtime,
        output_dir=test_output_dir,
        max_steps=test_max_steps,
    )

    print("\n[+] Task execution completed. Total steps:", len(history))
