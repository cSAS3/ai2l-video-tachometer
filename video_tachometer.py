"""Single red marker, fixed camera, frontal plane; offline video tachometer.
Positive RPM = counterclockwise as viewed in the decoded image.
Only apparent RPM is identifiable without an independent speed bound and physical time.
"""
import argparse, csv, json, math, shutil, subprocess, tempfile
from pathlib import Path
import cv2
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

MAX_FRAMES = 3600
MAX_SIDE = 640
MAX_SECONDS = 30


def probe(path):
    """Read decoded-frame presentation timestamps, not the advertised average FPS."""
    path = Path(path).resolve()
    if not path.is_file():
        raise ValueError('Local video file required')
    cmd = ['ffprobe','-v','error','-select_streams','v:0','-show_streams','-show_frames',
           '-show_entries','stream=width,height,codec_name:frame=best_effort_timestamp_time',
           '-of','json',str(path)]
    d = json.loads(subprocess.check_output(cmd, timeout=60))
    if not d.get('streams') or not d.get('frames'):
        raise ValueError('No video frames')
    try:
        t = np.array([float(f['best_effort_timestamp_time']) for f in d['frames']])
    except (KeyError, ValueError) as e:
        raise ValueError('Missing frame timestamps') from e
    if len(t)<8 or len(t)>MAX_FRAMES or not np.all(np.isfinite(t)) or np.any(np.diff(t)<=0):
        raise ValueError('Need 8–3600 frames with strictly increasing timestamps')
    t -= t[0]
    if t[-1]>MAX_SECONDS:
        raise ValueError('Trim video to 30 seconds or less')
    w,h = (int(d['streams'][0][k]) for k in ('width','height'))
    scale = min(1., MAX_SIDE/max(w,h))
    return t, max(2,round(w*scale)), max(2,round(h*scale))


def frames(path,w,h):
    """No timestamp-based interpolation, no autorotation; coordinates use decoded orientation."""
    cmd = ['ffmpeg','-v','error','-nostdin','-threads','1','-noautorotate','-i',str(Path(path).resolve()),
           '-map','0:v:0','-an','-sn','-dn','-vf',f'scale={w}:{h}', '-vsync','0',
           '-threads','1','-f','rawvideo','-pix_fmt','bgr24','pipe:1']
    size=w*h*3
    with tempfile.TemporaryFile() as err:
        p=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=err)
        try:
            while True:
                buf=p.stdout.read(size)
                if not buf: break
                if len(buf)!=size: raise ValueError('Incomplete decoded frame')
                yield np.frombuffer(buf,dtype=np.uint8).reshape(h,w,3).copy()
            if p.wait()!=0:
                err.seek(0); raise ValueError('FFmpeg decode failed: '+err.read().decode(errors='replace')[:500])
        finally:
            p.stdout.close()
            if p.poll() is None: p.kill(); p.wait()


def detect(frame,roi=None,red_min=110,dominance=55,min_area=12,max_fraction=.04):
    """Exactly one connected red region in ROI; reject missing/ambiguous candidates."""
    h,w=frame.shape[:2]
    x0,y0,x1,y1=roi or (0,0,w,h)
    a=frame[y0:y1,x0:x1].astype(np.int16)
    b,g,r=cv2.split(a)
    mask=((r>=red_min)&(r-np.maximum(b,g)>=dominance)).astype(np.uint8)
    n,_,stats,centers=cv2.connectedComponentsWithStats(mask, connectivity=8)
    ids=[i for i in range(1,n) if min_area<=stats[i,cv2.CC_STAT_AREA]<=max_fraction*mask.size]
    if len(ids)!=1: return np.nan,np.nan,0,('missing' if not ids else 'ambiguous')
    i=ids[0]; x,y=centers[i]
    return float(x+x0),float(y+y0),int(stats[i,cv2.CC_STAT_AREA]),'ok'


def fit_center(x,y):
    """Algebraic circle fit, then require broad angular coverage."""
    xm,ym=np.mean(x),np.mean(y); u,v=x-xm,y-ym
    A=np.column_stack([2*u,2*v,np.ones(len(x))])
    p,_,rank,_=np.linalg.lstsq(A,u*u+v*v,rcond=None)
    if rank<3: raise ValueError('Circle fit degenerate; set center manually')
    cx,cy=xm+p[0],ym+p[1]
    phase=np.sort(np.mod(np.arctan2(y-cy,x-cx),2*np.pi))
    coverage=2*np.pi-np.max(np.diff(np.r_[phase,phase[0]+2*np.pi]))
    if coverage<np.deg2rad(240): raise ValueError('Automatic center needs >=240 degrees of observed angular coverage; set center manually')
    return float(cx),float(cy)


