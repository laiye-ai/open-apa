#### Step 1
[2026-03-19 10:29:55,584 INFO lib_run_single/103-EnvProcess-3] [*] Action Type: ExecuteType.UI
[2026-03-19 10:29:55,585 INFO lib_run_single/104-EnvProcess-3] [*] Action Text: agent.hotkey("ctrl", "a")

[2026-03-19 10:29:55,585 INFO lib_run_single/105-EnvProcess-3] [*] Action Content: import pyautogui; pyautogui.hotkey('ctrl', 'a'); 

#### Step 2
[2026-03-19 10:30:28,668 INFO lib_run_single/103-EnvProcess-3] [*] Action Type: ExecuteType.UI
[2026-03-19 10:30:28,668 INFO lib_run_single/104-EnvProcess-3] [*] Action Text: agent.click("The 'Insert' option in the top menu bar", 1, "left")

[2026-03-19 10:30:28,668 INFO lib_run_single/105-EnvProcess-3] [*] Action Content: import pyautogui; pyautogui.click(x=228, y=72, clicks=1, button='left'); 

#### Step 3
[2026-03-19 10:31:16,991 INFO lib_run_single/103-EnvProcess-3] [*] Action Type: ExecuteType.UI
[2026-03-19 10:31:16,991 INFO lib_run_single/104-EnvProcess-3] [*] Action Text: agent.click("The 'Pivot Table...' option in the Insert drop-down menu", 1, "left")

[2026-03-19 10:31:16,991 INFO lib_run_single/105-EnvProcess-3] [*] Action Content: import pyautogui; pyautogui.click(x=369, y=154, clicks=1, button='left'); 

#### Step 4
[2026-03-19 10:31:37,798 INFO lib_run_single/103-EnvProcess-3] [*] Action Type: ExecuteType.UI
[2026-03-19 10:31:37,798 INFO lib_run_single/104-EnvProcess-3] [*] Action Text: agent.hotkey("enter")

[2026-03-19 10:31:37,798 INFO lib_run_single/105-EnvProcess-3] [*] Action Content: import pyautogui; pyautogui.hotkey('enter'); 

#### Step 5
[2026-03-19 10:32:45,167 INFO lib_run_single/103-EnvProcess-3] [*] Action Type: ExecuteType.UI
[2026-03-19 10:32:45,168 INFO lib_run_single/104-EnvProcess-3] [*] Action Text: agent.drag_and_drop("The 'Product' item in the Available Fields list", "The white box under 'Row Fields:'")

[2026-03-19 10:32:45,168 INFO lib_run_single/105-EnvProcess-3] [*] Action Content: import pyautogui; pyautogui.moveTo(x=1165, y=568); pyautogui.dragTo(x=770, y=627, button='left', duration=1.0); 

