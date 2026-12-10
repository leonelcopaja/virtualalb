# Laboratorios Virtuales Universitarios

Plataforma local con un catálogo de prácticas web y el laboratorio Ubuntu `Laboratorio01`. Windows ejecuta la plataforma, VirtualBox ejecuta Ubuntu y dos contenedores oficiales de Apache Guacamole entregan el escritorio en el navegador. La plataforma ocupa `127.0.0.1:5000`, Guacamole ocupa `127.0.0.1:8080` y el reenvío de VirtualBox usa `127.0.0.1:13389`. La base SQLite se crea en `datos/laboratorio.sqlite3` al configurar las dos cuentas.

## Catálogo y prácticas web

Después de iniciar sesión se puede buscar y filtrar el catálogo por materia, nivel, duración y modalidad. Cada ficha muestra objetivo, requisitos y pasos. `catalogo.py` contiene los metadatos y `GET /api/catalogo` los entrega únicamente a cuentas autenticadas. No se modificó el esquema SQLite: `runtime.py` continúa controlando una sola reserva para `Laboratorio01`.

Las prácticas **Algoritmos paso a paso**, **Consultas SQL guiadas** y **Rutas de una red** funcionan en el navegador sin reservar la máquina virtual. Algoritmos muestra una ordenación por burbuja; SQL es un cuestionario guiado con datos de ejemplo y no ejecuta consultas libres; Redes es una simulación conceptual y no envía paquetes reales. El recurso Jupyter aparece como **En preparación**: aún no se instala ni se ejecuta ningún contenedor de estudiantes.

Para añadir contenedores en otra fase se necesitarán aislamiento por sesión, límites de CPU/memoria, caducidad y cierre automático, además de reservas por recurso. No se debe exponer el socket de Docker ni montar carpetas sensibles del host.

## Primera puesta en marcha

1. Extrae el contenido del ZIP a `C:\Proyectos\LaboratoriosVirtuales`. `iniciar.ps1` debe quedar directamente dentro de esa carpeta.
2. Abre Docker Desktop y espera a que levante el motor Linux. Usa la sesión habitual de Windows que tiene registrada `Laboratorio01`.
3. En la ventana de `Laboratorio01`, abre **Dispositivos → Unidades ópticas → Seleccionar un archivo de disco**, elige `PreparacionUbuntu.iso` y abre el disco `LABUBUNTU` en el explorador de Ubuntu. Entra como `laboratorio` y ejecuta `sudo bash /media/laboratorio/LABUBUNTU/setup.sh` en la terminal. Si la unidad se montó en otra ruta, abre una terminal desde la propia carpeta del disco y ejecuta `sudo bash ./setup.sh`. Introduce en Ubuntu la contraseña administrativa cuando `sudo` la pida y elige una clave para la cuenta de Ubuntu `estudiante`. Guarda tu trabajo y apaga Ubuntu con `sudo systemctl poweroff`. Después puedes retirar la ISO de su unidad óptica.
4. Abre PowerShell en Windows y ejecuta los comandos siguientes. El primer arranque descarga las dos imágenes de Guacamole y solicita claves de al menos 12 caracteres para las cuentas web `administrador` y `estudiante`.

```powershell
Set-Location -LiteralPath 'C:\Proyectos\LaboratoriosVirtuales'
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\iniciar.ps1
```

Consulta la consola si PowerShell marca el archivo como descargado. Tras revisar el contenido, puedes quitar la marca de descarga de los dos scripts del proyecto con `Unblock-File -LiteralPath .\iniciar.ps1, .\detener.ps1` y repetir el comando. Conserva abierta la consola mientras usas la aplicación.

## Probar el flujo

1. Abre [la plataforma local](http://127.0.0.1:5000/) e inicia sesión como `estudiante` con la clave web.
2. Pulsa **Iniciar laboratorio**. El backend espera la respuesta RDP de Ubuntu desde Windows y desde la red de `guacd`.
3. Cuando aparezca **Disponible**, pulsa **Acceder al laboratorio**. Se abre Guacamole en otra pestaña. Si aparece una lista de conexiones, elige **Laboratorio de Programación**. En el inicio de sesión de xrdp selecciona **Xorg** y usa `estudiante` con la clave que creaste dentro de Ubuntu.
4. Abre el terminal Xfce y ejecuta `whoami` y `hostname`. Deben mostrar `estudiante` y el nombre del Ubuntu invitado.
5. Guarda tu trabajo, vuelve a la pestaña de la plataforma y pulsa **Finalizar sesión**. Espera **Apagado** y vuelve a iniciar el laboratorio para comprobar que la reserva se liberó.
6. Durante una sesión, abre la plataforma en una ventana privada, entra como `estudiante` y comprueba **Ocupado**. Usa la cuenta `administrador` para consultar el historial y recuperar una sesión cuando se perdió la pestaña original.

El inicio de sesión web autoriza el lanzamiento de Guacamole. xrdp solicita la contraseña de Ubuntu dentro del escritorio. La conexión queda limitada a esta máquina y Guacamole verifica el certificado xrdp con confianza en el primer uso.

## Detener todo

Desde otra PowerShell abierta en la carpeta del proyecto, ejecuta `powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\detener.ps1`. El script espera el apagado ACPI de Ubuntu y después cierra el servidor y los contenedores del proyecto. Si aparece un error de apagado, revisa la máquina y repite cuando VirtualBox confirme que quedó apagada.

## Diagnóstico

| Síntoma | Comprobación |
| --- | --- |
| `E_ACCESSDENIED` en VirtualBox | Desde la sesión habitual de Windows ejecuta `& 'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe' list vms`. Debe aparecer `Laboratorio01`. |
| Docker no encuentra su motor | Abre Docker Desktop y ejecuta `docker info --format '{{.OSType}}'`. Debe responder `linux`. |
| Ubuntu no responde por RDP | En Ubuntu comprueba `systemctl status xrdp xrdp-sesman` y `ss -ltn 'sport = :3389'`. En Windows prueba `python app.py comprobar-rdp` mientras la VM está encendida. |
| Windows responde y guacd no llega | Guarda el error del backend para revisar la ruta `host.docker.internal` con la versión instalada de Docker Desktop. El botón de escritorio queda bloqueado mientras falle la prueba. |
| Guacamole no aparece | Ejecuta `docker compose logs --tail 50 guacamole guacd` desde la carpeta del proyecto. Evita compartir secretos o enlaces de acceso. |

Consulta `PRUEBAS.md` para el alcance real de las pruebas y `CAMBIOS.md` para revertir la configuración.
