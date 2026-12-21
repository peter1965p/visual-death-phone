"""Visual Death Phone Agent – Arbeitsplatz des Call-Center-Agenten (Oberflächen-Entwurf mit Demo-Daten)."""
import json
import shutil
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QEvent, QRegularExpression, Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QPixmap, QRegularExpressionValidator
from PySide6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QInputDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QStackedWidget, QTableWidget, QTableWidgetItem, QTextEdit, QVBoxLayout,
                               QWidget, QHeaderView, QAbstractItemView)

from . import einstellungen, engine
from . import plexora as px
from .seite_einstellungen import Einstellungen
from .verlauf import Verlauf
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

CONFIG = Path.home() / ".config" / "visual-death-phone"


def _leitungsdaten(pfad):
    try:
        daten = json.loads(Path(pfad).read_text(encoding="utf-8"))
        return daten if isinstance(daten, list) else []
    except (OSError, ValueError):
        return []


def leitungen_laden(pfad=CONFIG / "leitungen.json", nur_konten=False):
    """Die Leitungen des Agenten für die Anzeige: (Name, Nummer, angemeldet?). Die echten Nummern und Zugänge stehen nur in dieser
    lokalen Datei, nie im Repo; ohne Datei gibt es Demo-Werte. Eintrag entweder [Name, Nummer, ok] (nur Anzeige) oder
    {"name", "nummer", "benutzer", "server", "port"} (echter Anschluss, das Kennwort liegt im Schlüsselbund)."""
    erg = []
    for e in _leitungsdaten(pfad):
        try:
            if isinstance(e, dict):
                erg.append((str(e["name"]), str(e.get("nummer") or e["benutzer"]), False))
            elif not nur_konten:
                n, z, ok = e
                erg.append((str(n), str(z), bool(ok)))
        except (KeyError, TypeError, ValueError):
            continue
    return erg or ([] if nur_konten else DEMO_LEITUNGEN)


def konten_laden(pfad=CONFIG / "leitungen.json") -> list[engine.Leitung]:
    """Die echten Anschlüsse aus derselben Datei (nur Einträge mit Benutzer und Server)."""
    erg = []
    for e in _leitungsdaten(pfad):
        if isinstance(e, dict) and e.get("benutzer") and e.get("server"):
            erg.append(engine.Leitung(str(e.get("name", "Leitung")), str(e["benutzer"]), str(e["server"]), int(e.get("port", 5060))))
    return erg


def kontakte_laden(pfad=CONFIG / "kontakte.json") -> dict:
    """Nummer → {name, firma, kundennr}; später aus Plexora. Nummern ohne Leerzeichen und Striche als Schlüssel."""
    try:
        d = json.loads(Path(pfad).read_text(encoding="utf-8"))
        return {engine._bereinigen(str(k)): v for k, v in d.items() if isinstance(v, dict)}
    except (OSError, ValueError, AttributeError):
        return {}


