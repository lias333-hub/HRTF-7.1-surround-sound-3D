#!/usr/bin/env bash
# Fetch the SADIE II HRIR sets D1 (Neumann KU100) and D2 (KEMAR), 48 kHz / 24 bit / 256 taps, SOFA.
#
# Source : SADIE II Database, AudioLab, University of York (Zenodo record 12092466)
# License: Apache License 2.0 (copyright University of York). The original dataset must be referenced whenever it is
#          used, in original or modified form. Paper: Armstrong et al., "A Perceptual Evaluation of Individual and
#          Non-Individual HRTFs: A Case Study of the SADIE II Database", Appl. Sci. 8(11), 2029, 2018.
#
# The data is NOT stored in this repository (it is large and third-party); this script downloads it on demand.
# Usage: tools/fetch_sadie.sh [OUT_DIR]   (default /tmp/sadie). Needs curl + unzip + network access.
set -euo pipefail

OUT="${1:-/tmp/sadie}"
REC=12092466
BASE="https://zenodo.org/api/records/${REC}/files"

mkdir -p "$OUT"
cd "$OUT"
curl -fsS -m 90 -L -o LICENSE.txt "${BASE}/LICENSE.txt/content"

for k in D2 D1; do
  f="${k}/${k}_HRIR_SOFA/${k}_48K_24bit_256tap_FIR_SOFA.sofa"
  if [ ! -f "$f" ]; then
    curl -fsS -m 300 -L -o "${k}_HRIR_SOFA.zip" "${BASE}/${k}_HRIR_SOFA.zip/content"
    unzip -o -q "${k}_HRIR_SOFA.zip" '*48K_24bit_256tap*' -d "$k"
    rm -f "${k}_HRIR_SOFA.zip"
  fi
  sha256sum "$f"
done
echo "fetched into $OUT"
