"""Print a human-readable summary of a resolved B-roll manifest, including any errors."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--episode', default='production/02-mars-life')
    args = ap.parse_args()
    broll = Path(args.episode) / 'broll'
    err = broll / 'fetch-error.txt'
    if err.exists():
        print('=== fetch-error.txt ===')
        print(err.read_text(encoding='utf-8')[-3000:])
    mf = broll / 'manifest.json'
    if not mf.exists():
        print('no manifest produced')
        return 0
    m = json.loads(mf.read_text(encoding='utf-8'))
    ok = [s for s in m['slots'] if s['status'] == 'ok']
    bad = [s for s in m['slots'] if s['status'] != 'ok']
    print(f"resolved {len(ok)}/{len(m['slots'])}")
    for s in ok:
        print(f"  {s['slot']:24} {float(s.get('duration') or 0):6.1f}s "
              f"{s.get('width')}x{s.get('height')}  {s['credit']}  <- {s['nasa_id']}")
    for s in bad:
        print(f"  {s['status'].upper():8} {s['slot']}: {s.get('error', '')}")
        if s.get('traceback'):
            print('    ' + s['traceback'].strip().replace('\n', '\n    ')[-700:])
    previews = sorted((broll / 'preview').glob('*.jpg'))
    print(f'preview frames: {len(previews)}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
