const $ = s => document.querySelector(s);
const el = (tag, text, ...kids) => { const e = document.createElement(tag); if (text) e.textContent = text; e.append(...kids); return e; };
const list = items => el('ul', '', ...items.map(i => el('li', i)));
let data;

const menuButton = $('.menu-toggle');
const mainNav = $('#mainNav');
menuButton.hidden = false;
document.body.classList.add('menu-enhanced');

function setMenuOpen(open) {
  mainNav.classList.toggle('is-open', open);
  menuButton.setAttribute('aria-expanded', String(open));
  menuButton.querySelector('.menu-label').textContent = open ? 'Close' : 'Menu';
}

menuButton.addEventListener('click', () => {
  setMenuOpen(menuButton.getAttribute('aria-expanded') !== 'true');
});
mainNav.addEventListener('click', event => {
  if (event.target.closest('a')) setMenuOpen(false);
});
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && menuButton.getAttribute('aria-expanded') === 'true') {
    setMenuOpen(false);
    menuButton.focus();
  }
});
window.addEventListener('resize', () => {
  if (window.innerWidth > 760) setMenuOpen(false);
});

function showLoadError(message) {
  const status = $('#siteStatus');
  status.textContent = message;
  status.className = 'site-status err';
}

function showLocalFileNotice() {
  const status = $('#siteStatus');
  const link = el('a', 'http://localhost:8080/');
  link.href = 'http://localhost:8080/';
  status.className = 'site-status';
  status.replaceChildren(
    document.createTextNode('Start RUN.bat, then open Nexora at '),
    link,
    document.createTextNode('. Do not open index.html directly.')
  );
  $('#tagline').textContent = 'Start the Nexora server';
  $('#when').textContent = 'Event details and registrations need the local server.';
  $('#countdown').textContent = 'Waiting for event data';
  $('#moduleResultCount').textContent = 'Start the local server to browse robotics modules.';
  $('#awardsNote').textContent = 'Event information loads when the local server is running.';
  const message = 'Start RUN.bat, then reload this page at http://localhost:8080/.';
  ['#moduleList', '#guideList', '#judgingList', '#workshopList', '#scheduleList', '#faqList']
    .forEach(selector => $(selector).replaceChildren(el('p', message)));
  document.querySelectorAll('form input, form select, form textarea, form button, #moduleSearch, #moduleLevel')
    .forEach(control => { control.disabled = true; });
}

async function load() {
  const response = await fetch('/api/content');
  if (!response.ok) throw new Error(`Event details could not be loaded (server returned ${response.status}).`);
  data = await response.json();
  if (!data.event || !Array.isArray(data.modules) || !Array.isArray(data.workshops)
      || !Array.isArray(data.schedule) || !Array.isArray(data.faqs)
      || !Array.isArray(data.eventGuide) || !Array.isArray(data.judging)
      || typeof data.awardsNote !== 'string') {
    throw new Error('Event details are incomplete. Please check content.json and restart the server.');
  }
  $('#siteStatus').textContent = '';
  $('#siteStatus').className = 'site-status';
  $('#tagline').textContent = data.event.tagline;
  $('#when').textContent = `${data.event.dates} · ${data.event.venue}`;
  $('#moduleCount').textContent = String(data.modules.length);
  $('#workshopCount').textContent = String(data.workshops.length);
  $('#eventDays').textContent = String(data.schedule.length);
  const levelSelect = $('#moduleLevel');
  const selectedLevel = levelSelect.value;
  const levels = [...new Set(data.modules.map(m => m.level))];
  levelSelect.replaceChildren(new Option('All levels', ''), ...levels.map(level => new Option(level, level)));
  if (levels.includes(selectedLevel)) levelSelect.value = selectedLevel;
  renderModules();
  fill('[name=module]', data.modules.map(m => [m.slug, m.name]));
  limit();
  tick();

  await new Promise(resolve => requestAnimationFrame(resolve));

  $('#guideList').replaceChildren(...data.eventGuide.map((item, index) =>
    el('article', '', el('small', `STEP ${String(index + 1).padStart(2, '0')}`), el('h3', item.title), el('p', item.description))));
  $('#judgingList').replaceChildren(...data.judging.map(item =>
    el('article', '', el('h3', item.title), el('p', item.description))));
  $('#awardsNote').textContent = data.awardsNote;
  $('#workshopList').replaceChildren(...data.workshops.map(w =>
    el('article', '', el('h3', w.title), el('small', `${w.level} · ${w.duration} · ${w.left} seats left`), el('p', w.description))));
  $('#scheduleList').replaceChildren(...data.schedule.map(d => el('article', '', el('h3', d.day), list(d.items))));
  $('#faqList').replaceChildren(...data.faqs.map(([q, a]) => el('details', '', el('summary', q), el('p', a))));
  fill('[name=workshop]', data.workshops.map(w => [w.slug, w.left ? w.title : `${w.title} (full)`, !w.left]));
}

