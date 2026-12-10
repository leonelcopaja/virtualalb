import argparse
import getpass
import hashlib
import hmac
import json
import logging
import secrets
import sqlite3
import sys
import threading
import time
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request
from catalogo import PRACTICAS

from runtime import (DATA, ROOT, HOST, WEB_PORT, SCHEMA, OFF, LOCAL_HTTP, Lab, LabError,
                     configure_network, database, key_settings, rdp_ready,
                     vm_info)


DB = DATA / 'laboratorio.sqlite3'
ORIGIN = f'http://{HOST}:{WEB_PORT}'
LOGIN_DURATION = 12 * 60 * 60
STATIC = {
    '/': ('index.html', 'text/html; charset=utf-8'),
    '/estilos.css': ('estilos.css', 'text/css; charset=utf-8'),
    '/laboratorio.js': ('laboratorio.js', 'text/javascript; charset=utf-8'),
    '/practica.html': ('practica.html', 'text/html; charset=utf-8'),
    '/practica.js': ('practica.js', 'text/javascript; charset=utf-8'),
}


def password_hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=32768, r=8, p=1, maxmem=64 << 20)


def initialize():
    DATA.mkdir(exist_ok=True)
    with database(DB) as db:
        db.executescript(SCHEMA)
        names = {row['nombre'] for row in db.execute('SELECT nombre FROM usuarios')}
        for name, role in [('administrador', 'admin'), ('estudiante', 'estudiante')]:
            if name in names:
                continue
            while True:
                password = getpass.getpass(f'Nueva clave de la plataforma para {name}: ')
                if 12 <= len(password) <= 256 and password == getpass.getpass('Repite la clave: '):
                    break
                print('La clave debe coincidir y tener al menos 12 caracteres.')
            salt = secrets.token_bytes(16)
            encoded = salt.hex() + ':' + password_hash(password, salt).hex()
            db.execute('INSERT INTO usuarios VALUES (?, ?, ?)', (name, role, encoded))


