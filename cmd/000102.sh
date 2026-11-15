# timeout=280
# timeout=300
cd "$DS_REPO"
cat > /tmp/diag_room.py <<'PY'
import sys, math
sys.dont_write_bytecode = True
sys.path.insert(0, "tools")
import numpy as np
import hrtf_render as hr
FS = hr.FS
h = hr.HrirSet.from_sofa("/tmp/sadie/D2/D2_HRIR_SOFA/D2_48K_24bit_256tap_FIR_SOFA.sofa", "KEMAR")
def e(x): return 10*math.log10(float(np.sum(x**2)) + 1e-30)
print("== ear energy balance (L-R, dB) of BRIR: total / reverberant part only")
for ly in (2.1, 2.25):
    for seed in (11, 12):
        room = hr.Room(rt60=0.5, drr_db=0.0, listener=(2.3, ly, 1.2))
        b = hr.BrirSet(h, room, seed=seed)
        row = []
        for az in (30, -30, 90, -90, 0, 180):
            bl, br = b.pair(az, 0.0); dl, dr = h.pair(az, 0.0)
            rl, rr = bl.copy(), br.copy(); rl[:h.n] -= dl; rr[:h.n] -= dr
            row.append("%4d: %+5.1f/%+5.1f" % (az, e(bl)-e(br), e(rl)-e(rr)))
        print("listener y=%.2f seed=%2d  " % (ly, seed) + "  ".join(row))
print("== phantom-centre response of 2 virtual speakers +-30 deg (mono pink noise), dB re input, 1/3-oct-ish bands")
rng = np.random.default_rng(5)
x = hr.pink(FS*20, rng)
y = hr.virtual_speakers(h, x, x, 30.0)
bands = [(100,200),(200,400),(400,800),(800,1250),(1250,2000),(2000,3150),(3150,5000),(5000,8000),(8000,12000),(12000,16000)]
f = np.fft.rfftfreq(len(x), 1/FS); X = np.abs(np.fft.rfft(x))**2
for ch, name in ((0,"L ear"),(1,"R ear")):
    Y = np.abs(np.fft.rfft(y[ch,:len(x)]))**2
    print(name, " ".join("%d-%d:%+.1f" % (a, b, 10*math.log10(Y[(f>=a)&(f<b)].sum()/X[(f>=a)&(f<b)].sum())) for a,b in bands))
yl = hr.virtual_speakers(h, x, np.zeros_like(x), 30.0)
Y = np.abs(np.fft.rfft(yl[0,:len(x)]))**2
print("ONE speaker (L, left ear)", " ".join("%d-%d:%+.1f" % (a, b, 10*math.log10(Y[(f>=a)&(f<b)].sum()/X[(f>=a)&(f<b)].sum())) for a,b in bands))
PY
/tmp/venv/bin/python /tmp/diag_room.py
