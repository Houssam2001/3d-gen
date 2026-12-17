"""Reference-informed, explicitly approximate architectural detail layers."""
from pathlib import Path
import math
import numpy as np
from PIL import Image,ImageDraw
import trimesh
from scipy.spatial import cKDTree
from shapely.geometry import Polygon,Point,box
from shapely.geometry.polygon import orient


def material_texture(rgb,kind,size=512):
    rng=np.random.default_rng(23);base=np.array(rgb,dtype=float)
    array=np.clip(base+rng.normal(0,1.8,(size,size,1)),0,255).astype(np.uint8)
    image=Image.fromarray(array);draw=ImageDraw.Draw(image)
    tile_w,tile_h=(64,32) if kind=='roof' else (64,24)
    for row,y in enumerate(range(0,size,tile_h)):
        offset=(tile_w//2)*(row%2)
        for x in range(-tile_w,size,tile_w):
            shift=int(rng.integers(-9,10));color=tuple(np.clip(base+shift,0,255).astype(int))
            draw.rectangle((x+offset,y,x+offset+tile_w-1,y+tile_h-1),fill=color)
        line=tuple(np.clip(base+(-24 if kind=='roof' else 28),0,255).astype(int))
        draw.line((0,y,size,y),fill=line,width=1)
        for x in range(-tile_w,size,tile_w):draw.line((x+offset,y,x+offset,y+tile_h),fill=line,width=1)
    return image


def textured_mesh(vertices,faces,texture,uv,roughness,*,smooth_roof=False,crease_angle=20):
    mesh=trimesh.Trimesh(vertices=vertices,faces=faces,process=False)
    mesh.visual=trimesh.visual.TextureVisuals(uv=uv,material=trimesh.visual.material.PBRMaterial(
        baseColorTexture=texture,metallicFactor=0,roughnessFactor=roughness,doubleSided=True))
    if smooth_roof:
        mesh.merge_vertices(merge_norm=True)
        mesh=trimesh.graph.smooth_shade(mesh,angle=np.radians(crease_angle),facet_minarea=None if crease_angle>20 else 10)
        _=mesh.vertex_normals  # Export normals rather than leaving the viewer to guess them.
    return mesh


def architecture_meshes(obj,measured,datum,profile,output_dir,center_wgs84,*,roof_reference=None):
    cfg=profile['buildings'].get(obj.get('details',{}).get('osm_id') or obj['object_id'])
    if not cfg:return None
    roof=measured['roof_vertices'].copy();roof[:,2]-=datum
    wall=measured['wall_vertices'].copy();wall[:,2]-=datum
    # Continuous perimeter UVs prevent one-metre wall strips from restarting
    # the masonry pattern at every source quad.
    uv=np.zeros((len(wall),2));perimeter_distance=0.;previous_end=None
    for i in range(0,len(wall),4):
        segment=wall[i:i+4]
        if previous_end is not None and np.linalg.norm(segment[0,:2]-previous_end)>1e-4:
            perimeter_distance=0.
        length=np.linalg.norm(segment[1,:2]-segment[0,:2])
        u0=perimeter_distance/3.2;u1=(perimeter_distance+length)/3.2
        uv[i:i+4]=[[u0,segment[0,2]/1.2],[u1,segment[1,2]/1.2],
                   [u1,segment[2,2]/1.2],[u0,segment[3,2]/1.2]]
        perimeter_distance+=length;previous_end=segment[1,:2]
    textures={kind:material_texture(cfg['roof_rgb'] if kind=='roof' else cfg['wall_rgb'],kind) for kind in ('roof','wall')}
    for kind,image in textures.items():image.save(Path(output_dir)/(obj['object_id']+'_'+kind+'_material.png'))
    from roof_textures import observed_roof_texture
    observed=observed_roof_texture(roof,roof_reference,obj['details']['architectural_area_m'])
    roof_image,roof_uv=textures['roof'],roof[:,:2]/[3.2,2.64]
    if observed:
        roof_image,roof_uv,evidence=observed
        roof_image.save(Path(output_dir)/(obj['object_id']+'_roof_observed.png'))
        obj['details']['roof_appearance']=evidence
    else:
        obj['details']['roof_appearance']={'source':'procedural material fallback','appearance_only':True}
    result=[('roof',textured_mesh(roof,measured['roof_faces'],roof_image,roof_uv,1.0,smooth_roof=True,crease_angle=40 if obj['details'].get('roof_fit',{}).get('method')=='supported_local_surface_for_complex_roof' else 20)),
            ('wall',textured_mesh(wall,measured['wall_faces'],textures['wall'],uv,.95))]
    quads=wall.reshape(-1,4,3);tree=cKDTree(quads[:,0,:2]);roof_tree=cKDTree(roof[:,:2]);trim=[];glass=[];slate=[];chimneys=[]
    counts={'windows':0,'cornice_segments':0,'dormers':0,'chimneys':0,'pediments':0,'source_roof_projections':0}
    trimcolor=[*cfg['trim_rgb'],255];slatecolor=[*cfg['roof_rgb'],255]
    def beam(center,size,angle,color,collection=trim):
        mesh=trimesh.creation.box(extents=np.maximum(size,.015));mesh.apply_transform(trimesh.transformations.rotation_matrix(angle,[0,0,1]));mesh.apply_translation(center);mesh.visual.face_colors=color;collection.append(mesh)
    def levels(point):
        _,i=tree.query(point);return float(quads[i,0,2]),float(quads[i,3,2])
    def triangle(points,color,collection=trim):
        mesh=trimesh.Trimesh(vertices=points,faces=[[0,1,2],[2,1,0]],process=False);mesh.visual.face_colors=color;collection.append(mesh)
    # Recover original building rings from wall quad edge chain; holes are
    # represented as separate directed rings by the source mesher.
    coords=np.array(obj['contour_px']);w,h=obj['details']['architectural_image_size']
    width,height=obj['details']['architectural_area_m']
    exterior=np.column_stack([(coords[:,0]/w-.5)*width,(.5-coords[:,1]/h)*height])
    holes=[[( (x/w-.5)*width,(.5-y/h)*height) for x,y in ring] for ring in obj['details'].get('footprint_holes_px',[])]
    polygon=orient(Polygon(exterior,holes),sign=1)
    floor_datum=float(np.median(quads[:,0,2]))
    perimeter=sum(r.length for r in [polygon.exterior,*polygon.interiors])
    representative_height=float(np.median(quads[:,3,2])-floor_datum)
    source_levels=obj.get('details',{}).get('building_levels')
    try:source_levels=int(float(source_levels))
    except (ValueError,TypeError):source_levels=0
    storey_height=representative_height/source_levels if 1<=source_levels<=150 else 3.6
    storey_height=float(np.clip(storey_height,2.7,5.0))
    floor_count=max(1,min(40,int(representative_height/storey_height)))
    # Share the budget around the perimeter instead of exhausting it on the
    # first facade, leaving later elevations entirely blank.
    spacing=max(cfg['window_spacing_m'],perimeter*floor_count/max(cfg.get('max_windows',1000),1))
    edges=[]
    for ring in [polygon.exterior,*polygon.interiors]:
        for a,b in zip(list(ring.coords),list(ring.coords)[1:]):
            a=np.asarray(a);b=np.asarray(b);length=np.linalg.norm(b-a)
            if length<2.5:continue
            tangent=(b-a)/length;normal=np.array([tangent[1],-tangent[0]]);angle=math.atan2(tangent[1],tangent[0]);edges.append((a,b,length,tangent,normal,angle))
            samples=np.array([a+(b-a)*f for f in np.linspace(.08,.92,max(3,int(length/2)))])
            edge_eave=float(np.percentile([levels(point)[1] for point in samples],15))
            slots=max(1,int(length/spacing));step=length/slots
            for slot in range(slots):
                point=a+tangent*step*(slot+.5);base,top=levels(point);height_here=top-base
                floor_centers=[2.0,6.0] if cfg['style']=='house' and height_here>7.5 else ([1.55,4.4] if height_here>5.7 else [1.55])
                if cfg['style']=='generic':
                    floor_centers=np.arange(storey_height*.52,min(edge_eave-floor_datum-.5,145),storey_height)
                if cfg.get('heritage_house') and not 1<=source_levels<=150:
                    storey_span=max(3,edge_eave-floor_datum)
                    floor_centers=np.array([.075,.31,.60,.83])*storey_span
                for row_index,level in enumerate(floor_centers):
                    if counts['windows']>=cfg.get('max_windows',1000):break
                    win_h=2.15 if cfg['style']=='house' and height_here>7.5 else 1.55
                    z=(floor_datum if cfg['style']=='generic' else base)+level
                    if cfg.get('heritage_house') and not 1<=source_levels<=150:win_h=1.0 if row_index==0 else (1.35 if row_index==3 else 2.3)
                    if z+win_h/2+.45>min(top,edge_eave) or z-win_h/2<base+.3:continue
                    win_w=min(1.35,step*.53);center=point+normal*.055
                    beam([*center,z],[win_w,.025,win_h],angle,[40,58,66,255],glass)
                    for offset in [-win_w/2-.06,win_w/2+.06]:beam([*(point+tangent*offset+normal*.10),z],[.13,.18,win_h+.22],angle,trimcolor)
                    for offset in [-win_h/2-.06,win_h/2+.06]:beam([*(point+normal*.10),z+offset],[win_w+.24,.20,.13],angle,trimcolor)
                    beam([*(point+normal*.125),z],[.04,.06,win_h],angle,[225,224,209,255])
                    for off in [-win_h/6,win_h/6]:beam([*(point+normal*.13),z+off],[win_w,.05,.035],angle,[225,224,209,255])
                    beam([*(point+normal*.17),z-win_h/2-.16],[win_w+.38,.35,.14],angle,trimcolor)
                    counts['windows']+=1
                # Plinth and stepped cornice at local eaves, with a floor band.
                cornice=edge_eave-.30 if cfg['style']=='generic' else base+min(edge_eave-base-.3,9.1 if cfg['style']=='house' else 6.3)
                if cornice>base+2:
                    for dz,depth in [(0,.23),(.14,.32),(.27,.42)]:beam([*(point+normal*.08),cornice+dz],[step+.02,depth,.12],angle,trimcolor)
                    counts['cornice_segments']+=1
                beam([*(point+normal*.05),base+.24],[step+.02,.17,.30],angle,trimcolor)
                if height_here>7.5:beam([*(point+normal*.07),floor_datum+storey_height],[step+.02,.16,.14],angle,trimcolor)
            # Restrained corner pilasters, rather than columns on every wall.
            for endpoint in [a+tangent*.25,b-tangent*.25]:
                base,top=levels(endpoint);height_here=top-base
                if height_here<7:continue
                ph=min(height_here-.7,8.3)
                if cfg['style']=='generic' and height_here>18:continue
                beam([*(endpoint+normal*.08),base+ph/2],[.5,.23,ph],angle,trimcolor)
                beam([*(endpoint+normal*.1),base+ph],[.72,.34,.28],angle,trimcolor)
    # Central south-front pediment and dark entrance, reference-based placement.
    if cfg['style']=='house':
        target=np.asarray(cfg['front_midpoint_scene_m'],float)
        ref_lat,ref_lon=profile['reference_center_wgs84'];lat,lon=center_wgs84
        target+=np.array([(ref_lon-lon)*111320*math.cos(math.radians(lat)),(ref_lat-lat)*111320])
        edge=min(edges,key=lambda e:np.linalg.norm((e[0]+e[1])/2-target))
        a,b,L,t,n,angle=edge;mid=(a+b)/2;base,top=levels(mid);z=base+min(8.9,top-base-1.7);half=L*.46
        triangle([[*(mid-t*half+n*.24),z],[*(mid+t*half+n*.24),z],[*(mid+n*.24),z+1.8]],trimcolor)
        for sign in (-1,1):
            start=mid+t*sign*half;end=mid;start3=np.array([*start,z]);end3=np.array([*end,z+1.8]);direction=end3-start3
            mesh=trimesh.creation.cylinder(radius=.12,segment=[start3+np.array([*n*.25,0]),end3+np.array([*n*.25,0])],sections=6);mesh.visual.face_colors=trimcolor;trim.append(mesh)
        beam([*(mid+n*.16),base+1.4],[1.55,.06,2.8],angle,[61,65,60,255],glass);counts['pediments']=1
    from building_structure import projection_meshes
    for feature in obj.get('details',{}).get('roof_projections',[]):
        for name,mesh in projection_meshes(feature,datum,trimcolor,slatecolor):
            (slate if name.endswith('cap') else trim).append(mesh)
        counts['source_roof_projections']+=1

    # Candidate roof extras are authored approximations, never height evidence.
    candidates=[];chimney_points=[]
    for a,b,L,t,n,angle in edges:
        if cfg['style']!='house' or L<12:continue
        for f in np.linspace(.18,.82,max(2,int(L/7))):
            q=a+(b-a)*f-n*2.0
            if not polygon.contains(Point(q).buffer(1.1)):continue
            z=float(roof[roof_tree.query(q)[1],2]);base,_=levels(q)
            if z-base<8:continue
            if any(np.linalg.norm(q-other)<5 for other in candidates):continue
            candidates.append(q)
            if counts['dormers']>=cfg['max_dormers']:continue
            beam([*q,z+.15],[1.6,1.3,1.2],angle,trimcolor)
            face=q+n*.68
            beam([*face,z+.22],[.9,.04,.8],angle,[40,58,66,255],glass)
            triangle([[*(face-t*.95),z+.75],[*(face+t*.95),z+.75],[*face,z+1.30]],trimcolor)
            beam([*q,z+.8],[2.,1.7,.15],angle,slatecolor,slate)
            counts['dormers']+=1
    # Choose separated high roof points contained well inside the footprint.
    for i in np.argsort(roof[:,2])[::-1]:
        if counts['chimneys']>=cfg['max_chimneys']:break
        q=roof[i,:2];z=roof[i,2]
        if not polygon.contains(Point(q).buffer(2)):continue
        if any(np.linalg.norm(q-other)<7 for other in chimney_points):continue
        chimney_points.append(q)
        beam([*q,z+.65],[.85,1.0,1.3],0,trimcolor,chimneys)
        beam([*q,z+1.35],[1.05,1.2,.20],0,trimcolor,chimneys)
        for off in [-.24,.24]:
            pot=trimesh.creation.cylinder(radius=.12,height=.4,sections=8);pot.apply_translation([q[0]+off,q[1],z+1.62]);pot.visual.face_colors=[140,129,109,255];chimneys.append(pot)
        counts['chimneys']+=1
    for name,parts in [('stone_trim',trim),('sash_glazing',glass),('roof_flashing',slate),('chimney_details',chimneys)]:
        if not parts:continue
        mesh=trimesh.util.concatenate(parts)
        if name=='sash_glazing':
            mesh.visual=trimesh.visual.ColorVisuals(mesh=mesh,face_colors=[43,59,66,255])
        result.append((name,mesh))
    # Cut visual ornaments at the scene boundary so partial buildings never
    # enlarge the requested reconstruction extent.
    for _,mesh in result:
        inside=(np.abs(mesh.vertices[:,0])<=width/2+1e-5)&(np.abs(mesh.vertices[:,1])<=height/2+1e-5)
        if not inside.all():
            mesh.update_faces(inside[mesh.faces].all(axis=1))
            mesh.remove_unreferenced_vertices()
    return result,counts
