# timeout=900
# timeout=900
export JAVA_HOME=$JAVA_HOME_17_X64
git fetch -q origin main && git reset -q --hard origin/main
git log --oneline | head -1
bash ci/prepare_android.sh >/dev/null 2>&1; echo "prepare rc=$?"
grep -n "minSdk" android/app/build.gradle
echo "=== analyze"
flutter analyze 2>&1 | tail -40
echo "=== flutter test"
flutter test 2>&1 | tail -60
