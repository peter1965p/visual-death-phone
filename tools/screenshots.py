"""Erzeugt die Bilder für die README (docs/*.png) – mit maskierter Nummer, ohne echte Daten. Aufruf: python3 tools/screenshots.py"""
import os
import sys
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL))
from PySide6.QtWidgets import QApplication  # noqa: E402

from vdphone import fenster  # noqa: E402

LEITUNGEN = [("Mobil · FritzBox", "0176 ••• ••••", True), ("Support · SIP-Trunk", "0421 555 0100", False)]
app = QApplication([])
f = fenster.Fenster(leitungsliste=LEITUNGEN)
f.show()
ziel = WURZEL / "docs"
ziel.mkdir(exist_ok=True)


def bild(name):
    app.processEvents()
    f.grab().save(str(ziel / f"{name}.png"))


f._zustand_setzen("gespraech")
f.gespraech_start -= 187
f._tick()
f.nummer.setText("0421 555 0123")
bild("arbeitsplatz")
f.nav.button(2).setChecked(True)
f.seiten_wechseln(2)
bild("wallboard")
f.nav.button(1).setChecked(True)
f.seiten_wechseln(1)
bild("anrufliste")

# Einstellungen mit erfundenen Geräten (keine echte Hardware im Repo)
from vdphone.seite_einstellungen import Einstellungen  # noqa: E402
_g = {"ausgabe": [{"name": "headset", "text": "USB-Headset Stereo", "prozent": 65, "stumm": False},
                  {"name": "lautsprecher", "text": "Interne Lautsprecher", "prozent": 40, "stumm": False}],
      "eingabe": [{"name": "headset-mik", "text": "USB-Headset Mono", "prozent": 80, "stumm": False}]}
e = Einstellungen({"wiedergabe": "headset", "mikrofon": "headset-mik", "klingelton": "lautsprecher", "echo": False},
                  geraete=lambda: _g, standard=lambda art: "headset" if art == "ausgabe" else "headset-mik", lautstaerke=lambda *a: True)
e.setStyleSheet(f.styleSheet())
e.resize(1090, 820)
e.leitungen_setzen(LEITUNGEN)
e.show()
app.processEvents()
e.pegel.setValue(55)
e.grab().save(str(ziel / "einstellungen.png"))
