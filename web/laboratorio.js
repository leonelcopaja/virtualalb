'use strict';

const byId = id => document.getElementById(id);
const entry = byId('entrada');
const lab = byId('laboratorio');
const audit = byId('auditoria');
const login = byId('login');
let csrf = '';
let pending = false;
let loading = false;
let pollTimer = null;

function showMessage(text) {
  byId('mensaje').textContent = text;
  byId('mensaje').hidden = !text;
}

function localDate(value) {
  return value ? new Date(`${value.replace(' ', 'T')}Z`).toLocaleString('es-PE') : 'En curso';
}

function render(data) {
  entry.hidden = true;
  lab.hidden = false;
  audit.hidden = data.rol !== 'admin';
  byId('retry-public').hidden = true;
  showMessage('');
  byId('cuenta').textContent = data.rol === 'admin' ? 'Administrador' : 'Estudiante';
  byId('estado').textContent = data.estado;
  byId('estado').dataset.estado = data.estado;
  byId('detalle').textContent = data.detalle;
  byId('acceso-ayuda').hidden = !data.acceder;
  csrf = data.csrf;
  byId('form-token').value = csrf;
  for (const action of ['iniciar', 'acceder', 'finalizar', 'salir']) {
    byId(action).disabled = pending || !data[action];
  }
  if (data.rol === 'admin') {
    const rows = data.historial.map(record => {
      const row = document.createElement('tr');
      for (const value of [record.usuario, localDate(record.inicio), localDate(record.fin), record.fase]) {
        const cell = row.insertCell();
        cell.textContent = value;
      }
      return row;
    });
    byId('sesiones').replaceChildren(...rows);
    byId('sin-sesiones').hidden = rows.length > 0;
  }
}

function stopPolling() {
  if (pollTimer !== null) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
}

function startPolling() {
  if (pollTimer === null) pollTimer = setInterval(refresh, 3500);
}

async function refresh() {
  if (loading || pending) return;
  loading = true;
  try {
    const response = await fetch('/api/estado');
    if (response.status === 401) {
      stopPolling();
      entry.hidden = false;
      lab.hidden = true;
      audit.hidden = true;
      return;
    }
    if (!response.ok) throw new Error('No se pudo consultar el estado del laboratorio.');
    render(await response.json());
    startPolling();
  } catch (error) {
    stopPolling();
    entry.hidden = false;
    lab.hidden = true;
    audit.hidden = true;
    for (const id of ['iniciar', 'acceder', 'finalizar', 'salir']) byId(id).disabled = true;
    showMessage('No se pudo consultar el laboratorio. Comprueba el acceso por correo y vuelve a cargar la página.');
    byId('retry-public').hidden = false;
  } finally {
    loading = false;
  }
}

async function send(action, body) {
  if (pending) return;
  pending = true;
  let refreshAfter = true;
  showMessage('');
  for (const id of ['iniciar', 'acceder', 'finalizar', 'salir']) byId(id).disabled = true;
  login.querySelector('button').disabled = true;
  try {
    const response = await fetch(`/api/${action}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Lab-CSRF': csrf },
      body: JSON.stringify(body),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error);
    if (action === 'entrar') login.reset();
  } catch (error) {
    if (error instanceof TypeError) {
      refreshAfter = false;
      stopPolling();
      entry.hidden = false;
      lab.hidden = true;
      audit.hidden = true;
      byId('retry-public').hidden = false;
      showMessage('No se pudo comprobar el acceso público. Verifica el correo y vuelve a cargar la página.');
    } else {
      showMessage(error.message);
    }
  } finally {
    pending = false;
    login.querySelector('button').disabled = false;
    if (refreshAfter) await refresh();
  }
}

login.addEventListener('submit', event => {
  event.preventDefault();
  send('entrar', Object.fromEntries(new FormData(login)));
});

for (const button of document.querySelectorAll('[data-action]')) {
  button.addEventListener('click', () => send(button.dataset.action, {}));
}

byId('retry-public').addEventListener('click', () => window.location.reload());
window.addEventListener('focus', () => {
  if (pollTimer !== null) refresh();
});
refresh();
