import os
import sys
import re
import shutil
import json
import pandas as pd

def parse_score(result_file):
    if not os.path.exists(result_file):
        return None
    try:
        with open(result_file, 'r', encoding='utf-8') as f:
            content = f.read()
            # Remove all spaces and newlines
            content = content.replace(' ', '').replace('\n', '')
            if content:
                return float(content)
            else:
                return 0.0
    except Exception as e:
        print(f"Error parsing {result_file}: {e}")
        return None

def get_max_step(task_dir):
    max_step = -1
    for item in os.listdir(task_dir):
        if item.startswith('step_') and item.endswith('.png'):
            # Extract the first integer after 'step_'
            match = re.search(r'step_(\d+)', item)
            if match:
                step = int(match.group(1))
                if step > max_step:
                    max_step = step
    return max_step if max_step != -1 else 0

def get_instruction(task_dir):
    inst_file = os.path.join(task_dir, 'instruction.txt')
    if os.path.exists(inst_file):
        try:
            with open(inst_file, 'r', encoding='utf-8') as f:
                return f.read().strip()
        except:
            return ""
    return ""

def parse_usage(task_dir):
    usage_file = os.path.join(task_dir, 'usage.json')
    # Returns { model_name: { '输入Tokens': int, '推理Tokens': int, '输出Tokens': int } }
    model_usage = {}
    if os.path.exists(usage_file):
        try:
            with open(usage_file, 'r', encoding='utf-8') as f:
                content = json.load(f)
                for model_name, usage in content.items():
                    if model_name not in model_usage:
                        model_usage[model_name] = {'输入Tokens': 0, '推理Tokens': 0, '输出Tokens': 0}
                    
                    model_usage[model_name]['输入Tokens'] += usage.get('input_tokens', 0)
                    model_usage[model_name]['输入Tokens'] += usage.get('cached_input_tokens', 0)
                    model_usage[model_name]['输入Tokens'] += usage.get('cache_creation_input_tokens', 0)
                    model_usage[model_name]['推理Tokens'] += usage.get('reasoning_tokens', 0)
                    model_usage[model_name]['输出Tokens'] += usage.get('output_tokens', 0)
        except Exception as e:
            print(f"Error parsing {usage_file}: {e}")
    return model_usage

def process_usage_sheet(wb, current_data, folder_name):
    # Try to find or create the 'usage' sheet
    if 'usage' in wb.sheetnames:
        ws = wb['usage']
    else:
        ws = wb.create_sheet('usage')
        
    # Identify all models present in current_data
    all_models = set()
    for item in current_data:
        if 'usage' in item:
            all_models.update(item['usage'].keys())
    all_models = sorted(list(all_models))
    
    # Identify task-id column and category column in the usage sheet if it exists
    # If it's a new sheet, we set headers
    if ws.max_row <= 1:
        ws.cell(row=1, column=1).value = 'task-id'
        ws.cell(row=1, column=2).value = '类别'
        ws.column_dimensions['A'].width = 30
        ws.column_dimensions['B'].width = 15
        
    # Determine where to start adding new columns
    start_col = ws.max_column + 1
    # If the sheet was already partially populated with task-ids, we need to align.
    # For now, let's assume we are adding a group of columns for the current 'folder_name'
    
    from openpyxl.styles import Alignment
    from openpyxl.utils import get_column_letter
    
    ws.cell(row=1, column=start_col).value = folder_name
    usage_headers = []
    for m in all_models:
        usage_headers.extend([f'{m} 输入Tokens', f'{m} 推理Tokens', f'{m} 输出Tokens'])
    
    for i, h in enumerate(usage_headers):
        ws.cell(row=2, column=start_col + i).value = h
    
    if usage_headers:
        ws.merge_cells(f"{get_column_letter(start_col)}1:{get_column_letter(start_col + len(usage_headers) - 1)}1")
        ws.cell(row=1, column=start_col).alignment = Alignment(horizontal='center', vertical='center')

    # Create a map for quick access
    task_row_map = {}
    for row in range(3, ws.max_row + 1):
        tid = str(ws.cell(row=row, column=1).value).strip()
        if tid:
            task_row_map[tid] = row
            
    # Populate data
    current_row = ws.max_row + 1
    if not task_row_map:
        current_row = 3
        
    for item in current_data:
        tid = item['task-id']
        row_idx = task_row_map.get(tid)
        if row_idx is None:
            row_idx = current_row
            ws.cell(row=row_idx, column=1).value = tid
            ws.cell(row=row_idx, column=2).value = item['类别']
            current_row += 1
            
        if 'usage' in item:
            for m_idx, m in enumerate(all_models):
                m_usage = item['usage'].get(m, {'输入Tokens': 0, '推理Tokens': 0, '输出Tokens': 0})
                ws.cell(row=row_idx, column=start_col + m_idx*3).value = m_usage['输入Tokens']
                ws.cell(row=row_idx, column=start_col + 1 + m_idx*3).value = m_usage['推理Tokens']
                ws.cell(row=row_idx, column=start_col + 2 + m_idx*3).value = m_usage['输出Tokens']

    # Adjust widths
    for i in range(len(usage_headers)):
        ws.column_dimensions[get_column_letter(start_col + i)].width = 15

