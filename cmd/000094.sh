# timeout=1500
# timeout=1500
export JAVA_HOME=$JAVA_HOME_17_X64
git fetch -q origin main && git reset -q --hard origin/main
git log --oneline | head -1
bash ci/prepare_android.sh >/dev/null 2>&1; echo "prepare rc=$?"
(cd android && ./gradlew :app:lintDebug --console=plain 2>&1 | grep -E "BUILD|FAILED|Error:" | head -4)
flutter analyze 2>&1 | tail -1
flutter test 2>&1 | tail -1
(cd android && ./gradlew :app:testDebugUnitTest --console=plain 2>&1 | grep -E "BUILD|FAILED|^e: " | head -3)
flutter build apk --release 2>&1 | tail -1
A=build/app/outputs/flutter-apk/app-release.apk
bash ci/check_native_libs.sh $A && bash ci/check_signing.sh $A && bash ci/check_apk_manifest.sh $A
cp $A $DS_ART/directional-audio-v0.5.1.apk
sha256sum $DS_ART/directional-audio-v0.5.1.apk
cp $A /tmp/da.apk
cd "$DS_REPO"
emu install /tmp/da.apk 2>&1 | tail -1
emu launch com.directionalaudio.directional_audio | tail -1
sleep 5
emu logclear >/dev/null 2>&1
emu tapt 'Effects'; sleep 2
emu tapt 'Sound widening'; sleep 3
emu tapt 'Equalizer'; sleep 2
emu tapt 'Enable equalizer'; sleep 3
emu shot v051b_eq | tail -1
emu sh 'input swipe 540 1700 540 600 300'; sleep 1
emu tapt 'Flat'; sleep 2
emu tapt 'Bass'; sleep 3
emu sh 'input swipe 540 1700 540 600 300'; sleep 1
emu ui 2>&1 | grep -iE "Automatic headroom|Preamp" | cut -c1-300 | head -3
emu shot v051b_bass | tail -1
emu sh 'input swipe 540 600 540 1900 300'; sleep 1; emu sh 'input swipe 540 600 540 1900 300'; sleep 1
emu tapt 'Engine'; sleep 3
emu sh 'input swipe 540 1900 540 400 300'; sleep 1; emu sh 'input swipe 540 1900 540 400 300'; sleep 1
emu shot v051b_log | tail -1
emu sh 'dumpsys media.audio_flinger' 2>&1 | grep -E "createEffect|effects for session"
emu crash | head -6
