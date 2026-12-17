"""Local dashboard with isolated, reproducible generation jobs."""
import asyncio
import json
import subprocess
import sys
from datetime import datetime,timezone
from pathlib import Path
from typing import Optional,Literal
from uuid import uuid4
from fastapi import FastAPI,HTTPException,Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,Field,model_validator
from utils import geocode_nominatim

ROOT_DIR=Path(__file__).resolve().parent.parent
STATIC_DIR=ROOT_DIR/'src/static'
OUTPUTS_DIR=ROOT_DIR/'outputs'
LOG_FILE=OUTPUTS_DIR/'pipeline.log'
app=FastAPI(title='Satellite AI Fusion 3D')
current_process=None
pipeline_task=None
process_lock=asyncio.Lock()
state={'status':'idle','params':None,'error_message':None,'run_id':None,'output_dir':None,'cancel_requested':False}

class RunRequest(BaseModel):
    lat:Optional[float]=Field(None,ge=-85.051128,le=85.051128,allow_inf_nan=False)
    lon:Optional[float]=Field(None,ge=-180,le=180,allow_inf_nan=False)
    area_width_m:Optional[float]=Field(None,ge=1,le=10000,allow_inf_nan=False)
    area_height_m:Optional[float]=Field(None,ge=1,le=10000,allow_inf_nan=False)
    location:Optional[str]=Field(None,max_length=2048)
    image:Optional[str]=None
    offline:bool=False
    max_point_panoramas:int=Field(0,ge=0,le=64)
    zoom:int=Field(18,ge=0,le=22)
    tile_grid:int=Field(3,ge=1,le=9)
    download_tiles:bool=True
    use_osm:bool=True
    scene_detail:Literal['enhanced','basic']='enhanced'
    trees:Literal['auto','off']='auto'
    max_tree_height_m:float=Field(18,ge=1,le=60,allow_inf_nan=False)
    building_source:Literal['auto','osm','hybrid','heuristic']='auto'

    @model_validator(mode='after')
    def validate_inputs(self):
        if self.tile_grid%2!=1:raise ValueError('tile_grid must be odd')
        if (self.lat is None)!=(self.lon is None):raise ValueError('lat and lon must be supplied together')
        if self.offline and (not self.image or self.lat is None or self.area_width_m is None or self.area_height_m is None):
            raise ValueError('Offline runs require an image, coordinates and both area dimensions')
        if not self.image and not self.download_tiles:raise ValueError('A location run requires satellite downloads or an input image')
        if self.image:
            path=Path(self.image)
            if not (path if path.is_absolute() else ROOT_DIR/path).is_file():raise ValueError('Input image does not exist')
        return self

def run_directory():
    return Path(state['output_dir']) if state.get('output_dir') else OUTPUTS_DIR

async def run_pipeline_task(cmd,run_dir):
    global current_process,pipeline_task
    log_path=run_dir/'execution.log'
    try:
        with log_path.open('w') as log:
            log.write('Pipeline execution started\n');log.flush()
            if state['cancel_requested']:
                state.update(status='failed',error_message='Execution cancelled by user.')
                return
            current_process=await asyncio.create_subprocess_exec(*cmd,stdout=log,stderr=subprocess.STDOUT,cwd=str(ROOT_DIR))
            if state['cancel_requested']:current_process.terminate()
            await current_process.wait()
        if state['cancel_requested']:
            state.update(status='failed',error_message='Execution cancelled by user.')
        elif current_process.returncode==0 and (run_dir/'run_summary.json').is_file() and (run_dir/'scene.glb').is_file():
            state.update(status='success',error_message=None)
        else:
            tail=log_path.read_text(errors='replace').splitlines()[-5:]
            state.update(status='failed',error_message='Generation failed. '+ ' '.join(tail)[-700:])
    except Exception as error:
        state.update(status='failed',error_message=str(error))
    finally:
        current_process=None
        pipeline_task=None
        (run_dir/'job.json').write_text(json.dumps({k:v for k,v in state.items() if k!='cancel_requested'},indent=2))

@app.get('/api/geocode')
async def api_geocode(query:str=Query(min_length=1,max_length=2048)):
    try:result=await asyncio.to_thread(geocode_nominatim,query)
    except ValueError as error:raise HTTPException(422,str(error))
    if not result:raise HTTPException(404,'Location not found. Try a more specific place name, coordinates, or a full Google Maps URL.')
    return result