def process_summary_sheet(wb, current_data, folder_name):
    # Try to find or create the summary sheet
    sheet_names = wb.sheetnames
    if len(sheet_names) < 2:
        # If no second sheet, we might create one, but for now let's skip if it's not present
        # Or better, just create it if the user expects it.
        # However, the user said "放第二个数据表中", so it should exist in the benchmark.
        print("Warning: Only one sheet found in workbook. Skipping summary sheet update.")
        return
        
    ws = wb.worksheets[1] # Sheet 2
    
    # Identify all models (not needed for Sheet 2 anymore, but keeping for compatibility)
    all_models = set()
    for item in current_data:
        if 'usage' in item:
            all_models.update(item['usage'].keys())
    all_models = sorted(list(all_models))
    
    # Categorize current data
    stats = {}
    for item in current_data:
        cat = item['类别']
        if cat not in stats:
            stats[cat] = {
                'total': 0, 'effective': 0, 'error': 0, 'score_sum': 0,
                'model_usage': {m: {'输入Tokens': 0, '推理Tokens': 0, '输出Tokens': 0} for m in all_models}
            }
        
        stats[cat]['total'] += 1
        
        is_error = (item['是否报错'] == '是')
        if not is_error:
            stats[cat]['effective'] += 1
            stats[cat]['score_sum'] += item['得分']
        else:
            stats[cat]['error'] += 1
            
    # Calculate global totals
    total_tasks = sum(s['total'] for s in stats.values())
    total_effective = sum(s['effective'] for s in stats.values())
    total_error = sum(s['error'] for s in stats.values())
    total_score_sum = sum(s['score_sum'] for s in stats.values())
    
    # Determine summary columns
    start_col = ws.max_column + 1
    
    # Set headers
    from openpyxl.styles import Alignment
    from openpyxl.utils import get_column_letter
    
    sub_headers = ['总数', '有效数', '报错数', '总评分', '成功率', '有效成功率']
        
    for i, h in enumerate(sub_headers):
        ws.cell(row=2, column=start_col + i).value = h
    
    ws.merge_cells(f"{get_column_letter(start_col)}1:{get_column_letter(start_col + len(sub_headers) - 1)}1")
    ws.cell(row=1, column=start_col).alignment = Alignment(horizontal='center', vertical='center')
        
    # Process rows
    for row in range(3, ws.max_row + 1):
        cat_cell_val = str(ws.cell(row=row, column=1).value).strip()
        
        row_stats = None
        if cat_cell_val in stats:
            row_stats = stats[cat_cell_val]
            # Global total row
            row_stats = {
                'total': total_tasks,
                'effective': total_effective,
                'error': total_error,
                'score_sum': total_score_sum
            }
            
        if row_stats:
            ws.cell(row=row, column=start_col).value = row_stats['total']
            ws.cell(row=row, column=start_col + 1).value = row_stats['effective']
            ws.cell(row=row, column=start_col + 2).value = row_stats['error']
            ws.cell(row=row, column=start_col + 3).value = round(row_stats['score_sum'], 2)
            
            # success rate
            sr = row_stats['score_sum'] / row_stats['total'] if row_stats['total'] > 0 else 0
            ws.cell(row=row, column=start_col + 4).value = sr # Use float, formatting is separate
            ws.cell(row=row, column=start_col + 4).number_format = '0.00%'
            
            # effective success rate
            esr = row_stats['score_sum'] / row_stats['effective'] if row_stats['effective'] > 0 else 0
            ws.cell(row=row, column=start_col + 5).value = esr
            ws.cell(row=row, column=start_col + 5).number_format = '0.00%'
            
    # Adjust widths
    for i in range(len(sub_headers)):
        ws.column_dimensions[get_column_letter(start_col + i)].width = 12

