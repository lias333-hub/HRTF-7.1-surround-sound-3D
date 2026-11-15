# timeout=900
# timeout=900
export JAVA_HOME=$JAVA_HOME_17_X64
echo "=== Kotlin test result files"
find . -name 'TEST-*.xml' -path '*testDebugUnitTest*' 2>/dev/null | head
python3 - <<'PY'
import glob,re,subprocess
files = subprocess.run("find . -name 'TEST-*.xml' -path '*testDebugUnitTest*'", shell=True, capture_output=True, text=True).stdout.split()
tot=0
for f in sorted(files):
    s=open(f).read()
    m=re.search(r'tests="(\d+)" skipped="(\d+)" failures="(\d+)" errors="(\d+)"',s)
    print(f.split('/')[-1], m.groups()); tot+=int(m.group(1))
print('kotlin tests total', tot)
PY
echo "=== lint NewApi (report only, does not fail)"
cd android
cat >> app/build.gradle <<'G'

android {
    lint {
        checkOnly 'NewApi', 'InlinedApi'
        abortOnError false
        textReport true
        textOutput file("lint-report.txt")
        checkDependencies false
    }
}
G
./gradlew :app:lintDebug --console=plain 2>&1 | grep -E "BUILD|FAILED|error|Lint|lint" | head -20
echo "--- report"
cat app/lint-report.txt 2>/dev/null | head -80
ls -l app/lint-report.txt 2>/dev/null
