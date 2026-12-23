"""Oberfläche im Live-Betrieb mit einem falschen Telefon (kein baresip nötig). Läuft ohne Bildschirm."""
import os
import sys
import time
import unittest
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtCore import QObject, Qt, Signal  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from vdphone import fenster  # noqa: E402

app = QApplication.instance() or QApplication([])


class FalschesTelefon(QObject):
    ereignis = Signal(dict)

    def __init__(self):
        super().__init__()
        self.befehle = []

    def waehlen(self, nr, idx=0): self.befehle.append(("waehlen", nr, idx))
    def annehmen(self): self.befehle.append(("annehmen",))
    def auflegen(self): self.befehle.append(("auflegen",))
    def halten(self): self.befehle.append(("halten",))
    def fortsetzen(self): self.befehle.append(("fortsetzen",))
    def stumm(self): self.befehle.append(("stumm",))
    def weiterleiten(self, nr): self.befehle.append(("weiterleiten", nr))
    def stop(self): self.befehle.append(("stop",))


def neu(kontakte=None):
    t = FalschesTelefon()
    f = fenster.Fenster(t, [("Test", "101", False)], kontakte or {})
    f.show()
    return f, t


def senden(f, t, **e):
    t.ereignis.emit(e)
    app.processEvents()


class LiveBetrieb(unittest.TestCase):
    def test_start_abgemeldet_und_anmeldung_wird_angezeigt(self):
        f, t = neu()
        self.assertEqual(f.zustand, "abgemeldet")
        senden(f, t, art="registriert", konto="sip:101@x")
        self.assertIn("angemeldet", f.s_telefon.text())
        self.assertTrue(f.leitung.currentData())
        senden(f, t, art="abgemeldet", konto="sip:101@x")
        self.assertFalse(f.leitung.currentData())

    def test_bereit_meldet_an_der_warteschlange_an(self):
        f, t = neu()
        f.b_bereit.click()
        self.assertEqual(f.zustand, "bereit")
        self.assertEqual(t.befehle[0], ("waehlen", "*45", 0))
        QTest.qWait(2700)
        self.assertIn(("waehlen", "*48", 0), t.befehle)
        f.b_pause.click()
        self.assertEqual(f.zustand, "pause")
        self.assertIn(("waehlen", "*47", 0), t.befehle)
        f.b_abmelden.click()
        self.assertEqual(f.zustand, "abgemeldet")
        self.assertIn(("waehlen", "*46", 0), t.befehle)

    def test_kurzanrufe_an_die_anlage_stoeren_die_anzeige_nicht(self):
        f, t = neu()
        f.b_bereit.click()
        senden(f, t, art="ruft", nummer="*45", id="d1")
        senden(f, t, art="verbunden", nummer="*45", id="d1")
        self.assertEqual(f.zustand, "bereit")
        senden(f, t, art="beendet", id="d1")
        self.assertEqual(f.zustand, "bereit")

    def test_eingehender_anruf_unbekannt_annehmen_auflegen(self):
        f, t = neu()
        f.b_bereit.click()
        QTest.qWait(2700)
        senden(f, t, art="beendet", id="x")  # Rest der Kurzanrufe
        f.dienst_bis = 0
        senden(f, t, art="klingelt", nummer="0421555123", id="c1")
        self.assertEqual(f.zustand, "klingelt")
        self.assertEqual(f.a_name.text(), "0421555123")
        self.assertIn("Nicht in den Kontakten", f.a_firma.text())
        self.assertTrue(f.b_annehmen.isEnabled() and f.b_auflegen.isEnabled())
        f.b_annehmen.click()
        self.assertIn(("annehmen",), t.befehle)
        senden(f, t, art="verbunden", nummer="0421555123", id="c1")
        self.assertEqual(f.zustand, "gespraech")
        self.assertTrue(f.b_halten.isEnabled() and not f.b_annehmen.isEnabled())
        f.b_halten.click()
        self.assertEqual(t.befehle[-1], ("halten",))
        self.assertEqual(f.b_halten.text(), "Fortsetzen")
        f.b_halten.click()
        self.assertEqual(t.befehle[-1], ("fortsetzen",))
        f.b_stumm.click()
        self.assertEqual(t.befehle[-1], ("stumm",))
        f.b_auflegen.click()
        self.assertEqual(t.befehle[-1], ("auflegen",))
        senden(f, t, art="beendet", id="c1")
        self.assertEqual(f.zustand, "nachbearbeitung")

    def test_bekannter_kunde_zeigt_kundenkarte(self):
        f, t = neu({"0421 555 0123": {"name": "Anna Beispiel", "firma": "Beispiel GmbH", "kundennr": "K-1"}})
        senden(f, t, art="klingelt", nummer="04215550123", id="c2")
        self.assertEqual(f.a_name.text(), "Anna Beispiel")
        self.assertEqual(f.k_firma.text(), "Beispiel GmbH")

    def test_verpasster_anruf_geht_zurueck_auf_bereit(self):
        f, t = neu()
        senden(f, t, art="klingelt", nummer="123", id="c3")
        senden(f, t, art="beendet", id="c3")
        self.assertEqual(f.zustand, "bereit")

    def test_waehlen_ueber_nummernblock_und_enter(self):
        f, t = neu()
        f.nummer.setText("0421 555-01")
        f.b_waehlen.click()
        self.assertEqual(t.befehle[-1], ("waehlen", "042155501", 0))
        senden(f, t, art="ruft", nummer="042155501", id="a1")
        self.assertEqual(f.zustand, "ruft")
        self.assertEqual(f.a_marke.text(), "Ausgehender Anruf")
        self.assertTrue(f.b_auflegen.isEnabled())
        senden(f, t, art="verbunden", nummer="042155501", id="a1")
        senden(f, t, art="beendet", id="a1")
        self.assertEqual(f.zustand, "nachbearbeitung")
        n = len(t.befehle)
        f.nummer.setText("")
        f.nummer.returnPressed.emit()
        self.assertEqual(len(t.befehle), n)  # leere Nummer wird nicht gewählt

    def test_fenster_schliessen_stoppt_das_telefon(self):
        f, t = neu()
        f.close()
        self.assertIn(("stop",), t.befehle)

    def test_demo_ohne_telefon_waehlt_nicht(self):
        f = fenster.Fenster()
        f.show()
        f.nummer.setText("123")
        f.b_waehlen.click()
        self.assertIn("Demo", f.a_info.text())


if __name__ == "__main__":
    unittest.main()


class VersionTest(unittest.TestCase):
    def test_seitenleiste_zeigt_die_echte_version_ohne_entwurf(self):
        from vdphone import __version__
        from vdphone.fenster import __version__ as angezeigt
        self.assertEqual(angezeigt, __version__)
        self.assertNotIn("Entwurf", (Path(__file__).parent.parent / "vdphone" / "fenster.py").read_text())

    def test_startmenue_gruppe_ist_buero(self):
        self.assertIn("Categories=Office;", (Path(__file__).parent.parent / "scripts" / "installieren.sh").read_text())
