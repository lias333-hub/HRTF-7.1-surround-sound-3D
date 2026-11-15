# timeout=300
# timeout=300
cd "$DS_REPO"
echo "--- effects instances on session 0 (audio_flinger)"
emu sh 'dumpsys media.audio_flinger' 2>&1 | grep -iE "Effect|session|bassboost|virtualizer|loudness|equalizer" | head -40