DEMO_LEITUNGEN = [("Mobil · Demo", "0176 000 0000", True), ("Support · SIP-Trunk", "0421 555 0100", False)]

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
    _treffer = Signal(str, object)      # Nummer, Kundenkarte aus Plexora (oder None) – kommt aus einem Hintergrundfaden
    _gemeldet = Signal(list)            # Zeilen der Anrufliste, die Plexora angenommen hat
    _px_ergebnis = Signal(str)          # Ergebnis von „Verbindung testen“

    def __init__(self, telefon=None, leitungsliste=None, kontakte=None, verlauf=None, plexora=None):
        super().__init__()
        self.plexora = plexora                      # Verbindung zu Plexora (px.Plexora) oder None
        self.px_treffer = {}                        # bereinigte Nummer -> Kundenkarte aus Plexora
        self.px_laeuft = False                      # läuft gerade eine Übermittlung?
        self.telefon = telefon                      # None = Demo ohne Telefon
        self.live = telefon is not None
        self.leitungsliste = leitungsliste or DEMO_LEITUNGEN
        self.kontakte = {engine._bereinigen(str(k)): v for k, v in (kontakte or {}).items()}
        self.verlauf = verlauf                      # lokale Anrufliste (nur im Live-Betrieb)
        self.akt = None                             # laufendes Gespräch für die Anrufliste
        self.gegen = None                           # aktueller Gesprächspartner {nummer, name, firma}
        self.dienst_bis = 0.0                       # bis wann Kurzanrufe an die Anlage (*45 …) nicht als Gespräch zählen
        self.hat_gespraech = False
        self.gehalten = False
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
        self.einst = Einstellungen(einstellungen.laden())
        self.einst.uebernehmen.connect(self._audio_uebernehmen)
        self.einst.plexora_speichern.connect(self._px_speichern)
        self.einst.plexora_testen.connect(self._px_testen)
        self.einst.plexora_entfernen.connect(self._px_entfernen)
        self._treffer.connect(self._treffer_da)
        self._gemeldet.connect(self._px_fertig)
        self._px_ergebnis.connect(self.einst.plexora_meldung)
        self.px_takt = QTimer(self)                 # Anrufe, die nicht durchgingen (kein Netz), später nachsenden
        self.px_takt.setInterval(5 * 60 * 1000)
        self.px_takt.timeout.connect(self._px_melden)
        if self.plexora:
            self.px_takt.start()
        self.einst.leitungen_setzen(self.leitungsliste)
        self.seiten.addWidget(self.einst)
        aussen.addWidget(self.seiten, 1)

        self.takt = QTimer(self)
        self.takt.timeout.connect(self._tick)
        self.takt.start(500)
        self._farben_anwenden()
        self._zustand_setzen("abgemeldet" if self.live else "bereit")
        if self.live:
            self.telefon.ereignis.connect(self._ereignis)
            self.s_telefon.setText("Telefon: verbindet …")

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
        self.s_telefon = label("Telefon: Demo", "dim")
        sv.addWidget(self.s_telefon)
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
        self.b_bereit.clicked.connect(self._bereit)
        self.b_pause.clicked.connect(self._pause)
        self.b_abmelden.clicked.connect(self._abmelden)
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
        self.b_annehmen.clicked.connect(self._annehmen)
        self.b_auflegen.clicked.connect(self._auflegen)
        self.b_halten.clicked.connect(self._halten)
        self.b_stumm.setCheckable(True)
        self.b_stumm.clicked.connect(self._stumm)
        self.b_weiter.clicked.connect(self._weiterleiten)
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
        self.k_name = label(f"{KUNDE['name']} · {KUNDE['kundennr']}", "dim")
        v.addWidget(self.k_name)
        v.addSpacing(8)
        self.k_vorgaenge = QWidget()
        vv = QVBoxLayout(self.k_vorgaenge)
        vv.setContentsMargins(0, 0, 0, 0)
        vv.setSpacing(5)
        vv.addWidget(label("Letzte Vorgänge", "h2"))
        for titel, status, datum in KUNDE["vorgaenge"]:
            z = QHBoxLayout()
            z.addWidget(QLabel(titel), 1)
            m = label(status, "marke")
            z.addWidget(m)
            z.addWidget(label(datum, "dim"))
            vv.addLayout(z)
        v.addWidget(self.k_vorgaenge)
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
        for name, nummer, ok in self.leitungsliste:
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
        self.nummer.returnPressed.connect(self._wahl)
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
        elif s == "wahl":
            self._wahl()
        else:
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
            elif s == "wahl":
                self._wahl()
            else:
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
        v.addWidget(label("Deine Gespräche mit diesem Programm · Klick auf eine Zeile trägt die Nummer zum Wählen ein" if self.live
                          else "Demo-Daten · Klick auf eine Zeile trägt die Nummer zum Wählen ein", "dim"))
        self.liste = QTableWidget(0, 7)
        t = self.liste
        t.setHorizontalHeaderLabels(["Zeit", "Art", "Name", "Nummer", "Leitung" if self.live else "Warteschlange", "Dauer", "Agent"])
        t.verticalHeader().setVisible(False)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setShowGrid(False)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        t.cellClicked.connect(self._zeile_gewaehlt)
        v.addSpacing(10)
        v.addWidget(t, 1)
        self.liste_leer = label("Noch keine Gespräche. Sobald du telefonierst, erscheinen sie hier.", "dim")
        v.addWidget(self.liste_leer)
        self._liste_fuellen()
        return w

    def _liste_fuellen(self):
        zeilen = self.verlauf.letzte() if self.verlauf else (ANRUFE if not self.live else [])
        t = self.liste
        t.setRowCount(len(zeilen))
        for r, zeile in enumerate(zeilen):
            for c, wert in enumerate(zeile[:7]):
                it = QTableWidgetItem(wert)
                if c == 1 and wert == "verpasst":
                    it.setForeground(Qt.red)
                t.setItem(r, c, it)
            if len(zeile) > 7 and zeile[7]:
                t.item(r, 1).setToolTip(zeile[7])
        self.liste_leer.setVisible(not zeilen)

    def _zeile_gewaehlt(self, zeile: int, _spalte: int):
        nr = self.liste.item(zeile, 3).text() if self.liste.item(zeile, 3) else ""
        if nr:
            self.nummer.setText(nr)
            self.nav.button(0).setChecked(True)
            self.seiten_wechseln(0)
            self.nummer.setFocus()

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
    def _partner(self) -> dict:
        """Wer ist am anderen Ende? Demo: die Beispielkundin; live: Treffer aus den Kontakten oder nur die Nummer."""
        if not self.live:
            return {"name": KUNDE["name"], "firma": KUNDE["firma"], "nummer": KUNDE["nummer"], "kundennr": KUNDE["kundennr"], "bekannt": True}
        g = self.gegen or {}
        nr = g.get("nummer", "")
        k = self.kontakte.get(engine._bereinigen(nr))
        if k:
            return {"name": k.get("name", nr), "firma": k.get("firma", ""), "nummer": nr, "kundennr": k.get("kundennr", ""), "bekannt": True}
        t = self.px_treffer.get(engine._bereinigen(nr))
        if t:
            return {"name": t.get("name") or nr, "firma": t.get("firma", ""), "nummer": nr, "kundennr": "", "bekannt": True}
        return {"name": nr or "Unbekannt", "firma": "", "nummer": nr, "kundennr": "", "bekannt": False}

    def _zustand_setzen(self, z: str):
        self.zustand = z
        self.start = time.time()
        if z == "gespraech":
            self.gespraech_start = time.time()
        if z in ("bereit", "pause", "abmelden", "abgemeldet"):
            self.gehalten = False
            self.b_halten.setText("Halten")
            self.b_stumm.setChecked(False)
        self.b_bereit.setChecked(z == "bereit")
        self.b_pause.setChecked(z == "pause")
        im = z == "gespraech"
        klingelt, ruft = z == "klingelt", z == "ruft"
        self.b_annehmen.setEnabled(klingelt)
        self.b_auflegen.setEnabled(klingelt or ruft or im)
        for b in (self.b_halten, self.b_stumm, self.b_weiter):
            b.setEnabled(im)
        self.b_demo.setVisible(not self.live and z in ("bereit", "pause"))
        self.einst.gespraech_laeuft(z in ("klingelt", "ruft", "gespraech"))
        aktiv = klingelt or ruft or im or z == "nachbearbeitung"
        if aktiv:
            self._partner_anzeigen()
        else:
            self.a_name.setText("Kein Gespräch")
            self.a_firma.setText({"bereit": "Du bist bereit – der nächste Anruf kommt automatisch.",
                                  "pause": "Du bist in der Pause – es kommen keine Anrufe.",
                                  "abgemeldet": "Du bist abgemeldet – ,Bereit' drücken, um Anrufe zu bekommen."}.get(z, ""))
            self.a_nummer.setText("")
        self.a_info.setText("Nach dem Auflegen: Notiz schreiben, dann „Bereit“." if z == "nachbearbeitung" else "")
        self._marke()
        self._tick()

    def _partner_anzeigen(self):
        p = self._partner()
        self.a_name.setText(p["name"])
        self.a_firma.setText(p["firma"] or ("Nicht in den Kontakten" if self.live and not p["bekannt"] else ""))
        self.a_nummer.setText(f"{p['nummer']}" + ("" if self.live else " · Warteschlange support"))
        self.k_firma.setText(p["firma"] or ("Unbekannter Anrufer" if not p["bekannt"] else p["name"]))
        self.k_name.setText(f"{p['name']} · {p['kundennr']}" if p["kundennr"] else p["nummer"])
        self.k_vorgaenge.setVisible(p["bekannt"] and not self.live or bool(p["kundennr"]))

    # ---------- Plexora ----------
    def _px_suchen(self, nummer: str):
        """Beim Klingeln im Hintergrund fragen, wer anruft; die Karte füllt sich, sobald die Antwort da ist."""
        c, key = self.plexora, engine._bereinigen(nummer or "")
        if not c or not key or key in self.px_treffer or key in self.kontakte:
            return

        def los():
            try:
                self._treffer.emit(nummer, c.kontakt(nummer))
            except px.PlexoraFehler:
                self._treffer.emit(nummer, None)
        threading.Thread(target=los, daemon=True).start()

    def _treffer_da(self, nummer: str, treffer):
        if not treffer:
            return
        self.px_treffer[engine._bereinigen(nummer)] = treffer
        gegen = (self.gegen or {}).get("nummer", "")
        if engine._bereinigen(gegen) == engine._bereinigen(nummer) and self.zustand in ("klingelt", "ruft", "gespraech", "nachbearbeitung"):
            self._partner_anzeigen()

    def _px_melden(self):
        """Noch nicht übermittelte Gespräche der Reihe nach an Plexora senden; bei Netzfehler später wieder (Takt)."""
        c = self.plexora
        if not c or not self.verlauf or self.px_laeuft:
            return
        zeilen = self.verlauf.ungemeldet()
        if not zeilen:
            return
        self.px_laeuft = True

        def los():
            ok = []
            for z in zeilen:
                try:
                    c.melden(px.anruf_nach_plexora(z))
                    ok.append(z["id"])
                except px.PlexoraFehler as e:
                    if e.code == 400:
                        ok.append(z["id"])          # Plexora lehnt diesen Eintrag endgültig ab (zu alt o. Ä.): nicht ewig wiederholen
                        continue
                    self._px_ergebnis.emit(str(e))
                    break
            self._gemeldet.emit(ok)
        threading.Thread(target=los, daemon=True).start()

    def _px_fertig(self, ids: list):
        self.px_laeuft = False
        if ids and self.verlauf:
            self.verlauf.als_gemeldet(ids)

    def plexora_zeigen(self, url: str, token_da: bool):
        self.einst.plexora_setzen(url, token_da)

    def _px_speichern(self, url: str, token: str):
        try:
            url = px.adresse_pruefen(url)
            if not url:
                raise px.PlexoraFehler("Bitte die Adresse von Plexora eintragen.")
            if token.strip():
                px.token_speichern(token)
            px.adresse_speichern(url)
            gespeichert = px.token_lesen()
        except px.PlexoraFehler as e:
            self.einst.plexora_meldung(str(e))
            return
        if not gespeichert:
            self.einst.plexora_meldung("Noch kein Token gespeichert.")
            return
        self.plexora = px.Plexora(url, gespeichert)
        self.px_takt.start()
        self.einst.plexora_setzen(url, True)
        self.einst.plexora_meldung("Gespeichert.")
        self._px_melden()

    def _px_testen(self, url: str, token: str):
        try:
            c = px.Plexora(url, token.strip() or px.token_lesen())
            if not c.bereit:
                raise px.PlexoraFehler("Adresse und Token werden gebraucht.")
        except px.PlexoraFehler as e:
            self.einst.plexora_meldung(str(e))
            return
        self.einst.plexora_meldung("Prüfe …")

        def los():
            try:
                self._px_ergebnis.emit(c.pruefen())
            except px.PlexoraFehler as e:
                self._px_ergebnis.emit(str(e))
        threading.Thread(target=los, daemon=True).start()

    def _px_entfernen(self):
        px.token_loeschen()
        try:
            px.adresse_speichern("")
        except px.PlexoraFehler:
            pass
        self.plexora = None
        self.px_takt.stop()
        self.einst.plexora_setzen("", False)
        self.einst.plexora_meldung("Getrennt. Anrufe bleiben nur auf diesem Rechner.")

    def _marke(self):
        p = self.farben
        text, farbe = {"bereit": ("Bereit", p["ok"]), "pause": ("Pause", p["orange"]), "klingelt": ("Eingehender Anruf", p["blau"]),
                       "ruft": ("Ausgehender Anruf", p["blau"]), "gespraech": ("Im Gespräch", p["neon"]),
                       "nachbearbeitung": ("Nachbearbeitung", p["orange"]), "abgemeldet": ("Abgemeldet", p["dim"])}[self.zustand]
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
            self.a_zeit.setText(zeit(int(jetzt - self.gespraech_start)) + ("  · gehalten" if self.gehalten else ""))
        elif self.zustand == "klingelt":
            self.a_zeit.setText("klingelt …")
        elif self.zustand == "ruft":
            self.a_zeit.setText("ruft …")
        else:
            self.a_zeit.setText("")
        if not self.live and self.zustand == "klingelt" and d >= 12:
            self._zustand_setzen("bereit")

    # ---------- Bedienung ----------
    def _dienst(self, code: str):
        """Kurzanruf an die Telefonanlage (*45 anmelden, *46 abmelden, *47 Pause, *48 zurück): zählt nicht als Gespräch."""
        if self.live:
            self.dienst_bis = time.time() + 6
            self.telefon.waehlen(code, self.leitung.currentIndex())

    def _bereit(self):
        if self.zustand in ("klingelt", "ruft", "gespraech"):
            self.b_bereit.setChecked(False)
            return
        if self.live and self.zustand == "abgemeldet":
            self._dienst("*45")
            QTimer.singleShot(2500, lambda: self._dienst("*48"))
        elif self.live:
            self._dienst("*48")
        self._zustand_setzen("bereit")

    def _pause(self):
        if self.zustand in ("klingelt", "ruft", "gespraech"):
            self.b_pause.setChecked(False)
            return
        self._dienst("*47")
        self._zustand_setzen("pause")

    def _abmelden(self):
        if self.zustand in ("klingelt", "ruft", "gespraech"):
            return
        self._dienst("*46")
        self._zustand_setzen("abgemeldet")

    def _annehmen(self):
        if self.live:
            self.telefon.annehmen()
        else:
            self._zustand_setzen("gespraech")

    def _auflegen(self):
        if self.live:
            self.telefon.auflegen()
        else:
            self._zustand_setzen("nachbearbeitung")

    def _halten(self):
        if not self.live:
            return
        (self.telefon.fortsetzen if self.gehalten else self.telefon.halten)()
        self.gehalten = not self.gehalten
        self.b_halten.setText("Fortsetzen" if self.gehalten else "Halten")

    def _stumm(self):
        if self.live:
            self.telefon.stumm()

    def _weiterleiten(self):
        nr, ok = QInputDialog.getText(self, "Weiterleiten", "An welche Nummer?")
        if ok and nr.strip() and self.live:
            self.telefon.weiterleiten(nr.strip())

    def _wahl(self):
        nr = engine._bereinigen(self.nummer.text())
        if not nr or self.zustand in ("klingelt", "ruft", "gespraech"):
            return
        if not self.live:
            self.a_info.setText("Demo – kein Telefon verbunden. Starte die App mit eingerichteter Leitung.")
            return
        self.gegen = {"nummer": nr}
        self.akt = {"beginn": time.time(), "art": "ausgehend", "nummer": nr, "verbunden": 0.0, "leitung": self.leitung.currentText()}
        self.hat_gespraech = False
        self._zustand_setzen("ruft")
        self.telefon.waehlen(nr, self.leitung.currentIndex())

    # ---------- Ereignisse vom Telefonmotor ----------
    def _ereignis(self, e: dict):
        art = e.get("art")
        if art == "registriert":
            self._leitung_status(e.get("konto", ""), True)
            self.s_telefon.setText("Telefon: angemeldet")
            return
        if art in ("abgemeldet", "fehler"):
            self._leitung_status(e.get("konto", ""), False)
            self.s_telefon.setText("Telefon: " + (e.get("text") or "nicht angemeldet"))
            return
        if time.time() < self.dienst_bis and art in ("ruft", "verbunden", "beendet", "klingelt") and art != "klingelt":
            if art == "beendet":
                self.dienst_bis = 0.0
            return  # Kurzanruf an die Anlage
        if art == "klingelt":
            self.gegen = {"nummer": e.get("nummer", "")}
            self.hat_gespraech = False
            self.akt = {"beginn": time.time(), "art": "eingehend", "nummer": e.get("nummer", ""), "verbunden": 0.0, "leitung": self._leitungsname(e)}
            self._zustand_setzen("klingelt")
            self._px_suchen(e.get("nummer", ""))
            self.activateWindow()
            QApplication.alert(self)
        elif art == "ruft":
            self.gegen = {"nummer": e.get("nummer") or (self.gegen or {}).get("nummer", "")}
            self._zustand_setzen("ruft")
            self._px_suchen(self.gegen["nummer"])
        elif art == "verbunden":
            self.gegen = {"nummer": e.get("nummer") or (self.gegen or {}).get("nummer", "")}
            self.hat_gespraech = True
            if self.akt and not self.akt["verbunden"]:
                self.akt["verbunden"] = time.time()
            self._zustand_setzen("gespraech")
        elif art == "beendet":
            if self.zustand in ("klingelt", "ruft", "gespraech"):
                nicht_verbunden = not self.hat_gespraech
                self._anruf_festhalten(e.get("grund", ""))
                self._zustand_setzen("nachbearbeitung" if self.hat_gespraech else "bereit")
                if nicht_verbunden and self.zustand == "bereit" and e.get("grund"):
                    self.a_info.setText(f"Nicht verbunden: {e['grund']}")
            self.hat_gespraech = False

    def _leitungsname(self, e: dict) -> str:
        konten = getattr(self.telefon, "konten", []) if self.live else []
        for i, k in enumerate(konten):
            if e.get("konto") and k.aor == e["konto"] and i < len(self.leitungsliste):
                return self.leitungsliste[i][0]
        return self.leitungsliste[0][0] if len(self.leitungsliste) == 1 else ""

    def _anruf_festhalten(self, grund: str = ""):
        """Das beendete Gespräch in die Anrufliste schreiben (eingehend, verpasst oder ausgehend)."""
        a, self.akt = self.akt, None
        if not a or not self.verlauf:
            return
        dauer = int(time.time() - a["verbunden"]) if a["verbunden"] else 0
        art = a["art"] if a["art"] == "ausgehend" or a["verbunden"] else "verpasst"
        k = self.kontakte.get(engine._bereinigen(a["nummer"]))
        self.verlauf.eintragen(a["beginn"], art, a["nummer"], (k or {}).get("name", ""), a["leitung"], dauer, "Peter", grund)
        self._liste_fuellen()
        self._px_melden()

    def _leitung_status(self, konto: str, ok: bool):
        """Anmeldestand einer Leitung (Konto = SIP-Adresse) merken und anzeigen; ohne Konto-Angabe gilt er für alle."""
        konten = [k.aor for k in getattr(self.telefon, "konten", [])] if self.live else []
        if len(konten) == len(self.leitungsliste):
            self.leitungsliste = [(n, z, ok if (not konto or konten[i] == konto) else o) for i, (n, z, o) in enumerate(self.leitungsliste)]
        else:
            self.leitungsliste = [(n, z, ok) for n, z, _ in self.leitungsliste]
        for i, (_n, _z, o) in enumerate(self.leitungsliste[:self.leitung.count()]):
            self.leitung.setItemData(i, o)
        self._leitung_punkt()
        self.einst.leitungen_setzen(self.leitungsliste)

    def _audio_uebernehmen(self, audio: dict):
        einstellungen.speichern(audio)
        if self.live:
            self.s_telefon.setText("Telefon: startet neu …")
            self.telefon.neustart(audio)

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


def _closeevent(self, ev):
    if self.telefon:
        self.telefon.stop()
    ev.accept()


Fenster.closeEvent = _closeevent


def starten() -> int:
    app = QApplication(sys.argv)
    app.setDesktopFileName("visual-death-phone")  # unter Wayland: Fensterkennung = Name der .desktop-Datei
    app.setWindowIcon(QIcon(str(ASSETS / "icon.png")))
    konten = konten_laden()
    telefon = None
    verlauf = None
    url, token = px.adresse_laden(), px.token_lesen()
    client = px.Plexora(url, token) if url and token else None
    if konten and shutil.which("baresip"):
        from .telefon import Telefon
        telefon = Telefon(konten, audio=einstellungen.laden())
        verlauf = Verlauf()
    f = Fenster(telefon, leitungen_laden(nur_konten=bool(telefon)), kontakte_laden(), verlauf, client)
    f.plexora_zeigen(url, bool(token))
    f.show()
    if client:
        QTimer.singleShot(3000, f._px_melden)
    if telefon:
        telefon.start()
    elif konten:
        f.s_telefon.setText("Telefon: baresip fehlt")
    return app.exec()
