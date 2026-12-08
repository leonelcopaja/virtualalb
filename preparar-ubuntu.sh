#!/usr/bin/env bash
set -euo pipefail

if [[ $EUID != 0 ]]; then
    echo 'Ejecuta con sudo dentro de Ubuntu.' >&2
    exit 1
fi

if id estudiante >/dev/null 2>&1; then
    if [[ $(id -u estudiante) -lt 1000 ]] || id -nG estudiante | grep -Eq '(^| )(sudo|root|adm|wheel|docker|lxd|disk)( |$)'; then
        echo 'La cuenta estudiante existente tiene privilegios. Revisa la cuenta antes de continuar.' >&2
        exit 1
    fi
else
    adduser --gecos '' estudiante
fi

apt-get update
apt-get install -y --no-install-recommends xrdp xorgxrdp xfce4 xfce4-terminal dbus-x11
usermod -aG ssl-cert xrdp
getent group laboratorio-rdp >/dev/null || groupadd laboratorio-rdp
usermod -aG laboratorio-rdp estudiante

if [[ -e /home/estudiante/.xsession && ! -f /home/estudiante/.xsession.antes-lab ]] &&
   ! grep -qx 'exec startxfce4' /home/estudiante/.xsession; then
    cp -p -- /home/estudiante/.xsession /home/estudiante/.xsession.antes-lab
fi
runuser -u estudiante -- sh -c 'umask 077; printf "exec startxfce4\n" > "$HOME/.xsession"'

if [[ ! -f /etc/xrdp/sesman.ini.antes-lab ]]; then
    cp -p -- /etc/xrdp/sesman.ini /etc/xrdp/sesman.ini.antes-lab
fi
sed -i -E \
    -e 's/^[#; ]*AllowRootLogin=.*/AllowRootLogin=false/' \
    -e 's/^[#; ]*TerminalServerUsers=.*/TerminalServerUsers=laboratorio-rdp/' \
    -e 's/^[#; ]*AlwaysGroupCheck=.*/AlwaysGroupCheck=true/' \
    -e 's/^[#; ]*MaxSessions=.*/MaxSessions=1/' /etc/xrdp/sesman.ini
for setting in AllowRootLogin=false TerminalServerUsers=laboratorio-rdp AlwaysGroupCheck=true MaxSessions=1; do
    grep -Fxq "$setting" /etc/xrdp/sesman.ini || { echo "Falta $setting en sesman.ini" >&2; exit 1; }
done

systemctl enable --now xrdp
systemctl restart xrdp-sesman xrdp
systemctl is-active xrdp-sesman xrdp
echo 'xrdp activo. Guarda tu trabajo y apaga Ubuntu con sudo systemctl poweroff.'
