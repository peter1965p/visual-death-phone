"""Farben wie im Cockpit und in HomeNet (dunkel und hell)."""
PALETTEN = {
    "dunkel": dict(bg="#1a1c22", seite="#1c1e24", karte="#252833", rand="#383b47", text="#e7e8ec", dim="#9a9eab",
                   blau="#5aa0e6", orange="#f5a623", neon="#39ff14", ok="#3ecf8e", fehler="#f0716a", aktiv="#2c303b",
                   feld="#1d1f26", okbg="#1c3b30", auf_orange="#1a1c22", logo="logo-hell.png"),
    "hell": dict(bg="#f4f5f7", seite="#ebedf1", karte="#ffffff", rand="#d5d8df", text="#1f2229", dim="#5f6470",
                 blau="#1f5fa8", orange="#b86e00", neon="#1a8a00", ok="#116b43", fehler="#b3261e", aktiv="#dcdfe6",
                 feld="#f7f8fa", okbg="#d9f2e5", auf_orange="#ffffff", logo="logo.png"),
}


def stil(p: dict) -> str:
    return f"""
* {{ font-family: "Noto Sans", sans-serif; font-size: 13px; color: {p['text']}; }}
QWidget#wurzel, QWidget#haupt {{ background: {p['bg']}; }}
QFrame#seite {{ background: {p['seite']}; border-right: 1px solid {p['rand']}; }}
QPushButton#nav {{ text-align: left; padding: 8px 14px; border: none; border-radius: 8px; background: transparent; }}
QPushButton#nav:hover, QPushButton#nav:checked {{ background: {p['aktiv']}; }}
QPushButton#nav:checked {{ color: {p['orange']}; font-weight: 600; }}
QFrame#stat {{ background: {p['karte']}; border: 1px solid {p['rand']}; border-left: 4px solid {p['orange']}; border-radius: 12px; }}
QFrame#karte {{ background: {p['karte']}; border: 1px solid {p['rand']}; border-radius: 12px; }}
QLabel#h1 {{ font-size: 22px; font-weight: 700; }}
QLabel#h2 {{ font-size: 13px; font-weight: 700; color: {p['orange']}; }}
QLabel#dim {{ color: {p['dim']}; }}
QLabel#gross {{ font-size: 24px; font-weight: 700; }}
QLabel#zeit {{ font-size: 40px; font-weight: 700; font-family: "Noto Sans Mono", monospace; }}
QLabel#marke {{ border-radius: 10px; padding: 3px 10px; font-weight: 600; background: {p['aktiv']}; }}
QLabel#zahl {{ font-size: 30px; font-weight: 700; color: {p['blau']}; }}
QPushButton {{ padding: 8px 16px; border: 1px solid {p['rand']}; border-radius: 8px; background: transparent; }}
QPushButton:hover {{ background: {p['aktiv']}; }}
QPushButton:disabled {{ color: {p['dim']}; border-color: {p['rand']}; background: transparent; }}
QPushButton#annehmen:disabled, QPushButton#auflegen:disabled {{ background: transparent; color: {p['dim']}; border-color: {p['rand']}; font-weight: 400; }}
QPushButton#primaer {{ background: {p['orange']}; color: {p['auf_orange']}; border-color: {p['orange']}; font-weight: 700; }}
QPushButton#annehmen {{ background: {p['ok']}; color: {p['auf_orange']}; border-color: {p['ok']}; font-weight: 700; }}
QPushButton#auflegen {{ background: {p['fehler']}; color: {p['auf_orange']}; border-color: {p['fehler']}; font-weight: 700; }}
QPushButton#bereit {{ border-color: {p['ok']}; color: {p['ok']}; font-weight: 700; }}
QPushButton#bereit:checked {{ background: {p['ok']}; color: {p['auf_orange']}; }}
QPushButton#pause {{ border-color: {p['orange']}; color: {p['orange']}; font-weight: 700; }}
QPushButton#pause:checked {{ background: {p['orange']}; color: {p['auf_orange']}; }}
QPushButton#taste {{ padding: 6px 0; font-size: 16px; font-weight: 600; }}
QPushButton#taste[an="true"], QPushButton#taste:pressed {{ background: {p['ok']}; color: {p['auf_orange']}; border-color: {p['ok']}; }}
QLineEdit#wahl {{ font-size: 15px; padding: 6px 12px; }}
QLineEdit, QTextEdit {{ background: {p['feld']}; border: 1px solid {p['rand']}; border-radius: 8px; padding: 7px 10px; }}
QLineEdit:focus, QTextEdit:focus {{ border-color: {p['blau']}; }}
QComboBox#leitung, QComboBox#geraet {{ background: {p['feld']}; border: 1px solid {p['rand']}; border-radius: 8px; padding: 4px 10px; min-width: 230px; }}
QComboBox#leitung::drop-down, QComboBox#geraet::drop-down {{ border: none; width: 22px; }}
QComboBox#leitung QAbstractItemView, QComboBox#geraet QAbstractItemView {{ background: {p['karte']}; border: 1px solid {p['rand']}; selection-background-color: {p['aktiv']}; selection-color: {p['orange']}; outline: none; }}
QComboBox#geraet {{ min-width: 0; }}
QComboBox#geraet:disabled, QCheckBox:disabled {{ color: {p['dim']}; }}
QSlider::groove:horizontal {{ height: 4px; background: {p['rand']}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {p['blau']}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {p['orange']}; width: 14px; height: 14px; margin: -6px 0; border-radius: 7px; }}
QProgressBar {{ background: {p['feld']}; border: 1px solid {p['rand']}; border-radius: 6px; height: 10px; }}
QProgressBar::chunk {{ background: {p['neon']}; border-radius: 5px; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {p['rand']}; border-radius: 4px; background: {p['feld']}; }}
QCheckBox::indicator:checked {{ background: {p['orange']}; border-color: {p['orange']}; }}
QScrollArea {{ background: transparent; }}
QTableWidget {{ background: {p['karte']}; border: 1px solid {p['rand']}; border-radius: 12px; gridline-color: {p['rand']}; }}
QHeaderView::section {{ background: {p['karte']}; color: {p['dim']}; border: none; border-bottom: 1px solid {p['rand']}; padding: 6px; }}
QTableWidget::item {{ padding: 4px 8px; }}
"""
