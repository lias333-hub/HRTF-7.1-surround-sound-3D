"""Loudness reference tools (Python reference; becomes the golden reference for the C++ meter / limiter later).

 * ITU-R BS.1770-4 loudness: K-weighting (48 kHz coefficients of the standard), 400 ms blocks with 75 % overlap,
   absolute gate -70 LUFS, relative gate -10 LU  ->  integrated loudness (LUFS); momentary loudness (400 ms) max.
 * True peak (dBTP): 4x oversampled peak.
 * Look-ahead peak limiter (offline, non-causal reference): linked stereo, 2 ms look-ahead (Hann-smoothed minimum
   filter -> the smoothed gain is never above the required gain), slow release; unity gain (bit exact) when the signal
   is below the ceiling; the true peak is verified and the ceiling is lowered iteratively if it is exceeded.
 * Level matching of a listening family so that A/B files are LOUDNESS-matched (K-weighted), not just RMS-matched.

Usage:
  python3 tools/loudness.py --selftest
  python3 tools/loudness.py --measure DIR                       (prints LUFS-I, LUFS-M max, dBTP, L-R per WAV)
  python3 tools/loudness.py --match IN_DIR OUT_DIR [--music-lufs -14] [--ceiling -1] [--knock-mode family|peak]
      files named S*  : music  -> integrated loudness = --music-lufs (limiter at --ceiling dBTP)
      files named K*  : knocks -> family: equal max momentary loudness, as loud as possible with true peak <= --ceiling
                                  peak: each file's own pure gain to the ceiling (no loudness matching). Never a limiter.
Notes: the 400 ms-block method is a measurement of a whole file; it is not a real-time meter. No dither is applied (16-bit
rounding noise is ~-98 dBFS, irrelevant at these levels).
"""
import os, sys, json, math, argparse
sys.dont_write_bytecode = True
import numpy as np
from scipy.io import wavfile
from scipy.signal import lfilter, resample_poly, fftconvolve
from scipy.ndimage import minimum_filter1d

FS = 48000
# BS.1770-4 K-weighting at 48 kHz: stage 1 = high-shelf (head effect), stage 2 = RLB high-pass
_B1 = [1.53512485958697, -2.69169618940638, 1.19839281085285]
_A1 = [1.0, -1.69065929318241, 0.73248077421585]
_B2 = [1.0, -2.0, 1.0]
_A2 = [1.0, -1.99004745483398, 0.99007225036621]


def k_weight(y):
    """y: (ch, n) float -> K-weighted copy."""
    return lfilter(_B2, _A2, lfilter(_B1, _A1, y, axis=1), axis=1)


def _block_power(y, block=0.4, hop=0.1):
    """Per-block sum over channels of the mean square of the K-weighted signal (channel gain 1 for L/R)."""
    n_b, n_h = int(round(block * FS)), int(round(hop * FS))
    if y.shape[1] < n_b:
        return np.zeros(0)
    yk = k_weight(y)
    cs = np.concatenate([np.zeros((yk.shape[0], 1)), np.cumsum(yk ** 2, axis=1)], axis=1)
    starts = np.arange(0, yk.shape[1] - n_b + 1, n_h)
    z = (cs[:, starts + n_b] - cs[:, starts]) / n_b
    return z.sum(axis=0)


def _lufs(power):
    return -0.691 + 10.0 * np.log10(np.maximum(power, 1e-30))


def integrated_lufs(y):
    p = _block_power(y)
    if p.size == 0:
        return float("-inf")
    l = _lufs(p)
    keep = l > -70.0
    if not np.any(keep):
        return float("-inf")
    gate = _lufs(np.mean(p[keep])) - 10.0
    keep &= l > gate
    return float(_lufs(np.mean(p[keep]))) if np.any(keep) else float("-inf")


def momentary_max_lufs(y):
    p = _block_power(y)
    return float(np.max(_lufs(p))) if p.size else float("-inf")


def true_peak_db(y):
    up = resample_poly(y, 4, 1, axis=1)
    return 20.0 * math.log10(max(float(np.max(np.abs(up))), 1e-12))


