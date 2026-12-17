"""Bounded OSM collection and geometry decoding, including relation courtyards."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import requests
from shapely.geometry import Polygon, LineString
from shapely.ops import polygonize, unary_union
from geographic_imagery import geographic_bounds


def parse_elements(data):
    buildings=[];roads=[];water=[];member_ways=set()
    def coords(geometry):
        return [(p['lon'],p['lat']) for p in geometry if p and 'lon' in p and 'lat' in p]
    def record(el,geom,kind):
        tags=el.get('tags',{})
        return {'osm_id':f"{el['type']}/{el['id']}",'geometry_wkt':geom.wkt,
                'building_part':tags.get('building:part'),'min_height':tags.get('min_height'),
                'historic':tags.get('historic'),'man_made':tags.get('man_made'),'tower_type':tags.get('tower:type'),'building_material':tags.get('building:material'),
                'building_colour':tags.get('building:colour'),'roof_material':tags.get('roof:material'),
                'roof_colour':tags.get('roof:colour'),'roof_direction':tags.get('roof:direction'),
                'roof_orientation':tags.get('roof:orientation'),'roof_angle':tags.get('roof:angle'),
                'roof_levels':tags.get('roof:levels'),'height':tags.get('height'),'building_levels':tags.get('building:levels'),
                'building':tags.get('building'),'name':tags.get('name'),
                'roof_shape':tags.get('roof:shape'),'roof_height':tags.get('roof:height'),
                'highway':tags.get('highway'),'water':tags.get('water') or tags.get('waterway') or tags.get('natural'),
                'source':'OpenStreetMap','feature_type':kind}
    for el in data.get('elements',[]):
        if el.get('type')!='relation' or not (el.get('tags',{}).get('building') or el.get('tags',{}).get('building:part')) or el.get('tags',{}).get('type')=='building':continue
        outer=[];inner=[];members=[]
        for member in el.get('members',[]):
            points=coords(member.get('geometry',[]))
            if len(points)<2:continue
            (inner if member.get('role')=='inner' else outer).append(LineString(points))
            members.append(member.get('ref'))
        if not outer:continue
        exterior=unary_union(list(polygonize(unary_union(outer))))
        if inner:exterior=exterior.difference(unary_union(list(polygonize(unary_union(inner)))))
        if not exterior.is_empty and exterior.geom_type in {'Polygon','MultiPolygon'}:
            buildings.append(record(el,exterior,'building'));member_ways.update(members)
    for el in data.get('elements',[]):
        if el.get('type')!='way' or (el.get('id') in member_ways and not el.get('tags',{}).get('building:part')):continue
        tags=el.get('tags',{});points=coords(el.get('geometry',[]))
        if len(points)<2:continue
        closed=len(points)>=4 and points[0]==points[-1]
        geom=Polygon(points).buffer(0) if closed else LineString(points)
        if geom.is_empty:continue
        if (tags.get('building') or tags.get('building:part')) and closed:buildings.append(record(el,geom,'building'))
        elif tags.get('highway'):roads.append(record(el,geom,'road'))
        elif tags.get('waterway') or tags.get('natural')=='water':water.append(record(el,geom,'water'))
    return buildings,roads,water


def expand_map_geometry(data):
    """Resolve the standard OSM map API's node references without flattening relations."""
    nodes={e['id']:{'lon':e['lon'],'lat':e['lat']} for e in data.get('elements',[]) if e.get('type')=='node'}
    ways={}
    for element in data.get('elements',[]):
        if element.get('type')=='way':
            refs=element.get('nodes',[])
            if refs and all(ref in nodes for ref in refs):
                element['geometry']=[nodes[ref] for ref in refs]
                ways[element['id']]=element['geometry']
    for element in data.get('elements',[]):
        if element.get('type')=='relation':
            for member in element.get('members',[]):
                if member.get('type')=='way' and member.get('ref') in ways:
                    member['geometry']=ways[member['ref']]
    return data


def fetch_context(lat,lon,width_m,height_m,cache_dir,session=requests):
    bounds=geographic_bounds(lat,lon,width_m,height_m)
    west,south,east,north=bounds
    # Split antimeridian boxes; Overpass bounding boxes must remain inside [-180,180].
    boxes=[(south,west,north,east)]
    if east>180:boxes=[(south,west,north,180),(south,-180,north,east-360)]
    if west<-180:boxes=[(south,west+360,north,180),(south,-180,north,east)]
    queries=[]
    for b in boxes:
        bbox=','.join(map(str,b))
        queries.extend(f'{selector}({bbox});' for selector in ['way["building"]','relation["building"]','way["building:part"]','relation["building:part"]','way["highway"]','way["natural"="water"]','way["waterway"]'])
    query='[out:json][timeout:12];('+''.join(queries)+');out geom;'
    cache=Path(cache_dir);cache.mkdir(parents=True,exist_ok=True)
    path=cache/(hashlib.sha256(query.encode()).hexdigest()+'.json')
    error=[]
    headers={'User-Agent':'SatelliteAIFusion3D/1.1 (local academic 3D reconstruction prototype)', 'Accept':'application/json'}
    # The primary OSM map API avoids overloaded Overpass servers for small local areas.
    if len(boxes)==1 and (east-west)*(north-south)<=0.1:
        try:
            endpoint='https://api.openstreetmap.org/api/0.6/map.json'
            response=session.get(endpoint,params={'bbox':f'{west},{south},{east},{north}'},headers=headers,timeout=15)
            response.raise_for_status();data=expand_map_geometry(response.json())
            buildings,roads,water=parse_elements(data)
            snapshot={'retrieved_at_utc':datetime.now(timezone.utc).isoformat(),'endpoint':endpoint,'data':data}
            path.write_text(json.dumps(snapshot))
            return buildings,roads,water,{'status':'available' if data.get('elements') else 'empty',
                'source':'OpenStreetMap','endpoint':endpoint,'snapshot':str(path),'retrieved_at_utc':snapshot['retrieved_at_utc']}
        except (requests.RequestException,ValueError,TypeError,KeyError):error.append('OSM map API unavailable')
    for endpoint in ['https://overpass-api.de/api/interpreter','https://overpass.kumi.systems/api/interpreter']:
        try:
            response=session.post(endpoint,data={'data':query},headers=headers,timeout=16)
            response.raise_for_status();data=response.json()
            if 'elements' not in data or data.get('remark'):raise ValueError('Incomplete Overpass result')
            buildings,roads,water=parse_elements(data)
            snapshot={'retrieved_at_utc':datetime.now(timezone.utc).isoformat(),'endpoint':endpoint,'data':data}
            path.write_text(json.dumps(snapshot))
            return buildings,roads,water,{'status':'available' if data['elements'] else 'empty','source':'OpenStreetMap','endpoint':endpoint,'snapshot':str(path),'retrieved_at_utc':snapshot['retrieved_at_utc']}
        except (requests.RequestException,ValueError,KeyError,TypeError):error.append('OSM endpoint unavailable or incomplete')
    if path.exists():
        try:
            snapshot=json.loads(path.read_text());buildings,roads,water=parse_elements(snapshot['data'])
            return buildings,roads,water,{'status':'cached','source':'OpenStreetMap','snapshot':str(path),'retrieved_at_utc':snapshot.get('retrieved_at_utc'),'warning':'Live OSM unavailable; using the dated saved response.'}
        except (ValueError,KeyError,TypeError):pass
    return [],[],[],{'status':'unavailable','source':'OpenStreetMap','warning':'No OSM response; image heuristics are unverified.'}
