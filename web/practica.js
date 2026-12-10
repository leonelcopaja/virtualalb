'use strict';

const byId = id => document.getElementById(id);
const simulator = byId('simulador');
const controls = byId('controles');
const result = byId('resultado');
const labId = new URLSearchParams(location.search).get('lab');

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function button(label, action, secondary = false) {
  const node = element('button', label, secondary ? 'secundario' : '');
  node.type = 'button';
  node.addEventListener('click', action);
  return node;
}

function showError(message) {
  byId('error-practica').textContent = message;
  byId('error-practica').hidden = false;
  byId('titulo-practica').textContent = 'Práctica no disponible';
}

function algorithms() {
  let numbers = [];
  let pass = 0;
  let position = 0;
  let comparisons = 0;
  let active = [];
  let finished = false;

  function draw() {
    const bars = element('div', undefined, 'barras');
    numbers.forEach((number, index) => {
      const bar = element('div', String(number), 'barra');
      bar.style.height = (2 + number * .75) + 'rem';
      if (active.includes(index)) bar.classList.add('activa');
      else if (finished || index >= numbers.length - pass) bar.classList.add('lista');
      bars.append(bar);
    });
    simulator.replaceChildren(element('h2', 'Ordenación por burbuja'), element('p',
      'Cada paso compara dos valores vecinos. Si están al revés, intercambia sus posiciones.'), bars);
  }

  function reset() {
    numbers = Array.from({length: 6}, () => 2 + Math.floor(Math.random() * 15));
    pass = 0;
    position = 0;
    comparisons = 0;
    active = [];
    finished = false;
    result.textContent = 'Lista nueva. Pulsa “Siguiente paso”.';
    draw();
  }

  function step() {
    if (finished) return;
    const left = numbers[position];
    const right = numbers[position + 1];
    active = [position, position + 1];
    comparisons += 1;
    if (left > right) {
      numbers[position] = right;
      numbers[position + 1] = left;
      result.textContent = left + ' > ' + right + ': se intercambian. Comparaciones: ' + comparisons + '.';
    } else {
      result.textContent = left + ' ≤ ' + right + ': permanecen. Comparaciones: ' + comparisons + '.';
    }
    position += 1;
    if (position >= numbers.length - pass - 1) {
      position = 0;
      pass += 1;
    }
    if (pass >= numbers.length - 1) {
      finished = true;
      active = [];
      result.textContent = '¡Ordenado! Se hicieron ' + comparisons + ' comparaciones.';
    }
    draw();
  }

  controls.replaceChildren(button('Siguiente paso', step), button('Generar otra lista', reset, true));
  reset();
}

const students = [
  {nombre: 'Ana', curso: 'Redes', nota: 18},
  {nombre: 'Bruno', curso: 'SQL', nota: 15},
  {nombre: 'Carla', curso: 'Redes', nota: 13},
  {nombre: 'Diego', curso: 'SQL', nota: 19},
];
const challenges = [
  {
    prompt: '¿Qué consulta muestra a todos los estudiantes?',
    choices: ['SELECT * FROM estudiantes;', 'DELETE FROM estudiantes;', 'SELECT * FROM cursos;'],
    answer: 0,
    explanation: 'SELECT * recupera todas las columnas y filas de la tabla estudiantes.',
    rows: students,
  },
  {
    prompt: '¿Qué consulta deja solo a quienes estudian Redes?',
    choices: ["SELECT * FROM estudiantes WHERE curso = 'Redes';", "SELECT * FROM estudiantes ORDER BY curso;", "SELECT * FROM estudiantes WHERE nota > 18;"],
    answer: 0,
    explanation: 'WHERE filtra las filas cuyo curso es Redes.',
    rows: students.filter(student => student.curso === 'Redes'),
  },
  {
    prompt: '¿Qué consulta ordena las notas de mayor a menor?',
    choices: ['SELECT * FROM estudiantes ORDER BY nota ASC;', 'SELECT * FROM estudiantes WHERE nota DESC;', 'SELECT * FROM estudiantes ORDER BY nota DESC;'],
    answer: 2,
    explanation: 'ORDER BY nota DESC organiza las filas por nota descendente.',
    rows: [...students].sort((a, b) => b.nota - a.nota),
  },
];

