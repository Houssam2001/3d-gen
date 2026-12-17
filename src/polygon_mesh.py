"""Watertight extrusions retaining internal courtyard openings."""
import numpy as np
import trimesh
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient
from shapely.ops import triangulate


def extrude_with_holes(exterior,holes,height):
    polygon=orient(Polygon(exterior,holes),sign=1)
    if not polygon.is_valid:raise ValueError('Invalid building footprint')
    vertices=[];faces=[]
    def triangle(points):
        offset=len(vertices);vertices.extend(points);faces.append([offset,offset+1,offset+2])
    for tri in triangulate(polygon):
        if not polygon.covers(tri):continue
        pts=list(orient(tri,sign=1).exterior.coords)[:3]
        triangle([[x,y,height] for x,y in pts])
        triangle([[x,y,0] for x,y in reversed(pts)])
    for ring in [polygon.exterior,*polygon.interiors]:
        pts=list(ring.coords)
        for (x0,y0),(x1,y1) in zip(pts,pts[1:]):
            triangle([[x0,y0,0],[x1,y1,0],[x1,y1,height]])
            triangle([[x0,y0,0],[x1,y1,height],[x0,y0,height]])
    mesh=trimesh.Trimesh(vertices=np.asarray(vertices),faces=np.asarray(faces),process=True)
    mesh.fix_normals()
    return mesh
