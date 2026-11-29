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
from scipy.signal import butter, fftconvolve, lfilter, resample_poly, sosfilt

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


# ------------------------------------------------------------------------------------------------ synthetic room
class Room:
    """Shoebox room for the externalization test (round 2). Listener faces +x, left = +y, up = +z (metres).
    rt60 : reverberation time (s) -> wall reflection coefficient via Sabine.
    drr_db : direct-to-reverberant ENERGY ratio of the whole reverberant part (early + late), same for every direction.
    er_share : share of the reverberant energy given to the early (image-source) part, the rest is the late tail."""

    def __init__(self, rt60=0.5, drr_db=0.0, dims=(6.0, 4.5, 2.8), listener=(2.3, 2.1, 1.2), order=3,
                 er_share=0.25, tail_start=0.03):
        self.rt60, self.drr_db, self.dims, self.listener = rt60, drr_db, dims, listener
        self.order, self.er_share, self.tail_start = order, er_share, tail_start


class BrirSet:
    """Binaural room impulse responses for a source `dist` m away, built on demand per direction (cached).
    direct = the HRIR; early part = image sources (order <= room.order), each filtered by the HRIR of ITS arrival
    direction; late part = decaying, left/right-decorrelated noise (above 3 kHz it decays twice as fast).
    The reverberant energy is scaled so that direct/reverberant = room.drr_db for every direction (the HRIR set is
    level-normalized so that the direct energy is ~1). Same .pair()/.n interface as HrirSet. NOT a measured room."""
    C = 343.0

    def __init__(self, h, room, seed=1, dist=1.2, step=2.5):
        self.h, self.room, self.dist, self.step = h, room, dist, step
        L = np.array(room.dims, dtype=np.float64)
        vol = float(np.prod(L))
        surf = 2.0 * (L[0] * L[1] + L[0] * L[2] + L[1] * L[2])
        self.alpha = min(0.9, max(0.02, 0.161 * vol / (surf * room.rt60)))
        self.beta = math.sqrt(1.0 - self.alpha)
        self.rev_energy = 10.0 ** (-room.drr_db / 10.0)
        self.n_tail = int((1.15 * room.rt60 + 0.05) * FS)
        self.n = self.n_tail + h.n + 8
        self._cache = {}
        N = room.order
        self._images = []
        for nx in range(-N, N + 1):
            for ny in range(-N, N + 1):
                for nz in range(-N, N + 1):
                    for qx in (0, 1):
                        for qy in (0, 1):
                            for qz in (0, 1):
                                refl = (abs(nx - qx) + abs(nx) + abs(ny - qy) + abs(ny) + abs(nz - qz) + abs(nz))
                                if 1 <= refl <= N:
                                    self._images.append((nx, ny, nz, qx, qy, qz, refl))
        self.tail = self._make_tail(seed)

    def _make_tail(self, seed):
        r = self.room
        rng = np.random.default_rng(seed)
        n = self.n_tail
        t = np.arange(n) / FS
        late = np.maximum(t - r.tail_start, 0.0)
        env_lo = np.exp(-6.91 * late / r.rt60)           # -60 dB after rt60
        env_hi = np.exp(-6.91 * late / (0.5 * r.rt60))   # high band: half the reverberation time
        sos_lo = butter(4, 3000.0, "low", fs=FS, output="sos")
        sos_hi = butter(4, 3000.0, "high", fs=FS, output="sos")
        out = np.zeros((2, n))
        for c in range(2):
            x = rng.standard_normal(n)
            lo, hi = sosfilt(sos_lo, x), sosfilt(sos_hi, x)
            out[c] = lo / lo.std() * env_lo + 0.35 * hi / hi.std() * env_hi
        out *= np.clip((t - (r.tail_start - 0.02)) / 0.02, 0.0, 1.0)  # fade in around the tail start
        e = 0.5 * float(np.sum(out ** 2))
        return out * math.sqrt(self.rev_energy * (1.0 - r.er_share) / e)

    def _build(self, az, el):
        h, r = self.h, self.room
        L, lis = np.array(r.dims, dtype=np.float64), np.array(r.listener, dtype=np.float64)
        a, e = math.radians(az), math.radians(el)
        src = lis + self.dist * np.array([math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)])
        er = np.zeros((2, self.n))
        for nx, ny, nz, qx, qy, qz, refl in self._images:
            img = np.array([(1 - 2 * qx) * src[0] + 2 * nx * L[0],
                            (1 - 2 * qy) * src[1] + 2 * ny * L[1],
                            (1 - 2 * qz) * src[2] + 2 * nz * L[2]])
            v = img - lis
            d = float(np.linalg.norm(v))
            k = int(round((d - self.dist) / self.C * FS))  # relative to the direct sound
            hl, hr = h.pair(math.degrees(math.atan2(v[1], v[0])), math.degrees(math.asin(max(-1.0, min(1.0, v[2] / d)))))
            g = self.beta ** refl * self.dist / d
            er[0, k:k + h.n] += g * hl
            er[1, k:k + h.n] += g * hr
        e_er = 0.5 * float(np.sum(er ** 2))
        if e_er > 0.0:
            er *= math.sqrt(self.rev_energy * r.er_share / e_er)
        out = er
        out[:, :self.n_tail] += self.tail
        dl, dr = h.pair(az, el)
        out[0, :h.n] += dl
        out[1, :h.n] += dr
        return out

    def pair(self, az_deg, el_deg=0.0):
        az = ((az_deg + 180.0) % 360.0) - 180.0
        key = (round(az / self.step) * self.step, round(el_deg / 5.0) * 5.0)
        b = self._cache.get(key)
        if b is None:
            b = self._cache[key] = self._build(*key)
        return b[0], b[1]


