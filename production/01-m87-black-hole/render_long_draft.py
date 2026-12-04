"""Render a labelled M87 review cut, NOT a finished or publishable documentary.

Requires Python 3, Pillow and imageio-ffmpeg. Scene stills are AI illustrations.
Only on-screen headings are included, not accurate transcript captions. Full
fact, rights, video and audio QC remain required before publication.
"""
from pathlib import Path
import re
import subprocess
import imageio_ffmpeg
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
TMP = Path('outputs/m87-render-cache')
OUT = ROOT / 'draft-long-REVIEW-ONLY.mp4'
FF = imageio_ffmpeg.get_ffmpeg_exe()
FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
SCENES = [
 ('01-hook.mp3', '02-horizon.png', 'THE SHADOW OF M87'),
 ('02-horizon.mp3', '02-horizon.png', 'THE EVENT HORIZON'),
 ('03-m87.mp3', '01-galaxy.png', 'M87  /  A DISTANT GALAXY'),
 ('03b-distance.mp3', '01-galaxy.png', 'DISTANCE AND RESOLUTION'),
 ('04-telescopes.mp3', '04-earth-network.png', 'AN EARTH-SIZED NETWORK'),
 ('04b-data.mp3', '03-observatories.png', 'FROM SIGNALS TO IMAGE'),
 ('05-shadow.mp3', '02-horizon.png', 'SHADOW IS NOT HORIZON'),
 ('06-discovery.mp3', '03-observatories.png', 'EVIDENCE AND OPEN QUESTIONS'),
 ('06b-uncertainty.mp3', '04-earth-network.png', 'OBSERVATION OR ILLUSTRATION?'),
 ('07-payoff.mp3', '02-horizon.png', 'THE ANSWER AND THE NEXT QUESTION'),
]


def duration(path):
    r = subprocess.run([FF, '-hide_banner', '-i', str(path), '-f', 'null', '-'], capture_output=True, text=True, timeout=120)
    m = re.search(r'Duration: (\d+):(\d+):(\d+(?:\.\d+)?)', r.stderr)
    if r.returncode or not m: raise RuntimeError('Audio duration/decode failed: ' + path.name)
    h, mm, s = m.groups()
    return int(h)*3600+int(mm)*60+float(s)


def main():
    TMP.mkdir(parents=True, exist_ok=True)
    if not Path(FONT).is_file(): raise RuntimeError('Missing DejaVu Sans Bold font')
    durations = []
    for n, (audio, image, title) in enumerate(SCENES):
        sec = duration(ROOT/'voice'/audio); durations.append(sec)
        imagepath = TMP/f'frame-{n:02}.jpg'
        im = ImageOps.fit(Image.open(ROOT/'visuals'/image).convert('RGB'), (1980,1140), method=Image.Resampling.LANCZOS)
        im.save(imagepath, quality=90)
        part = TMP/f'part-{n:02}.mp4'
        # Motion/cuts and labelled synthetic visual, not a replacement for sourced footage.
        vf = (f"crop=1920:1080:x='30+24*sin(t/7+{n})':y='30+20*cos(t/9+{n})',"
              "drawbox=x=0:y=0:w=iw:h=108:color=0x101B31@0.78:t=fill,"
              "drawbox=x=0:y=914:w=iw:h=166:color=0x101B31@0.78:t=fill,"
              f"drawtext=fontfile={FONT}:text='RAAZVERSE':fontsize=39:fontcolor=0xF2B84B:x=68:y=34,"
              f"drawtext=fontfile={FONT}:text='{title}':fontsize=42:fontcolor=white:x=68:y=958,"
              f"drawtext=fontfile={FONT}:text='AI ILLUSTRATION  /  REVIEW CUT':fontsize=22:fontcolor=0xABD9EA:x=w-tw-65:y=42")
        subprocess.run([FF,'-v','error','-y','-loop','1','-framerate','24','-i',str(imagepath),'-t',f'{sec:.3f}',
                        '-vf',vf,'-an','-c:v','libx264','-preset','ultrafast','-crf','29','-pix_fmt','yuv420p',
                        '-threads','2',str(part)], check=True, timeout=600)
        print('Rendered scene', n+1, 'of',len(SCENES),flush=True)
    concat=TMP/'concat.txt'
    concat.write_text(''.join(f"file 'part-{i:02}.mp4'\n" for i in range(len(SCENES))))
    # Audio clips already assembled in correct order; original synthesized ambience is quiet under speech.
    subprocess.run([FF,'-v','error','-y','-f','concat','-safe','1','-i',str(concat),'-i',str(ROOT/'voice/narration-draft.mp3'),
                    '-stream_loop','-1','-i',str(ROOT/'audio/mystery-bed.mp3'),'-filter_complex',
                    '[1:a]volume=1[voice];[2:a]volume=0.08[music];[voice][music]amix=inputs=2:duration=first:dropout_transition=2,alimiter=limit=0.95[a]',
                    '-map','0:v','-map','[a]','-c:v','copy','-c:a','aac','-b:a','160k','-shortest','-movflags','+faststart',str(OUT)],check=True,timeout=600)
    check=subprocess.run([FF,'-v','error','-xerror','-i',str(OUT),'-f','null','-'],capture_output=True,timeout=600)
    if check.returncode: raise RuntimeError('Output failed full decode')
    print('Review render:', OUT, 'approx seconds', round(sum(durations),2), 'bytes',OUT.stat().st_size, 'decode OK', flush=True)


if __name__ == '__main__': main()
