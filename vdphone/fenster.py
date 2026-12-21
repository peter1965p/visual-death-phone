"""Visual Death Phone Agent – Arbeitsplatz des Call-Center-Agenten (Oberflächen-Entwurf mit Demo-Daten)."""
import json
import sys
import time
from pathlib import Path

from PySide6.QtCore import QEvent, QRegularExpression, Qt, QTimer
from PySide6.QtGui import QIcon, QPixmap, QRegularExpressionValidator
from PySide6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QStackedWidget, QTableWidget, QTableWidgetItem, QTextEdit, QVBoxLayout,
                               QWidget, QHeaderView, QAbstractItemView)

from .farben import PALETTEN, stil

ASSETS = Path(__file__).parent / "assets"

KUNDE = {"name": "Anna Beispiel", "firma": "Beispiel Haustechnik GmbH", "nummer": "0421 555 0123", "kundennr": "K-10482",
         "vorgaenge": [("Rechnung 2026-114", "offen", "12.12."), ("Termin Video-Gespräch", "erledigt", "18.12."),
                       ("Angebot Plexora Pro", "versendet", "03.12.")]}

ANRUFE = [("21.12. 09:14", "eingehend", "Beispiel Haustechnik GmbH", "0421 555 0123", "support", "03:12", "Peter"),
          ("21.12. 09:02", "verpasst", "unbekannt", "0511 555 0177", "support", "–", "–"),
          ("21.12. 08:47", "ausgehend", "Nordsee Elektro", "04721 889 14", "–", "01:48", "Peter"),
          ("20.12. 16:30", "eingehend", "M. Muster", "0176 555 0199", "support", "07:05", "Sylvia"),
          ("20.12. 11:12", "verpasst", "unbekannt", "0511 555 0177", "support", "–", "–"),
          ("19.12. 14:41", "eingehend", "Beispiel Haustechnik GmbH", "0421 555 0123", "support", "02:30", "Peter")]

def leitungen_laden(pfad=Path.home() / ".config" / "visual-death-phone" / "leitungen.json"):
    """Die Leitungen des Agenten: (Name, Nummer, angemeldet?). Die echten Nummern stehen nur in dieser lokalen Datei, nie im Repo;
    ohne Datei gibt es Demo-Werte. Später kommt die Liste live aus der Telefonanlage."""
    try:
        daten = json.loads(Path(pfad).read_text(encoding="utf-8"))
        return [(str(n), str(z), bool(ok)) for n, z, ok in daten] or DEMO_LEITUNGEN
    except (OSError, ValueError, TypeError):
        return DEMO_LEITUNGEN


