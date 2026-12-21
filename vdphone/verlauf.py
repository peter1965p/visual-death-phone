"""Anrufliste des Agenten: jedes Gespräch (eingehend, verpasst, ausgehend) wird lokal in SQLite festgehalten."""
import sqlite3
import time
from pathlib import Path

PFAD = Path.home() / ".local" / "share" / "visual-death-phone" / "anrufe.db"


def dauer_text(s: int | None) -> str:
    return "–" if not s else f"{s // 60:02d}:{s % 60:02d}"


class Verlauf:
    def __init__(self, pfad: Path = PFAD):
        pfad = Path(pfad)
        pfad.parent.mkdir(parents=True, exist_ok=True)
        neu = not pfad.exists()
        self.db = sqlite3.connect(str(pfad))
        if neu:
            pfad.chmod(0o600)   # enthält Rufnummern von Anrufern
        self.db.execute("""CREATE TABLE IF NOT EXISTS anrufe (
            id INTEGER PRIMARY KEY AUTOINCREMENT, beginn REAL NOT NULL, art TEXT NOT NULL, nummer TEXT NOT NULL,
            name TEXT NOT NULL DEFAULT '', leitung TEXT NOT NULL DEFAULT '', dauer INTEGER NOT NULL DEFAULT 0,
            agent TEXT NOT NULL DEFAULT '', grund TEXT NOT NULL DEFAULT '')""")
        self.db.commit()

    def eintragen(self, beginn: float, art: str, nummer: str, name: str = "", leitung: str = "", dauer: int = 0,
                  agent: str = "", grund: str = "") -> None:
        self.db.execute("INSERT INTO anrufe (beginn, art, nummer, name, leitung, dauer, agent, grund) VALUES (?,?,?,?,?,?,?,?)",
                        (beginn, art, nummer, name, leitung, int(dauer), agent, grund))
        self.db.commit()

    def letzte(self, anzahl: int = 300) -> list[tuple]:
        """Neueste zuerst: (Zeit, Art, Name, Nummer, Leitung, Dauer, Agent, Grund)."""
        zeilen = self.db.execute("SELECT beginn, art, name, nummer, leitung, dauer, agent, grund FROM anrufe ORDER BY beginn DESC, id DESC LIMIT ?",
                                 (anzahl,)).fetchall()
        return [(time.strftime("%d.%m. %H:%M", time.localtime(b)), a, n or "unbekannt", nr, l or "–", dauer_text(d), ag or "–", g)
                for b, a, n, nr, l, d, ag, g in zeilen]

    def schliessen(self) -> None:
        self.db.close()
