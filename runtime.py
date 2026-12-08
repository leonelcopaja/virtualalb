import base64
import hmac
import json
import logging
import os
import re
import socket
import sqlite3
import subprocess
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import ProxyHandler, build_opener


ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'datos'
VM = '77a5cd8d-e774-4635-ae5b-7aa27c19a9cc'
VBOX = Path(r'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe')
HOST = '127.0.0.1'
WEB_PORT = 5000
GUAC = 'http://127.0.0.1:8080/guacamole/'
RDP_HOST = 'host.docker.internal'
RDP_PORT = 13389
FORWARD = f'lab-rdp,tcp,{HOST},{RDP_PORT},,3389'
OFF = {'poweroff', 'aborted', 'teleported'}
RDP_REQUEST = bytes.fromhex('030000130ee000000000000100080001000000')
GUAC_IMAGE = 'guacamole/guacamole:1.6.0'
LOCAL_HTTP = build_opener(ProxyHandler({}))
AES_COMMAND = r'''
$ErrorActionPreference = 'Stop'
$hex = [Console]::ReadLine()
[byte[]]$key = for ($i = 0; $i -lt $hex.Length; $i += 2) {
    [Convert]::ToByte($hex.Substring($i, 2), 16)
}
$payload = [Convert]::FromBase64String([Console]::ReadLine())
$aes = [System.Security.Cryptography.Aes]::Create()
try {
    $aes.Key = $key
    $aes.IV = New-Object byte[] 16
    $aes.Mode = 'CBC'
    $aes.Padding = 'PKCS7'
    $encryptor = $aes.CreateEncryptor()
    try { [Console]::WriteLine([Convert]::ToBase64String($encryptor.TransformFinalBlock($payload, 0, $payload.Length))) }
    finally { $encryptor.Dispose() }
} finally { $aes.Dispose() }
'''
SCHEMA = '''
CREATE TABLE IF NOT EXISTS usuarios (
    nombre TEXT PRIMARY KEY, rol TEXT NOT NULL, clave TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS accesos (
    id TEXT PRIMARY KEY, usuario TEXT NOT NULL REFERENCES usuarios(nombre),
    vence INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sesiones (
    id INTEGER PRIMARY KEY, usuario TEXT NOT NULL REFERENCES usuarios(nombre),
    acceso TEXT NOT NULL, inicio TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    fin TEXT, fase TEXT NOT NULL, detalle TEXT NOT NULL DEFAULT '',
    acceso_remoto_vence INTEGER NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX IF NOT EXISTS una_sesion ON sesiones ((1)) WHERE fin IS NULL;
'''


class LabError(Exception):
    pass


@contextmanager
def database(path):
    db = sqlite3.connect(path, timeout=5)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys = ON')
    try:
        with db:
            yield db
    finally:
        db.close()


def run(*command, timeout=15):
    try:
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                                encoding='utf-8', errors='replace', timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise LabError(f'No se pudo ejecutar {Path(command[0]).name}: {error}') from error
    if result.returncode:
        raise LabError((result.stderr.strip() or result.stdout.strip() or
                        f'Código de salida {result.returncode}')[:600])
    return result.stdout


def vbox(*args, timeout=15):
    return run(str(VBOX), *args, timeout=timeout)


def compose(*args, timeout=20):
    return run('docker', 'compose', '--project-name', 'laboratorios-universitarios',
               *args, timeout=timeout)


def guacamole_ready():
    try:
        with LOCAL_HTTP.open(GUAC, timeout=2) as response:
            return response.status == 200
    except OSError:
        return False


def rdp_ready():
    try:
        with socket.create_connection((HOST, RDP_PORT), timeout=2) as connection:
            connection.sendall(RDP_REQUEST)
            reply = connection.makefile('rb').read(11)
            return len(reply) >= 11 and reply[0] == 3 and reply[5] == 0xD0
    except OSError:
        return False


def verify_guacd():
    container = compose('ps', '--status', 'running', '-q', 'guacd').strip()
    if not re.fullmatch(r'[a-f0-9]{12,64}', container):
        raise LabError('Docker no encontró el contenedor guacd del proyecto.')
    packet = ''.join(f'\\x{byte:02x}' for byte in RDP_REQUEST)
    # The temporary probe shares guacd's network namespace and uses the cached web image.
    probe = (f'exec 3<>/dev/tcp/{RDP_HOST}/{RDP_PORT} && '
             f"printf '{packet}' >&3 && dd bs=1 count=11 <&3 2>/dev/null | od -An -tx1")
    try:
        reply = run('docker', 'run', '--rm', '--pull=never', '--network', f'container:{container}',
                    '--entrypoint', 'timeout', GUAC_IMAGE, '6', 'bash', '-c', probe, timeout=25)
    except LabError as error:
        raise LabError(f'guacd no pudo llegar a Ubuntu por RDP: {error}') from error
    fields = reply.split()
    if len(fields) != 11 or fields[0] != '03' or fields[5] != 'd0':
        raise LabError('guacd no recibió una respuesta RDP válida de Ubuntu.')


