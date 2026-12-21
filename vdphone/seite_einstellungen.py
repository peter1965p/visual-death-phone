"""Einstellungen-Seite: Headset/Lautsprecher, Mikrofon, Klingelton, Klang, Leitungen – als Karten im Stil des Arbeitsplatzes."""
import tempfile
from pathlib import Path

from PySide6.QtCore import QProcess, Qt, QTimer, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton,
                               QLineEdit, QScrollArea, QSlider, QVBoxLayout, QWidget)

from . import einstellungen as ein


def _karte() -> QFrame:
    k = QFrame()
    k.setObjectName("karte")
    return k


def _label(text="", name=""):
    w = QLabel(text)
    if name:
        w.setObjectName(name)
    w.setWordWrap(name == "dim")
    return w


class Einstellungen(QWidget):
    uebernehmen = Signal(dict)
    plexora_speichern = Signal(str, str)     # Adresse, Token (leer = unverändert lassen)
    plexora_testen = Signal(str, str)
    plexora_entfernen = Signal()

    def __init__(self, werte: dict | None = None, geraete=ein.geraete, standard=ein.standardgeraet,
                 lautstaerke=ein.lautstaerke_setzen):
        super().__init__()
        self.setObjectName("haupt")
        self._geraete_fn, self._standard_fn, self._lautstaerke_fn = geraete, standard, lautstaerke
        self.werte = dict(ein.STANDARD, **(werte or {}))
        self.geladen = dict(self.werte)
        self.im_gespraech = False
        self.prozesse: dict[str, QProcess] = {}
        self.ordner = Path(tempfile.mkdtemp(prefix="vdp-ton-"))

        aussen = QVBoxLayout(self)
        aussen.setContentsMargins(22, 18, 22, 18)
        aussen.setSpacing(14)
        kopf = QHBoxLayout()
        t = QVBoxLayout()
        t.addWidget(_label("Einstellungen", "h1"))
        t.addWidget(_label("Headset, Mikrofon und Klang – gespeichert nur auf diesem Rechner.", "dim"))
        kopf.addLayout(t, 1)
        self.b_neu = QPushButton("Geräte neu suchen")
        self.b_neu.clicked.connect(self.geraete_laden)
        kopf.addWidget(self.b_neu)
        aussen.addLayout(kopf)

        rolle = QScrollArea()
        rolle.setWidgetResizable(True)
        rolle.setFrameShape(QFrame.NoFrame)
        inhalt = QWidget()
        inhalt.setObjectName("haupt")
        gitter = QGridLayout(inhalt)
        gitter.setContentsMargins(0, 0, 4, 0)
        gitter.setSpacing(14)
        gitter.addWidget(self._wiedergabe(), 0, 0)
        gitter.addWidget(self._mikrofon(), 0, 1)
        gitter.addWidget(self._klingelton(), 1, 0)
        gitter.addWidget(self._klang(), 1, 1)
        gitter.addWidget(self._leitungen(), 2, 0, 1, 2)
        gitter.addWidget(self._plexora(), 3, 0, 1, 2)
        gitter.setRowStretch(4, 1)
        gitter.setColumnStretch(0, 1)
        gitter.setColumnStretch(1, 1)
        rolle.setWidget(inhalt)
        aussen.addWidget(rolle, 1)

        fuss = QHBoxLayout()
        self.meldung = _label("", "dim")
        fuss.addWidget(self.meldung, 1)
        self.b_ok = QPushButton("Übernehmen")
        self.b_ok.setObjectName("annehmen")
        self.b_ok.clicked.connect(self._uebernehmen)
        fuss.addWidget(self.b_ok)
        aussen.addLayout(fuss)

        self._lautstaerke_timer = QTimer(self)
        self._lautstaerke_timer.setSingleShot(True)
        self._lautstaerke_timer.setInterval(200)
        self._lautstaerke_timer.timeout.connect(self._lautstaerke_anwenden)
        self._offen = {"ausgabe": None, "eingabe": None}
        self.geraete_laden()
        self._schalter()

    # ---------- Karten ----------
    def _geraetekarte(self, titel: str, hinweis: str, art: str):
        k = _karte()
        v = QVBoxLayout(k)
        v.setContentsMargins(18, 16, 18, 16)
        v.setSpacing(10)
        v.addWidget(_label(titel, "h2"))
        v.addWidget(_label(hinweis, "dim"))
        wahl = QComboBox()
        wahl.setObjectName("geraet")
        wahl.currentIndexChanged.connect(lambda _i, a=art: self._gewaehlt(a))
        v.addWidget(wahl)
        return k, v, wahl

    def _regler(self, art: str):
        z = QHBoxLayout()
        z.addWidget(_label("Lautstärke", "dim"))
        s = QSlider(Qt.Horizontal)
        s.setRange(0, 100)
        z.addWidget(s, 1)
        p = _label("0 %")
        p.setMinimumWidth(44)
        p.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        z.addWidget(p)
        s.valueChanged.connect(lambda w, a=art, pl=p: self._regler_bewegt(a, w, pl))
        return z, s, p

    def _wiedergabe(self) -> QFrame:
        k, v, self.c_aus = self._geraetekarte("Wiedergabe · Headset / Lautsprecher", "Hier hörst du dein Gegenüber.", "ausgabe")
        z, self.s_aus, self.p_aus = self._regler("ausgabe")
        v.addLayout(z)
        self.b_ton = QPushButton("Ton testen")
        self.b_ton.clicked.connect(lambda: self._abspielen("ton", ein.testton(self.ordner / "test.wav"), self.c_aus.currentData(), self.b_ton, "Ton testen"))
        v.addWidget(self.b_ton, 0, Qt.AlignLeft)
        v.addStretch(1)
        return k

    def _mikrofon(self) -> QFrame:
        k, v, self.c_ein = self._geraetekarte("Mikrofon · Aufnahme", "Hiermit hört dich dein Gegenüber.", "eingabe")
        z, self.s_ein, self.p_ein = self._regler("eingabe")
        v.addLayout(z)
        pz = QHBoxLayout()
        pz.addWidget(_label("Pegel", "dim"))
        self.pegel = QProgressBar()
        self.pegel.setRange(0, 100)
        self.pegel.setTextVisible(False)
        pz.addWidget(self.pegel, 1)
        v.addLayout(pz)
        self.b_mik = QPushButton("Mikrofon testen")
        self.b_mik.clicked.connect(self._mikrofon_pruefen)
        v.addWidget(self.b_mik, 0, Qt.AlignLeft)
        v.addWidget(_label("Sprich in dein Mikrofon: der Balken sollte bei normaler Sprache etwa zur Hälfte ausschlagen.", "dim"))
        v.addStretch(1)
        return k

    def _klingelton(self) -> QFrame:
        k = _karte()
        v = QVBoxLayout(k)
        v.setContentsMargins(18, 16, 18, 16)
        v.setSpacing(10)
        v.addWidget(_label("Klingelton", "h2"))
        v.addWidget(_label("Eingehende Anrufe können auf einem anderen Gerät klingeln als das Gespräch läuft, zum Beispiel am Lautsprecher.", "dim"))
        self.k_an = QCheckBox("Eingehende Anrufe klingeln lassen")
        self.k_an.setChecked(self.werte["klingelton_an"])
        self.k_an.toggled.connect(self._schalter)
        v.addWidget(self.k_an)
        self.c_klingel = QComboBox()
        self.c_klingel.setObjectName("geraet")
        self.c_klingel.currentIndexChanged.connect(self._schalter)
        v.addWidget(self.c_klingel)
        self.b_klingel = QPushButton("Klingelton testen")
        self.b_klingel.clicked.connect(lambda: self._abspielen("klingel", ein.KLINGELTON_DATEI if ein.KLINGELTON_DATEI.exists()
                                                               else ein.testton(self.ordner / "test.wav"),
                                                               self.c_klingel.currentData() or self.c_aus.currentData(), self.b_klingel, "Klingelton testen"))
        v.addWidget(self.b_klingel, 0, Qt.AlignLeft)
        v.addStretch(1)
        return k

    def _klang(self) -> QFrame:
        k = _karte()
        v = QVBoxLayout(k)
        v.setContentsMargins(18, 16, 18, 16)
        v.setSpacing(10)
        v.addWidget(_label("Klang", "h2"))
        self.k_echo = QCheckBox("Echo-Unterdrückung (WebRTC)")
        self.k_echo.setChecked(self.werte["echo"])
        self.k_echo.toggled.connect(self._schalter)
        v.addWidget(self.k_echo)
        v.addWidget(_label("Verhindert, dass dich dein Gegenüber selbst wieder hört, wenn du über Lautsprecher telefonierst. Mit Headset kannst du es ausschalten.", "dim"))
        v.addSpacing(4)
        v.addWidget(_label("Codecs", "h2"))
        v.addWidget(_label("Breitband (G.722) wird bevorzugt, sonst G.711 (A-law, µ-law). Die Anlage wählt den besten gemeinsamen.", "dim"))
        v.addStretch(1)
        return k

    def _leitungen(self) -> QFrame:
        k = _karte()
        self.l_box = QVBoxLayout(k)
        self.l_box.setContentsMargins(18, 16, 18, 16)
        self.l_box.setSpacing(8)
        self.l_box.addWidget(_label("Leitungen", "h2"))
        self.l_zeilen = QVBoxLayout()
        self.l_box.addLayout(self.l_zeilen)
        return k

    def leitungen_setzen(self, liste: list[tuple]):
        """Liste aus (Name, Nummer, angemeldet?)."""
        while self.l_zeilen.count():
            w = self.l_zeilen.takeAt(0)
            if w.layout():
                while w.layout().count():
                    x = w.layout().takeAt(0).widget()
                    if x:
                        x.deleteLater()
            elif w.widget():
                w.widget().deleteLater()
        for name, nummer, ok in liste:
            z = QHBoxLayout()
            punkt = QLabel("●")
            punkt.setProperty("ok", bool(ok))
            punkt.setStyleSheet(f"color:{'#3ecf8e' if ok else '#9a9eab'}; font-size:14px;")
            z.addWidget(punkt)
            z.addWidget(QLabel(name), 1)
            z.addWidget(_label(nummer, "dim"))
            z.addWidget(_label("angemeldet" if ok else "nicht angemeldet", "dim"))
            self.l_zeilen.addLayout(z)

    # ---------- Plexora ----------
    def _plexora(self) -> QFrame:
        k = _karte()
        v = QVBoxLayout(k)
        v.setContentsMargins(18, 16, 18, 16)
        v.setSpacing(10)
        v.addWidget(_label("Plexora · Kundenkarte und Anrufliste", "h2"))
        v.addWidget(_label("Beendete Anrufe gehen an Plexora, beim Klingeln kommt die Kundenkarte aus deinen Kontakten. Das Token legst du in Plexora unter "
                           "Telefon → Arbeitsplatz hinzufügen an; hier landet es im Schlüsselbund des Systems und wird nie angezeigt.", "dim"))
        self.e_url = QLineEdit()
        self.e_url.setPlaceholderText("Adresse von Plexora, z. B. https://app.plexora.eu")
        self.e_token = QLineEdit()
        self.e_token.setEchoMode(QLineEdit.Password)
        self.e_token.setPlaceholderText("Token einfügen (vdp_…)")
        v.addWidget(self.e_url)
        v.addWidget(self.e_token)
        z = QHBoxLayout()
        self.b_px_ok = QPushButton("Speichern")
        self.b_px_ok.clicked.connect(lambda: self.plexora_speichern.emit(self.e_url.text(), self.e_token.text()))
        self.b_px_test = QPushButton("Verbindung testen")
        self.b_px_test.clicked.connect(lambda: self.plexora_testen.emit(self.e_url.text(), self.e_token.text()))
        self.b_px_weg = QPushButton("Trennen")
        self.b_px_weg.clicked.connect(self.plexora_entfernen.emit)
        for b in (self.b_px_ok, self.b_px_test, self.b_px_weg):
            z.addWidget(b)
        z.addStretch(1)
        v.addLayout(z)
        self.px_meldung = _label("", "dim")
        v.addWidget(self.px_meldung)
        return k

    def plexora_setzen(self, url: str, token_da: bool):
        """Zeigt den gespeicherten Stand an (das Token selbst nie, nur dass eines da ist)."""
        self.e_url.setText(url)
        self.e_token.clear()
        self.e_token.setPlaceholderText("Token gespeichert – zum Ändern neues einfügen" if token_da else "Token einfügen (vdp_…)")
        self.b_px_weg.setEnabled(bool(url or token_da))

    def plexora_meldung(self, text: str):
        self.px_meldung.setText(text)

    # ---------- Geräte ----------
    def geraete_laden(self):
        g = self._geraete_fn()
        self.g = g
        for art, box in (("ausgabe", self.c_aus), ("eingabe", self.c_ein)):
            std = next((x["text"] for x in g[art] if x["name"] == self._standard_fn(art)), "")
            gewaehlt = self.werte["wiedergabe" if art == "ausgabe" else "mikrofon"]
            box.blockSignals(True)
            box.clear()
            box.addItem("Systemstandard" + (f" ({std})" if std else ""), "")
            for x in g[art]:
                box.addItem(x["text"], x["name"])
            i = box.findData(gewaehlt)
            box.setCurrentIndex(i if i >= 0 else 0)
            box.blockSignals(False)
            self._gewaehlt(art)
        self.c_klingel.blockSignals(True)
        self.c_klingel.clear()
        self.c_klingel.addItem("Wie Wiedergabe", "")
        for x in g["ausgabe"]:
            self.c_klingel.addItem(x["text"], x["name"])
        i = self.c_klingel.findData(self.werte["klingelton"])
        self.c_klingel.setCurrentIndex(i if i >= 0 else 0)
        self.c_klingel.blockSignals(False)
        self._schalter()

    def _gewaehlt(self, art: str):
        box, regler, p = (self.c_aus, self.s_aus, self.p_aus) if art == "ausgabe" else (self.c_ein, self.s_ein, self.p_ein)
        name = box.currentData() or self._standard_fn(art)
        prozent = next((x["prozent"] for x in getattr(self, "g", {}).get(art, []) if x["name"] == name), 0)
        regler.blockSignals(True)
        regler.setValue(max(0, min(100, prozent)))
        regler.blockSignals(False)
        p.setText(f"{regler.value()} %")
        self._schalter()

    def _regler_bewegt(self, art: str, wert: int, p: QLabel):
        p.setText(f"{wert} %")
        self._offen[art] = wert
        self._lautstaerke_timer.start()

    def _lautstaerke_anwenden(self):
        for art, box in (("ausgabe", self.c_aus), ("eingabe", self.c_ein)):
            if self._offen[art] is not None:
                self._lautstaerke_fn(art, box.currentData() or "", self._offen[art])
                self._offen[art] = None

    # ---------- Prüfen ----------
    def _abspielen(self, schluessel: str, datei: Path, geraet: str, knopf: QPushButton, text: str):
        if schluessel in self.prozesse:
            self.prozesse[schluessel].kill()
            return
        p = QProcess(self)
        args = ([f"--device={geraet}"] if geraet else []) + [str(datei)]
        self.prozesse[schluessel] = p

        def fertig(*_):
            self.prozesse.pop(schluessel, None)
            knopf.setText(text)
        p.finished.connect(fertig)
        p.errorOccurred.connect(fertig)
        knopf.setText("Stopp")
        p.start("paplay", args)

    def _mikrofon_pruefen(self):
        if "mik" in self.prozesse:
            self.prozesse["mik"].kill()
            return
        p = QProcess(self)
        dev = self.c_ein.currentData()
        self.prozesse["mik"] = p
        p.readyReadStandardOutput.connect(lambda: self.pegel.setValue(int(ein.pegel(bytes(p.readAllStandardOutput())[-3200:]) * 100)))

        def fertig(*_):
            self.prozesse.pop("mik", None)
            self.pegel.setValue(0)
            self.b_mik.setText("Mikrofon testen")
        p.finished.connect(fertig)
        p.errorOccurred.connect(fertig)
        self.b_mik.setText("Stopp")
        p.start("parec", ([f"--device={dev}"] if dev else []) + ["--format=s16le", "--rate=8000", "--channels=1", "--latency-msec=50"])

    def hideEvent(self, ev):
        for p in list(self.prozesse.values()):
            p.kill()
        super().hideEvent(ev)

    # ---------- Übernehmen ----------
    def aktuell(self) -> dict:
        return {"wiedergabe": self.c_aus.currentData() or "", "mikrofon": self.c_ein.currentData() or "",
                "klingelton": self.c_klingel.currentData() or "", "klingelton_an": self.k_an.isChecked(), "echo": self.k_echo.isChecked()}

    def _schalter(self, *_):
        if not hasattr(self, "b_ok"):
            return
        geaendert = self.aktuell() != self.geladen
        self.c_klingel.setEnabled(self.k_an.isChecked())
        self.b_klingel.setEnabled(self.k_an.isChecked())
        self.b_ok.setEnabled(geaendert and not self.im_gespraech)
        if self.im_gespraech and geaendert:
            self.meldung.setText("Während eines Gesprächs kann nichts übernommen werden.")
        elif geaendert:
            self.meldung.setText("Geändert – mit „Übernehmen“ wird das Telefon neu gestartet (kurz nicht erreichbar).")
        else:
            self.meldung.setText("")

    def gespraech_laeuft(self, ja: bool):
        self.im_gespraech = ja
        self._schalter()

    def _uebernehmen(self):
        self.geladen = self.aktuell()
        self.werte = dict(self.geladen)
        self._schalter()
        self.meldung.setText("Übernommen.")
        self.uebernehmen.emit(dict(self.geladen))
