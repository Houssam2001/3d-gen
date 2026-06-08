import json
import numpy as np
import trimesh
from PIL import Image
import shapely.geometry as sg

def main():
    # Load geo_context
    with open('outputs/geo_context.json') as f:
        geo = json.load(f)
    
    elev_data = geo.get('elevation_data')
    if not elev_data or 'results' not in elev_data:
        print("No elevation data found.")
        return
        
    results = elev_data['results']
    # Build 5x5 grid of elevations
    # In geo_context.json:
    # lats go from min_lat to max_lat
    # lons go from min_lon to max_lon
    # We want to map latitude/longitude to a grid. Let's find unique sorted lats and lons.
    lats = sorted(list(set(r['latitude'] for r in results)))
    lons = sorted(list(set(r['longitude'] for r in results)))
    
    print("Unique lats:", len(lats), lats)
    print("Unique lons:", len(lons), lons)
    
    # Create a 5x5 matrix
    Z = np.zeros((len(lats), len(lons)))
    for r in results:
        lat_idx = lats.index(r['latitude'])
        lon_idx = lons.index(r['longitude'])
        Z[lat_idx, lon_idx] = r['elevation']
        
    min_elev = np.min(Z)
    print("Min elevation:", min_elev)
    print("Max elevation:", np.max(Z))
    
    # We subtract min_elev to center around z=0
    Z_rel = Z - min_elev
    
    # Let's create a grid mesh in trimesh
    Nx, Ny = 20, 20
    x_m = np.linspace(-geo['area_width_m']/2, geo['area_width_m']/2, Nx)
    y_m = np.linspace(-geo['area_height_m']/2, geo['area_height_m']/2, Ny)
    
    vertices = []
    uvs = []
    
    # Helper to interpolate Z
    # grid coords: x corresponds to lons, y corresponds to lats
    # lons mapping: min_lon -> -width/2, max_lon -> width/2
    # lats mapping: min_lat -> -height/2, max_lat -> height/2
    def get_elev(x, y):
        # normalize x, y to [0, 1]
        u = (x + geo['area_width_m']/2) / geo['area_width_m']
        v = (y + geo['area_height_m']/2) / geo['area_height_m']
        u = np.clip(u, 0, 1)
        v = np.clip(v, 0, 1)
        
        px = u * 4
        py = v * 4
        x0 = int(np.floor(px))
        x1 = min(x0 + 1, 4)
        y0 = int(np.floor(py))
        y1 = min(y0 + 1, 4)
        
        dx = px - x0
        dy = py - y0
        
        # Bilinear interpolation
        z00 = Z_rel[y0, x0]
        z10 = Z_rel[y0, x1]
        z01 = Z_rel[y1, x0]
        z11 = Z_rel[y1, x1]
        
        val = z00 * (1 - dx) * (1 - dy) + z10 * dx * (1 - dy) + z01 * (1 - dx) * dy + z11 * dx * dy
        return val
        
    for i in range(Ny):
        for j in range(Nx):
            vx = x_m[j]
            vy = y_m[i]
            vz = get_elev(vx, vy)
            vertices.append([vx, vy, vz])
            # Texture UV coordinates (0 to 1)
            # image origin is top-left, WebGL/trimesh expects UV with (0,0) at bottom-left
            u_coord = j / (Nx - 1)
            v_coord = i / (Ny - 1)
            uvs.append([u_coord, v_coord])
            
    vertices = np.array(vertices)
    uvs = np.array(uvs)
    
    # Generate faces
    faces = []
    for i in range(Ny - 1):
        for j in range(Nx - 1):
            # 4 corners of cell
            v00 = i * Nx + j
            v10 = i * Nx + (j + 1)
            v01 = (i + 1) * Nx + j
            v11 = (i + 1) * Nx + (j + 1)
            
            # Triangle 1
            faces.append([v00, v10, v11])
            # Triangle 2
            faces.append([v00, v11, v01])
            
    faces = np.array(faces)
    
    # Create terrain mesh
    # Load texture
    tex_img = Image.open('examples/parnham_satellite.png')
    material = trimesh.visual.texture.SimpleMaterial(image=tex_img)
    visual = trimesh.visual.TextureVisuals(uv=uvs, material=material)
    
    terrain_mesh = trimesh.Trimesh(vertices=vertices, faces=faces, visual=visual)
    
    scene = trimesh.Scene()
    scene.add_geometry(terrain_mesh, node_name='terrain')
    
    # Let's save a test glb
    scene.export('outputs/test_terrain.glb')
    print("Exported test terrain to outputs/test_terrain.glb")

if __name__ == '__main__':
    main()
