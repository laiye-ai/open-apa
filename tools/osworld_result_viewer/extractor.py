import os
import json
import logging
import re
from pathlib import Path

logger = logging.getLogger(__name__)

def mask_api_key(key):
    if not key or len(key) < 8:
        return "***"
    return key[:4] + "*" * (len(key) - 8) + key[-4:]

def extract_action_steps(action_log_path):
    steps_dict = {}
    if not os.path.exists(action_log_path):
        return steps_dict
    
    with open(action_log_path, 'r', encoding='utf-8') as f:
        content = f.read()
        blocks = content.split("--------------------------------------------------")
        for block in blocks:
            block = block.strip()
            if not block:
                continue
            lines = block.split('\n')
            step_line = lines[0]
            if step_line.startswith("Step "):
                try:
                    step_num_str = step_line.split(" ")[1]
                    step_num = int(step_num_str)
                    
                    # Extract timestamp if available
                    timestamp = ""
                    if "-" in step_line:
                        timestamp = step_line.split("-")[1].strip()
                        
                    action_code_lines = []
                    in_action_code = False
                    for line in lines[1:]:
                        if line.startswith("Action Code:"):
                            in_action_code = True
                            action_code_lines.append(line[len("Action Code:"):].strip())
                        elif in_action_code:
                            action_code_lines.append(line)
                    
                    steps_dict[step_num] = {
                        "timestamp": timestamp,
                        "code": "\n".join(action_code_lines).strip()
                    }
                except Exception as e:
                    logger.warning(f"Failed to parse step line: {step_line}, Error: {e}")
    return steps_dict

