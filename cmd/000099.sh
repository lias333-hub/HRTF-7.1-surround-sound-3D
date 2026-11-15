# timeout=500
# timeout=500
cd "$DS_REPO"
git fetch -q origin main && git reset -q --hard origin/main
git log --oneline | head -1
[ -f /tmp/sadie/D2/D2_HRIR_SOFA/D2_48K_24bit_256tap_FIR_SOFA.sofa ] || bash tools/fetch_sadie.sh /tmp/sadie 2>&1 | tail -3
[ -x /tmp/venv/bin/python ] || { python3 -m venv /tmp/venv && timeout 250 /tmp/venv/bin/pip install -q numpy scipy h5py 2>&1 | tail -2; }
echo "--- selftest"
/tmp/venv/bin/python tools/hrtf_render.py --selftest 2>&1 | cut -c1-160
OUT="$DS_ART/hrtf_listen_v1"
rm -rf "$OUT"; mkdir -p "$OUT"
echo "--- render"
/tmp/venv/bin/python tools/hrtf_render.py --sadie /tmp/sadie --out "$OUT" > /tmp/render.log 2>&1; echo "render rc=$?"
tail -3 /tmp/render.log | cut -c1-200
/tmp/venv/bin/python - <<'PY'
import json
r = json.load(open("/tmp/render.log".replace("render.log", "render.log"))) if False else None
PY
/tmp/venv/bin/python - "$OUT/report.json" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))
for name, c in r["checks"].items():
    print("==", name, "taps", c["n_taps"], "level_gain %.3f" % c["level_gain"])
    for row in c["table"]:
        print("   az %6.1f  ILD %+5.1f dB  ITD %+3d samples (%+.2f ms)" % (row["az"], row["ild_db"], row["itd_samples"], row["itd_ms"]))
    print("   symmetry:", c["symmetry"])
print("== files")
for k, v in r["files"].items():
    print("  %-32s %5.1fs peak %6.2f dBFS rms %6.2f dBFS L-R %+.2f dB extra %+.2f" % (k, v["sec"], v["peak_dbfs"], v["rms_dbfs"], v["lr_rms_diff_db"], v["family_extra_gain_db"]))
PY
cp /tmp/sadie/LICENSE.txt "$OUT/SADIE_II_LICENSE_Apache-2.0.txt"
cat > "$OUT/ATTRIBUTION.txt" <<'TXT'
These audio files are MODIFIED (processed) derivatives of the SADIE II Database HRIRs.
SADIE II Database, AudioLab, University of York. Copyright 2018, University of York. Licensed under the Apache License 2.0
(copy of the license in SADIE_II_LICENSE_Apache-2.0.txt). Data: https://zenodo.org/records/12092466
Reference: Armstrong, Thresh, Murphy, Kearney, "A Perceptual Evaluation of Individual and Non-Individual HRTFs:
A Case Study of the SADIE II Database", Applied Sciences 8(11):2029, 2018. https://doi.org/10.3390/app8112029
Changes: HRIRs symmetrized (left/right mirror), level-normalized, convolved with synthetic test signals.
Generator: tools/hrtf_render.py in the Directional Audio repository.
TXT
ls -la "$OUT" | awk '{print $5, $9}'
