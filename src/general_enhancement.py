"""Location-independent facade presets and conservative image-only tree proposals."""
import json,math
from pathlib import Path
import numpy as np
from PIL import Image
from shapely.geometry import Polygon,Point
from shapely import contains_xy
from scipy.ndimage import gaussian_filter,label,distance_transform_edt
from skimage.feature import peak_local_max
from skimage.segmentation import watershed
from skimage.measure import find_contours


def generic_profile(obj):
    detail=obj.get('details',{});key=detail.get('osm_id') or obj['object_id']
    cfg={'style':'generic','wall_rgb':[186,181,166],'trim_rgb':[216,211,194],
         'window_spacing_m':3.4,'roof_rgb':[99,107,113],'max_dormers':0,'max_chimneys':0,
         'max_windows':96}
    from PIL import ImageColor
    for attribute,setting in [('building_colour','wall_rgb'),('roof_colour','roof_rgb')]:
        try:
            if detail.get(attribute):cfg[setting]=list(ImageColor.getrgb(detail[attribute]))[:3]
        except (ValueError,TypeError):pass
    if detail.get('building_material') in {'brick','bricks'} and not detail.get('building_colour'):cfg['wall_rgb']=[167,111,88]
    if detail.get('roof_material')=='metal' and not detail.get('roof_colour'):cfg['roof_rgb']=[140,145,149]
    if detail.get('historic')=='stately_home':
        cfg.update(heritage_house=True,window_spacing_m=3.8,wall_rgb=cfg['wall_rgb'],trim_rgb=[219,215,199])
    if detail.get('tower_type') or detail.get('man_made')=='tower' or detail.get('building') in {'tower','water_tower'}:cfg['max_windows']=0
    return {'name':'Generic inferred facade materials','buildings':{key:cfg},'sources':[],
            'limitations':'Generic visual materials and window spacing are inferred, not observed facade reconstruction.'}


def object_polygon(obj,size,area):
    w,h=size;aw,ah=area
    def xy(ring):return [[(x/w-.5)*aw,(.5-y/h)*ah] for x,y in ring]
    return Polygon(xy(obj['contour_px']),[xy(r) for r in obj.get('details',{}).get('footprint_holes_px',[])]).buffer(0)


def fallback_building_mesh(obj,size,area,get_elev):
    from lidar_refinement import roof_mesh
    polygon=object_polygon(obj,size,area)
    from building_structure import length_metres
    height=float(obj['height_m']);cx,cy=polygon.centroid.coords[0];terrain=float(get_elev(cx,cy))
    detail=obj.get('details',{});minimum=min(length_metres(detail.get('min_height')),max(0,height-.2));base=terrain+minimum
    shape=detail.get('roof_shape');available=height-minimum
    rectangle=np.array(polygon.minimum_rotated_rectangle.exterior.coords)[:4]
    edge1=rectangle[1]-rectangle[0];edge2=rectangle[2]-rectangle[1]
    long=edge1 if np.linalg.norm(edge1)>=np.linalg.norm(edge2) else edge2;long=long/np.linalg.norm(long)
    d=np.array([-long[1],long[0]])
    if detail.get('roof_orientation')=='across':d=long
    try:
        bearing=float(detail.get('roof_direction'))
        if math.isfinite(bearing):d=np.array([math.sin(math.radians(bearing)),math.cos(math.radians(bearing))])
    except (ValueError,TypeError):pass
    span=max(np.ptp(rectangle@d),.1);middle=float(np.mean(rectangle@d))
    pitched=shape in {'gabled','hipped','pyramidal','skillion','dome','onion','conical','gambrel','mansard'}
    rise=length_metres(detail.get('roof_height'),-1)
    if rise<0:
        try:rise=float(detail.get('roof_levels'))*3
        except (ValueError,TypeError):rise=-1
    if rise<0:
        try:rise=math.tan(math.radians(float(detail.get('roof_angle'))))*span/2
        except (ValueError,TypeError):rise=-1
    if not math.isfinite(rise) or rise<0:rise=min(3,available*.22) if pitched else 0
    rise=min(max(0,rise),max(0,available-.2)) if pitched else 0
    def surface(x,y):
        x=np.asarray(x);y=np.asarray(y)
        if not rise:return np.zeros_like(x)+terrain+height
        across=x*d[0]+y*d[1]
        slope=np.clip(1-np.abs(across-middle)/(span/2),0,1)
        if shape=='gambrel':slope=np.where(slope<.35,slope*(.65/.35),.65+(slope-.35)*(.35/.65))
        if shape=='skillion':slope=np.clip(.5-(across-middle)/span,0,1)
        if shape in {'hipped','pyramidal','mansard'}:
            distances=np.array([polygon.boundary.distance(Point(a,b)) for a,b in zip(x.ravel(),y.ravel())]).reshape(x.shape)
            slope=np.minimum(slope,np.clip(distances/max(span*.5,.1),0,1))
        if shape=='mansard':slope=np.minimum(1,slope*2)
        if shape in {'dome','onion','conical'}:
            across2=(x-cx)*long[0]+(y-cy)*long[1]
            span2=max(np.ptp(rectangle@long),.1)
            radius=np.clip(np.sqrt(((across-middle)/(span/2))**2+(across2/(span2/2))**2),0,1)
            slope=1-radius if shape=='conical' else np.sqrt(np.maximum(0,1-radius**2))
        return terrain+height-rise+rise*slope
    from shapely.geometry import LineString
    ridge=np.array([-d[1],d[0]]);center=np.asarray(polygon.minimum_rotated_rectangle.centroid.coords[0])
    extent=max(np.ptp(rectangle[:,0]),np.ptp(rectangle[:,1]))*3
    seams=[]
    if rise and shape in {'gabled','gambrel'}:
        offsets=[0.] if shape=='gabled' else [0.,-.325*span,.325*span]
        seams=[LineString([center+d*offset-ridge*extent,center+d*offset+ridge*extent]) for offset in offsets]
    rv,rf,wv,wf=roof_mesh(polygon,surface,lambda x,y:np.zeros_like(x)+base,spacing=max(1.5,math.sqrt(polygon.area/180)),breaklines=seams)
    obj.setdefault('details',{})['roof_geometry']={'source':'mapped roof attributes with bounded dimensional assumptions',
        'shape':shape or 'flat assumption','rise_m':rise,'crease_lines':len(seams),'is_inferred':True}

    return {'roof_vertices':rv,'roof_faces':rf,'wall_vertices':wv,'wall_faces':wf}