DEMO_LEITUNGEN = [("Mobil · Demo", "0176 000 0000", True), ("Support · SIP-Trunk", "0421 555 0100", False)]
LEITUNGEN = leitungen_laden()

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
        h.setSpacing(14)
        mitte = QVBoxLayout()
        mitte.setSpacing(8)
        kopf = QHBoxLayout()
        kopf.addWidget(label("Wählen", "h2"))
        kopf.addStretch(1)
        self.l_punkt = QLabel("●")
        self.l_punkt.setObjectName("leitung_punkt")
        kopf.addWidget(self.l_punkt)
        kopf.addWidget(label("Ausgehend über", "dim"))
        self.leitung = QComboBox()
        self.leitung.setObjectName("leitung")
        for name, nummer, ok in LEITUNGEN:
            self.leitung.addItem(f"{name} · {nummer}", ok)
        self.leitung.currentIndexChanged.connect(self._leitung_punkt)
        kopf.addWidget(self.leitung)
        mitte.addLayout(kopf)
        mitte.addStretch(1)
        self.nummer = QLineEdit()
        self.nummer.setObjectName("wahl")
        self.nummer.setPlaceholderText("Nummer eingeben …")
        self.nummer.setValidator(QRegularExpressionValidator(QRegularExpression(r"[0-9*#+ ()/-]*")))
        self.nummer.installEventFilter(self)
        mitte.addWidget(self.nummer)
        mitte.addStretch(1)
        h.addLayout(mitte, 1)
        # Aufbau wie der Nummernblock einer Tastatur: 7 8 9 / 4 5 6 / 1 2 3 / 0 (doppelt breit), dazu * # ⌫ und die große Eingabetaste
        self.tasten = {}
        g = QGridLayout()
        g.setSpacing(5)

        def taste(zeichen, schluessel, zeile, spalte, hoch=1, breit=1, name="taste"):
            b = QPushButton(zeichen)
            b.setObjectName(name)
            b.setFocusPolicy(Qt.NoFocus)
            b.setMinimumSize(56 * breit + 5 * (breit - 1), 40 * hoch + 5 * (hoch - 1))
            b.pressed.connect(lambda s=schluessel: self._taste_an(s))
            b.released.connect(lambda s=schluessel: self._klick(s))
            self.tasten[schluessel] = b
            g.addWidget(b, zeile, spalte, hoch, breit)
            return b

        for r, zeile in enumerate(("789", "456", "123")):
            for c, z in enumerate(zeile):
                taste(z, z, r, c)
        taste("0", "0", 3, 0, breit=2)
        taste("*", "*", 1, 3)
        taste("#", "#", 3, 2)
        taste("⌫", "weg", 0, 3)
        self.b_waehlen = taste("Wählen", "wahl", 2, 3, hoch=2, name="primaer")
        self.b_waehlen.setMinimumWidth(56)
        h.addLayout(g)
        return k

    def _leitung_punkt(self, *_):
        """Grün = Leitung angemeldet und bereit, Orange = nicht erreichbar."""
        ok = bool(self.leitung.currentData())
        self.l_punkt.setStyleSheet(f"color:{self.farben['ok'] if ok else self.farben['orange']}; font-size:12px;")
        self.l_punkt.setToolTip("Leitung angemeldet" if ok else "Leitung nicht angemeldet")

    # ---------- Nummernblock ----------
    NUMPAD = {Qt.Key_0: "0", Qt.Key_1: "1", Qt.Key_2: "2", Qt.Key_3: "3", Qt.Key_4: "4", Qt.Key_5: "5", Qt.Key_6: "6",
              Qt.Key_7: "7", Qt.Key_8: "8", Qt.Key_9: "9", Qt.Key_Asterisk: "*", Qt.Key_NumberSign: "#"}

    def _schluessel(self, ev):
        """Welche Bildschirmtaste gehört zu dieser Tastaturtaste? (Nummernblock und obere Zahlenreihe)"""
        k = ev.key()
        if k in (Qt.Key_Enter, Qt.Key_Return):
            return "wahl"
        if k == Qt.Key_Backspace:
            return "weg"
        if k == Qt.Key_Slash and ev.modifiers() & Qt.KeypadModifier:
            return "#"  # auf dem Nummernblock ist die Taste „/“ die Raute
        return self.NUMPAD.get(k)

    def _taste_an(self, s: str):
        b = self.tasten.get(s)
        if b is not None and b.objectName() == "taste":
            b.setProperty("an", True)
            b.style().unpolish(b)
            b.style().polish(b)

    def _taste_aus(self, s: str):
        """Die Bildschirmtaste bleibt noch einen Moment grün und erlischt dann."""
        b = self.tasten.get(s)
        if b is not None and b.objectName() == "taste":
            QTimer.singleShot(120, lambda: (b.setProperty("an", False), b.style().unpolish(b), b.style().polish(b)))

    def _klick(self, s: str):
        """Mausklick auf eine Bildschirmtaste."""
        self._taste_aus(s)
        if s == "weg":
            self.nummer.setText(self.nummer.text()[:-1])
        elif s != "wahl":
            self.nummer.setText(self.nummer.text() + s)

    def eventFilter(self, quelle, ev):
        """Im Wählfeld: Tastendruck zeigt die Bildschirmtaste grün; das Zeichen tippt das Feld selbst."""
        if quelle is self.nummer and ev.type() in (QEvent.KeyPress, QEvent.KeyRelease) and not ev.isAutoRepeat():
            s = self._schluessel(ev)
            if s and s != "wahl":
                (self._taste_an if ev.type() == QEvent.KeyPress else self._taste_aus)(s)
        return super().eventFilter(quelle, ev)

    def keyPressEvent(self, ev):
        """Liegt der Fokus nicht in einem Textfeld, tippt der Nummernblock ins Wählfeld."""
        s = self._schluessel(ev)
        if s and not ev.isAutoRepeat() and not isinstance(self.focusWidget(), (QLineEdit, QTextEdit)):
            self._taste_an(s)
            if s == "weg":
                self.nummer.setText(self.nummer.text()[:-1])
            elif s != "wahl":
                self.nummer.setText(self.nummer.text() + s)
            return
        super().keyPressEvent(ev)

    def keyReleaseEvent(self, ev):
        s = self._schluessel(ev)
        if s and not ev.isAutoRepeat():
            self._taste_aus(s)
        super().keyReleaseEvent(ev)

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
        if hasattr(self, "leitung"):
            self._leitung_punkt()
        for punkt in getattr(self, "agenten_punkte", []):
            punkt.setStyleSheet(f"color:{self.farben[punkt.property('farbe')]}; font-size:16px;")


def starten() -> int:
    app = QApplication(sys.argv)
    app.setDesktopFileName("visual-death-phone")  # unter Wayland: Fensterkennung = Name der .desktop-Datei
    app.setWindowIcon(QIcon(str(ASSETS / "icon.png")))
    f = Fenster()
    f.show()
    return app.exec()
