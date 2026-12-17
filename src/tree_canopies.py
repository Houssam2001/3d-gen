"""LiDAR canopy proposals rendered with bundled, freely licensed 3D tree assets."""
from pathlib import Path
import json,math
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter,map_coordinates,binary_closing,binary_opening,label,distance_transform_edt
from skimage.feature import peak_local_max
from skimage.segmentation import watershed
from skimage.measure import find_contours
from pyproj import Transformer
from shapely.geometry import Polygon
from shapely import contains_xy
import trimesh


def canopy_center(mask,smoothed_height=None):
    """Return a supported interior point, even for a concave crown region."""
    rr,cc=np.nonzero(mask)
    if not len(rr):raise ValueError('Empty canopy region')
    y0,y1=rr.min(),rr.max()+1;x0,x1=cc.min(),cc.max()+1
    local=mask[y0:y1,x0:x1]
    interior=distance_transform_edt(np.pad(local,1))[1:-1,1:-1]
    score=interior/max(float(interior.max()),1)
    if smoothed_height is not None:
        h=np.nan_to_num(smoothed_height[y0:y1,x0:x1]);h=h/max(float(h[local].max()),1)
        score=score*.4+h*.6
    score=np.where(local,score,-1)
    row,col=np.unravel_index(np.argmax(score),score.shape)
    return int(row+y0),int(col+x0)


def canopy_regions(height,vegetation,excluded,*,pixel_m=1.):
    # Classify connected elevated regions using their green-pixel support,
    # then retain shaded crown pixels in the accepted region.
    elevated=np.isfinite(height)&(height>=4)&(height<=55)&~excluded
    components,_=label(elevated,np.ones((3,3),int))
    sizes=np.bincount(components.ravel())
    green=np.bincount(components.ravel(),weights=vegetation.ravel())
    accepted=(green/np.maximum(sizes,1)>.22)&(sizes>=12);accepted[0]=False
    valid=accepted[components]
    valid=binary_opening(binary_closing(valid,iterations=1),iterations=1)&~excluded
    smooth=gaussian_filter(np.nan_to_num(height),1.2/pixel_m)
    peaks=peak_local_max(smooth,min_distance=max(2,round(4/pixel_m)),threshold_abs=5,
                         labels=valid.astype(np.uint8),exclude_border=False,num_peaks=900)
    markers=np.zeros(height.shape,np.int32)
    for i,(row,col) in enumerate(peaks):markers[row,col]=i+1
    if not len(peaks):return np.zeros(height.shape,np.int32)
    return watershed(-smooth,markers,mask=valid)


def tree_meshes(records,datum):
    """Compatibility entrypoint: exported geometry now uses CC0 tree assets."""
    from tree_assets import add_asset_trees
    scene=trimesh.Scene();add_asset_trees(scene,records,datum)
    result=[]
    for node in scene.graph.nodes_geometry:
        transform,name=scene.graph[node];mesh=scene.geometry[name].copy();mesh.apply_transform(transform)
        result.append((node,mesh))
    return result


