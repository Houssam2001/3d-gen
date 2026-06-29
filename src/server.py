from fastapi import FastAPI, BackgroundTasks, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import Optional
import os
import sys
import asyncio
import subprocess
from pathlib import Path

app = FastAPI(title="Satellite AI Fusion 3D Web Dashboard")

# Paths
ROOT_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT_DIR / "src" / "static"
OUTPUTS_DIR = ROOT_DIR / "outputs"
LOG_FILE = OUTPUTS_DIR / "pipeline.log"

os.makedirs(STATIC_DIR, exist_ok=True)
os.makedirs(OUTPUTS_DIR, exist_ok=True)

# Global process tracking
current_process: Optional[asyncio.subprocess.Process] = None
process_lock = asyncio.Lock()

class RunRequest(BaseModel):
    lat: Optional[float] = None
    lon: Optional[float] = None
    area_width_m: Optional[float] = None
    area_height_m: Optional[float] = None
    location: Optional[str] = None
    zoom: int = 18
    tile_grid: int = 3
    download_tiles: bool = True
    use_osm: bool = True

state = {
    "status": "idle", # "idle", "running", "success", "failed"
    "params": None,
    "error_message": None
}

async def run_pipeline_task(cmd: list):
    global current_process, state
    try:
        # Open log file
        with open(LOG_FILE, "w", encoding="utf-8") as f:
            f.write("Pipeline execution started...\n")
            
        current_process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=open(LOG_FILE, "a", encoding="utf-8"),
            stderr=subprocess.STDOUT,
            cwd=str(ROOT_DIR)
        )
        
        state["status"] = "running"
        
        await current_process.wait()
        
        if current_process.returncode == 0:
            state["status"] = "success"
        else:
            state["status"] = "failed"
            state["error_message"] = f"Pipeline exited with code {current_process.returncode}"
    except Exception as e:
        state["status"] = "failed"
        state["error_message"] = str(e)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"\nInternal server error running pipeline: {e}\n")
    finally:
        current_process = None

@app.post("/api/run")
async def api_run(req: RunRequest):
    global current_process, state
    async with process_lock:
        if current_process is not None:
            raise HTTPException(status_code=400, detail="Pipeline is already running.")
        
        # Clear log file
        if LOG_FILE.exists():
            try:
                LOG_FILE.unlink()
            except Exception:
                pass
                
        # Build command
        cmd = [sys.executable, "src/main.py"]
        
        if req.location and req.location.strip():
            cmd.extend(["--location", req.location.strip()])
        elif req.lat is not None and req.lon is not None:
            cmd.extend(["--lat", str(req.lat), "--lon", str(req.lon)])
        else:
            raise HTTPException(status_code=400, detail="Must provide either location or coordinates (lat, lon).")
            
        if req.area_width_m is not None:
            cmd.extend(["--area-width-m", str(req.area_width_m)])
        if req.area_height_m is not None:
            cmd.extend(["--area-height-m", str(req.area_height_m)])
            
        cmd.extend(["--zoom", str(req.zoom)])
        cmd.extend(["--tile-grid", str(req.tile_grid)])
        
        if not req.download_tiles:
            cmd.append("--no-download-tiles")
        if not req.use_osm:
            cmd.append("--no-use-osm")
            
        state["status"] = "running"
        state["params"] = req.dict()
        state["error_message"] = None
        
        # Start pipeline as background task
        asyncio.create_task(run_pipeline_task(cmd))
        return {"status": "started", "command": " ".join(cmd)}

@app.post("/api/cancel")
async def api_cancel():
    global current_process, state
    async with process_lock:
        if current_process is None:
            return {"status": "not_running"}
        try:
            current_process.terminate()
            state["status"] = "failed"
            state["error_message"] = "Execution cancelled by user."
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write("\nPipeline execution cancelled by user.\n")
            return {"status": "cancelled"}
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Failed to cancel process: {e}")

@app.get("/api/status")
async def api_status():
    global state
    log_content = ""
    if LOG_FILE.exists():
        try:
            with open(LOG_FILE, "r", encoding="utf-8") as f:
                lines = f.readlines()
                # Return last 200 lines to avoid sending excessive data
                log_content = "".join(lines[-200:])
        except Exception as e:
            log_content = f"Error reading log file: {e}"
            
    # Check if files exist to enable visual buttons
    outputs = {
        "glb": os.path.exists(OUTPUTS_DIR / "scene.glb"),
        "panorama_enhanced": os.path.exists(OUTPUTS_DIR / "panorama_enhanced.png"),
        "depth_map": os.path.exists(OUTPUTS_DIR / "depth_map.png"),
        "heat_map": os.path.exists(OUTPUTS_DIR / "heat_map.png"),
        "scraped_images_analysis": os.path.exists(OUTPUTS_DIR / "scraped_images_analysis.json"),
        "dimensions": os.path.exists(OUTPUTS_DIR / "dimensions.json"),
    }
    
    return {
        "status": state["status"],
        "params": state["params"],
        "error_message": state["error_message"],
        "outputs": outputs,
        "logs": log_content
    }

@app.get("/api/outputs/{filename}")
async def get_output_file(filename: str):
    file_path = OUTPUTS_DIR / filename
    # Security check: prevent directory traversal
    try:
        resolved_path = file_path.resolve()
        if not str(resolved_path).startswith(str(OUTPUTS_DIR.resolve())):
            raise HTTPException(status_code=403, detail="Access denied.")
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid path.")
        
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found.")
    return FileResponse(file_path)

@app.get("/api/scraped/{filename}")
async def get_scraped_file(filename: str):
    # Try looking in cache/scraped_images
    scraped_dir = ROOT_DIR / "cache" / "scraped_images"
    file_path = scraped_dir / filename
    try:
        resolved_path = file_path.resolve()
        if not str(resolved_path).startswith(str(scraped_dir.resolve())):
            raise HTTPException(status_code=403, detail="Access denied.")
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid path.")
        
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found.")
    return FileResponse(file_path)

@app.get("/")
async def get_dashboard():
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        return HTMLResponse("<h1>Web UI is currently being generated...</h1><p>Please refresh in a moment.</p>")
    return FileResponse(index_path)

# Serve the static files
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
