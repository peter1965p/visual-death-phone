#!/bin/sh
# Richtet die Telefonanlage im Container ein (Ubuntu 24.04): sh installieren.sh [Anzahl Agenten]
# Die Kennwörter der Agenten werden hier erzeugt und in /root/zugang.txt (nur root) abgelegt, nie ausgegeben.
set -eu
HIER="$(cd "$(dirname "$0")" && pwd)"
N="${1:-3}"
export DEBIAN_FRONTEND=noninteractive
apt-get install -y -qq asterisk asterisk-moh-opsound-gsm asterisk-core-sounds-en-gsm >/dev/null
cp "$HIER/pjsip.conf" "$HIER/extensions.conf" "$HIER/queues.conf" /etc/asterisk/
umask 077
: > /root/zugang.txt
: > /etc/asterisk/pjsip_agenten.conf
i=1
while [ "$i" -le "$N" ]; do
  nr=$((100 + i))
  pw="$(head -c 18 /dev/urandom | base64 | tr -d '/+=' | cut -c1-20)"
  cat >> /etc/asterisk/pjsip_agenten.conf <<EOT
[$nr]
type=endpoint
context=intern
disallow=all
allow=alaw,ulaw
direct_media=no
rtp_symmetric=yes
force_rport=yes
rewrite_contact=yes
auth=$nr
aors=$nr
callerid=Agent $i <$nr>

[$nr]
type=auth
auth_type=userpass
username=$nr
password=$pw

[$nr]
type=aor
max_contacts=3
remove_existing=yes
EOT
  echo "$nr $pw" >> /root/zugang.txt
  i=$((i + 1))
done
chown asterisk:asterisk /etc/asterisk/*.conf
chmod 640 /etc/asterisk/pjsip_agenten.conf
systemctl enable --now asterisk >/dev/null 2>&1
systemctl restart asterisk
echo "Telefonanlage läuft, Agenten 101-$((100 + N)), Zugangsdaten in /root/zugang.txt"
