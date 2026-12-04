"""Create three original animated explanation assets, with no third-party imagery.

Illustrative diagrams are not to scale, not a simulation or scientific observation.
Requires Pillow + imageio-ffmpeg; outputs silent 1080p H.264 MP4s to motion/.
"""
import math
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import imageio_ffmpeg

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'motion'
W,H,FPS,DURATION = 1280,720,24,12
BLUE = '#26a7d9'; GOLD = '#f2b84b'; WHITE = '#e8f5fd'; DIM = '#83a2b6'
FONT='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
SMALL='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
B=ImageFont.truetype(FONT,36); S=ImageFont.truetype(SMALL,20); T=ImageFont.truetype(FONT,23)


def base(title):
    img=Image.new('RGB',(W,H),'#101b31'); d=ImageDraw.Draw(img)
    for x in range(0,W,80): d.line((x,0,x,H),fill='#172940',width=1)
    for y in range(0,H,80): d.line((0,y,W,y),fill='#172940',width=1)
    d.text((60,40),'RAAZVERSE  /  SCIENCE EXPLAINED',font=T,fill=BLUE)
    d.text((60,88),title,font=B,fill=WHITE)
    d.text((60,670),'CONCEPTUAL ANIMATION  /  NOT TO SCALE',font=S,fill=DIM)
    return img,d


def horizon(t):
    img,d=base('SHADOW IS NOT THE EVENT HORIZON'); x,y=640,385
    for k in range(4):
        r=203+k*15+6*math.sin(t*1.1+k*.7)
        d.ellipse((x-r,y-r,x+r,y+r),outline=('#8e5a28','#a26e32','#c98a39','#664d2d')[k],width=3)
    d.ellipse((x-192,y-192,x+192,y+192),outline=GOLD,width=7)
    d.ellipse((x-91,y-91,x+91,y+91),fill='#070e19',outline=BLUE,width=5)
    for k in range(7):
        a=2*math.pi*k/7+t*.35; px=x+200*math.cos(a); py=y+200*math.sin(a)
        d.ellipse((px-5,py-5,px+5,py+5),fill=GOLD)
    d.line((x+92,y,x+295,y-80),fill=BLUE,width=3); d.text((940,268),'EVENT HORIZON',font=T,fill=WHITE)
    d.line((x+190,y+45,x+295,y+125),fill=GOLD,width=3); d.text((940,498),'SHADOW EDGE',font=T,fill=WHITE)
    d.text((60,555),'BOUNDARY',font=T,fill=BLUE); d.text((60,592),'Different from the visible shadow',font=S,fill=WHITE)
    return img


def network(t):
    img,d=base('A VIRTUAL EARTH-SIZED TELESCOPE'); x,y,r=640,385,210
    d.ellipse((x-r,y-r,x+r,y+r),fill='#173e67',outline=BLUE,width=4)
    for k in range(-2,3):
        dy=k*55; d.arc((x-r,y-r+abs(dy),x+r,y+r-abs(dy)),0,180,fill='#2b698c',width=2)
    points=[(-150,-62),(-71,-150),(94,-125),(160,10),(81,142),(-72,158),(-175,60),(0,0)]
    for i,(dx,dy) in enumerate(points):
        px,py=x+dx,y+dy; d.line((x,y,px,py),fill='#33758f',width=2)
        phase=(t*.18+i/len(points))%1
        bx=x+dx*phase; by=y+dy*phase
        d.ellipse((bx-5,by-5,bx+5,by+5),fill=GOLD)
        d.ellipse((px-7,py-7,px+7,py+7),fill=BLUE)
    d.text((50,275),'8 facilities',font=B,fill=GOLD)
    d.text((50,326),'Signals combined',font=T,fill=WHITE)
    d.text((50,363),'with precise timing',font=T,fill=WHITE)
    d.text((930,505),'VIRTUAL',font=B,fill=BLUE)
    d.text((930,552),'not one solid dish',font=S,fill=WHITE)
    return img


def timeline(t):
    img,d=base('LIGHT TRAVELS  /  SCIENCE TAKES TIME')
    d.line((120,385,1160,385),fill='#31556c',width=6)
    values=[(180,'~55 MILLION YEARS','SIGNAL TRAVEL'),(640,'2017','OBSERVATIONS'),(1070,'2019','RELEASE')]
    for i,(x,line1,line2) in enumerate(values):
        active=t >= 1+i*2.3; color=GOLD if active else '#31556c'
        d.ellipse((x-13,372,x+13,398),fill=color)
        bbox=d.textbbox((0,0),line1,font=T); d.text((x-(bbox[2]-bbox[0])/2,430),line1,font=T,fill=WHITE if active else DIM)
        bbox=d.textbbox((0,0),line2,font=S); d.text((x-(bbox[2]-bbox[0])/2,465),line2,font=S,fill=DIM)
    p=min(1,max(0,t/8)); x=180+890*p
    d.ellipse((x-12,373,x+12,397),fill=BLUE)
    d.text((60,220),'Radio data is reconstructed, not an ordinary photograph.',font=T,fill=WHITE)
    return img


def render(name,renderer):
    target=OUT/(name+'.mp4'); command=[imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-y','-f','rawvideo',
      '-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-an','-vf','scale=1920:1080',
      '-c:v','libx264','-preset','ultrafast','-crf','24','-pix_fmt','yuv420p','-threads','2',str(target)]
    p=subprocess.Popen(command,stdin=subprocess.PIPE)
    try:
        for frame in range(FPS*DURATION): p.stdin.write(renderer(frame/FPS).tobytes())
        p.stdin.close(); result=p.wait(timeout=180)
        if result: raise RuntimeError('ffmpeg failed')
    except Exception:
        p.kill(); p.wait(); raise
    print(target,flush=True)


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    render('horizon-vs-shadow',horizon)
    render('virtual-network',network)
    render('cosmic-timeline',timeline)
