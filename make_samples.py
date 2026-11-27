"""Generate controlled rotor MP4s (instantaneous samples; no shutter blur/rolling shutter).
All angles use exact rational turns for constant cases. No real hardware involved.
"""
from pathlib import Path
import subprocess, csv, math
import numpy as np
import cv2

ROOT=Path(__file__).resolve().parent
W=H=320; C=(160,160); R=100


def draw(turn,missing=False,extra=False,tilted=False):
    im=np.full((H,W,3),242,np.uint8)
    cv2.circle(im,C,133,(222,222,222),-1,cv2.LINE_AA)
    cv2.circle(im,C,133,(115,115,115),2,cv2.LINE_AA)
    cv2.circle(im,C,4,(70,70,70),-1,cv2.LINE_AA)
    for k in range(12):
        a=2*np.pi*k/12; x,y=np.cos(a),-np.sin(a)
        p=lambda r:(round(C[0]+r*x),round(C[1]+r*y))
        cv2.line(im,p(119),p(128),(110,110,110),1,cv2.LINE_AA)
    if not missing:
        a=2*np.pi*(round(turn%1,12)%1)
        x=C[0]+R*np.cos(a); y=C[1]-(R*.62 if tilted else R)*np.sin(a)
        cv2.circle(im,(round(x*16),round(y*16)),10*16,(15,25,225),-1,cv2.LINE_AA,shift=4)
    if extra: cv2.circle(im,(40,40),10,(15,25,225),-1,cv2.LINE_AA)
    return im


def write_video(path,ims,fps):
    cmd=['ffmpeg','-y','-v','error','-threads','1','-f','rawvideo','-pixel_format','bgr24','-video_size',f'{W}x{H}', '-framerate',str(fps),'-i','pipe:0','-an','-c:v','libx264','-threads','1','-crf','15','-pix_fmt','yuv420p','-movflags','+faststart',str(path)]
    p=subprocess.Popen(cmd,stdin=subprocess.PIPE)
    for im in ims: p.stdin.write(im.tobytes())
    p.stdin.close(); assert p.wait()==0


def generate(out=ROOT/'samples'):
    out=Path(out); out.mkdir(parents=True,exist_ok=True)
    specs=[('forward_1200_30fps',30,1200),('reverse_600_30fps',30,-600),('forward_1200_120fps',120,1200),('forward_180_30fps',30,180),('ramp_120_to_600_60fps',60,None),('missing_marker_30fps',30,180),('ambiguous_marker_30fps',30,180),('tilted_30fps',30,180)]
    rows=[]
    for name,fps,rpm in specs:
        t=np.arange(fps*3)/fps
        # ramp: 120 + 160*t RPM; integral in turns = 2*t + (4/3)*t^2
        turns=2*t+4/3*t*t if rpm is None else np.arange(len(t))*rpm/(60*fps)
        frames=[draw(u,missing=('missing' in name and i==30),extra=('ambiguous' in name and i==30),tilted='tilted' in name) for i,u in enumerate(turns)]
        write_video(out/(name+'.mp4'),frames,fps)
        for i,(ti,u) in enumerate(zip(t,turns)):
            rows.append([name,i,ti,u,120+160*ti if rpm is None else rpm])
    keep=[r for r in rows if r[0]=='ramp_120_to_600_60fps' and r[1]%5!=4]
    rows.extend([['ramp_vfr',i,*r[2:]] for i,r in enumerate(keep)])
    with (out/'ground_truth.csv').open('w',newline='',encoding='utf-8') as f:
        wr=csv.writer(f); wr.writerow(['case','frame_index','capture_time_s','true_turns','true_rpm']); wr.writerows(rows)
    # Variable presentation timestamps: retain 60 fps frames except every 5th,
    # without interpolating them. Original capture timeline is preserved.
    src=out/'ramp_120_to_600_60fps.mp4'; dest=out/'ramp_vfr.mp4'
    subprocess.run(['ffmpeg','-y','-v','error','-threads','1','-i',str(src),'-vf',"select=not(eq(mod(n\\,5)\\,4))",'-vsync','vfr','-c:v','libx264','-threads','1','-crf','15','-pix_fmt','yuv420p',str(dest)],check=True)

if __name__=='__main__': generate()
