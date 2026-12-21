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
        if "gemeldet" not in [r[1] for r in self.db.execute("PRAGMA table_info(anrufe)")]:
            self.db.execute("ALTER TABLE anrufe ADD COLUMN gemeldet INTEGER NOT NULL DEFAULT 0")   # an Plexora übermittelt?
            self.db.execute("UPDATE anrufe SET gemeldet = 1")                                       # Altbestand nicht nachträglich melden
        self.db.commit()

    def eintragen(self, beginn: float, art: str, nummer: str, name: str = "", leitung: str = "", dauer: int = 0,
                  agent: str = "", grund: str = "") -> int:
        cur = self.db.execute("INSERT INTO anrufe (beginn, art, nummer, name, leitung, dauer, agent, grund) VALUES (?,?,?,?,?,?,?,?)",
                        (beginn, art, nummer, name, leitung, int(dauer), agent, grund))
        self.db.commit()
        return cur.lastrowid

    def ungemeldet(self, anzahl: int = 50) -> list[dict]:
        """Noch nicht an Plexora übermittelte Gespräche, älteste zuerst."""
        spalten = ("id", "beginn", "art", "nummer", "leitung", "dauer", "agent", "grund")
        return [dict(zip(spalten, z)) for z in self.db.execute(
            "SELECT id, beginn, art, nummer, leitung, dauer, agent, grund FROM anrufe WHERE gemeldet = 0 ORDER BY beginn, id LIMIT ?", (anzahl,))]

    def als_gemeldet(self, ids: list[int]) -> None:
        self.db.executemany("UPDATE anrufe SET gemeldet = 1 WHERE id = ?", [(int(i),) for i in ids])
        self.db.commit()

    def letzte(self, anzahl: int = 300) -> list[tuple]:
        """Neueste zuerst: (Zeit, Art, Name, Nummer, Leitung, Dauer, Agent, Grund)."""
        zeilen = self.db.execute("SELECT beginn, art, name, nummer, leitung, dauer, agent, grund FROM anrufe ORDER BY beginn DESC, id DESC LIMIT ?",
                                 (anzahl,)).fetchall()
        return [(time.strftime("%d.%m. %H:%M", time.localtime(b)), a, n or "unbekannt", nr, l or "–", dauer_text(d), ag or "–", g)
                for b, a, n, nr, l, d, ag, g in zeilen]

    def schliessen(self) -> None:
        self.db.close()
