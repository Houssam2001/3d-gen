"""Optional observed roof surfaces from aligned, metre-valued DSM/DTM GeoTIFFs.

Currently accepts north-up EPSG:27700 Environment Agency rasters. The resulting
roof is a 1 m sampling approximation, not a survey-certified architectural mesh.
"""
from pathlib import Path
import math
import numpy as np
from PIL import Image
from pyproj import Transformer
from scipy.ndimage import map_coordinates, distance_transform_edt, gaussian_filter
from shapely.geometry import Polygon, box, Point
from shapely import contains_xy
from shapely.ops import triangulate, polygonize, unary_union
from workflow_provenance import file_record


class ElevationRaster:
    def __init__(self, path):
        self.path=Path(path)
        with Image.open(path) as image:
            self.values=np.array(image,dtype=float)
            tags=dict(image.tag_v2)
        keys=tags.get(34735,());entries=[keys[i:i+4] for i in range(4,len(keys),4)]
        if not any(e[0]==3072 and e[1]==0 and e[3]==27700 for e in entries):
            raise ValueError('LiDAR raster must declare EPSG:27700')
        if self.values.ndim!=2:raise ValueError('LiDAR raster must have one elevation band')
        if 34264 in tags:
            m=np.asarray(tags[34264]).reshape(4,4)
            if m[0,1] or m[1,0]:raise ValueError('Rotated LiDAR rasters are not supported')
            self.x,self.y,self.dx,self.dy=m[0,3],m[1,3],m[0,0],m[1,1]
        else:
            sx,sy,*_=tags[33550];tie=tags[33922]
            self.dx,self.dy=sx,-sy;self.x=tie[3]-tie[0]*sx;self.y=tie[4]+tie[1]*sy
        if self.dx<=0 or self.dy>=0:raise ValueError('LiDAR raster must be north-up with positive pixel width')
        # EA WCS returns RasterPixelIsArea; samples lie at cell centres.
        if any(e[0]==1025 and e[3]!=1 for e in entries):raise ValueError('LiDAR requires RasterPixelIsArea georeferencing')
        nodata=float(tags.get(42113,'nan'))
        self.values[(~np.isfinite(self.values)) | (self.values==nodata) | (np.abs(self.values)>10000)]=np.nan

    def coordinates(self,e,n):
        return (np.asarray(n)-self.y)/self.dy-.5,(np.asarray(e)-self.x)/self.dx-.5

    def sample(self,e,n,values=None):
        row,col=self.coordinates(e,n)
        a=self.values if values is None else values
        return map_coordinates(a,[np.asarray(row).ravel(),np.asarray(col).ravel()],order=1,mode='constant',cval=np.nan,prefilter=False).reshape(np.shape(row))


def roof_mesh(polygon,surface,ground,spacing=1.0,*,breaklines=()):
    """Clip every roof cell to the polygon, preserving concavities and holes."""
    vertices=[];faces=[]
    x0,y0,x1,y1=polygon.bounds
    for y in np.arange(math.floor(y0/spacing)*spacing,y1,spacing):
        for x in np.arange(math.floor(x0/spacing)*spacing,x1,spacing):
            part=polygon.intersection(box(x,y,x+spacing,y+spacing))
            if part.is_empty or part.area<1e-8:continue
            local_lines=[line.intersection(part) for line in breaklines if line.intersects(part)]
            if local_lines:
                network=unary_union([part.boundary,*local_lines])
                pieces=[piece for piece in polygonize(network) if part.covers(piece.representative_point())]
            else:pieces=list(part.geoms) if part.geom_type=='MultiPolygon' else [part]
            for piece in pieces:
                for tri in triangulate(piece):
                    if not piece.covers(tri):continue
                    pts=list(tri.exterior.coords)[:3]
                    if not tri.exterior.is_ccw:pts.reverse()
                    offset=len(vertices);vertices.extend([[a,b,0] for a,b in pts]);faces.append([offset,offset+1,offset+2])
    v=np.asarray(vertices,dtype=float);v[:,2]=surface(v[:,0],v[:,1])
    walls=[];wf=[]
    for ring in [polygon.exterior,*polygon.interiors]:
        pts=[]
        for a,b in zip(list(ring.coords),list(ring.coords)[1:]):
            length=Point(a).distance(Point(b));count=max(1,math.ceil(length/spacing))
            pts.extend([(a[0]+(b[0]-a[0])*t/count,a[1]+(b[1]-a[1])*t/count) for t in range(count)])
        xy=np.asarray(pts);top=surface(xy[:,0],xy[:,1]);bottom=ground(xy[:,0],xy[:,1])
        for i in range(len(pts)):
            j=(i+1)%len(pts);off=len(walls)
            walls.extend([[*pts[i],bottom[i]],[*pts[j],bottom[j]],[*pts[j],top[j]],[*pts[i],top[i]]]);wf.extend([[off,off+1,off+2],[off,off+2,off+3]])
    if not np.isfinite(v).all() or not np.isfinite(walls).all():raise ValueError('Incomplete LiDAR coverage for building mesh')
    return v,np.asarray(faces),np.asarray(walls),np.asarray(wf)