def image_tree_proposals(image_path,objects,size,area,output_dir):
    # A colour image supplies canopy locations, not reliable tree heights.
    image=Image.open(image_path).convert('RGB');image.thumbnail((640,640));rgb=np.asarray(image,dtype=float);h,w=rgb.shape[:2];aw,ah=area
    pixel=math.sqrt(aw*ah/(w*h))
    if pixel>3:return {'trees':[],'warning':'Image resolution is too low for conservative tree proposals.'}
    y,x=np.indices((h,w));sx=(x+.5)/w*aw-aw/2;sy=ah/2-(y+.5)/h*ah
    r,g,b=rgb[:,:,0],rgb[:,:,1],rgb[:,:,2]
    # Broad bright green lawn is rejected: prefer darker, textured vegetation.
    lum=rgb.mean(axis=2);texture=np.sqrt(np.maximum(gaussian_filter(lum**2,2)-gaussian_filter(lum,2)**2,0))
    excess=(2*g-r-b)/np.maximum(r+g+b,1)
    green=(g>r*1.15)&(g>b*1.10)&(excess>.12)&(g>20)&(lum<135)&(texture>7)
    excluded=np.zeros((h,w),bool);polys=[]
    for obj in objects:
        if len(obj.get('contour_px',[]))<3:continue
        poly=object_polygon(obj,size,area).buffer(2);polys.append(poly);excluded|=contains_xy(poly,sx,sy)
    mask=(gaussian_filter(green.astype(float),.8)>.52)&~excluded
    dist=distance_transform_edt(mask,sampling=(ah/h,aw/w))
    peaks=peak_local_max(dist,min_distance=max(2,round(5/pixel)),threshold_abs=1.5,labels=mask.astype(np.uint8),num_peaks=240)
    markers=np.zeros(mask.shape,int)
    for i,(row,col) in enumerate(peaks):markers[row,col]=i+1
    segments=watershed(-dist,markers,mask=mask) if len(peaks) else markers
    records=[]
    for i in range(1,int(segments.max())+1):
        selected=segments==i;count=int(selected.sum());a=count*aw*ah/(w*h)
        if not 12<a<350:continue
        from tree_canopies import canopy_center
        rr,cc=canopy_center(selected)
        cx=float(sx[rr,cc]);cy=float(sy[rr,cc]);radius=min(4.5,math.sqrt(a/math.pi)*.8)
        radius=min(radius,aw/2-abs(cx),ah/2-abs(cy),min((p.distance(Point(cx,cy)) for p in polys),default=radius))
        if radius<1.4:continue
        outlines=find_contours(selected.astype(float),.5);outline=[]
        if outlines:
            boundary=max(outlines,key=len);boundary=boundary[::max(1,len(boundary)//60)]
            outline=[[(float(cc)+.5)/w*aw-aw/2,ah/2-(float(rr)+.5)/h*ah] for rr,cc in boundary]
        records.append({'canopy_outline_scene_m':outline,'tree_id':f'tree_{len(records)+1:04d}','center_scene_m':[cx,cy],
                        'height_m':min(10,max(4,radius*2.5)),'ground_elevation_m':0,
                        'crown_radii_m':[radius,radius],'crown_angle_rad':float(i*2.39996),
                        'height_source':'canopy_size_assumption','source':'conservative RGB texture/vegetation proposal',
                        'individually_validated':False})
    return {'trees':records,'individual_tree_count_is_estimated':True,
            'warning':'Image-only tree positions are unverified and heights are canopy-size assumptions; lawns and shadows can still be misclassified.'}
