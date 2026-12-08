# Registro de pruebas

Validación realizada el 1 de diciembre de 2026 en Windows con Python 3.12.10 y Docker Compose 5.8.1.

| Prueba | Resultado |
| --- | --- |
| Sintaxis de Python, JavaScript y scripts PowerShell | Correcta. |
| `docker compose config --quiet` con una clave de prueba | Correcta. La validación usa la CLI de Compose sin levantar servicios. |
| Inicialización de SQLite y autenticación de ambos roles | Correcta en pruebas aisladas del servidor. Se verificó el hash scrypt, sesión web por cookie, validación de origen, CSRF, e historial de administrador. |
| Dos reservas simultáneas | Una solicitud obtuvo la reserva. La otra recibió conflicto y permaneció sin acceso. |
| Control de la VM desde el backend | Con adaptadores de prueba se comprobó la secuencia `startvm --type headless`, espera del servicio remoto, `controlvm acpipowerbutton`, invalidación de sesiones de Guacamole y liberación de la reserva. |
| Autorización para Guacamole | Se generó un token cifrado en PowerShell y se verificaron por separado la firma HMAC, los parámetros RDP y el vencimiento mediante Node.js. |
| Paquete de preparación de Ubuntu | Se leyó `PreparacionUbuntu.iso` y se cotejó su script con el archivo fuente. |
| Acceso efectivo de la sesión de trabajo | `VBoxManage --version` funcionó. `showvminfo` devolvió `E_ACCESSDENIED`, WSL devolvió acceso denegado, Docker no encontró la canalización de su motor Linux y una conexión TCP incluso a `127.0.0.1` devolvió `WinError 10013`. |
| Flujo completo en `Laboratorio01` | Pendiente en la sesión habitual de Windows. Incluye la instalación dentro de Ubuntu, conexión de `guacd` a xrdp, entrada en Xfce desde el navegador y apagado ACPI real. |

La sección «Probar el flujo» del `README.md` describe las comprobaciones pendientes. El script `iniciar.ps1` verifica el entorno antes de hacer cambios al proyecto.
