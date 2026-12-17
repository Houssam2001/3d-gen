"""Finite, complete terrain grids with explicit fallback status."""
import math
import requests
from geographic_imagery import geographic_bounds

def fetch_terrain(lat,lon,width_m,height_m,session=requests):
    west,south,east,north=geographic_bounds(lat,lon,width_m,height_m)
    positions=[(south+(north-south)*y/4,((west+(east-west)*x/4+180)%360)-180) for y in range(5) for x in range(5)]
    try:
        response=session.get('https://api.open-meteo.com/v1/elevation',params={'latitude':','.join(str(p[0]) for p in positions),'longitude':','.join(str(p[1]) for p in positions)},timeout=10)
        response.raise_for_status();values=response.json().get('elevation',[])
        if len(values)!=len(positions) or not all(v is not None and math.isfinite(float(v)) for v in values):raise ValueError('Incomplete elevation grid')
        return {'results':[{'latitude':p[0],'longitude':p[1],'elevation':float(v)} for p,v in zip(positions,values)],'source':'Open-Meteo Elevation API','attribution':'Copernicus DEM GLO-90 via Open-Meteo','status':'available'}
    except (requests.RequestException,ValueError,TypeError):pass
    return None
