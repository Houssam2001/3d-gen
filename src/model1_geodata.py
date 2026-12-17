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
    scraped_images: list[str] = None
    scraped_images_analysis: list[dict[str, Any]] = None
    imagery_metadata: dict[str, Any] = None
    source_status: dict[str, Any] = None
    def to_dict(self): return asdict(self)

class GeospatialDataCollectionModel:
    ESRI_TEMPLATE='https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'
    def run(self, *, image_path=None, lat, lon, area_width_m, area_height_m, download_tiles=True, tile_grid=3, zoom=18, tile_provider_url=None, cache_dir='cache/tiles', use_osm=True, scrape_images=True, scrape_cache_dir='cache/scraped_images', max_scrape_images=24, collect_elevation=True, output_dir="outputs"):
        from geographic_imagery import collect_imagery, geographic_bounds
        from osm_context import fetch_context
        from terrain_data import fetch_terrain
        from concurrent.futures import ThreadPoolExecutor
        from utils import save_json
        bounds = geographic_bounds(lat, lon, area_width_m, area_height_m)
        downloaded=[]; mosaic=None
        imagery_metadata={'status':'supplied_image','bounds_wgs84_unwrapped':list(bounds),
                          'pixel_alignment':'user_declared_north_up_extent','imagery_capture_date':None}
        if not image_path:
            if not download_tiles:
                raise ValueError('No input image or satellite download enabled. Supply --image or enable satellite downloads.')
            downloaded,mosaic,imagery_metadata=collect_imagery(
                lat=lat,lon=lon,width_m=area_width_m,height_m=area_height_m,zoom=zoom,
                output_dir=output_dir,cache_dir=cache_dir,provider_url=tile_provider_url)
            image_path=mosaic
        with Image.open(image_path) as img: w,h=img.size
        osm_buildings=[];osm_roads=[];osm_water=[];elevation_data=None
        source_status={'imagery':imagery_metadata,'osm':{'status':'disabled'},'terrain':{'status':'disabled'}}
        with ThreadPoolExecutor(max_workers=2) as pool:
            osm_future=pool.submit(fetch_context,lat,lon,area_width_m,area_height_m,Path(cache_dir).parent/'osm') if use_osm else None
            terrain_future=pool.submit(fetch_terrain,lat,lon,area_width_m,area_height_m) if collect_elevation else None
            if osm_future:
                osm_buildings,osm_roads,osm_water,source_status['osm']=osm_future.result()
            if terrain_future:
                elevation_data=terrain_future.result()
                source_status['terrain']={'status':'available' if elevation_data else 'unavailable',
                    'source':elevation_data.get('source') if elevation_data else None,
                    'warning':None if elevation_data else 'Terrain data unavailable; a flat ground plane is used.'}
        save_json(Path(output_dir)/'geographic_sources.json',{'imagery':imagery_metadata,
            'osm_buildings':osm_buildings,'osm_roads':osm_roads,'osm_water':osm_water,'elevation':elevation_data,'status':source_status})
        scraped_images = []
        scraped_images_analysis = []
        if scrape_images:
            place_name = self.get_place_name(lat, lon)
            if place_name:
                print(f"Resolved location name to: {place_name}")
                scraped_data = self.scrape_place_images(place_name, scrape_cache_dir, max_images=max_scrape_images, center_lat=lat, center_lon=lon)
                scraped_images = [item["path"] for item in scraped_data]
                
                # Perform local AI analysis on all scraped images
                try:
                    from ai_image_analyzer import AIImageAnalyzer
                    analyzer = AIImageAnalyzer()
                    for item in scraped_data:
                        img_path = item["path"]
                        analysis = analyzer.analyze_image(img_path, image_path)
                        
                        img_lat = item["lat"]
                        img_lon = item["lon"]
                        analysis.update({key: value for key, value in item.items() if key != "path"})
                        analysis["image_path"] = img_path
                        analysis["lat"] = img_lat
                        analysis["lon"] = img_lon
                        
                        px = None
                        py = None
                        if img_lat is not None and img_lon is not None:
                            dy_m = (img_lat - lat) * 111320.0
                            dx_m = (img_lon - lon) * (111320.0 * math.cos(math.radians(lat)))
                            
                            dy_px = dy_m / (area_height_m / max(h, 1))
                            dx_px = dx_m / (area_width_m / max(w, 1))
                            
                            px = int(w / 2.0 + dx_px)
                            py = int(h / 2.0 - dy_px)
                            
                        analysis["pixel_x"] = px
                        analysis["pixel_y"] = py
                        
                        scraped_images_analysis.append(analysis)
                        print(f"AI Analysis - {analysis.get('image_name', Path(img_path).name)}: Purpose='{analysis['purpose']}', Helpfulness={analysis['helpfulness']}, Similarity={analysis['similarity_score']:.3f}, Pixel_Coord=({px}, {py})")
                except Exception as analyzer_err:
                    print(f"AI image analysis failed: {analyzer_err}")
            else:
                print("Could not resolve location name for image scraping.")
                
        return GeoContext(lat, lon, area_width_m, area_height_m, w, h, area_width_m/max(w,1), area_height_m/max(h,1), osm_buildings, downloaded, mosaic, osm_roads, osm_water, elevation_data, scraped_images, scraped_images_analysis, imagery_metadata, source_status)

    def get_place_name(self, lat, lon):
        query = f"""
        [out:json][timeout:15];
        (
          node(around:500, {lat}, {lon})["name"];
          way(around:500, {lat}, {lon})["name"];
        );
        out tags;
        """
        headers = {'User-Agent': 'satellite-ai-fusion-3d/0.1'}
        endpoints = [
            "https://overpass.openstreetmap.fr/api/interpreter",
            "https://overpass-api.de/api/interpreter",
            "https://lz4.overpass-api.de/api/interpreter",
            "https://z.overpass-api.de/api/interpreter"
        ]
        candidates = []
        for endpoint in endpoints:
            try:
                r = requests.post(endpoint, data={'data': query}, headers=headers, timeout=15)
                if r.status_code == 200:
                    data = r.json()
                    elements = data.get('elements', [])
                    for el in elements:
                        tags = el.get('tags', {})
                        name = tags.get('name')
                        if not name:
                            continue
                        score = 0
                        if 'historic' in tags or 'heritage' in tags:
                            score += 10
                        if 'building' in tags and tags['building'] != 'yes':
                            score += 8
                        if 'tourism' in tags:
                            score += 6
                        if 'amenity' in tags:
                            score += 4
                        if 'place' in tags and tags['place'] in ['locality', 'hamlet', 'village', 'town']:
                            score += 3
                        candidates.append((score, name))
                    break
            except Exception as e:
                print(f"Failed to fetch place name from Overpass endpoint {endpoint}: {e}")
        
        if candidates:
            candidates.sort(key=lambda x: x[0], reverse=True)
            return candidates[0][1]
        return None

    def scrape_place_images(self, place_name, output_dir, max_images=24, center_lat=None, center_lon=None):
        out_path = Path(output_dir)
        ensure_dir(out_path)
        
        url = "https://commons.wikimedia.org/w/api.php"
        headers = {
            "User-Agent": "SatelliteAIFusion3D/1.0 (https://github.com/houssammachmechh/satellite_ai_fusion_3d; contact@satellite-ai-fusion-3d.org) Python/3.13 requests/2.31.0"
        }
        
        scraped_data = []
        seen_filenames = set()
        
        def add_image_from_title(title, source_label):
            lower_title = title.lower()
            if not any(ext in lower_title for ext in ['.jpg', '.jpeg', '.png']):
                return False

            img_params = {
                "action": "query",
                "prop": "coordinates|imageinfo",
                "titles": title,
                "iiprop": "url|mime|size|extmetadata",
                "format": "json"
            }
            try:
                r_img = requests.get(url, params=img_params, headers=headers, timeout=10)
                if r_img.status_code != 200:
                    return False
                img_data = r_img.json()
                pages = img_data.get("query", {}).get("pages", {})
                for pid, pinfo in pages.items():
                    coords = pinfo.get("coordinates", [])
                    img_lat = None
                    img_lon = None
                    if coords:
                        img_lat = coords[0].get("lat")
                        img_lon = coords[0].get("lon")

                    if center_lat is not None and center_lon is not None and img_lat is not None and img_lon is not None:
                        dist = math.sqrt((img_lat - center_lat)**2 + (img_lon - center_lon)**2)
                        if dist > 0.08:
                            print(f"Skipping {source_label} image {title} - too far from target (dist={dist:.4f} degrees)")
                            continue

                    img_info = pinfo.get("imageinfo", [])
                    if not img_info or 'url' not in img_info[0]:
                        continue
                    info = img_info[0]
                    if info.get("mime") and not str(info.get("mime")).startswith("image/"):
                        continue
                    img_url = info['url']
                    file_name = Path(img_url).name
                    if file_name in seen_filenames:
                        return False
                    seen_filenames.add(file_name)

                    dest_path = out_path / file_name
                    print(f"Scraping {source_label} image: {img_url} -> {dest_path}")
                    try:
                        r_dl = requests.get(img_url, headers=headers, timeout=25)
                        if r_dl.status_code == 200 and len(r_dl.content) > 1024:
                            dest_path.write_bytes(r_dl.content)
                            scraped_data.append({
                                "path": str(dest_path),
                                "lat": img_lat,
                                "lon": img_lon,
                                "source": source_label,
                                "title": title,
                                "source_url": info.get("descriptionurl"),
                                "download_url": img_url,
                                "licence_metadata": info.get("extmetadata", {}),
                                "retrieved_at_utc": __import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat()
                            })
                            return True
                    except Exception as dl_err:
                        print(f"Failed to download {source_label} image {img_url}: {dl_err}")
            except Exception as img_err:
                print(f"Failed to resolve Wikimedia image {title}: {img_err}")
            return False

        # Try geosearch first if coordinates are available to get all local geocoded images.
        if center_lat is not None and center_lon is not None:
            for radius in [1000, 2500, 5000, 10000]:
                if len(scraped_data) >= max_images:
                    break
                geosearch_params = {
                    "action": "query",
                    "list": "geosearch",
                    "gscoord": f"{center_lat}|{center_lon}",
                    "gsradius": radius,
                    "gsnamespace": 6,
                    "gslimit": min(max_images * 2, 500),
                    "format": "json"
                }
                try:
                    print(f"Performing Wikimedia geosearch within {radius}m near Lat={center_lat}, Lon={center_lon}...")
                    r = requests.get(url, params=geosearch_params, headers=headers, timeout=15)
                    if r.status_code == 200:
                        data = r.json()
                        results = data.get("query", {}).get("geosearch", [])
                        print(f"Geosearch found {len(results)} candidate files.")
                        for res in results:
                            add_image_from_title(res["title"], f"wikimedia_geosearch_{radius}m")
                            if len(scraped_data) >= max_images:
                                return scraped_data
                except Exception as e:
                    print(f"Geosearch query failed: {e}")

        queries = [
            place_name,
            f"{place_name} aerial",
            f"{place_name} map",
            f"{place_name} satellite",
            f"{place_name} building",
            f"{place_name} architecture",
            f"{place_name} facade",
            f"{place_name} roof",
            f"{place_name} street view",
            f"{place_name} view"
        ]
        
        for q in queries:
            if len(scraped_data) >= max_images:
                break
                
            search_params = {
                "action": "query",
                "list": "search",
                "srsearch": q,
                "srnamespace": 6,
                "srlimit": max_images,
                "format": "json"
            }
            
            try:
                r = requests.get(url, params=search_params, headers=headers, timeout=15)
                if r.status_code == 200:
                    data = r.json()
                    results = data.get("query", {}).get("search", [])
                    for res in results:
                        add_image_from_title(res["title"], f"wikimedia_search:{q}")
                        if len(scraped_data) >= max_images:
                            return scraped_data
            except Exception as e:
                print(f"Failed search query '{q}': {e}")
                
        return scraped_data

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
