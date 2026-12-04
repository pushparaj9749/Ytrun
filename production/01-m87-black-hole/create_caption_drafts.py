"""Create ESTIMATED subtitles from supplied narration text and decoded audio lengths.
Not forced alignment. Must verify every cue against audio before publication.
"""
import re
import subprocess
from pathlib import Path
import imageio_ffmpeg

ROOT=Path(__file__).resolve().parent
FF=imageio_ffmpeg.get_ffmpeg_exe()
NAMES=['01-hook','02-horizon','03-m87','03b-distance','04-telescopes','04b-data','05-shadow','06-discovery','06b-uncertainty','07-payoff']


def get_duration(path):
    p=subprocess.run([FF,'-hide_banner','-i',str(path),'-f','null','-'],capture_output=True,text=True,timeout=120)
    m=re.search(r'Duration: (\d+):(\d+):(\d+(?:\.\d+)?)',p.stderr)
    if p.returncode or not m: raise RuntimeError('Cannot decode narration: '+str(path))
    h,mi,s=m.groups(); return int(h)*3600+int(mi)*60+float(s)


def phrases(text):
    # Short text blocks for human review; proportional timings do not imply precision.
    parts=re.split(r'(?<=[।!?])\s+|\n+',text.strip()); out=[]
    for part in parts:
        if not part.strip(): continue
        words=part.split(); line=[]
        for word in words:
            if line and len(' '.join(line+[word]))>62:
                out.append(' '.join(line)); line=[]
            line.append(word)
        if line: out.append(' '.join(line))
    return out


def timestamp(seconds):
    ms=round(seconds*1000); h,ms=divmod(ms,3600000); m,ms=divmod(ms,60000); s,ms=divmod(ms,1000)
    return f'{h:02}:{m:02}:{s:02},{ms:03}'


def write_srt(path,groups):
    offset=0; records=[]
    for text,seconds in groups:
        chunks=phrases(text); weights=[max(1,len(re.sub(r'\s','',x))) for x in chunks]
        consumed=0
        for chunk,weight in zip(chunks,weights):
            start=offset+seconds*consumed/sum(weights); consumed+=weight
            end=offset+seconds*consumed/sum(weights)
            records.append(f'{len(records)+1}\n{timestamp(start)} --> {timestamp(end)}\n{chunk}\n')
        offset+=seconds
    path.write_text('\n'.join(records),encoding='utf-8')
    return offset


def main():
    out=ROOT/'captions'; out.mkdir(exist_ok=True)
    long=ROOT/'script.md'; text=long.read_text(encoding='utf-8')
    entries=re.findall(r'\[NARRATOR\]\s*(.*?)(?=\n\[VISUAL\])',text,re.S)
    if len(entries)!=len(NAMES): raise ValueError('Expected 10 narration sections')
    groups=[(text,get_duration(ROOT/'voice'/f'{name}.mp3')) for text,name in zip(entries,NAMES)]
    print('long estimated seconds',round(write_srt(out/'long-ESTIMATED.srt',groups),2))
    shorts=(ROOT/'shorts-scripts.md').read_text(encoding='utf-8')
    entries=re.findall(r'\[NARRATOR\]\s*(.*?)(?=\n\[VISUAL\])',shorts,re.S)
    if len(entries)!=4: raise ValueError('Expected 4 Shorts')
    for i,text in enumerate(entries,1):
        sec=get_duration(ROOT/'voice'/f'short-{i:02}.mp3')
        write_srt(out/f'short-{i:02}-ESTIMATED.srt',[(text,sec)])
        print('short',i,'seconds',round(sec,2))


if __name__=='__main__': main()