def reconstruct_trees(geo,objects,image_path,dsm,dtm,out):
    rows,cols=np.indices(dsm.values.shape);east=dsm.x+(cols+.5)*dsm.dx;north=dsm.y+(rows+.5)*dsm.dy
    lon,lat=Transformer.from_crs(27700,4326,always_xy=True).transform(east,north)
    sx=(lon-geo.lon)*111320*math.cos(math.radians(geo.lat));sy=(lat-geo.lat)*111320
    rgb=np.asarray(Image.open(image_path).convert('RGB'),dtype=float);h,w=rgb.shape[:2]
    px=(sx/geo.area_width_m+.5)*w-.5;py=(.5-sy/geo.area_height_m)*h-.5
    sampled=np.stack([map_coordinates(rgb[:,:,i],[py.ravel(),px.ravel()],order=1,mode='constant',cval=0).reshape(sx.shape) for i in range(3)],axis=-1)
    r,g,b=sampled[:,:,0],sampled[:,:,1],sampled[:,:,2]
    green=(g>r*1.03)&(g>b*.98)&(g>18)
    vegetation=gaussian_filter(green.astype(float),.8)>.4
    inside=(np.abs(sx)<geo.area_width_m/2-1)&(np.abs(sy)<geo.area_height_m/2-1)
    excluded=~inside
    polygons=[]
    for obj in objects:
        def xy(ring):return [[(x/w-.5)*geo.area_width_m,(.5-y/h)*geo.area_height_m] for x,y in ring]
        # Footprints use enhanced image coordinates; both crops share dimensions.
        poly=Polygon(xy(obj['contour_px']),[xy(r) for r in obj.get('details',{}).get('footprint_holes_px',[])]).buffer(2.5)
        polygons.append(poly);excluded|=contains_xy(poly,sx,sy)
    height=dsm.values-dtm.values
    labels=canopy_regions(height,vegetation,excluded,pixel_m=dsm.dx)
    records=[];canopy_height=gaussian_filter(np.nan_to_num(height),1.2)
    for idx in range(1,int(labels.max())+1):
        mask=labels==idx;count=int(mask.sum());area=count*dsm.dx*(-dsm.dy)
        if area<18:continue
        xx,yy=sx[mask],sy[mask]
        row,col=canopy_center(mask,canopy_height)
        cx,cy=float(sx[row,col]),float(sy[row,col])
        covariance=np.cov(np.array([xx,yy]));eig,vectors=np.linalg.eigh(covariance);order=np.argsort(eig)[::-1];eig=eig[order];vectors=vectors[:,order]
        rx,ry=np.clip(2*np.sqrt(np.maximum(eig,.3)),1.2,13)
        if rx/ry>3.5:continue
        angle=float(math.atan2(vectors[1,0],vectors[0,0]));radius=max(rx,ry)
        clearance=min(geo.area_width_m/2-abs(cx),geo.area_height_m/2-abs(cy))
        if clearance<1.2:continue
        scale=min(1,clearance/radius);rx*=scale;ry*=scale
        # Keep inferred ellipsoid envelopes outside building buffers.
        from shapely.geometry import Point
        distance=min((p.distance(Point(cx,cy)) for p in polygons),default=radius)
        scale=min(1,max(.0,distance-.25)/max(rx,ry));rx*=scale;ry*=scale
        if min(rx,ry)<1.5:continue
        ground=float(dtm.values[row,col]);top=float(np.percentile(dsm.values[mask],95));tree_h=top-ground
        if not 4<=tree_h<=55:continue
        outlines=find_contours(mask.astype(float),.5)
        outline=[]
        if outlines:
            contour=max(outlines,key=len)
            contour=contour[::max(1,len(contour)//60)]
            for rr,cc in contour:
                r0=int(np.clip(round(rr),0,sx.shape[0]-1));c0=int(np.clip(round(cc),0,sx.shape[1]-1))
                outline.append([float(sx[r0,c0]),float(sy[r0,c0])])
        colour=np.median(sampled[mask],axis=0)
        # Lighten dark aerial shadow colour for readable, still green crowns.
        colour=np.clip(colour*.8+np.array([28,55,22]),[30,65,25],[90,130,70]).astype(int)
        records.append({'tree_id':f'tree_{len(records)+1:04d}','center_scene_m':[cx,cy],
                        'height_m':round(tree_h,3),'ground_elevation_m':ground,'crown_radii_m':[float(rx),float(ry)],
                        'crown_angle_rad':angle,'canopy_area_m2':round(area,2),'color_rgba':[*colour.tolist(),255],
                        'canopy_outline_scene_m':outline,'position_method':'supported canopy interior maximum',
                        'source':'LiDAR height + satellite vegetation proposal','geometry':'CC0 tree asset scaled to inferred canopy',
                        'individually_validated':False})
    path=Path(out)/'trees.json';path.write_text(json.dumps({'trees':records,'individual_tree_count_is_estimated':True},indent=2))
    return {'status':'available','source':'DSM minus DTM and satellite RGB vegetation mask','count':len(records),
            'records':str(path.resolve()),'warning':'Tree positions/counts are unverified canopy proposals; trunks, species and crown shapes are inferred.'}
