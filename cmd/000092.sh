# timeout=600
# timeout=600
cd "$DS_REPO"
emu logclear >/dev/null 2>&1
echo "--- Effects: switch bass boost on"
emu key BACK; sleep 2
emu tapt 'Effects'; sleep 2
emu tapt 'Bass boost'; sleep 3
emu shot v051_fx_bass | tail -1
echo "--- EQ tab: scroll to the preamp + automatic headroom"
emu tapt 'Equalizer'; sleep 2
emu sh 'input swipe 540 1700 540 500 300'; sleep 1
emu sh 'input swipe 540 1700 540 500 300'; sleep 1
emu ui 2>&1 | grep -iE "Automatic headroom|Total boost|Preamp" | cut -c1-300 | head -4
emu shot v051_eq_scroll | tail -1
echo "--- Engine log"
emu sh 'input swipe 540 1900 540 400 300'; sleep 1; emu sh 'input swipe 540 1900 540 400 300'; sleep 1
emu tapt 'Engine'; sleep 3
emu sh 'input swipe 540 1900 540 400 300'; sleep 1; emu sh 'input swipe 540 1900 540 400 300'; sleep 1
emu shot v051_log | tail -1
emu ui 2>&1 | grep -E "Effects tab|\[fx\]|\[eq\]" | cut -c1-260 | head -10
echo "--- crash check"
emu crash | head -8