class WebHandler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    server_version = 'Laboratorio/1.0'
    sys_version = ''

    def log_message(self, fmt, *args):
        # El servidor no registra credenciales, URLs ni tokens de acceso.
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def respond(self, status, body=b'', mime='application/json; charset=utf-8', headers=()):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Referrer-Policy', 'same-origin')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy',
                         "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; "
                         'form-action \'self\' http://127.0.0.1:8080')
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def send_json(self, data, status=200, headers=()):
        self.respond(status, json.dumps(data, ensure_ascii=False).encode(), headers=headers)

    def account(self):
        try:
            cookie = SimpleCookie(self.headers.get('Cookie', '')).get('lab_login')
        except CookieError:
            return None
        if not cookie or len(cookie.value) != 43:
            return None
        with database(DB) as db:
            return db.execute('''SELECT usuarios.nombre, usuarios.rol, accesos.id AS acceso
                                 FROM accesos JOIN usuarios ON usuarios.nombre = accesos.usuario
                                 WHERE accesos.id = ? AND vence > ?''',
                              (cookie.value, int(time.time()))).fetchone()

    def form_token(self, account):
        return hmac.digest(self.server.csrf_key, account['acceso'].encode(), 'sha256').hex()

    def read_body(self):
        try:
            size = int(self.headers.get('Content-Length', '0'))
        except ValueError:
            raise LabError('Solicitud incorrecta.') from None
        if not 0 <= size <= 4096 or self.headers.get('Transfer-Encoding'):
            self.close_connection = True
            raise LabError('Solicitud demasiado grande.')
        return self.rfile.read(size)

    def verify_host(self):
        return self.headers.get('Host') == f'{HOST}:{WEB_PORT}'

    def do_GET(self):
        if not self.verify_host():
            self.send_json({'error': 'Abre la dirección local del proyecto.'}, 403)
            return
        path = urlsplit(self.path).path
        if path in STATIC:
            name, mime = STATIC[path]
            self.respond(200, (ROOT / 'web' / name).read_bytes(), mime)
            return
        if path not in ('/api/estado', '/api/catalogo'):
            self.send_json({'error': HTTPStatus.NOT_FOUND.phrase}, 404)
            return
        account = self.account()
        if account is None:
            self.send_json({'error': 'Inicia sesión.'}, 401)
            return
        if path == '/api/catalogo':
            self.send_json({'practicas': PRACTICAS})
            return
        result = self.server.lab.status(account)
        result.update(usuario=account['nombre'], rol=account['rol'], csrf=self.form_token(account))
        if account['rol'] == 'admin':
            with database(DB) as db:
                result['historial'] = [dict(row) for row in db.execute(
                    'SELECT usuario, inicio, fin, fase FROM sesiones ORDER BY id DESC LIMIT 10')]
        self.send_json(result)

    def do_POST(self):
        if not self.verify_host():
            self.send_json({'error': 'Destino incorrecto.'}, 403)
            return
        try:
            body = self.read_body()
            if self.path == '/interno/detener':
                self.service_stop()
                return
            form = self.path == '/api/acceder'
            same_origin_form = form and self.headers.get('Sec-Fetch-Site') == 'same-origin'
            if self.headers.get('Origin') != ORIGIN and not same_origin_form:
                self.send_json({'error': 'Origen incorrecto.'}, 403)
                return
            if self.path == '/api/entrar':
                credentials = json.loads(body)
                self.login(credentials.get('usuario', ''), credentials.get('clave', ''))
                return
            account = self.account()
            if account is None:
                self.send_json({'error': 'Inicia sesión.'}, 401)
                return
            csrf = (parse_qs(body.decode()).get('csrf', [''])[0] if form
                    else self.headers.get('X-Lab-CSRF', ''))
            if not hmac.compare_digest(csrf.encode(), self.form_token(account).encode()):
                self.send_json({'error': 'Actualiza la página.'}, 403)
                return
            self.perform(account)
        except (ValueError, AttributeError):
            self.send_json({'error': 'Solicitud incorrecta.'}, 400)
        except (LabError, sqlite3.IntegrityError) as error:
            message = str(error) if isinstance(error, LabError) else 'El laboratorio ya está reservado.'
            self.send_json({'error': message}, 409)

    def login(self, name, password):
        current = self.account()
        if current:
            raise LabError('Ya hay una cuenta conectada en este navegador.')
        with self.server.login_lock:
            now = time.monotonic()
            if now < self.server.retry_login_at:
                self.send_json({'error': 'Espera un segundo antes de volver a intentarlo.'}, 429)
                return
            if not isinstance(name, str) or not isinstance(password, str) or len(password) > 256:
                self.send_json({'error': 'Usuario o clave incorrectos.'}, 401)
                return
            with database(DB) as db:
                user = db.execute('SELECT clave FROM usuarios WHERE nombre = ?', (name,)).fetchone()
                salt, expected = user['clave'].split(':') if user else ('00' * 16, '00' * 64)
                if not hmac.compare_digest(password_hash(password, bytes.fromhex(salt)).hex(),
                                           expected) or user is None:
                    self.server.retry_login_at = time.monotonic() + 1
                    self.send_json({'error': 'Usuario o clave incorrectos.'}, 401)
                    return
                access = secrets.token_urlsafe(32)
                clock = int(time.time())
                db.execute('DELETE FROM accesos WHERE vence <= ?', (clock,))
                db.execute('INSERT INTO accesos VALUES (?, ?, ?)', (access, name, clock + LOGIN_DURATION))
        self.send_json({'ok': True}, headers=(
            ('Set-Cookie', f'lab_login={access}; Path=/api; HttpOnly; SameSite=Strict'),))

    def perform(self, account):
        lab = self.server.lab
        if self.path == '/api/iniciar':
            lab.launch(account)
        elif self.path == '/api/finalizar':
            lab.finish(account)
        elif self.path == '/api/salir':
            with lab.lock:
                if lab.owns(account, lab.active()):
                    raise LabError('Finaliza el laboratorio antes de cerrar sesión.')
                with database(DB) as db:
                    db.execute('DELETE FROM accesos WHERE id = ?', (account['acceso'],))
            self.send_json({'ok': True}, headers=(
                ('Set-Cookie', 'lab_login=; Path=/api; Max-Age=0; HttpOnly; SameSite=Strict'),))
            return
        elif self.path == '/api/acceder':
            url = lab.remote_url(account, self.server.guacamole_key)
            self.respond(303, headers=(('Location', url),))
            return
        else:
            self.send_json({'error': HTTPStatus.NOT_FOUND.phrase}, 404)
            return
        self.send_json({'ok': True})

    def service_stop(self):
        key = self.headers.get('X-Lab-Stop', '').encode()
        if not hmac.compare_digest(key, self.server.stop_key.encode()):
            self.send_json({'error': 'Acceso restringido.'}, 403)
            return
        lab = self.server.lab
        with lab.lock:
            if not lab.draining and not hasattr(lab, 'stop_error'):
                lab.finish()
            self.send_json({'deteniendo': lab.draining, 'error': getattr(lab, 'stop_error', '')})
            if hasattr(lab, 'stop_error'):
                del lab.stop_error


