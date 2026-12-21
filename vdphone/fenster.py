"""Visual Death Phone Agent – Arbeitsplatz des Call-Center-Agenten (Oberflächen-Entwurf mit Demo-Daten)."""
import sys
import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QStackedWidget, QTableWidget, QTableWidgetItem, QTextEdit, QVBoxLayout,
                               QWidget, QHeaderView, QAbstractItemView)

from .farben import PALETTEN, stil

ASSETS = Path(__file__).parent / "assets"

KUNDE = {"name": "Anna Beispiel", "firma": "Beispiel Haustechnik GmbH", "nummer": "0421 555 0123", "kundennr": "K-10482",
         "vorgaenge": [("Rechnung 2026-114", "offen", "12.12."), ("Termin Video-Gespräch", "erledigt", "18.12."),
                       ("Angebot Plexora Pro", "versendet", "03.12.")]}

ANRUFE = [("21.12. 09:14", "eingehend", "Beispiel Haustechnik GmbH", "0421 555 0123", "support", "03:12", "Peter"),
          ("21.12. 09:02", "verpasst", "unbekannt", "042094136", "support", "–", "–"),
          ("21.12. 08:47", "ausgehend", "Nordsee Elektro", "04721 889 14", "–", "01:48", "Peter"),
          ("20.12. 16:30", "eingehend", "M. Muster", "0176 555 0199", "support", "07:05", "Sylvia"),
          ("20.12. 11:12", "verpasst", "unbekannt", "042094136", "support", "–", "–"),
          ("19.12. 14:41", "eingehend", "Beispiel Haustechnik GmbH", "0421 555 0123", "support", "02:30", "Peter")]

AGENTEN = [("Peter", "Bereit", "ok"), ("Sylvia", "Im Gespräch", "blau"), ("Agent 3", "Pause", "orange"),
           ("Agent 4", "Abgemeldet", "dim"), ("Agent 5", "Bereit", "ok")]


def karte() -> QFrame:
    k = QFrame()
    k.setObjectName("karte")
    return k


def label(text="", name=""):
    w = QLabel(text)
    if name:
        w.setObjectName(name)
    return w


def zeit(s: int) -> str:
    return f"{s // 60:02d}:{s % 60:02d}"


