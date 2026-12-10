'use strict';

const byId = id => document.getElementById(id);
const login = byId('login');
let csrf = '';
let pending = false;
let loading = false;
let pollTimer = null;
let practices = [];
let selectedId = '';
let vmState = '';

function showMessage(message) {
  byId('mensaje').textContent = message;
  byId('mensaje').hidden = !message;
}

function stopPolling() {
  if (pollTimer !== null) clearInterval(pollTimer);
  pollTimer = null;
}

function showLogin() {
  stopPolling();
  byId('entrada').hidden = false;
  byId('contenido').hidden = true;
  byId('ficha').hidden = true;
  byId('catalogo').hidden = false;
  csrf = '';
  practices = [];
  selectedId = '';
  vmState = '';
}

function localDate(value) {
  return value ? new Date(value.replace(' ', 'T') + 'Z').toLocaleString('es-PE') : 'En curso';
}

function modeLabel(mode) {
  return {web: 'Navegador', maquina_virtual: 'Máquina virtual', contenedor: 'Contenedor'}[mode] || mode;
}

function stateLabel(practice) {
  if (practice.estado === 'preparacion') return 'En preparación';
  if (practice.id === 'ubuntu') return vmState === 'disponible' || vmState === 'apagado' ? 'Disponible' : vmState === 'ocupado' ? 'Ocupado' : 'No disponible';
  return 'Disponible';
}

function fillFilter(id, values) {
  const select = byId(id);
  select.length = 1;
  for (const value of [...new Set(values)].sort((a, b) => a.localeCompare(b, 'es'))) {
    const option = document.createElement('option');
    option.value = value;
    option.textContent = value;
    select.append(option);
  }
}

function filteredPractices() {
  const query = byId('buscar').value.trim().toLocaleLowerCase('es');
  const subject = byId('filtro-materia').value;
  const level = byId('filtro-nivel').value;
  const duration = Number(byId('filtro-duracion').value);
  const mode = byId('filtro-modalidad').value;
  return practices.filter(item =>
    (!query || (item.nombre + ' ' + item.materia + ' ' + item.resumen).toLocaleLowerCase('es').includes(query)) &&
    (!subject || item.materia === subject) && (!level || item.nivel === level) &&
    (!duration || item.duracion_min <= duration) && (!mode || item.modalidad === mode));
}

function renderCards() {
  const items = filteredPractices();
  const cards = items.map(item => {
    const card = document.createElement('article');
    card.className = 'tarjeta';
    const top = document.createElement('div');
    top.className = 'tarjeta-top';
    const mode = document.createElement('span');
    mode.className = 'modalidad';
    mode.textContent = modeLabel(item.modalidad);
    const badge = document.createElement('span');
    badge.className = 'insignia';
    badge.dataset.estado = item.estado === 'preparacion' ? 'preparacion' : item.id === 'ubuntu' ? vmState : 'disponible';
    badge.textContent = stateLabel(item);
    top.append(mode, badge);
    const title = document.createElement('h3');
    title.textContent = item.nombre;
    const description = document.createElement('p');
    description.textContent = item.resumen;
    const meta = document.createElement('p');
    meta.className = 'tarjeta-meta';
    meta.textContent = item.materia + ' · ' + item.nivel + ' · ' + item.duracion_min + ' min';
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'secundario';
    button.textContent = 'Ver práctica';
    button.addEventListener('click', () => showPractice(item.id));
    card.append(top, title, description, meta, button);
    return card;
  });
  byId('tarjetas').replaceChildren(...cards);
  byId('total-practicas').textContent = items.length + ' de ' + practices.length + ' prácticas';
  byId('sin-resultados').hidden = items.length > 0;
}

