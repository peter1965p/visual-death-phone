# Visual Death Phone

Call-Center für Plexora: Telefonanlage (Asterisk), Arbeitsplatz-App für Agenten (Visual Death Phone Agent) und Anbindung an Plexora.

## Oberfläche (Entwurf, Demo-Daten)
![Arbeitsplatz](docs/arbeitsplatz.png)
![Wallboard](docs/wallboard.png)

Start: `python3 -m vdphone` (PySide6). Bilder neu erzeugen: `python3 tools/screenshots.py`.
Die eigenen Leitungen liest die App aus `~/.config/visual-death-phone/leitungen.json` (nie im Repo); ohne Datei zeigt sie Demo-Werte.

## Stand
- `pbx/` – Testlabor-Telefonanlage (Asterisk 20 im Proxmox-Container 109 „pbx“, 192.168.178.220):
  Warteschlange `support` (Nebenstelle 100), Agenten 101–103, An-/Abmelden `*45`/`*46`, Pause `*47`/`*48`.
- Kennwörter der Agenten werden von `installieren.sh` zufällig erzeugt und liegen nur im Container (`/root/zugang.txt`), nie im Repo.

- `pbx/tests/queue-test.sh` – spielt einen Anruf durch (Agent meldet sich an, Anrufer wählt 100, Agent nimmt an). Läuft im Container mit baresip ohne Tonkarte; bestanden am 21.12.2026.
- FritzBox: Die Mobilrufnummer ist in der Box aktiv (FRITZ!OS 8.25), die Anrufliste ist per TR-064 lesbar.

- `vdphone/engine.py` – Telefonmotor (baresip über ctrl_tcp), Kennwörter aus dem Schlüsselbund (`secret-tool`), nur Standardbibliothek. Echter Test gegen die Testanlage: `pbx/tests/motor-test.py` (bestanden).
- Oberfläche verdrahtet: Bereit/Pause/Abmelden (Warteschlange über *45/*46/*47/*48), Wählen (Nummernblock, Enter), Annehmen, Auflegen, Halten, Stumm, Weiterleiten, eingehende Anrufe mit Kontaktsuche.
- Einrichten: Leitungen in `~/.config/visual-death-phone/leitungen.json` (`{"name","nummer","benutzer","server"}`), Kennwort im Schlüsselbund, Kontakte optional in `kontakte.json`. Voraussetzung: `baresip` installiert; ohne läuft die App als Demo.
- Einstellungen: Headset/Lautsprecher, Mikrofon (mit Pegelanzeige), Lautstärke, Klingelton auf eigenem Gerät, Echo-Unterdrückung (WebRTC); gespeichert in `~/.config/visual-death-phone/einstellungen.json`. Geprüft: baresip nutzt Wiedergabe, Mikrofon und Klingelton genau auf den gewählten PipeWire-Geräten.
- Noch offen: Tonwahl (DTMF) im Gespräch, Plexora-Anbindung, Wallboard live, Autoupdate.

## Geplant
1. Agenten-App (Qt/PySide6, Motor baresip)
2. Anbindung an Plexora (Ereignisse, Kundenkarte per Rufnummer, Anrufliste)
3. Anschluss FritzBox-Mobilrufnummer, später SIP-Trunk
