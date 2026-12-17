"""Query-scoped Street View metadata checks; errors never imply missing imagery."""
from datetime import datetime, timezone
import math
import requests

METADATA_URL = 'https://maps.googleapis.com/maps/api/streetview/metadata'


def check_coverage(lat, lon, *, api_key=None, radius_m=50, source='outdoor', session=requests):
    if not math.isfinite(lat) or not math.isfinite(lon) or abs(lat) > 90 or abs(lon) > 180:
        raise ValueError('Invalid coordinates')
    if radius_m < 0 or source not in {'outdoor', 'default'}:
        raise ValueError('Invalid radius or source')
    result = {'lat': lat, 'lon': lon, 'radius_m': radius_m, 'source': source,
              'checked_at_utc': datetime.now(timezone.utc).isoformat(),
              'metadata_reference': 'https://developers.google.com/maps/documentation/streetview/metadata',
              'status': 'not_checked', 'api_status': None}
    if not api_key:
        result['reason'] = 'No GOOGLE_MAPS_API_KEY supplied; absence has not been established.'
        return result
    try:
        response = session.get(METADATA_URL, params={
            'location': f'{lat},{lon}', 'radius': radius_m, 'source': source, 'key': api_key
        }, timeout=15)
        # Do not serialize exception strings or request URLs: they can contain the key.
        if response.status_code != 200:
            result.update(status='unknown', http_status=response.status_code)
            return result
        data = response.json()
        status = data.get('status', 'UNKNOWN_ERROR')
        result['api_status'] = status
        if status == 'OK':
            result.update(status='available', panorama_id=data.get('pano_id'),
                          imagery_date=data.get('date'), panorama_location=data.get('location'))
        elif status == 'ZERO_RESULTS':
            result.update(status='unavailable_within_query', reason='No panorama returned for this point, radius and source at the recorded time.')
        else:
            result.update(status='unknown', reason='Metadata API did not establish coverage.')
    except (requests.RequestException, ValueError):
        result.update(status='unknown', reason='Network or metadata parsing failure.')
    return result