function renderModules() {
  if (!data) return;
  const query = $('#moduleSearch').value.trim().toLowerCase();
  const level = $('#moduleLevel').value;
  const modules = data.modules.filter(m => {
    const text = [m.name, m.level, m.description, ...m.rules].join(' ').toLowerCase();
    return (!level || m.level === level) && (!query || text.includes(query));
  });
  $('#moduleResultCount').textContent = `Showing ${modules.length} of ${data.modules.length} modules`;
  $('#moduleEmpty').hidden = modules.length > 0;
  $('#moduleList').replaceChildren(...modules.map(m => {
    const b = el('a', 'Register'); b.href = '#register'; b.className = 'btn';
    b.onclick = () => { $('[name=module]').value = m.slug; limit(); };
    const rules = el('details', '', el('summary', 'View competition rules'), list(m.rules));
    rules.className = 'module-rules';
    return el('article', '', el('h3', m.name), el('small', `${m.level} · up to ${m.max_team} members`), el('p', m.description), rules, b);
  }));
}
function fill(sel, opts) {
  const s = $(sel), old = s.value;
  s.replaceChildren(...opts.map(([v, t, disabled]) => {
    const option = new Option(t, v);
    option.disabled = Boolean(disabled);
    return option;
  }));
  if (old) s.value = old;
}
function limit() {
  const m = data?.modules.find(m => m.slug === $('[name=module]').value);
  if (m) $('[name=size]').max = m.max_team;
}
function tick() {
  if (!data) return;
  const start = new Date(data.event.start).getTime();
  if (!Number.isFinite(start)) {
    $('#countdown').textContent = 'Event date to be announced';
    return;
  }
  const s = Math.max(0, Math.floor((start - Date.now()) / 1000));
  if (s === 0) {
    $('#countdown').textContent = 'The event is underway!';
    return;
  }
  const parts = { Days: s / 86400, Hours: s % 86400 / 3600, Minutes: s % 3600 / 60, Seconds: s % 60 };
  $('#countdown').replaceChildren(...Object.entries(parts).map(([k, v]) => el('div', '', el('b', String(Math.floor(v))), el('span', k))));
}
document.querySelectorAll('form').forEach(f => f.addEventListener('submit', async e => {
  e.preventDefault();
  const status = f.querySelector('.status'), btn = f.querySelector('button');
  btn.disabled = true;
  status.textContent = 'Sending...';
  status.className = 'status';
  try {
    const r = await fetch('/api/' + f.dataset.kind, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(Object.fromEntries(new FormData(f))) });
    const j = await r.json().catch(() => ({}));
    status.textContent = j.message || j.error;
    status.className = 'status ' + (r.ok ? 'ok' : 'err');
    if (r.ok) {
      f.reset();
      if (data) await load();
    }
  } catch (error) {
    status.textContent = 'Could not reach the server. Start the site with RUN.bat and try again.';
    status.className = 'status err';
    console.error('Form submission failed:', error);
  } finally {
    btn.disabled = false;
  }
}));
$('[name=module]').addEventListener('change', limit);
$('#moduleSearch').addEventListener('input', renderModules);
$('#moduleLevel').addEventListener('change', renderModules);
setInterval(tick, 1000);
if (location.protocol === 'file:') {
  showLocalFileNotice();
} else {
  load().catch(error => {
    showLoadError(`${error.message} Start RUN.bat and open http://localhost:8080/.`);
    $('#tagline').textContent = 'Welcome to Nexora';
    $('#countdown').textContent = 'Event information is temporarily unavailable.';
    console.error('Could not load event content:', error);
  });
}
