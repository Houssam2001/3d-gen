"""Verify default enhanced rendering on locations that have no site profile."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import json
import validate_locations as check
check.BASE=check.ROOT/'outputs/general_upgrade/live_cases'
CASES=[{'id':'sydney','lat':-33.857198,'lon':151.2151234,'width':250,'height':250},
       {'id':'new_york','lat':40.7484,'lon':-73.9857,'width':200,'height':200},
       {'id':'althorp_image_only','lat':52.2800647,'lon':-1.0018243,'width':500,'height':500}]
if __name__=='__main__':
 check.BASE.mkdir(parents=True,exist_ok=True)
 with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(check.run,CASES))
 (check.BASE/'results.json').write_text(json.dumps(results,indent=2))
 if any(r['status']!='passed' for r in results):raise SystemExit(1)