@app.post('/api/run')
async def api_run(req:RunRequest):
    global pipeline_task,LOG_FILE
    async with process_lock:
        if current_process is not None or pipeline_task is not None or state['status']=='running':
            raise HTTPException(400,'Pipeline is already running.')
        if req.lat is None and not (req.location and req.location.strip()):
            raise HTTPException(400,'Provide a place name, full Google Maps URL, or both coordinates.')
        run_id=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')+'_'+uuid4().hex[:8]
        run_dir=OUTPUTS_DIR/'runs'/run_id;run_dir.mkdir(parents=True)
        cmd=[sys.executable,'-u',str(ROOT_DIR/'src/main.py'),'--output-dir',str(run_dir),
             '--max-point-panoramas',str(req.max_point_panoramas),'--zoom',str(req.zoom),
             '--tile-grid',str(req.tile_grid),'--building-source',req.building_source,
             '--scene-detail',req.scene_detail,'--trees',req.trees,'--max-tree-height-m',str(req.max_tree_height_m)]
        if req.lat is not None:cmd+=['--lat',str(req.lat),'--lon',str(req.lon)]
        else:cmd+=['--location',req.location.strip()]
        if req.image:cmd+=['--image',req.image]
        if req.offline:cmd+=['--offline']
        for key in ['area_width_m','area_height_m']:
            if getattr(req,key) is not None:cmd+=['--'+key.replace('_','-'),str(getattr(req,key))]
        if not req.download_tiles:cmd+=['--no-download-tiles']
        if not req.use_osm:cmd+=['--no-use-osm']
        state.update(status='running',params=req.model_dump(),error_message=None,run_id=run_id,output_dir=str(run_dir),cancel_requested=False)
        LOG_FILE=run_dir/'execution.log'
        pipeline_task=asyncio.create_task(run_pipeline_task(cmd,run_dir))
        return {'status':'started','run_id':run_id,'command':' '.join(cmd)}

@app.post('/api/cancel')
async def api_cancel():
    async with process_lock:
        if state['status']!='running':return {'status':'not_running'}
        state['cancel_requested']=True
        if current_process is not None and current_process.returncode is None:
            try:current_process.terminate()
            except ProcessLookupError:pass
        return {'status':'cancelled'}

@app.get('/api/status')
async def api_status():
    directory=run_directory();log_path=directory/'execution.log';logs=''
    if log_path.is_file():logs='\n'.join(log_path.read_text(errors='replace').splitlines()[-200:])
    names={'glb':'scene.glb','panorama_enhanced':'panorama_enhanced.png','depth_map':'depth_map.png',
           'heat_map':'heat_map.png','scraped_images_analysis':'scraped_images_analysis.json','dimensions':'dimensions.json'}
    outputs={key:state['status']=='success' and (directory/name).is_file() for key,name in names.items()}
    quality=None
    if state['status']=='success' and (directory/'quality_report.json').is_file():
        quality=json.loads((directory/'quality_report.json').read_text())
    return {key:state.get(key) for key in ['status','params','error_message','run_id']} | {
        'outputs':outputs,'logs':logs,'quality':quality,
        'asset_base':f"/api/runs/{state['run_id']}" if state.get('run_id') else '/api/outputs'}

def safe_file(directory,filename):
    path=(directory/filename).resolve()
    if not path.is_relative_to(directory.resolve()):raise HTTPException(403,'Access denied')
    if not path.is_file():raise HTTPException(404,'File not found')
    return FileResponse(path,headers={'Cache-Control':'no-cache'})

@app.get('/api/outputs/{filename}')
async def get_output_file(filename:str):
    if state['status']!='success':raise HTTPException(409,'The current run is not ready')
    return safe_file(run_directory(),filename)

@app.get('/api/runs/{run_id}/{filename}')
async def get_run_output(run_id:str,filename:str):
    if not all(c.isalnum() or c=='_' for c in run_id):raise HTTPException(400,'Invalid run identifier')
    directory=OUTPUTS_DIR/'runs'/run_id
    if not (directory/'run_summary.json').is_file():raise HTTPException(409,'Run is not complete')
    return safe_file(directory,filename)

@app.get('/api/scraped/{filename}')
async def get_scraped_file(filename:str):
    return safe_file(ROOT_DIR/'cache/scraped_images',filename)

@app.get('/')
async def get_dashboard():return FileResponse(STATIC_DIR/'index.html')
app.mount('/static',StaticFiles(directory=str(STATIC_DIR)),name='static')

if __name__=='__main__':
    import uvicorn
    uvicorn.run(app,host='127.0.0.1',port=8000)
