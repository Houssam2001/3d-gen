"""Source-driven building parts, roof attributes and compact roof projections."""
import math,re
import numpy as np
from shapely import wkt,contains_xy
from shapely.errors import GEOSException
from shapely.geometry import Polygon,MultiPoint,Point
from scipy.ndimage import label


def length_metres(value,default=0.):
    match=re.fullmatch(r"\s*([0-9]+(?:[.,][0-9]+)?)\s*(m|metres?|meters?|ft|feet|')?\s*",str(value).lower())
    if not match:return default
    number=float(match.group(1).replace(',','.'))
    if match.group(2) in {'ft','feet',"'"}:number*=.3048
    return number if math.isfinite(number) and 0<=number<=2000 else default


def building_parts(records):
    """Use mapped parts instead of duplicating their 2D parent envelope."""
    result=[dict(r) for r in records];parents=[];parts=[]
    for record in result:
        try:geometry=wkt.loads(record['geometry_wkt'])
        except (ValueError,TypeError,KeyError,GEOSException):continue
        if geometry.is_empty or geometry.geom_type not in {'Polygon','MultiPolygon'}:continue
        if not geometry.is_valid:geometry=geometry.buffer(0)
        if geometry.is_empty:continue
        (parts if record.get('building_part') not in {None,'no','0',False} else parents).append((record,geometry))
    hidden=set()
    for part,geometry in parts:
        candidates=[(record,shape) for record,shape in parents if shape.intersection(geometry).area>=geometry.area*.95]
        if not candidates:continue
        parent,_=min(candidates,key=lambda item:item[1].area)
        hidden.add(id(parent));part['parent_osm_id']=parent.get('osm_id')
        inherited=[]
        for key in ['name','building','historic','building_material','building_colour','roof_material','roof_colour']:
            if not part.get(key) and parent.get(key):part[key]=parent[key];inherited.append(key)
        if not part.get('height') and not part.get('building_levels') and parent.get('height'):
            part['height']=parent['height'];inherited.append('height')
        part['inherited_fields']=inherited
    return [record for record,shape in parents+parts if id(record) not in hidden]


def roof_projections(polygon,x,y,raw,regularized,*,green=None,pixel_area=1.):
    """Find compact positive clusters, rather than restoring edge craters.

    Heights/locations come from raster returns. Their rendered architectural
    form remains an approximation; this does not classify cupolas/chimneys.
    """
    inside=contains_xy(polygon.buffer(-1.5),x,y)
    delta=raw-regularized
    valid=inside&np.isfinite(delta)&(delta>1)&(delta<8)
    if green is not None:valid&=~green
    regions,count=label(valid,np.ones((3,3),int));features=[]
    for index in range(1,count+1):
        mask=regions==index;area=float(mask.sum()*pixel_area)
        if not 2.5<=area<=55:continue
        points=np.column_stack([x[mask],y[mask]]);hull=MultiPoint(points).convex_hull.buffer(.45)
        hull=hull.intersection(polygon.buffer(-.4))
        if hull.geom_type!='Polygon' or hull.area<1:continue
        xx0,yy0,xx1,yy1=hull.bounds
        if max(xx1-xx0,yy1-yy0)/max(min(xx1-xx0,yy1-yy0),.1)>3:continue
        base=float(np.median(regularized[mask]));top=float(np.percentile(raw[mask],95))
        if not 1<top-base<8:continue
        if area>6 and top-base<3:continue
        features.append({'outline_scene_m':[[float(a),float(b)] for a,b in hull.exterior.coords[:-1]],
            'base_elevation_m':base,'top_elevation_m':top,'support_pixels':int(mask.sum()),
            'source':'compact positive LiDAR roof cluster','form_is_inferred':True,
            'interpretation':'raised roof feature; architectural type not independently classified'})
    return sorted(features,key=lambda f:f['support_pixels'],reverse=True)[:12]


def projection_meshes(feature,datum,wall_color,roof_color):
    """Render source-backed raised clusters with a simple inferred envelope."""
    import trimesh
    from polygon_mesh import extrude_with_holes
    polygon=Polygon(feature['outline_scene_m']).buffer(0)
    if polygon.is_empty or polygon.geom_type!='Polygon':return []
    base=feature['base_elevation_m']-datum;top=feature['top_elevation_m']-datum
    height=top-base
    if height<=0:return []
    pointed=polygon.area>2 and height>4
    cap=min(1.5,height*.25) if pointed else min(.15,height*.1)
    body=extrude_with_holes(list(polygon.exterior.coords)[:-1],[],height-cap)
    body.apply_translation([0,0,base]);body.visual.face_colors=wall_color
    if pointed:
        outline=list(polygon.exterior.coords)[:-1];cx,cy=polygon.centroid.coords[0]
        vertices=[[x,y,top-cap] for x,y in outline]+[[cx,cy,top]]
        faces=[[i,(i+1)%len(outline),len(outline)] for i in range(len(outline))]
        roof=trimesh.Trimesh(vertices=vertices,faces=faces,process=True);roof.fix_normals()
    else:
        roof=extrude_with_holes(list(polygon.exterior.coords)[:-1],[],cap);roof.apply_translation([0,0,top-cap])
    roof.visual.face_colors=roof_color
    return [('raised_roof_body',body),('raised_roof_cap',roof)]
