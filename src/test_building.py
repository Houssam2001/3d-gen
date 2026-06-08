import numpy as np
import trimesh
import shapely.geometry as sg

def main():
    # Create a simple L-shaped building polygon
    poly = sg.Polygon([
        (0, 0),
        (10, 0),
        (10, 5),
        (5, 5),
        (5, 10),
        (0, 10)
    ])
    
    # Extrude the polygon
    height = 6.0
    mesh = trimesh.creation.extrude_polygon(poly, height)
    
    # We want to color roof faces differently from wall faces
    # In trimesh, face_colors can be assigned per face
    # Let's inspect mesh.faces and mesh.face_normals
    num_faces = len(mesh.faces)
    face_colors = np.zeros((num_faces, 4), dtype=np.uint8)
    
    # Curated colors:
    # Roof: Terracotta red/brown [165, 75, 60, 255] or Slate [65, 75, 85, 255]
    # Walls: Warm cream [235, 230, 215, 255]
    roof_color = [165, 75, 60, 255]
    wall_color = [235, 230, 215, 255]
    bottom_color = [50, 50, 50, 255]
    
    for idx, normal in enumerate(mesh.face_normals):
        if normal[2] > 0.8:
            # Roof face
            face_colors[idx] = roof_color
        elif normal[2] < -0.8:
            # Bottom face
            face_colors[idx] = bottom_color
        else:
            # Wall face
            face_colors[idx] = wall_color
            
    mesh.visual.face_colors = face_colors
    
    # Save to scene and export
    scene = trimesh.Scene(mesh)
    scene.export('outputs/test_building.glb')
    print("Successfully exported test_building.glb with colored roofs and walls!")

if __name__ == '__main__':
    main()
