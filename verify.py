"""Reproducible checks against known synthetic truth; not validation on real cameras."""
from pathlib import Path
import csv, json, hashlib, subprocess, sys, platform
import numpy as np
import cv2
from video_tachometer import analyze, probe, frames

ROOT=Path(__file__).resolve().parent
SAMPLES=ROOT/'samples'


def verify(out=ROOT/'results'):
    out=Path(out); out.mkdir(parents=True,exist_ok=True)
    cases=[('forward_180_30fps',220,'conditional',180),('forward_1200_30fps',1300,'apparent_only',-600),('reverse_600_30fps',700,'conditional',-600),('forward_1200_120fps',1300,'conditional',1200),('ramp_120_to_600_60fps',650,'conditional',None),('ramp_vfr',650,'conditional',None),('missing_marker_30fps',220,'stopped',None),('ambiguous_marker_30fps',220,'stopped',None),('tilted_30fps',220,'stopped',None)]
    rows=[]; log=[]
    with (SAMPLES/'ground_truth.csv').open(encoding='utf-8') as f:
        truth_rows=list(csv.DictReader(f))
    for name,bound,expected,target in cases:
        r=analyze(SAMPLES/(name+'.mp4'),out/name,bound=bound,physical_time=True,center=(160,160) if name in ('forward_1200_30fps','reverse_600_30fps') else None)
        assert r['status']==expected,(name,r)
        avg=r['average_apparent_rpm']; err=None; local_err=None
        if target is not None:
            err=abs(avg-target); assert err<1,(name,avg)
        elif 'ramp' in name:
            d=np.genfromtxt(out/name/'trace.csv',delimiter=',',names=True,encoding='utf-8',usecols=(1,8,9))
            t=d['presentation_time_s']; gold=[r for r in truth_rows if r['case']==name]
            gt=np.array([float(r['capture_time_s']) for r in gold]); assert len(gt)==len(t) and np.max(np.abs(t-gt))<1e-6
            tr=np.array([float(r['true_turns']) for r in gold]); target=60*(tr[-1]-tr[0])/(gt[-1]-gt[0]); err=abs(avg-target); assert err<1,(name,avg,target)
            finite=np.isfinite(d['local_apparent_rpm']); truth=np.array([float(r['true_rpm']) for r in gold])[finite]
            local_err=float(np.sqrt(np.mean((d['local_apparent_rpm'][finite]-truth)**2))); assert local_err<3,(name,local_err)
        if expected=='stopped': assert avg is None and r['conditional_physical_rpm'] is None
        rows.append(dict(case=name,frames=r['frames'],median_fps=r['median_fps'],max_gap_s=r['max_gap_s'],half_turn_limit_rpm=r['half_turn_limit_rpm'],independent_bound_rpm=bound,status=r['status'],true_mean_rpm=(1200 if name=='forward_1200_30fps' else (180 if expected=='stopped' else target)),expected_apparent_rpm=target,estimated_apparent_rpm=avg,conditional_physical_rpm=r['conditional_physical_rpm'],abs_apparent_error_rpm=err,local_ramp_rmse_rpm=local_err,reason=r['reason']))
        log.append(f'PASS {name}: {r["status"]}, apparent RPM={avg}, local RMSE={local_err}')
    # Independently verify equal decoded frames, not only equal estimated frequency.
    a=SAMPLES/'forward_1200_30fps.mp4'; b=SAMPLES/'reverse_600_30fps.mp4'
    ta,w,h=probe(a); tb,wb,hb=probe(b); assert (w,h)==(wb,hb) and np.array_equal(ta,tb)
    ha=hashlib.sha256(); hbsh=hashlib.sha256(); n=0
    for x,y in zip(frames(a,w,h),frames(b,w,h)):
        assert np.array_equal(x,y); ha.update(x.tobytes()); hbsh.update(y.tobytes()); n+=1
    assert n==len(ta) and ha.digest()==hbsh.digest()
    log.append(f'PASS {n} decoded frames byte-identical, same presentation times; SHA256 {ha.hexdigest()}')
    # Guard tests: no external speed bound, unconfirmed time, and unsafe bound.
    for name,kwargs in [('no_bound',dict(physical_time=True)),('no_time',dict(bound=220)),('unsafe_bound',dict(bound=1000,physical_time=True)),('contradictory_bound',dict(bound=100,physical_time=True))]:
        r=analyze(SAMPLES/'forward_180_30fps.mp4',out/name,**kwargs); assert r['status']=='apparent_only' and r['conditional_physical_rpm'] is None
        log.append('PASS '+name+': '+r['reason'])
    assert rows[5]['max_gap_s']>1.8*rows[4]['max_gap_s']
    log.append('PASS variable-frame-interval case uses actual timestamps and larger maximum gap')
    # Manual center and ROI in a selected interval.
    r=analyze(SAMPLES/'forward_180_30fps.mp4',out/'manual_center_roi',center=(160,160),roi=(35,35,285,285),bound=220,physical_time=True,start=.5,end=1.5)
    assert r['status']=='conditional' and abs(r['average_apparent_rpm']-180)<1
    log.append('PASS manual center, ROI, selected interval')
    with (out/'benchmark.csv').open('w',newline='',encoding='utf-8') as f:
        wr=csv.DictWriter(f,fieldnames=rows[0]); wr.writeheader(); wr.writerows(rows)
    versions=f'Python {platform.python_version()} | NumPy {np.__version__} | OpenCV {cv2.__version__}\n'+subprocess.check_output(['ffmpeg','-version'],text=True).splitlines()[0]
    (out/'test_log.txt').write_text(versions+'\n'+'\n'.join(log)+'\n',encoding='utf-8')
    print(versions+'\n'+'\n'.join(log))

if __name__=='__main__': verify(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'results')
