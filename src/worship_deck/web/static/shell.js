/* App shell (#284): wraps a page's <main> in the shared toolbar + sidebar. No build step.
   A page sets <body data-page="home|history|perf|setup|review" data-title="…"> and may
   provide #tb-extra (toolbar middle) and #tb-actions (toolbar buttons) — both are moved
   into the toolbar. The sidebar is the only way between screens. */
(function () {
  const NS = 'http://www.w3.org/2000/svg';
  window.icon = function (name, cls) {
    const s = document.createElementNS(NS, 'svg');
    s.setAttribute('class', 'icon' + (cls ? ' ' + cls : ''));
    s.setAttribute('aria-hidden', 'true');
    const u = document.createElementNS(NS, 'use');
    u.setAttribute('href', '/static/icons.svg?v=284#i-' + name);
    s.appendChild(u);
    return s;
  };
  // Button/label with a leading icon: el('btn primary', 'play', 'Assemble')
  window.withIcon = function (node, name, text) {
    node.textContent = '';
    node.append(window.icon(name), text);
    return node;
  };
  const body = document.body, page = body.dataset.page;
  const main = document.querySelector('main');
  const extra = document.getElementById('tb-extra');
  const actions = document.getElementById('tb-actions');

  const bar = document.createElement('header'); bar.className = 'toolbar';
  const logo = document.createElement('img'); logo.className = 'appicon';
  logo.src = '/static/favicon.svg'; logo.width = 28; logo.height = 28; logo.alt = '';
  const h1 = document.createElement('h1'); h1.id = 'tbTitle'; h1.textContent = body.dataset.title || '';
  bar.append(logo, h1);
  if (extra) { extra.hidden = false; bar.appendChild(extra); } else {
    const sp = document.createElement('div'); sp.className = 'spacer'; bar.appendChild(sp);
  }
  if (actions) bar.appendChild(actions);

  const side = document.createElement('nav'); side.id = 'side'; side.setAttribute('aria-label', '이동');
  const group = t => { const g = document.createElement('div'); g.className = 'sidegroup'; g.textContent = t; return g; };
  const item = (href, ic, text, key) => {
    const a = document.createElement('a'); a.className = 'sideitem' + (key === page ? ' sel' : '');
    a.href = href; a.append(window.icon(ic));
    const l = document.createElement('span'); l.className = 'lbl'; l.textContent = text; a.appendChild(l);
    return a;
  };
  const reviewBox = document.createElement('div'); reviewBox.id = 'side-review';
  side.append(group('이번 주'), item('/', 'clipboard', '준비물', 'home'),
              group('검토'), reviewBox,
              group('기타'), item('/history', 'clock', '지난 실행', 'history'),
              item('/perf', 'chart', '성능', 'perf'), item('/setup', 'settings', '설정', 'setup'));

  // Running version (git tag, e.g. v2026.11.29) at the foot of the sidebar.
  const ver = document.createElement('div'); ver.className = 'hint'; ver.id = 'side-version';
  ver.style.padding = '12px 8px 2px'; side.appendChild(ver);
  fetch('/health').then(r => r.json()).then(h => { ver.textContent = h.version || ''; }).catch(() => {});

  const layout = document.createElement('div'); layout.className = 'layout';
  main.before(bar, layout);
  layout.append(side, main);

  // 검토 on every screen but review itself: one row → the latest run (review fills its own).
  window.refreshSideReview = function () {
    if (page === 'review') return;
    fetch('/runs').then(r => r.json()).then(({runs}) => {
      reviewBox.textContent = '';
      const d = (runs || [])[0];
      if (!d) { const h = document.createElement('div'); h.className = 'hint';
                h.style.padding = '2px 8px'; h.textContent = '실행 없음'; reviewBox.appendChild(h); return; }
      const m = d.match(/^\d{4}-(\d{2})-(\d{2})$/);
      reviewBox.appendChild(item('/review/' + d, 'doc', (m ? Number(m[1]) + '월 ' + Number(m[2]) + '일' : d) + ' 검토', ''));
    }).catch(() => {});
  };
  window.refreshSideReview();

  // ⌘↑ / ⌘↓ step through the sidebar screens (review keeps its own: it steps through sections).
  if (page !== 'review') window.addEventListener('keydown', e => {
    if (!e.metaKey || e.altKey || e.ctrlKey || (e.key !== 'ArrowDown' && e.key !== 'ArrowUp')) return;
    if (e.target.closest('textarea, input, select')) return;
    const rows = [...side.querySelectorAll('a.sideitem')];
    const i = rows.findIndex(a => a.classList.contains('sel'));
    const next = rows[i + (e.key === 'ArrowDown' ? 1 : -1)];
    if (next) { e.preventDefault(); location.href = next.href; }
  });
})();
