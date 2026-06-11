import numpy as np
import trimesh

def triangulate_simple_polygon(vertices):
    """
    Triangulate a simple 2D polygon using ear clipping.
    vertices: list of (x, y) coordinates, no duplicate start/end.
    Returns list of 3-tuples of indices representing triangles.
    """
    n = len(vertices)
    if n < 3:
        return []
    
    # Ensure CCW order
    area = 0.0
    for i in range(n):
        x1, y1 = vertices[i]
        x2, y2 = vertices[(i+1)%n]
        area += x1 * y2 - x2 * y1
    if area < 0:
        vertices = vertices[::-1]
        reversed_indices = list(range(n-1, -1, -1))
    else:
        reversed_indices = list(range(n))
        
    indices = list(range(len(vertices)))
    triangles = []
    
    def is_convex(a, b, c):
        x1, y1 = vertices[a]
        x2, y2 = vertices[b]
        x3, y3 = vertices[c]
        return (x2 - x1) * (y3 - y2) - (y2 - y1) * (x3 - x2) >= 0
        
    def in_triangle(p, a, b, c):
        px, py = vertices[p]
        ax, ay = vertices[a]
        bx, by = vertices[b]
        cx, cy = vertices[c]
        
        v0x, v0y = cx - ax, cy - ay
        v1x, v1y = bx - ax, by - ay
        v2x, v2y = px - ax, py - ay
        
        dot00 = v0x * v0x + v0y * v0y
        dot01 = v0x * v1x + v0y * v1y
        dot02 = v0x * v2x + v0y * v2y
        dot11 = v1x * v1x + v1y * v1y
        dot12 = v1x * v2x + v1y * v2y
        
        denom = dot00 * dot11 - dot01 * dot01
        if abs(denom) < 1e-9:
            return False
            
        u = (dot11 * dot02 - dot01 * dot12) / denom
        v = (dot00 * dot12 - dot01 * dot02) / denom
        return (u >= 0) and (v >= 0) and (u + v <= 1)

    limit = 1000
    while len(indices) > 3 and limit > 0:
        limit -= 1
        ear_found = False
        for i in range(len(indices)):
            prev_idx = indices[i-1]
            curr_idx = indices[i]
            next_idx = indices[(i+1)%len(indices)]
            
            if is_convex(prev_idx, curr_idx, next_idx):
                any_inside = False
                for p in indices:
                    if p in (prev_idx, curr_idx, next_idx):
                        continue
                    if in_triangle(p, prev_idx, curr_idx, next_idx):
                        any_inside = True
                        break
                if not any_inside:
                    triangles.append((prev_idx, curr_idx, next_idx))
                    indices.pop(i)
                    ear_found = True
                    break
        if not ear_found:
            break
            
    if len(indices) == 3:
        triangles.append((indices[0], indices[1], indices[2]))
        
    final_triangles = []
    for t in triangles:
        final_triangles.append((reversed_indices[t[0]], reversed_indices[t[1]], reversed_indices[t[2]]))
    return final_triangles

def extrude_polygon_custom(vertices_2d, height):
    n = len(vertices_2d)
    triangles_2d = triangulate_simple_polygon(vertices_2d)
    
    vertices_3d = []
    for x, y in vertices_2d:
        vertices_3d.append([x, y, 0.0])
    for x, y in vertices_2d:
        vertices_3d.append([x, y, height])
        
    faces = []
    for a, b, c in triangles_2d:
        faces.append([c, b, a])
    for a, b, c in triangles_2d:
        faces.append([a + n, b + n, c + n])
    for i in range(n):
        next_i = (i + 1) % n
        faces.append([i, next_i, next_i + n])
        faces.append([i, next_i + n, i + n])
        
    mesh = trimesh.Trimesh(vertices=np.array(vertices_3d), faces=np.array(faces))
    return mesh

def main():
    poly_pts = [
        [0.0, 0.0],
        [10.0, 0.0],
        [10.0, 5.0],
        [5.0, 5.0],
        [5.0, 10.0],
        [0.0, 10.0]
    ]
    
    height = 6.0
    mesh = extrude_polygon_custom(poly_pts, height)
    
    num_faces = len(mesh.faces)
    face_colors = np.zeros((num_faces, 4), dtype=np.uint8)
    
    roof_color = [165, 75, 60, 255]
    wall_color = [235, 230, 215, 255]
    bottom_color = [50, 50, 50, 255]
    
    for idx, normal in enumerate(mesh.face_normals):
        if normal[2] > 0.8:
            face_colors[idx] = roof_color
        elif normal[2] < -0.8:
            face_colors[idx] = bottom_color
        else:
            face_colors[idx] = wall_color
            
    mesh.visual.face_colors = face_colors
    
    scene = trimesh.Scene(mesh)
    scene.export('outputs/test_building.glb')
    print("Successfully exported test_building.glb with custom extrusion!")

if __name__ == '__main__':
    main()