def serve(settings):
    lab = Lab(DB)
    with ThreadingHTTPServer((HOST, WEB_PORT), WebHandler) as server:
        server.lab = lab
        server.guacamole_key = bytes.fromhex(settings['JSON_SECRET_KEY'])
        server.csrf_key = secrets.token_bytes(32)
        server.stop_key = settings['LAB_STOP_KEY']
        server.login_lock = threading.Lock()
        server.retry_login_at = 0
        lab.recover()

        def wait_for_stop():
            lab.service_stopped.wait()
            server.shutdown()

        threading.Thread(target=wait_for_stop, daemon=True).start()
        print(f'Plataforma disponible en {ORIGIN}', flush=True)
        server.serve_forever()


def request_stop(settings):
    request = Request(f'{ORIGIN}/interno/detener', data=b'', method='POST', headers={
        'X-Lab-Stop': settings['LAB_STOP_KEY'],
    })
    started = False
    end = time.monotonic() + 135
    while time.monotonic() < end:
        try:
            with LOCAL_HTTP.open(request, timeout=8) as response:
                result = json.load(response)
                if result['error']:
                    raise LabError(result['error'])
                started = True
        except HTTPError as error:
            raise LabError(json.load(error).get('error', 'El servicio no se pudo detener.')) from error
        except URLError as error:
            if isinstance(error.reason, ConnectionRefusedError) and vm_info().get('VMState') in OFF:
                return
            if not started:
                raise LabError('No se encontró la plataforma y VirtualBox no confirmó el apagado.') from error
        time.sleep(1)
    raise LabError('El servidor no confirmó el cierre dentro del tiempo previsto.')


def main():
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    parser = argparse.ArgumentParser()
    parser.add_argument('accion', choices=['verificar', 'configurar-red', 'usuarios', 'servir',
                                           'detener', 'comprobar-rdp'])
    action = parser.parse_args().accion
    if action == 'verificar':
        info = vm_info()
        print(f"{info.get('name')} | {info.get('VMState')} | {info.get('memory')} MiB | {info.get('cpus')} CPU")
    elif action == 'configurar-red':
        configure_network()
    elif action == 'usuarios':
        initialize()
    elif action == 'servir':
        serve(key_settings())
    elif action == 'detener':
        request_stop(key_settings())
    elif action == 'comprobar-rdp':
        if not rdp_ready():
            raise LabError('Windows no recibió una respuesta RDP de Ubuntu.')
        print('Ubuntu respondió al saludo RDP desde Windows.')


if __name__ == '__main__':
    try:
        main()
    except (LabError, OSError) as error:
        logging.error('%s', error)
        sys.exit(1)
