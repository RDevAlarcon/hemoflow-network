// Only GET contracts. No clinical rules, training, HTML injection or model loading.
const app = document.querySelector('#intelligence-app');
const form = document.querySelector('#forecast-form');
const fmt = new Intl.NumberFormat('es-CL', {maximumFractionDigits: 2});
const precision = new Intl.NumberFormat('es-CL', {minimumFractionDigits: 4, maximumFractionDigits: 4});
const vocabulary = JSON.parse(document.querySelector('#presentation-vocabulary').textContent);
const label = value => vocabulary.labels[value] ?? value;
const displayDate = value => String(value).slice(0, 10).split('-').reverse().join('-');
const parametersText = parameters => Object.entries(parameters).map(([key, value]) =>
  `${vocabulary.parameters[key] ?? key}: ${value === null ? 'Sin límite' : (typeof value === 'number' ? fmt.format(value) : String(value))}`
).join(' · ') || 'Sin hiperparámetros ajustados';
const colors = ['#12283F', '#D64050', '#D97706'];
const node = (tag, text, parent) => {
  const result = document.createElement(tag);
  if (text !== undefined) result.textContent = String(text);
  if (parent) parent.append(result);
  return result;
};
const svgNode = (tag, attributes, parent, text) => {
  const element = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, String(value));
  if (text !== undefined) element.textContent = text;
  parent.append(element);
  return element;
};
async function get(path, parameters) {
  const url = new URL(path, window.location.origin);
  if (parameters) url.search = new URLSearchParams(parameters).toString();
  const response = await fetch(url, {cache: 'no-store', signal: AbortSignal.timeout(15000)});
  if (!response.ok) throw new Error(`Consulta no disponible (${response.status}).`);
  return response.json();
}
function bars(target, entries, title) {
  const container = document.querySelector(target);
  container.replaceChildren();
  container.classList.add('chart-container');
  const width = 1000, height = entries.length * 55 + 40;
  const svg = svgNode('svg', {viewBox: `0 0 ${width} ${height}`, role: 'img', 'aria-label': title}, container);
  const max = Math.max(1, ...entries.map(row => row.value));
  entries.forEach((row, index) => {
    const y = index * 55 + 8;
    svgNode('text', {x: 0, y: y + 17, 'font-size': 17, fill: '#12283F'}, svg, row.label);
    if (row.selected) svgNode('text', {x: 0, y: y + 36, 'font-size': 13, fill: '#126342'}, svg, 'Método seleccionado');
    svgNode('rect', {x: 300, y, width: row.value / max * 500, height: 25, rx: 3,
      fill: row.selected ? '#16845A' : '#12283F'}, svg);
    svgNode('text', {x: 830, y: y + 18, 'font-size': 17, fill: '#12283F'}, svg, precision.format(row.value));
  });
  svgNode('text', {x: 300, y: height - 5, 'font-size': 15, fill: '#586b7d'}, svg, 'Error absoluto medio · unidades por semana');
}
function lines(target, rows, series) {
  const container = document.querySelector(target);
  container.replaceChildren();
  if (!rows.length) { node('p', 'No hay observaciones en este período.', container); return; }
  container.classList.add('chart-container');
  const svg = svgNode('svg', {viewBox: '0 0 920 295', role: 'img', 'aria-label': series.map(s => s.label).join(' / ')}, container);
  svgNode('text', {x: 75, y: 20, 'font-size': 15, fill: '#586b7d'}, svg,
    target === '#prediction-chart' ? 'Unidades por horizonte de siete días' : 'Unidades por día');
  const maximum = Math.max(1, ...rows.flatMap(row => series.map(s => Number(row[s.key]))));
  [0, .5, 1].forEach(fraction => {
    const y = 230 - fraction * 180;
    svgNode('line', {x1: 75, x2: 890, y1: y, y2: y, stroke: '#e1e8ef'}, svg);
    svgNode('text', {x: 65, y: y + 5, 'text-anchor': 'end', 'font-size': 15, fill: '#586b7d'}, svg, fmt.format(maximum * fraction));
  });
  series.forEach((s, index) => {
    const points = rows.map((row, i) => `${75 + i / Math.max(1, rows.length - 1) * 815},${230 - Number(row[s.key]) / maximum * 180}`).join(' ');
    svgNode('polyline', {points, fill: 'none', stroke: colors[index], 'stroke-width': 2.5,
      'stroke-dasharray': ['', '9 5', '3 4'][index]}, svg);
  });
  svgNode('text', {x: 75, y: 267, 'font-size': 15, fill: '#586b7d'}, svg, displayDate(rows[0].date));
  svgNode('text', {x: 890, y: 267, 'font-size': 15, 'text-anchor': 'end', fill: '#586b7d'}, svg, displayDate(rows.at(-1).date));
  const legend = node('div', undefined, container);
  legend.className = 'chart-legend';
  series.forEach((s, index) => {
    const item = node('span', undefined, legend);
    const sample = node('span', undefined, item);
    sample.className = `legend-line legend-${index}`;
    sample.setAttribute('aria-hidden', 'true');
    node('span', s.label, item);
  });
}
let evaluation;
async function forecast() {
  const button = form.querySelector('button');
  button.disabled = true;
  const result = document.querySelector('#forecast-result');
  result.textContent = 'Consultando…';
  try {
    const parameters = Object.fromEntries(new FormData(form));
    const prediction = await get('/intelligence/forecast', parameters);
    result.textContent = prediction.status === 'ok'
      ? `${fmt.format(prediction.weekly_prediction)} unidades semanales · promedio de los últimos ${prediction.history_days} días · referencia ${displayDate(prediction.reference_date)}`
      : 'Datos insuficientes: se requieren 28 días consecutivos. No se imputó información.';
    const history = await get('/intelligence/dataset/summary', {
      institution_code: parameters.institution_code, blood_group: parameters.blood_group,
    });
    lines('#history-chart', history.history, [
      {key: 'units_requested', label: 'Solicitada'}, {key: 'units_fulfilled', label: 'Atendida'},
      {key: 'units_unfulfilled', label: 'No atendida'},
    ]);
    const points = evaluation.predictions.filter(r => r.institution_code === parameters.institution_code && r.blood_group === parameters.blood_group);
    lines('#prediction-chart', points, [{key: 'target', label: 'Demanda observada de siete días'},
      {key: 'prediction', label: 'Predicción congelada'}]);
  } catch (error) { result.textContent = error.message; }
  finally { button.disabled = false; }
}
form.addEventListener('submit', event => { event.preventDefault(); forecast(); });
try {
  const status = await get('/intelligence/status');
  document.querySelector('#intelligence-message').textContent = status.status === 'available'
    ? 'Datos experimentales disponibles para consulta.'
    : 'Información experimental no disponible. Revise los pasos de preparación.';
  if (status.status !== 'available') {
    for (const instruction of status.instructions) node('p', instruction, document.querySelector('#intelligence-instructions'));
  } else {
    const [models, results] = await Promise.all([get('/intelligence/models'), get('/intelligence/evaluation')]);
    evaluation = results;
    document.querySelector('#intelligence-content').hidden = false;
    const metrics = document.querySelector('#evaluation-metrics');
    for (const key of ['mae','rmse','wape','bias']) {
      node('p', `${label(key)}: ${precision.format(results.selected[key] * (key === 'wape' ? 100 : 1))}${key === 'wape' ? '%' : ''}`, metrics);
    }
    const orderedModels = [...models.candidates].sort((a, b) => a.mean_mae - b.mean_mae);
    bars('#model-chart', orderedModels.map(r => ({label: label(r.name), value: r.mean_mae,
      selected: r.name === models.selection.selected})), 'MAE de validación; verde: ganador');
    const table = node('table', undefined, document.querySelector('#model-details'));
    const heading = node('tr', undefined, node('thead', undefined, table));
    ['Método e identificador técnico','MAE ± desviación entre bloques','MAE por bloque temporal','Hiperparámetros seleccionados'].forEach(text => node('th', text, heading));
    const body = node('tbody', undefined, table);
    for (const model of orderedModels) {
      const row = node('tr', undefined, body);
      [`${label(model.name)} (${model.name})` + (model.name === models.selection.selected ? ' · seleccionado' : ''),
        `${precision.format(model.mean_mae)} ± ${precision.format(model.std_mae)}`,
        model.fold_mae.map(value => precision.format(value)).join(' / '),
        parametersText(model.best_parameters)].forEach(text => node('td', text, row));
    }
    bars('#group-chart', Object.entries(results.segments.blood_group).map(([group,r]) => ({label: group, value: r.selected.mae})), 'MAE test por grupo');
    await forecast();
  }
} catch (error) { document.querySelector('#intelligence-message').textContent = error.message; }
finally { app.setAttribute('aria-busy', 'false'); }
