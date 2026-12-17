"""Extent-aware XYZ imagery. Every output pixel represents the requested ground box."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import math
import time
from pathlib import Path
import requests
from PIL import Image

MERCATOR_LIMIT = 85.05112878
ESRI = 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'


def geographic_bounds(lat, lon, width_m, height_m):
    if not all(math.isfinite(v) for v in (lat, lon, width_m, height_m)):
        raise ValueError('Coordinates and dimensions must be finite')
    if abs(lat) >= MERCATOR_LIMIT or abs(lon) > 180 or not 1 <= width_m <= 10000 or not 1 <= height_m <= 10000:
        raise ValueError('Use a local area between 1 and 10000 metres within Web Mercator latitude limits')
    dy = height_m / (2 * 111320.0)
    dx = width_m / (2 * 111320.0 * math.cos(math.radians(lat)))
    if lat - dy < -MERCATOR_LIMIT or lat + dy > MERCATOR_LIMIT:
        raise ValueError('Requested area extends outside the supported map latitude range')
    return (lon-dx, lat-dy, lon+dx, lat+dy)


def world_pixel(lon, lat, zoom):
    n = 256 * 2 ** zoom
    return ((lon+180)/360*n, (1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*n)


def tile_plan(lat, lon, width_m, height_m, zoom=18, max_size=1536):
    west, south, east, north = geographic_bounds(lat, lon, width_m, height_m)
    for z in range(zoom, -1, -1):
        left, top = world_pixel(west, north, z)
        right, bottom = world_pixel(east, south, z)
        x0, y0 = math.floor(left/256), math.floor(top/256)
        x1, y1 = math.ceil(right/256)-1, math.ceil(bottom/256)-1
        count = (x1-x0+1)*(y1-y0+1)
        if count <= 49 and max(right-left, bottom-top) <= max_size:
            break
    scale = min(1.0, max_size / max(right-left, bottom-top))
    return {'zoom': z, 'requested_zoom': zoom, 'bounds_wgs84_unwrapped': [west,south,east,north],
            'tile_range': [x0,y0,x1,y1], 'crop_px': [left-x0*256, top-y0*256, right-x0*256, bottom-y0*256],
            'output_size': [max(1, round((right-left)*scale)), max(1, round((bottom-top)*scale))],
            'tile_count': count, 'center_wgs84': [lat,lon],
            'area_m': [width_m,height_m], 'pixel_alignment': 'north_up_requested_extent'}


def collect_imagery(*, lat, lon, width_m, height_m, zoom, output_dir, cache_dir, provider_url=None, session=requests):
    out=Path(output_dir);out.mkdir(parents=True,exist_ok=True)
    providers=[provider_url] if provider_url else [ESRI, ESRI.replace('server.arcgisonline.com','services.arcgisonline.com')]
    errors=[]
    deadline=time.monotonic()+45
    current_zoom=zoom
    for _ in range(3):
        plan=tile_plan(lat,lon,width_m,height_m,current_zoom)
        z=plan['zoom'];x0,y0,x1,y1=plan['tile_range']
        provider=providers[0]
        cache=Path(cache_dir)/hashlib.sha256(provider.encode()).hexdigest()[:12];cache.mkdir(parents=True,exist_ok=True)
        def fetch(xy):
            x,y=xy;path=cache/f'z{z}_x{x % (2**z)}_y{y}.png'
            if path.exists():
                try:
                    with Image.open(path) as im: return x,y,im.convert('RGB'),str(path),True
                except (OSError,ValueError): path.unlink(missing_ok=True)
            for template in providers:
                remaining=deadline-time.monotonic()
                if remaining <= 0: return x,y,None,None,False
                try:
                    response=session.get(template.format(z=z,x=x % (2**z),y=y),timeout=min(8,remaining),headers={'User-Agent':'SatelliteAIFusion3D/1.1'})
                    response.raise_for_status()
                    with Image.open(io.BytesIO(response.content)) as im:
                        if im.size != (256,256):raise ValueError('Provider returned a non-tile image')
                        tile=im.convert('RGB')
                    tmp=path.with_suffix('.tmp');tile.save(tmp,format='PNG');tmp.replace(path)
                    return x,y,tile,str(path),False
                except (requests.RequestException,OSError,ValueError):continue
            return x,y,None,None,False
        coords=[(x,y) for y in range(y0,y1+1) for x in range(x0,x1+1)]
        with ThreadPoolExecutor(max_workers=4) as pool:tiles=list(pool.map(fetch,coords))
        missing=sum(t[2] is None for t in tiles)
        if missing:
            errors.append(f'zoom {z}: {missing}/{len(tiles)} tiles unavailable')
            if z == 0 or time.monotonic() >= deadline:break
            # Use a genuinely lower zoom on the next attempt, rather than repeating an auto-selected one.
            current_zoom=z-1
            continue
        mosaic=Image.new('RGB',((x1-x0+1)*256,(y1-y0+1)*256))
        for x,y,tile,_,_ in tiles:mosaic.paste(tile,((x-x0)*256,(y-y0)*256))
        crop=mosaic.transform(tuple(plan['output_size']),Image.Transform.EXTENT,tuple(plan['crop_px']),Image.Resampling.BICUBIC)
        path=out/'satellite_crop.png';crop.save(path)
        plan.update(requested_zoom=zoom,status='available',missing_tiles=0,cache_hits=sum(t[4] for t in tiles),
                    provider='custom_xyz' if provider_url else 'Esri World Imagery',fallback_attempts=errors,
                    attribution='Esri World Imagery and its imagery contributors' if not provider_url else 'Custom provider; check provider attribution',
                    imagery_capture_date=None)
        return [t[3] for t in tiles],str(path),plan
    raise RuntimeError('Satellite imagery could not be collected completely. Supply a georeferenced image or retry the provider. '+ '; '.join(errors))
