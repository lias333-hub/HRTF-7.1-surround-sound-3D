# timeout=560
# timeout=560
cd "$DS_REPO"
git fetch -q origin main && git reset -q --hard origin/main
git log --oneline | head -1
[ -f /tmp/sadie/D2/D2_HRIR_SOFA/D2_48K_24bit_256tap_FIR_SOFA.sofa ] || bash tools/fetch_sadie.sh /tmp/sadie 2>&1 | tail -3
[ -x /tmp/venv/bin/python ] || { python3 -m venv /tmp/venv && timeout 250 /tmp/venv/bin/pip install -q numpy scipy h5py 2>&1 | tail -2; }
echo "--- selftest"
/tmp/venv/bin/python tools/hrtf_render.py --selftest 2>&1 | cut -c1-120
OUT="$DS_ART/hrtf_listen_round3"
rm -rf "$OUT"; mkdir -p "$OUT"
echo "--- render round 3"
( time /tmp/venv/bin/python tools/hrtf_render.py --round3 --sadie /tmp/sadie --out "$OUT" > /tmp/render3.log 2>&1 ) 2>&1 | grep real
tail -2 /tmp/render3.log | cut -c1-200
/tmp/venv/bin/python - "$OUT/report_round3.json" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))
for k, v in r["files"].items():
    print("  %-30s %5.1fs peak %6.2f rms %6.2f extra %+.2f  IACC all/lo/hi %s/%s/%s" % (k, v["sec"], v["peak_dbfs"], v["rms_dbfs"], v["family_extra_gain_db"], v["iacc"]["all"], v["iacc"]["lo"], v["iacc"]["hi"]))
PY
cp /tmp/sadie/LICENSE.txt "$OUT/SADIE_II_LICENSE_Apache-2.0.txt"
cat > "$OUT/ATTRIBUTION.txt" <<'TXT'
These audio files are MODIFIED (processed) derivatives of the SADIE II Database HRIRs.
SADIE II Database, AudioLab, University of York. Copyright 2018, University of York. Licensed under the Apache License 2.0
(copy of the license in SADIE_II_LICENSE_Apache-2.0.txt). Data: https://zenodo.org/records/12092466
Reference: Armstrong, Thresh, Murphy, Kearney, "A Perceptual Evaluation of Individual and Non-Individual HRTFs:
A Case Study of the SADIE II Database", Applied Sciences 8(11):2029, 2018. https://doi.org/10.3390/app8112029
Changes: HRIRs level-normalized and left/right-symmetrized; files whose name ends in _DF are additionally
diffuse-field equalized (short minimum-phase FIR). Convolved with synthetic test signals (door knock, EDM-style loop),
optionally inside a synthetic shoebox room and/or fed to 6 virtual speakers.
Generator: tools/hrtf_render.py (--round3) in the Directional Audio repository.
TXT
ls -la "$OUT" | awk '{print $5, $9}'
