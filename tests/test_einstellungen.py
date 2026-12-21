"""Einstellungen: Speichern/Laden, Geräteliste, Pegel, Motor-Konfiguration und die Seite selbst (ohne Bildschirm, ohne echte Geräte)."""
import json
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtWidgets import QApplication  # noqa: E402

from vdphone import einstellungen as ein, engine  # noqa: E402
from vdphone.seite_einstellungen import Einstellungen  # noqa: E402

app = QApplication.instance() or QApplication([])

SINKS = [{"name": "alsa_output.usb-Jabra", "description": "Jabra Link 390", "mute": False, "volume": {"fl": {"value_percent": "51%"}, "fr": {"value_percent": "51%"}}},
         {"name": "alsa_output.pci-intern", "description": "Internes Audio", "mute": True, "volume": {"mono": {"value_percent": "40%"}}}]
QUELLEN = [{"name": "alsa_output.usb-Jabra.monitor", "description": "Monitor of Jabra", "monitor_source": "x", "volume": {}},
           {"name": "alsa_input.usb-Jabra", "description": "Jabra Mono", "mute": False, "volume": {"mono": {"value_percent": "80%"}}}]


class Falsch:
    def __init__(self, antworten):
        self.antworten, self.gerufen = antworten, []

    def __call__(self, args, **kw):
        self.gerufen.append(args)
        out = self.antworten.get(args[2] + "/" + args[3] if args[1].startswith("--format") else " ".join(args[1:]), "")
        return type("R", (), {"returncode": 0, "stdout": json.dumps(out) if out != "" else ""})()


class Logik(unittest.TestCase):
    def test_laden_speichern_und_kaputte_werte(self):
        d = Path(tempfile.mkdtemp())
        self.assertEqual(ein.laden(d / "x.json"), ein.STANDARD)
        ein.speichern({"wiedergabe": "a", "mikrofon": "b", "klingelton": "", "klingelton_an": False, "echo": False}, d / "x.json")
        self.assertEqual(ein.laden(d / "x.json")["wiedergabe"], "a")
        self.assertFalse(ein.laden(d / "x.json")["klingelton_an"])
        (d / "y.json").write_text('{"wiedergabe": 5, "echo": "ja"}')
        self.assertEqual(ein.laden(d / "y.json"), ein.STANDARD)   # falsche Typen werden ignoriert
        (d / "z.json").write_text("kein json")
        self.assertEqual(ein.laden(d / "z.json"), ein.STANDARD)

    def test_geraete_ohne_monitore(self):
        run = Falsch({"--format=json/list": None})
        def r(args, **kw):
            art = args[3]
            return type("R", (), {"returncode": 0, "stdout": json.dumps(SINKS if art == "sinks" else QUELLEN)})()
        g = ein.geraete(run=r)
        self.assertEqual([x["name"] for x in g["ausgabe"]], ["alsa_output.usb-Jabra", "alsa_output.pci-intern"])
        self.assertEqual([x["name"] for x in g["eingabe"]], ["alsa_input.usb-Jabra"])
        self.assertEqual(g["ausgabe"][0]["prozent"], 51)
        self.assertTrue(g["ausgabe"][1]["stumm"])

    def test_geraete_ohne_pactl(self):
        def r(*a, **k):
            raise FileNotFoundError
        self.assertEqual(ein.geraete(run=r), {"ausgabe": [], "eingabe": []})

    def test_lautstaerke_befehl(self):
        gerufen = []
        def r(args, **kw):
            gerufen.append(args)
            return type("R", (), {"returncode": 0})()
        ein.lautstaerke_setzen("ausgabe", "", 70, run=r)
        ein.lautstaerke_setzen("eingabe", "mik", 999, run=r)
        self.assertEqual(gerufen[0], ["pactl", "set-sink-volume", "@DEFAULT_SINK@", "70%"])
        self.assertEqual(gerufen[1], ["pactl", "set-source-volume", "mik", "150%"])

    def test_pegel(self):
        self.assertEqual(ein.pegel(b""), 0.0)
        self.assertEqual(ein.pegel(struct.pack("<100h", *[0] * 100)), 0.0)
        leise = ein.pegel(struct.pack("<100h", *[300, -300] * 50))
        laut = ein.pegel(struct.pack("<100h", *[12000, -12000] * 50))
        self.assertTrue(0 < leise < laut <= 1.0)

    def test_testton_ist_eine_wav_datei(self):
        d = Path(tempfile.mkdtemp())
        self.assertTrue(ein.testton(d / "t.wav").read_bytes().startswith(b"RIFF"))


