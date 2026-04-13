LINUX_APP_SETUP = f"""import subprocess;
import difflib;
import pyautogui;
import time;
pyautogui.press('escape');
time.sleep(0.5);
output = subprocess.check_output(['wmctrl', '-lx']);
output = output.decode('utf-8').splitlines();
window_titles = [line.split(None, 4)[2] for line in output];
closest_matches = difflib.get_close_matches('APP_NAME', window_titles, n=1, cutoff=0.1);
if closest_matches:
    closest_match = closest_matches[0];
    for line in output:
        if closest_match in line:
            window_id = line.split()[0]
            break;
    subprocess.run(['wmctrl', '-ia', window_id])
    subprocess.run(['wmctrl', '-ir', window_id, '-b', 'add,maximized_vert,maximized_horz'])
"""

WINDOWS_APP_SETUP = """import difflib;
import pyautogui;
import time;
pyautogui.press('escape');
time.sleep(0.5);
try:
    import pygetwindow as gw;
    window_titles = [t for t in gw.getAllTitles() if t.strip()];
    closest_matches = difflib.get_close_matches('APP_NAME', window_titles, n=1, cutoff=0.1);
    if closest_matches:
        win = gw.getWindowsWithTitle(closest_matches[0])[0];
        if win.isMinimized:
            win.restore();
        try:
            win.activate();
        except:
            pass
        win.maximize();
except Exception as e:
    print("Failed to switch app on Windows:", e);
"""

MACOS_APP_SETUP = """import subprocess;
import difflib;
import pyautogui;
import time;
pyautogui.press('escape');
time.sleep(0.5);
try:
    output = subprocess.check_output(['osascript', '-e', 'tell application "System Events" to get name of every application process whose background only is false']);
    window_titles = [t.strip() for t in output.decode('utf-8').split(',')];
    closest_matches = difflib.get_close_matches('APP_NAME', window_titles, n=1, cutoff=0.1);
    if closest_matches:
        app_name = closest_matches[0];
        subprocess.run(['osascript', '-e', 'tell application "{}" to activate'.format(app_name)]);
except Exception as e:
    print("Failed to switch app on macOS:", e);
"""


LINUX_SET_EXCEL_CELL_VALUES = """import uno
import subprocess
import unicodedata, json

def identify_document_type(component):
    if component.supportsService("com.sun.star.sheet.SpreadsheetDocument"):
        return "Calc"

    if component.supportsService("com.sun.star.text.TextDocument"):
        return "Writer"

    if component.supportsService("com.sun.star.sheet.PresentationDocument"):
        return "Impress"

    return None

def _norm_name(s: str | None) -> str | None:
    if s is None:
        return None
    if "\\\\u" in s or "\\\\U" in s or "\\\\x" in s:
        try:
            # json.loads handles all the escape forms safely
            s = json.loads(f"{{s}}")
        except Exception:
            # fallback: best-effort
            try:
                s = s.encode("utf-8").decode("unicode_escape")
            except Exception:
                pass
    # Normalize (NFC works well across platforms)
    return unicodedata.normalize("NFC", s)

def cell_ref_to_indices(cell_ref):
    column_letters = ''.join(filter(str.isalpha, cell_ref))
    row_number = ''.join(filter(str.isdigit, cell_ref))

    col = sum((ord(char.upper()) - ord('A') + 1) * (26**idx) for idx, char in enumerate(reversed(column_letters))) - 1
    row = int(row_number) - 1
    return col, row

def set_cell_values(new_cell_values: dict[str, str], app_name: str = "Untitled 1", sheet_name: str = "Sheet1"):
    app_name  = _norm_name(app_name)
    sheet_name = _norm_name(sheet_name)

    new_cell_values_idx = {{}}
    for k, v in new_cell_values.items():
        try:
            col, row = cell_ref_to_indices(k)
        except:
            col = row = None

        if col is not None and row is not None:
            new_cell_values_idx[(col, row)] = v

    # Clean up previous TCP connections.
    subprocess.run(
        'echo \"password\" | sudo -S ss --kill --tcp state TIME-WAIT sport = :2002',
        shell=True,
        check=True,
        text=True,
        capture_output=True
    )

    # Dynamically allow soffice to listen on port 2002.
    subprocess.run(
        [
            "soffice",
            "--accept=socket,host=localhost,port=2002;urp;StarOffice.Service"
        ]
    )

    local_context = uno.getComponentContext()
    resolver = local_context.ServiceManager.createInstanceWithContext(
        "com.sun.star.bridge.UnoUrlResolver", local_context
    )
    context = resolver.resolve(
        f"uno:socket,host=localhost,port=2002;urp;StarOffice.ComponentContext"
    )
    desktop = context.ServiceManager.createInstanceWithContext(
        "com.sun.star.frame.Desktop", context
    )

    # Collect all LibreOffice-related opened windows.
    documents = []
    for i, component in enumerate(desktop.Components):
        title = component.Title
        doc_type = identify_document_type(component)
        documents.append((i, component, title, doc_type))

    # Find the LibreOffice Calc app and the sheet of interest.
    spreadsheet = [doc for doc in documents if doc[3] == "Calc"]
    selected_spreadsheet = [doc for doc in spreadsheet if doc[2] == app_name]
    if spreadsheet:
        try:
            if selected_spreadsheet:
                spreadsheet = selected_spreadsheet[0][1]
            else:
                spreadsheet = spreadsheet[0][1]

            sheet = spreadsheet.Sheets.getByName(sheet_name)
        except:
            raise ValueError(f"Could not find sheet {{sheet_name}} in {{app_name}}.")

        for (col, row), value in new_cell_values_idx.items():
            cell = sheet.getCellByPosition(col, row)

            # Set the cell value.
            if isinstance(value, (int, float)):
                cell.Value = value
            elif isinstance(value, str):
                if value.startswith("="):
                    cell.Formula = value
                else:
                    cell.String = value
            elif isinstance(value, bool):
                cell.Value = 1 if value else 0
            elif value is None:
                cell.clearContents(0)
            else:
                raise ValueError(f"Unsupported cell value type: {{type(value)}}")

    else:
        raise ValueError(f"Could not find LibreOffice Calc app corresponding to {{app_name}}.")

set_cell_values(new_cell_values={cell_values}, app_name="{app_name}", sheet_name="{sheet_name}")        
"""

