"""Build a web LOD of Poly Haven's CC0 Tree Small 02.

Offline build tool: requires fast-simplification. Runtime uses the bundled GLB.
"""
from pathlib import Path
import json,hashlib
import numpy as np,trimesh
from scipy.spatial import cKDTree,ConvexHull
ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'outputs/tree_realism/source'
OUT=ROOT/'assets/trees/polyhaven_tree_small_02.glb'


def foliage_lod(mesh):
    geometry=trimesh.Trimesh(mesh.vertices,mesh.faces,process=True)
    if len(geometry.faces)!=len(mesh.faces):raise ValueError('Unexpected source face filtering')
    groups=trimesh.graph.connected_components(geometry.face_adjacency,nodes=np.arange(len(geometry.faces)),min_len=1,engine='scipy')
    centres=np.array([geometry.triangles_center[g].mean(axis=0) for g in groups])
    cells=np.floor(centres/.06).astype(int)
    _,chosen=np.unique(cells,axis=0,return_index=True)
    if len(chosen)>10000:chosen=chosen[np.linspace(0,len(chosen)-1,10000,dtype=int)]
    vertices=[];uv=[];faces=[];ranges=[]
    for index in chosen:
        source_indices=np.unique(mesh.faces[groups[index]].ravel())
        points=mesh.vertices[source_indices];center=points.mean(axis=0)
        _,singular,axes=np.linalg.svd(points-center,full_matrices=False)
        if singular[1]<1e-6:continue
        projected=(points-center)@axes[:2].T
        hull=ConvexHull(projected).vertices
        if len(hull)>8:hull=hull[np.linspace(0,len(hull)-1,8,dtype=int)]
        offset=len(vertices);vertices.extend(points[hull]);uv.extend(mesh.visual.uv[source_indices[hull]])
        for i in range(1,len(hull)-1):faces.append([offset,offset+i,offset+i+1])
        ranges.append((offset,len(vertices),center))
    result=trimesh.Trimesh(vertices=np.array(vertices),faces=np.array(faces),process=False)
    # Preserve canopy coverage: thinning whole leaves must not shrink each leaf
    # to a degenerate triangle, as unconstrained global decimation did.
    leaf_scale=min(1.7,max(1.,np.sqrt(mesh.area*.8/max(result.area,1e-9))))
    for start,end,center in ranges:result.vertices[start:end]=center+(result.vertices[start:end]-center)*leaf_scale
    material=mesh.visual.material.copy();material.doubleSided=True
    alpha=SOURCE/'textures/tree_small_02_leaves_alpha_1k.png'
    if alpha.exists():
        from PIL import Image
        colour=material.baseColorTexture.convert('RGBA');mask=Image.open(alpha).convert('L').resize(colour.size);colour.putalpha(mask)
        material.baseColorTexture=colour;material.alphaMode='MASK';material.alphaCutoff=.35
    result.visual=trimesh.visual.TextureVisuals(uv=np.array(uv),material=material)
    return result,{'leaves_retained':len(ranges),'leaf_scale':leaf_scale,'source_leaf_area':float(mesh.area),'lod_leaf_area':float(result.area)}


def main():
    scene=trimesh.load(SOURCE/'tree_small_02.gltf',force='scene');result=trimesh.Scene();summary=[]
    for node in scene.graph.nodes_geometry:
        transform,name=scene.graph[node];mesh=scene.geometry[name].copy();mesh.apply_transform(transform)
        kind=mesh.visual.material.name
        if 'leaves' in kind:small,details=foliage_lod(mesh)
        else:
            geometry=trimesh.Trimesh(mesh.vertices,mesh.faces,process=True)
            small=geometry.simplify_quadric_decimation(face_count=3500 if 'branches' in kind else 2000,aggression=10)
            _,nearest=cKDTree(mesh.vertices).query(small.vertices)
            small.visual=trimesh.visual.TextureVisuals(uv=mesh.visual.uv[nearest],material=mesh.visual.material.copy());details={}
        small.visual.material.doubleSided=True
        result.add_geometry(small,node_name=kind);summary.append({'part':kind,'source_faces':len(mesh.faces),'faces':len(small.faces),**details});print(summary[-1],flush=True)
    result.export(OUT)
    (ROOT/'outputs/tree_realism/preparation.json').write_text(json.dumps(summary,indent=2))
    manifest_path=OUT.parent/'manifest.json';manifest=json.loads(manifest_path.read_text())
    entry=next((e for e in manifest['assets'] if e['file']==OUT.name),None)
    if entry is None:
        entry={'file':OUT.name,'creator':'Rico Cilliers / Poly Haven','license':'CC0-1.0','style':'realistic','page':'https://polyhaven.com/a/tree_small_02','download':'https://api.polyhaven.com/files/tree_small_02'}
        manifest['assets'].append(entry)
    entry['sha256']=hashlib.sha256(OUT.read_bytes()).hexdigest();entry['triangles']=sum(x['faces'] for x in summary);entry['preparation']='Simplified bark meshes; whole-leaf canopy LOD with original leaf UVs, preserved area and alpha mask.'
    manifest_path.write_text(json.dumps(manifest,indent=2))
    license_path=OUT.parent/'LICENSE.txt'
    text=license_path.read_text() if license_path.exists() else ''
    if 'Poly Haven' not in text:
        license_path.write_text(text+'\nTree Small 02 by Rico Cilliers / Poly Haven, CC0 1.0. https://polyhaven.com/a/tree_small_02 https://polyhaven.com/license\nWeb LOD with retopologized whole leaves, original textures and alpha masks.\n')
if __name__=='__main__':main()