class Konfiguration(unittest.TestCase):
    def modulordner(self, *namen):
        d = Path(tempfile.mkdtemp())
        for n in namen:
            (d / f"{n}.so").write_text("")
        return str(d)

    def test_gewaehlte_geraete_landen_in_der_konfiguration(self):
        o = self.modulordner("pipewire", "webrtc_aec")
        z = engine.audio_zeilen(o, None, {"wiedergabe": "aus1", "mikrofon": "ein1", "klingelton": "", "klingelton_an": True, "echo": True})
        self.assertIn("audio_player pipewire,aus1", z)
        self.assertIn("audio_source pipewire,ein1", z)
        self.assertIn("audio_alert pipewire,aus1", z)      # Klingelton „wie Wiedergabe“
        self.assertIn("module webrtc_aec.so", z)

    def test_eigenes_klingelgeraet_und_echo_aus(self):
        o = self.modulordner("pipewire", "webrtc_aec")
        z = engine.audio_zeilen(o, None, {"wiedergabe": "aus1", "klingelton": "box", "echo": False})
        self.assertIn("audio_alert pipewire,box", z)
        self.assertNotIn("module webrtc_aec.so", z)

    def test_klingelton_aus_laeuft_in_eine_datei(self):
        o = self.modulordner("pipewire")
        z = engine.audio_zeilen(o, None, {"klingelton_an": False}, "/tmp/still.wav")
        self.assertIn("audio_alert aufile,/tmp/still.wav", z)

    def test_ohne_einstellungen_bleibt_alles_wie_vorher(self):
        o = self.modulordner("pipewire")
        self.assertEqual(engine.audio_zeilen(o), ["module pipewire.so", "audio_player pipewire,default", "audio_source pipewire,default",
                                                  "audio_alert pipewire,default", "module webrtc_aec.so"][:4])


def seite(werte=None):
    g = {"ausgabe": [{"name": "a1", "text": "Jabra", "prozent": 51, "stumm": False}, {"name": "a2", "text": "Intern", "prozent": 40, "stumm": False}],
         "eingabe": [{"name": "e1", "text": "Jabra Mono", "prozent": 80, "stumm": False}]}
    gesetzt = []
    s = Einstellungen(werte, geraete=lambda: g, standard=lambda art: "a1" if art == "ausgabe" else "e1",
                      lautstaerke=lambda art, n, p: gesetzt.append((art, n, p)))
    s.gesetzt = gesetzt
    s.show()
    return s


class Seite(unittest.TestCase):
    def test_fuellt_geraete_und_zeigt_lautstaerke(self):
        s = seite()
        self.assertEqual(s.c_aus.count(), 3)                     # Systemstandard + zwei Geräte
        self.assertIn("Jabra", s.c_aus.itemText(0))              # Standard wird beim Namen genannt
        self.assertEqual(s.s_aus.value(), 51)
        self.assertEqual(s.s_ein.value(), 80)
        self.assertFalse(s.b_ok.isEnabled())                     # nichts geändert

    def test_gespeicherte_wahl_wird_wiederhergestellt(self):
        s = seite({"wiedergabe": "a2", "klingelton": "a1", "echo": False})
        self.assertEqual(s.c_aus.currentData(), "a2")
        self.assertEqual(s.s_aus.value(), 40)
        self.assertEqual(s.c_klingel.currentData(), "a1")
        self.assertFalse(s.k_echo.isChecked())

    def test_aenderung_aktiviert_uebernehmen_und_sendet(self):
        s = seite()
        erhalten = []
        s.uebernehmen.connect(erhalten.append)
        s.c_aus.setCurrentIndex(2)
        self.assertTrue(s.b_ok.isEnabled())
        s.b_ok.click()
        self.assertEqual(erhalten[0]["wiedergabe"], "a2")
        self.assertFalse(s.b_ok.isEnabled())

    def test_nicht_waehrend_eines_gespraechs(self):
        s = seite()
        s.k_echo.setChecked(False)
        s.gespraech_laeuft(True)
        self.assertFalse(s.b_ok.isEnabled())
        self.assertIn("Gespräch", s.meldung.text())
        s.gespraech_laeuft(False)
        self.assertTrue(s.b_ok.isEnabled())

    def test_klingelton_aus_sperrt_geraeteauswahl(self):
        s = seite()
        s.k_an.setChecked(False)
        self.assertFalse(s.c_klingel.isEnabled())
        self.assertFalse(s.b_klingel.isEnabled())

    def test_regler_stellt_das_gewaehlte_geraet_ein(self):
        s = seite()
        s.c_aus.setCurrentIndex(2)
        s.s_aus.setValue(70)
        from PySide6.QtTest import QTest
        QTest.qWait(400)
        self.assertEqual(s.gesetzt[-1], ("ausgabe", "a2", 70))
        self.assertEqual(s.p_aus.text(), "70 %")

    def test_leitungen_werden_angezeigt(self):
        s = seite()
        s.leitungen_setzen([("Mobil", "0176 …", True), ("Labor", "101", False)])
        self.assertEqual(s.l_zeilen.count(), 2)
        s.leitungen_setzen([("Mobil", "0176 …", False)])
        self.assertEqual(s.l_zeilen.count(), 1)


if __name__ == "__main__":
    unittest.main()