def process_existing_excel(excel_path, current_data, working_dir):
    folder_name = os.path.basename(working_dir)
    print(f"Processing existing Excel: {excel_path} with folder name: {folder_name}")
    
    try:
        from openpyxl import load_workbook
        from openpyxl.styles import PatternFill, Alignment
        from openpyxl.utils import get_column_letter
        
        # Load the existing workbook while preserving formatting
        wb = load_workbook(excel_path)
        
        # Sheet 1 Update
        ws1 = wb.worksheets[0]
        
        # Identify task-id column
        task_id_col = -1
        for row in range(1, 3):
            for col in range(1, ws1.max_column + 1):
                val = str(ws1.cell(row=row, column=col).value).lower().strip()
                if val == 'task-id':
                    task_id_col = col
                    break
            if task_id_col != -1:
                break
        
        if task_id_col == -1:
            task_id_col = 1
            print(f"Warning: Could not find 'task-id' header in Sheet 1, assuming column {task_id_col}")
            
        current_map = {item['task-id']: item for item in current_data}
        start_new_col_idx = ws1.max_column + 1
        
        ws1.merge_cells(f"{get_column_letter(start_new_col_idx)}1:{get_column_letter(start_new_col_idx + 3)}1")
        ws1.cell(row=1, column=start_new_col_idx).alignment = Alignment(horizontal='center', vertical='center')
        
        ws1.cell(row=2, column=start_new_col_idx).value = '运行步数'
        ws1.cell(row=2, column=start_new_col_idx + 1).value = '是否报错'
        ws1.cell(row=2, column=start_new_col_idx + 2).value = '得分'
        ws1.cell(row=2, column=start_new_col_idx + 3).value = '原因分析'
        
        for row_idx in range(3, ws1.max_row + 1):
            task_id = str(ws1.cell(row=row_idx, column=task_id_col).value).strip()
            if task_id in current_map:
                item = current_map[task_id]
                ws1.cell(row=row_idx, column=start_new_col_idx).value = item['运行步数']
                ws1.cell(row=row_idx, column=start_new_col_idx + 1).value = item['是否报错']
                ws1.cell(row=row_idx, column=start_new_col_idx + 2).value = item['得分']
                ws1.cell(row=row_idx, column=start_new_col_idx + 3).value = ""
                
                red_fill = PatternFill(start_color='FF9999', end_color='FF9999', fill_type='solid')
                yellow_fill = PatternFill(start_color='FFFF99', end_color='FFFF99', fill_type='solid')
                
                fill = None
                if item['是否报错'] == '是':
                    fill = red_fill
                elif item['是否报错'] == '否' and (item['得分'] == 0 or item['得分'] == 0.0):
                    fill = yellow_fill
                
                if fill:
                    for c_idx in range(start_new_col_idx, start_new_col_idx + 4):
                        ws1.cell(row=row_idx, column=c_idx).fill = fill
        
        for i in range(start_new_col_idx, start_new_col_idx + 4):
            ws1.column_dimensions[get_column_letter(i)].width = 15
            
        # Usage Sheet Update
        process_usage_sheet(wb, current_data, folder_name)
            
        # Sheet 2 Update (Summary)
        process_summary_sheet(wb, current_data, folder_name)
            
        # Save output
        output_excel = os.path.join(working_dir, f'osworld_statistics_merged_{folder_name}.xlsx')
        wb.save(output_excel)
        print(f"Successfully saved merged statistics to {output_excel}")
        
    except Exception as e:
        print(f"Error processing existing Excel: {e}")
        import traceback
        traceback.print_exc()
        
    except Exception as e:
        print(f"Error processing existing Excel: {e}")
        import traceback
        traceback.print_exc()