class Fenster(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("wurzel")
        self.setWindowTitle("Visual Death Phone Agent")
        self.resize(1320, 820)
        self.modus = "dunkel"
        self.zustand = "bereit"     # bereit | pause | klingelt | gespraech | nachbearbeitung
        self.davor = "bereit"
        self.start = time.time()    # seit wann im aktuellen Zustand
        self.gespraech_start = 0.0
        self.farben = {}

        aussen = QHBoxLayout(self)
        aussen.setContentsMargins(0, 0, 0, 0)
        aussen.setSpacing(0)
        aussen.addWidget(self._seitenleiste())
        self.seiten = QStackedWidget()
        self.seiten.setObjectName("haupt")
        self.seiten.addWidget(self._arbeitsplatz())
        self.seiten.addWidget(self._anrufliste())
        self.seiten.addWidget(self._wallboard())
        self.seiten.addWidget(self._platzhalter("Kontakte", "Kommt: Kontakte aus Plexora und dem Telefonbuch der FritzBox."))
        self.seiten.addWidget(self._platzhalter("Einstellungen", "Kommt: Anmeldung an der Telefonanlage, Headset, Töne."))
        aussen.addWidget(self.seiten, 1)

        self.takt = QTimer(self)
        self.takt.timeout.connect(self._tick)
        self.takt.start(500)
        self._farben_anwenden()
        self._zustand_setzen("bereit")

    # ---------- Seitenleiste ----------
    def _seitenleiste(self) -> QFrame:
        s = QFrame()
        s.setObjectName("seite")
        s.setFixedWidth(230)
        v = QVBoxLayout(s)
        v.setContentsMargins(11, 14, 11, 14)
        v.setSpacing(2)
        self.logo = QLabel()
        self.logo.setAlignment(Qt.AlignLeft)
        v.addWidget(self.logo)
        v.addSpacing(14)
        self.nav = QButtonGroup(self)
        eintraege = ["Arbeitsplatz", "Anrufliste", "Wallboard", "Kontakte", "Einstellungen"]
        for i, name in enumerate(eintraege):
            b = QPushButton(name)
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            self.nav.addButton(b, i)
            v.addWidget(b)
        self.nav.button(0).setChecked(True)
        self.nav.idClicked.connect(self.seiten_wechseln)
        v.addStretch(1)
        self.hell = QPushButton("☀ Helles Design")
        self.hell.setFlat(True)
        self.hell.clicked.connect(self._modus_wechseln)
        v.addWidget(self.hell)
        st = QFrame()
        st.setObjectName("stat")
        sv = QVBoxLayout(st)
        sv.setContentsMargins(12, 10, 12, 10)
        sv.setSpacing(2)
        self.s_name = label("Peter · Agent 101", "gross")
        self.s_name.setStyleSheet("font-size:15px")
        self.s_zustand = label("", "dim")
        self.s_zeit = label("", "dim")
        sv.addWidget(self.s_name)
        sv.addWidget(self.s_zustand)
        sv.addWidget(self.s_zeit)
        v.addWidget(st)
        v.addWidget(label("Version 0.0.1 · Entwurf", "dim"))
        return s

    def seiten_wechseln(self, i: int):
        self.seiten.setCurrentIndex(i)

    # ---------- Arbeitsplatz ----------
    def _arbeitsplatz(self) -> QWidget:
        w = QWidget()
        w.setObjectName("haupt")
        v = QVBoxLayout(w)
        v.setContentsMargins(22, 18, 22, 18)
        v.setSpacing(14)

        kopf = QHBoxLayout()
        t = QVBoxLayout()
        t.addWidget(label("Arbeitsplatz", "h1"))
        t.addWidget(label("Warteschlange support · 2 wartend · längste Wartezeit 01:42", "dim"))
        kopf.addLayout(t, 1)
        self.b_bereit = QPushButton("Bereit")
        self.b_bereit.setObjectName("bereit")
        self.b_bereit.setCheckable(True)
        self.b_pause = QPushButton("Pause")
        self.b_pause.setObjectName("pause")
        self.b_pause.setCheckable(True)
        self.b_abmelden = QPushButton("Abmelden")
        self.b_bereit.clicked.connect(lambda: self._zustand_setzen("bereit"))
        self.b_pause.clicked.connect(lambda: self._zustand_setzen("pause"))
        for b in (self.b_bereit, self.b_pause, self.b_abmelden):
            kopf.addWidget(b)
        v.addLayout(kopf)

        mitte = QHBoxLayout()
        mitte.setSpacing(14)
        mitte.addWidget(self._anrufkarte(), 3)
        mitte.addWidget(self._kundenkarte(), 2)
        v.addLayout(mitte, 1)
        v.addWidget(self._waehlfeld())
        return w

    def _anrufkarte(self) -> QFrame:
        k = karte()
        v = QVBoxLayout(k)
        v.setContentsMargins(20, 16, 20, 18)
        v.setSpacing(6)
        v.addWidget(label("Gespräch", "h2"))
        self.a_marke = label("", "marke")
        self.a_marke.setAlignment(Qt.AlignCenter)
        zeile = QHBoxLayout()
        zeile.addWidget(self.a_marke)
        zeile.addStretch(1)
        v.addLayout(zeile)
        v.addSpacing(8)
        self.a_name = label("", "gross")
        self.a_firma = label("", "dim")
        self.a_nummer = label("", "dim")
        self.a_info = label("", "dim")
        self.a_zeit = label("", "zeit")
        for w in (self.a_name, self.a_firma, self.a_nummer, self.a_info):
            v.addWidget(w)
        v.addSpacing(6)
        v.addWidget(self.a_zeit)
        v.addStretch(1)
        tasten = QHBoxLayout()
        tasten.setSpacing(10)
        self.b_annehmen = QPushButton("Annehmen")
        self.b_annehmen.setObjectName("annehmen")
        self.b_auflegen = QPushButton("Auflegen")
        self.b_auflegen.setObjectName("auflegen")
        self.b_halten = QPushButton("Halten")
        self.b_stumm = QPushButton("Stumm")
        self.b_weiter = QPushButton("Weiterleiten …")
        self.b_annehmen.clicked.connect(lambda: self._zustand_setzen("gespraech"))
        self.b_auflegen.clicked.connect(lambda: self._zustand_setzen("nachbearbeitung"))
        for b in (self.b_annehmen, self.b_auflegen, self.b_halten, self.b_stumm, self.b_weiter):
            tasten.addWidget(b)
        v.addLayout(tasten)
        self.b_demo = QPushButton("Demo: Anruf simulieren")
        self.b_demo.setFlat(True)
        self.b_demo.clicked.connect(lambda: self._zustand_setzen("klingelt"))
        v.addWidget(self.b_demo, 0, Qt.AlignLeft)
        return k

    def _kundenkarte(self) -> QFrame:
        k = karte()
        v = QVBoxLayout(k)
        v.setContentsMargins(20, 16, 20, 18)
        v.setSpacing(5)
        v.addWidget(label("Kundenkarte · aus Plexora", "h2"))
        self.k_firma = label(KUNDE["firma"], "gross")
        self.k_firma.setStyleSheet("font-size:17px")
        v.addWidget(self.k_firma)
        v.addWidget(label(f"{KUNDE['name']} · {KUNDE['kundennr']}", "dim"))
        v.addSpacing(8)
        v.addWidget(label("Letzte Vorgänge", "h2"))
        for titel, status, datum in KUNDE["vorgaenge"]:
            z = QHBoxLayout()
            z.addWidget(QLabel(titel), 1)
            m = label(status, "marke")
            z.addWidget(m)
            z.addWidget(label(datum, "dim"))
            v.addLayout(z)
        v.addSpacing(8)
        v.addWidget(label("Notiz zum Gespräch", "h2"))
        self.notiz = QTextEdit()
        self.notiz.setPlaceholderText("Notiz – bleibt am Gespräch und am Kunden hängen …")
        v.addWidget(self.notiz, 1)
        self.b_notiz = QPushButton("Notiz speichern")
        self.b_notiz.setObjectName("primaer")
        v.addWidget(self.b_notiz, 0, Qt.AlignRight)
        return k

    def _waehlfeld(self) -> QFrame:
        k = karte()
        h = QHBoxLayout(k)
        h.setContentsMargins(16, 12, 16, 12)
        h.addWidget(label("Wählen", "h2"))
        self.nummer = QLineEdit()
        self.nummer.setPlaceholderText("Nummer eingeben oder aus der Kundenkarte klicken …")
        h.addWidget(self.nummer, 1)
        g = QGridLayout()
        g.setSpacing(4)
        for i, t in enumerate("123456789*0#"):
            b = QPushButton(t)
            b.setObjectName("taste")
            b.clicked.connect(lambda _=False, t=t: self.nummer.setText(self.nummer.text() + t))
            g.addWidget(b, i // 6, i % 6)
        h.addLayout(g)
        self.b_waehlen = QPushButton("Wählen")
        self.b_waehlen.setObjectName("primaer")
        h.addWidget(self.b_waehlen)
        return k

    # ---------- weitere Seiten ----------
    def _anrufliste(self) -> QWidget:
        w = QWidget()
        w.setObjectName("haupt")
        v = QVBoxLayout(w)
        v.setContentsMargins(22, 18, 22, 18)
        v.addWidget(label("Anrufliste", "h1"))
        v.addWidget(label("Aus der Telefonanlage und der FritzBox · Klick auf eine Zeile wählt zurück", "dim"))
        t = QTableWidget(len(ANRUFE), 7)
        t.setHorizontalHeaderLabels(["Zeit", "Art", "Name", "Nummer", "Warteschlange", "Dauer", "Agent"])
        t.verticalHeader().setVisible(False)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setShowGrid(False)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        for r, zeile in enumerate(ANRUFE):
            for c, wert in enumerate(zeile):
                it = QTableWidgetItem(wert)
                if c == 1 and wert == "verpasst":
                    it.setForeground(Qt.red)
                t.setItem(r, c, it)
        v.addSpacing(10)
        v.addWidget(t, 1)
        return w

    def _wallboard(self) -> QWidget:
        w = QWidget()
        w.setObjectName("haupt")
        v = QVBoxLayout(w)
        v.setContentsMargins(22, 18, 22, 18)
        v.setSpacing(14)
        v.addWidget(label("Wallboard", "h1"))
        v.addWidget(label("Ansicht für den Teamleiter · live aus der Telefonanlage", "dim"))
        z = QHBoxLayout()
        z.setSpacing(14)
        for titel, wert in (("Wartend", "2"), ("Längste Wartezeit", "01:42"), ("Agenten bereit", "2 / 5"), ("Heute angenommen", "47"),
                            ("Servicelevel 20 s", "91 %")):
            k = karte()
            kv = QVBoxLayout(k)
            kv.setContentsMargins(16, 12, 16, 12)
            kv.addWidget(label(titel, "dim"))
            kv.addWidget(label(wert, "zahl"))
            z.addWidget(k)
        v.addLayout(z)
        k = karte()
        kv = QVBoxLayout(k)
        kv.setContentsMargins(20, 14, 20, 16)
        kv.addWidget(label("Agenten", "h2"))
        self.agenten_punkte = []
        for name, status, farbe in AGENTEN:
            r = QHBoxLayout()
            punkt = QLabel("●")
            punkt.setProperty("farbe", farbe)
            self.agenten_punkte.append(punkt)
            r.addWidget(punkt)
            r.addWidget(QLabel(name), 1)
            r.addWidget(label(status, "dim"))
            kv.addLayout(r)
        v.addWidget(k)
        v.addStretch(1)
        return w

    def _platzhalter(self, titel: str, text: str) -> QWidget:
        w = QWidget()
        w.setObjectName("haupt")
        v = QVBoxLayout(w)
        v.setContentsMargins(22, 18, 22, 18)
        v.addWidget(label(titel, "h1"))
        v.addWidget(label(text, "dim"))
        v.addStretch(1)
        return w

    # ---------- Zustand ----------
    def _zustand_setzen(self, z: str):
        self.zustand = z
        self.start = time.time()
        if z == "gespraech":
            self.gespraech_start = time.time()
        self.b_bereit.setChecked(z == "bereit")
        self.b_pause.setChecked(z == "pause")
        klingelt, im = z == "klingelt", z == "gespraech"
        self.b_annehmen.setEnabled(klingelt)
        self.b_auflegen.setEnabled(klingelt or im)
        for b in (self.b_halten, self.b_stumm, self.b_weiter):
            b.setEnabled(im)
        self.b_demo.setVisible(z in ("bereit", "pause"))
        if klingelt or im or z == "nachbearbeitung":
            self.a_name.setText(KUNDE["name"])
            self.a_firma.setText(KUNDE["firma"])
            self.a_nummer.setText(f"{KUNDE['nummer']} · Warteschlange support")
        else:
            self.a_name.setText("Kein Gespräch")
            self.a_firma.setText("Du bist bereit – der nächste Anruf kommt automatisch." if z == "bereit" else "Du bist in der Pause – es kommen keine Anrufe.")
            self.a_nummer.setText("")
        self.a_info.setText("Nach dem Auflegen: Notiz schreiben, dann „Bereit“." if z == "nachbearbeitung" else "")
        self._marke()
        self._tick()

    def _marke(self):
        p = self.farben
        text, farbe = {"bereit": ("Bereit", p["ok"]), "pause": ("Pause", p["orange"]), "klingelt": ("Eingehender Anruf", p["blau"]),
                       "gespraech": ("Im Gespräch", p["neon"]), "nachbearbeitung": ("Nachbearbeitung", p["orange"])}[self.zustand]
        self.a_marke.setText(text)
        self.a_marke.setStyleSheet(f"background:{p['aktiv']}; color:{farbe}; border:1px solid {farbe};")
        self.a_zeit.setStyleSheet(f"color:{p['neon'] if self.zustand == 'gespraech' else p['text']};")
        self.s_zustand.setText(text)
        self.s_zustand.setStyleSheet(f"color:{farbe}; font-weight:600;")

    def _tick(self):
        jetzt = time.time()
        d = int(jetzt - self.start)
        self.s_zeit.setText(f"seit {zeit(d)}")
        if self.zustand == "gespraech":
            self.a_zeit.setText(zeit(int(jetzt - self.gespraech_start)))
        elif self.zustand == "klingelt":
            self.a_zeit.setText("klingelt …")
        else:
            self.a_zeit.setText("")
        if self.zustand == "klingelt" and d >= 12:
            self._zustand_setzen("bereit")

    # ---------- Darstellung ----------
    def _modus_wechseln(self):
        self.modus = "hell" if self.modus == "dunkel" else "dunkel"
        self._farben_anwenden()
        self._marke()

    def _farben_anwenden(self):
        self.farben = PALETTEN[self.modus]
        self.setStyleSheet(stil(self.farben))
        self.hell.setText("☾ Dunkles Design" if self.modus == "hell" else "☀ Helles Design")
        pm = QPixmap(str(ASSETS / self.farben["logo"]))
        self.logo.setPixmap(pm.scaledToWidth(200, Qt.SmoothTransformation))
        for punkt in getattr(self, "agenten_punkte", []):
            punkt.setStyleSheet(f"color:{self.farben[punkt.property('farbe')]}; font-size:16px;")


def starten() -> int:
    app = QApplication(sys.argv)
    f = Fenster()
    f.show()
    return app.exec()
