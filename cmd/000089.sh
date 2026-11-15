# timeout=1500
# timeout=1500
export JAVA_HOME=$JAVA_HOME_17_X64
git fetch -q origin main && git reset -q --hard origin/main
git log --oneline | head -1
rm -rf android
bash ci/prepare_android.sh >/dev/null 2>&1; echo "clean prepare rc=$?"
grep -n "checkOnly\|abortOnError\|minSdk" android/app/build.gradle
echo "=== lint on clean tree (must pass)"
(cd android && ./gradlew :app:lintDebug --console=plain 2>&1 | grep -E "BUILD|FAILED|Error:|errors" | head -10)
echo "=== negative control: a deliberate unguarded API-23 call must FAIL the lint"
D=android/app/src/main/kotlin/com/directionalaudio/directional_audio
cat > $D/LintProbe.kt <<'KT'
package com.directionalaudio.directional_audio

import android.media.AudioDeviceInfo

fun lintProbe(d: AudioDeviceInfo): String = d.productName.toString()
KT
(cd android && ./gradlew :app:lintDebug --console=plain 2>&1 | grep -E "BUILD|FAILED|Error:|errors|NewApi" | head -6)
rm -f $D/LintProbe.kt
echo "=== lint again after removing the probe (must pass)"
(cd android && ./gradlew :app:lintDebug --console=plain 2>&1 | grep -E "BUILD|FAILED|Error:|errors" | head -4)
echo "=== release APK from the clean tree"
flutter build apk --release 2>&1 | tail -2
A=build/app/outputs/flutter-apk/app-release.apk
bash ci/check_native_libs.sh $A
bash ci/check_signing.sh $A
bash ci/check_apk_manifest.sh $A
cp $A $DS_ART/directional-audio-v0.5.1.apk
cp pubspec.lock $DS_ART/pubspec.lock
sha256sum $DS_ART/directional-audio-v0.5.1.apk
cp $A /tmp/da.apk
