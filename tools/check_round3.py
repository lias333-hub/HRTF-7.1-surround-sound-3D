"""Objective checks on round-3 listening WAVs BEFORE they are delivered (levels, clipping, L/R balance, per-position knock
cues, band balance vs the original). Usage: python3 -I tools/check_round3.py <dir with the WAVs>"""
import os, sys, math
sys.dont_write_bytecode = True
import numpy as np, importlib.util
from scipy.io import wavfile
spec = importlib.util.spec_from_file_location("hr", os.path.join(os.path.dirname(os.path.abspath(__file__)), "hrtf_render.py"))
hr = importlib.util.module_from_spec(spec); spec.loader.exec_module(hr)
FS = hr.FS
d = sys.argv[1]
def load(n):
    sr, x = wavfile.read(d + "/" + n + ".wav"); assert sr == FS and x.dtype == np.int16 and x.shape[1] == 2
    return x.T.astype(np.float64) / 32768.0
print("== per-position knock cues (window 0.4 s after each tour start, az order: front, LEFT, back, right)")
for n in ("K1_knock_dry_KEMAR", "K3_knock_dry_DF_KEMAR", "K2_knock_room_KEMAR"):
    y = load(n)
    for i, az in enumerate((0, 90, 180, -90)):
        s = int((0.4 + i * 2.0) * FS); seg = y[:, s:s + int(1.2 * FS)]
        r = hr.iacc_report(seg, win=0.3)
        ild = hr.db(hr.rms(seg[0])) - hr.db(hr.rms(seg[1]))
        print("%-26s az %4d  ILD(L-R) %+6.1f dB  IACC all/lo/hi %s/%s/%s" % (n, az, ild, r["all"], r["lo"], r["hi"]))
print("== music files: clipping / levels / L-R balance")
MUSIC = ("S0_original", "S1_dry_stereo30_KEMAR", "S2_room_stereo30_KEMAR", "S3_dry_envelop6_KEMAR", "S4_room_envelop6_KEMAR",
         "S5_dry_stereo30_DF", "S6_room_envelop6_DF")
gate_ok = True
for n in MUSIC:
    y = load(n)
    lr = hr.db(hr.rms(y[0])) - hr.db(hr.rms(y[1])); clipped = int(np.sum(np.abs(y) > 0.9999))
    flag = ""
    if "room" in n and abs(lr) >= 1.0: flag += "  <-- GATE FAIL |L-R|>=1 dB"; gate_ok = False
    if clipped: flag += "  <-- GATE FAIL clipping"; gate_ok = False
    print("%-26s peak %6.2f dBFS  rms %6.2f  L-R %+5.2f dB  clipped samples %d%s" % (n, hr.db(np.max(np.abs(y))), hr.db(hr.rms(y)), lr, clipped, flag))
print("GATE (room files |L-R|<1 dB, no clipping): %s" % ("PASS" if gate_ok else "FAIL"))
import json
rp = json.load(open(d + "/report_round3.json"))
print("== DF-EQ on the real set:", json.dumps(rp.get("df_check")))
print("== asym knock tour (numbers only):", json.dumps(rp.get("asym_numbers_only")))
# spectral balance (octave-ish bands), mean of both ears, music part 3..14 s: S1 vs S3 vs S4 relative to S0
print("== band levels (dB re S0, 3-14 s, both ears)")
bands = [(60, 120), (120, 250), (250, 500), (500, 1000), (1000, 2000), (2000, 4000), (4000, 8000), (8000, 16000)]
def bl(y):
    seg = y[:, 3 * FS:14 * FS]
    f = np.fft.rfftfreq(seg.shape[1], 1 / FS); P = np.mean(np.abs(np.fft.rfft(seg, axis=1)) ** 2, axis=0)
    return [10 * math.log10(P[(f >= a) & (f < b)].sum() + 1e-30) for a, b in bands]
ref = bl(load("S0_original"))
print("band Hz      " + " ".join("%5d-%-5d" % b for b in bands))
for n in MUSIC[1:]:
    v = bl(load(n)); print("%-24s" % n[:24] + " ".join("%+10.1f" % (a - b) for a, b in zip(v, ref)))
