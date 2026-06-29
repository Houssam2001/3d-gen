from pathlib import Path
import json
import math
import html
import numpy as np
import trimesh
from PIL import Image
from utils import ensure_dir, save_json
from hunyuan3d_client import Hunyuan3DClient


def get_building_color(img_path, bbox_px, default_color=[165, 75, 60, 255]):
    """
    Sample the dominant color from the CENTER 40% of the building bbox
    to avoid edge contamination from grass/shadow/road pixels.
    Uses a simple k-means (2 clusters) to find the dominant cluster.
    """
    try:
        img = Image.open(img_path).convert('RGB')
        x, y, w, h = bbox_px

        # Crop the center 40% of the building
        inset_x = int(w * 0.30)
        inset_y = int(h * 0.30)
        ix = max(0, x + inset_x)
        iy = max(0, y + inset_y)
        iw = max(1, w - 2 * inset_x)
        ih = max(1, h - 2 * inset_y)

        crop = img.crop((ix, iy, ix + iw, iy + ih))
        pixels = np.array(crop).reshape(-1, 3).astype(np.float32)

        if len(pixels) < 4:
            avg = pixels.mean(axis=0)
            return [int(avg[0]), int(avg[1]), int(avg[2]), 255]

        # Simple 2-cluster k-means to find dominant color
        # (avoids scipy dependency — manual implementation)
        # Pick two initial centroids: darkest and lightest
        brightness = pixels.sum(axis=1)
        c1 = pixels[np.argmin(brightness)].copy()
        c2 = pixels[np.argmax(brightness)].copy()

        for _ in range(8):
            d1 = np.sum((pixels - c1) ** 2, axis=1)
            d2 = np.sum((pixels - c2) ** 2, axis=1)
            mask1 = d1 < d2
            mask2 = ~mask1
            if mask1.sum() > 0:
                c1 = pixels[mask1].mean(axis=0)
            if mask2.sum() > 0:
                c2 = pixels[mask2].mean(axis=0)

        # Pick the larger cluster as the dominant color
        d1 = np.sum((pixels - c1) ** 2, axis=1)
        d2 = np.sum((pixels - c2) ** 2, axis=1)
        count1 = (d1 < d2).sum()
        count2 = (d2 <= d1).sum()

        dominant = c1 if count1 >= count2 else c2

        # Darken slightly for more realistic roof appearance
        r = int(max(0, min(255, dominant[0] * 0.92)))
        g = int(max(0, min(255, dominant[1] * 0.90)))
        b = int(max(0, min(255, dominant[2] * 0.88)))

        return [r, g, b, 255]
    except Exception:
        return default_color


def get_wall_color_from_roof(roof_color):
    """
    Derive wall color from roof color — warmer roofs get warmer walls,
    cooler roofs get cooler walls. Adds per-building variation.
    """
    r, g, b, a = roof_color
    # Walls are generally lighter and less saturated than roofs
    avg = (r + g + b) / 3.0
    # Blend towards warm cream but keep some roof influence
    wall_r = int(min(255, 200 + (r - avg) * 0.15))
    wall_g = int(min(255, 195 + (g - avg) * 0.12))
    wall_b = int(min(255, 185 + (b - avg) * 0.10))
    return [max(160, wall_r), max(155, wall_g), max(145, wall_b), 255]


def color_shift(color, amount):
    return [int(max(0, min(255, c + amount))) if i < 3 else c for i, c in enumerate(color)]


def polygon_signed_area(vertices):
    if len(vertices) < 3:
        return 0.0
    area = 0.0
    for i, (x1, y1) in enumerate(vertices):
        x2, y2 = vertices[(i + 1) % len(vertices)]
        area += x1 * y2 - x2 * y1
    return area * 0.5


def footprint_rectangularity(vertices):
    if len(vertices) < 3:
        return 0.0
    xs = [v[0] for v in vertices]
    ys = [v[1] for v in vertices]
    bbox_area = max((max(xs) - min(xs)) * (max(ys) - min(ys)), 1e-9)
    return min(1.0, abs(polygon_signed_area(vertices)) / bbox_area)


def should_use_gabled_roof(vertices, footprint_area_m2):
    if footprint_area_m2 > 320:
        return False
    if len(vertices) <= 4:
        return True
    return len(vertices) <= 6 and footprint_rectangularity(vertices) > 0.72


def make_box(center, size, color):
    cx, cy, cz = center
    sx, sy, sz = size
    x1, x2 = cx - sx / 2.0, cx + sx / 2.0
    y1, y2 = cy - sy / 2.0, cy + sy / 2.0
    z1, z2 = cz - sz / 2.0, cz + sz / 2.0
    verts = np.array([
        [x1, y1, z1], [x2, y1, z1], [x2, y2, z1], [x1, y2, z1],
        [x1, y1, z2], [x2, y1, z2], [x2, y2, z2], [x1, y2, z2],
    ], dtype=np.float64)
    faces = np.array([
        [0, 1, 2], [0, 2, 3],
        [4, 6, 5], [4, 7, 6],
        [0, 4, 5], [0, 5, 1],
        [2, 6, 7], [2, 7, 3],
        [0, 3, 7], [0, 7, 4],
        [1, 5, 6], [1, 6, 2],
    ])
    mesh = trimesh.Trimesh(vertices=verts, faces=faces)
    mesh.visual.face_colors = [color] * len(mesh.faces)
    return mesh


def make_wall_panel(p0, p1, outward, z_bottom, z_top, inset_a, inset_b, color):
    edge = np.array([p1[0] - p0[0], p1[1] - p0[1]], dtype=np.float64)
    edge_len = float(np.linalg.norm(edge))
    if edge_len <= 0.01:
        return None
    u = edge / edge_len
    n = np.array(outward, dtype=np.float64)
    base = np.array([p0[0], p0[1]], dtype=np.float64)
    a = base + u * inset_a + n * 0.08
    b = base + u * inset_b + n * 0.08
    verts = np.array([
        [a[0], a[1], z_bottom],
        [b[0], b[1], z_bottom],
        [b[0], b[1], z_top],
        [a[0], a[1], z_top],
    ], dtype=np.float64)
    mesh = trimesh.Trimesh(vertices=verts, faces=np.array([[0, 1, 2], [0, 2, 3]]))
    mesh.visual.face_colors = [color] * len(mesh.faces)
    return mesh


