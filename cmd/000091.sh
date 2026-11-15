# timeout=600
# timeout=600
cd "$DS_REPO"
emu logclear >/dev/null 2>&1
echo "--- EQ: switch on"
emu tapt 'Enable equalizer'; sleep 4
emu ui 2>&1 | grep -iE "equalizer is|bands|did not turn|not being processed|Retry|Automatic headroom|Total boost|Off:" | cut -c1-260 | head -8
emu shot v051_eq_on | tail -1
echo "--- Effects tab (nothing should be created yet)"
emu tapt 'Effects'; sleep 3
emu ui 2>&1 | grep -iE "Switch|Bass|Virtual|Loud|Not available" | cut -c1-200 | head -8
emu shot v051_fx | tail -1
echo "--- Engine screen log"
emu tapt 'Equalizer'; sleep 2
emu sh 'input swipe 540 1900 540 400 300'; sleep 1; emu sh 'input swipe 540 1900 540 400 300'; sleep 1
emu tapt 'Engine'; sleep 3
emu ui 2>&1 | grep -E "fx|svc|rebuild|\[eq\]|\[fx\]|health|probe|bypass" | cut -c1-240 | head -15
emu shot v051_engine | tail -1
echo "--- crash check"
emu crash | head -8