def virtual_speakers_room(bl, br, left, right, angle):
    """Stereo -> binaural through two virtual loudspeakers in a room. bl / br are BrirSets with DIFFERENT tail seeds
    (the reverberation of two real loudspeakers is not coherent)."""
    hl_l, hl_r = bl.pair(+angle, 0.0)
    hr_l, hr_r = br.pair(-angle, 0.0)
    n = max(len(left), len(right)) + bl.n - 1
    out = np.zeros((2, n))
    out[0, :len(left) + bl.n - 1] += fftconvolve(left, hl_l)
    out[1, :len(left) + bl.n - 1] += fftconvolve(left, hl_r)
    out[0, :len(right) + br.n - 1] += fftconvolve(right, hr_l)
    out[1, :len(right) + br.n - 1] += fftconvolve(right, hr_r)
    return out


def room_stats(rev):
    """rev: (2, n) reverberant part only (BRIR minus the direct HRIR). Broadband T20-based RT60 estimate (Schroeder),
    interaural cross-correlation (|max| within +-1 ms) of the late part 50..300 ms."""
    e = rev[0] ** 2 + rev[1] ** 2
    edc = 10.0 * np.log10(np.maximum(np.cumsum(e[::-1])[::-1] / np.sum(e), 1e-12))
    i5, i25 = int(np.argmax(edc < -5.0)), int(np.argmax(edc < -25.0))
    a = rev[0, int(0.05 * FS):int(0.3 * FS)]
    b = rev[1, int(0.05 * FS):int(0.3 * FS)]
    den = math.sqrt(float(np.sum(a ** 2) * np.sum(b ** 2))) + 1e-30
    iacc = max(abs(float(np.dot(a[max(0, -k):len(a) - max(0, k)], b[max(0, k):len(b) - max(0, -k)]))) for k in range(-48, 49)) / den
    return dict(rt60_s=round(3.0 * (i25 - i5) / FS, 3), iacc_late=round(iacc, 3))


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
    # 5) synthetic room: reverberant energy = requested DRR, plausible decay, decorrelated late part, OLA path works
    room = Room(rt60=0.4, drr_db=3.0)
    br = BrirSet(h, room, seed=5)
    bl, brr = br.pair(30.0, 0.0)
    dl, dr = h.pair(30.0, 0.0)
    rev = np.stack([bl, brr])
    rev[0, :h.n] -= dl
    rev[1, :h.n] -= dr
    e_rev_db = 10.0 * math.log10(0.5 * float(np.sum(rev ** 2)))
    assert abs(e_rev_db - (-3.0)) < 0.1, "reverberant energy %.2f dB, wanted -3.00" % e_rev_db
    st = room_stats(rev)
    assert 0.2 < st["rt60_s"] < 0.45 and st["iacc_late"] < 0.3, st
    y = render_moving(br, s[:20000], lambda t: 40.0 * t, lambda t: 0.0)
    assert np.all(np.isfinite(y)) and y.shape == (2, 20000 + br.n - 1), y.shape
    print("selftest OK (OLA err %.2e, family %s, room %s)" % (err, rep, st))