def estimate(t,x,y,center=None,window=.4):
    if center is None: center=fit_center(x,y)
    cx,cy=center
    rad=np.hypot(x-cx,y-cy); radius=float(np.median(rad))
    rel=np.abs(rad-radius)/max(radius,1e-12)
    if radius<12 or np.sqrt(np.mean(rel**2))>.05 or np.max(rel)>.12:
        raise ValueError('Circular-track check failed (radius>=12 px, RMS relative error<=5%, max<=12% required)')
    angle=np.arctan2(cy-y,x-cx) # image y is downward; CCW is positive
    phase=np.unwrap(angle)
    turns=(phase-phase[0])/(2*np.pi)
    avg=60*(turns[-1]-turns[0])/(t[-1]-t[0])
    # Local linear slope of unwrapped angle: full centered window only, >=5 samples.
    local=np.full(len(t),np.nan)
    for i,ti in enumerate(t):
        if ti-window/2<t[0]-1e-9 or ti+window/2>t[-1]+1e-9: continue
        ix=np.abs(t-ti)<=window/2+1e-9
        if ix.sum()<5: continue
        a=t[ix]-t[ix].mean(); b=turns[ix]-turns[ix].mean()
        local[i]=60*np.dot(a,b)/np.dot(a,a)
    return center,rad,angle,turns,local,float(avg),float(np.sqrt(np.mean(rel**2))),float(np.max(rel))


def analyze(path,out,roi=None,center=None,bound=None,physical_time=False,window=.4,
            red_min=110,dominance=55,min_area=12,start=0.,end=None):
    if not (math.isfinite(window) and window>0 and math.isfinite(start) and start>=0 and (end is None or math.isfinite(end) and end>start)):
        raise ValueError('Invalid time interval/window')
    if bound is not None and not (math.isfinite(bound) and bound>0): raise ValueError('Bound must be positive')
    if not (0<=red_min<=255 and 0<=dominance<=255 and min_area>=1): raise ValueError('Invalid marker thresholds')
    t,w,h=probe(path)
    if roi is not None and not (len(roi)==4 and 0<=roi[0]<roi[2]<=w and 0<=roi[1]<roi[3]<=h): raise ValueError('Invalid ROI')
    if center is not None and not (len(center)==2 and all(math.isfinite(v) for v in center) and 0<=center[0]<w and 0<=center[1]<h): raise ValueError('Invalid center')
    ix=(t>=start)&(True if end is None else t<=end)
    ids=np.flatnonzero(ix)
    if len(ids)<8: raise ValueError('Select at least 8 frames')
    out=Path(out); out.mkdir(parents=True,exist_ok=False)
    chosen=set(ids.tolist()); show=set(np.linspace(0,len(ids)-1,min(6,len(ids)),dtype=int).tolist())
    detections=[]; previews=[]; count=0
    for i,frame in enumerate(frames(path,w,h)):
        count+=1
        if i not in chosen: continue
        x,y,area,status=detect(frame,roi,red_min,dominance,min_area)
        if len(detections) in show: previews.append((i,frame,x,y,status))
        detections.append((i,x,y,area,status))
    if count!=len(t): raise ValueError(f'Decoded frames ({count}) and timestamps ({len(t)}) mismatch')
    t=t[ids]; x=np.array([d[1] for d in detections]); y=np.array([d[2] for d in detections])
    dt=np.diff(t); maxdt=float(dt.max()); limit=30/maxdt
    summary=dict(input=Path(path).name,frames=len(t),decoded_size_px=[w,h],
                 median_fps=1/float(np.median(dt)),max_gap_s=maxdt,half_turn_limit_rpm=limit,
                 conservative_bound_limit_rpm=.45*60/maxdt,independent_bound_rpm=bound,
                 physical_time_asserted=bool(physical_time),valid_frames=int(np.isfinite(x).sum()),
                 missing_frames=sum(d[4]=='missing' for d in detections),ambiguous_frames=sum(d[4]=='ambiguous' for d in detections),
                 roi=roi,requested_center_px=center,window_s=window,red_min=red_min,dominance=dominance,min_area=min_area,
                 status='stopped',reason='',average_apparent_rpm=None,conditional_physical_rpm=None)
    rad=angle=turns=local=np.full(len(t),np.nan); used_center=None
    if not np.all(np.isfinite(x)):
        summary['reason']='Missing or ambiguous marker: no phase bridging, no speed estimate.'
    else:
        try:
            used_center,rad,angle,turns,local,avg,rms,maxerr=estimate(t,x,y,center,window)
            # Half-turn condition is not inferable from tracked positions alone.
            # Additional 0.05-turn safety margin for the declared bound; observed increments
            # must also be compatible (0.01 turn measurement tolerance).
            observed=np.abs(np.diff(turns)); near_half=bool(np.any(observed>=.45))
            reasons=[]
            if not physical_time: reasons.append('capture-time scale not confirmed')
            if bound is None: reasons.append('independent speed bound not supplied')
            elif bound*maxdt/60>=.45: reasons.append('independent speed bound too high for frame gaps')
            elif np.any(observed>bound*dt/60+.01): reasons.append('observed step exceeds declared bound (+0.01 turn tolerance)')
            if near_half: reasons.append('observed step >=0.45 turn')
            summary.update(status='apparent_only' if reasons else 'conditional',reason='; '.join(reasons),
                           average_apparent_rpm=avg,conditional_physical_rpm=None if reasons else avg,
                           center_px=list(used_center),median_radius_px=float(np.median(rad)),radius_relative_rms=rms,radius_relative_max=maxerr,
                           max_observed_step_turn=float(observed.max()),local_estimates=int(np.isfinite(local).sum()))
        except ValueError as e:
            summary['reason']=str(e)
    with (out/'trace.csv').open('w',newline='',encoding='utf-8') as f:
        wr=csv.writer(f); wr.writerow(['frame_index','presentation_time_s','x_px','y_px','area_px','marker_status','radius_px','wrapped_angle_rad','apparent_turns','local_apparent_rpm'])
        for d,ti,r,a,u,l in zip(detections,t,rad,angle,turns,local): wr.writerow([d[0],ti,d[1],d[2],d[3],d[4],r,a,u,l])
    (out/'summary.json').write_text(json.dumps(summary,indent=2,allow_nan=False),encoding='utf-8')
    fig,axs=plt.subplots(1,len(previews),figsize=(2.7*len(previews),3),squeeze=False,layout='constrained')
    for ax,(i,im,px,py,flag) in zip(axs[0],previews):
        ax.imshow(cv2.cvtColor(im,cv2.COLOR_BGR2RGB)); ax.set_title(f'Frame {i}\n{flag}')
        if roi: ax.add_patch(plt.Rectangle(roi[:2],roi[2]-roi[0],roi[3]-roi[1],fill=False,color='cyan'))
        if np.isfinite(px): ax.plot(px,py,'o',mfc='none',mec='cyan',ms=12,mew=2)
        if used_center: ax.plot(*used_center,'+',color='gold',ms=12,mew=2)
        ax.axis('off')
    fig.savefig(out/'tracking.png',dpi=120); plt.close(fig)
    fig,axs=plt.subplots(3,1,figsize=(8,7),layout='constrained')
    axs[0].plot(t,x,label='x'); axs[0].plot(t,y,label='y'); axs[0].legend(); axs[0].set_ylabel('Position (px)')
    axs[1].plot(t,turns,color='#167b80'); axs[1].set_ylabel('Apparent turns')
    axs[2].plot(t,local,color='#167b80'); axs[2].set_ylabel('Local apparent RPM'); axs[2].set_xlabel('Presentation time (s)')
    for ax in axs: ax.grid(alpha=.2)
    fig.suptitle(summary['status']+' | '+('No speed estimate' if summary['average_apparent_rpm'] is None else f"Mean apparent RPM = {summary['average_apparent_rpm']:.2f}"))
    fig.savefig(out/'timeseries.png',dpi=130); plt.close(fig)
    return summary