def create_facade_detail_meshes(vertices_2d, base_z, wall_height, footprint_area_m2, wall_color):
    meshes = []
    if len(vertices_2d) < 3 or wall_height < 3.0:
        return meshes

    area_sign = polygon_signed_area(vertices_2d)
    window_color = [42, 64, 82, 245]
    door_color = color_shift(wall_color, -55)
    sill_color = color_shift(wall_color, -25)

    door_added = False
    max_windows = 72 if footprint_area_m2 > 400 else 36
    window_count = 0

    for i in range(len(vertices_2d)):
        p0 = vertices_2d[i]
        p1 = vertices_2d[(i + 1) % len(vertices_2d)]
        dx = p1[0] - p0[0]
        dy = p1[1] - p0[1]
        edge_len = math.sqrt(dx * dx + dy * dy)
        if edge_len < 4.0:
            continue

        if area_sign >= 0:
            outward = [dy / edge_len, -dx / edge_len]
        else:
            outward = [-dy / edge_len, dx / edge_len]

        floors = max(1, min(5, int(wall_height // 3.0)))
        per_floor = max(1, min(8, int(edge_len // 5.0)))
        margin = min(2.0, edge_len * 0.16)
        available = max(0.1, edge_len - margin * 2.0)
        cell = available / per_floor
        win_w = min(1.6, max(0.8, cell * 0.45))
        win_h = 1.05

        if not door_added and edge_len >= 5.5:
            door_w = min(1.6, edge_len * 0.18)
            mid = edge_len * 0.5
            door = make_wall_panel(
                p0, p1, outward, base_z + 0.05, base_z + min(2.4, wall_height * 0.45),
                mid - door_w / 2.0, mid + door_w / 2.0, door_color
            )
            if door is not None:
                meshes.append(door)
                door_added = True

        for floor_idx in range(floors):
            z_mid = base_z + 2.0 + floor_idx * 2.8
            if z_mid + win_h / 2.0 > base_z + wall_height - 0.35:
                continue
            for slot in range(per_floor):
                if window_count >= max_windows:
                    return meshes
                slot_mid = margin + cell * (slot + 0.5)
                a = slot_mid - win_w / 2.0
                b = slot_mid + win_w / 2.0
                if b > edge_len - margin:
                    continue
                panel = make_wall_panel(
                    p0, p1, outward, z_mid - win_h / 2.0, z_mid + win_h / 2.0,
                    a, b, window_color
                )
                if panel is not None:
                    meshes.append(panel)
                    window_count += 1
                    if footprint_area_m2 > 250:
                        sill = make_wall_panel(
                            p0, p1, outward, z_mid - win_h / 2.0 - 0.12, z_mid - win_h / 2.0,
                            a - 0.08, b + 0.08, sill_color
                        )
                        if sill is not None:
                            meshes.append(sill)
    return meshes


def create_roof_detail_meshes(vertices_2d, base_z, roof_z, footprint_area_m2, roof_color):
    meshes = []
    if len(vertices_2d) < 3:
        return meshes
    xs = [v[0] for v in vertices_2d]
    ys = [v[1] for v in vertices_2d]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    bw = max_x - min_x
    bh = max_y - min_y
    cx = (min_x + max_x) / 2.0
    cy = (min_y + max_y) / 2.0
    detail_color = color_shift(roof_color, -35)

    if footprint_area_m2 > 500:
        unit_count = max(1, min(6, int(footprint_area_m2 // 550)))
        for idx in range(unit_count):
            offset = (idx - (unit_count - 1) / 2.0) * min(max(bw, bh) * 0.18, 8.0)
            if bw >= bh:
                center = (cx + offset, cy, base_z + roof_z + 0.35)
                size = (min(4.0, bw * 0.11), min(2.6, bh * 0.18), 0.7)
            else:
                center = (cx, cy + offset, base_z + roof_z + 0.35)
                size = (min(2.6, bw * 0.18), min(4.0, bh * 0.11), 0.7)
            meshes.append(make_box(center, size, detail_color))
    else:
        chimney = make_box(
            (cx + bw * 0.18, cy + bh * 0.12, base_z + roof_z + 0.55),
            (max(0.6, min(1.0, bw * 0.08)), max(0.6, min(1.0, bh * 0.08)), 1.1),
            [110, 72, 58, 255]
        )
        meshes.append(chimney)
    return meshes


def triangulate_simple_polygon(vertices):
    """
    Triangulate a simple 2D polygon using ear clipping.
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


def extrude_polygon_split(vertices_2d, height):
    """
    Extrude a 2D polygon into separate roof and wall meshes.
    This guarantees that GLTF/GLB exporters render colors correctly with no bleeding.
    """
    n = len(vertices_2d)
    triangles_2d = triangulate_simple_polygon(vertices_2d)

    if not triangles_2d:
        # Fallback to bounding box rectangle
        xs = [v[0] for v in vertices_2d]
        ys = [v[1] for v in vertices_2d]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        w2 = (max_x - min_x) / 2.0
        l2 = (max_y - min_y) / 2.0
        cx = (min_x + max_x) / 2.0
        cy = (min_y + max_y) / 2.0
        vertices_2d = [
            [cx - w2, cy - l2],
            [cx + w2, cy - l2],
            [cx + w2, cy + l2],
            [cx - w2, cy + l2]
        ]
        n = 4
        triangles_2d = [[0, 1, 2], [0, 2, 3]]

    # Roof mesh (top surface)
    roof_vertices = np.array([[x, y, height] for x, y in vertices_2d])
    roof_faces = np.array(triangles_2d)
    roof_mesh = trimesh.Trimesh(vertices=roof_vertices, faces=roof_faces)

    # Walls mesh (side panels)
    wall_vertices = []
    wall_faces = []
    for i in range(n):
        next_i = (i + 1) % n
        v0 = [vertices_2d[i][0], vertices_2d[i][1], 0.0]
        v1 = [vertices_2d[next_i][0], vertices_2d[next_i][1], 0.0]
        v2 = [vertices_2d[next_i][0], vertices_2d[next_i][1], height]
        v3 = [vertices_2d[i][0], vertices_2d[i][1], height]

        idx = len(wall_vertices)
        wall_vertices.extend([v0, v1, v2, v3])
        wall_faces.append([idx, idx + 1, idx + 2])
        wall_faces.append([idx, idx + 2, idx + 3])

    wall_mesh = trimesh.Trimesh(vertices=np.array(wall_vertices), faces=np.array(wall_faces))
    return roof_mesh, wall_mesh


def extrude_with_gabled_roof(vertices_2d, wall_height, ridge_height_extra):
    """
    Create a building with walls + a gabled (pitched) roof.
    The ridge runs along the longest axis of the bounding box.
    Returns: (roof_mesh, wall_mesh, gable_mesh)
    """
    n = len(vertices_2d)
    xs = [v[0] for v in vertices_2d]
    ys = [v[1] for v in vertices_2d]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    cx = (min_x + max_x) / 2.0
    cy = (min_y + max_y) / 2.0
    bw = max_x - min_x
    bh = max_y - min_y

    total_height = wall_height + ridge_height_extra

    # Build walls using flat extrusion up to wall_height
    _, wall_mesh = extrude_polygon_split(vertices_2d, wall_height)

    # Build gabled roof
    # Ridge runs along the longer axis
    if bw >= bh:
        # Ridge along X axis (east-west)
        ridge_start = [min_x, cy, total_height]
        ridge_end = [max_x, cy, total_height]
        # Four roof slope triangles
        roof_verts = [
            # Left eave (south side)
            [min_x, min_y, wall_height],  # 0: SW bottom
            [max_x, min_y, wall_height],  # 1: SE bottom
            # Ridge line
            [min_x, cy, total_height],    # 2: W ridge
            [max_x, cy, total_height],    # 3: E ridge
            # Right eave (north side)
            [min_x, max_y, wall_height],  # 4: NW bottom
            [max_x, max_y, wall_height],  # 5: NE bottom
        ]
        roof_faces = [
            # South slope
            [0, 1, 3], [0, 3, 2],
            # North slope
            [4, 2, 3], [4, 3, 5],
            # West gable triangle
            [0, 2, 4],
            # East gable triangle
            [1, 5, 3],
        ]
    else:
        # Ridge along Y axis (north-south)
        roof_verts = [
            [min_x, min_y, wall_height],  # 0: SW
            [min_x, max_y, wall_height],  # 1: NW
            [cx, min_y, total_height],    # 2: S ridge
            [cx, max_y, total_height],    # 3: N ridge
            [max_x, min_y, wall_height],  # 4: SE
            [max_x, max_y, wall_height],  # 5: NE
        ]
        roof_faces = [
            # West slope
            [0, 2, 3], [0, 3, 1],
            # East slope
            [4, 3, 2], [4, 5, 3],
            # South gable triangle
            [0, 4, 2],
            # North gable triangle
            [1, 3, 5],
        ]

    roof_mesh = trimesh.Trimesh(
        vertices=np.array(roof_verts, dtype=np.float64),
        faces=np.array(roof_faces)
    )

    # Create a flat top cap at wall_height level (to close the top of the walls under the roof)
    triangles_2d = triangulate_simple_polygon(vertices_2d)
    if triangles_2d:
        cap_verts = np.array([[x, y, wall_height] for x, y in vertices_2d])
        cap_faces = np.array(triangles_2d)
        cap_mesh = trimesh.Trimesh(vertices=cap_verts, faces=cap_faces)
    else:
        cap_mesh = None

    return roof_mesh, wall_mesh, cap_mesh


def create_ground_feature_mesh(mask, feature_type, area_width_m, area_height_m, img_h, img_w):
    """
    Convert a 2D mask (road/vegetation/water) into simplified 3D mesh patches.
    Uses connected components and bounding boxes for efficiency.
    """
    from skimage import measure as sk_measure

    mask_u8 = (mask.astype(np.uint8) * 255)

    # Downsample for performance
    import cv2
    scale = 4
    small = cv2.resize(mask_u8, (img_w // scale, img_h // scale), interpolation=cv2.INTER_NEAREST)
    small = cv2.morphologyEx(small, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))

    labels = sk_measure.label(small > 0)
    regions = sk_measure.regionprops(labels)

    meshes = []
    for region in regions:
        if region.area < 120:  # Skip small patches to reduce clutter
            continue

        minr, minc, maxr, maxc = region.bbox

        # Convert pixel coords back to meter coords
        x1 = (minc * scale / img_w - 0.5) * area_width_m
        x2 = (maxc * scale / img_w - 0.5) * area_width_m
        y1 = (0.5 - maxr * scale / img_h) * area_height_m
        y2 = (0.5 - minr * scale / img_h) * area_height_m

        if feature_type == 'road':
            z = 0.05  # Roads are barely above terrain
            color = [95, 95, 90, 255]
        elif feature_type == 'vegetation':
            # Vegetation height proportional to patch size
            patch_area = region.area * scale * scale
            z = min(2.5, max(0.3, patch_area / 10000.0 * 1.5))
            g_variation = int(((region.centroid[0] * 13 + region.centroid[1] * 7) % 31) - 15)
            color = [55 + g_variation, 120 + g_variation, 48 + g_variation, 255]
        elif feature_type == 'water':
            z = -0.1  # Water slightly below terrain
            color = [40, 80, 140, 200]
        else:
            z = 0.1
            color = [128, 128, 128, 255]

        # Create simple box mesh for this patch
        verts = np.array([
            [x1, y1, 0], [x2, y1, 0], [x2, y2, 0], [x1, y2, 0],
            [x1, y1, z], [x2, y1, z], [x2, y2, z], [x1, y2, z],
        ], dtype=np.float64)

        faces = np.array([
            [0, 1, 2], [0, 2, 3],  # bottom
            [4, 6, 5], [4, 7, 6],  # top
            [0, 4, 5], [0, 5, 1],  # front
            [2, 6, 7], [2, 7, 3],  # back
            [0, 3, 7], [0, 7, 4],  # left
            [1, 5, 6], [1, 6, 2],  # right
        ])

        mesh = trimesh.Trimesh(vertices=verts, faces=faces)
        mesh.visual.face_colors = [color] * len(mesh.faces)
        meshes.append(mesh)

    return meshes


def parse_wkt_lonlat(wkt):
    if not wkt:
        return []
    cleaned = (
        wkt.replace('POLYGON', '')
        .replace('LINESTRING', '')
        .replace('MULTIPOLYGON', '')
        .replace('(', ' ')
        .replace(')', ' ')
        .replace(',', ' ')
    )
    parts = cleaned.split()
    coords = []
    for i in range(0, len(parts), 2):
        if i + 1 >= len(parts):
            continue
        try:
            coords.append((float(parts[i]), float(parts[i + 1])))
        except ValueError:
            continue
    return coords


def lonlat_to_scene_xy(lon, lat, center_lon, center_lat, area_width_m, area_height_m):
    dx = (lon - center_lon) * (111320.0 * math.cos(math.radians(center_lat)))
    dy = (lat - center_lat) * 111320.0
    if dx < -area_width_m * 0.6 or dx > area_width_m * 0.6:
        return None
    if dy < -area_height_m * 0.6 or dy > area_height_m * 0.6:
        return None
    return [dx, dy]


def create_line_ribbon_mesh(points, width, z, color):
    if len(points) < 2:
        return None
    vertices = []
    faces = []
    for i in range(len(points) - 1):
        p0 = np.array(points[i], dtype=np.float64)
        p1 = np.array(points[i + 1], dtype=np.float64)
        d = p1 - p0
        length = float(np.linalg.norm(d))
        if length < 0.1:
            continue
        n = np.array([-d[1] / length, d[0] / length]) * (width / 2.0)
        idx = len(vertices)
        vertices.extend([
            [p0[0] - n[0], p0[1] - n[1], z],
            [p0[0] + n[0], p0[1] + n[1], z],
            [p1[0] + n[0], p1[1] + n[1], z],
            [p1[0] - n[0], p1[1] - n[1], z],
        ])
        faces.append([idx, idx + 1, idx + 2])
        faces.append([idx, idx + 2, idx + 3])
    if not faces:
        return None
    mesh = trimesh.Trimesh(vertices=np.array(vertices), faces=np.array(faces))
    mesh.visual.face_colors = [color] * len(mesh.faces)
    return mesh


def create_osm_feature_meshes(geo_context, area_width_m, area_height_m):
    lat = geo_context.get('lat')
    lon = geo_context.get('lon')
    if lat is None or lon is None:
        return []

    meshes = []
    road_widths = {
        'motorway': 12.0,
        'trunk': 10.0,
        'primary': 8.0,
        'secondary': 7.0,
        'tertiary': 6.0,
        'residential': 5.0,
        'service': 3.5,
        'track': 2.8,
        'path': 1.6,
        'footway': 1.4,
    }

    for idx, road in enumerate(geo_context.get('osm_roads') or []):
        coords = parse_wkt_lonlat(road.get('geometry_wkt'))
        points = []
        for pt_lon, pt_lat in coords:
            xy = lonlat_to_scene_xy(pt_lon, pt_lat, lon, lat, area_width_m, area_height_m)
            if xy:
                points.append(xy)
        if len(points) >= 2:
            highway = road.get('highway') or 'road'
            width = road_widths.get(highway, 4.5)
            mesh = create_line_ribbon_mesh(points, width, 0.08, [82, 82, 78, 255])
            if mesh is not None:
                meshes.append((f"osm_road_{idx:03d}", mesh))

    for idx, water in enumerate(geo_context.get('osm_water') or []):
        coords = parse_wkt_lonlat(water.get('geometry_wkt'))
        points = []
        for pt_lon, pt_lat in coords:
            xy = lonlat_to_scene_xy(pt_lon, pt_lat, lon, lat, area_width_m, area_height_m)
            if xy:
                points.append(xy)
        if len(points) >= 3:
            roof_mesh, _ = extrude_polygon_split(points, 0.03)
            roof_mesh.visual.face_colors = [[35, 95, 145, 210]] * len(roof_mesh.faces)
            meshes.append((f"osm_water_{idx:03d}", roof_mesh))

    return meshes


def scene_mesh_stats(scene):
    vertices = 0
    faces = 0
    for geom in scene.geometry.values():
        vertices += int(len(getattr(geom, 'vertices', [])))
        faces += int(len(getattr(geom, 'faces', [])))
    return {
        'geometry_nodes': len(scene.geometry),
        'vertices': vertices,
        'faces': faces,
    }


def add_combined_meshes(scene, meshes, node_name):
    if not meshes:
        return 0
    if len(meshes) == 1:
        scene.add_geometry(meshes[0], node_name=node_name)
        return 1
    combined = trimesh.util.concatenate(meshes)
    scene.add_geometry(combined, node_name=node_name)
    return 1


def create_image_evidence_plane(image_path, center_x, center_y, base_z, width_m, height_m):
    path = Path(image_path) if image_path else None
    if not path or not path.exists():
        return None
    try:
        tex_img = Image.open(path).convert('RGB')
    except Exception:
        return None

    x1 = center_x - width_m / 2.0
    x2 = center_x + width_m / 2.0
    z1 = base_z
    z2 = base_z + height_m
    y = center_y
    verts = np.array([
        [x1, y, z1],
        [x2, y, z1],
        [x2, y, z2],
        [x1, y, z2],
    ], dtype=np.float64)
    faces = np.array([[0, 1, 2], [0, 2, 3]])
    uvs = np.array([[0, 1], [1, 1], [1, 0], [0, 0]], dtype=np.float64)
    material = trimesh.visual.texture.SimpleMaterial(image=tex_img)
    visual = trimesh.visual.TextureVisuals(uv=uvs, material=material)
    return trimesh.Trimesh(vertices=verts, faces=faces, visual=visual)


def load_texture_image(image_path, size=(768, 512)):
    path = Path(image_path) if image_path else None
    if not path or not path.exists():
        return None
    try:
        img = Image.open(path).convert('RGB')
        img.thumbnail(size, Image.Resampling.LANCZOS)
        canvas = Image.new('RGB', size, color=(190, 190, 185))
        ox = (size[0] - img.size[0]) // 2
        oy = (size[1] - img.size[1]) // 2
        canvas.paste(img, (ox, oy))
        return canvas
    except Exception:
        return None


def crop_roof_texture(image_path, bbox_px, size=(512, 512)):
    try:
        img = Image.open(image_path).convert('RGB')
        x, y, w, h = bbox_px
        pad_x = int(w * 0.12)
        pad_y = int(h * 0.12)
        crop = img.crop((
            max(0, x - pad_x),
            max(0, y - pad_y),
            min(img.size[0], x + w + pad_x),
            min(img.size[1], y + h + pad_y),
        ))
        return crop.resize(size, Image.Resampling.LANCZOS)
    except Exception:
        return None


def apply_planar_texture(mesh, texture_img):
    if texture_img is None or mesh is None or len(mesh.vertices) == 0:
        return False
    verts = np.asarray(mesh.vertices)
    min_x, max_x = float(np.min(verts[:, 0])), float(np.max(verts[:, 0]))
    min_y, max_y = float(np.min(verts[:, 1])), float(np.max(verts[:, 1]))
    dx = max(max_x - min_x, 1e-6)
    dy = max(max_y - min_y, 1e-6)
    uvs = np.column_stack(((verts[:, 0] - min_x) / dx, 1.0 - (verts[:, 1] - min_y) / dy))
    material = trimesh.visual.texture.SimpleMaterial(image=texture_img)
    mesh.visual = trimesh.visual.TextureVisuals(uv=uvs, material=material)
    return True


def nearest_generated_visual_source(obj_center_px, point_panoramas):
    best = None
    best_dist = float('inf')
    cx, cy = obj_center_px
    for item in point_panoramas or []:
        px = item.get('pixel_x')
        py = item.get('pixel_y')
        if px is None or py is None:
            continue
        dist = math.sqrt((float(px) - cx) ** 2 + (float(py) - cy) ** 2)
        if dist < best_dist:
            source = item.get('panorama_360') or item.get('synthesized_composite') or item.get('reference_photo')
            if source and Path(source).exists():
                best = source
                best_dist = dist
    if best and best_dist < 650:
        return best
    return None


def create_textured_facade_mesh(vertices_2d, base_z, wall_height, texture_path):
    texture_img = load_texture_image(texture_path)
    if texture_img is None or len(vertices_2d) < 3 or wall_height < 1.0:
        return None

    area_sign = polygon_signed_area(vertices_2d)
    vertices = []
    faces = []
    uvs = []

    for i in range(len(vertices_2d)):
        p0 = vertices_2d[i]
        p1 = vertices_2d[(i + 1) % len(vertices_2d)]
        dx = p1[0] - p0[0]
        dy = p1[1] - p0[1]
        edge_len = math.sqrt(dx * dx + dy * dy)
        if edge_len < 2.5:
            continue
        if area_sign >= 0:
            outward = np.array([dy / edge_len, -dx / edge_len])
        else:
            outward = np.array([-dy / edge_len, dx / edge_len])
        p0o = np.array(p0) + outward * 0.12
        p1o = np.array(p1) + outward * 0.12
        idx = len(vertices)
        vertices.extend([
            [p0o[0], p0o[1], base_z + 0.05],
            [p1o[0], p1o[1], base_z + 0.05],
            [p1o[0], p1o[1], base_z + wall_height],
            [p0o[0], p0o[1], base_z + wall_height],
        ])
        faces.append([idx, idx + 1, idx + 2])
        faces.append([idx, idx + 2, idx + 3])
        uvs.extend([[0, 1], [1, 1], [1, 0], [0, 0]])

    if not faces:
        return None

    material = trimesh.visual.texture.SimpleMaterial(image=texture_img)
    visual = trimesh.visual.TextureVisuals(uv=np.array(uvs, dtype=np.float64), material=material)
    return trimesh.Trimesh(vertices=np.array(vertices), faces=np.array(faces), visual=visual)


def object_center_scene(obj, area_width_m, area_height_m, image_width_px, image_height_px):
    details = obj.get('details') or {}
    center = details.get('center_scene_m')
    if center and len(center) == 2:
        return float(center[0]), float(center[1])
    x, y, w, h = obj.get('bbox_px', [0, 0, 0, 0])
    return (
        ((x + w / 2.0) / max(image_width_px, 1) - 0.5) * area_width_m,
        (0.5 - (y + h / 2.0) / max(image_height_px, 1)) * area_height_m
    )


def build_scene_graph(objects, point_panoramas, scraped_images_analysis, area_width_m, area_height_m, image_width_px, image_height_px, detail_stats, mesh_stats):
    nodes = []
    edges = []
    nodes.append({
        "id": "terrain",
        "type": "terrain",
        "label": "terrain",
        "area_width_m": round(float(area_width_m), 4),
        "area_height_m": round(float(area_height_m), 4),
        "detail_stats": detail_stats,
        "mesh_stats": mesh_stats
    })

    object_centers = {}
    for obj in objects:
        oid = obj.get("object_id", f"object_{len(object_centers)+1:03d}")
        cx, cy = object_center_scene(obj, area_width_m, area_height_m, image_width_px, image_height_px)
        object_centers[oid] = (cx, cy)
        details = obj.get("details") or {}
        node = {
            "id": oid,
            "type": "scene_object",
            "label": obj.get("label", "object"),
            "center_scene_m": [round(cx, 4), round(cy, 4)],
            "center_px": details.get("center_px"),
            "center_geo": details.get("center_geo"),
            "bbox_px": obj.get("bbox_px"),
            "contour_px": obj.get("contour_px"),
            "dimensions_m": {
                "width": round(float(obj.get("width_m", 0.0)), 4),
                "length": round(float(obj.get("length_m", 0.0)), 4),
                "height": round(float(obj.get("height_m", 0.0)), 4)
            },
            "footprint": details.get("oriented_footprint_m"),
            "volume_estimate_m3": details.get("volume_estimate_m3"),
            "floors_estimate": details.get("floors_estimate"),
            "roof_style_hint": details.get("roof_style_hint"),
            "detail_level": details.get("detail_level"),
            "confidence": round(float(obj.get("confidence", 0.0)), 4),
            "heat_score": round(float(obj.get("heat_score", 0.0)), 4),
            "depth_score": round(float(obj.get("depth_score", 0.0)), 4),
            "method": obj.get("method"),
            "evidence": details.get("evidence", []),
            "details": details
        }
        nodes.append(node)
        edges.append({
            "source": "terrain",
            "target": oid,
            "type": "contains",
            "distance_m": 0.0
        })

    object_ids = list(object_centers.keys())
    for i, a in enumerate(object_ids):
        ax, ay = object_centers[a]
        distances = []
        for b in object_ids:
            if a == b:
                continue
            bx, by = object_centers[b]
            distances.append((math.hypot(ax - bx, ay - by), b))
        for dist, b in sorted(distances)[:5]:
            if dist <= max(area_width_m, area_height_m) * 0.22:
                pair = tuple(sorted([a, b]))
                edge_id = f"{pair[0]}::{pair[1]}::near"
                if not any(e.get("id") == edge_id for e in edges):
                    edges.append({
                        "id": edge_id,
                        "source": pair[0],
                        "target": pair[1],
                        "type": "near_object",
                        "distance_m": round(dist, 4)
                    })

    for idx, pano in enumerate(point_panoramas or []):
        px = pano.get("pixel_x")
        py = pano.get("pixel_y")
        if px is None or py is None:
            continue
        cx = (float(px) / max(image_width_px, 1) - 0.5) * area_width_m
        cy = (0.5 - float(py) / max(image_height_px, 1)) * area_height_m
        pid = f"point_pano_{idx:03d}"
        nodes.append({
            "id": pid,
            "type": "point_panorama",
            "label": pano.get("image_name") or pano.get("purpose") or "point panorama",
            "center_scene_m": [round(cx, 4), round(cy, 4)],
            "center_px": [float(px), float(py)],
            "center_geo": {"lat": pano.get("lat"), "lon": pano.get("lon")},
            "image_paths": {
                "panorama_360": pano.get("panorama_360"),
                "panorama_360_metadata": pano.get("panorama_360_metadata"),
                "synthesized_composite": pano.get("synthesized_composite"),
                "reference_photo": pano.get("reference_photo"),
                "panorama_style_reference": pano.get("panorama_style_reference")
            },
            "ai_generation": pano.get("ai_generation"),
            "object_id": pano.get("object_id"),
            "object_label": pano.get("object_label"),
            "object_dimensions_m": pano.get("object_dimensions_m"),
            "object_detail_reference": pano.get("object_detail_reference"),
            "source": pano.get("source"),
            "helpfulness": pano.get("helpfulness"),
            "similarity_score": pano.get("similarity_score")
        })
        linked_object = pano.get("object_id") if pano.get("object_id") in object_centers else None
        nearest = None
        if linked_object:
            ox, oy = object_centers[linked_object]
            nearest = (math.hypot(cx - ox, cy - oy), linked_object)
        else:
            for oid, (ox, oy) in object_centers.items():
                dist = math.hypot(cx - ox, cy - oy)
                if nearest is None or dist < nearest[0]:
                    nearest = (dist, oid)
        if nearest:
            edges.append({
                "source": pid,
                "target": nearest[1],
                "type": "visual_evidence_for",
                "distance_m": round(nearest[0], 4)
            })
            if pano.get("object_dimensions_m"):
                edges.append({
                    "source": pid,
                    "target": nearest[1],
                    "type": "dimension_reference_for",
                    "distance_m": round(nearest[0], 4),
                    "dimensions_m": pano.get("object_dimensions_m")
                })

    for idx, ref in enumerate(scraped_images_analysis or []):
        rid = f"reference_image_{idx:03d}"
        nodes.append({
            "id": rid,
            "type": "internet_reference_image",
            "label": ref.get("image_name") or Path(str(ref.get("image_path", rid))).name,
            "image_path": ref.get("image_path"),
            "source": ref.get("source"),
            "lat": ref.get("lat"),
            "lon": ref.get("lon"),
            "purpose": ref.get("purpose"),
            "helpfulness": ref.get("helpfulness"),
            "similarity_score": ref.get("similarity_score")
        })

    return {
        "schema": "satellite_ai_fusion_scene_graph_v2",
        "node_count": len(nodes),
        "edge_count": len(edges),
        "nodes": nodes,
        "edges": edges
    }


def save_graphml(path, graph):
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<graphml xmlns="http://graphml.graphdrawing.org/xmlns">',
        '  <key id="type" for="all" attr.name="type" attr.type="string"/>',
        '  <key id="label" for="node" attr.name="label" attr.type="string"/>',
        '  <key id="details" for="all" attr.name="details" attr.type="string"/>',
        '  <graph id="scene_graph" edgedefault="undirected">'
    ]
    for node in graph.get("nodes", []):
        node_id = html.escape(str(node.get("id", "node")))
        label = html.escape(str(node.get("label", "")))
        ntype = html.escape(str(node.get("type", "")))
        details = html.escape(json.dumps(node, ensure_ascii=False))
        lines.extend([
            f'    <node id="{node_id}">',
            f'      <data key="type">{ntype}</data>',
            f'      <data key="label">{label}</data>',
            f'      <data key="details">{details}</data>',
            '    </node>'
        ])
    for idx, edge in enumerate(graph.get("edges", [])):
        eid = html.escape(str(edge.get("id", f"edge_{idx:04d}")))
        source = html.escape(str(edge.get("source", "")))
        target = html.escape(str(edge.get("target", "")))
        etype = html.escape(str(edge.get("type", "")))
        details = html.escape(json.dumps(edge, ensure_ascii=False))
        lines.extend([
            f'    <edge id="{eid}" source="{source}" target="{target}">',
            f'      <data key="type">{etype}</data>',
            f'      <data key="details">{details}</data>',
            '    </edge>'
        ])
    lines.extend(['  </graph>', '</graphml>'])
    Path(path).write_text("\n".join(lines), encoding="utf-8")


def save_gpl_graph(path, graph):
    lines = [
        "# Satellite AI Fusion detailed scene graph",
        f"# nodes={graph.get('node_count', 0)} edges={graph.get('edge_count', 0)}",
        "NODES"
    ]
    for node in graph.get("nodes", []):
        dims = node.get("dimensions_m", {})
        center = node.get("center_scene_m")
        lines.append(
            f"{node.get('id')} | type={node.get('type')} | label={node.get('label')} | "
            f"center_m={center} | dimensions_m={dims} | confidence={node.get('confidence')}"
        )
    lines.append("EDGES")
    for edge in graph.get("edges", []):
        lines.append(
            f"{edge.get('source')} -> {edge.get('target')} | "
            f"type={edge.get('type')} | distance_m={edge.get('distance_m')}"
        )
    Path(path).write_text("\n".join(lines), encoding="utf-8")


class SceneFusion3DModel:
    def run(self, *, image_path, panorama_path, enhanced_path, depth_path, heat_path, objects, area_width_m, area_height_m, image_width_px, image_height_px, output_glb, output_dir, point_panoramas=None, scraped_images_analysis=None, gemini_api_key=None, hf_token=None, use_local_hunyuan3d=False):
        out = ensure_dir(output_dir)
        scene = trimesh.Scene()
        object_image_width_px = image_width_px
        object_image_height_px = image_height_px
        try:
            object_image_width_px, object_image_height_px = Image.open(enhanced_path).size
        except Exception:
            pass
        detail_stats = {
            'image_ground_features': 0,
            'osm_ground_features': 0,
            'facade_panels': 0,
            'roof_detail_meshes': 0,
            'building_meshes': 0,
            'image_evidence_planes': 0,
            'textured_facades': 0,
            'textured_roofs': 0,
        }

        # 1. Load geo_context for elevation heights
        geo_context = {}
        geo_path = Path(output_dir) / 'geo_context.json'
        if geo_path.exists():
            try:
                with open(geo_path) as f:
                    geo_context = json.load(f)
            except Exception as e:
                print(f"Failed to load geo_context: {e}")

        elev_data = geo_context.get('elevation_data')
        Z_rel = None
        min_elev = 0.0

        if elev_data and 'results' in elev_data and len(elev_data['results']) >= 3:
            try:
                results = elev_data['results']
                lats = sorted(list(set(r['latitude'] for r in results)))
                lons = sorted(list(set(r['longitude'] for r in results)))

                if len(lats) >= 2 and len(lons) >= 2:
                    Z = np.zeros((len(lats), len(lons)))
                    for r in results:
                        lat_idx = lats.index(r['latitude'])
                        lon_idx = lons.index(r['longitude'])
                        Z[lat_idx, lon_idx] = r['elevation']

                    min_elev = np.min(Z)
                    Z_rel = Z - min_elev
            except Exception as elev_err:
                print(f"Failed to compile relative elevation grid: {elev_err}")

        # Higher terrain resolution: 64x64 instead of 32x32
        Nx, Ny = 64, 64
        x_m = np.linspace(-area_width_m/2, area_width_m/2, Nx)
        y_m = np.linspace(-area_height_m/2, area_height_m/2, Ny)

        def get_elev(x, y):
            if Z_rel is None:
                return 0.0

            u = (x + area_width_m/2) / area_width_m
            v = (y + area_height_m/2) / area_height_m
            u = np.clip(u, 0.0, 1.0)
            v = np.clip(v, 0.0, 1.0)

            ny, nx = Z_rel.shape
            px = u * (nx - 1)
            py = v * (ny - 1)

            x0 = int(np.floor(px))
            x1 = min(x0 + 1, nx - 1)
            y0 = int(np.floor(py))
            y1 = min(y0 + 1, ny - 1)

            dx = px - x0
            dy = py - y0

            z00 = Z_rel[y0, x0]
            z10 = Z_rel[y0, x1]
            z01 = Z_rel[y1, x0]
            z11 = Z_rel[y1, x1]

            return z00 * (1 - dx) * (1 - dy) + z10 * dx * (1 - dy) + z01 * (1 - dx) * dy + z11 * dx * dy

        # 2. Build top textured surface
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

        try:
            tex_img = Image.open(enhanced_path).convert('RGB')
            material = trimesh.visual.texture.SimpleMaterial(image=tex_img)
            visual = trimesh.visual.TextureVisuals(uv=top_uvs, material=material)
            terrain_top = trimesh.Trimesh(vertices=top_vertices, faces=top_faces, visual=visual)
        except Exception as tex_err:
            print(f"Failed to load texture for terrain: {tex_err}")
            terrain_top = trimesh.Trimesh(vertices=top_vertices, faces=top_faces)
            terrain_top.visual.face_colors = [90, 130, 90, 255]

        # 3. Build side walls and bottom cap to form a solid terrain block
        boundary_indices = []
        for j in range(Nx):
            boundary_indices.append(0 * Nx + j)
        for i in range(1, Ny):
            boundary_indices.append(i * Nx + (Nx - 1))
        for j in range(Nx - 2, -1, -1):
            boundary_indices.append((Ny - 1) * Nx + j)
        for i in range(Ny - 2, 0, -1):
            boundary_indices.append(i * Nx + 0)

        z_base = -15.0

        base_vertices = []
        base_faces = []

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
            base_faces.append([v0, v2, v1])
            base_faces.append([v0, v3, v2])

        num_existing = len(base_vertices)
        base_vertices.append([-area_width_m/2, -area_height_m/2, z_base])
        base_vertices.append([area_width_m/2, -area_height_m/2, z_base])
        base_vertices.append([area_width_m/2, area_height_m/2, z_base])
        base_vertices.append([-area_width_m/2, area_height_m/2, z_base])

        base_faces.append([num_existing + 0, num_existing + 2, num_existing + 1])
        base_faces.append([num_existing + 0, num_existing + 3, num_existing + 2])

        base_vertices = np.array(base_vertices)
        base_faces = np.array(base_faces)

        base_color = [45, 45, 48, 255]
        terrain_base = trimesh.Trimesh(vertices=base_vertices, faces=base_faces)
        terrain_base.visual.face_colors = [base_color] * len(terrain_base.faces)

        scene.add_geometry(terrain_top, node_name='terrain_top')
        scene.add_geometry(terrain_base, node_name='terrain_base')

        # 3.5 Add OSM ground features first, then image-derived fallback patches.
        try:
            for node_name, mesh in create_osm_feature_meshes(geo_context, area_width_m, area_height_m):
                scene.add_geometry(mesh, node_name=node_name)
                detail_stats['osm_ground_features'] += 1
            if detail_stats['osm_ground_features']:
                print(f"Added {detail_stats['osm_ground_features']} OSM road/water features to 3D scene")
        except Exception as osm_feat_err:
            print(f"Failed to add OSM ground features: {osm_feat_err}")

        try:
            from model3_depth_heat_object import DepthHeatObjectModel
            masks = DepthHeatObjectModel().segment_multiclass(enhanced_path)

            for feature_type in ['road', 'vegetation', 'water']:
                if feature_type in masks and masks[feature_type].any():
                    feature_meshes = create_ground_feature_mesh(
                        masks[feature_type], feature_type,
                        area_width_m, area_height_m,
                        object_image_height_px, object_image_width_px
                    )
                    for fi, fm in enumerate(feature_meshes):
                        scene.add_geometry(fm, node_name=f'{feature_type}_{fi:03d}')
                        detail_stats['image_ground_features'] += 1
                    print(f"Added {len(feature_meshes)} {feature_type} features to 3D scene")
        except Exception as feat_err:
            print(f"Failed to add ground features: {feat_err}")

        # 3.75 Add generated panorama/reference-image evidence into the scene.
        for idx, pano_item in enumerate((point_panoramas or [])[:16]):
            try:
                px = pano_item.get('pixel_x')
                py = pano_item.get('pixel_y')
                if px is None or py is None:
                    continue
                cx = (float(px) / object_image_width_px - 0.5) * area_width_m
                cy = (0.5 - float(py) / object_image_height_px) * area_height_m
                z = get_elev(cx, cy) + 0.25
                pano_img = pano_item.get('panorama_360') or pano_item.get('synthesized_composite') or pano_item.get('reference_photo')
                plane = create_image_evidence_plane(pano_img, cx, cy, z, width_m=18.0, height_m=9.0)
                if plane is not None:
                    scene.add_geometry(plane, node_name=f"image_evidence_panorama_{idx:03d}")
                    detail_stats['image_evidence_planes'] += 1
            except Exception as ref_err:
                print(f"Failed to add image evidence plane {idx}: {ref_err}")

        # 4. Extrude detailed building polygonal prisms with roof geometry
        for obj in objects:
            x, y, w, h = obj['bbox_px']
            width_m = max(float(obj['width_m']), 0.2)
            length_m = max(float(obj['length_m']), 0.2)
            height_m = max(float(obj['height_m']), 0.2)

            cx = ((x + w/2) / object_image_width_px - 0.5) * area_width_m
            cy = (0.5 - (y + h/2) / object_image_height_px) * area_height_m
            centroid_z = get_elev(cx, cy)

            contour = obj.get('contour_px', [])
            vertices_2d = []
            if len(contour) >= 3:
                for pt in contour:
                    pt_x = (pt[0] / object_image_width_px - 0.5) * area_width_m
                    pt_y = (0.5 - pt[1] / object_image_height_px) * area_height_m
                    vertices_2d.append([pt_x, pt_y])
            else:
                w2 = width_m / 2.0
                l2 = length_m / 2.0
                vertices_2d = [
                    [cx - w2, cy - l2],
                    [cx + w2, cy - l2],
                    [cx + w2, cy + l2],
                    [cx - w2, cy + l2]
                ]

            # Clean duplicate vertices
            cleaned_v = []
            for v in vertices_2d:
                if not cleaned_v or math.sqrt((v[0] - cleaned_v[-1][0])**2 + (v[1] - cleaned_v[-1][1])**2) > 0.05:
                    cleaned_v.append(v)
            if len(cleaned_v) >= 3 and math.sqrt((cleaned_v[0][0] - cleaned_v[-1][0])**2 + (cleaned_v[0][1] - cleaned_v[-1][1])**2) < 0.05:
                cleaned_v.pop()

            if len(cleaned_v) < 3:
                w2 = width_m / 2.0
                l2 = length_m / 2.0
                cleaned_v = [
                    [cx - w2, cy - l2],
                    [cx + w2, cy - l2],
                    [cx + w2, cy + l2],
                    [cx - w2, cy + l2]
                ]

            # Determine roof style based on building footprint area
            footprint_area_m2 = width_m * length_m

            # Color sampling
            roof_color = get_building_color(enhanced_path, obj['bbox_px'])
            wall_color = get_wall_color_from_roof(roof_color)
            obj_center_px = (x + w / 2.0, y + h / 2.0)
            facade_texture_source = nearest_generated_visual_source(obj_center_px, point_panoramas)
            roof_texture = crop_roof_texture(enhanced_path, obj['bbox_px'])

            # --- HUNYUAN3D-OMNI INTEGRATION START ---
            hunyuan_mesh_loaded = False
            best_pano = None
            best_dist = float('inf')
            for pano in (point_panoramas or []):
                px = pano.get('pixel_x')
                py = pano.get('pixel_y')
                if px is not None and py is not None:
                    dist = math.hypot(px - obj_center_px[0], py - obj_center_px[1])
                    if dist < best_dist:
                        best_dist = dist
                        best_pano = pano
            
            input_image_for_3d = None
            if best_pano and best_dist < 600:
                input_image_for_3d = best_pano.get('reference_photo') or best_pano.get('panorama_360')
                
            if input_image_for_3d and Path(input_image_for_3d).exists():
                print(f"Attempting to generate 3D model for {obj['object_id']} using Hunyuan3D-Omni from {Path(input_image_for_3d).name}...")
                try:
                    client_hy = Hunyuan3DClient(hf_token=hf_token, use_local=use_local_hunyuan3d)
                    caption_hy = f"A detailed 3D building mesh for {obj.get('label', 'building')}"
                    model_path = client_hy.generate_3d_mesh(
                        image_path=input_image_for_3d,
                        caption=caption_hy,
                        object_id=obj['object_id'],
                        gemini_api_key=gemini_api_key
                    )
                    
                    if model_path and Path(model_path).exists():
                        loaded_mesh = trimesh.load(model_path)
                        if isinstance(loaded_mesh, trimesh.Scene):
                            geoms = list(loaded_mesh.geometry.values())
                            if geoms:
                                loaded_mesh = trimesh.util.concatenate(geoms)
                            else:
                                loaded_mesh = None
                                
                        if loaded_mesh is not None:
                            bbox = loaded_mesh.bounding_box.extents
                            curr_x = max(bbox[0], 1e-6)
                            curr_y = max(bbox[1], 1e-6)
                            curr_z = max(bbox[2], 1e-6)
                            
                            scale_x = width_m / curr_x
                            scale_y = length_m / curr_y
                            scale_z = height_m / curr_z
                            
                            loaded_mesh.apply_scale([scale_x, scale_y, scale_z])
                            
                            centroid = loaded_mesh.centroid
                            loaded_mesh.apply_translation(-centroid)
                            loaded_mesh.apply_translation((cx, cy, centroid_z + height_m / 2.0))
                            
                            scene.add_geometry(loaded_mesh, node_name=f"{obj['object_id']}_hunyuan3d")
                            detail_stats['building_meshes'] += 1
                            hunyuan_mesh_loaded = True
                            print(f"Successfully added Hunyuan3D detailed mesh for {obj['object_id']} to the scene.")
                except Exception as hy_err:
                    print(f"Hunyuan3D generation failed for {obj['object_id']}, falling back to procedural extrusion: {hy_err}")
            # --- HUNYUAN3D-OMNI INTEGRATION END ---

            if hunyuan_mesh_loaded:
                continue

            if not should_use_gabled_roof(cleaned_v, footprint_area_m2):
                # Large buildings: flat roof (commercial/institutional)
                roof_mesh, wall_mesh = extrude_polygon_split(cleaned_v, height_m)

                # Translate to terrain height offset
                roof_mesh.apply_translation((0, 0, centroid_z))
                wall_mesh.apply_translation((0, 0, centroid_z))

                roof_mesh.visual.face_colors = [roof_color] * len(roof_mesh.faces)
                wall_mesh.visual.face_colors = [wall_color] * len(wall_mesh.faces)
                if apply_planar_texture(roof_mesh, roof_texture):
                    detail_stats['textured_roofs'] += 1

                scene.add_geometry(roof_mesh, node_name=f"{obj['object_id']}_roof")
                scene.add_geometry(wall_mesh, node_name=f"{obj['object_id']}_walls")
                detail_stats['building_meshes'] += 2

                textured_facade = create_textured_facade_mesh(
                    cleaned_v, centroid_z, height_m, facade_texture_source
                )
                if textured_facade is not None:
                    scene.add_geometry(textured_facade, node_name=f"{obj['object_id']}_ai_textured_facade")
                    detail_stats['textured_facades'] += 1

                facade_meshes = create_facade_detail_meshes(
                    cleaned_v, centroid_z, height_m, footprint_area_m2, wall_color
                )
                add_combined_meshes(scene, facade_meshes, f"{obj['object_id']}_facade_details")
                detail_stats['facade_panels'] += len(facade_meshes)

                roof_details = create_roof_detail_meshes(
                    cleaned_v, centroid_z, height_m, footprint_area_m2, roof_color
                )
                add_combined_meshes(scene, roof_details, f"{obj['object_id']}_roof_details")
                detail_stats['roof_detail_meshes'] += len(roof_details)

            else:
                # Small/medium buildings: gabled roof (residential)
                # Ridge height proportional to building size (steeper for smaller)
                ridge_extra = min(height_m * 0.45, max(1.5, height_m * 0.25))
                wall_h = height_m * 0.75  # Walls are 75% of total height

                try:
                    roof_mesh, wall_mesh, cap_mesh = extrude_with_gabled_roof(
                        cleaned_v, wall_h, ridge_extra
                    )

                    # Translate to terrain
                    roof_mesh.apply_translation((0, 0, centroid_z))
                    wall_mesh.apply_translation((0, 0, centroid_z))

                    # Roof is slightly darker
                    dark_roof = [max(0, c - 20) if i < 3 else c for i, c in enumerate(roof_color)]
                    roof_mesh.visual.face_colors = [dark_roof] * len(roof_mesh.faces)
                    wall_mesh.visual.face_colors = [wall_color] * len(wall_mesh.faces)
                    if apply_planar_texture(roof_mesh, roof_texture):
                        detail_stats['textured_roofs'] += 1

                    scene.add_geometry(roof_mesh, node_name=f"{obj['object_id']}_roof")
                    scene.add_geometry(wall_mesh, node_name=f"{obj['object_id']}_walls")
                    detail_stats['building_meshes'] += 2

                    textured_facade = create_textured_facade_mesh(
                        cleaned_v, centroid_z, wall_h, facade_texture_source
                    )
                    if textured_facade is not None:
                        scene.add_geometry(textured_facade, node_name=f"{obj['object_id']}_ai_textured_facade")
                        detail_stats['textured_facades'] += 1

                    if cap_mesh is not None:
                        cap_mesh.apply_translation((0, 0, centroid_z))
                        # Cap (ceiling under roof) same as wall color
                        cap_mesh.visual.face_colors = [wall_color] * len(cap_mesh.faces)
                        scene.add_geometry(cap_mesh, node_name=f"{obj['object_id']}_cap")
                        detail_stats['building_meshes'] += 1

                    facade_meshes = create_facade_detail_meshes(
                        cleaned_v, centroid_z, wall_h, footprint_area_m2, wall_color
                    )
                    add_combined_meshes(scene, facade_meshes, f"{obj['object_id']}_facade_details")
                    detail_stats['facade_panels'] += len(facade_meshes)

                    roof_details = create_roof_detail_meshes(
                        cleaned_v, centroid_z, wall_h + ridge_extra, footprint_area_m2, dark_roof
                    )
                    add_combined_meshes(scene, roof_details, f"{obj['object_id']}_roof_details")
                    detail_stats['roof_detail_meshes'] += len(roof_details)

                except Exception as roof_err:
                    # Fallback to flat roof if gabled fails
                    print(f"Gabled roof failed for {obj['object_id']}, using flat: {roof_err}")
                    roof_mesh, wall_mesh = extrude_polygon_split(cleaned_v, height_m)
                    roof_mesh.apply_translation((0, 0, centroid_z))
                    wall_mesh.apply_translation((0, 0, centroid_z))
                    roof_mesh.visual.face_colors = [roof_color] * len(roof_mesh.faces)
                    wall_mesh.visual.face_colors = [wall_color] * len(wall_mesh.faces)
                    if apply_planar_texture(roof_mesh, roof_texture):
                        detail_stats['textured_roofs'] += 1
                    scene.add_geometry(roof_mesh, node_name=f"{obj['object_id']}_roof")
                    scene.add_geometry(wall_mesh, node_name=f"{obj['object_id']}_walls")
                    detail_stats['building_meshes'] += 2

                    textured_facade = create_textured_facade_mesh(
                        cleaned_v, centroid_z, height_m, facade_texture_source
                    )
                    if textured_facade is not None:
                        scene.add_geometry(textured_facade, node_name=f"{obj['object_id']}_ai_textured_facade")
                        detail_stats['textured_facades'] += 1

                    facade_meshes = create_facade_detail_meshes(
                        cleaned_v, centroid_z, height_m, footprint_area_m2, wall_color
                    )
                    add_combined_meshes(scene, facade_meshes, f"{obj['object_id']}_facade_details")
                    detail_stats['facade_panels'] += len(facade_meshes)

        out_glb = Path(output_glb)
        ensure_dir(out_glb.parent)
        mesh_stats = scene_mesh_stats(scene)
        scene_graph = build_scene_graph(
            objects,
            point_panoramas or [],
            scraped_images_analysis or [],
            area_width_m,
            area_height_m,
            object_image_width_px,
            object_image_height_px,
            detail_stats,
            mesh_stats
        )
        graph_json_path = out / 'scene_graph.json'
        graphml_path = out / 'scene_graph.graphml'
        gpl_graph_path = out / 'scene_graph.gpl'
        save_json(graph_json_path, scene_graph)
        save_graphml(graphml_path, scene_graph)
        save_gpl_graph(gpl_graph_path, scene_graph)
        scene.export(out_glb)

        meta = {
            'scene_file': str(out_glb),
            'scene_graph': {
                'json': str(graph_json_path),
                'graphml': str(graphml_path),
                'gpl': str(gpl_graph_path)
            },
            'source_images': {
                'satellite_original': image_path,
                'panorama_stitched': panorama_path,
                'panorama_enhanced': enhanced_path,
                'depth_map': depth_path,
                'heat_map': heat_path,
                'point_panoramas': [p.get('panorama_360') for p in (point_panoramas or []) if p.get('panorama_360')],
                'reference_images': [a.get('image_path') for a in (scraped_images_analysis or []) if a.get('image_path')]
            },
            'area_width_m': area_width_m,
            'area_height_m': area_height_m,
            'object_count': len(objects),
            'objects': objects,
            'scene_graph_summary': {
                'node_count': scene_graph.get('node_count'),
                'edge_count': scene_graph.get('edge_count')
            },
            'detail_stats': detail_stats,
            'mesh_stats': mesh_stats,
            'notes': [
                'Solid terrain model with 64x64 dynamic elevation grid.',
                'Gabled pitched roofs for residential buildings, flat roofs for large/commercial.',
                'K-means dominant color sampling from center 40% of building bbox.',
                'Deterministic wall colors are derived from roof tone.',
                'Roads, vegetation, and water rendered as OSM plus image-derived 3D ground features.',
                'Facade windows, doors, sills, chimneys, and rooftop equipment are added with low-poly meshes.',
                'Generated point panoramas are inserted as textured image-evidence planes at their geolocated points.',
                'Nearest generated point panoramas are projected onto building facades as AI-derived texture detail.',
                'Enhanced satellite crops are projected onto roof meshes for per-building roof texture.',
                'Improved segmentation with solidity/rectangularity filtering.'
            ]
        }

        meta_path = out / 'scene_metadata.json'
        save_json(meta_path, meta)
        return {
            'scene_glb': str(out_glb),
            'scene_metadata': str(meta_path),
            'scene_graph_json': str(graph_json_path),
            'scene_graph_graphml': str(graphml_path),
            'scene_graph_gpl': str(gpl_graph_path)
        }
