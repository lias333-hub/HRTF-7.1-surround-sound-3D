# timeout=600
# timeout=600
set -u
echo "--- LICENSE.txt: size, restriction keywords, tail"
curl -sS -m 60 -L https://zenodo.org/api/records/12092466/files/LICENSE.txt/content -o /tmp/LICENSE.txt
wc -lc /tmp/LICENSE.txt
grep -inE "commons clause|non-?commercial|research only|academic only|not for commercial" /tmp/LICENSE.txt || echo "(no restriction keywords found)"
tail -n 20 /tmp/LICENSE.txt
echo "--- python venv"
ls /opt/hostedtoolcache/Python 2>/dev/null | head
python3 -m venv /tmp/venv
timeout 280 /tmp/venv/bin/pip install -q numpy scipy h5py 2>&1 | tail -3
/tmp/venv/bin/python -c "import numpy,scipy,h5py;print('numpy',numpy.__version__,'scipy',scipy.__version__,'h5py',h5py.__version__)" 2>&1 | tail -1
echo "--- download D2 (KEMAR) + D1 (KU100) HRIR SOFA"
mkdir -p /tmp/sadie && cd /tmp/sadie
for k in D2 D1; do
  curl -sS -m 240 -L -o ${k}_HRIR_SOFA.zip "https://zenodo.org/api/records/12092466/files/${k}_HRIR_SOFA.zip/content" -w "$k http=%{http_code} bytes=%{size_download}\n"
  unzip -o -q ${k}_HRIR_SOFA.zip -d $k
done
find /tmp/sadie -type f ! -name "*.zip" -exec ls -la {} \;
