# Cambios y reversión

| Componente | Cambio al ejecutar la preparación | Cómo revertir |
| --- | --- | --- |
| VirtualBox | Regla `lab-rdp` en el adaptador NAT 1 de `Laboratorio01`, de `127.0.0.1:13389` a TCP `3389` de Ubuntu. | Con Ubuntu apagado, ejecuta `& 'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe' modifyvm Laboratorio01 --natpf1 delete lab-rdp`. |
| Docker Desktop | Contenedores `guacamole` y `guacd` y red del proyecto `laboratorios-universitarios`. | Ejecuta `docker compose --project-name laboratorios-universitarios down` desde la carpeta del proyecto, si la máquina ya fue apagada. |
| Ubuntu | Instalación de `xrdp`, `xorgxrdp`, Xfce, el terminal Xfce y `dbus-x11`. Se configura el grupo `laboratorio-rdp`, el usuario `estudiante` y su `.xsession`. Se guarda una copia inicial de `sesman.ini`. | Para desactivar el acceso usa `sudo systemctl disable --now xrdp`. Para recuperar la configuración, copia `/etc/xrdp/sesman.ini.antes-lab` sobre `/etc/xrdp/sesman.ini`. Si existe una copia `/home/estudiante/.xsession.antes-lab`, restáurala como `.xsession`. Si quieres conservar la cuenta pero quitar su acceso RDP, usa `sudo gpasswd -d estudiante laboratorio-rdp`. Conserva el directorio personal para retener el trabajo. |
| Plataforma Windows | Cuentas con hash scrypt, registro en `datos/laboratorio.sqlite3` y claves generadas en `.env`. | Ejecuta `detener.ps1`. Conserva la base si necesitas el historial. `.env` es privado y se vuelve a generar si se elimina manualmente. |
