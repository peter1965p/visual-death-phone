import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vdphone import engine  # noqa: E402


class Netstrings(unittest.TestCase):
    def test_hin_und_zurueck_auch_in_stuecken(self):
        a, b = {"command": "dial", "params": "sip:1@x"}, {"event": True, "type": "CALL_CLOSED", "param": "über"}
        roh = engine.netstring(a) + engine.netstring(b)
        puffer, erg = bytearray(), []
        for i in range(0, len(roh), 7):  # stückweise ankommen lassen
            puffer += roh[i:i + 7]
            erg += engine.netstrings_lesen(puffer)
        self.assertEqual(erg, [a, b])
        self.assertEqual(len(puffer), 0)

    def test_muell_haengt_nicht(self):
        puffer = bytearray(b"xyz:{}")
        self.assertEqual(engine.netstrings_lesen(puffer), [])
        self.assertEqual(len(puffer), 0)


class Ereignisse(unittest.TestCase):
    def test_nummer_aus_uri(self):
        self.assertEqual(engine.uri_nummer("sip:0421555123@192.168.178.1;user=phone"), "0421555123")
        self.assertEqual(engine.uri_nummer('"Anna" <sip:102@pbx>'), "102")
        self.assertEqual(engine.uri_nummer(""), "")

    def test_uebersetzen(self):
        self.assertEqual(engine.uebersetzen({"type": "REGISTER_OK", "accountaor": "sip:101@x"})["art"], "registriert")
        k = engine.uebersetzen({"type": "CALL_INCOMING", "peeruri": "sip:102@x", "id": "c1"})
        self.assertEqual((k["art"], k["nummer"], k["id"]), ("klingelt", "102", "c1"))
        self.assertEqual(engine.uebersetzen({"type": "CALL_ESTABLISHED", "peeruri": "sip:102@x", "id": "c1"})["art"], "verbunden")
        self.assertEqual(engine.uebersetzen({"type": "CALL_CLOSED", "param": "Connection reset", "id": "c1"})["art"], "beendet")
        self.assertIsNone(engine.uebersetzen({"type": "CALL_RTCP"}))
        self.assertIsNone(engine.uebersetzen({"type": "CALL_RINGING", "direction": "incoming"}))


class Konfiguration(unittest.TestCase):
    L = engine.Leitung("Test", "101", "192.168.178.220")

    def test_konto_und_kennwort(self):
        z = engine.kontozeile(self.L, "geheim")
        self.assertTrue(z.startswith("<sip:101@192.168.178.220;transport=udp>;auth_pass=geheim"))
        self.assertIn("answermode=manual", z)
        self.assertIn("answermode=auto", engine.kontozeile(self.L, "x", True))

    def test_konfiguration_enthaelt_steuerschnittstelle_nur_lokal(self):
        c = engine.konfiguration("/m", 4444)
        self.assertIn("ctrl_tcp_listen 127.0.0.1:4444", c)
        self.assertNotIn("auth_pass", c)

    def test_testton_statt_tonkarte(self):
        self.assertIn("audio_source aufile,/t/ton.wav", engine.konfiguration("/m", 1, "/t"))

    def test_waehlbare_zeichen(self):
        self.assertEqual(engine._bereinigen("0421 555-01 (23)"), "042155501" + "23")
        self.assertEqual(engine._bereinigen("*45"), "*45")

    def test_kennwort_kommt_aus_dem_schluesselbund(self):
        class R:
            returncode, stdout = 0, "pw123\n"
        gesehen = {}
        def run(cmd, **k):
            gesehen["cmd"] = cmd
            return R()
        self.assertEqual(engine.kennwort_holen(self.L, run), "pw123")
        self.assertEqual(gesehen["cmd"][:2], ["secret-tool", "lookup"])
        self.assertIn("sip:101@192.168.178.220", gesehen["cmd"])


if __name__ == "__main__":
    unittest.main()


class Nummern(unittest.TestCase):
    def test_null_in_klammern_hinter_der_landesvorwahl_faellt_weg(self):
        self.assertEqual(engine._bereinigen("+49 (0) 651 99469050"), "+4965199469050")
        self.assertEqual(engine._bereinigen("+49(0)651-99469050"), "+4965199469050")
        self.assertEqual(engine._bereinigen("0049 (0)651 99469050"), "004965199469050")

    def test_normale_nummern_bleiben_unveraendert(self):
        self.assertEqual(engine._bereinigen("0651 99469050"), "065199469050")
        self.assertEqual(engine._bereinigen("(0421) 555-0123"), "04215550123")   # Ortsvorwahl in Klammern ohne „(0)“
        self.assertEqual(engine._bereinigen("*45"), "*45")
