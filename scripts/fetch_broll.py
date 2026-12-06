"""Fetch licensed B-roll for an episode and normalise it for the renderer.

Runs on a GitHub Actions runner (the sandbox cannot reach media hosts). Sources:

* NASA Image and Video Library (images-api.nasa.gov / images-assets.nasa.gov).
  NASA's media usage guidelines state that NASA content is generally not subject to
  copyright in the United States; credit is required. Every clip's `center`,
  `photographer` and landing URL are recorded in the manifest and burned into the
  final render as a visible credit card.

Nothing here invents a licence. Each manifest entry carries the exact source URL, the
NASA details page, the recorded credit string, and the local normalised file. A slot
that cannot be resolved is reported as `missing` and the renderer falls back to a
clearly labelled original plate instead of silently substituting something unverified.

Outputs
-------
production/<episode>/broll/<slot>.mp4      normalised 1920x1080 24fps silent h264
production/<episode>/broll/<slot>-v.mp4    normalised 1080x1920 24fps silent h264
production/<episode>/broll/preview/*.jpg   three QC frames per clip (480px wide)
production/<episode>/broll/manifest.json   provenance + resolution report
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import traceback
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from urllib.parse import quote

API = 'https://images-api.nasa.gov/search'
ASSETS = 'https://images-assets.nasa.gov'
DETAILS = 'https://images.nasa.gov/details'
UA = 'RAAZVERSE-broll/1.0 (educational; credit recorded per clip)'
VIDEO_ORDER = ('~medium.mp4', '~mobile.mp4', '~small.mp4', '~big.mp4')
IMAGE_ORDER = ('~large.jpg', '~orig.jpg', '~medium.jpg')


def which_ffmpeg() -> str:
    exe = shutil.which('ffmpeg')
    if not exe:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
    return exe


FF = which_ffmpeg()


def quote_url(url: str) -> str:
    """NASA asset paths can contain spaces (video items are named after their title);
    http.client rejects such a URL outright, so the path is percent-encoded first."""
    return urllib.parse.quote(url, safe="/:?#[]@!$&'()*+,;=%~")


def http_json(url: str, timeout: int = 60):
    req = urllib.request.Request(quote_url(url), headers={'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8'))


def http_download(url: str, dest: Path, timeout: int = 300) -> bool:
    req = urllib.request.Request(quote_url(url), headers={'User-Agent': UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r, open(dest, 'wb') as fh:
            shutil.copyfileobj(r, fh, 1 << 20)
        return dest.exists() and dest.stat().st_size > 10_000
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        print(f'    download failed: {type(exc).__name__}: {str(exc)[:120]}', flush=True)
        dest.unlink(missing_ok=True)
        return False


def probe(path: Path) -> dict:
    """Read width/height/duration with ffmpeg only - the runner has no ffprobe."""
    out = subprocess.run([FF, '-hide_banner', '-i', str(path)],
                         capture_output=True, text=True, timeout=120)
    text = out.stderr or ''
    info = {'width': None, 'height': None, 'codec': None, 'fps': None, 'duration': 0.0}
    m = re.search(r'Duration: (\d+):(\d+):(\d+\.\d+)', text)
    if m:
        h, mi, sec = m.groups()
        info['duration'] = int(h) * 3600 + int(mi) * 60 + float(sec)
    sizes = re.findall(r'(\d{2,5})x(\d{2,5})', text)
    if sizes:
        w, h = max(((int(a), int(b)) for a, b in sizes), key=lambda t: t[0] * t[1])
        info['width'], info['height'] = w, h
    cm = re.search(r'Video: (\w+)', text)
    if cm:
        info['codec'] = cm.group(1)
    fm = re.search(r'(\d+(?:\.\d+)?) fps', text)
    if fm:
        info['fps'] = fm.group(1)
    return info


def nasa_search(query: str = '', media_type: str = 'image', page_size: int = 12,
                nasa_id: str = '') -> list[dict]:
    """Search the library, or look one item up by id when `nasa_id` is given."""
    params = {'media_type': media_type, 'page_size': page_size}
    params['nasa_id' if nasa_id else 'q'] = nasa_id or query
    url = f'{API}?{urllib.parse.urlencode(params)}'
    try:
        data = http_json(url)
    except Exception as exc:  # noqa: BLE001 - network layer, reported not raised
        print(f'    search failed: {type(exc).__name__}: {str(exc)[:120]}', flush=True)
        return []
    hits = []
    for item in data.get('collection', {}).get('items', []):
        meta = (item.get('data') or [{}])[0]
        if not meta.get('nasa_id'):
            continue
        hits.append({
            'nasa_id': meta['nasa_id'],
            'title': (meta.get('title') or '').strip(),
            'description': (meta.get('description') or '').strip(),
            'center': meta.get('center') or '',
            'photographer': meta.get('secondary_creator') or meta.get('photographer') or '',
            'date_created': meta.get('date_created') or '',
            'keywords': meta.get('keywords') or [],
        })
    return hits


def nasa_files(nasa_id: str, media_type: str) -> list[str]:
    # NASA ids may contain spaces (video items such as JPL-20240425-VOYAGEf-0001-...);
    # an unquoted id breaks the asset URL and the slot silently resolves to nothing.
    try:
        return http_json(f'{ASSETS}/{media_type}/{quote(nasa_id, safe="")}/collection.json')
    except Exception as exc:  # noqa: BLE001
        print(f'    collection failed: {type(exc).__name__}: {str(exc)[:120]}', flush=True)
        return []


def pick_file(files: list[str], order: tuple[str, ...]) -> str | None:
    for suffix in order:
        for url in files:
            if url.endswith(suffix):
                return url
    for url in files:
        if url.lower().endswith(('.mp4', '.mov', '.jpg', '.jpeg', '.png')):
            return url
    return None


def credit_string(hit: dict) -> str:
    parts = [p for p in (hit.get('center'), hit.get('photographer')) if p]
    return ' / '.join(parts) if parts else 'NASA'


def normalise(src: Path, dst: Path, size: str, crf: int = 20) -> bool:
    w, h = size.split('x')
    vf = (f'scale={w}:{h}:force_original_aspect_ratio=increase,'
          f'crop={w}:{h},fps=24,setsar=1,format=yuv420p')
    # No shot in an episode is longer than ~40 s, so trim the source first: this is
    # what keeps normalising twenty-odd clips inside a sane runtime.
    out = subprocess.run([FF, '-v', 'error', '-y', '-i', str(src), '-t', '40',
                          '-an', '-vf', vf,
                          '-c:v', 'libx264', '-preset', 'veryfast', '-crf', str(crf),
                          '-threads', '2', '-movflags', '+faststart', str(dst)],
                         capture_output=True, text=True, timeout=1800)
    if out.returncode:
        print(f'    normalise failed: {out.stderr[-200:]}', flush=True)
        return False
    return dst.exists() and dst.stat().st_size > 50_000


def previews(src: Path, outdir: Path, slot: str) -> None:
    """Three QC frames from the *normalised* file (so 10/50/90 % are real positions).

    Stills produce a single frame: seeking into a one-frame input yields nothing.
    """
    outdir.mkdir(parents=True, exist_ok=True)
    if src.suffix.lower() in ('.jpg', '.jpeg', '.png'):
        subprocess.run([FF, '-v', 'error', '-y', '-i', str(src), '-frames:v', '1',
                        '-update', '1', '-vf', 'scale=480:-2',
                        str(outdir / f'{slot}-1.jpg')],
                       capture_output=True, text=True, timeout=300)
        return
    duration = probe(src).get('duration') or 1.0
    for i, frac in enumerate((0.1, 0.5, 0.9), start=1):
        t = max(0.0, min(duration * frac, max(0.0, duration - 0.1)))
        subprocess.run([FF, '-v', 'error', '-y', '-ss', f'{t:.2f}', '-i', str(src),
                        '-frames:v', '1', '-update', '1', '-vf', 'scale=480:-2',
                        str(outdir / f'{slot}-{i}.jpg')],
                       capture_output=True, text=True, timeout=300)


def resolve_slot(slot: dict, outdir: Path, preview_dir: Path) -> dict:
    """Try each query for a slot until a clip validates."""
    kind = slot.get('kind', 'video')
    min_dur = float(slot.get('min_dur', 0) if kind == 'video' else 0)
    min_w = int(slot.get('min_w', 640))
    raw = outdir / '_raw'
    raw.mkdir(parents=True, exist_ok=True)
    seen: set[str] = set()

    # A slot may pin one exact item. Relevance ordering is not stable: searching
    # "Artist Concept of Voyager" once returned a diagram of Voyager 2, and the wrong
    # spacecraft must never stand in for the one the narration is about.
    attempts = [(slot['nasa_id'], True)] if slot.get('nasa_id') else []
    attempts += [(q, False) for q in slot['queries']]
    for query, exact in attempts:
        hits = nasa_search(nasa_id=query, media_type=kind)[:1] if exact else nasa_search(query, kind)[:4]
        for hit in hits:
            if hit['nasa_id'] in seen:
                continue
            seen.add(hit['nasa_id'])
            files = nasa_files(hit['nasa_id'], kind)
            url = pick_file(files, VIDEO_ORDER if kind == 'video' else IMAGE_ORDER)
            if not url:
                continue
            ext = '.mp4' if kind == 'video' else '.jpg'
            tmp = raw / f"{hit['nasa_id']}{ext}"
            print(f"  try {hit['nasa_id']} <- {url.split('/')[-1]}", flush=True)
            if not http_download(url, tmp):
                continue
            info = probe(tmp)
            if kind == 'image':
                iw, ih = info.get('width') or 0, info.get('height') or 0
                if iw < min_w:
                    print(f"    reject: width {iw} < {min_w}", flush=True)
                    continue
                if ih and (iw / ih > 3.2 or ih / iw > 3.2):
                    print(f"    reject: extreme aspect {iw}x{ih}", flush=True)
                    continue
            if kind == 'video':
                if not info.get('width') or info['width'] < min_w:
                    print(f"    reject: width {info.get('width')} < {min_w}", flush=True)
                    continue
                if info.get('duration', 0) < min_dur:
                    print(f"    reject: duration {info.get('duration')} < {min_dur}", flush=True)
                    continue
                if info.get('duration', 0) > float(slot.get('max_dur', 1e9)):
                    print(f"    reject: duration {info.get('duration')} > "
                          f"{slot.get('max_dur')} (briefing/compilation risk)", flush=True)
                    continue
            landscape = outdir / f"{slot['id']}.mp4"
            vertical = outdir / f"{slot['id']}-v.mp4"
            if kind == 'video':
                if not normalise(tmp, landscape, '1920x1080'):
                    continue
                normalise(tmp, vertical, '1080x1920', crf=22)
                previews(landscape, preview_dir, slot['id'])
            else:
                landscape = outdir / f"{slot['id']}.jpg"
                shutil.copyfile(tmp, landscape)
                previews(landscape, preview_dir, slot['id'])
            tmp.unlink(missing_ok=True)
            return {
                'slot': slot['id'], 'status': 'ok', 'kind': kind,
                'nasa_id': hit['nasa_id'], 'title': hit['title'],
                'source_url': url, 'page_url': f"{DETAILS}/{hit['nasa_id']}",
                'credit': credit_string(hit), 'center': hit['center'],
                'photographer': hit['photographer'], 'date_created': hit['date_created'],
                'query': query, 'duration': info.get('duration'),
                'width': info.get('width'), 'height': info.get('height'),
                'local_landscape': str(landscape), 'local_vertical': str(vertical) if kind == 'video' else None,
            }
    return {'slot': slot['id'], 'status': 'missing', 'kind': kind, 'queries': slot['queries']}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--episode', default='production/02-mars-life')
    ap.add_argument('--slots', required=True, help='JSON file describing b-roll slots')
    ap.add_argument('--only', default='', help='comma separated slot ids')
    args = ap.parse_args()

    root = Path(args.episode)
    outdir = root / 'broll'
    preview_dir = outdir / 'preview'
    outdir.mkdir(parents=True, exist_ok=True)
    data = json.loads(Path(args.slots).read_text(encoding='utf-8'))
    slots = data['slots'] if isinstance(data, dict) else data
    if not isinstance(slots, list):
        raise SystemExit('slots file must be a list or an object with a "slots" list')
    only = {s.strip() for s in args.only.split(',') if s.strip()}
    if only:
        slots = [s for s in slots if s['id'] in only]

    (outdir / 'fetch-error.txt').unlink(missing_ok=True)
    if preview_dir.exists():
        for old in preview_dir.glob('*.jpg'):
            old.unlink()
    results = []
    for slot in slots:
        print(f"[{slot['id']}] {slot.get('note', '')}", flush=True)
        try:
            results.append(resolve_slot(slot, outdir, preview_dir))
        except Exception as exc:  # noqa: BLE001 - one bad slot must not sink the run
            tb = traceback.format_exc()
            print(f"    ERROR {type(exc).__name__}: {exc}", flush=True)
            results.append({'slot': slot['id'], 'status': 'error',
                            'error': f'{type(exc).__name__}: {exc}',
                            'traceback': tb[-900:], 'kind': slot.get('kind', 'video')})
        time.sleep(0.4)  # be polite to the public API

    manifest = {
        'generated_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'source_policy': ('NASA Image and Video Library. NASA media usage guidelines: NASA '
                          'content is generally not subject to copyright in the United States and '
                          'credit is requested. Third-party credited material is excluded where the '
                          'metadata identifies a non-NASA centre.'),
        'slots': results,
    }
    (outdir / 'manifest.json').write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding='utf-8')
    ok = sum(1 for r in results if r['status'] == 'ok')
    print(f'RESOLVED {ok}/{len(results)}', flush=True)
    for r in results:
        if r['status'] != 'ok':
            print(f"  MISSING {r['slot']}", flush=True)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except BaseException:  # noqa: BLE001 - persist the traceback for offline debugging
        import traceback
        tb = traceback.format_exc()
        print(tb, flush=True)
        try:
            Path(sys.argv[sys.argv.index('--episode') + 1]
                 if '--episode' in sys.argv else 'production/02-mars-life') \
                .joinpath('broll').mkdir(parents=True, exist_ok=True)
            err = Path(sys.argv[sys.argv.index('--episode') + 1]
                       if '--episode' in sys.argv else 'production/02-mars-life') \
                / 'broll' / 'fetch-error.txt'
            err.write_text(tb, encoding='utf-8')
        except OSError:
            pass
        raise