def limit(y, ceiling_db=-1.0, look_ms=2.0, rel_ms=120.0, max_iter=6):
    """Returns (limited, max_gain_reduction_db). Never changes a signal that is already below the ceiling."""
    ceil = ceiling_db
    for _ in range(max_iter):
        c = 10.0 ** (ceil / 20.0)
        env = np.max(np.abs(y), axis=0)
        g_raw = np.minimum(1.0, c / np.maximum(env, 1e-12))
        if np.all(g_raw >= 1.0):
            out, gmax = y.copy(), 0.0
        else:
            L = max(1, int(round(look_ms * 1e-3 * FS)))
            pad = np.concatenate([np.ones(2 * L), g_raw, np.ones(2 * L)])
            g_min = minimum_filter1d(pad, size=2 * L + 1, mode="nearest")
            w = np.hanning(2 * L + 3)[1:-1]
            w /= w.sum()
            g_s = fftconvolve(g_min, w, mode="same")[2 * L:2 * L + len(g_raw)]
            g_s = np.minimum(g_s, g_raw)               # guard against float error: never above the required gain
            a = 1.0 - math.exp(-1.0 / (rel_ms * 1e-3 * FS))
            g = np.empty_like(g_s)
            prev = 1.0
            for i in range(len(g_s)):                  # release: the gain may only rise slowly (never above g_s)
                v = prev + (1.0 - prev) * a
                prev = g_s[i] if g_s[i] < v else v
                g[i] = prev
            g = np.where(g > 1.0 - 1e-12, 1.0, g)
            out = y * g[None, :]
            gmax = float(-20.0 * math.log10(max(float(np.min(g)), 1e-12)))
        tp = true_peak_db(out)
        if tp <= ceiling_db + 0.005:
            return out, gmax
        ceil -= (tp - ceiling_db) + 0.02               # inter-sample peaks: lower the sample ceiling and redo
    return out, gmax


def load_wav(path):
    sr, x = wavfile.read(path)
    assert sr == FS, "expected %d Hz" % FS
    assert x.dtype == np.int16, "expected 16-bit PCM"
    return x.T.astype(np.float64) / 32768.0


def save_wav(path, y):
    q = np.round(y.T * 32767.0)
    assert np.max(np.abs(q)) <= 32767, "clipping on export"
    wavfile.write(path, FS, q.astype(np.int16))


def measure(y):
    return {"lufs_i": round(integrated_lufs(y), 2), "lufs_m_max": round(momentary_max_lufs(y), 2),
            "true_peak_db": round(true_peak_db(y), 2),
            "lr_db": round(10.0 * math.log10((np.mean(y[0] ** 2) + 1e-30) / (np.mean(y[1] ** 2) + 1e-30)), 2)}


def match_family(files, music_lufs=-14.0, ceiling_db=-1.0, knock_mode="family"):
    """files: {name: (2, n) float}. Returns ({name: processed}, {name: report}). See the module docstring.
    knock_mode 'family': equal max-momentary loudness across the K files (the peakiest file sets the level);
    'peak': each K file gets its own pure gain so that its true peak sits at the ceiling (no limiter; NOT loudness-matched)."""
    out, rep = {}, {}
    music = {k: v for k, v in files.items() if k.startswith("S")}
    knock = {k: v for k, v in files.items() if k.startswith("K")}
    for k, x in music.items():
        before = measure(x)
        g = music_lufs - before["lufs_i"]
        for _ in range(8):
            y, gr = limit(x * 10.0 ** (g / 20.0), ceiling_db)
            err = music_lufs - integrated_lufs(y)
            if abs(err) < 0.05:
                break
            g += err
        out[k] = y
        rep[k] = {"before": before, "after": measure(y), "gain_db": round(g, 2), "max_gain_reduction_db": round(gr, 2)}
    if knock:
        mm = {k: momentary_max_lufs(v) for k, v in knock.items()}
        tp = {k: true_peak_db(v) for k, v in knock.items()}
        # common target = the highest max-momentary that every file can reach without its true peak passing the ceiling
        target = min(mm[k] + (ceiling_db - tp[k]) for k in knock)
        for k, x in knock.items():
            g = (ceiling_db - tp[k]) if knock_mode == "peak" else (target - mm[k])
            y = x * 10.0 ** (g / 20.0)
            out[k] = y
            rep[k] = {"before": measure(x), "after": measure(y), "gain_db": round(g, 2), "max_gain_reduction_db": 0.0}
    return out, rep


