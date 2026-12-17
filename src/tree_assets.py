"""Locally bundled CC0 tree meshes, normalized once and instanced in metre units."""
from pathlib import Path
from functools import lru_cache
import json,math,hashlib
import numpy as np
import trimesh
ROOT=Path(__file__).resolve().parents[1]
ASSETS=ROOT/'assets/trees'

@lru_cache(maxsize=3)
def normalized_asset(filename):
    manifest=json.loads((ASSETS/'manifest.json').read_text())
    entry=next(e for e in manifest['assets'] if e['file']==filename)
    if hashlib.sha256((ASSETS/filename).read_bytes()).hexdigest()!=entry['sha256']:
        raise ValueError('Tree asset checksum mismatch: '+filename)
    source=trimesh.load(ASSETS/filename,force='scene')
    parts=[]
    for node in source.graph.nodes_geometry:
        transform,name=source.graph[node];mesh=source.geometry[name].copy();mesh.apply_transform(transform)
        mesh.apply_transform(trimesh.transformations.rotation_matrix(math.pi/2,[1,0,0]))
        if mesh.visual.kind=='texture':
            material=mesh.visual.material
            image=getattr(material,'baseColorTexture',None)
            if image is not None:
                image=image.copy();image.thumbnail((512,512));material.baseColorTexture=image
            material.doubleSided=True
        parts.append(mesh)
    bounds=np.array([np.min([m.bounds[0] for m in parts],axis=0),np.max([m.bounds[1] for m in parts],axis=0)])
    offset=np.array([(bounds[0,0]+bounds[1,0])/2,(bounds[0,1]+bounds[1,1])/2,bounds[0,2]])
    height=bounds[1,2]-bounds[0,2]
    for mesh in parts:mesh.apply_translation(-offset);mesh.apply_scale(1/height)
    extent=(bounds[1]-bounds[0])/height
    return parts,extent


def add_asset_trees(scene,records,datum,*,max_height=18):
    manifest=json.loads((ASSETS/'manifest.json').read_text());library=[entry for entry in manifest['assets'] if entry.get('style')=='realistic'] or manifest['assets'];installed={};result=[]
    for i,record in enumerate(records):
        entry=library[i%len(library)];filename=entry['file'];parts,extent=normalized_asset(filename)
        if filename not in installed:
            names=[]
            for j,mesh in enumerate(parts):
                name='cc0_tree_'+Path(filename).stem+'_'+str(j);scene.geometry[name]=mesh.copy();names.append(name)
            installed[filename]=names
        rx,ry=record['crown_radii_m'];source_h=float(record['height_m'])
        # Uniform scale preserves asset proportions. The canopy footprint and
        # display cap prevent a tall canopy outlier producing a giant tree.
        radius=math.hypot(extent[0],extent[1])/2
        height=max(.5,min(source_h,max_height,min(rx,ry)/radius))
        x,y=record['center_scene_m'];angle=record.get('crown_angle_rad',0)
        transform=trimesh.transformations.rotation_matrix(angle,[0,0,1]);transform[:3,:3]*=height
        transform[:3,3]=[x,y,record['ground_elevation_m']-datum]
        for j,name in enumerate(installed[filename]):
            scene.graph.update(frame_to=f'tree_asset_{i:04d}_{j}',matrix=transform,geometry=name)
        result.append({'tree_id':record.get('tree_id',f'tree_{i:04d}'),'asset':filename,'source_height_m':source_h,
                       'center_scene_m':record['center_scene_m'],'canopy_outline_scene_m':record.get('canopy_outline_scene_m',[]),'display_height_m':round(height,3),'source_ground_elevation_m':record.get('source_ground_elevation_m',record['ground_elevation_m']),'ground_elevation_m':record['ground_elevation_m'],'display_capped':height<source_h-.01})
    return {'count':len(records),'models':library,'rendered_trees':result,'max_display_height_m':max_height,
            'license':'CC0-1.0','creator':', '.join(sorted({entry['creator'] for entry in library})),'geometry':'downloaded textured mesh instances','species_is_inferred':True}