function sql() {
  let challengeIndex = 0;
  let answered = false;

  function table(rows) {
    const tableNode = element('table', undefined, 'tabla-ejemplo');
    const head = element('thead');
    const headerRow = element('tr');
    for (const label of ['nombre', 'curso', 'nota']) headerRow.append(element('th', label));
    head.append(headerRow);
    const body = element('tbody');
    for (const student of rows) {
      const row = element('tr');
      for (const value of [student.nombre, student.curso, student.nota]) row.append(element('td', String(value)));
      body.append(row);
    }
    tableNode.append(head, body);
    return tableNode;
  }

  function choose(index) {
    if (answered) return;
    const challenge = challenges[challengeIndex];
    if (index !== challenge.answer) {
      result.textContent = 'Esa consulta no responde al reto. Revisa SELECT, WHERE u ORDER BY e intenta otra vez.';
      return;
    }
    answered = true;
    result.textContent = '¡Correcto! ' + challenge.explanation;
    simulator.append(element('h3', 'Resultado de la consulta'), table(challenge.rows));
    controls.replaceChildren(button(challengeIndex === challenges.length - 1 ? 'Volver al primer reto' : 'Siguiente reto', () => {
      challengeIndex = (challengeIndex + 1) % challenges.length;
      render();
    }));
  }

  function render() {
    answered = false;
    const challenge = challenges[challengeIndex];
    simulator.replaceChildren(element('h2', 'Tabla de ejemplo: estudiantes'), table(students),
      element('h3', 'Reto ' + (challengeIndex + 1) + ' de ' + challenges.length), element('p', challenge.prompt));
    const options = element('div', undefined, 'opciones');
    challenge.choices.forEach((choice, index) => options.append(button(choice, () => choose(index), true)));
    controls.replaceChildren(options);
    result.textContent = 'Selecciona la consulta correcta. Los datos son de ejemplo.';
  }

  render();
}

function networks() {
  const routes = {
    'Servidor web': ['Tu equipo', 'Router local', 'Router universitario', 'Servidor web'],
    'Servidor de biblioteca': ['Tu equipo', 'Router local', 'Router universitario', 'Router biblioteca', 'Servidor de biblioteca'],
  };
  let destination = 'Servidor web';
  let hop = -1;

  function draw() {
    const path = routes[destination];
    const nodes = element('div', undefined, 'nodos');
    path.forEach((name, index) => nodes.append(element('div', name, 'nodo' + (index === hop ? ' activo' : ''))));
    simulator.replaceChildren(element('h2', 'Ruta hacia ' + destination), element('p',
      'Cada equipo intermedio representa un salto. Esta es una simulación conceptual; no envía tráfico real.'), nodes);
  }

  function next() {
    const path = routes[destination];
    if (hop >= path.length - 1) {
      result.textContent = 'El paquete ya llegó a ' + destination + '.';
      return;
    }
    hop += 1;
    result.textContent = hop === path.length - 1 ?
      'Paquete entregado a ' + destination + ' en ' + (path.length - 1) + ' saltos.' :
      'Salto ' + hop + ': ' + path[hop] + '.';
    draw();
  }

  const label = element('label', 'Destino');
  const select = element('select');
  for (const name of Object.keys(routes)) {
    const option = element('option', name);
    option.value = name;
    select.append(option);
  }
  select.addEventListener('change', () => {
    destination = select.value;
    hop = -1;
    result.textContent = 'Destino cambiado. Envía el paquete para ver su recorrido.';
    draw();
  });
  label.append(select);
  controls.replaceChildren(label, button('Enviar / siguiente salto', next),
    button('Reiniciar ruta', () => { hop = -1; result.textContent = 'Ruta reiniciada.'; draw(); }, true));
  result.textContent = 'Selecciona un destino y envía el paquete.';
  draw();
}

async function start() {
  if (!['algoritmos', 'sql', 'redes'].includes(labId)) {
    showError('Este recurso no está disponible en el navegador.');
    return;
  }
  try {
    const [session, catalog] = await Promise.all([fetch('/api/estado'), fetch('/api/catalogo')]);
    if (session.status === 401 || catalog.status === 401) {
      location.replace('/');
      return;
    }
    if (!session.ok || !catalog.ok) throw new Error('No se pudo cargar la práctica.');
    const item = (await catalog.json()).practicas.find(practice => practice.id === labId && practice.estado === 'disponible');
    if (!item) throw new Error('La práctica no está disponible.');
    byId('titulo-practica').textContent = item.nombre;
    document.title = item.nombre + ' · Laboratorios Virtuales';
    byId('objetivo-practica').textContent = item.objetivo;
    byId('actividad').hidden = false;
    ({algoritmos, sql, redes})[labId]();
  } catch (error) {
    showError(error.message);
  }
}

start();
