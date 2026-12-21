#!/bin/sh
# Legt den Starter „Visual Death Phone Agent“ ins Anwendungsmenü (nur für diesen Benutzer).
set -eu
ORT="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "$HOME/.local/share/applications" "$HOME/.local/share/icons/hicolor/256x256/apps"
cp "$ORT/vdphone/assets/icon.png" "$HOME/.local/share/icons/hicolor/256x256/apps/visual-death-phone.png"
cat > "$HOME/.local/share/applications/visual-death-phone.desktop" <<EOT
[Desktop Entry]
Type=Application
Name=Visual Death Phone Agent
GenericName=Telefon-Arbeitsplatz
Comment=Arbeitsplatz für Call-Center-Agenten
Exec=sh -c 'cd "$ORT" && exec python3 -m vdphone'
Icon=$HOME/.local/share/icons/hicolor/256x256/apps/visual-death-phone.png
Terminal=false
Categories=Network;Telephony;
StartupWMClass=visual-death-phone
EOT
echo "Starter eingerichtet."