def vm_info():
    output = vbox('showvminfo', VM, '--machinereadable')
    return {key.strip('"'): value.strip('"\r') for key, _, value in
            (line.partition('=') for line in output.splitlines()) if key and value}


def configure_network():
    info = vm_info()
    if info.get('name') != 'Laboratorio01' or info.get('nic1') != 'nat':
        raise LabError('Se esperaba Laboratorio01 con el primer adaptador en NAT.')
    for key, value in info.items():
        if key.startswith('Forwarding') and value.split(',')[0] == 'lab-rdp':
            if value == FORWARD:
                return
            raise LabError('Ya existe una regla lab-rdp con otros valores. Revísala primero.')
    if info.get('VMState') != 'poweroff':
        raise LabError('Apaga Ubuntu desde su menú antes de agregar la regla NAT persistente.')
    vbox('modifyvm', VM, '--natpf1', FORWARD)
    if FORWARD not in vm_info().values():
        raise LabError('VirtualBox no confirmó la regla lab-rdp.')


def guac_url(key, session_id, expires):
    plain = json.dumps({
        'username': f'laboratorio-{session_id}', 'expires': expires,
        'connections': {'Laboratorio de Programación': {
            'protocol': 'rdp', 'parameters': {
                'hostname': RDP_HOST, 'port': str(RDP_PORT), 'security': 'tls',
                'cert-tofu': 'true', 'resize-method': 'display-update',
            },
        }},
    }, ensure_ascii=False).encode('utf-8')
    signed = hmac.digest(key, plain, 'sha256') + plain
    # Windows PowerShell uses .NET for AES, with both inputs sent through stdin.
    try:
        result = subprocess.run(
            ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', AES_COMMAND],
            input=key.hex() + '\n' +
            base64.b64encode(signed).decode('ascii') + '\n', text=True,
            capture_output=True, cwd=ROOT, timeout=10,
        )
        if result.returncode:
            raise ValueError('El proceso de cifrado devolvió un error.')
        token = result.stdout.strip()
        if not base64.b64decode(token, validate=True):
            raise ValueError('El cifrado devolvió un resultado vacío.')
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        raise LabError('No se pudo preparar el acceso a Guacamole.') from error
    return GUAC + '?' + urlencode({'data': token})


def wait_until(check, seconds, error):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check():
            return
        time.sleep(1.5)
    raise LabError(error)