def process_task_dir(task_dir_path):
    task_dir = Path(task_dir_path)
    task_id = task_dir.name
    
    # 1. Read score
    score = 0.0
    result_path = task_dir / "result.txt"
    if result_path.exists():
        try:
            with open(result_path, 'r', encoding='utf-8') as f:
                score = float(f.read().strip())
        except Exception:
            pass
            
    # 2. Read step count from traj.jsonl
    steps_count = 0
    traj_path = task_dir / "traj.jsonl"
    if traj_path.exists():
        try:
            with open(traj_path, 'r', encoding='utf-8') as f:
                steps_count = sum(1 for _ in f if _.strip()) - 1
                if steps_count < 0: steps_count = 0
        except Exception:
            pass

    # 3. Read action_steps.log for py_auto_gui code and timestamps
    action_steps = extract_action_steps(task_dir / "action_steps.log")
    
    # Read durations from runtime.log
    llm_durations = []
    runtime_log_path = task_dir / "runtime.log"
    if runtime_log_path.exists():
        try:
            with open(runtime_log_path, 'r', encoding='utf-8') as f:
                for line in f:
                    match = re.search(r'LLM call took ([\d\.]+) seconds', line)
                    if match:
                        llm_durations.append(round(float(match.group(1)), 2))
        except Exception:
            pass

    # 4. Read llm_call_log.jsonl
    llm_logs = {}
    llm_log_path = task_dir / "llm_call_log.jsonl"
    if llm_log_path.exists():
        call_index = 0
        with open(llm_log_path, 'r', encoding='utf-8') as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    call = json.loads(line)
                    if call_index < len(llm_durations):
                        call["duration"] = llm_durations[call_index]
                    call_index += 1

                    step_num = call.get("step_num", -1)
                    session_name = call.get("session_name", "unknown")
                    
                    if step_num not in llm_logs:
                        llm_logs[step_num] = {}
                        
                    if session_name not in llm_logs[step_num]:
                        llm_logs[step_num][session_name] = []
                    
                    llm_logs[step_num][session_name].append(call)
                except Exception as e:
                    logger.warning(f"Failed to parse llm_call_log line in {task_id}: {e}")

    # Extract Task Description & Execution Plan
    task_description = ""
    execution_plan = ""
    for step_num in sorted(llm_logs.keys()):
        for session in ["GenerateAction", "Reflection"]:
            if session in llm_logs[step_num] and llm_logs[step_num][session]:
                call = llm_logs[step_num][session][0]
                prompt_msgs = call.get("prompt", [])
                for msg in prompt_msgs:
                    if isinstance(msg, dict) and msg.get("role") == "system":
                        for content_item in msg.get("content", []):
                            if isinstance(content_item, dict) and content_item.get("type") == "text":
                                text = content_item.get("text", "")
                                
                                if not task_description:
                                    match = re.search(r'executing the task: `(.*?)`', text)
                                    if match:
                                        task_description = match.group(1).strip()
                                    else:
                                        match_fb = re.search(r'Task Description: (.*?)\n', text)
                                        if match_fb:
                                            task_description = match_fb.group(1).strip()
                                            
                                if not execution_plan:
                                    match = re.search(r'# Execution Plan(.*?)### END OF Execution Plan', text, re.DOTALL)
                                    if match:
                                        execution_plan = match.group(1).strip()
                                    else:
                                        match_fb = re.search(r'Execution Plan:(.*?)(?:\n\n|\Z)', text, re.DOTALL)
                                        if match_fb:
                                            execution_plan = match_fb.group(1).strip()
                        if task_description and execution_plan: break
            if task_description and execution_plan: break
        if task_description and execution_plan: break

    # Process and organize step details
    details = []
    max_step = max(llm_logs.keys()) if llm_logs else (steps_count if steps_count > 0 else 0)
    
    for step_num in range(max_step + 1):
        step_action_info = action_steps.get(step_num, {})
        step_data = {
            "step_num": step_num,
            "timestamp": step_action_info.get("timestamp", ""),
            "screenshot": f"step_{step_num}.png",
            "reflection": None,
            "agent_thought": None,
            "action_code": None,
            "pyautogui_code": step_action_info.get("code", ""),
            "grounding_results": [],
            "code_agent_calls": []
        }
        
        found_screenshot = None
        exact_screenshot = task_dir / f"step_{step_num}.png"
        if exact_screenshot.exists():
            found_screenshot = exact_screenshot.name
            
        crop_marks = []
        for img in task_dir.glob("*.png"):
            name = img.name
            match = re.match(r'^step_(\d+)', name)
            if match and int(match.group(1)) == step_num:
                if "mark" in name:
                    crop_marks.append({"type": "mark", "file": name})
                elif "crop" in name:
                    crop_marks.append({"type": "crop", "file": name})
                elif not found_screenshot and name != f"step_{step_num}.png":
                    found_screenshot = name

        if found_screenshot:
            step_data["screenshot"] = found_screenshot
        step_data["media_files"] = crop_marks

        if step_num in llm_logs:
            # Parse Reflection
            if "Reflection" in llm_logs[step_num] and llm_logs[step_num]["Reflection"]:
                ref_call = llm_logs[step_num]["Reflection"][-1]
                step_data["reflection"] = ref_call.get("response", "")
                step_data["reflection_usage"] = {
                    "usage": ref_call.get("usage", {}),
                    "duration": ref_call.get("duration", None)
                }
            
            # Parse GenerateAction
            if "GenerateAction" in llm_logs[step_num] and llm_logs[step_num]["GenerateAction"]:
                gen_action = llm_logs[step_num]["GenerateAction"][-1]
                response = gen_action.get("response", "")
                
                # Extract code block for raw action, but keep full response in agent_thought
                code_match = re.search(r'```python\n(.*?)\n```', response, re.DOTALL)
                if code_match:
                    step_data["action_code"] = code_match.group(1).strip()
                
                step_data["agent_thought"] = response.strip()
                step_data["agent_thought_usage"] = {
                    "usage": gen_action.get("usage", {}),
                    "duration": gen_action.get("duration", None)
                }

            # Parse grounding
            if "grounding" in llm_logs[step_num] and llm_logs[step_num]["grounding"]:
                for idx, g_call in enumerate(llm_logs[step_num]["grounding"]):
                    prompt_msgs = g_call.get("prompt", [])
                    query = ""
                    for msg in prompt_msgs:
                        if isinstance(msg, dict) and msg.get("role") == "user":
                            for content_item in msg.get("content", []):
                                if isinstance(content_item, dict) and content_item.get("type") == "text":
                                    query += content_item.get("text", "")
                    
                    response = g_call.get("response", "")
                    usage = g_call.get("usage", {})
                    duration = g_call.get("duration", None)
                    
                    # Normalization analysis
                    parsed_info = ""
                    if "<point>" in response:
                        # 1st query point
                        match = re.search(r'<point>(\d+)\s+(\d+)</point>', response)
                        if match:
                            x, y = match.groups()
                            parsed_info = f"Raw: ({x}, {y}) on 1000x1000 grid. Normalized: (X * width / 1000), (Y * height / 1000)"
                    elif "Left:" in query and "Top:" in query:
                        # 2nd query crop
                        match = re.search(r'Left: (\d+), Top: (\d+)', query)
                        if match:
                            left, top = int(match.group(1)), int(match.group(2))
                            
                            resp_match = re.search(r'\((\d+),\s*(\d+)\)', response)
                            if resp_match:
                                rx, ry = int(resp_match.group(1)), int(resp_match.group(2))
                                final_x = left + rx
                                final_y = top + ry
                                parsed_info = f"Crop coordinates: ({rx}, {ry}). Absolute pixel calculation: ({left} + {rx}, {top} + {ry}) -> Final ({final_x}, {final_y})"
                            elif "None" in response:
                                parsed_info = "Discarded: Target not found near the center of the crop region (Model returned None)."
                            else:
                                parsed_info = "Discarded: Invalid or unexpected response."

                    step_data["grounding_results"].append({
                        "query": query.strip(),
                        "response": response,
                        "parsed_info": parsed_info,
                        "usage": usage,
                        "duration": duration
                    })

        details.append(step_data)

    return {
        "task_id": task_id,
        "task_description": task_description,
        "score": score,
        "steps": steps_count,
        "execution_plan": execution_plan,
        "details": details
    }

