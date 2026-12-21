#!/bin/sh
# Spielt einen Anruf durch die Warteschlange: Agent 101 meldet sich an (*45), Anrufer 102 wählt 100, Agent nimmt automatisch an.
# Läuft im Container (baresip ohne Tonkarte: Sinuston-Datei als Quelle, Datei als Senke). Gibt keine Kennwörter aus.
set -eu
T=/tmp/vdp-test; rm -rf "$T"; mkdir -p "$T/a" "$T/b"
python3 - "$T/ton.wav" <<'EOP'
import math, struct, sys, wave
w = wave.open(sys.argv[1], "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000)
w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / 8000))) for i in range(8000 * 30)))
w.close()
EOP
pw() { awk -v n="$1" '$1==n {print $2}' /root/zugang.txt; }
for d in a b; do
  cat > "$T/$d/config" <<EOC
module_path /usr/lib/baresip/modules
module stdio.so
module g711.so
module account.so
module menu.so
module aufile.so
audio_player aufile,$T/$d/aus.wav
audio_source aufile,$T/ton.wav
audio_alert aufile,$T/$d/alarm.wav
EOC
done
echo "<sip:101@127.0.0.1>;auth_pass=$(pw 101);answermode=auto;regint=60" > "$T/a/accounts"
echo "<sip:102@127.0.0.1>;auth_pass=$(pw 102);regint=60" > "$T/b/accounts"
( sleep 4; echo "/dial sip:*45@127.0.0.1"; sleep 25 ) | baresip -f "$T/a" > "$T/a.log" 2>&1 &
sleep 8
echo "--- Warteschlange nach Anmeldung des Agenten:"; asterisk -rx "queue show support" | sed -n 2,4p
( sleep 4; echo "/dial sip:100@127.0.0.1"; sleep 9; echo "/hangup"; sleep 2 ) | baresip -f "$T/b" > "$T/b.log" 2>&1 &
sleep 11
echo "--- Kanäle während des Gesprächs:"; asterisk -rx "core show channels concise" | cut -d'!' -f1,5,6 | head -6
echo "--- Warteschlange im Gespräch:"; asterisk -rx "queue show support" | sed -n 2,5p
sleep 12
echo "--- danach:"; asterisk -rx "core show channels count" | tail -2
grep -ci "established" "$T/a.log" "$T/b.log" | sed 's/^/Verbindung aufgebaut (Treffer): /'
pkill baresip || true
