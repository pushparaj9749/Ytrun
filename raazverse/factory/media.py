"""Optional local media utilities. No third-party assets are fetched."""
import json
import shutil
import subprocess
from pathlib import Path


def tools_available():
    return {name: bool(shutil.which(name)) for name in ('ffmpeg', 'ffprobe')}


def probe(path):
    if not Path(path).is_file(): raise ValueError('media file not found')
    if not shutil.which('ffprobe'): raise RuntimeError('ffprobe unavailable')
    result = subprocess.run(['ffprobe', '-v', 'error', '-show_format', '-show_streams', '-of', 'json', str(path)],
                            capture_output=True, text=True, check=True, timeout=30)
    return json.loads(result.stdout)


def check_video(path, fmt):
    if fmt not in ('short', 'long'): raise ValueError('invalid format')
    data = probe(path)
    streams = data.get('streams', [])
    videos = [s for s in streams if s.get('codec_type') == 'video']
    audio = [s for s in streams if s.get('codec_type') == 'audio']
    errors = []
    if not videos: errors.append('video stream missing')
    if not audio: errors.append('audio stream missing')
    try: duration = float(data.get('format', {}).get('duration', 0))
    except (ValueError, TypeError): duration = 0
    low, high = (30, 60) if fmt == 'short' else (360, 600)
    if not low <= duration <= high: errors.append('duration out of range')
    if videos:
        width, height = videos[0].get('width', 0), videos[0].get('height', 0)
        if not width or not height or abs(width / height - (9/16 if fmt == 'short' else 16/9)) > .01:
            errors.append('incorrect aspect ratio')
    if not shutil.which('ffmpeg'): errors.append('ffmpeg unavailable: decode not checked')
    elif subprocess.run(['ffmpeg', '-v', 'error', '-xerror', '-i', str(path), '-f', 'null', '-'],
                        capture_output=True, timeout=600).returncode:
        errors.append('decode failed')
    return {'passed': not errors, 'errors': errors, 'duration': duration,
            'note': 'Stream/decode check only; silence, black frames, licence and factual integrity are not verified.'}


def synthesize_espeak(text, output, voice='hi', speed=150):
    if not text.strip(): raise ValueError('narration required')
    exe = shutil.which('espeak-ng')
    if not exe: raise RuntimeError('espeak-ng unavailable; narration pending')
    if type(speed) is not int or not 80 <= speed <= 450: raise ValueError('invalid speed')
    if not voice or any(not (c.isalnum() or c in '-_+') for c in voice): raise ValueError('invalid voice')
    out = Path(output)
    if out.suffix.lower() != '.wav': raise ValueError('espeak output must be WAV')
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([exe, '-v', voice, '-s', str(speed), '-w', str(out)], input=text,
                   text=True, check=True, capture_output=True, timeout=600)
    if not out.is_file() or out.stat().st_size <= 44: raise RuntimeError('empty audio output')
    return str(out)


def validate_asset(asset):
    """Reject missing provenance; self-attested metadata is not legal clearance."""
    required = ('source_url', 'creator', 'license', 'license_url', 'attribution', 'scene')
    return [f'{key} missing' for key in required if not isinstance(asset.get(key), str) or not asset[key].strip()]


def render_static(audio_path, output, fmt):
    """Minimal original solid-color video, no captions/music; not production approved."""
    if fmt not in ('short', 'long'): raise ValueError('invalid format')
    if not all(tools_available().values()): raise RuntimeError('ffmpeg and ffprobe required')
    info = probe(audio_path)
    if not any(s.get('codec_type') == 'audio' for s in info.get('streams', [])):
        raise ValueError('input audio stream missing')
    try: duration = float(info['format']['duration'])
    except (KeyError, ValueError, TypeError): raise ValueError('invalid audio duration') from None
    low, high = (30, 60) if fmt == 'short' else (360, 600)
    if not low <= duration <= high: raise ValueError('audio duration outside format limits')
    out = Path(output)
    if out.suffix.lower() != '.mp4': raise ValueError('output must be MP4')
    out.parent.mkdir(parents=True, exist_ok=True)
    size = '720x1280' if fmt == 'short' else '1280x720'
    # -t caps output; use separate file so a failed render cannot masquerade as success.
    temp = out.with_name(out.stem + '.partial.mp4')
    try:
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', f'color=c=0x101B31:s={size}:r=30',
                        '-i', str(audio_path), '-t', str(duration), '-c:v', 'libx264', '-pix_fmt', 'yuv420p',
                        '-c:a', 'aac', '-movflags', '+faststart', str(temp)], capture_output=True, check=True, timeout=1800)
        result = check_video(temp, fmt)
        if not result['passed']: raise RuntimeError('render did not pass basic media checks')
        temp.replace(out)
    finally:
        temp.unlink(missing_ok=True)
    return str(out)
