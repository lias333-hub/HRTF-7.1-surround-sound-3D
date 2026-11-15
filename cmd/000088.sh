# timeout=1500
# timeout=1500
export JAVA_HOME=$JAVA_HOME_17_X64
git fetch -q origin main && git reset -q --hard origin/main
git log --oneline | head -1
bash ci/prepare_android.sh >/dev/null 2>&1; echo "prepare rc=$?"
grep -c "checkOnly" android/app/build.gradle
echo "=== lint (must pass)"
(cd android && ./gradlew :app:lintDebug --console=plain 2>&1 | grep -E "BUILD|FAILED|Error:|errors" | head -10)
echo "=== analyze + tests"
flutter analyze 2>&1 | tail -2
flutter test 2>&1 | tail -1
echo "=== Kotlin tests"
(cd android && ./gradlew :app:testDebugUnitTest --console=plain 2>&1 | grep -E "BUILD|FAILED|^e: " | head)
echo "=== release APK"
flutter build apk --release 2>&1 | tail -2
A=build/app/outputs/flutter-apk/app-release.apk
bash ci/check_native_libs.sh $A
bash ci/check_signing.sh $A
bash ci/check_apk_manifest.sh $A
cp $A $DS_ART/directional-audio-v0.5.1.apk
sha256sum $DS_ART/directional-audio-v0.5.1.apk
cp $A /tmp/da.apk