def refine_objects(geo,objects,image_size,dsm_path,dtm_path,output_dir,*,trees_image=None,canopy_dsm_path=None):
    """Update object heights and produce roof meshes; fail clearly on bad coverage."""
    dsm=ElevationRaster(dsm_path);dtm=ElevationRaster(dtm_path)
    if dsm.values.shape!=dtm.values.shape or (dsm.x,dsm.y,dsm.dx,dsm.dy)!=(dtm.x,dtm.y,dtm.dx,dtm.dy):
        raise ValueError('DSM and DTM must have identical grids')
    out=Path(output_dir);transformer=Transformer.from_crs(4326,27700,always_xy=True)
    c=111320*math.cos(math.radians(geo.lat))
    def project(x,y):return transformer.transform(geo.lon+np.asarray(x)/c,geo.lat+np.asarray(y)/111320)
    def ground(x,y):return dtm.sample(*project(x,y))
    # Use the same ground source for terrain and buildings, rather than GLO-90.
    terrain=[]
    for y in np.linspace(-geo.area_height_m/2,geo.area_height_m/2,65):
        for x in np.linspace(-geo.area_width_m/2,geo.area_width_m/2,65):
            z=float(ground(x,y))
            if not math.isfinite(z):raise ValueError('DTM does not cover the complete scene')
            terrain.append({'latitude':geo.lat+y/111320,'longitude':geo.lon+x/c,'elevation':z})
    provenance={'status':'available','source':'Environment Agency LiDAR DSM/DTM supplied GeoTIFFs',
                'attribution':'Contains Environment Agency data © Environment Agency and database right 2022. Open Government Licence v3.0.',
                'dsm':file_record(dsm_path),'dtm':file_record(dtm_path),'resolution_m':[dsm.dx,-dsm.dy],
                'horizontal_crs':'EPSG:27700','vertical_units':'metres','survey_date':'not resolved within 2000–2022 composite',
                'warning':'LiDAR-derived roof heights and surfaces are not independently validated; mixed edge pixels and vegetation can affect results.'}
    geo.elevation_data={'results':terrain,'source':provenance['source'],'status':'available'}
    geo.source_status['terrain']=provenance;geo.source_status['lidar']=provenance
    h,w=image_size[1],image_size[0]
    rows,cols=np.indices(dsm.values.shape);east=dsm.x+(cols+.5)*dsm.dx;north=dsm.y+(rows+.5)*dsm.dy
    lon,lat=Transformer.from_crs(27700,4326,always_xy=True).transform(east,north)
    sx=(lon-geo.lon)*c;sy=(lat-geo.lat)*111320
    from roof_geometry import estimate_roof_alignment,fit_roof_model,roof_model_surface,roof_model_breaklines
    from general_enhancement import object_polygon
    mapped=[object_polygon(o,image_size,[geo.area_width_m,geo.area_height_m]) for o in objects if o.get('method')=='OSM_footprint']
    registration=estimate_roof_alignment(mapped,sx,sy,dsm.values-dtm.values)
    provenance['roof_registration']=registration
    offset_x,offset_y=registration['sampling_offset_scene_m']
    roof_x,roof_y=sx-offset_x,sy-offset_y
    roof_values=dsm.values-dtm.values+ground(roof_x,roof_y)
    for obj in objects:
        detail=obj.setdefault('details',{})
        if obj.get('method')!='OSM_footprint':continue
        def xy(ring):return [[(x/w-.5)*geo.area_width_m,(.5-y/h)*geo.area_height_m] for x,y in ring]
        polygon=Polygon(xy(obj['contour_px']),[xy(r) for r in detail.get('footprint_holes_px',[])]).buffer(0)
        # Select trusted roof samples inside a 1 m inset. Extend these to the
        # footprint edge to avoid mixed ground/roof pixels depressing the eaves.
        inner=polygon.buffer(-1.0)
        trusted=contains_xy(inner,roof_x,roof_y)&np.isfinite(roof_values)&((dsm.values-dtm.values)>2)
        if trusted.sum()<12:raise ValueError('Insufficient LiDAR roof samples for '+obj['object_id'])
        from roof_surfaces import regularize_roof
        extended,roof_fit=regularize_roof(roof_values,trusted,roof_x,roof_y)
        model_diagnostics={}
        model=fit_roof_model(polygon,roof_x,roof_y,roof_values,trusted,diagnostics=model_diagnostics)
        detail['roof_model_selection']=model_diagnostics
        breaklines=[]
        if model:
            extended=roof_model_surface(model,roof_x,roof_y)
            def surface(x,y):return roof_model_surface(model,x,y)
            breaklines=roof_model_breaklines(model)
            roof_fit['surface_method']='source_selected_'+model['kind']
            residual=np.abs(extended[trusted]-roof_values[trusted])
            roof_fit.update(source_residual_median_m=float(np.median(residual)),source_residual_p95_m=float(np.percentile(residual,95)))
            detail['roof_geometry_model']=model
        else:
            def surface(x,y):return dsm.sample(*project(x+offset_x,y+offset_y),values=extended)
        detail['roof_registration']=registration
        from building_structure import roof_projections,length_metres
        minimum=min(length_metres(detail.get('min_height')),max(0,float(obj['height_m'])-.2))
        wall_ground=lambda xx,yy:ground(xx,yy)+minimum
        rv,rf,wv,wf=roof_mesh(polygon,surface,wall_ground,breaklines=breaklines)
        green=None
        reference=trees_image or getattr(geo,'tile_mosaic_path',None)
        if reference:
            image=np.asarray(Image.open(reference).convert('RGB'),float)
            px=(roof_x/geo.area_width_m+.5)*image.shape[1]-.5
            py=(.5-roof_y/geo.area_height_m)*image.shape[0]-.5
            rgb=np.stack([map_coordinates(image[:,:,band],[py.ravel(),px.ravel()],order=1,mode='nearest').reshape(sx.shape) for band in range(3)],axis=-1)
            green=(rgb[:,:,1]>rgb[:,:,0]*1.15)&(rgb[:,:,1]>rgb[:,:,2]*1.10)
        projections=roof_projections(polygon,roof_x,roof_y,roof_values,extended,green=green,pixel_area=dsm.dx*(-dsm.dy)) if not roof_fit['method'].startswith('low_support') else []
        detail['roof_projections']=projections
        mesh_path=out/(obj['object_id']+'_lidar_mesh.npz');np.savez_compressed(mesh_path,roof_vertices=rv,roof_faces=rf,wall_vertices=wv,wall_faces=wf)
        relative=(dsm.values-dtm.values)[trusted];quantiles=np.percentile(relative,[10,50,95,99])
        previous_height=obj['height_m']
        obj['height_m']=round(float(quantiles[2]),3)
        detail.update(height_source='lidar_dsm_minus_dtm',height_is_measured=False,
                      height_definition='95th percentile DSM minus DTM inside a 1 m footprint inset; excludes tallest outliers',
                      roof_shape='lidar_regularized_facets',lidar_mesh=str(mesh_path.resolve()),roof_fit=roof_fit,
                      lidar_statistics={'samples':int(trusted.sum()),'p10_m':float(quantiles[0]),'median_m':float(quantiles[1]),'p95_m':float(quantiles[2]),'p99_m':float(quantiles[3]),'edge_inset_m':1.0,'mesh_regularization':roof_fit['method']},
                      previous_height_m=previous_height)
        detail.pop('roof_style_hint',None);detail['volume_estimate_m3']=round(float(polygon.area*np.mean(relative)),3)
        detail['floors_estimate']=None
    if trees_image:
        from tree_canopies import reconstruct_trees
        canopy=ElevationRaster(canopy_dsm_path) if canopy_dsm_path else dsm
        if canopy.values.shape!=dtm.values.shape or (canopy.x,canopy.y,canopy.dx,canopy.dy)!=(dtm.x,dtm.y,dtm.dx,dtm.dy):
            raise ValueError('Canopy DSM and DTM must have identical grids')
        tree_result=reconstruct_trees(geo,objects,trees_image,canopy,dtm,out)
        tree_result['canopy_dsm']=file_record(canopy.path)
        provenance['trees']=tree_result
        geo.source_status['trees']=tree_result
    return provenance
