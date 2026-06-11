import json
import numpy as np
import trimesh
from PIL import Image

def main():
    # Load geo_context
    with open('outputs/geo_context.json') as f:
        geo = json.load(f)
    
    elev_data = geo.get('elevation_data')
    if not elev_data or 'results' not in elev_data:
        print("No elevation data found.")
        return
        
    results = elev_data['results']
    lats = sorted(list(set(r['latitude'] for r in results)))
    lons = sorted(list(set(r['longitude'] for r in results)))
    
    Z = np.zeros((len(lats), len(lons)))
    for r in results:
        lat_idx = lats.index(r['latitude'])
        lon_idx = lons.index(r['longitude'])
        Z[lat_idx, lon_idx] = r['elevation']
        
    min_elev = np.min(Z)
    Z_rel = Z - min_elev
    
    Nx, Ny = 20, 20
    width_m = geo['area_width_m']
    height_m = geo['area_height_m']
    
    x_m = np.linspace(-width_m/2, width_m/2, Nx)
    y_m = np.linspace(-height_m/2, height_m/2, Ny)
    
    def get_elev(x, y):
        u = (x + width_m/2) / width_m
        v = (y + height_m/2) / height_m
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
        
        z00 = Z_rel[y0, x0]
        z10 = Z_rel[y0, x1]
        z01 = Z_rel[y1, x0]
        z11 = Z_rel[y1, x1]
        
        return z00 * (1 - dx) * (1 - dy) + z10 * dx * (1 - dy) + z01 * (1 - dx) * dy + z11 * dx * dy

    # 1. Build top surface vertices and faces
    top_vertices = []
    top_uvs = []
    
    for i in range(Ny):
        for j in range(Nx):
            vx = x_m[j]
            vy = y_m[i]
            vz = get_elev(vx, vy)
            top_vertices.append([vx, vy, vz])
            top_uvs.append([j / (Nx - 1), i / (Ny - 1)])
            
    top_vertices = np.array(top_vertices)
    top_uvs = np.array(top_uvs)
    
    top_faces = []
    for i in range(Ny - 1):
        for j in range(Nx - 1):
            v00 = i * Nx + j
            v10 = i * Nx + (j + 1)
            v01 = (i + 1) * Nx + j
            v11 = (i + 1) * Nx + (j + 1)
            top_faces.append([v00, v10, v11])
            top_faces.append([v00, v11, v01])
    top_faces = np.array(top_faces)
    
    tex_img = Image.open('examples/parnham_satellite.png')
    material = trimesh.visual.texture.SimpleMaterial(image=tex_img)
    visual = trimesh.visual.TextureVisuals(uv=top_uvs, material=material)
    terrain_top = trimesh.Trimesh(vertices=top_vertices, faces=top_faces, visual=visual)
    
    # 2. Build base (side walls and bottom)
    # Trace top boundary vertices in CCW/CW loop
    boundary_indices = []
    # Bottom edge: i=0, j from 0 to Nx-1
    for j in range(Nx):
        boundary_indices.append(0 * Nx + j)
    # Right edge: j=Nx-1, i from 1 to Ny-1
    for i in range(1, Ny):
        boundary_indices.append(i * Nx + (Nx - 1))
    # Top edge: i=Ny-1, j from Nx-2 down to 0
    for j in range(Nx - 2, -1, -1):
        boundary_indices.append((Ny - 1) * Nx + j)
    # Left edge: j=0, i from Ny-2 down to 1
    for i in range(Ny - 2, 0, -1):
        boundary_indices.append(i * Nx + 0)
        
    z_base = -15.0  # Safe base height below min terrain (which is 0)
    
    base_vertices = []
    base_faces = []
    
    # We will construct a mesh containing the side walls and bottom cap
    # For side walls:
    # We copy top boundary vertices and add corresponding base vertices
    # Let's map indices:
    # boundary vertices will be indices 0 to K-1
    # base vertices will be indices K to 2K-1
    K = len(boundary_indices)
    for idx in boundary_indices:
        base_vertices.append(top_vertices[idx])
    for idx in boundary_indices:
        v = top_vertices[idx]
        base_vertices.append([v[0], v[1], z_base])
        
    for k in range(K):
        next_k = (k + 1) % K
        v0 = k
        v1 = next_k
        v2 = next_k + K
        v3 = k + K
        # Triangle 1
        base_faces.append([v0, v2, v1])
        # Triangle 2
        base_faces.append([v0, v3, v2])
        
    # Add bottom cap vertices
    # Let's append the 4 corners of the bottom cap
    num_existing = len(base_vertices)
    base_vertices.append([-width_m/2, -height_m/2, z_base])
    base_vertices.append([width_m/2, -height_m/2, z_base])
    base_vertices.append([width_m/2, height_m/2, z_base])
    base_vertices.append([-width_m/2, height_m/2, z_base])
    
    # Bottom cap faces (pointing down)
    base_faces.append([num_existing + 0, num_existing + 2, num_existing + 1])
    base_faces.append([num_existing + 0, num_existing + 3, num_existing + 2])
    
    base_vertices = np.array(base_vertices)
    base_faces = np.array(base_faces)
    
    # Create the solid base mesh with a dark charcoal color
    base_color = [45, 45, 48, 255]
    terrain_base = trimesh.Trimesh(vertices=base_vertices, faces=base_faces)
    terrain_base.visual.face_colors = [base_color] * len(terrain_base.faces)
    
    # Assemble scene
    scene = trimesh.Scene()
    scene.add_geometry(terrain_top, node_name='terrain_top')
    scene.add_geometry(terrain_base, node_name='terrain_base')
    
    scene.export('outputs/test_terrain_solid.glb')
    print("Exported solid terrain block to outputs/test_terrain_solid.glb")

if __name__ == '__main__':
    main()
