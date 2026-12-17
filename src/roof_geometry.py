"""Conservative source registration and explicit planar roof models."""
import numpy as np
from scipy.optimize import least_squares
from shapely import contains_xy
from shapely.affinity import translate
from shapely.geometry import LineString


def estimate_roof_alignment(polygons,x,y,relative,max_shift=8):
    """Require agreement across at least three roofs before shifting sampling.

    This is an inferred relative alignment to mapped footprints, not a surveyed
    correction of the source CRS. Terrain geometry itself is never shifted.
    """
    votes=[]
    for polygon in polygons:
        inside=contains_xy(polygon.buffer(-1),x,y)&np.isfinite(relative)
        if inside.sum()<100:continue
        threshold=max(3.,float(np.median(relative[inside]))*.45)
        near=contains_xy(polygon.buffer(max_shift),x,y)&np.isfinite(relative)
        xx,yy=x[near],y[near];raised=relative[near]>threshold
        def score(dx,dy):
            mask=contains_xy(translate(polygon,dx,dy).buffer(-.5),xx,yy)
            intersection=int((mask&raised).sum())
            return 2*intersection/max(1,int(mask.sum()+raised.sum())),intersection/max(1,int(mask.sum()))
        initial,_=score(0,0);best=(initial,0,0,0.)
        for dy in range(-max_shift,max_shift+1):
            for dx in range(-max_shift,max_shift+1):
                value,coverage=score(dx,dy)
                if value>best[0]:best=(value,dx,dy,coverage)
        if best[0]-initial>.08 and best[0]>.78 and best[3]>.85:
            votes.append({'offset_m':[best[1],best[2]],'initial_overlap':initial,'fitted_overlap':best[0]})
    offset=np.median([v['offset_m'] for v in votes],axis=0) if votes else np.zeros(2)
    spread=np.max(np.median(np.abs(np.asarray([v['offset_m'] for v in votes])-offset),axis=0)) if votes else float('inf')
    accepted=len(votes)>=3 and spread<=1.5 and np.linalg.norm(offset)<=7
    return {'applied':bool(accepted),'sampling_offset_scene_m':offset.tolist() if accepted else [0.,0.],
            'supporting_buildings':len(votes),'votes':votes,'is_inferred':True,
            'definition':'Sample roof returns at mapped XY plus offset; keep terrain and mapped outlines fixed.',
            'limitation':'Relative agreement with mapped footprints is not independent geodetic validation.'}


def rectangle_frame(polygon):
    corners=np.asarray(polygon.minimum_rotated_rectangle.exterior.coords)[:4]
    edges=np.roll(corners,-1,axis=0)-corners;u=edges[np.argmax(np.linalg.norm(edges,axis=1))];u=u/np.linalg.norm(u)
    v=np.array([-u[1],u[0]]);center=corners.mean(axis=0)
    return center,u,v,np.ptp(corners@u)/2,np.ptp(corners@v)/2


def roof_model_surface(model,x,y):
    center=np.asarray(model['center']);u=np.asarray(model['long_axis']);v=np.array([-u[1],u[0]])
    a=(np.asarray(x)-center[0])*u[0]+(np.asarray(y)-center[1])*u[1]
    b=(np.asarray(x)-center[0])*v[0]+(np.asarray(y)-center[1])*v[1]
    edges=model.get('bay_edges_m',np.linspace(-model['half_width_m'],model['half_width_m'],model.get('bay_count',1)+1))
    shape=np.zeros_like(b,dtype=float)
    for low,high in zip(edges[:-1],edges[1:]):shape=np.maximum(shape,np.clip(1-np.abs((b-(low+high)/2)/((high-low)/2)),0,1))
    if model['kind']=='hipped':shape=np.minimum(shape,np.clip((model['half_length_m']-np.abs(a))/model['hip_length_m'],0,1))
    return model['eave_elevation_m']+model['rise_m']*shape


