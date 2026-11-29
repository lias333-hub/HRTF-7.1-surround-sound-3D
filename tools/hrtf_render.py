#!/usr/bin/env python3
"""Offline HRTF reference renderer -- first LISTENING test, not the product DSP.

Purpose
  * Let the user judge HRTF quality by ear (on his own headphones) before any player/UI is built.
  * Later this file is the *reference* (golden) implementation the C++ HRTF kernel must match.

What it does
  1. Loads a SADIE II HRIR set (SOFA, 48 kHz, 256 taps; see tools/fetch_sadie.sh) -- dummy heads D1 (KU100), D2 (KEMAR).
  2. Renders listening files:
       tour    : pink-noise bursts at 8 azimuths around the head (blind-able localization check)
       circle  : continuous rotation, one turn at ear level, one turn raised by 30 degrees
       stereo  : a synthetic stereo scene through two virtual loudspeakers (+-30 deg, and +-45 deg wide variant)
       ref     : the same stereo scene untouched (A/B reference, level-matched)
  3. Prints sanity checks (ITD/ILD, left-right symmetry, loudness match) so nothing is judged blindly.

Conventions
  SOFA SimpleFreeFieldHRIR: azimuth grows counter-clockwise seen from above (LEFT = +90), elevation up = +,
  receiver 0 = left ear, receiver 1 = right ear. Our HRIR lookup is *symmetrized*: -az is the exact mirror of +az
  (swap ears), so a centred phantom image stays centred (the measured dummy heads are slightly asymmetric).

Attribution (required by the data license, Apache-2.0)
  SADIE II Database, AudioLab, University of York (Copyright 2018, Apache License 2.0).
  Armstrong et al., "A Perceptual Evaluation of Individual and Non-Individual HRTFs: A Case Study of the SADIE II
  Database", Applied Sciences 8(11):2029, 2018. Output audio here is a MODIFIED (processed) derivative.

Usage
  python3 tools/hrtf_render.py --selftest
  python3 tools/hrtf_render.py --sadie /tmp/sadie --out OUT_DIR [--input clip.wav]
Needs numpy + scipy; h5py only for loading SOFA (imported lazily so --selftest runs without it).
"""
import argparse
import json
import math
import os
import sys

import numpy as np
from scipy.io import wavfile
from scipy.signal import fftconvolve, lfilter, resample_poly

FS = 48000


# ------------------------------------------------------------------------------------------------ HRIR set
class HrirSet:
    """Direction lookup over a measured grid. ir: (M, 2, N); pos: (M, 3) = az, el (deg), r (m)."""

    def __init__(self, ir, pos, name):
        self.name = name
        self.ir = np.asarray(ir, dtype=np.float64)
        self.pos = np.asarray(pos, dtype=np.float64)
        assert self.ir.ndim == 3 and self.ir.shape[1] == 2
        az, el = np.radians(self.pos[:, 0]), np.radians(self.pos[:, 1])
        self.vec = np.stack([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)], axis=1)
        self.n = self.ir.shape[2]
        self.gain = 1.0
        # level: white noise through one virtual speaker at +-30 deg gives ~unit RMS (mean of both ears)
        e = []
        for a in (30.0, -30.0):
            hl, hr = self.pair(a, 0.0)
            e.append(0.5 * (np.sum(hl ** 2) + np.sum(hr ** 2)))
        self.gain = 1.0 / math.sqrt(float(np.mean(e)))

    @staticmethod
    def from_sofa(path, name):
        import h5py  # lazy: only the SOFA loader needs it
        with h5py.File(path, "r") as f:
            ir = np.array(f["Data.IR"][:], dtype=np.float64)
            pos = np.array(f["SourcePosition"][:], dtype=np.float64)
            fs = float(np.array(f["Data.SamplingRate"][:]).ravel()[0])
            delay = np.array(f["Data.Delay"][:]).ravel()
        if fs != FS:
            raise ValueError("expected %d Hz, got %s" % (FS, fs))
        if np.any(delay != 0):
            raise ValueError("non-zero Data.Delay not supported (delay is expected to be inside the IR)")
        return HrirSet(ir, pos, name)

    def nearest(self, az_deg, el_deg):
        a, e = math.radians(az_deg), math.radians(el_deg)
        v = np.array([math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)])
        return int(np.argmax(self.vec @ v))

    def pair(self, az_deg, el_deg=0.0):
        """(h_left, h_right) for a direction. -az is the exact mirror of +az (ears swapped)."""
        az = (az_deg + 180.0) % 360.0 - 180.0
        mirror = az < 0
        a = -az if mirror else az
        i = self.nearest(a, el_deg)
        hl, hr = self.ir[i, 0], self.ir[i, 1]
        if a < 0.5 or a > 179.5:  # median plane: no preferred side
            hl = hr = 0.5 * (hl + hr)
        hl, hr = (hr, hl) if mirror else (hl, hr)
        return hl * self.gain, hr * self.gain