# ------------------------------------------------------------------------------------------------ round 2: room
def tour_render(h, sigs, az_list):
    tour = np.zeros((2, int((0.6 + 0.5) * FS * len(az_list)) + FS + h.n))
    for i, az in enumerate(az_list):
        y = render_static(h, [(sigs[i], az, 0.0)])
        t0 = int(i * 1.1 * FS) + FS // 2
        tour[:, t0:t0 + y.shape[1]] += y
    return tour


def round2(args):
    """Externalization test, round 2: the SAME signals as round 1 (KEMAR) but inside a synthetic room."""
    os.makedirs(args.out, exist_ok=True)
    h = HrirSet.from_sofa(os.path.join(args.sadie, "D2/D2_HRIR_SOFA/D2_48K_24bit_256tap_FIR_SOFA.sofa"), "KEMAR")
    rng = np.random.default_rng(3)  # same draw order as main(): identical bursts / noise as round 1
    tour_az = [0.0, -45.0, -90.0, -135.0, 180.0, 135.0, 90.0, 45.0]
    burst_sig = [burst(rng, 0.6) for _ in tour_az]
    circ_turn = 7.0
    noise = pink(int(2 * circ_turn * FS), rng)
    scene = stereo_scene()
    presets = {"subtle": Room(rt60=0.35, drr_db=6.0), "medium": Room(rt60=0.5, drr_db=0.0),
               "strong": Room(rt60=0.8, drr_db=-6.0)}
    files, report = {}, {"rooms": {}, "files": {}}
    for i, (name, room) in enumerate(presets.items(), start=1):
        b = BrirSet(h, room, seed=1)
        bl, br_ = b.pair(30.0, 0.0)
        dl, dr = h.pair(30.0, 0.0)
        rev = np.stack([bl, br_])
        rev[0, :h.n] -= dl
        rev[1, :h.n] -= dr
        st = room_stats(rev)
        st.update(rt60_target=room.rt60, drr_db=room.drr_db, wall_alpha=round(b.alpha, 3), brir_taps=b.n)
        report["rooms"][name] = st
        files["R%d_tour_room_%s_KEMAR" % (i, name)] = tour_render(b, burst_sig, tour_az)
        if name == "medium":
            files["R4_circle_room_medium_KEMAR"] = render_moving(
                b, noise, lambda t: -360.0 * (t % circ_turn) / circ_turn, lambda t: 0.0 if t < circ_turn else 30.0)
        if name in ("medium", "subtle"):
            bl2, br2 = BrirSet(h, room, seed=11), BrirSet(h, room, seed=12)  # independent tails per loudspeaker
            files["R%d_music_room_%s_KEMAR" % (5 if name == "medium" else 6, name)] = virtual_speakers_room(
                bl2, br2, scene[0], scene[1], 30.0)
    report["files"].update(write_family(args.out, files))
    with open(os.path.join(args.out, "report_round2.json"), "w") as fh:
        json.dump(report, fh, indent=1)
    print(json.dumps(report, indent=1))
    return 0


# ------------------------------------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--round2", action="store_true", help="externalization test: KEMAR inside a synthetic room")
    ap.add_argument("--sadie", default="/tmp/sadie")
    ap.add_argument("--out", default="hrtf_listen")
    ap.add_argument("--input", help="optional stereo WAV to render through the virtual speakers (+-30 deg)")
    args = ap.parse_args()
    if args.selftest:
        selftest()
        return 0
    if args.round2:
        return round2(args)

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
