import os
import sys
import json
import argparse
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path

from extractor import extract_data

app = FastAPI(title="OSWorld Result Viewer")

# Enable CORS for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global variables for paths
RESULT_DIR = None
EXTRACTED_DIR = None
RUN_ROOT_PATH = None

@app.get("/api/summary")
async def get_summary():
    summary_path = EXTRACTED_DIR / "summary.json"
    if not summary_path.exists():
        raise HTTPException(status_code=404, detail="Summary not found")
    with open(summary_path, 'r', encoding='utf-8') as f:
        return json.load(f)

@app.get("/api/task/{category}/{task_id}")
async def get_task(category: str, task_id: str):
    task_file = EXTRACTED_DIR / f"{category}_{task_id}.json"
    if not task_file.exists():
        raise HTTPException(status_code=404, detail="Task not found")
    with open(task_file, 'r', encoding='utf-8') as f:
        return json.load(f)

@app.get("/media/{category}/{task_id}/{filename}")
async def get_media(category: str, task_id: str, filename: str):
    if not RUN_ROOT_PATH:
        raise HTTPException(status_code=404, detail="Media directory not configured")
    media_path = Path(RUN_ROOT_PATH) / category / task_id / filename
    if not media_path.exists():
        raise HTTPException(status_code=404, detail="Media file not found")
    return FileResponse(media_path)

@app.get("/")
async def serve_index():
    return FileResponse(os.path.join("static", "index.html"))

@app.get("/task")
async def serve_task():
    return FileResponse(os.path.join("static", "task.html"))

def main():
    global RESULT_DIR, EXTRACTED_DIR, RUN_ROOT_PATH
    
    parser = argparse.ArgumentParser(description="OSWorld Result Viewer")
    parser.add_argument("--result-dir", required=True, help="Path to OSWorld evaluation results directory")
    parser.add_argument("--port", type=int, default=8089, help="Port to run the web server on (default: 8089)")
    args = parser.parse_args()

    RESULT_DIR = Path(args.result_dir)
    if not RESULT_DIR.exists() or not RESULT_DIR.is_dir():
        print(f"Error: Result directory {RESULT_DIR} does not exist.")
        sys.exit(1)
        
    EXTRACTED_DIR = RESULT_DIR / ".extracted_data"
    
    # Check if we need to extract data
    if not (EXTRACTED_DIR / "summary.json").exists():
        print(f"Extracting data from {RESULT_DIR}...")
        try:
            extract_data(str(RESULT_DIR))
            print("Data extraction complete.")
        except Exception as e:
            print(f"Error during extraction: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)
    else:
        print(f"Using previously extracted data in {EXTRACTED_DIR}")
        
    # Read summary to get run_root_path
    with open(EXTRACTED_DIR / "summary.json", 'r', encoding='utf-8') as f:
        summary_data = json.load(f)
        RUN_ROOT_PATH = summary_data.get("run_root_path")
        
    # Mount static files correctly
    # Check if static directory exists
    static_dir = Path("static")
    if not static_dir.exists():
        static_dir.mkdir(parents=True, exist_ok=True)
        
    app.mount("/static", StaticFiles(directory="static"), name="static")

    print(f"Starting OSWorld Result Viewer on http://localhost:{args.port}")
    uvicorn.run(app, host="0.0.0.0", port=args.port, log_level="warning")

if __name__ == "__main__":
    main()