# ------------------------------------------------------------------------------------------------ rendering
def render_static(h, sources):
    """sources: [(signal, az, el), ...] -> (2, n)."""
    n = max(len(s) for s, _, _ in sources) + h.n - 1
    out = np.zeros((2, n))
    for s, az, el in sources:
        hl, hr = h.pair(az, el)
        m = len(s) + h.n - 1
        out[0, :m] += fftconvolve(s, hl)
        out[1, :m] += fftconvolve(s, hr)
    return out


def render_moving(h, s, az_fn, el_fn, block=2048):
    """One source whose direction follows az_fn(t), el_fn(t) (degrees, t in seconds).
    Overlap-add with periodic-Hann windows at 50% overlap (weights sum to exactly 1); each block uses the HRIR of
    its centre time."""
    hop = block // 2
    win = 0.5 - 0.5 * np.cos(2.0 * np.pi * np.arange(block) / block)
    n = len(s)
    xp = np.concatenate([np.zeros(hop), s, np.zeros(2 * block)])
    yp = np.zeros((2, len(xp) + h.n))
    for k in range((len(xp) - block) // hop + 1):
        seg = xp[k * hop:k * hop + block] * win
        if not np.any(seg):
            continue
        t = (k * hop) / FS  # block centre in original time
        hl, hr = h.pair(az_fn(t), el_fn(t))
        m = block + h.n - 1
        yp[0, k * hop:k * hop + m] += fftconvolve(seg, hl)
        yp[1, k * hop:k * hop + m] += fftconvolve(seg, hr)
    return yp[:, hop:hop + n + h.n - 1]


def virtual_speakers(h, left, right, angle):
    """Stereo -> binaural through two virtual loudspeakers at +angle (left) and -angle (right), ear level."""
    return render_static(h, [(left, +angle, 0.0), (right, -angle, 0.0)])


# ------------------------------------------------------------------------------------------------ test signals
def pink(n, rng, lo_hz=80.0):
    x = rng.standard_normal(n)
    spec = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1.0 / FS)
    f[0] = f[1]
    spec /= np.sqrt(f)
    spec[np.fft.rfftfreq(n, 1.0 / FS) < lo_hz] = 0.0
    y = np.fft.irfft(spec, n)
    return y / math.sqrt(float(np.mean(y ** 2)))


def burst(rng, dur, fade=0.02):
    n = int(dur * FS)
    y = pink(n, rng)
    nf = int(fade * FS)
    ramp = 0.5 - 0.5 * np.cos(np.pi * np.arange(nf) / nf)
    y[:nf] *= ramp
    y[-nf:] *= ramp[::-1]
    return y


def pan(sig, p):
    """Constant-power pan, p in [-1 (left), +1 (right)] -> (2, n)."""
    th = (p + 1.0) * math.pi / 4.0
    return np.stack([math.cos(th) * sig, math.sin(th) * sig])


def ks_pluck(freq, dur, rng, decay=0.996):
    N = int(round(FS / freq))
    n = int(dur * FS)
    x = np.zeros(n)
    x[:N] = rng.uniform(-1, 1, N)
    a = np.zeros(N + 2)
    a[0] = 1.0
    a[N] = -0.5 * decay
    a[N + 1] = -0.5 * decay
    y = lfilter([1.0], a, x)
    return y / max(1e-9, float(np.max(np.abs(y))))