def extract_data(result_dir):
    result_path = Path(result_dir)
    extracted_dir = result_path / ".extracted_data"
    extracted_dir.mkdir(exist_ok=True)
    
    # Read args.json
    args_data = {}
    args_file = list(result_path.rglob("args.json"))
    if args_file:
        with open(args_file[0], 'r', encoding='utf-8') as f:
            args_data = json.load(f)
            for key in ['model_api_key', 'ground_api_key']:
                if key in args_data:
                    args_data[key] = mask_api_key(args_data[key])
                    
    model_name = args_data.get("model", "")
    if model_name:
        run_root = result_path / "pyautogui" / "screenshot" / model_name
    else:
        run_roots = list(result_path.glob("pyautogui/screenshot/*"))
        run_root = run_roots[0] if run_roots else result_path
        
    categories_data = {}
    overall_score = 0.0
    overall_steps = 0
    overall_tasks = 0

    if run_root.exists():
        for category_dir in run_root.iterdir():
            if not category_dir.is_dir() or category_dir.name.startswith("."):
                continue
                
            category_name = category_dir.name
            cat_score = 0.0
            cat_steps = 0
            cat_tasks = 0
            cat_task_list = []
            
            for task_dir in category_dir.iterdir():
                if not task_dir.is_dir():
                    continue
                    
                logger.info(f"Processing task: {category_name}/{task_dir.name}")
                task_data = process_task_dir(task_dir)
                
                detail_file = extracted_dir / f"{category_name}_{task_data['task_id']}.json"
                with open(detail_file, 'w', encoding='utf-8') as f:
                    json.dump(task_data, f, ensure_ascii=False, indent=2)
                    
                cat_score += task_data["score"]
                cat_steps += task_data["steps"]
                cat_tasks += 1
                
                cat_task_list.append({
                    "task_id": task_data["task_id"],
                    "score": task_data["score"],
                    "steps": task_data["steps"]
                })
                
            if cat_tasks > 0:
                categories_data[category_name] = {
                    "total_score": cat_score,
                    "total_steps": cat_steps,
                    "total_tasks": cat_tasks,
                    "avg_score": round(cat_score / cat_tasks, 4),
                    "avg_steps": round(cat_steps / cat_tasks, 2),
                    "tasks": cat_task_list
                }
                
                overall_score += cat_score
                overall_steps += cat_steps
                overall_tasks += cat_tasks

    summary_data = {
        "args": args_data,
        "overall": {
            "total_score": overall_score,
            "total_steps": overall_steps,
            "total_tasks": overall_tasks,
            "avg_score": round(overall_score / overall_tasks, 4) if overall_tasks > 0 else 0,
            "avg_steps": round(overall_steps / overall_tasks, 2) if overall_tasks > 0 else 0
        },
        "categories": categories_data,
        "run_root_path": str(run_root)
    }
    
    summary_file = extracted_dir / "summary.json"
    with open(summary_file, 'w', encoding='utf-8') as f:
        json.dump(summary_data, f, ensure_ascii=False, indent=2)
        
    return summary_data
