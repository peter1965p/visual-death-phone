"""Verbindung zu Plexora: beendete Anrufe melden und beim Klingeln die Kundenkarte holen.

Adresse liegt in ~/.config/visual-death-phone/plexora.json, das Token ausschließlich im Schlüsselbund des Systems (secret-tool).
Das Token wird nie angezeigt, nie in eine Datei und nie in eine Meldung geschrieben."""
import json
import re
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

CONFIG = Path.home() / ".config" / "visual-death-phone"
PFAD = CONFIG / "plexora.json"
DIENST, KONTO = "visual-death-phone", "plexora-token"
TOKEN_RE = re.compile(r"^vdp_[0-9a-f]{16}\.[A-Za-z0-9_-]{43}$")
TIMEOUT = 8


class PlexoraFehler(Exception):
    """Meldung ist für den Anwender gedacht (deutsch, ohne Token). `code` = HTTP-Status, 0 bei Netzproblemen."""

    def __init__(self, text: str, code: int = 0):
        super().__init__(text)
        self.code = code


# ---------- Adresse ----------
def adresse_pruefen(roh: str) -> str:
    """Nur verschlüsselte Adressen (https), damit das Token nie im Klartext übers Netz geht; http nur für den eigenen Rechner (Entwicklung)."""
    u = (roh or "").strip().rstrip("/")
    if not u:
        return ""
    p = urllib.parse.urlparse(u if "://" in u else "https://" + u)
    if p.scheme == "http" and p.hostname in ("localhost", "127.0.0.1", "::1"):
        pass
    elif p.scheme != "https":
        raise PlexoraFehler("Die Adresse muss mit https:// beginnen.")
    if not p.hostname or p.username or p.password or p.query or p.fragment or p.path not in ("", "/"):
        raise PlexoraFehler("Bitte nur die Adresse von Plexora eintragen, z. B. https://app.plexora.eu")
    return f"{p.scheme}://{p.netloc}"


def adresse_laden(pfad: Path = PFAD) -> str:
    try:
        return adresse_pruefen(json.loads(Path(pfad).read_text(encoding="utf-8")).get("url", ""))
    except (OSError, ValueError, AttributeError, PlexoraFehler):
        return ""


def adresse_speichern(url: str, pfad: Path = PFAD) -> None:
    pfad = Path(pfad)
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(json.dumps({"url": adresse_pruefen(url)}, indent=1), encoding="utf-8")


# ---------- Token im Schlüsselbund ----------
def token_lesen(run=subprocess.run) -> str:
    try:
        r = run(["secret-tool", "lookup", "service", DIENST, "account", KONTO], capture_output=True, text=True, timeout=10)
        t = r.stdout.strip() if r.returncode == 0 else ""
        return t if TOKEN_RE.match(t) else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def token_speichern(token: str, run=subprocess.run) -> None:
    t = (token or "").strip()
    if not TOKEN_RE.match(t):
        raise PlexoraFehler("Das ist kein gültiges Token. Es beginnt mit „vdp_“ und kommt aus Plexora unter Telefon → Arbeitsplatz hinzufügen.")
    try:
        r = run(["secret-tool", "store", f"--label=Visual Death Phone · Plexora", "service", DIENST, "account", KONTO],
                input=t, capture_output=True, text=True, timeout=15)   # über stdin, nie als Argument (sonst in der Prozessliste sichtbar)
    except (OSError, subprocess.TimeoutExpired):
        raise PlexoraFehler("Der Schlüsselbund des Systems antwortet nicht.") from None
    if r.returncode != 0:
        raise PlexoraFehler("Das Token konnte nicht im Schlüsselbund gespeichert werden.")


def token_loeschen(run=subprocess.run) -> None:
    try:
        run(["secret-tool", "clear", "service", DIENST, "account", KONTO], capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        pass


# ---------- Anrufe ----------
def iso(zeit: float) -> str:
    return datetime.fromtimestamp(zeit, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def anruf_nach_plexora(zeile: dict) -> dict:
    """Aus einer Zeile der lokalen Anrufliste das Ereignis für Plexora. Die Kennung ist je Zeile fest, so wird eine Wiederholung dort nicht doppelt."""
    art, dauer, grund = zeile["art"], int(zeile.get("dauer") or 0), (zeile.get("grund") or "").lower()
    if art == "ausgehend":
        status = "angenommen" if dauer > 0 else ("besetzt" if "besetzt" in grund or "busy" in grund else "fehlgeschlagen")
    else:
        status = "angenommen" if art == "eingehend" else "verpasst"
    return {"id": f"vdp-{int(zeile['beginn'])}-{zeile['id']}", "richtung": "aus" if art == "ausgehend" else "ein", "nummer": zeile.get("nummer", ""),
            "status": status, "beginn": iso(zeile["beginn"]), "dauer": dauer, "leitung": zeile.get("leitung", ""), "agent": zeile.get("agent", "")}


class Plexora:
    def __init__(self, url: str, token: str, offnen=urllib.request.urlopen):
        self.url, self._token, self._offnen = adresse_pruefen(url), token, offnen

    @property
    def bereit(self) -> bool:
        return bool(self.url and self._token)

    def _anfrage(self, methode: str, pfad: str, daten: dict | None = None) -> dict:
        req = urllib.request.Request(self.url + pfad, method=methode, data=json.dumps(daten).encode() if daten is not None else None,
                                     headers={"Authorization": f"Bearer {self._token}", "Content-Type": "application/json", "User-Agent": "visual-death-phone"})
        try:
            with self._offnen(req, timeout=TIMEOUT) as r:
                return json.loads(r.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise PlexoraFehler("Plexora kennt dieses Token nicht (mehr). Bitte in Plexora unter Telefon ein neues anlegen.", 401) from None
            if e.code == 402 or e.code == 403:
                raise PlexoraFehler("Das Konto hat für das Telefon keine Berechtigung.", e.code) from None
            if e.code == 429:
                raise PlexoraFehler("Zu viele Anfragen, später wieder.", 429) from None
            raise PlexoraFehler(f"Plexora meldet einen Fehler ({e.code}).", e.code) from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise PlexoraFehler("Plexora ist nicht erreichbar.") from None
        except ValueError:
            raise PlexoraFehler("Plexora hat unerwartet geantwortet.") from None

    def kontakt(self, nummer: str) -> dict | None:
        """Treffer {contactId, name, firma, email, telefon, status, quelle} oder None."""
        if not nummer:
            return None
        return self._anfrage("GET", "/api/telefon/kontakt?" + urllib.parse.urlencode({"nummer": nummer})).get("kontakt")

    def melden(self, ereignis: dict) -> None:
        self._anfrage("POST", "/api/telefon/ereignis", ereignis)

    def pruefen(self) -> str:
        """Prüft Adresse und Token (fragt eine Nummer ab, die es nicht gibt). Wirft PlexoraFehler mit verständlicher Meldung."""
        self.kontakt("+4900000000000")
        return "Verbunden."


def aus_system(run=subprocess.run) -> "Plexora | None":
    """Client aus gespeicherter Adresse und Token; None, wenn eines fehlt."""
    url, token = adresse_laden(), token_lesen(run)
    return Plexora(url, token) if url and token else None
