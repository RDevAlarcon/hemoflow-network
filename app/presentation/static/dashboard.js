const button = document.querySelector('#menu-toggle');
const sidebar = document.querySelector('#sidebar');
const mobile = window.matchMedia('(max-width: 760px)');
function syncNavigation() {
  const hidden = mobile.matches && !sidebar.classList.contains('is-open');
  sidebar.inert = hidden;
  sidebar.setAttribute('aria-hidden', String(hidden));
}
mobile.addEventListener('change', syncNavigation);
syncNavigation();
button?.addEventListener('click', () => {
  const expanded = button.getAttribute('aria-expanded') !== 'true';
  button.setAttribute('aria-expanded', String(expanded));
  sidebar.classList.toggle('is-open', expanded);
  button.setAttribute('aria-label', expanded ? 'Cerrar navegación' : 'Abrir navegación');
  syncNavigation();
  if (expanded) sidebar.querySelector('nav a')?.focus();
});
document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape') {
    sidebar?.classList.remove('is-open');
    button?.setAttribute('aria-expanded', 'false');
    button?.setAttribute('aria-label', 'Abrir navegación');
    syncNavigation();
    button?.focus();
  }
});
document.querySelector('form[method="get"]')?.addEventListener('submit', () => {
  document.querySelector('main')?.setAttribute('aria-busy', 'true');
  const submit = document.querySelector('button[type="submit"]');
  if (submit) submit.textContent = 'Consultando…';
});
async function connectionStatus() {
  const label = document.querySelector('#connection');
  try {
    const response = await fetch('/health', {cache: 'no-store', signal: AbortSignal.timeout(5000)});
    if (!response.ok || (await response.json()).status !== 'ok') throw new Error('offline');
    label.textContent = 'Sistema conectado';
    label.className = 'connection connected';
  } catch {
    label.textContent = 'Sistema no disponible';
    label.className = 'connection disconnected';
  }
}
connectionStatus();
setInterval(connectionStatus, 30000);
document.querySelectorAll('.demo-action-form').forEach(form => {
  form.addEventListener('submit', event => {
    const chosen = event.submitter;
    if (form.dataset.transferId && !window.confirm(`${chosen?.dataset.operationLabel || 'Confirmar operación'}: ${form.dataset.transferId}. Solo se modificará el entorno demostrativo.`)) {
      event.preventDefault();
      return;
    }
    if (chosen?.hasAttribute('formaction')) form.action = chosen.formAction;
    form.querySelectorAll('button[type="submit"]').forEach(button => { button.disabled = true; });
    if (chosen) chosen.textContent = 'Procesando operación…';
    form.setAttribute('aria-busy', 'true');
  });
});
document.querySelectorAll('form[action="/demo/actions/transfer-create"]').forEach(form => {
  const source = form.elements.namedItem('source');
  const destination = form.elements.namedItem('destination');
  const sync = () => {
    for (const option of destination.options) option.disabled = option.value === source.value;
    if (destination.value === source.value) destination.value = [...destination.options].find(option => !option.disabled)?.value || '';
  };
  source.addEventListener('change', sync);
  sync();
});
if (document.querySelector('#intelligence-app')) {
  import('./intelligence.js').catch(() => {
    document.querySelector('#intelligence-message').textContent = 'No se pudo cargar la vista experimental.';
    document.querySelector('#intelligence-app').setAttribute('aria-busy', 'false');
  });
}
