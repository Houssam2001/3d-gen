"""Accept ordinary names, coordinate pairs and full Google Maps URLs."""
import math
import re
from urllib.parse import urlparse, parse_qs, unquote

PAIR=r'(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)'

def coordinates_from_text(value):
    value=unquote(value.strip())
    match=re.fullmatch(PAIR,value)
    if not match and value.startswith(('https://','http://')):
        parsed=urlparse(value)
        if not (parsed.hostname or '').endswith(('.google.com','.google.co.uk')) and parsed.hostname not in {'google.com','google.co.uk','maps.google.com'}:
            return None
        # Place coordinates take precedence over the viewport centre when both are present.
        match=re.search(r'!3d(-?\d+(?:\.\d+)?)!4d(-?\d+(?:\.\d+)?)',value)
        if not match:match=re.search('@'+PAIR,value)
        if not match:
            params=parse_qs(parsed.query)
            for key in ('q','query','ll','center'):
                match=re.fullmatch(PAIR,params.get(key,[''])[0])
                if match:break
    if not match:return None
    lat,lon=map(float,match.groups())
    if not math.isfinite(lat) or not math.isfinite(lon) or abs(lat)>=85.05112878 or abs(lon)>180:
        raise ValueError('Location coordinates are outside supported map limits')
    return lat,lon
