"""Add illustrative animated explainers and an attributed EHT observation to a review cut.

Not a publication renderer: missing verified subtitles, full editorial review and
rights clearance. Depends on the existing labelled review cut and imageio-ffmpeg.
"""
from pathlib import Path
import subprocess
import imageio_ffmpeg

ROOT=Path(__file__).resolve().parent
FF=imageio_ffmpeg.get_ffmpeg_exe()
FONT='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
source=ROOT/'draft-long-REVIEW-ONLY.mp4'
output=ROOT/'motion-review-REVIEW-ONLY.mp4'
clips=[('horizon-vs-shadow.mp4',45),('virtual-network.mp4',208),('cosmic-timeline.mp4',162)]
cmd=[FF,'-v','error','-y','-i',str(source)]
for name,_ in clips: cmd += ['-i',str(ROOT/'motion'/name)]
cmd += ['-loop','1','-framerate','24','-t','12','-i',str(ROOT/'visuals'/'eht-m87-eso1907a-reference.jpg')]
filters=[]; current='[0:v]'
for index,(_,start) in enumerate(clips,1):
    filters.append(f'[{index}:v]setpts=PTS-STARTPTS+{start}/TB[clip{index}]')
    filters.append(f"{current}[clip{index}]overlay=eof_action=pass:repeatlast=0:enable='between(t,{start},{start+12})'[base{index}]")
    current=f'[base{index}]'
start=340
filters.append(f"[4:v]scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=0x101b31,setsar=1,"
               f"drawbox=x=0:y=0:w=iw:h=96:color=0x101b31@0.9:t=fill,"
               f"drawtext=fontfile={FONT}:text='EHT RADIO OBSERVATION - M87*':fontcolor=white:fontsize=34:x=55:y=30,"
               f"drawbox=x=0:y=988:w=iw:h=92:color=0x101b31@0.9:t=fill,"
               f"drawtext=fontfile={FONT}:text='Credit - EHT Collaboration  -  CC BY 4.0':fontcolor=white:fontsize=27:x=55:y=1015,"
               f"setpts=PTS-STARTPTS+{start}/TB[observation]")
filters.append(f"{current}[observation]overlay=eof_action=pass:repeatlast=0:enable='between(t,{start},{start+12})'[out]")
cmd += ['-filter_complex',';'.join(filters),'-map','[out]','-map','0:a','-c:v','libx264','-preset','veryfast',
        '-crf','30','-threads','2','-pix_fmt','yuv420p','-c:a','copy','-movflags','+faststart',str(output)]
subprocess.run(cmd,check=True,timeout=1200)
check=subprocess.run([FF,'-v','error','-xerror','-i',str(output),'-f','null','-'],capture_output=True,timeout=600)
if check.returncode: raise RuntimeError('Review cut failed decode')
print(output,'bytes:',output.stat().st_size,'decode: OK; NOT publication approved')
