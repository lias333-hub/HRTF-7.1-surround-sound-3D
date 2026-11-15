# timeout=300
# timeout=300
echo "--- tools on the box"
python3 -V
python3 -c "import numpy,scipy;print('numpy',numpy.__version__,'scipy',scipy.__version__)" 2>&1 | tail -1
python3 -c "import h5py;print('h5py',h5py.__version__)" 2>&1 | tail -1
echo "--- zenodo record 12092466"
curl -sS -m 90 -L https://zenodo.org/api/records/12092466 -o /tmp/z.json -w "http=%{http_code} size=%{size_download}\n"
python3 - <<'PY'
import json
d = json.load(open('/tmp/z.json'))
m = d.get('metadata', {})
print('title:', m.get('title'))
print('license:', m.get('license'))
print('version/date:', m.get('version'), m.get('publication_date'))
print('rights/notes:', str(m.get('rights'))[:300])
tot = 0
for f in d.get('files', []):
    sz = f.get('size', 0)
    tot += sz
    print('%10.1f MB  %s' % (sz / 1e6, f.get('key')))
print('files:', len(d.get('files', [])), 'total MB:', round(tot / 1e6, 1))
with open('/tmp/z_files.txt', 'w') as fh:
    for f in d.get('files', []):
        fh.write('%s %s\n' % (f.get('key'), (f.get('links') or {}).get('self', '')))
PY
echo "--- license file text (if any)"
L=$(grep -i license /tmp/z_files.txt | head -1)
echo "license entry: $L"
URL=$(echo "$L" | awk '{print $2}')
if [ -n "$URL" ]; then curl -sS -m 60 -L "$URL" | head -c 3000; echo; fi
