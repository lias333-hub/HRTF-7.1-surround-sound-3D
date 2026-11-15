# timeout=400
# timeout=400
cd "$DS_REPO"
git fetch -q origin main && git reset -q --hard origin/main
bash tools/fetch_sadie.sh /tmp/sadie 2>&1 | tail -4
[ -x /tmp/venv/bin/python ] || { python3 -m venv /tmp/venv && timeout 250 /tmp/venv/bin/pip install -q numpy scipy h5py 2>&1 | tail -2; }
/tmp/venv/bin/python - <<'PY'
import h5py, numpy as np
for tag in ("D2", "D1"):
    p = "/tmp/sadie/%s/%s_HRIR_SOFA/%s_48K_24bit_256tap_FIR_SOFA.sofa" % (tag, tag, tag)
    f = h5py.File(p, "r")
    print("=====", tag, p.split("/")[-1])
    print("global attrs:", {k: (v.decode() if isinstance(v, bytes) else v) for k, v in f.attrs.items() if k in ("Conventions", "Title", "SOFAConventions", "License", "DataType", "RoomType", "Organization", "AuthorContact", "Comment")})
    for k in ("Data.IR", "Data.SamplingRate", "Data.Delay", "SourcePosition", "ReceiverPosition", "ListenerPosition", "EmitterPosition"):
        if k in f:
            d = f[k]
            a = {kk: (vv.decode() if isinstance(vv, bytes) else vv) for kk, vv in d.attrs.items() if kk in ("Type", "Units", "LONGNAME")}
            print(k, d.shape, d.dtype, a)
    ir = f["Data.IR"][:]
    pos = f["SourcePosition"][:]
    fs = float(np.array(f["Data.SamplingRate"][:]).ravel()[0])
    print("fs", fs, "delay", np.array(f["Data.Delay"][:]).ravel()[:4] if "Data.Delay" in f else None)
    print("radius unique:", np.unique(np.round(pos[:, 2], 3))[:5])
    print("elevations unique:", np.unique(np.round(pos[:, 1], 1)))
    h = pos[np.abs(pos[:, 1]) < 0.5]
    az = np.sort(np.unique(np.round(h[:, 0], 2)))
    print("el=0 count:", len(h), "az range", az.min(), az.max(), "first steps", np.diff(az)[:6])
    # sign convention: nearest to az=90 and az=-90 (=270)
    def nearest(a, e=0.0):
        d = (pos[:, 0] - a + 180) % 360 - 180
        i = np.argmin(d ** 2 + (pos[:, 1] - e) ** 2)
        return i
    for a in (0, 30, 90, 270):
        i = nearest(a)
        L, R = ir[i, 0], ir[i, 1]
        eL, eR = float(np.sum(L ** 2)), float(np.sum(R ** 2))
        # ITD: lag of max cross-corr (positive lag => R later than L)
        n = len(L)
        cc = np.correlate(R, L, mode="full")
        lag = int(np.argmax(np.abs(cc))) - (n - 1)
        print("az=%5.1f (grid %.1f,%.1f): energy L/R dB = %+.1f  | R-L lag = %+d samples (%.2f ms) | peak L %.3f R %.3f" % (a, pos[i, 0], pos[i, 1], 10 * np.log10(eL / eR), lag, 1000 * lag / fs, np.max(np.abs(L)), np.max(np.abs(R))))
PY
