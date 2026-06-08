from __future__ import annotations
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any
import requests
import math
from PIL import Image
from utils import ensure_dir, lonlat_to_tile

@dataclass
class GeoContext:
    lat: float; lon: float; area_width_m: float; area_height_m: float
    image_width_px: int; image_height_px: int
    metres_per_pixel_x: float; metres_per_pixel_y: float
    osm_buildings: list[dict[str, Any]]; downloaded_tiles: list[str]; tile_mosaic_path: str|None
    osm_roads: list[dict[str, Any]] = None
    osm_water: list[dict[str, Any]] = None
    elevation_data: dict[str, Any] = None
    def to_dict(self): return asdict(self)

class GeospatialDataCollectionModel:
    ESRI_TEMPLATE='https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'
    def run(self, *, image_path, lat, lon, area_width_m, area_height_m, download_tiles=True, tile_grid=3, zoom=18, tile_provider_url=None, cache_dir='cache/tiles', use_osm=True):
        img=Image.open(image_path); w,h=img.size
        downloaded=[]; mosaic=None
        if download_tiles:
            downloaded,mosaic=self.download_tile_grid(lat=lat, lon=lon, zoom=zoom, grid=tile_grid, provider_url=tile_provider_url or self.ESRI_TEMPLATE, cache_dir=cache_dir)
        osm_buildings=[]
        osm_roads=[]
        osm_water=[]
        if use_osm:
            osm_buildings, osm_roads, osm_water = self.fetch_osm_data(lat=lat, lon=lon, area_width_m=area_width_m, area_height_m=area_height_m)
        elevation_data = self.fetch_elevation_data(lat=lat, lon=lon, area_width_m=area_width_m, area_height_m=area_height_m)
        return GeoContext(lat, lon, area_width_m, area_height_m, w, h, area_width_m/max(w,1), area_height_m/max(h,1), osm_buildings, downloaded, mosaic, osm_roads, osm_water, elevation_data)
    def download_tile_grid(self, *, lat, lon, zoom, grid, provider_url, cache_dir):
        cache=ensure_dir(cache_dir); cx,cy=lonlat_to_tile(lon,lat,zoom); half=grid//2
        paths=[]; tiles=[]
        for gy,y in enumerate(range(cy-half, cy+half+1)):
            for gx,x in enumerate(range(cx-half, cx+half+1)):
                url=provider_url.format(z=zoom,x=x,y=y); out=cache/f'z{zoom}_x{x}_y{y}.jpg'
                if not out.exists():
                    try:
                        r=requests.get(url, timeout=20, headers={'User-Agent':'satellite-ai-fusion-3d/0.1'}); r.raise_for_status(); out.write_bytes(r.content)
                    except Exception as exc:
                        print(f'Tile download failed: {exc}'); continue
                try:
                    im=Image.open(out).convert('RGB').resize((256,256)); tiles.append((gx,gy,im)); paths.append(str(out))
                except Exception: pass
        if not tiles: return paths, None
        mosaic=Image.new('RGB',(grid*256, grid*256))
        for gx,gy,im in tiles: mosaic.paste(im,(gx*256, gy*256))
        mosaic_path=cache.parent/'tile_mosaic.png'; mosaic.save(mosaic_path)
        return paths, str(mosaic_path)
    def fetch_osm_data(self, *, lat, lon, area_width_m, area_height_m):
        dlat = (area_height_m / 2.0) / 111320.0
        dlon = (area_width_m / 2.0) / (111320.0 * math.cos(math.radians(lat)))
        min_lat, max_lat = lat - dlat, lat + dlat
        min_lon, max_lon = lon - dlon, lon + dlon
        try:
            query = f"""
            [out:json][timeout:25];
            (
              node["building"]({min_lat},{min_lon},{max_lat},{max_lon});
              way["building"]({min_lat},{min_lon},{max_lat},{max_lon});
              relation["building"]({min_lat},{min_lon},{max_lat},{max_lon});
              way["highway"]({min_lat},{min_lon},{max_lat},{max_lon});
              way["natural"="water"]({min_lat},{min_lon},{max_lat},{max_lon});
              way["waterway"]({min_lat},{min_lon},{max_lat},{max_lon});
            );
            out body;
            >;
            out skel qt;
            """
            headers = {'User-Agent': 'satellite-ai-fusion-3d/0.1'}
            endpoints = [
                "https://overpass.openstreetmap.fr/api/interpreter",
                "https://overpass-api.de/api/interpreter",
                "https://lz4.overpass-api.de/api/interpreter",
                "https://z.overpass-api.de/api/interpreter"
            ]
            r = None
            for endpoint in endpoints:
                try:
                    r = requests.post(endpoint, data={'data': query}, headers=headers, timeout=20)
                    if r.status_code == 200:
                        break
                except Exception as exc_ep:
                    print(f"Overpass endpoint {endpoint} failed: {exc_ep}")
            if r is None or r.status_code != 200:
                if r is not None:
                    r.raise_for_status()
                else:
                    raise Exception("All Overpass endpoints failed")
            data = r.json()
            nodes = {}
            ways = []
            for el in data.get('elements', []):
                if el.get('type') == 'node':
                    nodes[el['id']] = (el.get('lat'), el.get('lon'))
                elif el.get('type') == 'way':
                    ways.append(el)
            buildings = []
            roads = []
            water = []
            for way in ways:
                tags = way.get('tags', {})
                way_nodes = way.get('nodes', [])
                coords = [nodes[node_id] for node_id in way_nodes if node_id in nodes]
                if len(coords) < 2:
                    continue
                is_closed = len(coords) >= 3 and coords[0] == coords[-1]
                if is_closed:
                    wkt = f"POLYGON (({', '.join(f'{lon} {lat}' for lat, lon in coords)}))"
                else:
                    wkt = f"LINESTRING ({', '.join(f'{lon} {lat}' for lat, lon in coords)})"
                if 'building' in tags:
                    buildings.append({
                        'osm_id': f"way/{way.get('id')}",
                        'geometry_wkt': wkt,
                        'height': tags.get('height'),
                        'building_levels': tags.get('building:levels'),
                        'building': tags.get('building')
                    })
                elif 'highway' in tags:
                    roads.append({
                        'osm_id': f"way/{way.get('id')}",
                        'geometry_wkt': wkt,
                        'highway': tags.get('highway'),
                        'name': tags.get('name')
                    })
                elif ('natural' in tags and tags['natural'] == 'water') or 'waterway' in tags or 'water' in tags:
                    water.append({
                        'osm_id': f"way/{way.get('id')}",
                        'geometry_wkt': wkt,
                        'water': tags.get('water') or tags.get('natural') or tags.get('waterway')
                    })
            return buildings, roads, water
        except Exception as exc:
            print(f"Direct Overpass OSM fetch failed: {exc}. Trying fallback using osmnx if available.")
        try:
            import osmnx as ox
            dist = max(area_width_m, area_height_m) / 2.0
            buildings = []
            try:
                gdf_b = ox.features_from_point((lat, lon), tags={'building': True}, dist=dist)
                for idx, row in gdf_b.iterrows():
                    geom = row.geometry
                    if geom is None or geom.is_empty: continue
                    buildings.append({
                        'osm_id': str(idx),
                        'geometry_wkt': geom.wkt,
                        'height': row.get('height', None),
                        'building_levels': row.get('building:levels', None),
                        'building': row.get('building', None)
                    })
            except Exception:
                pass
            roads = []
            try:
                gdf_r = ox.features_from_point((lat, lon), tags={'highway': True}, dist=dist)
                for idx, row in gdf_r.iterrows():
                    geom = row.geometry
                    if geom is None or geom.is_empty: continue
                    roads.append({
                        'osm_id': str(idx),
                        'geometry_wkt': geom.wkt,
                        'highway': row.get('highway', None),
                        'name': row.get('name', None)
                    })
            except Exception:
                pass
            water = []
            try:
                gdf_w = ox.features_from_point((lat, lon), tags={'natural': 'water', 'waterway': True, 'water': True}, dist=dist)
                for idx, row in gdf_w.iterrows():
                    geom = row.geometry
                    if geom is None or geom.is_empty: continue
                    water.append({
                        'osm_id': str(idx),
                        'geometry_wkt': geom.wkt,
                        'water': row.get('water', None) or row.get('natural', None) or row.get('waterway', None)
                    })
            except Exception:
                pass
            return buildings, roads, water
        except Exception as exc2:
            print(f"Fallback OSM fetch failed: {exc2}")
            return [], [], []

    def fetch_elevation_data(self, *, lat, lon, area_width_m, area_height_m):
        dlat = (area_height_m / 2.0) / 111320.0
        dlon = (area_width_m / 2.0) / (111320.0 * math.cos(math.radians(lat)))
        min_lat, max_lat = lat - dlat, lat + dlat
        min_lon, max_lon = lon - dlon, lon + dlon
        lats = [min_lat + i * (max_lat - min_lat) / 4.0 for i in range(5)]
        lons = [min_lon + i * (max_lon - min_lon) / 4.0 for i in range(5)]
        locations = []
        for lt in lats:
            for ln in lons:
                locations.append({"latitude": float(lt), "longitude": float(ln)})
        elevation_url = 'https://api.open-elevation.com/api/v1/lookup'
        try:
            r = requests.post(
                elevation_url,
                json={"locations": locations},
                headers={'Accept': 'application/json', 'Content-Type': 'application/json'},
                timeout=15
            )
            if r.status_code == 200:
                return r.json()
        except Exception as e:
            print(f"Open-Elevation Grid POST failed: {e}")
        try:
            r = requests.get(f"{elevation_url}?locations={lat},{lon}", timeout=10)
            if r.status_code == 200:
                return r.json()
        except Exception as e:
            print(f"Open-Elevation Single GET failed: {e}")
        return None
