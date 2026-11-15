# timeout=900
# timeout=900
cd "$DS_REPO"
emu start 34 2>&1 | tail -3
emu install /tmp/da.apk 2>&1 | tail -2
emu launch com.directionalaudio.directional_audio 2>&1 | tail -1
sleep 6
emu logclear >/dev/null 2>&1
echo "--- first screen"
emu ui 2>&1 | grep -E "Enable|equalizer|Automatic|headroom|Equalizer type|BottomNav|Effects|Tools" | head -12
emu shot v051_eq | tail -1
echo "--- crash check"
emu crash | head -5
