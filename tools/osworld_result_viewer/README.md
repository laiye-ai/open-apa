# OSWorld Result Viewer

OSWorld Result Viewer is a specialized web-based diagnostic dashboard designed to parse, analyze, and display evaluation results from the OSWorld benchmark framework. It provides an intuitive UI for researchers and developers to drill down into agent execution trajectories, investigate model reasoning, and track detailed token and time consumption across individual LLM calls.

## Key Features

- **Dashboard Overview**: Displays high-level evaluation metrics including total scores, task counts, average scores, and average execution steps per category.
- **Task Search**: Quickly find specific evaluations using the built-in Task ID search functionality.
- **Granular Execution Timeline**: A step-by-step interactive timeline showing the full progression of the agent.
- **Detailed LLM Diagnostics**: Instead of aggregating metrics at the step level, the viewer breaks down and displays exact Time (seconds) and Token (input/output) usage specifically for:
  - **Reflection** calls
  - **Agent Thought** (GenerateAction) calls
  - **Grounding** queries and coordinate resolutions
- **Interactive Media Integration**: Supports high-fidelity image zooming (modal pop-ups) for full-screen screenshots, grounding target marks, and sub-region crops.
- **Execution Plan Tracking**: Automatically parses the initial system prompts to extract and display the high-level Task Description and Execution Plan.
- **ScrollSpy Navigation**: Features a dynamic, sticky left sidebar that tracks your scrolling position, allowing you to quickly jump to the `Top`, `Execution Plan`, or any specific `Step N`.

## Requirements

- Python 3.7+
- FastAPI
- Uvicorn
- Jinja2

Install dependencies if not already available:
```bash
pip install fastapi uvicorn jinja2
```

## Usage

Start the web server by running the `app.py` script and passing the path to your OSWorld results directory.

```bash
cd tools/osworld_result_viewer
python app.py --result-dir /path/to/your/osworld/results [--port 8089]
```

### Arguments:
- `--result-dir` (Required): The absolute or relative path to the root folder containing your OSWorld evaluation results.
- `--port` (Optional): The port on which the web server will run. Defaults to `8089`.

Once started, open your browser and navigate to `http://localhost:8089`.

## How Data Extraction Works

The viewer uses a robust `extractor.py` backend to parse logs (`traj.jsonl`, `action_steps.log`, `llm_call_log.jsonl`, `runtime.log`) dynamically:
1. **Caching mechanism**: The first time you load a task, the script parses the raw logs and generates a `.extracted_data/` folder inside that specific task's directory. This serves as a cache to speed up subsequent loads.
2. **Clearing the Cache**: If you ever modify the extraction logic or manually update log files, you **must delete the `.extracted_data` folders** to force the viewer to re-parse the logs.

## Directory Structure

```text
osworld_result_viewer/
├── app.py                  # FastAPI backend server
├── extractor.py            # Log parsing and data extraction logic
├── templates/              
│   ├── index.html          # Dashboard Overview Template
│   └── task.html           # Task Details Timeline Template
├── static/
│   ├── css/
│   │   ├── style.css       # Core styling and animations
│   │   └── task.css        # Specific layout for the task timeline
│   └── js/
│       ├── main.js         # Frontend logic for the dashboard and search
│       └── task.js         # DOM manipulation, ScrollSpy, and UI generation for tasks
└── README.md               # You are here
```
