"""Echter Test des Telefonmotors gegen die Testanlage (läuft im Container, baresip ohne Tonkarte).
Ablauf: Agent 101 und Anrufer 102 melden sich an; 101 tritt der Warteschlange bei (*45); 102 wählt 100; 101 nimmt an;
halten, fortsetzen, auflegen. Aufruf: python3 motor-test.py (engine.py liegt daneben). Gibt keine Kennwörter aus."""
import math
import queue
import struct
import sys
import tempfile
import time
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import engine  # noqa: E402

ANLAGE = "127.0.0.1"
zugang = dict(z.split() for z in Path("/root/zugang.txt").read_text().splitlines() if z.strip())
t = Path(tempfile.mkdtemp(prefix="vdp-audio-"))
w = wave.open(str(t / "ton.wav"), "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000)
w.writeframes(b"".join(struct.pack("<h", int(6000 * math.sin(2 * math.pi * 440 * i / 8000))) for i in range(8000 * 40))); w.close()


def motor(nr, q, auto=False):
    l = engine.Leitung(f"Agent {nr}", nr, ANLAGE)
    return engine.Motor([l], q.put, kennwort=lambda _l: zugang[nr], test=str(t), automatisch_annehmen=auto), l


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


qa, qb = queue.Queue(), queue.Queue()
a, la = motor("101", qa)
b, lb = motor("102", qb)
a.start(); b.start()
try:
    warte(qa, "registriert"); warte(qb, "registriert")
    print("1 Anmeldung beider Agenten: ok")
    a.waehlen("*45")  # Warteschlange beitreten
    time.sleep(3)
    for q in (qa,):
        while not q.empty():
            q.get()
    b.waehlen("100")
    e = warte(qa, "klingelt")
    print("2 Anruf kommt bei 101 an, Anrufer:", e["nummer"])
    assert e["nummer"] == "102", e
    a.annehmen()
    warte(qa, "verbunden"); warte(qb, "verbunden")
    print("3 Gespräch steht (beide Seiten verbunden)")
    time.sleep(2)
    a.halten(); time.sleep(1); a.fortsetzen(); time.sleep(1); a.stumm(); time.sleep(0.5); a.stumm()
    print("4 Halten, Fortsetzen, Stumm: ohne Fehler")
    a.auflegen()
    warte(qa, "beendet"); warte(qb, "beendet")
    print("5 Auflegen: beide Seiten beendet")
    print("ALLES OK")
finally:
    a.stop(); b.stop()
