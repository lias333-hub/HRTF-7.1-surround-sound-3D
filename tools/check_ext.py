#!/usr/bin/env python3
"""Objective externalization-related checks on rendered tour WAVs (hrtf_render.py output).
Prints per-burst interaural coherence (IACC, +-1 ms), lag, band-wise IACC and HF content.
Usage: python3 -I tools/check_ext.py <dir> <file.wav> [...]   (tour files only: 8 bursts, 1.1 s apart)
NOTE: measures cues, NOT whether the sound is perceived outside the head (only a listener can tell).
"""
import sys, os, math
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt, correlate
FS=48000
def load(p):
    sr,x=wavfile.read(p); assert sr==FS
    return x.astype(np.float64).T/32768.0
def rms(x): return math.sqrt(float(np.mean(x**2))+1e-30)
def db(v): return 20*math.log10(max(v,1e-12))
def band(x,lo,hi): return sosfilt(butter(4,[lo,hi],btype='band',fs=FS,output='sos'),x,axis=-1)
def iacc(l,r,maxlag=48):  # +-1 ms
    l=l-l.mean(); r=r-r.mean()
    n=len(l); den=math.sqrt(float(np.dot(l,l))*float(np.dot(r,r)))+1e-30
    best=0;bl=0
    for k in range(-maxlag,maxlag+1):
        if k>=0: c=float(np.dot(l[k:],r[:n-k]))
        else: c=float(np.dot(l[:n+k],r[-k:]))
        if abs(c)>abs(best): best=c;bl=k
    return best/den, bl
az_list=[0,-45,-90,-135,180,135,90,45]
names={0:'front',-45:'right-front',-90:'right',-135:'right-back',180:'back',135:'left-back',90:'left',45:'left-front'}
base=sys.argv[1]
for fn in sys.argv[2:]:
    x=load(os.path.join(base,fn)); print('==',fn)
    for i,az in enumerate(az_list):
        t0=int(i*1.1*FS)+FS//2+int(0.1*FS)
        seg=x[:,t0:t0+int(0.4*FS)]
        # full band and 'ITD band' (<1.5k) and HF (>3k)
        lo=band(seg,100,1500); hi=band(seg,3000,16000)
        c_all,l_all=iacc(seg[0],seg[1]); c_lo,l_lo=iacc(lo[0],lo[1]); c_hi,_=iacc(hi[0],hi[1],48)
        mid=band(seg,2000,6000); top=band(seg,12000,20000)
        top_db=0.5*(db(rms(top[0]))+db(rms(top[1])))-0.5*(db(rms(mid[0]))+db(rms(mid[1])))
        print('  %-11s az %5d: IACC all %.2f (lag %+3d smp) | <1.5k %.2f | >3k %.2f | 12-20k vs 2-6k %+5.1f dB'%(names[az],az,c_all,l_all,c_lo,c_hi,top_db))
