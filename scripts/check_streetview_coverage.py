"""Record availability at candidate sites without downloading imagery."""
import argparse
import json
import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from streetview_coverage import check_coverage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sites', default='docs/streetview_candidate_sites.json')
    parser.add_argument('--output', default='outputs/workflow_review/streetview_coverage.json')
    parser.add_argument('--radius-m', type=int, default=50)
    args = parser.parse_args()
    sites = json.loads(Path(args.sites).read_text())
    records = []
    for site in sites:
        check = check_coverage(site['lat'], site['lon'], api_key=os.environ.get('GOOGLE_MAPS_API_KEY'), radius_m=args.radius_m)
        records.append({**site, 'coverage_check': check})
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(records, indent=2))
    print(f'Recorded {len(records)} sites to {output}')

if __name__ == '__main__':
    main()
