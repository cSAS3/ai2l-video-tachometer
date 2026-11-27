"""Article figures from decoded sample videos and measured CSVs, not schematic mockups."""
from pathlib import Path
import numpy as np, cv2, matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from video_tachometer import frames,probe
ROOT=Path(__file__).resolve().parent
for family in ['Noto Sans CJK JP','IPAexGothic','Yu Gothic','Hiragino Sans']:
    if family in {x.name for x in font_manager.fontManager.ttflist}:
        plt.rcParams['font.family']=family; JP=True; break
else:
    JP=False
plt.rcParams.update({'font.size':12,'axes.spines.top':False,'axes.spines.right':False,'axes.unicode_minus':False})

def txt(j,e): return j if JP else e

def load(name):
    p=ROOT/'samples'/f'{name}.mp4'; t,w,h=probe(p); g=frames(p,w,h)
    try: a=[next(g) for _ in range(4)]
    finally: g.close()
    return t,a

fig,axs=plt.subplots(3,4,figsize=(11.5,8),layout='constrained')
for i,(name,label) in enumerate([('forward_1200_30fps',txt('A  正方向 1,200 rpm｜30 fps','A  +1,200 rpm | 30 fps')),('reverse_600_30fps',txt('B  逆方向 600 rpm｜30 fps','B  -600 rpm | 30 fps')),('forward_1200_120fps',txt('C  正方向 1,200 rpm｜120 fps','C  +1,200 rpm | 120 fps'))]):
    ts,ims=load(name)
    for j,(ax,im) in enumerate(zip(axs[i],ims)):
        ax.imshow(cv2.cvtColor(im,cv2.COLOR_BGR2RGB)); ax.set_xticks([]); ax.set_yticks([])
        for spine in ax.spines.values(): spine.set_visible(False)
        ax.set_title(f'{ts[j]*1000:5.1f} ms',fontsize=11)
        if j==0: ax.set_ylabel(label,fontsize=12,labelpad=8)
fig.suptitle(txt('異なる回転なのに、同じ動画になる｜A と B は全90フレームが一致','Different rotations, identical video | All 90 frames match in A and B'),fontsize=19,fontweight='bold')
fig.savefig(ROOT/'figure_01_alias_frames.png',dpi=170,facecolor='white'); plt.close(fig)


def trace(name): return np.genfromtxt(ROOT/'results'/name/'trace.csv',delimiter=',',names=True,usecols=(1,2,3,8,9),encoding='utf-8')

fig,axs=plt.subplots(1,2,figsize=(11.5,4.5),layout='constrained')
for name,rate,c in [('forward_1200_30fps',30,'#bb5a24'),('forward_1200_120fps',120,'#147c83')]:
    d=trace(name); t=d['presentation_time_s']; u=d['apparent_turns']; k=t<=.35
    axs[0].plot(t[k],u[k],'o-',ms=3 if rate==120 else 5,color=c,label=f'{rate} fps')
    axs[1].plot(t,u,color=c,lw=2,label=f'{rate} fps')
for ax in axs:
    ax.axhline(0,color='0.6',lw=.7); ax.set_xlabel(txt('動画の時刻 (s)','Video time (s)')); ax.set_ylabel(txt('見かけの累積回転数 (回)','Apparent cumulative turns')); ax.grid(alpha=.22); ax.legend()
axs[0].set_title(txt('最初の0.35秒：フレーム間の角度をつなぐ','First 0.35 s: linking frame angles')); axs[1].set_title(txt('約3秒の記録：傾きが回転速度','Full record: slope gives RPM'))
axs[1].text(.07,.93,txt('120 fps：+1,200.01 rpm','120 fps: +1,200.01 rpm'),transform=axs[1].transAxes,color='#147c83',fontsize=12,va='top')
axs[1].text(.07,.1,txt('30 fps：-599.99 rpm（見かけ）','30 fps: -599.99 rpm (apparent)'),transform=axs[1].transAxes,color='#bb5a24',fontsize=11)
fig.savefig(ROOT/'figure_02_unwrap.png',dpi=170,facecolor='white'); plt.close(fig)

fig,axs=plt.subplots(1,2,figsize=(11.5,4.6),layout='constrained')
d=trace('ramp_120_to_600_60fps'); t=d['presentation_time_s']; x=d['x_px']; y=d['y_px']; sc=axs[0].scatter(x,y,c=t,s=13,cmap='viridis'); axs[0].plot(160,160,'+',color='black',ms=12); axs[0].set_aspect('equal'); axs[0].invert_yaxis(); axs[0].set_xlabel('x (px)'); axs[0].set_ylabel('y (px)'); axs[0].set_title(txt('赤い目印の座標：円軌道','Red marker coordinates')); fig.colorbar(sc,ax=axs[0],label=txt('時刻 (s)','Time (s)'),shrink=.85)
for name,label,c in [('ramp_120_to_600_60fps',txt('60 fps 等間隔','60 fps regular'),'#147c83'),('ramp_vfr',txt('5枚ごとに1枚欠落','Every fifth frame omitted'),'#bb5a24')]:
    d=trace(name); t=d['presentation_time_s']; v=d['local_apparent_rpm']; axs[1].plot(t,v,label=label,color=c,lw=2,ls='-' if name.endswith('60fps') else ':')
t=np.linspace(0,3,200); axs[1].plot(t,120+160*t,'--',color='#343c44',label=txt('生成時の真値','Known truth'),lw=1.4); axs[1].set_xlabel(txt('動画の時刻 (s)','Video time (s)')); axs[1].set_ylabel('rpm'); axs[1].set_title(txt('加速する回転：0.4秒窓で速度推定','Acceleration: 0.4 s local slope')); axs[1].grid(alpha=.22); axs[1].legend(fontsize=10,loc='upper left')
fig.savefig(ROOT/'figure_03_ramp.png',dpi=170,facecolor='white'); plt.close(fig)
print('Figures generated; Japanese font:',JP)