class Lab:
    def __init__(self, path):
        self.path = path
        self.lock = threading.RLock()
        self.draining = False
        self.service_stopped = threading.Event()

    def active(self):
        with database(self.path) as db:
            return db.execute('SELECT * FROM sesiones WHERE fin IS NULL').fetchone()

    @staticmethod
    def owns(account, reservation):
        return reservation is not None and account['acceso'] == reservation['acceso']

    def state(self):
        return vm_info().get('VMState', 'desconocido')

    def update(self, reservation, phase, detail='', finish=False):
        with database(self.path) as db:
            db.execute('''UPDATE sesiones SET fase = ?, detalle = ?,
                          fin = CASE WHEN ? THEN CURRENT_TIMESTAMP ELSE NULL END
                          WHERE id = ? AND fin IS NULL''', (phase, detail, finish, reservation))

    def recover(self):
        with database(self.path) as db:
            db.execute('''UPDATE sesiones SET fase = 'error', detalle = ?
                          WHERE fin IS NULL AND fase IN ('iniciando', 'apagando')''',
                       ('El servidor se reinició. Finaliza la sesión para recuperar el laboratorio.',))

    def status(self, account):
        with self.lock:
            row = self.active()
            owner = self.owns(account, row)
            admin = account['rol'] == 'admin'
            phase = row['fase'] if row else ''
            controls = not self.draining
            try:
                vm = self.state()
            except LabError as error:
                return dict(estado='error', detalle=str(error), iniciar=False,
                            acceder=False, finalizar=False, salir=not owner)
            if row and not owner and not admin:
                return dict(estado='ocupado', detalle='Hay una sesión reservada.',
                            iniciar=False, acceder=False, finalizar=False, salir=True)
            if self.draining:
                state, detail = 'apagando', 'El servidor está finalizando el servicio.'
            elif phase in {'iniciando', 'apagando', 'error'}:
                state, detail = phase, row['detalle']
            elif row:
                state = 'disponible' if vm == 'running' and guacamole_ready() and rdp_ready() else 'error'
                detail = 'El escritorio remoto está disponible.' if state == 'disponible' else (
                    'Se perdió la conexión con el escritorio. Finaliza la sesión para recuperarlo.')
            elif vm in OFF:
                state, detail = 'apagado', 'Puedes iniciar una sesión.'
            elif vm == 'running':
                state, detail = 'ocupado', 'La máquina se inició fuera de la plataforma.'
            else:
                state, detail = 'error', f'Estado de VirtualBox: {vm}.'
            return dict(
                estado=state, detalle=detail, salir=not owner,
                iniciar=controls and not row and vm in OFF,
                acceder=controls and owner and state == 'disponible',
                finalizar=controls and phase not in {'iniciando', 'apagando'} and
                ((row is not None and (owner or admin)) or (admin and vm == 'running')),
            )

    def launch(self, account):
        with self.lock:
            if self.draining or self.active() or self.state() not in OFF:
                raise LabError('El laboratorio está ocupado o se está cerrando.')
            if not guacamole_ready():
                raise LabError('Guacamole no responde. Comprueba Docker Desktop.')
            with database(self.path) as db:
                cursor = db.execute('''INSERT INTO sesiones(usuario, acceso, fase, detalle)
                                       VALUES (?, ?, 'iniciando', ?)''',
                                    (account['nombre'], account['acceso'], 'Iniciando Ubuntu.'))
                reservation = cursor.lastrowid
            threading.Thread(target=self.boot, args=(reservation,), daemon=True).start()

    def remote_url(self, account, key):
        with self.lock:
            if not self.status(account)['acceder']:
                raise LabError('El escritorio no está disponible para esta sesión.')
            reservation = self.active()['id']
            expires = int(time.time() * 1000) + 30_000
            url = guac_url(key, reservation, expires)
            with database(self.path) as db:
                db.execute('''UPDATE sesiones SET acceso_remoto_vence = MAX(acceso_remoto_vence, ?)
                              WHERE id = ?''', (expires, reservation))
            return url

    def boot(self, reservation):
        try:
            vbox('startvm', VM, '--type', 'headless', timeout=30)
            wait_until(lambda: self.state() == 'running' and rdp_ready(), 150,
                       'Ubuntu no respondió por RDP. Comprueba xrdp en la máquina virtual.')
            verify_guacd()
            self.update(reservation, 'lista')
            logging.info('Sesión %s: respuesta RDP verificada en la red de guacd.', reservation)
        except LabError as error:
            self.update(reservation, 'error', str(error))

    def finish(self, account=None):
        with self.lock:
            row = self.active()
            if row and row['fase'] in {'iniciando', 'apagando'}:
                raise LabError('Espera a que termine la operación en curso.')
            if account is not None and (self.draining or
                    (account['rol'] != 'admin' and not self.owns(account, row))):
                raise LabError('Esta sesión pertenece a otro usuario.')
            if row:
                self.update(row['id'], 'apagando', 'Apagando Ubuntu de forma segura.')
            elif account is not None:
                with database(self.path) as db:
                    cursor = db.execute('''INSERT INTO sesiones(usuario, acceso, fase, detalle)
                                           VALUES (?, ?, 'apagando', ?)''',
                                        (account['nombre'], account['acceso'], 'Apagando Ubuntu.'))
                    row = {'id': cursor.lastrowid}
            if account is None:
                self.draining = True
            threading.Thread(target=self.shutdown,
                             args=(row['id'] if row else None, account is None), daemon=True).start()

    def shutdown(self, reservation, service):
        try:
            state = self.state()
            if state in {'stopping', 'saving'}:
                wait_until(lambda: self.state() in OFF, 75, 'La VM aún se está deteniendo.')
            elif state not in OFF:
                if state != 'running':
                    raise LabError(f'Apaga Ubuntu desde VirtualBox. Estado detectado: {state}.')
                vbox('controlvm', VM, 'acpipowerbutton')
                wait_until(lambda: self.state() in OFF, 75,
                           'Ubuntu no confirmó el apagado ACPI. Revisa el escritorio o VirtualBox.')
            if reservation is not None:
                # Prevent a signed URL from creating a new Guacamole token after the restart.
                expires = self.active()['acceso_remoto_vence']
                time.sleep(max(0, (expires - int(time.time() * 1000) + 1000) / 1000))
            if not service:
                # Invalidate Guacamole's existing browser tokens before opening the next reservation.
                compose('restart', '-t', '5', 'guacamole', timeout=35)
                wait_until(guacamole_ready, 50, 'Guacamole no volvió a responder tras el apagado.')
            if reservation is not None:
                self.update(reservation, 'finalizada', finish=True)
            if service:
                self.service_stopped.set()
        except LabError as error:
            if reservation is not None:
                self.update(reservation, 'error', str(error))
            logging.error('%s', error)
            if service:
                self.stop_error = str(error)
                self.draining = False


def key_settings():
    config = ROOT / '.env'
    rows = config.read_text(encoding='utf-8').splitlines() if config.exists() else []
    values = dict(line.split('=', 1) for line in rows if line and
                  not line.startswith('#') and '=' in line)
    for name, length in [('JSON_SECRET_KEY', 32), ('LAB_STOP_KEY', 64)]:
        if not re.fullmatch(rf'[a-f0-9]{{{length}}}', values.get(name, '')):
            raise LabError(f'Falta configurar {name}. Ejecuta iniciar.ps1.')
    if os.environ.get('JSON_SECRET_KEY') not in (None, values['JSON_SECRET_KEY']):
        raise LabError('JSON_SECRET_KEY no coincide con .env en esta consola.')
    return values