WINDOWS_SET_EXCEL_CELL_VALUES = """import json

def set_cell_values(new_cell_values: dict, app_name: str, sheet_name: str):
    import win32com.client
    try:
        xl = win32com.client.GetObject(None, "Excel.Application")
    except Exception as e:
        raise ValueError(f"Could not connect to Excel: {{e}}")

    wb = None
    try:
        wb = xl.Workbooks(app_name)
    except Exception:
        for workbook in xl.Workbooks:
            if app_name.lower() in workbook.Name.lower():
                wb = workbook
                break

    if not wb:
        raise ValueError(f"Could not find workbook matching '{{app_name}}'")

    try:
        sheet = wb.Sheets(sheet_name)
    except Exception:
        raise ValueError(f"Could not find sheet '{{sheet_name}}' in workbook '{{wb.Name}}'")

    for cell_ref, value in new_cell_values.items():
        cell = sheet.Range(cell_ref)
        if isinstance(value, str) and value.startswith("="):
            cell.Formula = value
        elif value is None:
            cell.ClearContents()
        else:
            cell.Value = value

set_cell_values(new_cell_values={cell_values}, app_name="{app_name}", sheet_name="{sheet_name}")
"""

MACOS_SET_EXCEL_CELL_VALUES = """import subprocess
import json

def escape_applescript_string(s):
    return s.replace('\\\\', '\\\\\\\\').replace('"', '\\\\"')

def set_cell_values(new_cell_values: dict, app_name: str, sheet_name: str):
    applescript = [
        'tell application "System Events"',
        '    set excelRunning to exists (processes where name is "Microsoft Excel")',
        'end tell',
        'if not excelRunning then error "Excel is not running"',
        'tell application "Microsoft Excel"'
    ]
    
    applescript.extend([
        '    set targetWorkbook to missing value',
        '    repeat with wb in workbooks',
        f'        if name of wb contains "{{escape_applescript_string(app_name)}}" then',
        '            set targetWorkbook to wb',
        '            exit repeat',
        '        end if',
        '    end repeat',
        '    if targetWorkbook is missing value then error "Could not find workbook matching \\'{{escape_applescript_string(app_name)}}\\'"',
        '    ',
        '    set targetSheet to missing value',
        '    repeat with sh in worksheets of targetWorkbook',
        f'        if name of sh is "{{escape_applescript_string(sheet_name)}}" then',
        '            set targetSheet to sh',
        '            exit repeat',
        '        end if',
        '    end repeat',
        '    if targetSheet is missing value then error "Could not find sheet \\'{{escape_applescript_string(sheet_name)}}\\'"'
    ])
    
    for cell_ref, value in new_cell_values.items():
        if isinstance(value, str):
            if value.startswith("="):
                applescript.append(f'    set formula of range "{{cell_ref}}" of targetSheet to "{{escape_applescript_string(value)}}"')
            else:
                applescript.append(f'    set value of range "{{cell_ref}}" of targetSheet to "{{escape_applescript_string(value)}}"')
        elif isinstance(value, bool):
            applescript.append(f'    set value of range "{{cell_ref}}" of targetSheet to {{"true" if value else "false"}}')
        elif value is None:
            applescript.append(f'    clear contents range "{{cell_ref}}" of targetSheet')
        else:
            applescript.append(f'    set value of range "{{cell_ref}}" of targetSheet to {{value}}')
            
    applescript.append('end tell')
    
    script_str = "\\n".join(applescript)
    result = subprocess.run(['osascript', '-e', script_str], capture_output=True, text=True)
    if result.returncode != 0:
        raise ValueError(f"AppleScript error: {{result.stderr}}")

set_cell_values(new_cell_values={cell_values}, app_name="{app_name}", sheet_name="{sheet_name}")
"""