def selftest():
    t = np.arange(int(20 * FS)) / FS
    sine = np.sin(2 * np.pi * 997.0 * t)
    # EBU Tech 3341: stereo 997 Hz sine at -23 dBFS -> -23.0 LUFS (and -33 -> -33.0); tolerance +-0.1
    for lev in (-23.0, -33.0):
        y = np.stack([sine, sine]) * 10.0 ** (lev / 20.0)
        v = integrated_lufs(y)
        assert abs(v - lev) < 0.1, "K-weighting/meter off: %.3f vs %.1f" % (v, lev)
    # one channel only: 3 dB lower (two equal channels add in power)
    y1 = np.stack([sine, 0 * sine]) * 10.0 ** (-23.0 / 20.0)
    assert abs(integrated_lufs(y1) - (-26.0)) < 0.1
    # relative gating (EBU 3341 case): 10 s @ -36, 60 s @ -23, 10 s @ -36 -> -23.0 (the quiet parts are gated out)
    seg = lambda sec, lev: np.stack([np.sin(2 * np.pi * 997.0 * np.arange(int(sec * FS)) / FS)] * 2) * 10.0 ** (lev / 20.0)
    y = np.concatenate([seg(10, -36.0), seg(60, -23.0), seg(10, -36.0)], axis=1)
    assert abs(integrated_lufs(y) - (-23.0)) < 0.1, integrated_lufs(y)
    # absolute gate: pure silence + very quiet tone below -70 LUFS -> -inf
    assert integrated_lufs(seg(5, -80.0)) == float("-inf")
    # true peak >= sample peak; limiter: quiet signal untouched (bit exact), loud signal ends below the ceiling
    r = np.random.default_rng(1)
    noise = r.standard_normal((2, 5 * FS)) * 0.05
    assert np.array_equal(limit(noise, -1.0)[0], noise)
    loud = np.stack([sine[:5 * FS], np.roll(sine[:5 * FS], 7)]) * 1.8 + r.standard_normal((2, 5 * FS)) * 0.02
    lim, gr = limit(loud, -1.0)
    assert true_peak_db(lim) <= -0.995 and gr > 4.0, (true_peak_db(lim), gr)
    assert true_peak_db(loud) >= 20 * math.log10(float(np.max(np.abs(loud)))) - 1e-9
    # family matching hits the target
    fam = {"S_a": np.stack([sine[:10 * FS], sine[:10 * FS]]) * 0.05, "S_b": noise[:, :4 * FS] * 2.0}
    res, rep = match_family(fam, -14.0, -1.0)
    for k in fam:
        assert abs(integrated_lufs(res[k]) - (-14.0)) < 0.1 and true_peak_db(res[k]) <= -0.99, (k, rep[k])
    print("loudness selftest OK")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--measure")
    ap.add_argument("--match", nargs=2, metavar=("IN_DIR", "OUT_DIR"))
    ap.add_argument("--music-lufs", type=float, default=-14.0)
    ap.add_argument("--ceiling", type=float, default=-1.0)
    ap.add_argument("--suffix", default="_loud")
    ap.add_argument("--knock-mode", choices=("family", "peak"), default="family")
    a = ap.parse_args()
    if a.selftest:
        selftest()
        return 0
    if a.measure:
        for n in sorted(os.listdir(a.measure)):
            if n.endswith(".wav"):
                m = measure(load_wav(os.path.join(a.measure, n)))
                print("%-32s LUFS-I %7.2f  LUFS-M max %7.2f  TP %6.2f dBTP  L-R %+5.2f dB" % (n[:-4], m["lufs_i"], m["lufs_m_max"], m["true_peak_db"], m["lr_db"]))
        return 0
    if a.match:
        src, dst = a.match
        os.makedirs(dst, exist_ok=True)
        files = {n[:-4]: load_wav(os.path.join(src, n)) for n in sorted(os.listdir(src)) if n.endswith(".wav") and n[0] in "SK"}
        res, rep = match_family(files, a.music_lufs, a.ceiling, a.knock_mode)
        for k, y in res.items():
            save_wav(os.path.join(dst, k + a.suffix + ".wav"), y)
        with open(os.path.join(dst, "report_loudness.json"), "w") as fh:
            json.dump(rep, fh, indent=1)
        for k, r in rep.items():
            b, af = r["before"], r["after"]
            print("%-30s I %7.2f -> %7.2f  Mmax %7.2f -> %7.2f  TP %6.2f -> %6.2f  gain %+6.2f  GRmax %4.2f  L-R %+5.2f" % (
                k[:30], b["lufs_i"], af["lufs_i"], b["lufs_m_max"], af["lufs_m_max"], b["true_peak_db"], af["true_peak_db"],
                r["gain_db"], r["max_gain_reduction_db"], af["lr_db"]))
        return 0
    ap.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
