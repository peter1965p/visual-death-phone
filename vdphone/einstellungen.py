"""Audio-Einstellungen ohne Oberfläche: Geräteliste (PipeWire/PulseAudio über pactl), Lautstärke, Pegel, Speichern."""
import json
import math
import struct
import subprocess
import wave
from pathlib import Path

CONFIG = Path.home() / ".config" / "visual-death-phone"
PFAD = CONFIG / "einstellungen.json"
STANDARD = {"wiedergabe": "", "mikrofon": "", "klingelton": "", "klingelton_an": True, "echo": True}
KLINGELTON_DATEI = Path("/usr/share/baresip/ring.wav")


def laden(pfad: Path = PFAD) -> dict:
    """Gespeicherte Einstellungen; fehlende oder kaputte Werte fallen auf den Standard zurück. Leerer Gerätename = Systemstandard."""
    erg = dict(STANDARD)
    try:
        d = json.loads(Path(pfad).read_text(encoding="utf-8"))
        for k, v in STANDARD.items():
            if k in d and isinstance(d[k], type(v)):
                erg[k] = d[k]
    except (OSError, ValueError, AttributeError):
        pass
    return erg


def speichern(d: dict, pfad: Path = PFAD) -> None:
    pfad = Path(pfad)
    pfad.parent.mkdir(parents=True, exist_ok=True)
    sauber = {k: d.get(k, v) for k, v in STANDARD.items()}
    pfad.write_text(json.dumps(sauber, ensure_ascii=False, indent=1), encoding="utf-8")


def _pactl(*args, run=subprocess.run) -> list:
    try:
        r = run(["pactl", "--format=json", *args], capture_output=True, text=True, timeout=5)
        return json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else []
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []


def _prozent(eintrag: dict) -> int:
    try:
        return int(round(sum(float(v["value_percent"].rstrip("%")) for v in eintrag["volume"].values()) / max(1, len(eintrag["volume"]))))
    except (KeyError, ValueError, TypeError):
        return 0


def geraete(run=subprocess.run) -> dict:
    """{"ausgabe": [Gerät], "eingabe": [Gerät]} mit Gerät = {name, text, prozent, stumm}; Monitore der Ausgänge zählen nicht als Mikrofon."""
    aus = [{"name": s["name"], "text": s.get("description") or s["name"], "prozent": _prozent(s), "stumm": bool(s.get("mute"))}
           for s in _pactl("list", "sinks", run=run)]
    ein = [{"name": s["name"], "text": s.get("description") or s["name"], "prozent": _prozent(s), "stumm": bool(s.get("mute"))}
           for s in _pactl("list", "sources", run=run) if not s["name"].endswith(".monitor") and not s.get("monitor_source")]
    return {"ausgabe": aus, "eingabe": ein}


def standardgeraet(art: str, run=subprocess.run) -> str:
    try:
        r = run(["pactl", "get-default-sink" if art == "ausgabe" else "get-default-source"], capture_output=True, text=True, timeout=5)
        return r.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def lautstaerke_setzen(art: str, name: str, prozent: int, run=subprocess.run) -> bool:
    """Stellt die Lautstärke des gewählten Geräts ein (Systemlautstärke dieses Geräts); leerer Name = Standardgerät."""
    ziel = name or ("@DEFAULT_SINK@" if art == "ausgabe" else "@DEFAULT_SOURCE@")
    befehl = "set-sink-volume" if art == "ausgabe" else "set-source-volume"
    try:
        return run(["pactl", befehl, ziel, f"{max(0, min(150, int(prozent)))}%"], capture_output=True, timeout=5).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def pegel(roh: bytes) -> float:
    """Aussteuerung 0 … 1 aus 16-Bit-Mono-Rohdaten (Effektivwert, grob in dB skaliert, damit leise Sprache sichtbar bleibt)."""
    n = len(roh) // 2
    if n == 0:
        return 0.0
    werte = struct.unpack(f"<{n}h", roh[:n * 2])
    rms = math.sqrt(sum(w * w for w in werte) / n) / 32768
    if rms <= 0:
        return 0.0
    return max(0.0, min(1.0, (20 * math.log10(rms) + 60) / 60))


def testton(ziel: Path) -> Path:
    """Kurze Tonfolge (vier Töne) zum Prüfen von Lautsprecher oder Headset."""
    rate = 16000
    daten = bytearray()
    for f in (523, 659, 784, 1047):
        for i in range(int(rate * 0.22)):
            huell = min(1.0, i / 400, (int(rate * 0.22) - i) / 400)
            daten += struct.pack("<h", int(9000 * huell * math.sin(2 * math.pi * f * i / rate)))
    with wave.open(str(ziel), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(daten))
    return Path(ziel)
