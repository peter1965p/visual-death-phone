"""Anrufliste: Speicher und die Einträge, die die Oberfläche bei Gesprächen schreibt."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtWidgets import QApplication  # noqa: E402

from tests.test_fenster import FalschesTelefon  # noqa: E402
from vdphone import fenster  # noqa: E402
from vdphone.verlauf import Verlauf, dauer_text  # noqa: E402

app = QApplication.instance() or QApplication([])


def neu(kontakte=None):
    v = Verlauf(Path(tempfile.mkdtemp()) / "a.db")
    t = FalschesTelefon()
    f = fenster.Fenster(t, [("Mobil", "0176", True)], kontakte or {}, v)
    f.show()
    return f, t, v


def senden(f, t, **e):
    t.ereignis.emit(e)
    app.processEvents()


class Speicher(unittest.TestCase):
    def test_neueste_zuerst_und_dauer(self):
        v = Verlauf(Path(tempfile.mkdtemp()) / "a.db")
        v.eintragen(1000, "eingehend", "123", "Anna", "Mobil", 75, "Peter")
        v.eintragen(2000, "verpasst", "456")
        z = v.letzte()
        self.assertEqual([x[3] for x in z], ["456", "123"])
        self.assertEqual(z[0][2], "unbekannt")
        self.assertEqual(z[1][5], "01:15")
        self.assertEqual(z[0][5], "–")
        self.assertEqual(dauer_text(0), "–")

    def test_datei_ist_nur_fuer_den_benutzer(self):
        p = Path(tempfile.mkdtemp()) / "a.db"
        Verlauf(p)
        self.assertEqual(p.stat().st_mode & 0o777, 0o600)


class Eintraege(unittest.TestCase):
    def test_ausgehendes_gespraech_erscheint_in_der_liste(self):
        f, t, v = neu({"+4965199469050": {"name": "Trier Test"}})
        f.nummer.setText("+49 (0) 651 99469050")
        f.b_waehlen.click()
        self.assertEqual(t.befehle[-1][1], "+4965199469050")   # ohne die „(0)“
        self.assertEqual(f.zustand, "ruft")                    # sofortige Rückmeldung
        senden(f, t, art="verbunden", nummer="+4965199469050", id="a")
        f.akt["verbunden"] -= 65
        senden(f, t, art="beendet", id="a")
        z = v.letzte()
        self.assertEqual((z[0][1], z[0][2], z[0][3]), ("ausgehend", "Trier Test", "+49 (0) 651 99469050".replace(" (0)", "").replace(" ", "")))
        self.assertEqual(z[0][5], "01:05")
        self.assertEqual(f.liste.rowCount(), 1)
        self.assertEqual(f.liste.item(0, 1).text(), "ausgehend")

    def test_nicht_zustande_gekommener_anruf_steht_mit_grund_in_der_liste(self):
        f, t, v = neu()
        f.nummer.setText("0651 1")
        f.b_waehlen.click()
        senden(f, t, art="beendet", id="a", grund="404 Not Found")
        z = v.letzte()
        self.assertEqual((z[0][1], z[0][5], z[0][7]), ("ausgehend", "–", "404 Not Found"))
        self.assertEqual(f.zustand, "bereit")
        self.assertIn("404 Not Found", f.a_info.text())

    def test_verpasster_und_angenommener_anruf(self):
        f, t, v = neu()
        senden(f, t, art="klingelt", nummer="111", id="1")
        senden(f, t, art="beendet", id="1")
        senden(f, t, art="klingelt", nummer="222", id="2")
        senden(f, t, art="verbunden", nummer="222", id="2")
        senden(f, t, art="beendet", id="2")
        arten = {x[3]: x[1] for x in v.letzte()}
        self.assertEqual(arten, {"111": "verpasst", "222": "eingehend"})

    def test_kurzanrufe_an_die_anlage_kommen_nicht_in_die_liste(self):
        f, t, v = neu()
        f.b_bereit.click()
        senden(f, t, art="ruft", nummer="*45", id="d")
        senden(f, t, art="verbunden", nummer="*45", id="d")
        senden(f, t, art="beendet", id="d")
        self.assertEqual(v.letzte(), [])

    def test_klick_auf_eine_zeile_traegt_die_nummer_ein(self):
        f, t, v = neu()
        v.eintragen(time.time(), "eingehend", "0651 5", "", "", 5)
        f._liste_fuellen()
        f.nummer.setText("")
        f._zeile_gewaehlt(0, 0)
        self.assertEqual(f.nummer.text(), "0651 5")
        self.assertEqual(f.seiten.currentIndex(), 0)

    def test_ohne_telefon_bleibt_die_demoliste(self):
        f = fenster.Fenster()
        self.assertGreater(f.liste.rowCount(), 0)


if __name__ == "__main__":
    unittest.main()
