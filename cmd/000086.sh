# timeout=1500
# timeout=1500
export JAVA_HOME=$JAVA_HOME_17_X64
git fetch -q origin main && git reset -q --hard origin/main
git log --oneline | head -1
bash ci/prepare_android.sh >/dev/null 2>&1; echo "prepare rc=$?"
echo "=== minSdk in build.gradle (after patch)"
grep -n "minSdk" android/app/build.gradle
echo "=== Flutter's own default minSdk"
grep -rn "minSdkVersion" "$(dirname "$(dirname "$(which flutter)")")/packages/flutter_tools/gradle/src/main/groovy/flutter.groovy" 2>/dev/null | head -3
echo "=== Kotlin unit tests"
(cd android && ./gradlew :app:testDebugUnitTest --console=plain 2>&1 | grep -E "BUILD|FAILED|error:|^e: |warning:.*EngineHub|warning:.*EffectHealth" | head -30)
python3 - <<'PY'
import glob,re
tot=0
for f in sorted(glob.glob('android/app/build/test-results/testDebugUnitTest/*.xml')):
    m=re.search(r'tests="(\d+)" skipped="(\d+)" failures="(\d+)" errors="(\d+)"',open(f).read()); print(f.split('/')[-1],m.groups()); tot+=int(m.group(1))
print('kotlin tests total',tot)
PY
echo "=== release APK"
flutter build apk --release 2>&1 | tail -6
A=build/app/outputs/flutter-apk/app-release.apk
bash ci/check_native_libs.sh $A
bash ci/check_signing.sh $A
bash ci/check_apk_manifest.sh $A; echo "manifest rc=$?"
bash ci/check_docs_version.sh; echo "docs-version rc=$? (expected to fail until the docs are updated)"
cp $A $DS_ART/directional-audio-v0.5.1.apk
cp pubspec.lock $DS_ART/pubspec.lock
sha256sum $DS_ART/directional-audio-v0.5.1.apk; ls -l $DS_ART
