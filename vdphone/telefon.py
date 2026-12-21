"""Qt-Hülle um den Telefonmotor: Ereignisse kommen als Signal im Oberflächen-Thread an, das Starten blockiert die Oberfläche nicht."""
import threading

from PySide6.QtCore import QObject, Signal

from . import engine


class Telefon(QObject):
    ereignis = Signal(dict)

    def __init__(self, konten: list[engine.Leitung], parent=None, **kw):
        super().__init__(parent)
        self.konten = konten
        self._kw = kw
        self.motor = engine.Motor(konten, lambda e: self.ereignis.emit(e), **kw)

    def start(self) -> None:
        def los():
            try:
                self.motor.start()
            except Exception as e:  # noqa: BLE001 – Fehler als Ereignis an die Oberfläche
                self.ereignis.emit({"art": "fehler", "text": str(e)})
        threading.Thread(target=los, daemon=True).start()

    def stop(self) -> None:
        self.motor.stop()

    def neustart(self, audio: dict) -> None:
        """Telefonmotor mit neuen Audio-Einstellungen starten (nur ohne laufendes Gespräch aufrufen)."""
        self.motor.stop()
        self._kw = dict(self._kw, audio=audio)
        self.motor = engine.Motor(self.konten, lambda e: self.ereignis.emit(e), **self._kw)
        self.start()

    def waehlen(self, nummer: str, leitung_index: int = 0) -> None:
        l = self.konten[leitung_index] if 0 <= leitung_index < len(self.konten) else None
        self.motor.waehlen(nummer, l)

    def annehmen(self): self.motor.annehmen()
    def auflegen(self): self.motor.auflegen()
    def halten(self): self.motor.halten()
    def fortsetzen(self): self.motor.fortsetzen()
    def stumm(self): self.motor.stumm()
    def weiterleiten(self, nummer: str): self.motor.weiterleiten(nummer)