def place(out, sig2, t0):
    i = int(t0 * FS)
    m = min(sig2.shape[1], out.shape[1] - i)
    if m > 0:
        out[:, i:i + m] += sig2[:, :m]


def stereo_scene(seed=7):
    """22 s synthetic stereo scene: panned noise bursts | beat with bass/plucks/hats | wide pad + centre tone + pings."""
    rng = np.random.default_rng(seed)
    T = 22.0
    out = np.zeros((2, int(T * FS)))
    # A (0-6 s): hard-left, centre, hard-right noise bursts
    t, k = 0.0, 0
    while t < 5.9:
        place(out, pan(0.7 * burst(rng, 0.35), (-1.0, 0.0, 1.0)[k % 3]), t)
        t += 0.6
        k += 1
    # B (6-14 s): 120 BPM
    t0 = 6.0
    roots = (55.0, 43.65, 65.41, 49.0)  # A1 F1 C2 G1
    penta = (220.0, 261.63, 293.66, 329.63, 392.0, 440.0, 392.0, 329.63)
    for beat in range(16):
        tb = t0 + 0.5 * beat
        n = int(0.16 * FS)
        tt = np.arange(n) / FS
        kick = np.sin(2 * np.pi * (45.0 * tt + 75.0 * (1 - np.exp(-tt * 30)) / 30.0)) * np.exp(-tt * 22)
        place(out, pan(0.9 * kick, 0.0), tb)
        if beat % 4 == 0:
            r = roots[(beat // 4) % 4]
            tt = np.arange(int(2.0 * FS)) / FS
            bass = (np.sin(2 * np.pi * r * tt) + 0.4 * np.sin(4 * np.pi * r * tt)) * np.exp(-tt * 1.3)
            place(out, pan(0.5 * bass, 0.0), tb)
        for half in range(2):
            th = tb + 0.25 * half
            n = int(0.06 * FS)
            hat = np.diff(rng.standard_normal(n + 1)) * np.exp(-np.arange(n) / FS * 70)
            place(out, pan(0.35 * hat, -1.0 if (beat * 2 + half) % 2 == 0 else 1.0), th)
            note = penta[(beat * 2 + half) % len(penta)]
            p = 0.8 * math.sin(2 * math.pi * th / 4.0)
            place(out, pan(0.35 * ks_pluck(note, 0.5, rng), p), th)
    # C (14-22 s): wide decorrelated pad, centre vibrato tone, hard-left / hard-right pings
    tt = np.arange(int(8.0 * FS)) / FS
    swell = np.sin(np.pi * tt / 8.0) ** 2
    pad = np.stack([pink(len(tt), rng, 200.0), pink(len(tt), rng, 200.0)])
    pad = np.stack([np.convolve(pad[c], np.ones(8) / 8.0, mode="same") for c in range(2)]) * swell * 0.25
    place(out, pad, 14.0)
    tone = 0.25 * np.sin(2 * np.pi * (440.0 * tt + 3.0 * np.sin(2 * np.pi * 5.0 * tt) / (2 * np.pi) * 1.0)) * swell
    place(out, pan(tone, 0.0), 14.0)
    for j in range(4):
        place(out, pan(0.4 * ks_pluck(1760.0, 0.6, rng), -1.0), 14.5 + 2.0 * j)
        place(out, pan(0.4 * ks_pluck(1319.0, 0.6, rng), +1.0), 15.5 + 2.0 * j)
    return out


# ------------------------------------------------------------------------------------------------ output
def db(x):
    return 20.0 * math.log10(max(float(x), 1e-12))


def rms(x):
    return math.sqrt(float(np.mean(np.square(x))))


def write_family(outdir, files, target_rms_db=-22.0, peak_db=-1.0, seed=11):
    """files: {name: (2, n) float}. Level-match every file to the same RMS with ONE common gain family-wide only when the
    peak limit forces it (so A/B comparisons stay level-matched). 16-bit PCM with TPDF dither."""
    rng = np.random.default_rng(seed)
    gains = {k: 10 ** (target_rms_db / 20.0) / rms(v) for k, v in files.items()}
    worst = max(float(np.max(np.abs(v))) * gains[k] for k, v in files.items())
    lim = 10 ** (peak_db / 20.0)
    extra = min(1.0, lim / worst)
    rep = {}
    for k, v in files.items():
        y = v * gains[k] * extra
        q = y.T * 32767.0 + (rng.random(y.T.shape) - rng.random(y.T.shape))
        pcm = np.clip(np.round(q), -32768, 32767).astype(np.int16)
        wavfile.write(os.path.join(outdir, k + ".wav"), FS, pcm)
        rep[k] = dict(sec=round(y.shape[1] / FS, 2), peak_dbfs=round(db(np.max(np.abs(y))), 2),
                      rms_dbfs=round(db(rms(y)), 2), lr_rms_diff_db=round(db(rms(y[0])) - db(rms(y[1])), 2),
                      family_extra_gain_db=round(db(extra), 2))
    return rep


# ------------------------------------------------------------------------------------------------ checks
def sanity_table(h):
    rows = []
    for az in (0.0, 30.0, -30.0, 90.0, -90.0, 180.0):
        hl, hr = h.pair(az, 0.0)
        cc = np.correlate(hr, hl, mode="full")
        lag = int(np.argmax(np.abs(cc))) - (len(hl) - 1)
        rows.append(dict(az=az, ild_db=round(10 * math.log10(np.sum(hl ** 2) / np.sum(hr ** 2)), 1),
                         itd_samples=lag, itd_ms=round(1000.0 * lag / FS, 2)))
    return rows


def check_symmetry(h, rng):
    s = pink(FS * 2, rng)
    y = virtual_speakers(h, s, s, 30.0)  # centre phantom: mono in both speakers
    sym = db(rms(y[0])) - db(rms(y[1]))
    yl = virtual_speakers(h, s, np.zeros_like(s), 30.0)
    yr = virtual_speakers(h, np.zeros_like(s), s, 30.0)
    left_only = db(rms(yl[0])) - db(rms(yl[1]))
    mirror_err = float(np.max(np.abs(yl[0] - yr[1])))
    return dict(centre_phantom_lr_db=round(sym, 3), left_only_ear_ratio_db=round(left_only, 1),
                mirror_max_abs_err=mirror_err)


def to_float(x):
    if x.dtype == np.int16:
        return x.astype(np.float64) / 32768.0
    if x.dtype == np.int32:
        return x.astype(np.float64) / 2147483648.0
    if x.dtype == np.uint8:
        return (x.astype(np.float64) - 128.0) / 128.0
    return x.astype(np.float64)


# ------------------------------------------------------------------------------------------------ selftest
def selftest():
    """No dataset needed: synthetic 'HRIR' set with an identity impulse, plus an asymmetric set for the mirror law."""
    n = 16
    pos = np.array([[a, e, 1.2] for e in (0.0, 30.0) for a in range(0, 360, 5)], dtype=np.float64)
    ir = np.zeros((len(pos), 2, n))
    ir[:, :, 0] = 1.0
    h = HrirSet(ir, pos, "identity")
    rng = np.random.default_rng(1)
    s = rng.standard_normal(30000)
    # 1) moving render with identity HRIR must reproduce the input (Hann OLA sums to 1), gain-normalized
    y = render_moving(h, s, lambda t: 10.0 * t, lambda t: 0.0)
    err = float(np.max(np.abs(y[0, :len(s)] / h.gain - s)))
    assert err < 1e-9, "OLA reconstruction error %g" % err
    # 2) mirror law: asymmetric set -> +az and -az are exact ear swaps
    ir2 = rng.standard_normal((len(pos), 2, n))
    h2 = HrirSet(ir2, pos, "random")
    for az in (20.0, 55.0, 90.0, 140.0):
        a, b = h2.pair(az), h2.pair(-az)
        assert np.array_equal(a[0], b[1]) and np.array_equal(a[1], b[0]), "mirror law broken at %s" % az
    c = h2.pair(0.0)
    assert np.array_equal(c[0], c[1]), "median plane must be ear-symmetric"
    # 3) levels: normalized set gives ~unit RMS for noise through one virtual speaker
    y = render_static(h2, [(s, 30.0, 0.0)])
    r = 0.5 * (rms(y[0]) + rms(y[1]))
    assert 0.5 < r < 2.0, "level normalization off: %g" % r
    # 4) family write: A/B files must end up with equal RMS and no clipping
    import tempfile
    d = tempfile.mkdtemp()
    rep = write_family(d, {"a": np.stack([s, s]) * 0.1, "b": np.stack([s, s]) * 3.0})
    assert abs(rep["a"]["rms_dbfs"] - rep["b"]["rms_dbfs"]) < 0.05 and rep["b"]["peak_dbfs"] <= -0.9, rep
    print("selftest OK (OLA err %.2e, family %s)" % (err, rep))


# ------------------------------------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--sadie", default="/tmp/sadie")
    ap.add_argument("--out", default="hrtf_listen")
    ap.add_argument("--input", help="optional stereo WAV to render through the virtual speakers (+-30 deg)")
    args = ap.parse_args()
    if args.selftest:
        selftest()
        return 0

    os.makedirs(args.out, exist_ok=True)
    sets = {"K": ("KEMAR", os.path.join(args.sadie, "D2/D2_HRIR_SOFA/D2_48K_24bit_256tap_FIR_SOFA.sofa")),
            "U": ("KU100", os.path.join(args.sadie, "D1/D1_HRIR_SOFA/D1_48K_24bit_256tap_FIR_SOFA.sofa"))}
    report = {"checks": {}, "files": {}}
    rng = np.random.default_rng(3)

    scene = stereo_scene()
    tour_az = [0.0, -45.0, -90.0, -135.0, 180.0, 135.0, 90.0, 45.0]  # front, then clockwise seen from above (to the right)
    burst_sig = [burst(rng, 0.6) for _ in tour_az]
    tour_len = int((0.6 + 0.5) * FS * len(tour_az)) + FS
    circ_turn = 7.0
    noise = pink(int(2 * circ_turn * FS), rng)

    families = {"tour": {}, "circle": {}, "stereo": {"0_stereo_original": scene}}
    custom = {}
    if args.input:
        sr, x = wavfile.read(args.input)
        x = to_float(x)
        x = np.stack([x, x]) if x.ndim == 1 else x.T[:2]
        if sr != FS:
            g = math.gcd(sr, FS)
            x = resample_poly(x, FS // g, sr // g, axis=1)
        custom["custom_original"] = x

    for key, (name, path) in sets.items():
        h = HrirSet.from_sofa(path, name)
        report["checks"][name] = dict(table=sanity_table(h), symmetry=check_symmetry(h, rng), n_taps=h.n, level_gain=h.gain)
        # tour
        tour = np.zeros((2, tour_len + h.n))
        for i, az in enumerate(tour_az):
            y = render_static(h, [(burst_sig[i], az, 0.0)])
            t0 = int(i * 1.1 * FS) + FS // 2
            tour[:, t0:t0 + y.shape[1]] += y
        families["tour"]["1_tour_%s_%s" % (key, name)] = tour
        # circle: turn 1 at ear level, turn 2 raised by 30 degrees; clockwise seen from above (az decreasing)
        circ = render_moving(h, noise, lambda t: -360.0 * (t % circ_turn) / circ_turn,
                             lambda t: 0.0 if t < circ_turn else 30.0)
        families["circle"]["2_circle_%s_%s" % (key, name)] = circ
        # stereo through virtual speakers
        families["stereo"]["3_stereo30_%s_%s" % (key, name)] = virtual_speakers(h, scene[0], scene[1], 30.0)
        if key == "K":
            families["stereo"]["4_stereo45_wide_%s_%s" % (key, name)] = virtual_speakers(h, scene[0], scene[1], 45.0)
        for cname, x in custom.items():
            families.setdefault("custom", {cname: x})["custom_%s_%s" % (key, name)] = virtual_speakers(h, x[0], x[1], 30.0)

    for fam, files in families.items():
        report["files"].update(write_family(args.out, files))

    with open(os.path.join(args.out, "report.json"), "w") as fh:
        json.dump(report, fh, indent=1)
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