def roof_model_breaklines(model):
    c=np.asarray(model['center']);u=np.asarray(model['long_axis']);v=np.array([-u[1],u[0]])
    a,b=model['half_length_m'],model['half_width_m']
    def xy(s,t):return c+u*s+v*t
    bays=model.get('bay_count',1);edges=model.get('bay_edges_m',np.linspace(-b,b,bays+1));lines=[]
    for edge in edges[1:-1]:lines.append(LineString([xy(-a*2,edge),xy(a*2,edge)]))
    for low,high in zip(edges[:-1],edges[1:]):
        middle=(low+high)/2
        if model['kind']=='gabled':lines.append(LineString([xy(-a*2,middle),xy(a*2,middle)]));continue
        ridge=max(0,a-model['hip_length_m'])
        if ridge>1e-6:lines.append(LineString([xy(-ridge,middle),xy(ridge,middle)]))
        for sign in [-1,1]:
            for side in [low,high]:lines.append(LineString([xy(sign*ridge,middle),xy(sign*a,side)]))
    return lines


def fit_roof_model(polygon,x,y,values,trusted,*,diagnostics=None):
    """Accept a simple roof only if it clearly beats a tilted plane in source data."""
    if trusted.sum()<60 or polygon.area/polygon.minimum_rotated_rectangle.area<.9:return None
    center,u,v,a,b=rectangle_frame(polygon)
    xx,yy=x[trusted],y[trusted];z=values[trusted]
    if b<2:return None
    X=np.column_stack([xx-center[0],yy-center[1],np.ones(len(z))])
    plane=least_squares(lambda p:X@p-z,[0,0,np.median(z)],loss='soft_l1',f_scale=.35).x
    def error(prediction):
        residual=np.abs(prediction-z)
        return float(np.median(residual)+.35*np.percentile(residual,80))
    baseline=error(X@plane);candidates=[]
    for axis,half_a,half_b in [(u,a,b),(v,b,a)]:
        for kind,bays in [('gabled',1),('hipped',1),('gabled',2),('hipped',2)]:
            model={'kind':kind,'bay_count':bays,'center':center.tolist(),'long_axis':axis.tolist(),'half_length_m':float(half_a),'half_width_m':float(half_b)}
            def decode(params):
                result={**model,'eave_elevation_m':float(params[0]),'rise_m':float(params[1]),'hip_length_m':float(params[2]) if kind=='hipped' else 0.}
                if bays==2:result['bay_edges_m']=[-half_b,float(params[3 if kind=='hipped' else 2]),half_b]
                return result
            initial=[np.percentile(z,15),max(1,np.percentile(z,80)-np.percentile(z,15))]
            lower=[float(np.min(z)-2),.3];upper=[float(np.max(z)),min(12.,half_b*1.4)]
            if upper[1]<=lower[1]:continue
            if kind=='hipped':initial.append(min(half_a,half_b/bays));lower.append(.5);upper.append(half_a)
            if bays==2:initial.append(0.);lower.append(-half_b*.4);upper.append(half_b*.4)
            initial=np.clip(initial,np.asarray(lower)+1e-6,np.asarray(upper)-1e-6)
            fit=least_squares(lambda params:roof_model_surface(decode(params),xx,yy)-z,initial,bounds=(lower,upper),loss='soft_l1',f_scale=.35)
            candidate=decode(fit.x);prediction=roof_model_surface(candidate,xx,yy);score=error(prediction)
            candidate.update(source_error_m=score,plane_error_m=baseline,support_fraction=float((np.abs(prediction-z)<.65).mean()),form_is_inferred=True)
            candidates.append(candidate)
    if not candidates:return None
    best=min(candidates,key=lambda candidate:candidate['source_error_m']+.04*(candidate['bay_count']-1))
    if diagnostics is not None:diagnostics.update(best_candidate=best,candidates=candidates)
    if best['rise_m']<.8 or best['support_fraction']<.7 or best['source_error_m']>.6:return None
    if best['source_error_m']>baseline*.75 or baseline-best['source_error_m']<.15:return None
    return best
