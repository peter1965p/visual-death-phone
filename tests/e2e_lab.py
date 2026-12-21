"""Ende-zu-Ende gegen die Testanlage vom eigenen Rechner aus (echtes baresip, Tonquelle/-senke als Dateien, kein Lärm).
Agent 101: Kennwort aus dem Schlüsselbund; Anrufer 102: Kennwort wird per SSH aus dem Testcontainer geholt (nie ausgegeben)."""
import math
import os
import queue
import struct
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vdphone import engine  # noqa: E402

ANLAGE = "192.168.178.220"
t = Path(tempfile.mkdtemp(prefix="vdp-e2e-"))
w = wave.open(str(t / "ton.wav"), "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000)
w.writeframes(b"".join(struct.pack("<h", int(6000 * math.sin(2 * math.pi * 440 * i / 8000))) for i in range(8000 * 40))); w.close()
pw102 = subprocess.run(["ssh", "-i", os.path.expanduser("~/.ssh/pve_ed25519"), "-o", "BatchMode=yes", "root@192.168.178.210",
                        "pct exec 109 -- awk '$1==102{print $2}' /root/zugang.txt"], capture_output=True, text=True, timeout=30).stdout.strip()
l101, l102 = engine.Leitung("Agent 101", "101", ANLAGE), engine.Leitung("Anrufer 102", "102", ANLAGE)
qa, qb = queue.Queue(), queue.Queue()
echt = "--echtton" in sys.argv  # Agent 101 nutzt Mikrofon und Lautsprecher/Headset (kurzer Ton, ca. 3 s)
a = engine.Motor([l101], qa.put, test=None if echt else str(t))
b = engine.Motor([l102], qb.put, kennwort=lambda _l: pw102, test=str(t))


def warte(q, art, sek=10):
    ende = time.time() + sek
    while time.time() < ende:
        try:
            e = q.get(timeout=0.3)
        except queue.Empty:
            continue
        if e["art"] == art:
            return e
    raise SystemExit(f"FEHLER: Ereignis „{art}“ kam nicht")


a.start(); b.start()
try:
    warte(qa, "registriert"); warte(qb, "registriert")
    print("1 Anmeldung (101 mit Schlüsselbund-Kennwort, 102): ok")
    a.waehlen("*45"); time.sleep(3)
    while not qa.empty():
        qa.get()
    b.waehlen("100")
    e = warte(qa, "klingelt")
    assert e["nummer"] == "102", e
    print("2 Anruf in die Warteschlange kommt bei 101 an, Anrufer:", e["nummer"])
    a.annehmen(); warte(qa, "verbunden"); warte(qb, "verbunden")
    print("3 Gespräch steht")
    time.sleep(3 if echt else 2); a.halten(); time.sleep(1); a.fortsetzen(); time.sleep(1); a.stumm(); time.sleep(0.5); a.stumm()
    print("4 Halten/Fortsetzen/Stumm ohne Fehler")
    a.auflegen(); warte(qa, "beendet"); warte(qb, "beendet")
    print("5 Auflegen: beide beendet")
    a.waehlen("*46"); time.sleep(2)
    print("ALLES OK")
finally:
    a.stop(); b.stop()
