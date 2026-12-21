# Visual Death Phone

Call-Center für Plexora: Telefonanlage (Asterisk), Arbeitsplatz-App für Agenten (Visual Death Phone Agent) und Anbindung an Plexora.

## Stand
- `pbx/` – Testlabor-Telefonanlage (Asterisk 20 im Proxmox-Container 109 „pbx“, 192.168.178.220):
  Warteschlange `support` (Nebenstelle 100), Agenten 101–103, An-/Abmelden `*45`/`*46`, Pause `*47`/`*48`.
- Kennwörter der Agenten werden von `installieren.sh` zufällig erzeugt und liegen nur im Container (`/root/zugang.txt`), nie im Repo.

- `pbx/tests/queue-test.sh` – spielt einen Anruf durch (Agent meldet sich an, Anrufer wählt 100, Agent nimmt an). Läuft im Container mit baresip ohne Tonkarte; bestanden am 21.12.2026.
- FritzBox: Die Mobilrufnummer ist in der Box aktiv (FRITZ!OS 8.25), die Anrufliste ist per TR-064 lesbar.

## Geplant
1. Agenten-App (Qt/PySide6, Motor baresip)
2. Anbindung an Plexora (Ereignisse, Kundenkarte per Rufnummer, Anrufliste)
3. Anschluss FritzBox-Mobilrufnummer, später SIP-Trunk