function showPractice(id) {
  const item = practices.find(practice => practice.id === id);
  if (!item) return;
  selectedId = id;
  byId('catalogo').hidden = true;
  byId('ficha').hidden = false;
  for (const key of ['nombre', 'resumen', 'objetivo', 'requisitos', 'materia', 'nivel']) {
    byId('ficha-' + key).textContent = item[key];
  }
  byId('ficha-duracion').textContent = item.duracion_min + ' min';
  byId('ficha-modalidad').textContent = modeLabel(item.modalidad);
  byId('ficha-guia').replaceChildren(...item.guia.map(step => {
    const li = document.createElement('li');
    li.textContent = step;
    return li;
  }));
  byId('laboratorio').hidden = id !== 'ubuntu';
  byId('ficha-preparacion').hidden = item.estado !== 'preparacion';
  const open = byId('abrir-practica');
  open.hidden = item.modalidad !== 'web' || item.estado !== 'disponible';
  if (!open.hidden) open.href = '/practica.html?lab=' + encodeURIComponent(item.id);
  byId('ficha').scrollIntoView({behavior: 'smooth', block: 'start'});
}

async function loadCatalog() {
  if (practices.length) return;
  const response = await fetch('/api/catalogo');
  if (!response.ok) throw new Error('No se pudo cargar el catálogo.');
  const data = await response.json();
  practices = data.practicas;
  fillFilter('filtro-materia', practices.map(item => item.materia));
  fillFilter('filtro-nivel', practices.map(item => item.nivel));
  renderCards();
}

function render(data) {
  byId('entrada').hidden = true;
  byId('contenido').hidden = false;
  byId('retry-public').hidden = true;
  showMessage('');
  byId('cuenta').textContent = data.rol === 'admin' ? 'Administrador' : 'Estudiante';
  byId('auditoria').hidden = data.rol !== 'admin';
  byId('estado').textContent = data.estado;
  byId('estado').dataset.estado = data.estado;
  byId('detalle').textContent = data.detalle;
  byId('acceso-ayuda').hidden = !data.acceder;
  csrf = data.csrf;
  byId('form-token').value = csrf;
  for (const action of ['iniciar', 'acceder', 'finalizar', 'salir']) {
    byId(action).disabled = pending || !data[action];
  }
  if (vmState !== data.estado) {
    vmState = data.estado;
    if (practices.length) renderCards();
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

async function refresh() {
  if (loading || pending) return;
  loading = true;
  try {
    const response = await fetch('/api/estado');
    if (response.status === 401) {
      showLogin();
      return;
    }
    if (!response.ok) throw new Error('No se pudo consultar el laboratorio.');
    const data = await response.json();
    render(data);
    await loadCatalog();
    if (pollTimer === null) pollTimer = setInterval(refresh, 3500);
  } catch (error) {
    showLogin();
    showMessage('No se pudo consultar la plataforma. Comprueba el acceso y vuelve a cargar la página.');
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
    const response = await fetch('/api/' + action, {
      method: 'POST',
      headers: {'Content-Type': 'application/json', 'X-Lab-CSRF': csrf},
      body: JSON.stringify(body),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'No se pudo realizar la acción.');
    if (action === 'entrar') login.reset();
  } catch (error) {
    if (error instanceof TypeError) {
      refreshAfter = false;
      showLogin();
      byId('retry-public').hidden = false;
      showMessage('No se pudo conectar con la plataforma. Comprueba el acceso y vuelve a cargar.');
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
for (const id of ['buscar', 'filtro-materia', 'filtro-nivel', 'filtro-duracion', 'filtro-modalidad']) {
  byId(id).addEventListener('input', renderCards);
}
byId('cerrar-ficha').addEventListener('click', () => {
  selectedId = '';
  byId('ficha').hidden = true;
  byId('catalogo').hidden = false;
  byId('catalogo').scrollIntoView({behavior: 'smooth', block: 'start'});
});
byId('retry-public').addEventListener('click', () => location.reload());
window.addEventListener('focus', () => { if (pollTimer !== null) refresh(); });
refresh();
