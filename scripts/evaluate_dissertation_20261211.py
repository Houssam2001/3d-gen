"""Small declared synthetic experiment and sensitivity analysis for the report.

No live acquisition, neural inference, site accuracy or full pipeline timing claim.
"""
import sys,json,hashlib,datetime,argparse
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
from shapely.geometry import box
from shapely.affinity import rotate
from shapely import contains_xy
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from roof_geometry import fit_roof_model,roof_model_surface,rectangle_frame,roof_model_breaklines
from lidar_refinement import roof_mesh
from tree_assets import normalized_asset
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--evidence-dir',type=Path,default=ROOT/'docs/evaluation/2026-12-11',help='Archived trees.json, artifact_validation.json and location_results.json')
parser.add_argument('--output-dir',type=Path,help='New result directory; defaults to a dated directory under outputs/evaluation_runs')
args=parser.parse_args()
EVIDENCE=args.evidence_dir.resolve()
OUT=args.output_dir or ROOT/'outputs/evaluation_runs'/datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
OUT.mkdir(parents=True,exist_ok=False)

def truth_height(kind,x,y,angle):
    # Independent formula; do not use the fitting module to make reference z.
    theta=np.deg2rad(angle);a=x*np.cos(theta)+y*np.sin(theta);b=-x*np.sin(theta)+y*np.cos(theta)
    if kind=='flat':return 100+.02*a
    shape=np.maximum(0,1-np.abs(b)/7)
    if kind=='double_gable':shape=np.maximum(0,1-np.abs(np.abs(b)-3.5)/3.5)
    if kind=='hipped':shape=np.minimum(shape,np.clip((12-np.abs(a))/5,0,1))
    return 100+3.4*shape

rows=[]
for kind,angle in [('gabled',0),('hipped',27),('double_gable',13),('flat',19)]:
    polygon=rotate(box(-12,-7,12,7),angle,origin=(0,0))
    for seed in [101,102,103,104,105]:
        rng=np.random.default_rng(seed);y,x=np.mgrid[-16:16.01:.7,-16:16.01:.7]
        z=truth_height(kind,x,y,angle);trusted=contains_xy(polygon.buffer(-.8),x,y)
        z=z.copy();z[trusted]+=rng.normal(0,.05,int(trusted.sum()))
        X=np.column_stack([x[trusted],y[trusted],np.ones(int(trusted.sum()))]);v=z[trusted]
        plane=least_squares(lambda c:X@c-v,[0,0,np.median(v)],loss='soft_l1',f_scale=.35).x
        model=fit_roof_model(polygon,x,y,z,trusted)
        xy=rng.uniform([-16,-16],[16,16],(10000,2));xy=xy[contains_xy(polygon,xy[:,0],xy[:,1])][:2000];assert len(xy)==2000
        xx,yy=xy.T;truth=truth_height(kind,xx,yy,angle)
        baseline=plane[0]*xx+plane[1]*yy+plane[2]
        predict=roof_model_surface(model,xx,yy) if model else baseline
        def metrics(pred):
            err=pred-truth;return {'mae_m':float(np.mean(abs(err))),'rmse_m':float(np.sqrt(np.mean(err**2))),'p95_abs_m':float(np.percentile(abs(err),95))}
        surface=(lambda xx,yy:roof_model_surface(model,xx,yy)) if model else (lambda xx,yy:plane[0]*xx+plane[1]*yy+plane[2])
        rv,rf,_,_=roof_mesh(polygon,surface,lambda xx,yy:np.zeros_like(xx)+90,spacing=2.7,breaklines=roof_model_breaklines(model) if model else [])
        triangles=rv[rf][:,:,:2];e1=triangles[:,1]-triangles[:,0];e2=triangles[:,2]-triangles[:,0];area=np.abs(e1[:,0]*e2[:,1]-e1[:,1]*e2[:,0]).sum()/2
        rows.append({'kind':kind,'seed':seed,'test_points':len(xy),'fit_points':int(trusted.sum()),'model_accepted':model is not None,'selected':model['kind'] if model else 'plane_fallback','bays':model.get('bay_count') if model else None,'baseline':metrics(baseline),'proposed':metrics(predict),'projected_area_relative_error':float(abs(area-polygon.area)/polygon.area)})
summary=[]
for kind in ['gabled','hipped','double_gable','flat']:
    group=[r for r in rows if r['kind']==kind]
    summary.append({'kind':kind,'runs':len(group),'accepted':sum(r['model_accepted'] for r in group),**{f'{method}_{metric}':float(np.mean([r[method][metric] for r in group])) for method in ['baseline','proposed'] for metric in ['mae_m','rmse_m','p95_abs_m']},'max_projected_area_relative_error':max(r['projected_area_relative_error'] for r in group)})

records=json.loads((EVIDENCE/'trees.json').read_text())['trees']
_,extent=normalized_asset('polyhaven_tree_small_02.glb');radius=float(np.hypot(extent[0],extent[1])/2)
raw=np.array([r['height_m'] for r in records]);support=np.array([min(r['crown_radii_m'])/radius for r in records]);uncapped=np.maximum(.5,np.minimum(raw,support));sensitivity=[]
for cap in [12,18,24,None]:
    display=np.maximum(.5,np.minimum(uncapped,np.inf if cap is None else cap))
    sensitivity.append({'cap_m':cap,'proposals':len(records),'source_above_cap':None if cap is None else int((raw>cap).sum()),'additional_cap_affected':int((display<uncapped-.000001).sum()),'median_display_m':float(np.median(display)),'p95_display_m':float(np.percentile(display,95)),'max_display_m':float(display.max())})

old=json.loads((EVIDENCE/'artifact_validation.json').read_text());live=json.loads((EVIDENCE/'location_results.json').read_text())
results={'executed_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'protocol':{'cases':4,'replicates_per_case':5,'noise_sigma_m':.05,'training_grid_m':.7,'test_points_per_run':2000,'seeds':[101,102,103,104,105],'baseline':'robust tilted plane fitted to identical noisy interior samples','proposed':'current fit_roof_model with identical robust-plane fallback on rejection','reference':'independent analytic formula evaluated at new continuous XY points','scope':'Idealised component verification. Shapes share the model family. No real-world benchmark or historic-prototype rerun.'},'synthetic_summary':summary,'synthetic_runs':rows,'tree_cap_sensitivity':sensitivity,'historic_roof_changes':old['roof_changes'],'locations':[{'id':r['id'],'objects':r['objects'],'trees':r['source_status']['trees']['count'],'extent_m':[r['width'],r['height']],'glb_mb':r['glb_bytes']/1e6,'functional_status':r['status']} for r in live],'hashes':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [Path(__file__),ROOT/'src/roof_geometry.py',ROOT/'src/tree_assets.py',ROOT/'src/tree_canopies.py']}}
(OUT/'evaluation_results.json').write_text(json.dumps(results,indent=2))
print(json.dumps({'synthetic':summary,'tree_sensitivity':sensitivity},indent=2))