def preview(path,out):
    t,w,h=probe(path)
    g=frames(path,w,h)
    try: im=next(g)
    finally: g.close()
    fig,ax=plt.subplots(figsize=(8,6),layout='constrained'); ax.imshow(cv2.cvtColor(im,cv2.COLOR_BGR2RGB)); ax.grid(alpha=.4); ax.set_title(f'Decoded coordinates: {w} x {h} px | {len(t)} frames')
    fig.savefig(out,dpi=120); plt.close(fig)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('video'); p.add_argument('--out',default='tachometer_result'); p.add_argument('--preview',help='Save first-frame coordinate grid, then exit')
    p.add_argument('--roi',type=int,nargs=4); p.add_argument('--center',type=float,nargs=2)
    p.add_argument('--bound',type=float,help='Independent upper bound on absolute RPM (not derived from this video)')
    p.add_argument('--physical-time',action='store_true',help='Assert presentation times match real capture intervals; no slow-motion retiming')
    p.add_argument('--window',type=float,default=.4); p.add_argument('--start',type=float,default=0); p.add_argument('--end',type=float)
    p.add_argument('--red-min',type=int,default=110); p.add_argument('--dominance',type=int,default=55); p.add_argument('--min-area',type=int,default=12)
    a=p.parse_args()
    if a.preview: preview(a.video,a.preview); return
    s=analyze(a.video,a.out,a.roi,a.center,a.bound,a.physical_time,a.window,a.red_min,a.dominance,a.min_area,a.start,a.end)
    print(json.dumps(s,indent=2,ensure_ascii=False)); raise SystemExit(2 if s['status']=='stopped' else 0)

if __name__=='__main__': main()
