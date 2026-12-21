"""Plexora-Anbindung: Adresse, Token im Schlüsselbund (ohne Preisgabe), Ereignisse, Kundenkarte beim Klingeln, Nachsenden."""
import io
import json
import os
import sys
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from types import SimpleNamespace

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtWidgets import QApplication  # noqa: E402

from tests.test_fenster import FalschesTelefon  # noqa: E402
from vdphone import fenster, plexora  # noqa: E402
from vdphone.verlauf import Verlauf  # noqa: E402

app = QApplication.instance() or QApplication([])
TOKEN = "vdp_" + "a1b2c3d4e5f60718" + "." + "A" * 43


class Antwort(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


def server(antworten, pause=0.0):
    """Falsches urlopen: gibt der Reihe nach Antworten (dict) oder Fehlercodes (int) zurück und merkt sich die Anfragen."""
    erlebt = []

    def offnen(req, timeout=0):
        erlebt.append({"url": req.full_url, "methode": req.get_method(), "kopf": dict(req.header_items()), "daten": json.loads(req.data) if req.data else None})
        time.sleep(pause)
        a = antworten.pop(0) if antworten else {}
        if isinstance(a, int):
            raise urllib.error.HTTPError(req.full_url, a, "x", {}, io.BytesIO(b"{}"))
        if isinstance(a, Exception):
            raise a
        return Antwort(json.dumps(a).encode())
    offnen.erlebt = erlebt
    return offnen


class Adresse(unittest.TestCase):
    def test_nur_https_und_nur_die_adresse(self):
        self.assertEqual(plexora.adresse_pruefen("app.plexora.eu"), "https://app.plexora.eu")
        self.assertEqual(plexora.adresse_pruefen("https://app.plexora.eu/"), "https://app.plexora.eu")
        self.assertEqual(plexora.adresse_pruefen("http://localhost:3000"), "http://localhost:3000")
        self.assertEqual(plexora.adresse_pruefen(""), "")
        for schlecht in ("http://app.plexora.eu", "ftp://x.de", "https://u:p@x.de", "https://x.de/api?x=1", "https://x.de/pfad", "http://127.0.0.1.evil.de"):
            with self.assertRaises(plexora.PlexoraFehler, msg=schlecht):
                plexora.adresse_pruefen(schlecht)

    def test_speichern_und_laden(self):
        d = Path(tempfile.mkdtemp()) / "p.json"
        plexora.adresse_speichern("app.plexora.eu", d)
        self.assertEqual(plexora.adresse_laden(d), "https://app.plexora.eu")
        d.write_text("kaputt")
        self.assertEqual(plexora.adresse_laden(d), "")


class Schluesselbund(unittest.TestCase):
    def test_token_geht_nur_ueber_stdin_und_nie_als_argument(self):
        aufrufe = []
        plexora.token_speichern(TOKEN, run=lambda cmd, **kw: aufrufe.append((cmd, kw)) or SimpleNamespace(returncode=0))
        cmd, kw = aufrufe[0]
        self.assertNotIn(TOKEN, " ".join(cmd))
        self.assertEqual(kw["input"], TOKEN)

    def test_ungueltiges_token_wird_abgelehnt_ohne_es_zu_nennen(self):
        for schlecht in ("", "abc", "vdp_zu_kurz", TOKEN + "x"):
            with self.assertRaises(plexora.PlexoraFehler) as c:
                plexora.token_speichern(schlecht, run=lambda *a, **k: self.fail("darf nicht gespeichert werden"))
            self.assertNotIn(schlecht or "§", str(c.exception).replace("vdp_“", ""))

    def test_lesen(self):
        self.assertEqual(plexora.token_lesen(run=lambda *a, **k: SimpleNamespace(returncode=0, stdout=TOKEN + "\n")), TOKEN)
        self.assertEqual(plexora.token_lesen(run=lambda *a, **k: SimpleNamespace(returncode=1, stdout="")), "")
        self.assertEqual(plexora.token_lesen(run=lambda *a, **k: SimpleNamespace(returncode=0, stdout="müll")), "")


class Client(unittest.TestCase):
    def test_kontakt_fragen_mit_token_im_kopf_und_nicht_in_der_adresse(self):
        s = server([{"kontakt": {"name": "Anna Müller", "firma": "Müller GmbH"}}])
        k = plexora.Plexora("https://p.example", TOKEN, s).kontakt("+49 651 99469050")
        self.assertEqual(k["name"], "Anna Müller")
        a = s.erlebt[0]
        self.assertEqual(a["kopf"]["Authorization"], f"Bearer {TOKEN}")
        self.assertNotIn(TOKEN, a["url"])
        self.assertTrue(a["url"].startswith("https://p.example/api/telefon/kontakt?nummer="))

    def test_fehler_haben_verstaendliche_meldungen_ohne_token(self):
        for code, wort in ((401, "Token"), (402, "Berechtigung"), (429, "später"), (500, "Fehler")):
            with self.assertRaises(plexora.PlexoraFehler) as c:
                plexora.Plexora("https://p.example", TOKEN, server([code])).kontakt("0651 99469050")
            self.assertIn(wort, str(c.exception)); self.assertEqual(c.exception.code, code); self.assertNotIn(TOKEN, str(c.exception))
        with self.assertRaises(plexora.PlexoraFehler) as c:
            plexora.Plexora("https://p.example", TOKEN, server([urllib.error.URLError("weg")])).melden({})
        self.assertIn("nicht erreichbar", str(c.exception)); self.assertEqual(c.exception.code, 0)

    def test_anruf_wird_fuer_plexora_umgerechnet(self):
        z = lambda **k: dict({"id": 7, "beginn": 1766318400.0, "art": "eingehend", "nummer": "+49 651 1", "leitung": "Mobil", "dauer": 90, "agent": "Peter", "grund": ""}, **k)
        a = plexora.anruf_nach_plexora(z())
        self.assertEqual((a["richtung"], a["status"], a["dauer"], a["id"]), ("ein", "angenommen", 90, "vdp-1766318400-7"))
        self.assertEqual(a["beginn"], "2025-12-21T12:00:00.000Z")
        self.assertEqual(plexora.anruf_nach_plexora(z(art="verpasst", dauer=0))["status"], "verpasst")
        self.assertEqual(plexora.anruf_nach_plexora(z(art="ausgehend", dauer=30))["status"], "angenommen")
        self.assertEqual(plexora.anruf_nach_plexora(z(art="ausgehend", dauer=0, grund="486 Besetzt"))["status"], "besetzt")
        self.assertEqual(plexora.anruf_nach_plexora(z(art="ausgehend", dauer=0, grund="404"))["status"], "fehlgeschlagen")
        self.assertEqual(plexora.anruf_nach_plexora(z(art="ausgehend"))["richtung"], "aus")


def warte(bedingung, sek=3.0):
    ende = time.time() + sek
    while time.time() < ende:
        app.processEvents()
        if bedingung():
            return True
        time.sleep(0.01)
    return False


def neu(antworten, kontakte=None, pause=0.0):
    v = Verlauf(Path(tempfile.mkdtemp()) / "a.db")
    s = server(antworten, pause)
    c = plexora.Plexora("https://p.example", TOKEN, s)
    t = FalschesTelefon()
    f = fenster.Fenster(t, [("Mobil", "0176", True)], kontakte or {}, v, c)
    f.show()
    return f, t, v, s


class Oberflaeche(unittest.TestCase):
    def test_klingeln_fuellt_die_kundenkarte_aus_plexora(self):
        f, t, v, s = neu([{"kontakt": {"name": "Anna Müller", "firma": "Müller GmbH", "status": "customer"}}], pause=0.4)
        t.ereignis.emit({"art": "klingelt", "nummer": "+49 651 99469050"}); app.processEvents()
        self.assertEqual(f.a_name.text(), "+49 651 99469050")                    # sofort die Nummer, die Karte kommt nach
        self.assertTrue(warte(lambda: f.a_name.text() == "Anna Müller"))
        self.assertEqual(f.k_firma.text(), "Müller GmbH")
        self.assertEqual(len(s.erlebt), 1)

    def test_keine_zweite_anfrage_fuer_dieselbe_nummer_im_gespraech(self):
        f, t, v, s = neu([{"kontakt": {"name": "Anna Müller", "firma": "X"}}])
        t.ereignis.emit({"art": "klingelt", "nummer": "0651 99469050"}); warte(lambda: f.a_name.text() == "Anna Müller")
        t.ereignis.emit({"art": "verbunden", "nummer": "0651 99469050"}); app.processEvents(); time.sleep(0.1); app.processEvents()
        self.assertEqual(len(s.erlebt), 1)

    def test_lokale_kontakte_haben_vorrang_und_fragen_plexora_nicht(self):
        f, t, v, s = neu([], {"0651 99469050": {"name": "Lokal", "firma": "L"}})
        t.ereignis.emit({"art": "klingelt", "nummer": "0651 99469050"}); app.processEvents(); time.sleep(0.1); app.processEvents()
        self.assertEqual(f.a_name.text(), "Lokal"); self.assertEqual(s.erlebt, [])

    def test_plexora_nicht_erreichbar_stoert_den_anruf_nicht(self):
        f, t, v, s = neu([urllib.error.URLError("weg")])
        t.ereignis.emit({"art": "klingelt", "nummer": "0651 99469050"}); app.processEvents()
        warte(lambda: len(s.erlebt) == 1); app.processEvents()
        self.assertEqual(f.zustand, "klingelt"); self.assertEqual(f.a_name.text(), "0651 99469050")
        t.ereignis.emit({"art": "beendet", "grund": ""}); app.processEvents()
        self.assertEqual(f.zustand, "bereit")

    def test_beendeter_anruf_wird_gemeldet_und_als_gemeldet_markiert(self):
        f, t, v, s = neu([{"kontakt": None}, {"success": True}])
        t.ereignis.emit({"art": "klingelt", "nummer": "0651 99469050"}); app.processEvents()
        t.ereignis.emit({"art": "beendet", "grund": ""}); app.processEvents()           # nicht angenommen = verpasst
        self.assertTrue(warte(lambda: not v.ungemeldet() and not f.px_laeuft))
        post = [a for a in s.erlebt if a["methode"] == "POST"]
        self.assertEqual(len(post), 1)
        self.assertEqual((post[0]["daten"]["richtung"], post[0]["daten"]["status"], post[0]["daten"]["nummer"]), ("ein", "verpasst", "0651 99469050"))

    def test_ohne_netz_bleibt_der_anruf_in_der_warteschlange_und_geht_spaeter_raus(self):
        f, t, v, s = neu([urllib.error.URLError("weg"), urllib.error.URLError("weg"), {"success": True}])
        t.ereignis.emit({"art": "klingelt", "nummer": "0651 99469050"}); app.processEvents()
        t.ereignis.emit({"art": "beendet", "grund": ""}); app.processEvents()
        self.assertTrue(warte(lambda: len(s.erlebt) >= 2 and not f.px_laeuft))
        self.assertEqual(len(v.ungemeldet()), 1)                                         # nicht verloren
        f._px_melden()
        self.assertTrue(warte(lambda: not v.ungemeldet()))

    def test_abgelehnter_eintrag_blockiert_die_warteschlange_nicht(self):
        f, t, v, s = neu([])
        v.eintragen(time.time() - 3600, "verpasst", "0651 1111111"); v.eintragen(time.time() - 1800, "verpasst", "0651 2222222")
        s2 = server([400, {"success": True}])
        f.plexora = plexora.Plexora("https://p.example", TOKEN, s2)
        f._px_melden()
        self.assertTrue(warte(lambda: not v.ungemeldet() and not f.px_laeuft))
        self.assertEqual(len(s2.erlebt), 2)

    def test_ungueltiges_token_haelt_das_nachsenden_an(self):
        f, t, v, s = neu([])
        v.eintragen(time.time() - 3600, "verpasst", "0651 1111111"); v.eintragen(time.time() - 1800, "verpasst", "0651 2222222")
        s2 = server([401, {"success": True}])
        f.plexora = plexora.Plexora("https://p.example", TOKEN, s2)
        f._px_melden()
        self.assertTrue(warte(lambda: len(s2.erlebt) == 1 and not f.px_laeuft))
        self.assertEqual(len(v.ungemeldet()), 2)
        self.assertIn("Token", f.einst.px_meldung.text())

    def test_altbestand_der_anrufliste_wird_nicht_nachgemeldet(self):
        pfad = Path(tempfile.mkdtemp()) / "alt.db"
        import sqlite3
        d = sqlite3.connect(pfad)
        d.execute("""CREATE TABLE anrufe (id INTEGER PRIMARY KEY AUTOINCREMENT, beginn REAL NOT NULL, art TEXT NOT NULL, nummer TEXT NOT NULL,
                     name TEXT NOT NULL DEFAULT '', leitung TEXT NOT NULL DEFAULT '', dauer INTEGER NOT NULL DEFAULT 0, agent TEXT NOT NULL DEFAULT '', grund TEXT NOT NULL DEFAULT '')""")
        d.execute("INSERT INTO anrufe (beginn, art, nummer) VALUES (?,?,?)", (time.time() - 100, "eingehend", "0651 1")); d.commit(); d.close()
        v = Verlauf(pfad)
        self.assertEqual(v.ungemeldet(), [])
        v.eintragen(time.time(), "verpasst", "0651 2"); self.assertEqual(len(v.ungemeldet()), 1)

    def test_einstellungen_speichern_und_trennen_ohne_token_in_der_anzeige(self):
        f, t, v, s = neu([])
        gespeichert = {}
        orig = (px_ := fenster.px).token_speichern, px_.token_lesen, px_.adresse_speichern, px_.token_loeschen
        try:
            px_.token_speichern = lambda tok: gespeichert.update(token=tok)
            px_.token_lesen = lambda run=None: gespeichert.get("token", "")
            px_.adresse_speichern = lambda url, pfad=None: gespeichert.update(url=url)
            px_.token_loeschen = lambda run=None: gespeichert.clear()
            f.einst.e_url.setText("app.plexora.eu"); f.einst.e_token.setText(TOKEN)
            f.einst.b_px_ok.click(); app.processEvents()
            self.assertEqual(gespeichert["url"], "app.plexora.eu"[:0] + "https://app.plexora.eu")
            self.assertEqual(f.plexora.url, "https://app.plexora.eu")
            self.assertEqual(f.einst.e_token.text(), "")                                   # das Token bleibt nicht im Feld stehen
            self.assertNotIn(TOKEN, f.einst.e_token.placeholderText() + f.einst.px_meldung.text())
            f.einst.b_px_weg.click(); app.processEvents()
            self.assertIsNone(f.plexora); self.assertEqual(gespeichert, {"url": ""})
        finally:
            px_.token_speichern, px_.token_lesen, px_.adresse_speichern, px_.token_loeschen = orig

    def test_falsche_adresse_wird_in_den_einstellungen_erklaert(self):
        f, t, v, s = neu([])
        f.einst.e_url.setText("http://app.plexora.eu"); f.einst.e_token.setText("")
        f.einst.b_px_ok.click(); app.processEvents()
        self.assertIn("https", f.einst.px_meldung.text())


if __name__ == "__main__":
    unittest.main()
