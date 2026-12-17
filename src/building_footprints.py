"""Preserve mapped polygon outlines and courtyards when converting to image coordinates."""
import math
import numpy as np
import cv2
from shapely import wkt
from shapely.errors import GEOSException
from shapely.geometry import Polygon, box
from shapely.ops import transform


def mapped_objects(model, object_type, *, buildings, image_shape, lat, lon, area_width_m, area_height_m,
                   metres_per_pixel_x, metres_per_pixel_y, depth, default_height):
    if not buildings or lat is None or lon is None:return []
    h,w=image_shape;clip=box(0,0,w-1,h-1);objects=[]
    def to_pixel(x,y,z=None):
        x=np.asarray(x);y=np.asarray(y)
        dx=((x-lon+180)%360)-180
        return (dx*111320*math.cos(math.radians(lat))/area_width_m+.5)*w, (.5-(y-lat)*111320/area_height_m)*h
    from building_structure import building_parts
    for building in building_parts(buildings):
        try:
            geom=transform(to_pixel,wkt.loads(building.get('geometry_wkt','')))
            if geom.geom_type not in {'Polygon','MultiPolygon'}:continue
            geom=geom.buffer(0).intersection(clip)
            polygons=list(geom.geoms) if geom.geom_type=='MultiPolygon' else [geom]
            for part,polygon in enumerate(polygons):
                if polygon.geom_type!='Polygon' or polygon.is_empty or polygon.area*metres_per_pixel_x*metres_per_pixel_y<2:continue
                contour=[[float(x),float(y)] for x,y in polygon.exterior.coords[:-1]]
                holes=[[[float(x),float(y)] for x,y in ring.coords[:-1]] for ring in polygon.interiors]
                x0,y0,x1,y1=polygon.bounds
                x0,y0=max(0,int(math.floor(x0))),max(0,int(math.floor(y0)))
                x1,y1=min(w-1,int(math.ceil(x1))),min(h-1,int(math.ceil(y1)))
                if x1<=x0 or y1<=y0:continue
                mask=np.zeros((h,w),np.uint8);cv2.fillPoly(mask,[np.rint(contour).astype(np.int32)],1)
                for hole in holes:cv2.fillPoly(mask,[np.rint(hole).astype(np.int32)],0)
                score=float(depth[mask>0].mean()) if np.any(mask) else .5
                height=model.parse_osm_height(building,default_height)
                source='osm_height_tag' if building.get('height') else ('osm_levels_assumption' if building.get('building_levels') else 'default_assumption')
                if 'height' in building.get('inherited_fields',[]):source='osm_parent_height_tag'
                detail={key:building.get(key) for key in ['building_part','parent_osm_id','min_height','historic','man_made','tower_type','building','building_material','building_colour','roof_material','roof_colour','roof_direction','roof_orientation','roof_angle','roof_levels','roof_height']}
                detail.update({'osm_id':building.get('osm_id'),'name':building.get('name'),
                        'footprint_holes_px':holes,'footprint_source':'OpenStreetMap',
                        'height_source':source,'height_is_measured':False,'building_levels':building.get('building_levels'),
                        'roof_shape':building.get('roof_shape'),'part_index':part})
                objects.append(object_type(f'building_{len(objects)+1:03d}','building',[x0,y0,x1-x0,y1-y0],contour,
                    float(polygon.area),(x1-x0)*metres_per_pixel_x,(y1-y0)*metres_per_pixel_y,
                    height,.6,score,.85,'OSM_footprint',detail))
        except (ValueError,TypeError,KeyError,GEOSException):continue
    return objects