def main():
    if len(sys.argv) < 2:
        print("Usage: python stat_osworld.py <input_directory> [existing_excel]")
        sys.exit(1)
        
    input_dir = sys.argv[1]
    existing_excel = sys.argv[2] if len(sys.argv) > 2 else None
    
    if not os.path.isdir(input_dir):
        print(f"Error: {input_dir} is not a valid directory.")
        sys.exit(1)
        
    # Go down 3 levels
    working_dir = input_dir
    for level in range(3):
        try:
            subdirs = [d for d in os.listdir(working_dir) if os.path.isdir(os.path.join(working_dir, d))]
            if len(subdirs) == 1:
                working_dir = os.path.join(working_dir, subdirs[0])
            elif len(subdirs) == 0:
                print(f"Error: Could not find exactly one subdirectory at level {level+1} in {working_dir} (found 0).")
                sys.exit(1)
            else:
                print(f"Warning: Found multiple subdirectories at level {level+1} in {working_dir}. Using the first one: {subdirs[0]}")
                working_dir = os.path.join(working_dir, subdirs[0])
        except Exception as e:
            print(f"Error accessing directory at level {level+1}: {e}")
            sys.exit(1)
            
    print(f"Resolved working directory: {working_dir}")
    
    data = []
    
    # Iterate through categories
    try:
        categories = [d for d in os.listdir(working_dir) if os.path.isdir(os.path.join(working_dir, d))]
    except Exception as e:
        print(f"Error reading working directory {working_dir}: {e}")
        sys.exit(1)
        
    for category in categories:
        category_dir = os.path.join(working_dir, category)
        
        # Iterate through tasks
        try:
            tasks = [d for d in os.listdir(category_dir) if os.path.isdir(os.path.join(category_dir, d))]
        except:
            continue
            
        for task_id in tasks:
            task_dir = os.path.join(category_dir, task_id)
            
            # Copy config file
            try:
                config_src = os.path.join('.', 'evaluation_examples', 'examples', category, f"{task_id}.json")
                if os.path.exists(config_src):
                    shutil.copy2(config_src, task_dir)
            except Exception as e:
                print(f"Error copying config for {task_id}: {e}")

            instruction = get_instruction(task_dir)
            max_step = get_max_step(task_dir)
            
            result_file = os.path.join(task_dir, 'result.txt')
            has_error = not os.path.exists(result_file)
            
            score = parse_score(result_file)
            if has_error or score is None:
                score = 0.0
            
            usage_data = parse_usage(task_dir)
            
            item_data = {
                'task-id': task_id,
                '类别': category,
                '指令': instruction,
                '运行步数': max_step,
                '是否报错': '是' if has_error else '否',
                '得分': score,
                'usage': usage_data
            }
            # Flatten usage for DataFrame
            for m, u in usage_data.items():
                item_data[f'{m}_输入Tokens'] = u['输入Tokens']
                item_data[f'{m}_推理Tokens'] = u['推理Tokens']
                item_data[f'{m}_输出Tokens'] = u['输出Tokens']
            
            data.append(item_data)
            
    if not data:
        print("No task data found.")
        sys.exit(0)
        
    if existing_excel and os.path.exists(existing_excel):
        process_existing_excel(existing_excel, data, working_dir)
        return

    df = pd.DataFrame(data)
    
    # Identify models
    all_models = set()
    for item in data:
        if 'usage' in item:
            all_models.update(item['usage'].keys())
    all_models = sorted(list(all_models))
    
    # Summary calculation
    total_tasks = len(df)
    error_tasks = len(df[df['是否报错'] == '是'])

    valid_scores = df[df['得分'].notnull()]
    avg_score = valid_scores['得分'].mean() if not valid_scores.empty else 0.0
    
    no_error_scores = df[(df['是否报错'] == '否') & (df['得分'].notnull())]
    avg_score_no_error = no_error_scores['得分'].mean() if not no_error_scores.empty else 0.0
    
    # Prepare summary rows
    print("\n--- 评测汇总结果 ---")
    print(f"总任务数: {total_tasks}")
    print(f"报错任务数: {error_tasks}")
    print(f"有效任务数: {total_tasks - error_tasks}")
    print(f"所有任务平均分: {avg_score:.2f}")
    print(f"排除报错任务后平均分: {avg_score_no_error:.2f}")
    for m in all_models:
        print(f"[{m}] 输入Tokens: {df[f'{m}_输入Tokens'].sum() if f'{m}_输入Tokens' in df else 0}")
        print(f"[{m}] 推理Tokens: {df[f'{m}_推理Tokens'].sum() if f'{m}_推理Tokens' in df else 0}")
        print(f"[{m}] 输出Tokens: {df[f'{m}_输出Tokens'].sum() if f'{m}_输出Tokens' in df else 0}")
    print("--------------------\n")

    summary_row_all = {
            'task-id': '平均分汇总',
            '类别': f'总任务数: {total_tasks}',
            '指令': f'报错数: {error_tasks}',
            '运行步数': '',
            '是否报错': '',
            '得分': avg_score
    }
    for m in all_models:
        summary_row_all[f'{m}_输入Tokens'] = df[f'{m}_输入Tokens'].sum() if f'{m}_输入Tokens' in df else 0
        summary_row_all[f'{m}_推理Tokens'] = df[f'{m}_推理Tokens'].sum() if f'{m}_推理Tokens' in df else 0
        summary_row_all[f'{m}_输出Tokens'] = df[f'{m}_输出Tokens'].sum() if f'{m}_输出Tokens' in df else 0
    
    summary_row_no_error = {
            'task-id': '排除有报错的任务的平均分汇总',
            '类别': f'有效任务数: {total_tasks - error_tasks}',
            '指令': '报错数: 0',
            '运行步数': '',
            '是否报错': '',
            '得分': avg_score_no_error
    }
    for m in all_models:
        summary_row_no_error[f'{m}_输入Tokens'] = no_error_scores[f'{m}_输入Tokens'].sum() if not no_error_scores.empty and f'{m}_输入Tokens' in no_error_scores else 0
        summary_row_no_error[f'{m}_推理Tokens'] = no_error_scores[f'{m}_推理Tokens'].sum() if not no_error_scores.empty and f'{m}_推理Tokens' in no_error_scores else 0
        summary_row_no_error[f'{m}_输出Tokens'] = no_error_scores[f'{m}_输出Tokens'].sum() if not no_error_scores.empty and f'{m}_输出Tokens' in no_error_scores else 0
        
    summary_rows = pd.DataFrame([summary_row_all, summary_row_no_error])
    
    df_final = pd.concat([df, summary_rows], ignore_index=True)
    
    def highlight_rows(row):
        styles = [''] * len(row)
        if row['是否报错'] == '是':
            styles = ['background-color: #FF9999'] * len(row) # light red
        elif row['是否报错'] == '否' and row['得分'] == 0:
            styles = ['background-color: #FFFF99'] * len(row) # light yellow
        return styles

    # Save to Excel
    output_excel = os.path.join(working_dir, 'osworld_statistics.xlsx')
    try:
        styled_df = df_final.style.apply(highlight_rows, axis=1)
        
        with pd.ExcelWriter(output_excel, engine='openpyxl') as writer:
            # Sheet 1: Results (without flattened usage columns)
            cols_to_keep = ['task-id', '类别', '指令', '运行步数', '是否报错', '得分']
            df_results = df_final[cols_to_keep]
            styled_df = df_results.style.apply(highlight_rows, axis=1)
            styled_df.to_excel(writer, index=False, sheet_name='Sheet1')
            
            # Sheet Usage: Detailed token counts
            usage_rows = []
            for item in data:
                row = {'task-id': item['task-id'], '类别': item['类别']}
                if 'usage' in item:
                    for m, u in item['usage'].items():
                        row[f'{m}_输入Tokens'] = u['输入Tokens']
                        row[f'{m}_推理Tokens'] = u['推理Tokens']
                        row[f'{m}_输出Tokens'] = u['输出Tokens']
                usage_rows.append(row)
            df_usage = pd.DataFrame(usage_rows)
            df_usage.to_excel(writer, index=False, sheet_name='usage')
            
            worksheet = writer.sheets['Sheet1']
            
            columns = list(df_final.columns)
            
            # Adjust column width for task-id
            if 'task-id' in columns:
                idx = columns.index('task-id')
                col_letter = chr(65 + idx)
                max_len = max(df_final['task-id'].astype(str).map(len).max(), len('task-id'))
                worksheet.column_dimensions[col_letter].width = max_len + 2
                
            # Adjust column width for 类别 (Category)
            if '类别' in columns:
                idx = columns.index('类别')
                col_letter = chr(65 + idx)
                # Count byte length for Chinese character support
                max_len = max(df_final['类别'].astype(str).map(lambda x: len(x.encode('gbk', errors='ignore'))).max(), len('类别'.encode('gbk')))
                worksheet.column_dimensions[col_letter].width = max_len + 2

        print(f"Successfully saved statistics to {output_excel}")
    except Exception as e:
        print(f"Error saving to Excel file: {e}")

if __name__ == "__main__":
    main()
