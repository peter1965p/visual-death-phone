"""Telefonmotor: steuert baresip über dessen Steuer-Schnittstelle (ctrl_tcp, JSON in Netstrings).

Nur Standardbibliothek, damit der Motor ohne Oberfläche testbar ist (z. B. im Testcontainer). Die Oberfläche bekommt Ereignisse
über einen Rückruf und schickt Befehle über die Methoden. Zugangsdaten stehen nie in der Konfiguration des Programms:
Das Kennwort kommt zur Laufzeit aus dem Schlüsselbund und liegt nur in einer Datei im Laufzeitordner (Modus 600), die beim Beenden verschwindet.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

MODULE_ORTE = ("/usr/lib/baresip/modules", "/usr/lib64/baresip/modules", "/usr/lib/x86_64-linux-gnu/baresip/modules")
SERVICE = "visual-death-phone"
ANSI = re.compile(r"\x1b\[[0-9;]*m")  # Farbcodes in den Textantworten von baresip


@dataclass
class Leitung:
    """Ein Anschluss an einer Telefonanlage (SIP-Konto)."""
    name: str
    benutzer: str
    server: str
    port: int = 5060
    transport: str = "udp"

    @property
    def aor(self) -> str:
        return f"sip:{self.benutzer}@{self.server}"


# ---------- Schlüsselbund ----------
def kennwort_holen(leitung: Leitung, run=subprocess.run) -> str:
    r = run(["secret-tool", "lookup", "service", SERVICE, "konto", leitung.aor], capture_output=True, text=True, timeout=10)
    return r.stdout.strip() if r.returncode == 0 else ""


def kennwort_speichern(leitung: Leitung, kennwort: str, run=subprocess.run) -> bool:
    r = run(["secret-tool", "store", f"--label=Visual Death Phone {leitung.aor}", "service", SERVICE, "konto", leitung.aor],
            input=kennwort, capture_output=True, text=True, timeout=10)
    return r.returncode == 0


# ---------- Netstrings ----------
def netstring(daten: dict) -> bytes:
    roh = json.dumps(daten, ensure_ascii=False).encode()
    return str(len(roh)).encode() + b":" + roh + b","


def netstrings_lesen(puffer: bytearray) -> list[dict]:
    """Zerlegt den Puffer in vollständige Meldungen; ein Rest bleibt im Puffer."""
    erg = []
    while True:
        i = puffer.find(b":")
        if i < 1 or not puffer[:i].isdigit():
            if i > 0:
                puffer.clear()  # kein gültiger Beginn: verwerfen statt hängen bleiben
            break
        n = int(puffer[:i])
        if len(puffer) < i + n + 2:
            break
        roh = bytes(puffer[i + 1:i + 1 + n])
        del puffer[:i + n + 2]
        try:
            erg.append(json.loads(roh))
        except ValueError:
            continue
    return erg


# ---------- Ereignisse ----------
def uri_nummer(uri: str) -> str:
    """„sip:0421555123@host;x=y“ → „0421555123“; Anzeigenamen in Anführungszeichen fallen weg."""
    uri = (uri or "").strip().strip('"')
    if "<" in uri:
        uri = uri[uri.index("<") + 1:uri.rindex(">") if ">" in uri else len(uri)]
    uri = uri.split(";")[0]
    for pre in ("sip:", "sips:", "tel:"):
        if uri.startswith(pre):
            uri = uri[len(pre):]
    return uri.split("@")[0]


def uebersetzen(e: dict) -> dict | None:
    """baresip-Ereignis → Ereignis der Oberfläche; Unwichtiges (RTCP, Mikrofonpegel …) wird zu None."""
    t = e.get("type", "")
    if t == "REGISTER_OK":
        return {"art": "registriert", "konto": e.get("accountaor", "")}
    if t in ("REGISTER_FAIL", "UNREGISTERING"):
        return {"art": "abgemeldet", "konto": e.get("accountaor", ""), "grund": e.get("param", "")}
    if t == "CALL_INCOMING":
        return {"art": "klingelt", "nummer": uri_nummer(e.get("peeruri") or e.get("param", "")), "id": e.get("id", "")}
    if t in ("CALL_RINGING", "CALL_PROGRESS") and e.get("direction") == "outgoing":
        return {"art": "ruft", "nummer": uri_nummer(e.get("peeruri") or e.get("param", "")), "id": e.get("id", "")}
    if t == "CALL_ESTABLISHED":
        return {"art": "verbunden", "nummer": uri_nummer(e.get("peeruri") or e.get("param", "")), "id": e.get("id", ""),
                "richtung": e.get("direction", "")}
    if t == "CALL_CLOSED":
        return {"art": "beendet", "id": e.get("id", ""), "grund": e.get("param", "")}
    if t == "CALL_HOLD":
        return {"art": "gehalten", "id": e.get("id", "")}
    if t == "CALL_RESUME":
        return {"art": "fortgesetzt", "id": e.get("id", "")}
    return None


# ---------- Konfiguration ----------
def modulordner() -> str | None:
    return next((o for o in MODULE_ORTE if os.path.isdir(o)), None)


def audio_zeilen(ordner: str | None, test: str | None = None, audio: dict | None = None, stille: str | None = None) -> list[str]:
    """Tonweg wählen: Test (Datei statt Tonkarte) oder das beste vorhandene Modul (PipeWire/PulseAudio, sonst ALSA).
    `audio` sind die Einstellungen (Geräte, Klingelton, Echo-Unterdrückung); `stille` ist eine Wegwerf-Datei, in die der
    Klingelton läuft, wenn er ausgeschaltet ist."""
    if test:
        return ["module aufile.so", f"audio_player aufile,{test}/aus.wav", f"audio_source aufile,{test}/ton.wav",
                f"audio_alert aufile,{test}/alarm.wav"]
    a = audio or {}
    vorhanden = {p[:-3] for p in os.listdir(ordner)} if ordner and os.path.isdir(ordner) else set()
    for m in ("pipewire", "pulse", "alsa"):
        if m in vorhanden:
            aus, ein, klingel = a.get("wiedergabe") or "default", a.get("mikrofon") or "default", a.get("klingelton") or a.get("wiedergabe") or "default"
            z = [f"module {m}.so", f"audio_player {m},{aus}", f"audio_source {m},{ein}", f"audio_alert {m},{klingel}"]
            if a.get("klingelton_an", True) is False and stille:
                z = [f"module {m}.so", "module aufile.so", f"audio_player {m},{aus}", f"audio_source {m},{ein}", f"audio_alert aufile,{stille}"]
            if a.get("echo", True) and "webrtc_aec" in vorhanden:
                z.append("module webrtc_aec.so")
            return z
    return []


def konfiguration(ordner: str | None, port: int, test: str | None = None, audio: dict | None = None, stille: str | None = None) -> str:
    zeilen = [f"module_path {ordner}" if ordner else "", "module stdio.so", "module g711.so", "module g722.so", "module account.so",
              "module menu.so", "module ctrl_tcp.so", "module contact.so", "module uuid.so",
              f"ctrl_tcp_listen 127.0.0.1:{port}", "call_max_calls 4", "sip_listen 0.0.0.0:0", "audio_buffer 20-160",
              *audio_zeilen(ordner, test, audio, stille)]
    return "\n".join(z for z in zeilen if z) + "\n"


def kontozeile(leitung: Leitung, kennwort: str, automatisch_annehmen: bool = False) -> str:
    teile = [f"<{leitung.aor};transport={leitung.transport}>", f"auth_pass={kennwort}", "regint=120",
             f"answermode={'auto' if automatisch_annehmen else 'manual'}", "audio_codecs=PCMA,PCMU,G722/16000/1"]
    return ";".join(teile)


class Motor:
    """Startet baresip, hört auf dessen Ereignisse und schickt Befehle."""

    def __init__(self, leitungen: list[Leitung], bei_ereignis, kennwort=kennwort_holen, test: str | None = None,
                 automatisch_annehmen: bool = False, programm: str | None = None, audio: dict | None = None):
        self.audio = audio
        self.leitungen, self.bei_ereignis, self.kennwort, self.test = leitungen, bei_ereignis, kennwort, test
        self.automatisch_annehmen = automatisch_annehmen
        self.programm = programm or shutil.which("baresip") or "baresip"
        self.prozess: subprocess.Popen | None = None
        self.sock: socket.socket | None = None
        self.ordner: Path | None = None
        self.antworten: dict[str, dict] = {}
        self._token = 0
        self._lauf = False
        self._sperre = threading.Lock()

    # --- Lebenslauf ---
    def start(self) -> None:
        laufzeit = os.environ.get("XDG_RUNTIME_DIR")
        self.ordner = Path(tempfile.mkdtemp(prefix="vdphone-", dir=laufzeit if laufzeit and os.path.isdir(laufzeit) else None))
        os.chmod(self.ordner, 0o700)
        port = _freier_port()
        (self.ordner / "config").write_text(konfiguration(modulordner(), port, self.test, self.audio, str(self.ordner / "still.wav")), encoding="utf-8")
        konten = [kontozeile(l, self.kennwort(l), self.automatisch_annehmen) for l in self.leitungen]
        k = self.ordner / "accounts"
        k.touch(mode=0o600)
        k.write_text("\n".join(konten) + "\n", encoding="utf-8")
        (self.ordner / "contacts").write_text("", encoding="utf-8")
        log = open(os.environ["VDP_LOG"], "ab") if os.environ.get("VDP_LOG") else subprocess.DEVNULL  # nur zur Fehlersuche
        self.prozess = subprocess.Popen([self.programm, "-f", str(self.ordner)], stdin=subprocess.PIPE, stdout=log, stderr=log)
        self._lauf = True
        for _ in range(60):  # bis zu 6 s auf die Steuer-Schnittstelle warten
            try:
                self.sock = socket.create_connection(("127.0.0.1", port), timeout=1)
                break
            except OSError:
                if self.prozess.poll() is not None:
                    raise RuntimeError("baresip ist beim Start beendet worden")
                time.sleep(0.1)
        else:
            raise RuntimeError("baresip antwortet nicht")
        self.sock.settimeout(None)
        threading.Thread(target=self._hoeren, daemon=True).start()
        threading.Thread(target=self._anmeldestand_melden, daemon=True).start()

    def _anmeldestand_melden(self) -> None:
        """Die Anmeldung geschieht oft schon, bevor wir mit der Steuer-Schnittstelle verbunden sind (Ereignis verpasst): nachfragen."""
        for _ in range(20):
            if not self._lauf:
                return
            antwort = self.befehl("reginfo", warten=1.5)
            for l in self.leitungen:
                text = ANSI.sub("", (antwort or {}).get("data") or "")
                zeile = next((z for z in text.splitlines() if l.aor in z), "")
                if re.search(r"\bOK\b", zeile):
                    self.bei_ereignis({"art": "registriert", "konto": l.aor})
                    return
            time.sleep(0.5)

    def stop(self) -> None:
        self._lauf = False
        try:
            if self.sock:
                self.sock.close()
        except OSError:
            pass
        if self.prozess and self.prozess.poll() is None:
            self.prozess.terminate()
            try:
                self.prozess.wait(3)
            except subprocess.TimeoutExpired:
                self.prozess.kill()
        if self.ordner:
            shutil.rmtree(self.ordner, ignore_errors=True)  # nimmt auch die Datei mit dem Kennwort mit

    # --- Befehle ---
    def befehl(self, name: str, parameter: str = "", warten: float = 0.0) -> dict | None:
        with self._sperre:
            self._token += 1
            token = str(self._token)
        if not self.sock:
            return None
        self.sock.sendall(netstring({"command": name, "params": parameter, "token": token}))
        if warten:
            ende = time.time() + warten
            while time.time() < ende:
                if token in self.antworten:
                    return self.antworten.pop(token)
                time.sleep(0.02)
        return None

    def waehlen(self, nummer: str, leitung: Leitung | None = None) -> None:
        l = leitung or (self.leitungen[0] if self.leitungen else None)
        ziel = nummer if nummer.startswith("sip:") else f"sip:{_bereinigen(nummer)}@{l.server if l else ''}"
        self.befehl("dial", ziel)

    def annehmen(self): self.befehl("accept")
    def auflegen(self): self.befehl("hangup")
    def halten(self): self.befehl("hold")
    def fortsetzen(self): self.befehl("resume")
    def stumm(self): self.befehl("mute")
    def weiterleiten(self, nummer: str):
        l = self.leitungen[0] if self.leitungen else None
        self.befehl("transfer", f"sip:{_bereinigen(nummer)}@{l.server if l else ''}")
    def tonwahl(self, zeichen: str): self.befehl("sndcode", zeichen)

    # --- Ereignisse ---
    def _hoeren(self) -> None:
        puffer = bytearray()
        while self._lauf:
            try:
                daten = self.sock.recv(4096)
            except OSError:
                break
            if not daten:
                break
            puffer += daten
            for m in netstrings_lesen(puffer):
                if m.get("response"):
                    self.antworten[str(m.get("token"))] = m
                elif m.get("event"):
                    e = uebersetzen(m)
                    if e:
                        try:
                            self.bei_ereignis(e)
                        except Exception:  # noqa: BLE001 – ein Fehler in der Oberfläche darf den Motor nicht stoppen
                            pass


def _bereinigen(nummer: str) -> str:
    """Wählbare Zeichen: Ziffern, *, #, +; Leerzeichen, Klammern und Striche fallen weg.
    Die „(0)“ hinter der Landesvorwahl („+49 (0) 651 …“) ist nur Schreibweise und wird nicht mitgewählt."""
    nummer = re.sub(r"\(\s*0\s*\)", "", nummer)
    return "".join(c for c in nummer if c.isdigit() or c in "*#+")


def _freier_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]
