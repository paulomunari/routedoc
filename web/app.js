/* RouteDoc: interface */
const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const md = s => esc(s).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').replace(/`([^`]+)`/g, '<code>$1</code>');
const LS = { get: (k, d) => { try { return JSON.parse(localStorage.getItem('rd.' + k)) ?? d } catch { return d } }, set: (k, v) => { try { localStorage.setItem('rd.' + k, JSON.stringify(v)) } catch { } } };
const USED = (() => { try { return Object.keys(localStorage).some(k => k.startsWith('rd.')) } catch { return false } })(); // já usava? lido antes de gravar qualquer coisa
const toast = t => { const e = $('#toast'); e.textContent = t; e.style.display = 'block'; clearTimeout(e._t); e._t = setTimeout(() => e.style.display = 'none', 2800) };
const SEV = { alta: 'Alta', media: 'Média', baixa: 'Baixa' }, SEVN = { alta: 0, media: 1, baixa: 2 };
const STATUS = { alta: '#dc3c3d', media: '#f18a59', baixa: '#7d8aa8' };
const vscode = (abs, line) => abs ? `vscode://file/${abs.replace(/\\/g, '/')}:${line || 1}` : null;
const loc = (file, line, abs) => vscode(abs, line) ? `<a href="${vscode(abs, line)}" title="Abrir no VS Code" class="mono small">${esc(file)}:${line || ''}</a>` : `<span class="mono small dim">${esc(file)}</span>`;
const J = s => esc(JSON.stringify(s));

const QP = new URLSearchParams(location.search); if (QP.get('p')) LS.set('pid', QP.get('p')); if (QP.get('theme')) LS.set('theme', QP.get('theme')); if (QP.get('lang')) LS.set('lang', QP.get('lang')); const NOTIPS = QP.get('tips') === '0';
let PROJECTS = [], PID = LS.get('pid', null), DATA = null, VIEW = LS.get('view', 'dash'), CUR = null, RTAB = 'overview', CTAB = 'req', LAST = {}, AI = {};
let SEL = { table: null, type: null, rule: null }, ISSUES = [], GRAPH = null, FULL = null;
const api = (path, opt) => fetch(path + (path.includes('?') ? '&' : '?') + 'p=' + encodeURIComponent(PID || ''), opt);

/* ---------- tooltip ---------- */
const tip = $('#tip');
function showTip(html, e) { tip.innerHTML = html; tip.style.display = 'block'; const x = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8), y = Math.min(e.clientY + 14, innerHeight - tip.offsetHeight - 8); tip.style.left = x + 'px'; tip.style.top = y + 'px' }
const hideTip = () => tip.style.display = 'none';
document.addEventListener('mouseover', e => { const t = e.target.closest('[data-tip]'); if (t) showTip(t.dataset.tip, e) });
document.addEventListener('mousemove', e => { const t = e.target.closest('[data-tip]'); if (t) showTip(t.dataset.tip, e); else if (!e.target.closest('canvas')) hideTip() });

/* ---------- navegação ---------- */
function navHash() {
  const sub = VIEW === 'routes' ? CUR?.id : VIEW === 'tables' ? SEL.table : VIEW === 'types' ? SEL.type : VIEW === 'issues' ? SEL.rule : VIEW === 'map' && MAPS.mode === 'focus' ? MAPS.focus : '';
  return '#' + VIEW + (sub ? '/' + encodeURIComponent(sub) : '');
}
function pushNav() { const h = navHash(); if (location.hash !== h) history.pushState(null, '', h) }
function applyHash() {
  const h = decodeURIComponent(location.hash.slice(1)); if (!h || !DATA) return false;
  const k = h.indexOf('/'), v = k < 0 ? h : h.slice(0, k), sub = k < 0 ? '' : h.slice(k + 1);
  const views = ['dash', 'routes', 'map', 'issues', 'tables', 'types', 'tests', 'versions'];
  if (!views.includes(v)) { const r = DATA.routes.find(x => x.id === h); if (!r) return false; VIEW = 'routes'; CUR = r; return true }
  VIEW = v; LS.set('view', v);
  if (v === 'routes') CUR = DATA.routes.find(r => r.id === sub) || (sub ? CUR : null);
  if (v === 'tables') SEL.table = sub || null;
  if (v === 'types') SEL.type = sub || null;
  if (v === 'issues') SEL.rule = sub || null;
  if (v === 'map') { if (sub) { MAPS.focus = sub; MAPS.mode = 'focus' } else if (MAPS.mode === 'focus') MAPS.mode = 'overview' }
  return true;
}
addEventListener('popstate', () => { if (applyHash()) { hideTip(); render() } });
function go(view, payload) {
  VIEW = view; LS.set('view', view);
  if (view === 'routes' && payload) { CUR = DATA.routes.find(r => r.id === payload) || CUR; RTAB = 'overview' }
  if (view === 'tables' && payload) SEL.table = payload;
  if (view === 'types' && payload) SEL.type = payload;
  if (view === 'issues' && payload !== undefined) SEL.rule = payload;
  if (view === 'map' && payload) MAPS.focus = payload, MAPS.mode = 'focus';
  render(); pushNav();
}
window.go = go;
document.querySelectorAll('#nav button').forEach(b => b.onclick = () => go(b.dataset.v));
const rlink = id => { const r = DATA.routes.find(x => x.id === id); return r ? `<a class="rl" onclick='go("routes",${J(id)})'><span class="m ${r.method}">${r.method}</span><span class="mono small">${esc(r.path)}</span></a>` : esc(id) };
const tlink = t => `<a class="chip" onclick='go("tables",${J(t)})'>▦ ${esc(t)}</a>`;
const ylink = t => DATA.types[t] ? `<a class="t" onclick='go("types",${J(t)})'>${esc(t)}</a>` : `<span class="t">${esc(t)}</span>`;
const typeText = t => esc(t).replace(/([A-Z]\w+)/g, m => DATA.types[m] ? `<a onclick='go("types",${J(m)})'>${m}</a>` : m);
const maplink = (nid, txt = '◎ ver no mapa') => `<a class="chip" onclick='go("map",${J(nid)})'>${txt}</a>`;
const worst = r => r.issues.reduce((w, i) => Math.min(w, SEVN[i.severity] ?? 3), 3);
const uniq = a => [...new Set(a)];

/* ---------- projetos ---------- */
async function loadProjects() {
  PROJECTS = await (await fetch('/api/projects')).json();
  if (!PROJECTS.find(p => p.id === PID)) PID = PROJECTS[0]?.id || null;
  LS.set('pid', PID);
  $('#projSel').innerHTML = PROJECTS.map(p => `<option translate="no" value="${p.id}">${esc(p.name)}${p.kind === 'openapi' ? ' (link)' : ''}</option>`).join('') || '<option>sem projeto</option>';
  $('#projSel').innerHTML += '<option value="__manage">⚙ Gerenciar projetos…</option>';
  $('#projSel').value = PID || '';
}
$('#projSel').onchange = async e => { if (e.target.value === '__manage') { e.target.value = PID || ''; return openProjManager() } PID = e.target.value; LS.set('pid', PID); CUR = null; FULL = null; AI = {}; DBINFO = null; history.replaceState(null, '', location.pathname); await load(true); updDbBtn() };
let projMode = 'folder';
async function fsShow(path) {
  const d = await (await fetch('/api/fs?path=' + encodeURIComponent(path || ''))).json();
  $('#projPath').value = d.path || '';
  $('#projUp').onclick = () => fsShow(d.parent ?? '');
  $('#fsList').innerHTML = (d.marks?.length ? `<div class="fsmark">✓ contém ${d.marks.map(esc).join(', ')}</div>` : '') + d.dirs.map(x => `<div class="fsrow" data-p="${esc(x.path)}">📁 ${esc(x.name)}</div>`).join('') + (d.error ? `<div class="small" style="color:var(--alta)">${esc(d.error)}</div>` : '');
  document.querySelectorAll('.fsrow').forEach(r => r.onclick = () => fsShow(r.dataset.p));
  PROJFOCUS = null; const el = $('#apiList'); el.innerHTML = d.path ? '<div class="small dim" style="margin-top:8px"><span class="spinner"></span> procurando APIs nesta pasta…</div>' : '';
  if (!d.path) return;
  const apis = await (await fetch('/api/apis?path=' + encodeURIComponent(d.path))).json();
  if ($('#projPath').value !== d.path) return;
  el.innerHTML = apis.length ? `<div class="small muted" style="margin:10px 0 6px">APIs encontradas nesta pasta. Escolha qual documentar (a análise usa a pasta inteira para seguir o fluxo):</div><div class="det">${apis.map((a, i) => `<button class="detbtn apibtn" data-i="${i}" ${a.kind === 'node' ? 'disabled' : ''}><span class="dtag ${a.kind === 'csharp' ? 'safe' : ''}">${a.kind === 'csharp' ? 'C#' : a.kind === 'node' ? 'Node' : 'OpenAPI'}</span><b>${esc(a.name)}</b><span class="small dim" style="margin-left:auto">${esc(a.detail)}</span></button>`).join('')}${apis.length > 1 ? '<button class="detbtn apibtn on" data-i="-1"><b>Todas as APIs da pasta</b></button>' : ''}</div>`
    : '<div class="small dim" style="margin-top:8px">Nenhum projeto de API identificado aqui. Entre na pasta da solução ou do projeto.</div>';
  document.querySelectorAll('.apibtn').forEach(b => b.onclick = () => {
    document.querySelectorAll('.apibtn').forEach(x => x.classList.toggle('on', x === b));
    const a = apis[+b.dataset.i]; PROJFOCUS = a && a.kind === 'csharp' ? a.path : null;
    if (a && a.kind === 'openapi') { $('#projPath').value = a.path }
    if (a && !$('#projName').value) $('#projName').placeholder = a.name;
  });
  if (apis.filter(a => a.kind === 'csharp').length === 1) { const i = apis.findIndex(a => a.kind === 'csharp'); document.querySelector(`.apibtn[data-i="${i}"]`)?.click() }
}
let PROJFOCUS = null, SPECFILE = null;
const mb = n => n > 1e6 ? (n / 1e6).toFixed(1).replace('.', LANG === 'en' ? '.' : ',') + ' MB' : Math.max(1, Math.round(n / 1e3)) + ' KB';
async function readSpecFile(f) {
  const el = $('#projFileInfo'); SPECFILE = null; $('#projErr').textContent = ''; if (!f) { el.innerHTML = ''; return }
  el.innerHTML = '<span class="spinner"></span> Lendo o arquivo…';
  await new Promise(r => setTimeout(r, 30));
  const buf = new Uint8Array(await f.arrayBuffer()), enc = buf[0] === 0xff && buf[1] === 0xfe ? 'utf-16le' : buf[0] === 0xfe && buf[1] === 0xff ? 'utf-16be' : 'utf-8';
  const text = new TextDecoder(enc).decode(buf);
  try {
    const d = JSON.parse(text); if (!d.paths || !(d.openapi || d.swagger)) throw 0;
    const n = Object.values(d.paths).reduce((a, p) => a + Object.keys(p).filter(k => /^(get|post|put|patch|delete)$/i.test(k)).length, 0);
    SPECFILE = { name: f.name, text }; el.innerHTML = `<div class="okbox" translate="no">✓ <b>${esc(d.info?.title || f.name)}</b> · ${mb(f.size)} · ${n} ${tr('rotas')}</div>`;
  } catch { el.innerHTML = ''; $('#projErr').textContent = /^\s*(openapi|swagger)\s*:/.test(text) ? 'O arquivo está em YAML. Exporte em JSON e tente de novo.' : 'O arquivo não é um JSON de Swagger/OpenAPI válido.' }
}
const FAIL_WHY = {
  refused: 'A API não respondeu: não há nada rodando nesse endereço. Confira se ela está no ar e a URL em Ambientes.',
  timeout: 'A API demorou demais para responder.',
  dns: 'Endereço não encontrado. Confira a URL em Ambientes.',
  ssl: 'Falha no certificado HTTPS da API.',
  url: 'URL inválida. Confira a URL em Ambientes.',
  other: 'Não foi possível falar com a API.',
};
const postJson = async (path, body) => (await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })).json();
function openProjDlg() {
  $('#projErr').textContent = ''; $('#projName').value = '';
  const setMode = m => { projMode = m; $('#projErr').textContent = ''; document.querySelectorAll('#projMode button').forEach(b => b.classList.toggle('on', b.dataset.m === m)); $('#projFolder').style.display = m === 'folder' ? '' : 'none'; $('#projUrl').style.display = m === 'url' ? '' : 'none'; $('#projFile').style.display = m === 'file' ? '' : 'none' };
  PROJFOCUS = null;
  SPECFILE = null; $('#projSpecFile').value = ''; $('#projSpec').value = ''; $('#projFileInfo').innerHTML = ''; $('#projDocs').innerHTML = ''; $('#projLink').oninput = () => { $('#projDocs').innerHTML = '' };
  $('#projSpecFile').onchange = e => readSpecFile(e.target.files[0]);
  $('#projLink').onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); $('#projOk').click() } };
  document.querySelectorAll('#projMode button').forEach(b => b.onclick = () => setMode(b.dataset.m));
  setMode('folder'); fsShow(PROJECTS.find(p => p.id === PID && p.kind === 'folder')?.source || '');
  for (const el of ['#projPath', '#projLink', '#projSpec']) $(el).addEventListener('input', () => { $('#projErr').textContent = '' });
  $('#projPath').onkeydown = e => { if (e.key === 'Enter') fsShow($('#projPath').value) };
  $('#projRemove').style.display = PID ? '' : 'none';
  $('#projRemove').onclick = async () => { if (!await uiConfirm({ title: 'Remover projeto da lista?', msg: `“${esc(PROJECTS.find(p => p.id === PID)?.name || '')}” sai da lista do RouteDoc. Nenhum arquivo é apagado.`, ok: 'Remover', danger: true })) return; await fetch('/api/projects?id=' + PID, { method: 'DELETE' }); $('#projDlg').close(); PID = null; await boot() };
  $('#projCancel').onclick = () => $('#projDlg').close();
  $('#projOk').onclick = async () => {
    const name = $('#projName').value || undefined, err = t => { $('#projErr').textContent = t };
    let jobs = [];
    if (projMode === 'folder') { const source = $('#projPath').value.trim(); if (!source) return err('Escolha uma pasta.'); jobs = [{ source, focus: PROJFOCUS || undefined, name }] }
    if (projMode === 'file') { const spec = SPECFILE?.text || $('#projSpec').value.trim(); if (!spec) return err('Escolha o arquivo swagger.json.'); jobs = [{ spec, name }] }
    if (projMode === 'url' && !$('#projLink').value.trim()) return err('Cole o link do Swagger.');
    const t0 = Date.now(); let step = 'analisando…'; err('');
    const tick = () => { $('#projOk').innerHTML = `<span class="spinner"></span> <span>${step}</span> <span translate="no">${Math.round((Date.now() - t0) / 1000)}s</span>` };
    $('#projOk').disabled = true; const clock = setInterval(tick, 1000);
    try {
      if (projMode === 'url') {
        const link = $('#projLink').value.trim().replace(/^(?!https?:\/\/)/i, 'https://'), boxes = [...document.querySelectorAll('#projDocs input')];
        if (boxes.length) { jobs = boxes.filter(b => b.checked).map(b => ({ source: b.value, name: b.dataset.name || undefined })); if (!jobs.length) return err('Marque pelo menos um documento.') }
        else {
          step = 'procurando o Swagger…'; tick();
          const d = await postJson('/api/discover', { url: link }); if (d.error) return err(d.error);
          if (d.docs.length > 1) {
            $('#projDocs').innerHTML = `<div class="small muted" style="margin:10px 0 6px">Esta página tem ${d.docs.length} documentos. Marque quais abrir (cada um vira um projeto):</div>${d.docs.map((x, i) => `<label class="docopt"><input type="checkbox" value="${esc(x.url)}" data-name="${esc(x.name)}" ${i ? '' : 'checked'}><span translate="no"><b>${esc(x.name || x.url)}</b><span class="small dim mono">${esc(x.url)}</span></span></label>`).join('')}`;
            return;
          }
          jobs = [{ source: link, name: name || d.docs[0].name || undefined }];
        }
      }
      let last;
      for (const [i, j] of jobs.entries()) { step = projMode === 'url' ? (jobs.length > 1 ? `baixando ${i + 1} de ${jobs.length}…` : 'baixando e analisando…') : 'analisando…'; tick(); const res = await postJson('/api/projects', j); if (res.error) return err(res.error); last ??= res }
      $('#projDlg').close(); PID = last.id; LS.set('pid', PID); CUR = null; FULL = null; DBINFO = null; go0(); await boot();
      toast(`Projeto “${last.name}” aberto: ${last.routes} rotas`);
    } catch { err('O RouteDoc não respondeu. Confira se a janela dele continua aberta no terminal.') }
    finally { clearInterval(clock); $('#projOk').disabled = false; $('#projOk').textContent = 'Abrir' }
  };
  $('#projDlg').showModal();
}
$('#projAdd').onclick = openProjDlg;
$('#projAdd').title = 'Adicionar projeto (pasta, link ou arquivo Swagger)';

/* ---------- carga / live reload ---------- */
let NET = null;
async function load(first) {
  if (!PID) { renderWelcome(); return }
  const pid = PID; if (first) $('#main').innerHTML = '<div class="empty"><div><span class="spinner"></span> Analisando o projeto…<p class="small dim">APIs grandes podem levar alguns segundos na primeira vez.</p></div></div>';
  const fail = m => { $('#main').innerHTML = `<div class="empty"><div><p style="color:var(--alta)">${esc(m)}</p><button class="primary" onclick="retryLoad()">Tentar de novo</button> <button onclick="openProjDlg()">Escolher outro projeto</button></div></div>` };
  let d; try { d = await (await api('/api/routes')).json() } catch { if (first) fail('O RouteDoc não respondeu. Confira se a janela dele continua aberta no terminal.'); return }
  if (pid !== PID) return;
  if (d.error) { DATA = null; return fail(d.error) }
  ver = d.version;
  localizeIssues(d); DATA = d; FULL = null;
  DATA.routes.forEach(r => r._t = [r.method, r.path, r.controller, r.action, r.summary, r.description, ...r.flow.flatMap(s => [s.class, s.method, ...s.tables])].join(' ').toLowerCase());
  const map = {};
  DATA.routes.forEach(r => r.issues.forEach(i => { const k = i.rule + '|' + i.file + '|' + i.line; (map[k] ??= { ...i, routes: [] }).routes.push(r.id) }));
  ISSUES = Object.values(map).sort((a, b) => SEVN[a.severity] - SEVN[b.severity] || a.file.localeCompare(b.file));
  const hi = ISSUES.filter(i => i.severity === 'alta').length;
  $('#cRoutes').textContent = DATA.routes.length;
  $('#cIssues').textContent = hi || '';
  $('#cTables').textContent = Object.keys(DATA.tables).length || '';
  $('#cTypes').textContent = Object.keys(DATA.types).length || '';
  $('#meta').textContent = `${DATA.stack} · ${DATA.scannedAt.slice(11)}`;
  $('#meta').title = `${DATA.source}\n${tr(`scan em ${(DATA.scanMs / 1000).toFixed(1)}s · versão ${DATA.version}`)}`;
  initEnvs(first);
  if (first && applyHash()) { } else { const id = CUR?.id; CUR = DATA.routes.find(r => r.id === id) || null }
  render(); if (first) history.replaceState(null, '', navHash());
  updNet(); if (!first) { const c = DATA.changes || {}; toast(`Código alterado: documentação atualizada${c.added?.length ? ` (+${c.added.length} rotas)` : ''}${c.removed?.length ? ` (−${c.removed.length})` : ''}`) }
}
var ver = 0;
window.retryLoad = async () => { if (PID) await postJson('/api/projects/rescan', { id: PID }); await load(true) };
const isApi = () => !!DATA?.stack?.startsWith('OpenAPI');
/* situação da leitura online: hora da última conferência ou aviso de cópia salva */
async function updNet() { const pid = PID; try { const n = await (await api('/api/version')).json(); if (pid === PID) { NET = n; drawNet() } } catch { } }
function drawNet() {
  const el = $('#netst'); if (!el || !NET) return; if (!/^https?:/.test(DATA?.source || '')) { el.innerHTML = ''; return }
  el.innerHTML = NET.offline ? `<div class="warnbox"><b>Sem leitura online: mostrando a cópia salva em <span translate="no">${esc(NET.offline.at)}</span>.</b> <span>${esc(NET.offline.why)}</span> <button class="small" onclick="refreshNet(this)">Tentar de novo</button></div>`
    : NET.copyAt ? `<span class="small muted"><span class="spinner"></span> <span>Mostrando a cópia salva em</span> <span translate="no">${esc(NET.copyAt)}</span> · <span>conferindo online…</span></span>`
    : `<span class="small muted"><span style="color:var(--ok)">●</span> Lido online às <span translate="no">${esc(NET.checkedAt || '')}</span></span> <button class="small ghost" onclick="refreshNet(this)">↻ Atualizar agora</button>`;
}
window.refreshNet = async b => { b.disabled = true; b.innerHTML = '<span class="spinner"></span> lendo…'; const v = ver; const r = await postJson('/api/projects/rescan', { id: PID }); if (r.error) toast(r.error); else if (r.version !== v) await load(false); else toast(r.offline ? 'A API continua fora do ar' : 'Nada mudou na documentação'); updNet() };
async function checkNews() { if (!PID || !DATA || document.hidden) return; const pid = PID; try { const n = await (await api('/api/version')).json(); if (pid !== PID) return; NET = n; drawNet(); if (ver && n.version && n.version !== ver) await load(false) } catch { } }
setInterval(checkNews, 4000);
document.addEventListener('visibilitychange', checkNews);
async function boot() { await loadProjects(); await load(true); if (PID && DATA) updDbBtn() }
boot();

function renderWelcome() {
  $('#viewtip').hidden = true;
  document.querySelectorAll('#nav button').forEach(b => b.classList.remove('on'));
  $('#main').innerHTML = `<div class="welcome"><img src="logo.svg" class="logoimg"><h1>Route<span class="gradtxt">Doc</span></h1><div class="tagline">sua API explicada: rotas, fluxo, dados e riscos</div><p class="muted">Documentação viva das suas rotas: lógica, fluxo, tabelas, problemas e um cliente para testar.</p>
  <div class="wcards"><div class="wcard" onclick="openProjDlg()"><b>📁 Abrir pasta do código</b><span>Análise completa do C#/ASP.NET Core: fluxo, regras, tabelas e problemas.</span></div>
  <div class="wcard" onclick="openProjDlg();setTimeout(()=>document.querySelector('[data-m=url]').click(),50)"><b>🔗 Colar link da API</b><span>Qualquer linguagem via Swagger/OpenAPI: rotas, modelos e cliente HTTP.</span></div>
  <div class="wcard" onclick="openProjDlg();setTimeout(()=>document.querySelector('[data-m=file]').click(),50)"><b>📄 Enviar arquivo Swagger</b><span>Sem código e sem rede: rotas, tipos, mapa e cliente a partir do swagger.json.</span></div>
  <div class="wcard try" onclick="openExample(this)"><b>▶ Ver um exemplo pronto</b><span>Abre uma API fictícia de loja para conhecer a ferramenta, sem configurar nada.</span></div></div><p class="small muted dados">Seu código é lido neste computador. Só vai para a internet se você usar o resumo por IA na nuvem. <a href="#" data-ajuda="dados">Onde ficam meus dados</a></p><p class="small"><a href="#" onclick="openHelp();return false">? Como usar o RouteDoc</a></p>
  <div class="wsteps"><div><b>1</b>Escolha a pasta da solução: o RouteDoc lista as APIs dentro dela.</div><div><b>2</b>Ele lê o código e monta rotas, fluxo, tabelas, tipos e problemas.</div><div><b>3</b>Teste as rotas, exporte relatórios e confira dados no banco de teste.</div></div></div>`;
}

window.openExample = async el => {
  el.querySelector('span').innerHTML = '<span class="spinner"></span> abrindo…';
  const r = await postJson('/api/projects', { example: true }); if (r.error) { toast(r.error); return renderWelcome() }
  PID = r.id; LS.set('pid', PID); CUR = null; FULL = null; go0(); await boot();
};
const go0 = () => { VIEW = 'dash'; LS.set('view', 'dash'); history.replaceState(null, '', location.pathname) };

/* dica curta na primeira visita a cada aba */
const TIPS = {
  pt: { ok: 'Entendi', more: 'Ver o guia', routes: 'Escolha uma rota à esquerda. No meio aparece o que ela faz; à direita, o cliente para testar. Configure a URL em <b>Ambientes</b>.', map: 'Passe o mouse para ver as ligações, clique para detalhes e dê duplo clique para focar. Use a roda do mouse para o zoom.', issues: 'Riscos achados no código, do mais grave ao mais leve. Clique num tipo à esquerda para filtrar e em <b>Como corrigir</b> para ver a sugestão.', tables: 'Escolha uma tabela para ver as colunas e quais rotas leem ou gravam nela. Conecte um banco de teste para ver os dados.', types: 'Modelos que entram e saem da API. Escolha um para ver os campos, as regras e as rotas que usam.', tests: 'Monte um roteiro com várias rotas e rode tudo de uma vez. Comece por <b>⚡ Fumaça</b>, que cria um roteiro pronto com os GET simples.', versions: 'Cada análise que muda algo guarda uma foto. Escolha duas para ver rotas novas, removidas e mudanças que quebram quem consome a API.' },
  en: { ok: 'Got it', more: 'Open the guide', routes: 'Pick a route on the left. The middle shows what it does; the right side has the client to test it. Set the URL in <b>Environments</b>.', map: 'Hover to see connections, click for details and double-click to focus. Use the mouse wheel to zoom.', issues: 'Risks found in the code, from most to least severe. Click a type on the left to filter and <b>How to fix</b> to see the suggestion.', tables: 'Pick a table to see its columns and which routes read or write it. Connect a test database to see the data.', types: 'Models that go in and out of the API. Pick one to see its fields, rules and the routes that use it.', tests: 'Build a script with several routes and run it all at once. Start with <b>⚡ Smoke</b>, which creates a ready-made script with the simple GETs.', versions: 'Every analysis that changes something saves a snapshot. Pick two to see new and removed routes and breaking changes.' },
  es: { ok: 'Entendido', more: 'Ver la guía', routes: 'Elige una ruta a la izquierda. En el centro ves lo que hace; a la derecha, el cliente para probarla. Configura la URL en <b>Entornos</b>.', map: 'Pasa el mouse para ver las conexiones, haz clic para ver detalles y doble clic para enfocar. Usa la rueda del mouse para el zoom.', issues: 'Riesgos encontrados en el código, del más grave al más leve. Haz clic en un tipo a la izquierda para filtrar y en <b>Cómo corregir</b> para ver la sugerencia.', tables: 'Elige una tabla para ver sus columnas y qué rutas la leen o graban. Conecta una base de prueba para ver los datos.', types: 'Modelos que entran y salen de la API. Elige uno para ver sus campos, reglas y las rutas que lo usan.', tests: 'Arma un guion con varias rutas y ejecútalo de una vez. Empieza por <b>⚡ Humo</b>, que crea un guion listo con los GET simples.', versions: 'Cada análisis que cambia algo guarda una foto. Elige dos para ver rutas nuevas, eliminadas y cambios que rompen a quien consume la API.' },
};
function drawTip() {
  const T = TIPS[LANG] || TIPS.pt, seen = LS.get('tips', {}), el = $('#viewtip');
  const on = T[VIEW] && !seen[VIEW] && !NOTIPS; el.hidden = !on; if (!on) return;
  el.innerHTML = `<span>💡 ${T[VIEW]}</span><button class="small ghost" onclick="openHelp()">${T.more}</button><button class="small" id="tipOk">${T.ok}</button>`;
  $('#tipOk').onclick = () => { LS.set('tips', { ...LS.get('tips', {}), [VIEW]: 1 }); el.hidden = true };
}

function render() {
  if (!DATA) return;
  document.querySelectorAll('#nav button').forEach(b => b.classList.toggle('on', b.dataset.v === VIEW));
  if (GRAPH && VIEW !== 'map') { GRAPH.destroy(); GRAPH = null }
  hideTip();
  ({ dash: renderDash, routes: renderRoutes, map: renderMap, issues: renderIssues, tables: renderTables, types: renderTypes, tests: renderTests, versions: renderVersions }[VIEW] || renderDash)();
  addResizer(); drawTip(); drawNet();
}
document.documentElement.style.setProperty('--side', LS.get('sideW', 340) + 'px');
function addResizer() {
  const side = document.querySelector('.side'); if (!side || side.querySelector('.resizer')) return;
  const h = document.createElement('div'); h.className = 'resizer'; h.title = 'Arraste para redimensionar'; side.appendChild(h);
  h.onmousedown = e => {
    e.preventDefault(); h.classList.add('on'); const x0 = e.clientX, w0 = side.getBoundingClientRect().width;
    const mv = ev => { const w = Math.max(240, Math.min(640, w0 + ev.clientX - x0)); document.documentElement.style.setProperty('--side', w + 'px'); LS.set('sideW', w) };
    const up = () => { h.classList.remove('on'); removeEventListener('mousemove', mv); removeEventListener('mouseup', up); GRAPH?._resize() };
    addEventListener('mousemove', mv); addEventListener('mouseup', up);
  };
}
const dropdown = (label, items) => `<div class="drop"><button onclick="this.parentElement.classList.toggle('open');event.stopPropagation()">${label} ▾</button><div class="menu">${items.map(([t, d, fn]) => `<button onclick="${fn};this.closest('.drop').classList.remove('open')">${t}<span>${d}</span></button>`).join('')}</div></div>`;
document.addEventListener('click', () => document.querySelectorAll('.drop.open').forEach(d => d.classList.remove('open')));
function download(name, text, type = 'text/plain') { const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([text], { type: type + ';charset=utf-8' })); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000); toast('Arquivo gerado: ' + name) }
const slug = s => String(s).toLowerCase().normalize('NFD').replace(/[^\w]+/g, '-').replace(/^-|-$/g, '');
const today = () => new Date().toISOString().slice(0, 10);

/* ---------- busca global ---------- */
const gs = $('#gsearch'), gr = $('#gresults');
document.addEventListener('keydown', e => { if (e.key === '/' && !e.target.closest('input,textarea')) { e.preventDefault(); gs.focus() } if (e.key === 'Escape') { gr.style.display = 'none'; gs.blur() } });
gs.oninput = () => {
  const q = gs.value.toLowerCase().trim(); if (!q || !DATA) { gr.style.display = 'none'; return }
  const terms = q.split(/\s+/);
  const R = DATA.routes.filter(r => terms.every(t => r._t.includes(t))).slice(0, 8);
  const T = Object.keys(DATA.tables).filter(t => t.toLowerCase().includes(q)).slice(0, 6);
  const Y = Object.keys(DATA.types).filter(t => t.toLowerCase().includes(q)).slice(0, 6);
  const C = uniq(DATA.routes.flatMap(r => r.flow.map(s => s.class.split(' (')[0]))).filter(c => c.toLowerCase().includes(q)).slice(0, 6);
  const sec = (t, items) => items.length ? `<div class="gsec">${t}</div>${items.join('')}` : '';
  gr.innerHTML = sec('Rotas', R.map(r => `<div class="gitem" onclick='go("routes",${J(r.id)});gsClose()'><span class="m ${r.method}">${r.method}</span><span class="mono small">${esc(r.path)}</span><span class="dim small" translate="no">${esc(r.summary)}</span></div>`)) +
    sec('Tabelas', T.map(t => `<div class="gitem" onclick='go("tables",${J(t)});gsClose()'>▦ ${esc(t)}</div>`)) +
    sec('Tipos', Y.map(t => `<div class="gitem" onclick='go("types",${J(t)});gsClose()'>◆ ${esc(t)}</div>`)) +
    sec('Classes (no mapa)', C.map(c => `<div class="gitem" onclick='go("map",${J("k:" + c)});gsClose()'>◎ ${esc(c)}</div>`)) || '<div class="gitem dim">Nada encontrado</div>';
  gr.style.display = 'block';
};
window.gsClose = () => { gr.style.display = 'none'; gs.value = '' };
document.addEventListener('click', e => { if (!e.target.closest('#gresults,#gsearch')) gr.style.display = 'none' });

/* =================== PAINEL =================== */
function hbars(items, { max, fmt = v => v, stacked } = {}) {
  const m = max ?? Math.max(1, ...items.map(i => stacked ? i.parts.reduce((a, p) => a + p.v, 0) : i.value));
  return `<div class="hbars">${items.map(i => {
    const total = stacked ? i.parts.reduce((a, p) => a + p.v, 0) : i.value;
    const tipTxt = esc(`<b>${esc(i.label)}</b><br>` + (stacked ? i.parts.map(p => `${p.n}: ${p.v}`).join('<br>') : fmt(i.value)));
    const fill = stacked ? i.parts.filter(p => p.v).map(p => `<span class="seg" style="width:${p.v / m * 100}%;background:${p.c}"></span>`).join('')
      : `<span class="seg" style="width:${i.value / m * 100}%;background:${i.color || 'var(--s1)'}"></span>`;
    return `<div class="hbar ${i.onclick ? 'click' : ''}" ${i.onclick ? `onclick='${i.onclick}'` : ''} data-tip="${tipTxt}"><span class="hl">${i.pre || ''}${esc(i.label)}</span><span class="track">${fill}</span><span class="hv">${fmt(total)}</span></div>`
  }).join('')}</div>`;
}
function renderDash() {
  const R = DATA.routes, nIss = s => ISSUES.filter(i => i.severity === s).length;
  const byCtrl = {}; R.forEach(r => byCtrl[r.controller] = (byCtrl[r.controller] || 0) + 1);
  const ctrlTop = Object.entries(byCtrl).sort((a, b) => b[1] - a[1]).slice(0, 12);
  const byRule = {}; ISSUES.forEach(i => (byRule[i.rule] ??= { t: i.title, s: i.severity, n: 0 }).n++);
  const rules = Object.entries(byRule).sort((a, b) => SEVN[a[1].s] - SEVN[b[1].s] || b[1].n - a[1].n);
  const methods = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE'].map(m => [m, R.filter(r => r.method === m).length]).filter(x => x[1]);
  const MC = { GET: 'var(--get)', POST: 'var(--post)', PUT: 'var(--put)', PATCH: 'var(--patch)', DELETE: 'var(--delete)' };
  const tabs = Object.values(DATA.tables).map(t => ({ n: t.name, r: uniq(t.reads).length, w: uniq(t.writes).length })).filter(t => t.r + t.w).sort((a, b) => (b.r + b.w) - (a.r + a.w)).slice(0, 12);
  const complex = [...R].map(r => ({ r, score: r.flow.length + r.flow.reduce((n, s) => n + s.conditions.length, 0) })).sort((a, b) => b.score - a.score).slice(0, 8);
  const byFile = {}; ISSUES.filter(i => i.severity !== 'baixa').forEach(i => (byFile[i.file] ??= { n: 0, abs: i.abspath, a: 0 }, byFile[i.file].n++, i.severity === 'alta' && byFile[i.file].a++));
  const files = Object.entries(byFile).sort((a, b) => b[1].a - a[1].a || b[1].n - a[1].n).slice(0, 8);
  const pub = R.filter(r => r.public).length, writes = R.filter(r => Object.values(r.tableOps).includes('W') || r.flow.some(s => s.layer === 'handler' && !s.query)).length;
  const healthy = R.filter(r => worst(r) > 1).length;
  const score = Math.round(healthy / Math.max(1, R.length) * 100);
  $('#main').innerHTML = `<section class="center"><div class="pad wide">
  <div class="dhead"><div><h1 translate="no">${esc(DATA.projectName || DATA.project)}</h1><div class="muted small">${esc(DATA.stack)} · <span class="mono" title="${esc(DATA.source)}">${esc(String(DATA.source).split(/[\\/]/).filter(Boolean).slice(-2).join('/'))}</span></div></div>
    ${isApi() ? apiGauge(R) : `<div class="gauge" data-tip="${esc(`<b>${healthy}</b> de ${R.length} rotas sem problemas de severidade alta ou média`)}"><svg viewBox="0 0 36 36"><path class="gbg" d="M18 2a16 16 0 1 1 0 32a16 16 0 1 1 0-32"/><path class="gfg" stroke="${score > 70 ? 'var(--ok)' : score > 40 ? 'var(--media)' : 'var(--alta)'}" stroke-dasharray="${score},100" d="M18 2a16 16 0 1 1 0 32a16 16 0 1 1 0-32"/></svg><div><b>${score}%</b><span>rotas saudáveis</span></div></div>`}</div>
  <div id="netst" class="netst"></div>
  <div class="hint">Passe o mouse sobre os <span class="help">?</span> para entender cada número. Tudo é clicável e leva ao detalhe.</div>
  <div class="stats">
    <div class="stat click" onclick="go('routes')"><b>${R.length}</b><span>rotas em ${Object.keys(byCtrl).length} grupos</span><span class="help" data-tip="Endereços HTTP que a API expõe. Grupo = controller (ou tag do Swagger).">?</span></div>
    <div class="stat"><b>${R.length - pub}<span class="dim" style="font-size:13px"> / ${pub}</span></b><span>autenticadas / públicas</span><span class="help" data-tip="Autenticadas exigem token/cabeçalho. Públicas têm [AllowAnonymous] ou não declaram segurança: revise se deveriam ser abertas.">?</span></div>
    <div class="stat"><b>${isApi() ? R.filter(r => r.method !== 'GET').length : writes}</b><span>${isApi() ? 'rotas que alteram dados' : 'rotas que gravam dados'}</span><span class="help" data-tip="${isApi() ? 'Rotas POST, PUT, PATCH e DELETE.' : 'Rotas que inserem, alteram ou apagam algo no banco (direto ou via comando/handler).'}">?</span></div>
    ${isApi() ? '' : `<div class="stat click" onclick="go('tables')"><b>${Object.values(DATA.tables).filter(t => t.reads.length + t.writes.length).length}</b><span>tabelas usadas</span><span class="help" data-tip="Tabelas do banco alcançadas por pelo menos uma rota, pelo mapeamento [Table] ou por SQL no código.">?</span></div>`}
    <div class="stat click" onclick="go('types')"><b>${Object.keys(DATA.types).length}</b><span>tipos de entrada/saída</span><span class="help" data-tip="Classes/modelos que entram no corpo da requisição ou saem na resposta.">?</span></div>
    ${isApi() ? `<div class="stat"><b>${R.filter(r => r.deprecated).length}</b><span>rotas obsoletas</span><span class="help" data-tip="Rotas marcadas como deprecated no Swagger: evite usar em código novo.">?</span></div>` : `<div class="stat click" onclick="go('issues')"><b style="color:var(--alta)">${nIss('alta')}</b><span>problemas altos · ${nIss('media')} médios</span><span class="help" data-tip="Achados da análise estática. Alta = pode causar erro ou falha de segurança; média = risco de desempenho/comportamento; baixa = boa prática.">?</span></div>`}
  </div>
  <div class="grid2">
    <div class="card"><div class="ctitle">Rotas por grupo <span class="dim">top 12</span><span class="help" data-tip="Quantas rotas cada controller tem. Clique numa barra para filtrar a lista de rotas.">?</span></div>${hbars(ctrlTop.map(([c, n]) => ({ label: c, value: n, onclick: `LS.set("q",${J(c.toLowerCase())});go("routes")` })), { fmt: v => v + ' rotas' })}</div>
    ${isApi() ? `<div class="card"><div class="ctitle">Tipos mais usados <span class="dim">top 12</span><span class="help" data-tip="Em quantas rotas cada modelo entra ou sai. Mudar um tipo muito usado afeta muita gente.">?</span></div>${hbars(Object.values(DATA.types).map(t => ({ label: t.name, value: uniq((t.usedIn || []).map(u => u.route)).length })).sort((a, b) => b.value - a.value).slice(0, 12).map(x => ({ ...x, onclick: `go("types",${J(x.label)})` })), { fmt: v => v + ' rotas' })}</div>` : `<div class="card"><div class="ctitle">Problemas por tipo<span class="help" data-tip="Ocorrências de cada regra. Clique para ver os casos, o trecho de código e a correção sugerida.">?</span></div>${rules.length ? hbars(rules.map(([k, x]) => ({ label: x.t, value: x.n, color: STATUS[x.s], pre: `<span class="dot ${x.s}"></span>`, onclick: `go("issues",${J(k)})` })), { fmt: v => v + ' oc.' }) : '<div class="muted small">Nenhum problema detectado.</div>'}
      <div class="legend"><span><span class="dot alta"></span>Alta</span><span><span class="dot media"></span>Média</span><span><span class="dot baixa"></span>Baixa</span></div></div>
    <div class="card"><div class="ctitle">Tabelas mais usadas<span class="help" data-tip="Quantas rotas leem (azul) e gravam (laranja) cada tabela. Tabelas muito gravadas são pontos sensíveis a mudanças.">?</span></div>${tabs.length ? hbars(tabs.map(t => ({ label: t.n, parts: [{ n: 'Leitura', v: t.r, c: 'var(--s1)' }, { n: 'Escrita', v: t.w, c: 'var(--s2)' }], onclick: `go("tables",${J(t.n)})` })), { stacked: true, fmt: v => v + ' rotas' }) : '<div class="muted small">Sem dados de tabelas (projeto via link).</div>'}
      <div class="legend"><span><span class="sw" style="background:var(--s1)"></span>Leitura</span><span><span class="sw" style="background:var(--s2)"></span>Escrita</span></div></div>`}
    <div class="card"><div class="ctitle">Métodos HTTP<span class="help" data-tip="GET consulta, POST cria, PUT/PATCH altera, DELETE remove.">?</span></div>${hbars(methods.map(([m, n]) => ({ label: m, value: n, color: MC[m], onclick: `go("routes")` })), { fmt: v => v + ' rotas' })}
      ${isApi() ? '' : `<div class="ctitle" style="margin-top:18px">Rotas mais complexas <span class="dim">etapas + decisões</span><span class="help" data-tip="Pontuação = número de etapas do fluxo + número de condições (if/throw). Rotas complexas pedem mais testes.">?</span></div>
      ${complex.map(x => `<div class="row" style="margin:4px 0">${rlink(x.r.id)}<span class="sp"></span><span class="chip">${x.score}</span></div>`).join('')}`}</div>
  </div>
  ${files.length ? `<h2>Arquivos que mais precisam de atenção</h2><div class="tbl"><table><tr><th>Arquivo</th><th>Altos</th><th>Alta + média</th></tr>${files.map(([f, x]) => `<tr><td>${loc(f, 1, x.abs)}</td><td style="color:var(--alta)">${x.a}</td><td>${x.n}</td></tr>`).join('')}</table></div>` : ''}
  </div></section>`;
}

/* medidor de projetos por Swagger: quanto da API está documentado */
function apiGauge(R) {
  const n = R.filter(r => r.summary || r.description).length, pc = Math.round(n / Math.max(1, R.length) * 100);
  return `<div class="gauge" data-tip="${esc(`<b>${n}</b> de ${R.length} rotas têm descrição no Swagger`)}"><svg viewBox="0 0 36 36"><path class="gbg" d="M18 2a16 16 0 1 1 0 32a16 16 0 1 1 0-32"/><path class="gfg" stroke="${pc > 70 ? 'var(--ok)' : pc > 40 ? 'var(--media)' : 'var(--alta)'}" stroke-dasharray="${pc},100" d="M18 2a16 16 0 1 1 0 32a16 16 0 1 1 0-32"/></svg><div><b>${pc}%</b><span>rotas com descrição</span></div></div>`;
}

/* =================== ROTAS =================== */
const RF = () => LS.get('rf', {});
function renderRoutes() {
  const f = RF();
  const rules = uniq(DATA.routes.flatMap(r => r.issues.map(i => i.rule + '|' + i.title)));
  $('#main').innerHTML = `<aside class="side"><div class="filters">
      <input id="q" placeholder="Filtrar rotas…" value="${esc(LS.get('q', ''))}">
      <div class="row" style="margin:0"><select id="f_method" style="flex:1"><option value="">Método</option>${['GET', 'POST', 'PUT', 'PATCH', 'DELETE'].map(m => `<option>${m}</option>`).join('')}</select>
      <select id="f_sev" style="flex:1"><option value="">Problemas</option><option value="0">Com alta</option><option value="1">Média ou +</option><option value="clean">Sem problemas</option></select></div>
      <details id="advf" ${LS.get('advOpen', false) ? 'open' : ''}><summary class="small" style="cursor:pointer;color:var(--acc)">Mais filtros</summary>
        <div class="fgrid">
          <label>Versão<select id="f_ver"><option value="">Todas</option>${uniq(DATA.routes.map(r => r.version)).sort().map(v => `<option>${v}</option>`).join('')}</select></label>
          <label>Acesso<select id="f_acc"><option value="">Todos</option><option value="pub">Pública</option><option value="auth">Autenticada</option></select></label>
          <label>Dados<select id="f_op"><option value="">Todos</option><option value="W">Grava</option><option value="R">Só lê</option><option value="none">Sem tabela</option></select></label>
          <label>Corpo<select id="f_body"><option value="">Todos</option><option value="1">Com corpo</option><option value="0">Sem corpo</option></select></label>
          <label class="full">Tabela<input id="f_table" list="dlTables" placeholder="ex: produtos"></label>
          <label class="full">Tipo de problema<select id="f_rule"><option value="">Todos</option>${rules.map(x => `<option value="${esc(x.split('|')[0])}">${esc(x.split('|')[1])}</option>`).join('')}</select></label>
          <label class="full">Ordenar<select id="f_sort"><option value="">Grupo</option><option value="path">Caminho</option><option value="issues">Mais problemas</option><option value="complex">Mais complexas</option></select></label>
        </div><datalist id="dlTables">${Object.keys(DATA.tables).map(t => `<option value="${esc(t)}">`).join('')}</datalist></details>
      <div id="fchips" class="fchips"></div>
      <div class="row" style="margin:0">${dropdown('⤓ Exportar rotas', [
        ['Coleção Postman', 'importa no Postman com ambientes e corpos', 'exportRoutes(\'postman\')'],
        ['Coleção Insomnia', 'Insomnia v4 com variáveis', 'exportRoutes(\'insomnia\')'],
        ['Documentação Markdown', 'rotas, fluxo e exemplos', 'exportRoutes(\'md\')'],
        ['Planilha CSV', 'inventário das rotas', 'exportRoutes(\'csv\')']])}<span class="small dim">respeita os filtros</span></div>
    </div><div class="list" id="rlist"></div></aside>
    <section class="center" id="rview"></section>
    <section class="client"><div class="tabs" id="ctabs"></div><div id="cpane" style="flex:1;display:flex;flex-direction:column;min-height:0"></div></section>`;
  const ids = ['method', 'sev', 'ver', 'acc', 'op', 'body', 'table', 'rule', 'sort'];
  ids.forEach(k => { const el = $('#f_' + k); el.value = f[k] || ''; el.addEventListener('input', () => { const o = RF(); o[k] = el.value; LS.set('rf', o); renderRouteList() }) });
  $('#q').addEventListener('input', e => { LS.set('q', e.target.value); clearTimeout(e.target._t); e.target._t = setTimeout(() => $('#rlist') && renderRouteList(), 140) });
  $('#advf').ontoggle = e => LS.set('advOpen', e.target.open);
  renderRouteList(); renderRoute(); renderClient();
}
function renderRouteList() {
  const q = $('#q').value.toLowerCase().trim(), f = RF();
  const added = new Set(DATA.changes?.added || []);
  let list = DATA.routes.filter(r => {
    if (f.method && r.method !== f.method) return false;
    if (f.ver && r.version !== f.ver) return false;
    if (f.sev === 'clean' ? worst(r) < 2 : f.sev && worst(r) > +f.sev) return false;
    if (f.acc && (f.acc === 'pub') !== !!r.public) return false;
    const ops = Object.values(r.tableOps);
    if (f.op === 'W' && !ops.includes('W')) return false;
    if (f.op === 'R' && (ops.includes('W') || !ops.length)) return false;
    if (f.op === 'none' && ops.length) return false;
    if (f.body && (f.body === '1') !== !!r.body) return false;
    if (f.table && !Object.keys(r.tableOps).some(t => t.toLowerCase().includes(f.table.toLowerCase()))) return false;
    if (f.rule && !r.issues.some(i => i.rule === f.rule)) return false;
    return !q || q.split(/\s+/).every(t => r._t.includes(t));
  });
  ROUTE_VIEW = list;
  const LBL = { method: 'método', sev: 'problemas', ver: 'versão', acc: 'acesso', op: 'dados', body: 'corpo', table: 'tabela', rule: 'problema', sort: 'ordem' };
  const active = Object.entries(f).filter(([, v]) => v);
  $('#fchips').innerHTML = active.length ? active.map(([k, v]) => `<span class="chip">${LBL[k]}: ${esc($('#f_' + k)?.selectedOptions?.[0]?.text || v)} <a onclick='const o=RF();delete o[${J(k)}];LS.set("rf",o);renderRoutes()'>×</a></span>`).join('') + `<a class="small" onclick='LS.set("rf",{});LS.set("q","");renderRoutes()'>limpar tudo</a>` : '';
  const added_ = r => added.has(r.id) ? '<span class="new">NOVA</span>' : '';
  const item = r => { const w = worst(r); return `<div class="item ${CUR?.id === r.id ? 'sel' : ''}" data-id="${esc(r.id)}" title="${esc(r.summary)}"><span class="m ${r.method}">${r.method}</span><span class="p">${esc(r.path.replace(/^\/api\/v\d+/, ''))}</span>${w < 2 ? `<span class="dot ${w ? 'media' : 'alta'}"></span>` : ''}${r.public ? '<span class="sub" title="pública">🔓</span>' : ''}${added_(r)}</div>` };
  let html, FILL;
  if (f.sort) {
    const key = { path: (a, b) => a.path.localeCompare(b.path), issues: (a, b) => worst(a) - worst(b) || b.issues.length - a.issues.length, complex: (a, b) => b.flow.length - a.flow.length }[f.sort];
    html = `<div class="small dim" style="padding:6px 12px">${list.length} rotas</div>` + [...list].sort(key).map(item).join('');
  } else {
    const groups = {}; list.forEach(r => (groups[r.version + ' · ' + r.controller] ??= []).push(r));
    const open = LS.get('openGroups', {}), forceOpen = q || active.length;
    // só os grupos abertos são desenhados; numa busca ampla, abre até uns 200 itens e o resto fica a um clique
    let room = 200, ROOM; const isOpen = g => { if (open[g] || groups[g].includes(CUR)) return true; if (!forceOpen || room <= 0) return false; room -= groups[g].length; return true };
    FILL = g => groups[g].map(item).join('');
    html = `<div class="small dim" style="padding:6px 12px">${list.length} de ${DATA.routes.length} rotas</div>` + Object.keys(groups).sort().map(g => `<details class="group" ${(ROOM = isOpen(g)) ? 'open' : ''} data-g="${esc(g)}"><summary><span translate="no">${esc(g)}</span><span>${groups[g].length}</span></summary>${ROOM ? groups[g].map(item).join('') : ''}</details>`).join('');
  }
  $('#rlist').innerHTML = list.length ? html : '<div class="empty">Nada com esses filtros</div>';
  $('#rlist').querySelectorAll('details').forEach(d => d.ontoggle = () => { if (d.open && !d.querySelector('.item')) d.insertAdjacentHTML('beforeend', FILL(d.dataset.g)); if (d.open === d._was) return; d._was = d.open; const o = LS.get('openGroups', {}); o[d.dataset.g] = d.open; LS.set('openGroups', o) });
  $('#rlist').querySelectorAll('details').forEach(d => d._was = d.open);
  $('#rlist').onclick = e => { const i = e.target.closest('.item'); if (!i) return; CUR = DATA.routes.find(r => r.id === i.dataset.id); pushNav(); if (CTAB === 'hist') CTAB = 'req'; $('#rlist').querySelector('.item.sel')?.classList.remove('sel'); i.classList.add('sel'); renderRoute(); renderClient() };
}

function schemaTree(s, depth = 0, seen = new Set()) {
  if (!s) return '';
  if (s.type === 'array') return `<span class="dim">lista de</span> ${schemaTree(s.items, depth, seen)}`;
  if (s.type !== 'object' || !s.properties) return `<span class="t">${esc(s.type)}</span>`;
  if (seen.has(s.name)) return ylink(s.name);
  const ns = new Set(seen); ns.add(s.name);
  return `${s.name ? ylink(s.name) : ''}<div class="kids">${s.properties.map(p => `<div class="node"><span class="n">${esc(p.name)}</span>${p.nullable ? '<span class="dim">?</span>' : ''} <span class="t">${typeText(p.type)}</span>${p.rules.map(r => `<span class="rule">${esc(r)}</span>`).join('')}${p.description ? ` <span class="dim small" translate="no">${esc(p.description)}</span>` : ''}${depth < 3 && (p.schema?.properties || p.schema?.items?.properties) ? `<div>${schemaTree(p.schema, depth + 1, ns)}</div>` : ''}</div>`).join('')}</div>`;
}
function paramTable(list, title) {
  if (!list?.length) return '';
  return `<h2>${title}</h2><div class="tbl"><table><tr><th>Nome</th><th>Tipo</th><th>Obrig.</th><th>Descrição</th></tr>${list.map(p => `<tr><td><code>${esc(p.name)}</code></td><td class="mono small">${typeText(p.type)}</td><td>${p.required ? '✓' : ''}</td><td><span translate="no">${esc(p.description || '')}</span>${p.from ? ` <span class="dim small">(de ${ylink(p.from)})</span>` : ''}</td></tr>`).join('')}</table></div>`;
}
function hl(code) {
  return esc(code)
    .replace(/(&quot;(?:[^&]|&(?!quot;))*?&quot;)/g, '<span class="s">$1</span>')
    .replace(/\b(public|private|protected|async|await|return|if|else|foreach|for|while|new|var|throw|try|catch|finally|using|null|true|false|in|is|not|void|static|readonly)\b/g, '<span class="k">$1</span>');
}
function codeBlock(code, start, hlLines = []) {
  const set = new Set(hlLines);
  return `<pre class="code">${code.split('\n').map((l, i) => `<span class="l ${set.has(start + 1 + i) ? 'hl' : ''}" data-n="${start + 1 + i}">${hl(l) || ' '}</span>`).join('')}</pre>`;
}
function issueCard(i, opts = {}) {
  return `<div class="issue ${i.severity}"><div class="top"><span class="sev ${i.severity}">${SEV[i.severity]}</span><b>${esc(i.title)}</b>${RULEINFO[i.rule] ? `<span class="conf c${RULEINFO[i.rule].c}" data-tip="${esc(`<b>Confiabilidade ${CONF[RULEINFO[i.rule].c]}</b><br>${RULEINFO[i.rule].fp}`)}">${CONF[RULEINFO[i.rule].c]}</span>` : ''}${opts.count ? `<span class="chip">${opts.count} rota(s)</span>` : ''}</div>
  <div class="loc"><span class="mono">${esc(i.where)}</span> · ${loc(i.file, i.line, i.abspath)}</div>
  <p class="small" style="margin:6px 0">${md(i.detail)}</p>
  ${i.snippet ? `<pre>${hl(i.snippet)}</pre>` : ''}
  <details ${opts.openFix ? 'open' : ''}><summary>Como corrigir</summary><pre class="fix">${hl(i.fix)}</pre></details>
  ${opts.routes ? `<details><summary style="color:var(--acc)">Rotas afetadas (${i.routes.length})</summary><div style="margin-top:6px">${i.routes.slice(0, 40).map(id => `<div>${rlink(id)}</div>`).join('')}</div></details>` : ''}</div>`;
}
function related(r) {
  const tabs = new Set(Object.keys(r.tableOps));
  if (!tabs.size) return [];
  return DATA.routes.filter(x => x !== r && Object.keys(x.tableOps).some(t => tabs.has(t)))
    .map(x => ({ r: x, shared: Object.keys(x.tableOps).filter(t => tabs.has(t)) }))
    .sort((a, b) => b.shared.length - a.shared.length).slice(0, 14);
}

/* explicação em linguagem clara */
const VERBS = [
  [/^(Get|Obter|Buscar|Find|Select|Selecionar|Listar|List|Consultar|Carregar|Load|Read|Pesquisar|Search|Exist)/i, 'Busca'],
  [/^(Salvar|Save|Insert|Inserir|Add|Adicionar|Gravar|Create|Criar|Incluir|Cadastrar)/i, 'Grava'],
  [/^(Update|Atualizar|Alterar|Editar|Edit|Set)/i, 'Atualiza'],
  [/^(Delete|Excluir|Remover|Remove|Apagar|Cancelar)/i, 'Exclui/cancela'],
  [/(ViewTo|ToView|ModelTo|ToModel|Map|Convert|Mapear|ToEntity|EntityTo)/i, 'Converte'],
  [/^(Valid|Validar|Check|Verificar)/i, 'Valida'],
  [/^Handle$/, 'Processa o comando'],
  [/^(Calcul|Compute)/i, 'Calcula'],
  [/^(Send|Enviar|Notificar|Publish)/i, 'Envia'],
];
const verbOf = m => (VERBS.find(([re]) => re.test(m)) || [0, 'Executa'])[1];
const words = m => m.replace(/([a-z0-9])([A-Z])/g, '$1 $2').replace(/_/g, ' ').toLowerCase();
function humanFlow(r) {
  const steps = r.flow.filter(s => s.depth > 0);
  const lines = steps.map(s => {
    const ops = Object.entries(s.ops).map(([t, op]) => `<span class="chip"><span class="op ${op}">${op === 'W' ? 'grava' : 'lê'}</span>${esc(t)}</span>`).join(' ');
    const rules = s.conditions.length ? `<span class="dim small"> · ${s.conditions.length} regra(s)</span>` : '';
    const bad = s.issues.filter(i => i.severity !== 'baixa').map(i => `<span class="dot ${i.severity}" data-tip="${esc(i.title)}"></span>`).join('');
    return `<li style="margin-left:${(s.depth - 1) * 16}px"><span class="layer L-${s.layer}">${esc(s.layer)}</span> <b>${s.query ? 'Responde à consulta' : verbOf(s.method)}</b> <span class="muted">${esc(words(s.method))}</span> <span class="mono small dim">${esc(s.class.split(' (')[0])}</span> ${ops}${rules}${bad}</li>`;
  });
  const fails = [];
  r.flow.forEach(s => s.conditions.forEach(c => { if (/return|throw|AddError|Notif|BadRequest|NotFound|Unauthorized/i.test(c.action)) fails.push({ c, s }) }));
  const msgs = uniq(r.flow.flatMap(s => s.messages));
  const reads = Object.entries(r.tableOps).filter(([, o]) => o === 'R').map(([t]) => t), writes = Object.entries(r.tableOps).filter(([, o]) => o === 'W').map(([t]) => t);
  const req = r.body?.schema?.properties?.filter(p => p.rules.includes('obrigatório')).map(p => p.name) || [];
  const act = { GET: 'Consulta', POST: 'Cria ou processa', PUT: 'Atualiza', PATCH: 'Atualiza em parte', DELETE: 'Remove' }[r.method] || 'Executa';
  return `<div class="card lucid">
    <div class="lq"><span class="lk">Em uma frase</span><div>${r.summary ? `<span translate="no">${esc(r.summary)}</span>` : `<span>${act}</span> <span translate="no">${esc(words(r.controller))}</span>.`} ${r.public ? '<span class="chip pub">não precisa de token</span>' : '<span class="chip prot">exige token e conexão</span>'}</div></div>
    <div class="lq"><span class="lk">Você envia</span><div>${[r.pathParams.length ? `na URL: ${r.pathParams.map(p => `<code>${esc(p.name)}</code>`).join(', ')}` : '', r.queryParams.length ? `na query: ${r.queryParams.slice(0, 8).map(p => `<code>${esc(p.name)}</code>`).join(', ')}${r.queryParams.length > 8 ? '…' : ''}` : '', r.body ? `no corpo: ${ylink(r.body.type)}${req.length ? ` (obrigatórios: ${req.map(x => `<code>${esc(x)}</code>`).join(', ')})` : ''}` : ''].filter(Boolean).join(' · ') || '<span class="muted">nada além dos cabeçalhos</span>'}</div></div>
    ${lines.length ? `<div class="lq"><span class="lk">O que acontece</span><ol class="hflow">${lines.join('')}</ol></div>` : ''}
    ${reads.length || writes.length ? `<div class="lq"><span class="lk">Dados</span><div>${writes.length ? `<b style="color:var(--write)">Grava</b> em ${writes.map(tlink).join(' ')} ` : ''}${reads.length ? `<b style="color:var(--read)">Lê</b> de ${reads.map(tlink).join(' ')}` : ''}</div></div>` : ''}
    ${fails.length || msgs.length ? `<div class="lq"><span class="lk">Pode recusar quando</span><div>${fails.slice(0, 8).map(x => `<div class="cond">se <code>${esc(x.c.cond)}</code> → <span class="muted">${esc(x.c.action)}</span></div>`).join('')}${msgs.length ? `<div class="small muted" style="margin-top:4px">Mensagens: ${msgs.slice(0, 6).map(m => `“${esc(m)}”`).join(' · ')}</div>` : ''}</div></div>` : ''}
    <div class="lq"><span class="lk">Devolve</span><div>${r.response ? `${ylink(r.response.schema?.name || r.response.type)}${r.response.paginated ? ' em lista paginada' : ''}` : `<code>${esc(r.returnType || 'resultado padrão')}</code>`}</div></div>
  </div>`;
}
function renderRoute() {
  if (CUR?.slim && !CUR._busy) { const r = CUR, pid = PID; r._busy = true; api('/api/route?id=' + encodeURIComponent(r.id)).then(x => x.json()).then(f => { if (!f.error) { Object.assign(r, f, { slim: false }); if (CUR === r && PID === pid && VIEW === 'routes') renderRoute() } }).catch(() => { r._busy = false }) }
  const r = CUR, V = $('#rview');
  if (!r) { V.innerHTML = `<div class="empty"><div style="font-size:34px">⚡</div><p>Selecione uma rota à esquerda.</p><p class="small"><a onclick="go('dash')">ver painel</a> · <a onclick="go('map')">abrir o mapa</a></p></div>`; return }
  const nW = Object.values(r.tableOps).filter(x => x === 'W').length, nR = Object.values(r.tableOps).length - nW;
  const bySev = s => r.issues.filter(i => i.severity === s).length;
  const tabs = [['overview', 'Entenda'], ['detail', 'Entrada e saída'], ['flow', `Fluxo (${r.flow.length})`], ['issues', `Problemas (${r.issues.length})`], ['ai', 'Resumo IA']].filter(([k]) => !isApi() || (k !== 'flow' && k !== 'issues'));
  if (!tabs.some(([k]) => k === RTAB)) RTAB = 'overview';
  let body = '';
  if (RTAB === 'overview') {
    const rel = related(r);
    body = humanFlow(r) +
      (r.issues.some(i => i.severity !== 'baixa') ? `<h2>Pontos de atenção</h2>${r.issues.filter(i => i.severity !== 'baixa').slice(0, 3).map(i => issueCard(i)).join('')}${r.issues.length > 3 ? `<a onclick="RTAB='issues';renderRoute()">ver todos os ${r.issues.length} →</a>` : ''}` : '') +
      (rel.length ? `<h2>Rotas interligadas <span class="dim" style="text-transform:none;letter-spacing:0">usam as mesmas tabelas</span></h2><div class="card">${rel.map(x => `<div class="row" style="margin:3px 0">${rlink(x.r.id)}<span class="sp"></span>${x.shared.slice(0, 3).map(t => `<span class="chip">${esc(t)}</span>`).join('')}</div>`).join('')}</div>` : '');
  } else if (RTAB === 'detail') {
    body = `${paramTable(r.pathParams, 'Parâmetros de rota')}${paramTable(r.queryParams, 'Query string')}${paramTable(r.headerParams, 'Cabeçalhos')}
    ${r.body ? `<h2>Corpo da requisição</h2><div class="card tree">${r.body.form ? r.body.fields.map(f => `<div><code>${esc(f.name)}</code> <span class="t">${esc(f.type)}</span></div>`).join('') : schemaTree(r.body.schema)}</div>` : ''}
    ${r.response ? `<h2>Resposta${r.response.paginated ? ' · paginada' : ''}</h2><div class="card tree">${schemaTree(r.response.schema)}</div>` : `<h2>Resposta</h2><div class="card small muted"><code>${esc(r.returnType)}</code> (resultado genérico)</div>`}
    ${Object.keys(r.tableOps).length ? `<h2>Tabelas</h2><div class="tbl"><table><tr><th>Tabela</th><th>Operação</th><th>Modelo</th><th>Colunas</th></tr>${Object.entries(r.tableOps).map(([t, op]) => { const T = DATA.tables[t]; return `<tr><td>${tlink(t)}</td><td><span class="op ${op}">${op === 'W' ? 'ESCRITA' : 'LEITURA'}</span></td><td class="small">${(T?.models || []).map(m => ylink(m.name)).join(', ') || '<span class="dim">SQL direto</span>'}</td><td class="small muted">${T?.columns?.length || '—'}</td></tr>` }).join('')}</table></div>` : ''}`;
  } else if (RTAB === 'flow') {
    body = r.flow.length ? `<p class="small muted">Ordem real de execução. Clique numa etapa para ver regras, problemas e código; o link abre o arquivo no VS Code na linha.</p>${r.cut ? '<p class="small">⚠️ O fluxo é maior do que o mostrado: podem faltar etapas e tabelas.</p>' : ''}<div class="flow">${r.flow.map((s, k) => {
      const bad = s.issues.filter(i => i.severity !== 'baixa');
      return `<div class="fstep ${k === 0 || bad.length ? 'open' : ''} ${bad.length ? 'bad' : ''}" style="--d:${s.depth};${s.depth ? '' : '--conn:none'}"><div class="box"><div class="hd"><span class="layer L-${s.layer}">${esc(s.layer)}</span><span class="cls">${esc(s.class)}.${esc(s.method)}</span>${bad.map(i => `<span class="dot ${i.severity}" data-tip="${esc(i.title)}"></span>`).join('')}${Object.entries(s.ops).map(([t, op]) => `<span class="chip"><span class="op ${op}">${op}</span>${esc(t)}</span>`).join('')}<span class="via">${s.via !== 'controller' ? esc(s.via) : ''}</span></div>
      <div class="bd"><div class="small" style="margin:6px 0">${loc(s.file, s.line, s.abspath)} · <span class="mono dim">${esc(s.signature)}</span> · ${maplink('k:' + s.class.split(' (')[0])}</div>
      ${s.issues.map(i => `<div class="cond" style="border-color:${STATUS[i.severity]}"><span class="sev ${i.severity}">${SEV[i.severity]}</span> <b>${esc(i.title)}</b> <span class="dim small">linha ${i.line}</span></div>`).join('')}
      ${s.conditions.length ? `<div class="lbl">Regras e validações</div>` + s.conditions.map(c => `<div class="cond">se <code>${esc(c.cond)}</code> → <span class="muted">${esc(c.action) || '(nada)'}</span> <span class="dim small">L${c.line}</span></div>`).join('') : ''}
      ${s.messages.length ? `<div class="lbl">Mensagens de erro</div>` + s.messages.map(m => `<div class="cond">“${esc(m)}”</div>`).join('') : ''}
      ${s.statuses.length ? `<div class="lbl">Status HTTP</div>${s.statuses.map(x => `<code>${x}</code>`).join(' ')}` : ''}
      <details><summary class="small" style="cursor:pointer;margin-top:8px;color:var(--acc)">código</summary>${codeBlock(s.code, s.line, s.issues.map(i => i.line))}</details>
      </div></div></div>`
    }).join('')}</div>` : '<div class="empty">Fluxo interno indisponível para projetos importados por link. Abra a pasta do código para ver a lógica.</div>';
  } else if (RTAB === 'issues') {
    body = r.issues.length ? r.issues.map(i => issueCard(i)).join('') : '<div class="empty">Nenhum problema detectado.</div>';
  } else if (RTAB === 'ai') {
    const a = AI[r.id];
    body = `<div class="row"><button class="primary" id="aiGo">${a?.text ? 'Gerar novamente' : AICFG?.ready ? 'Gerar resumo com IA' : 'Configurar a IA'}</button><span class="small muted">${a?.text ? `${esc(a.provider)} · ${esc(a.model)}${a.cached ? ' · do cache' : ''}` : AICFG?.ready ? `${esc(PRESET_INFO[AICFG.preset]?.[0] || '')} · ${esc(AICFG.model)} · <a href="#" onclick="$('#aiEdit').click();return false">trocar</a>` : 'Ainda não configurado: leva uns 2 minutos e é grátis.'}</span></div>
    <div id="aiOut" class="card ai" style="${a ? '' : 'display:none'}">${a?.error ? `<span style="color:var(--alta)">${esc(a.error)}</span><p><button class="small" onclick="$('#aiEdit').click()">Abrir configuração da IA</button></p>` : a?.text ? mdFull(a.text) : ''}</div>`;
  }
  V.innerHTML = `<div class="pad"><div class="hero">
    <div class="title"><span class="m ${r.method}">${r.method}</span><span>${esc(r.path)}</span><button class="ghost icon small" title="Copiar caminho" onclick='navigator.clipboard.writeText(${J(r.path)});toast("Caminho copiado")'>⧉</button></div>
    <div class="chips"><span class="chip ${r.public ? 'pub' : 'prot'}">${r.public ? 'pública' : 'autenticada'}</span><span class="chip">${esc(r.version)}</span>${vscode(r.abspath, r.line) ? `<a class="chip" href="${vscode(r.abspath, r.line)}">${esc(r.controller)}.${esc(r.action)} ↗</a>` : ''}${r.flow.length ? maplink('r:' + r.id) : ''}${r.deprecated ? '<span class="chip">obsoleta</span>' : ''}</div>
    ${r.description ? `<div class="muted" translate="no" style="margin-top:10px">${esc(r.description)}</div>` : ''}
    ${isApi() ? '' : `<div class="stats">
      <div class="stat"><b>${r.flow.length}</b><span>etapas no fluxo</span></div>
      <div class="stat"><b>${nR}<span class="op R" style="font-size:11px;margin-left:5px">lê</span> ${nW}<span class="op W" style="font-size:11px;margin-left:5px">grava</span></b><span>tabelas</span></div>
      <div class="stat click" onclick="RTAB='issues';renderRoute()"><b style="color:${bySev('alta') ? 'var(--alta)' : bySev('media') ? 'var(--media)' : 'var(--ok)'}">${bySev('alta')}·${bySev('media')}·${bySev('baixa')}</b><span>problemas alta·média·baixa</span></div>
      <div class="stat"><b>${r.flow.reduce((n, s) => n + s.conditions.length, 0)}</b><span>regras / decisões</span></div>
    </div>`}</div>
    <div class="subtabs">${tabs.map(([k, l]) => `<button class="${RTAB === k ? 'on' : ''}" data-k="${k}">${l}</button>`).join('')}</div>${body}</div>`;
  V.querySelectorAll('.subtabs button').forEach(b => b.onclick = () => { RTAB = b.dataset.k; renderRoute() });
  V.querySelectorAll('.fstep .hd').forEach(h => h.onclick = e => { if (e.target.closest('a')) return; h.closest('.fstep').classList.toggle('open') });
  $('#aiGo') && ($('#aiGo').onclick = () => AICFG?.ready || AI[r.id]?.text ? runAI(r, !!AI[r.id]?.text) : $('#aiEdit').click());
}
function mdFull(t) {
  const blocks = t.split(/```(\w*)\n?([\s\S]*?)```/g);
  let out = '';
  for (let i = 0; i < blocks.length; i++) {
    if (i % 3 === 1) continue;
    if (i % 3 === 2) { out += `<pre>${hl(blocks[i])}</pre>`; continue }
    let list = null; const close = () => { if (list) { out += `</${list}>`; list = null } };
    for (const l of blocks[i].split('\n')) {
      let m;
      if ((m = l.match(/^#{1,4}\s+(.*)/))) { close(); out += `<h2>${md(m[1])}</h2>` }
      else if ((m = l.match(/^\s*[-*]\s+(.*)/))) { if (list !== 'ul') { close(); out += '<ul>'; list = 'ul' } out += `<li>${md(m[1])}</li>` }
      else if ((m = l.match(/^\s*\d+[.)]\s+(.*)/))) { if (list !== 'ol') { close(); out += '<ol>'; list = 'ol' } out += `<li>${md(m[1])}</li>` }
      else if (l.trim()) { close(); out += `<p>${md(l)}</p>` }
    }
    close();
  }
  return out;
}
async function runAI(r, force) {
  $('#aiOut').style.display = 'block'; $('#aiOut').innerHTML = '<span class="spinner"></span> Analisando o fluxo da rota… (modelos locais podem levar 1–2 min)';
  $('#aiGo').disabled = true;
  try { AI[r.id] = await (await fetch('/api/ai/summary', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: r.id, force, p: PID, lang: LANG }) })).json() }
  catch (e) { AI[r.id] = { error: String(e) } }
  if (CUR === r && RTAB === 'ai') renderRoute();
}

/* =================== MAPA =================== */
const MAPS = Object.assign({ mode: 'overview', focus: null, depth: 2, kinds: { controller: 1, route: 0, appservice: 1, handler: 1, repository: 1, table: 1, type: 0, service: 1, other: 0 }, onlyBad: false, labels: 'auto' }, LS.get('maps', {}), { focus: null });
// projetos por Swagger não têm classes nem tabelas: o mapa liga grupos, rotas e tipos
const API_KINDS = { controller: 1, route: 1, type: 1 };
const mapKinds = () => isApi() ? API_KINDS : MAPS.kinds;
const MAX_NODES = 700, GOAL_NODES = 140;
const coreType = t => (String(t || '').match(/(\w+)\W*$/) || [])[1];
const saveMaps = () => LS.set('maps', { mode: MAPS.mode === 'focus' ? 'overview' : MAPS.mode, depth: MAPS.depth, kinds: MAPS.kinds, onlyBad: MAPS.onlyBad, labels: MAPS.labels, share: MAPS.share || undefined, minRoutes: MAPS.minRoutes, isolated: MAPS.isolated, diff: MAPS.diff, diffOnly: MAPS.diffOnly, dbase: MAPS.dbase });
function fullGraph() {
  if (FULL) return FULL;
  const nodes = new Map(), links = new Map();
  const N = (id, kind, label, extra = {}) => { if (!nodes.has(id)) nodes.set(id, { id, kind, label, ...extra }); return nodes.get(id) };
  const L = (a, b, extra = {}) => { if (a === b) return; const k = a + '>' + b; if (!links.has(k)) links.set(k, { source: a, target: b, w: 1, ...extra }); else links.get(k).w++ };
  for (const r of DATA.routes) {
    const ctrl = 'c:' + r.controller, rn = 'r:' + r.id;
    N(ctrl, 'controller', r.controller).sev = Math.min(N(ctrl).sev ?? 3, worst(r));
    N(rn, 'route', `${r.method} ${r.path.replace(/^\/api\/v\d+/, '')}`, { sev: worst(r), ref: r.id });
    L(ctrl, rn, { len: 40 });
    const sid = {};
    r.flow.forEach(s => {
      const base = s.class.split(' (')[0];
      const id = s.depth === 0 ? rn : 'k:' + base;
      sid[s.id] = id;
      if (s.depth > 0) { const n = N(id, s.layer, base, { file: s.file, abspath: s.abspath, line: s.line }); const w = s.issues.reduce((m, i) => Math.min(m, SEVN[i.severity]), 3); n.sev = Math.min(n.sev ?? 3, w) }
      if (s.parent != null && sid[s.parent]) L(sid[s.parent], id);
      if (s.depth === 1) L(ctrl, id, { len: 60 });
      Object.entries(s.ops).forEach(([t, op]) => { N('t:' + t, 'table', t); L(id, 't:' + t, { color: op === 'W' ? '#e76624' : '#338ced', label: op === 'W' ? 'grava' : 'lê' }) });
    });
    r.typesIn.forEach(t => { N('y:' + t, 'type', t); L(rn, 'y:' + t, { label: 'entrada', len: 50 }) });
    r.typesOut.forEach(t => { N('y:' + t, 'type', t); L(rn, 'y:' + t, { label: 'saída', len: 50 }) });
  }
  Object.values(DATA.types).forEach(t => { if (t.table && nodes.has('y:' + t.name)) { N('t:' + t.table, 'table', t.table); L('y:' + t.name, 't:' + t.table, { label: 'mapeia' }) } });
  FULL = { nodes: [...nodes.values()], links: [...links.values()] };
  FULL.byId = new Map(FULL.nodes.map(n => [n.id, n]));
  FULL.adj = new Map(); FULL.links.forEach(l => { (FULL.adj.get(l.source) || FULL.adj.set(l.source, []).get(l.source)).push(l.target); (FULL.adj.get(l.target) || FULL.adj.set(l.target, []).get(l.target)).push(l.source) });
  return FULL;
}
function mapData() {
  const F = fullGraph();
  if (MAPS.mode === 'overview') {
    const nodes = new Map(), links = new Map();
    for (const r of DATA.routes) {
      const c = 'c:' + r.controller;
      if (!nodes.has(c)) nodes.set(c, { id: c, kind: 'controller', label: r.controller, sev: 3, routes: 0 });
      const cn = nodes.get(c); cn.routes++; cn.sev = Math.min(cn.sev, worst(r));
      const useTypes = !Object.keys(DATA.tables).length;
      if (MAPS.gq && !r.controller.toLowerCase().includes(MAPS.gq)) { nodes.delete(c); continue }
      // Swagger: só o tipo principal do corpo e da resposta (os aninhados viravam um emaranhado)
      const io = isApi() ? [[coreType(r.body?.type)], [coreType(r.response?.type)]].map(a => a.filter(t => DATA.types[t])) : [r.typesIn || [], r.typesOut || []];
      const ops = useTypes ? [...io[0].map(t => [t, 'W']), ...io[1].map(t => [t, 'R'])] : Object.entries(r.tableOps);
      for (const [t, op] of ops) {
        if (!nodes.has('t:' + t)) nodes.set('t:' + t, { id: 't:' + t, kind: useTypes ? 'type' : 'table', label: t, routes: 0 });
        nodes.get('t:' + t).routes++;
        const k = c + '>' + t; const l = links.get(k) || links.set(k, { source: c, target: 't:' + t, w: 0, wr: 0 }).get(k);
        l.w++; if (op === 'W') { l.wr++; l.color = '#e76624'; l.label = useTypes ? 'recebe' : 'grava' } else if (!l.wr) { l.color = '#338ced'; l.label = useTypes ? 'devolve' : 'lê' }
      }
    }
    const cdeg = {}; links.forEach(l => cdeg[l.target] = (cdeg[l.target] || 0) + 1);
    // automático: 2 grupos; sem nada compartilhado (ou com filtro de grupo), 1; em API grande, sobe até caber na tela
    const total = m => { const g = new Set(), t = new Set(); links.forEach(l => { if (cdeg[l.target] >= m) { g.add(l.source); t.add(l.target) } }); return g.size + t.size };
    let auto = !MAPS.gq && Object.values(cdeg).some(v => v >= 2) ? 2 : 1;
    if (auto > 1) for (const m of [2, 3, 5, 10, 20]) { if (!total(m)) break; auto = m; if (total(m) <= GOAL_NODES) break }
    const minShare = MAPS.share || (MAPS._eff = auto);
    if (!MAPS.share && $('#mshare')) $('#mshare').options[0].textContent = tr('Automático') + ` (${auto})`;
    for (const [k, l] of [...links]) if ((cdeg[l.target] || 0) < minShare) { links.delete(k); const c = nodes.get(l.source); c.priv = (c.priv || 0) + 1 }
    for (const n of nodes.values()) if (n.kind !== 'controller' && (cdeg[n.id] || 0) < minShare) nodes.delete(n.id);
    if (MAPS.minRoutes > 1) for (const n of [...nodes.values()]) if (n.kind === 'controller' && n.routes < MAPS.minRoutes) { nodes.delete(n.id); links.forEach((l, k) => l.source === n.id && links.delete(k)) }
    const linked = new Set(); links.forEach(l => { linked.add(l.source); linked.add(l.target) });
    if (!MAPS.isolated) for (const n of [...nodes.values()]) if (!linked.has(n.id)) nodes.delete(n.id);
    let ns = [...nodes.values()];
    ns.forEach(n => { n.share = cdeg[n.id] || 0; n.alwaysLabel = n.kind === 'controller' ? n.routes >= 4 : n.share >= 4 });
    if (MAPS.onlyBad) { const bad = new Set(ns.filter(n => n.kind === 'controller' && n.sev < 2).map(n => n.id)); const keep = new Set(bad); links.forEach(l => bad.has(l.source) && keep.add(l.target)); ns = ns.filter(n => keep.has(n.id)) }
    ns.forEach(n => n.size = n.kind === 'controller' ? Math.min(26, 6 + Math.sqrt(n.routes) * 3) : Math.min(20, 4 + n.share * 1.6));
    return { nodes: ns.map(n => ({ ...n })), links: [...links.values()].map(l => ({ ...l })) };
  }
  let ids; const K = mapKinds();
  if (MAPS.mode === 'focus' && F.byId.has(MAPS.focus)) {
    ids = new Set([MAPS.focus]); let frontier = [MAPS.focus];
    for (let d = 0; d < MAPS.depth; d++) {
      const next = [];
      for (const id of frontier) for (const nb of F.adj.get(id) || []) { const n = F.byId.get(nb); if (!ids.has(nb) && (K[n.kind] || nb === MAPS.focus) && ids.size < 400) { ids.add(nb); next.push(nb) } }
      frontier = next; if (ids.size > 400) break;
    }
  } else ids = new Set(F.nodes.filter(n => K[n.kind]).map(n => n.id));
  if (MAPS.onlyBad) { const bad = new Set([...ids].filter(id => (F.byId.get(id).sev ?? 3) < 2)); const keep = new Set(bad); F.links.forEach(l => { if (bad.has(l.source) && ids.has(l.target)) keep.add(l.target); if (bad.has(l.target) && ids.has(l.source)) keep.add(l.source) }); if (MAPS.focus) keep.add(MAPS.focus); ids = keep }
  MAPS._of = ids.size;
  if (ids.size > MAX_NODES) ids = new Set([...ids].sort((a, b) => (F.adj.get(b)?.length || 0) - (F.adj.get(a)?.length || 0)).slice(0, MAX_NODES));
  return { nodes: F.nodes.filter(n => ids.has(n.id)).map(n => ({ ...n, size: n.id === MAPS.focus ? 16 : undefined })), links: F.links.filter(l => ids.has(l.source) && ids.has(l.target)).map(l => ({ ...l })) };
}
function renderMap() {
  const F = fullGraph();
  const kindsAvail = uniq(F.nodes.map(n => n.kind));
  $('#main').innerHTML = `<aside class="side mapside"><div class="filters">
    <div class="seg small" id="mmode"><button data-m="overview">Visão geral</button><button data-m="full">Completo</button><button data-m="focus">Foco</button></div>
    <div class="small muted" id="mhelp"></div>
    <input id="msearch" placeholder="Achar nó (classe, tabela, rota)…" list="mlist"><datalist id="mlist">${[...F.nodes].sort((a, b) => (F.adj.get(b.id)?.length || 0) - (F.adj.get(a.id)?.length || 0)).slice(0, 600).map(n => `<option value="${esc(n.label)}">`).join('')}</datalist>
    <div id="mover" class="fgrid" style="margin:0">
      <input id="mgq" class="full" placeholder="Filtrar grupos…" value="${esc(MAPS.gq || '')}">
      <label class="full">${Object.keys(DATA.tables).length ? 'Tabelas compartilhadas por pelo menos' : 'Tipos compartilhados por pelo menos'}<select id="mshare"><option value="0">Automático</option><option value="1">1 grupo (todas)</option><option value="2">2 grupos</option><option value="3">3 grupos</option><option value="5">5 grupos</option><option value="10">10 grupos</option><option value="20">20 grupos</option></select></label>
      <label class="full">Grupos com pelo menos<select id="mminr"><option value="1">1 rota</option><option value="3">3 rotas</option><option value="5">5 rotas</option><option value="10">10 rotas</option></select></label>
      <label class="small full" style="flex-direction:row"><input type="checkbox" id="miso" ${MAPS.isolated ? 'checked' : ''}> mostrar itens sem ligação</label>
    </div>
    <div id="mdepth" class="row" style="margin:0"><label class="small" style="width:90px">Profundidade</label><input type="range" min="1" max="4" value="${MAPS.depth}" id="mdep" style="flex:1"><span id="mdepv" class="small">${MAPS.depth}</span></div>
    <div class="lbl">Mostrar</div>
    <div id="mkinds" class="kinds">${Object.entries(KIND).filter(([k]) => kindsAvail.includes(k)).map(([k, v]) => `<label class="kind"><input type="checkbox" data-k="${k}" ${mapKinds()[k] ? 'checked' : ''}><span class="shape ${v.shape}" style="--c:${v.color}"></span>${v.label} <span class="dim small">${F.nodes.filter(n => n.kind === k).length}</span></label>`).join('')}</div>
    <label class="small"><input type="checkbox" id="mbad" ${MAPS.onlyBad ? 'checked' : ''}> só onde há problemas <span class="ring"></span></label>
    <div class="mdiffbox ${MAPS.diff ? 'on' : ''}"><label class="small"><input type="checkbox" id="mdiff" ${MAPS.diff ? 'checked' : ''}> <b>Modo diferenças</b></label>
      <div id="mdiffopts" style="${MAPS.diff ? '' : 'display:none'}"><label class="small muted" style="display:flex;flex-direction:column;gap:4px;margin-top:6px">Comparar o código atual com a foto de<select id="mdbase"></select></label>
      <label class="small" style="margin-top:6px"><input type="checkbox" id="mdonly" ${MAPS.diffOnly ? 'checked' : ''}> só o que mudou (e vizinhos)</label><div class="small dim" id="mdsum" style="margin-top:4px"></div></div></div>
    <div class="row" style="margin:0"><label class="small" style="width:90px">Rótulos</label><select id="mlab" style="flex:1"><option value="auto">Automático</option><option value="all">Todos</option><option value="none">Nenhum</option></select></div>
    <div class="row" style="margin:0"><button id="mfit" style="flex:1">Ajustar à tela</button><button id="mre" style="flex:1">Reorganizar</button></div>
    <div class="small dim" id="mstat"></div>
  </div><div class="mdetail" id="mdetail"><div class="muted small" style="padding:12px">Passe o mouse para destacar conexões. Clique para ver detalhes. Duplo clique para focar.</div></div></aside>
  <section class="mapwrap"><canvas id="mcanvas"></canvas>
  <div class="mlegend" id="mlegend">${Object.entries(KIND).filter(([k]) => kindsAvail.includes(k) && k !== 'other').map(([k, v]) => `<span><span class="shape ${v.shape}" style="--c:${v.color}"></span>${v.label}</span>`).join('')}<span><span class="ring"></span>com problema</span><span><span class="ln" style="background:#e76624"></span>grava</span><span><span class="ln" style="background:#338ced"></span>lê</span></div></section>`;
  $('#mlab').value = MAPS.labels; $('#mshare').value = MAPS.share || 0; $('#mgq').oninput = e => { clearTimeout(e.target._t); e.target._t = setTimeout(() => { MAPS.gq = e.target.value.trim().toLowerCase(); drawMap() }, 250) }; $('#mminr').value = MAPS.minRoutes || 1;
  $('#mshare').onchange = e => { MAPS.share = +e.target.value; saveMaps(); drawMap() };
  $('#mminr').onchange = e => { MAPS.minRoutes = +e.target.value; saveMaps(); drawMap() };
  $('#miso').onchange = e => { MAPS.isolated = e.target.checked; saveMaps(); drawMap() };
  GRAPH = new ForceGraph($('#mcanvas'), {
    repulsion: MAPS.mode === 'overview' ? 1400 : 700,
    onHover: (n, e) => { if (!n) return hideTip(); showTip(`<b>${esc(n.label)}</b>${n.dstate && n.dstate !== 'same' ? ` <span style="color:${n.dcolor}">● ${{ added: 'novo', changed: 'alterado', breaking: 'breaking change', removed: 'removido' }[n.dstate]}${n.gone ? ` (${n.gone} rota(s) removida(s))` : ''}</span>` : ''}<br><span class="muted">${KIND[n.kind]?.label}${n.routes ? ` · ${n.routes} rota(s)` : ''}${n.priv ? ` · ${n.priv} tabela(s) exclusiva(s)` : ''}${n.share ? ` · usada por ${n.share} grupos` : ''} · ${n.deg} conexões</span>${n.sev != null && n.sev < 2 ? `<br><span style="color:${n.sev ? STATUS.media : STATUS.alta}">● problema ${n.sev ? 'médio' : 'alto'}</span>` : ''}`, e) },
    onSelect: n => mapDetail(n),
    onFocus: n => { MAPS.mode = 'focus'; MAPS.focus = fullId(n); drawMap() },
  });
  GRAPH.labels = MAPS.labels;
  document.querySelectorAll('#mmode button').forEach(b => b.onclick = () => { MAPS.mode = b.dataset.m; if (MAPS.mode === 'focus' && !MAPS.focus) MAPS.focus = GRAPH.selected ? fullId(GRAPH.selected) : F.nodes.find(n => n.kind === 'controller')?.id; saveMaps(); drawMap() });
  document.querySelectorAll('#mkinds input').forEach(c => c.onchange = () => { mapKinds()[c.dataset.k] = c.checked ? 1 : 0; saveMaps(); drawMap(true) });
  $('#mbad').onchange = e => { MAPS.onlyBad = e.target.checked; saveMaps(); drawMap() };
  $('#mdiff').onchange = async e => { MAPS.diff = e.target.checked; saveMaps(); document.querySelector('.mdiffbox').classList.toggle('on', MAPS.diff); $('#mdiffopts').style.display = MAPS.diff ? '' : 'none'; if (MAPS.diff) { await loadMapDiff(); drawMap() } else renderMap() };
  $('#mdonly').onchange = e => { MAPS.diffOnly = e.target.checked; saveMaps(); drawMap() };
  if (MAPS.diff) loadMapDiff().then(() => drawMap());
  $('#mlab').onchange = e => { MAPS.labels = e.target.value; GRAPH.labels = MAPS.labels; saveMaps() };
  $('#mdep').oninput = e => { MAPS.depth = +e.target.value; $('#mdepv').textContent = MAPS.depth; saveMaps(); drawMap(true) };
  $('#mfit').onclick = () => GRAPH.fit();
  $('#mre').onclick = () => { GRAPH.nodes.forEach(n => n.fixed = false); drawMap() };
  $('#msearch').onchange = e => {
    const q = e.target.value.toLowerCase(); const n = F.nodes.find(n => n.label.toLowerCase() === q) || F.nodes.find(n => n.label.toLowerCase().includes(q));
    if (!n) return toast('Nó não encontrado');
    const here = GRAPH.nodes.find(x => x.id === n.id || (x.kind === 'controller' && n.id === x.id));
    if (here) { GRAPH.selected = here; GRAPH.center(here, 1.4); mapDetail(here) } else { MAPS.mode = 'focus'; MAPS.focus = n.id; drawMap() }
  };
  drawMap();
}
const fullId = n => n.id;
function drawMap(keep) {
  document.querySelectorAll('#mmode button').forEach(b => b.classList.toggle('on', b.dataset.m === MAPS.mode));
  $('#mdepth').style.display = MAPS.mode === 'focus' ? '' : 'none';
  $('#mover').style.display = MAPS.mode === 'overview' ? '' : 'none';
  $('#mkinds').style.opacity = MAPS.mode === 'overview' ? .4 : 1;
  $('#mkinds').style.pointerEvents = MAPS.mode === 'overview' ? 'none' : '';
  $('#mhelp').innerHTML = { overview: isApi() ? 'Grupos de rotas (círculos) ligados aos tipos que compartilham (triângulos). Tipos usados por poucos grupos ficam ocultos; ajuste abaixo.' : 'Grupos de rotas (círculos) ligados às tabelas que compartilham (quadrados). Tabelas usadas por um só grupo ficam ocultas; ajuste abaixo.', full: isApi() ? 'Grupos, rotas e tipos, conforme os filtros abaixo.' : 'Todas as classes e tabelas do fluxo, conforme os filtros abaixo.', focus: `Vizinhança de <b>${esc(fullGraph().byId.get(MAPS.focus)?.label || '')}</b>.` }[MAPS.mode];
  const d = MAPS.diff && MDIFF ? decorateDiff(mapData()) : mapData();
  GRAPH.opts.repulsion = MAPS.mode === 'overview' ? 2600 : d.nodes.length > 400 ? 500 : 800;
  GRAPH.setData(d.nodes, d.links, keep);
  const focusNode = GRAPH.nodes.find(n => n.id === MAPS.focus);
  if (focusNode) { focusNode.x = 0; focusNode.y = 0; GRAPH.selected = focusNode; mapDetail(focusNode) }
  const cutN = MAPS.mode !== 'overview' && MAPS._of > d.nodes.length;
  $('#mstat').innerHTML = d.nodes.length ? `${d.nodes.length} nós · ${d.links.length} ligações${cutN ? `<div class="warnbox">Mostrando os ${MAX_NODES} itens mais conectados. Use <b>Foco</b> ou desmarque tipos para ver o resto.</div>` : ''}` : '<div class="warnbox">Nada para mostrar com estes filtros.</div>';
  const G = GRAPH; [900, 2200].forEach(ms => setTimeout(() => GRAPH === G && !G.touched && G.fit(), ms));
}
function mapDetail(n) {
  const el = $('#mdetail'); if (!el) return;
  if (!n) { el.innerHTML = '<div class="muted small" style="padding:12px">Clique em um nó para ver detalhes.</div>'; return }
  const F = fullGraph(), id = n.id;
  const nbs = (F.adj.get(id) || []).map(x => F.byId.get(x)).filter(Boolean);
  const byKind = {}; nbs.forEach(x => (byKind[x.kind] ??= []).push(x));
  let open = '';
  if (n.kind === 'route') open = `<a class="chip" onclick='go("routes",${J(n.ref)})'>abrir rota →</a>`;
  else if (n.kind === 'table') open = `<a class="chip" onclick='go("tables",${J(n.label)})'>abrir tabela →</a>`;
  else if (n.kind === 'type') open = `<a class="chip" onclick='go("types",${J(n.label)})'>abrir tipo →</a>`;
  else if (n.kind === 'controller') open = `<a class="chip" onclick='LS.set("q",${J(n.label.toLowerCase())});go("routes")'>ver rotas →</a>`;
  const nf = n.file || F.byId.get(id)?.file;
  el.innerHTML = `<div class="mdhead"><span class="shape ${KIND[n.kind]?.shape}" style="--c:${KIND[n.kind]?.color}"></span><div><b>${esc(n.label)}</b><div class="small muted">${KIND[n.kind]?.label} · ${nbs.length} conexões</div></div></div>
    <div class="row" style="flex-wrap:wrap">${open}<a class="chip" onclick='MAPS.mode="focus";MAPS.focus=${J(id)};drawMap()'>◎ focar aqui</a>${nf ? `<a class="chip" href="${vscode(F.byId.get(id).abspath, F.byId.get(id).line)}">código ↗</a>` : ''}</div>
    ${Object.entries(byKind).map(([k, arr]) => `<div class="lbl">${KIND[k]?.label} (${arr.length})</div>${arr.slice(0, 30).map(x => `<div class="mdn" onclick='MAPS.mode="focus";MAPS.focus=${J(x.id)};drawMap()'><span class="shape ${KIND[x.kind]?.shape}" style="--c:${KIND[x.kind]?.color}"></span>${esc(x.label)}${x.sev != null && x.sev < 2 ? `<span class="dot ${x.sev ? 'media' : 'alta'}"></span>` : ''}</div>`).join('')}${arr.length > 30 ? `<div class="dim small">+${arr.length - 30}</div>` : ''}`).join('')}`;
}

/* =================== PROBLEMAS =================== */
function renderIssues() {
  const sevOn = LS.get('sevOn', { alta: true, media: true, baixa: false });
  const q = (LS.get('iq', '')).toLowerCase();
  const rules = {};
  ISSUES.forEach(i => { (rules[i.rule] ??= { rule: i.rule, title: i.title, severity: i.severity, n: 0 }).n++ });
  const ruleList = Object.values(rules).sort((a, b) => SEVN[a.severity] - SEVN[b.severity] || b.n - a.n);
  const list = ISSUES.filter(i => sevOn[i.severity] && (!SEL.rule || i.rule === SEL.rule) && (!q || (i.where + i.file + i.title + i.snippet).toLowerCase().includes(q)));
  const count = s => ISSUES.filter(i => i.severity === s).length;
  ISSUE_VIEW = list;
  $('#main').innerHTML = `<aside class="side"><div class="filters"><input id="iq" placeholder="Filtrar por classe, arquivo…" value="${esc(LS.get('iq', ''))}">
    <div class="sevbar">${['alta', 'media', 'baixa'].map(s => `<button class="${sevOn[s] ? 'on' : ''}" data-s="${s}"><span class="dot ${s}"></span> ${SEV[s]} ${count(s)}</button>`).join('')}</div></div>
    <div class="list"><div class="ruleitem ${!SEL.rule ? 'sel' : ''}" data-r="">Todos os tipos<span class="c">${ISSUES.length}</span></div>
    ${ruleList.map(x => `<div class="ruleitem ${SEL.rule === x.rule ? 'sel' : ''}" data-r="${x.rule}"><span class="dot ${x.severity}"></span>${esc(x.title)}<span class="c">${x.n}</span></div>`).join('')}</div></aside>
    <section class="center"><div class="pad">
      <div class="toolbar"><h2 style="margin:0">Relatório de problemas</h2><span class="sp"></span>${dropdown('⤓ Exportar', [
        ['Relatório HTML / PDF', 'pronto para enviar ou imprimir em PDF', 'exportIssues(\'html\')'],
        ['Markdown', 'para PR, wiki, Jira, GitLab', 'exportIssues(\'md\')'],
        ['CSV / Excel', 'uma linha por ocorrência', 'exportIssues(\'csv\')'],
        ['JSON', 'para automação', 'exportIssues(\'json\')']])}</div>
      <div class="small muted" style="margin-bottom:10px">A exportação respeita os filtros atuais (${list.length} ocorrências).</div>
      ${ruleInfoHtml(SEL.rule)}
      <div class="stats" style="margin-top:0">
        <div class="stat"><b style="color:var(--alta)">${count('alta')}</b><span>severidade alta</span></div>
        <div class="stat"><b style="color:var(--media)">${count('media')}</b><span>severidade média</span></div>
        <div class="stat"><b style="color:var(--baixa)">${count('baixa')}</b><span>severidade baixa</span></div>
        <div class="stat"><b>${DATA.routes.filter(r => worst(r) === 0).length}<span class="dim" style="font-size:13px"> / ${DATA.routes.length}</span></b><span>rotas com problema alto</span></div>
      </div>
      <h2>${list.length} ocorrência(s) ${SEL.rule ? '· ' + esc(rules[SEL.rule]?.title) : ''}</h2>
      ${list.slice(0, 150).map(i => issueCard(i, { routes: true, count: i.routes.length })).join('') || '<div class="empty">Nada com esses filtros.</div>'}
      ${list.length > 150 ? `<p class="muted">Mostrando 150 de ${list.length}. Refine os filtros.</p>` : ''}
    </div></section>`;
  document.querySelectorAll('.sevbar button').forEach(b => b.onclick = () => { sevOn[b.dataset.s] = !sevOn[b.dataset.s]; LS.set('sevOn', sevOn); renderIssues() });
  document.querySelectorAll('.ruleitem').forEach(d => d.onclick = () => { SEL.rule = d.dataset.r || null; renderIssues() });
  const iq = $('#iq'); iq.oninput = () => { LS.set('iq', iq.value); clearTimeout(iq._t); iq._t = setTimeout(() => { renderIssues(); const n = $('#iq'); n.focus(); n.setSelectionRange(n.value.length, n.value.length) }, 250) };
}

/* =================== TABELAS =================== */
function renderTables() {
  const q = LS.get('tq', '').toLowerCase(), used = LS.get('tUsed', true), sort = LS.get('tSort', 'name');
  let list = Object.values(DATA.tables).filter(t => (!used || t.reads.length || t.writes.length) && (!q || t.name.toLowerCase().includes(q) || t.models.some(m => m.name.toLowerCase().includes(q)) || t.columns.some(c => c.column.toLowerCase().includes(q))));
  if (sort === 'use') list.sort((a, b) => (uniq(b.reads).length + uniq(b.writes).length) - (uniq(a.reads).length + uniq(a.writes).length));
  if (sort === 'write') list.sort((a, b) => uniq(b.writes).length - uniq(a.writes).length);
  const T = DATA.tables[SEL.table] || null;
  let detail = `<div class="empty">${Object.keys(DATA.tables).length ? 'Selecione uma tabela.' : 'Este projeto não tem informação de tabelas (importado por link).'}</div>`;
  if (T) {
    const co = {};
    [...T.reads, ...T.writes].forEach(id => { const r = DATA.routes.find(x => x.id === id); r && Object.keys(r.tableOps).forEach(t => t !== T.name && (co[t] = (co[t] || 0) + 1)) });
    detail = `<div class="pad"><div class="hero"><div class="title">▦ ${esc(T.name)}</div>
      <div class="chips">${T.models.map(m => `<a class="chip" href="${vscode(m.abspath, m.line)}">${esc(m.orm)}: ${esc(m.name)} ↗</a>`).join('') || '<span class="chip">sem modelo mapeado (só SQL)</span>'}${maplink('t:' + T.name)}</div>
      <div class="stats"><div class="stat"><b>${T.columns.length}</b><span>colunas mapeadas</span></div><div class="stat"><b style="color:var(--read)">${uniq(T.reads).length}</b><span>rotas que leem</span></div><div class="stat"><b style="color:var(--write)">${uniq(T.writes).length}</b><span>rotas que gravam</span></div><div class="stat"><b>${T.columns.filter(c => c.nullable).length}</b><span>colunas anuláveis</span></div></div></div>
      <div class="subtabs">${[['struct', 'Estrutura e uso'], ['data', 'Dados (banco de teste)'], ['check', 'Conferência código × banco']].map(([k, l]) => `<button class="${TTAB === k ? 'on' : ''}" data-tt="${k}">${l}</button>`).join('')}</div>
      <div id="tdb" style="${TTAB === 'struct' ? 'display:none' : ''}"></div>
      <div id="tstruct" style="${TTAB === 'struct' ? '' : 'display:none'}">
      ${T.columns.length ? `<h2>Colunas e tipagem</h2><input id="colq" placeholder="filtrar colunas…" style="margin-bottom:8px;width:260px"><div class="tbl"><table id="coltbl"><tr><th>Coluna</th><th>Propriedade</th><th>Tipo C#</th><th>Tipo BD</th><th>Tam.</th><th>Nulo</th><th>Modelo</th></tr>${T.columns.map(c => `<tr data-c="${esc((c.column + ' ' + c.prop + ' ' + c.type).toLowerCase())}"><td><code>${esc(c.column)}</code>${c.key ? ' <span class="chip" style="color:var(--media)">PK</span>' : ''}</td><td class="mono small">${esc(c.prop)}</td><td class="mono small" style="color:var(--acc)">${typeText(c.type)}</td><td class="small muted">${esc(c.dbtype)}</td><td class="small">${esc(c.length)}</td><td>${c.nullable ? '✓' : ''}</td><td class="small">${ylink(c.model)}</td></tr>`).join('')}</table></div>` : ''}
      <div class="grid2" style="margin-top:8px">${T.writes.length ? `<div><h2>Gravada por</h2><div class="card">${uniq(T.writes).map(id => `<div>${rlink(id)}</div>`).join('')}</div></div>` : ''}
      ${T.reads.length ? `<div><h2>Lida por</h2><div class="card">${uniq(T.reads).map(id => `<div>${rlink(id)}</div>`).join('')}</div></div>` : ''}</div>
      ${Object.keys(co).length ? `<h2>Tabelas usadas em conjunto</h2><div class="row" style="flex-wrap:wrap">${Object.entries(co).sort((a, b) => b[1] - a[1]).slice(0, 24).map(([t, n]) => `${tlink(t)}<span class="dim small">×${n}</span>`).join(' ')}</div>` : ''}
    </div></div>`;
  }
  $('#main').innerHTML = `<aside class="side"><div class="filters"><input id="tq" placeholder="Tabela, coluna ou modelo…" value="${esc(LS.get('tq', ''))}">
    <div class="row" style="margin:0"><select id="tSort" style="flex:1"><option value="name">A–Z</option><option value="use">Mais usadas</option><option value="write">Mais gravadas</option></select></div>
    <label class="small"><input type="checkbox" id="tUsed" ${used ? 'checked' : ''}> só tabelas usadas por rotas</label></div>
    <div class="list"><div class="small dim" style="padding:6px 12px">${list.length} tabelas</div>${list.map(t => `<div class="item ${SEL.table === t.name ? 'sel' : ''}" data-t="${esc(t.name)}"><span class="p">${esc(t.name)}</span>${t.writes.length ? `<span class="op W">${uniq(t.writes).length}</span>` : ''}${t.reads.length ? `<span class="op R">${uniq(t.reads).length}</span>` : ''}</div>`).join('')}</div></aside>
    <section class="center">${detail}</section>`;
  document.querySelectorAll('[data-tt]').forEach(b => b.onclick = () => { TTAB = b.dataset.tt; renderTables() });
  if (T && TTAB !== 'struct') renderTableDb(T);
  $('#tSort').value = sort; $('#tSort').onchange = e => { LS.set('tSort', e.target.value); renderTables() };
  document.querySelectorAll('[data-t]').forEach(d => d.onclick = () => { SEL.table = d.dataset.t; renderTables() });
  $('#tUsed').onchange = e => { LS.set('tUsed', e.target.checked); renderTables() };
  $('#colq') && ($('#colq').oninput = e => { const v = e.target.value.toLowerCase(); document.querySelectorAll('#coltbl tr[data-c]').forEach(tr => tr.style.display = tr.dataset.c.includes(v) ? '' : 'none') });
  const tq = $('#tq'); tq.oninput = () => { LS.set('tq', tq.value); clearTimeout(tq._t); tq._t = setTimeout(() => { renderTables(); const n = $('#tq'); n.focus(); n.setSelectionRange(n.value.length, n.value.length) }, 200) };
}

/* =================== TIPOS =================== */
function renderTypes() {
  const q = LS.get('yq', '').toLowerCase(), kind = LS.get('ykind', '');
  const all = Object.values(DATA.types).filter(t => (!kind || t.kind === kind) && (!q || t.name.toLowerCase().includes(q) || t.properties.some(p => p.name.toLowerCase().includes(q))));
  const T = DATA.types[SEL.type] || null;
  let detail = '<div class="empty">Selecione um tipo.</div>';
  if (T) {
    const usedBy = Object.values(DATA.types).filter(x => x.properties.some(p => p.ref === T.name));
    const roles = { entrada: [], 'saída': [], modelo: [] };
    T.usedIn.forEach(u => roles[u.role]?.push(u.route));
    detail = `<div class="pad"><div class="hero"><div class="title">◆ ${esc(T.name)}</div>
      <div class="chips"><span class="chip">${esc(T.kind)}</span>${T.table ? tlink(T.table) : ''}${T.bases.map(b => `<span class="chip">herda ${typeText(b)}</span>`).join('')}${vscode(T.abspath, T.line) ? `<a class="chip" href="${vscode(T.abspath, T.line)}">${esc(T.file)} ↗</a>` : ''}${fullGraph().byId.has('y:' + T.name) ? maplink('y:' + T.name) : ''}</div>
      <div class="muted small" style="margin-top:6px">${esc(T.namespace)}</div></div>
      <h2>Propriedades (${T.properties.length})</h2><div class="tbl"><table><tr><th>JSON</th><th>Tipo</th><th>Nulo</th><th>Regras</th><th>Descrição</th></tr>${T.properties.map(p => `<tr><td><code>${esc(p.name)}</code></td><td class="mono small" style="color:var(--acc)">${typeText(p.type)}</td><td>${p.nullable ? '✓' : ''}</td><td class="small" style="color:var(--media)">${p.rules.map(esc).join(', ')}</td><td class="small muted" translate="no">${esc(p.description)}</td></tr>`).join('')}</table></div>
      ${Object.entries(roles).filter(([, v]) => v.length).map(([k, v]) => `<h2>Usado como ${k} em</h2><div class="card">${uniq(v).map(id => `<div>${rlink(id)}</div>`).join('')}</div>`).join('')}
      ${usedBy.length ? `<h2>Referenciado por</h2><div class="row" style="flex-wrap:wrap">${usedBy.map(x => `<span class="chip">${ylink(x.name)}</span>`).join(' ')}</div>` : ''}
    </div>`;
  }
  $('#main').innerHTML = `<aside class="side"><div class="filters"><input id="yq" placeholder="Tipo ou propriedade…" value="${esc(LS.get('yq', ''))}">
    <select id="ykind"><option value="">Todos</option><option value="viewmodel">ViewModels</option><option value="model">Modelos (tabela)</option><option value="dto">Outros DTOs</option></select></div>
    <div class="list"><div class="small dim" style="padding:6px 12px">${all.length} tipos</div>${all.map(t => `<div class="item ${SEL.type === t.name ? 'sel' : ''}" data-y="${esc(t.name)}"><span class="p">${esc(t.name)}</span><span class="sub">${t.usedIn.length}</span></div>`).join('')}</div></aside>
    <section class="center">${detail}</section>`;
  $('#ykind').value = kind;
  document.querySelectorAll('[data-y]').forEach(d => d.onclick = () => { SEL.type = d.dataset.y; renderTypes() });
  $('#ykind').onchange = e => { LS.set('ykind', e.target.value); renderTypes() };
  const yq = $('#yq'); yq.oninput = () => { LS.set('yq', yq.value); clearTimeout(yq._t); yq._t = setTimeout(() => { renderTypes(); const n = $('#yq'); n.focus(); n.setSelectionRange(n.value.length, n.value.length) }, 200) };
}

/* =================== AMBIENTES (por projeto) =================== */
const envKey = () => 'envs.' + PID, envIdxKey = () => 'envIdx.' + PID;
function initEnvs(first) {
  let e = LS.get(envKey(), null);
  if (!e && PID === PROJECTS[0]?.id) e = LS.get('envs', null);
  if (!e || !e.length) {
    const servers = DATA.servers?.length ? DATA.servers : ['http://localhost:7000'];
    e = servers.slice(0, 3).map((u, i) => ({ name: i ? u.replace(/^https?:\/\//, '') : 'Local', vars: { baseUrl: u }, headers: Object.fromEntries((DATA.auth?.headers || []).map(h => [h.name, '{{' + h.name.toLowerCase() + '}}'])) }));
    e.forEach(x => (DATA.auth?.headers || []).forEach(h => x.vars[h.name.toLowerCase()] = ''));
  }
  LS.set(envKey(), e);
  renderEnvSel();
}
const curEnv = () => { const e = LS.get(envKey(), []); return e[LS.get(envIdxKey(), 0)] || e[0] || { vars: {}, headers: {} } };
function renderEnvSel() { const e = LS.get(envKey(), []); $('#envSel').innerHTML = e.map((x, i) => `<option translate="no" value="${i}">${esc(x.name)}</option>`).join(''); $('#envSel').value = LS.get(envIdxKey(), 0) }
$('#envSel').onchange = e => { LS.set(envIdxKey(), +e.target.value); if (VIEW === 'routes') renderClient() };
const interp = s => String(s ?? '').replace(/\{\{\s*([\w.-]+)\s*\}\}/g, (m, k) => { const v = curEnv().vars?.[k]; return v == null ? m : v });
function kvEditor(el, obj, onch) {
  el.innerHTML = '';
  Object.entries(obj).forEach(([k, v]) => {
    const r = document.createElement('div'); r.className = 'kv'; r.style.gridTemplateColumns = '1fr 1.6fr 28px';
    r.innerHTML = `<input type="text" value="${esc(k)}"><input type="text" value="${esc(v)}"><button>×</button>`;
    const [ik, iv, b] = r.children;
    ik.onchange = () => { delete obj[k]; k = ik.value; obj[k] = iv.value; onch() };
    iv.oninput = () => { obj[k] = iv.value; onch() }; b.onclick = () => { delete obj[k]; onch(); kvEditor(el, obj, onch) };
    el.appendChild(r)
  });
}
$('#envEdit').onclick = () => {
  if (!PID) return;
  const e = LS.get(envKey(), []); let di = LS.get(envIdxKey(), 0);
  const save = () => LS.set(envKey(), e);
  const draw = () => {
    const x = e[di]; if (!x) return;
    $('#envDlgSel').innerHTML = e.map((x, i) => `<option translate="no" value="${i}">${esc(x.name)}</option>`).join(''); $('#envDlgSel').value = di;
    $('#envName').value = x.name; kvEditor($('#envVars'), x.vars, save); kvEditor($('#envHdrs'), x.headers, save)
  };
  $('#envDlgSel').onchange = ev => { di = +ev.target.value; draw() };
  $('#envName').oninput = ev => { e[di].name = ev.target.value; save() };
  $('#envNew').onclick = () => { e.push({ name: 'Novo', vars: { baseUrl: 'http://localhost:7000' }, headers: {} }); di = e.length - 1; save(); draw() };
  $('#envDup').onclick = () => { e.push(JSON.parse(JSON.stringify({ ...e[di], name: e[di].name + ' (cópia)' }))); di = e.length - 1; save(); draw() };
  $('#envDel').onclick = async () => { if (e.length < 2) return toast('Precisa existir pelo menos um ambiente'); if (await uiConfirm({ title: 'Excluir ambiente?', msg: `O ambiente “${esc(e[di].name)}” e suas variáveis serão apagados deste navegador.`, ok: 'Excluir', danger: true })) { e.splice(di, 1); di = 0; save(); draw() } };
  $('#envAddVar').onclick = () => { e[di].vars['nova'] = ''; save(); draw() };
  $('#envAddHdr').onclick = () => { e[di].headers['X-Header'] = ''; save(); draw() };
  $('#envClose').onclick = () => { $('#envDlg').close(); LS.set(envIdxKey(), di); renderEnvSel(); if (VIEW === 'routes') renderClient() };
  draw(); $('#envDlg').showModal();
};

/* =================== IA (config) =================== */
const LINK = (u, t) => `<a href="${u}" target="_blank" rel="noopener" translate="no">${t}</a>`;
const KEYSTEP = 'Copie a chave e cole no campo abaixo. Ela fica salva só neste computador, sem criptografia.';
const PRESET_INFO = {
  ollama: ['Ollama', 'No seu PC · grátis, sem conta. O código não sai da máquina.', [`Baixe e instale em ${LINK('https://ollama.com/download', 'ollama.com')}.`, 'No terminal, baixe um modelo (cerca de 5 GB):<code class="cmd">ollama pull qwen2.5-coder:7b</code>', 'Clique em <b>Testar conexão</b>. Pede uns 8 GB de memória livre.']],
  lmstudio: ['LM Studio', 'No seu PC · grátis, com janela para escolher modelos.', [`Baixe e instale em ${LINK('https://lmstudio.ai', 'lmstudio.ai')}.`, 'Baixe e carregue um modelo dentro do programa.', 'Na aba Developer, ligue o servidor e clique em <b>Testar conexão</b>.']],
  groq: ['Groq', 'Na nuvem · plano grátis, muito rápido. O código é enviado para o provedor.', [`Crie uma conta e gere a chave em ${LINK('https://console.groq.com/keys', 'console.groq.com/keys')}.`, KEYSTEP, 'Clique em <b>Testar conexão</b>.']],
  gemini: ['Google Gemini', 'Na nuvem · plano grátis com conta Google. O código é enviado para o provedor.', [`Entre com a conta Google e gere a chave em ${LINK('https://aistudio.google.com/apikey', 'aistudio.google.com/apikey')}.`, KEYSTEP, 'Clique em <b>Testar conexão</b>.']],
  openrouter: ['OpenRouter', 'Na nuvem · vários modelos grátis. O código é enviado para o provedor.', [`Crie uma conta e gere a chave em ${LINK('https://openrouter.ai/settings/keys', 'openrouter.ai/settings/keys')}.`, KEYSTEP, 'Clique em <b>Testar conexão</b> e escolha um modelo que termina em “:free”.']],
};
let AICFG = null;
const loadAiCfg = async () => { try { AICFG = await (await fetch('/api/ai/config')).json() } catch { } return AICFG };
loadAiCfg();
$('#aiEdit').onclick = async () => {
  const c = await loadAiCfg(); if (!c) return toast('O RouteDoc não respondeu.');
  let preset = c.preset || 'ollama', ready = c.ready, run = 0;
  const local = () => preset === 'ollama' || preset === 'lmstudio', hasKey = () => c.keys.includes(preset);
  const msg = (k, t) => { $('#aiMsg').innerHTML = t ? `<div class="${k === 'ok' ? 'okbox' : 'warnbox'}">${t}</div>` : '' };
  const dirty = () => { ready = false; run++; msg() };
  const body = () => ({ preset, provider: c.presets[preset].provider, base_url: $('#aiUrl').value, model: $('#aiModel').value, api_key: $('#aiKey').value });
  const draw = () => {
    $('#aiPresets').innerHTML = Object.entries(PRESET_INFO).map(([k, [t, d]]) => `<button type="button" class="aiopt ${k === preset ? 'on' : ''}" aria-pressed="${k === preset}" data-p="${k}"><b translate="no">${t}</b><span class="muted">${d}</span></button>`).join('');
    document.querySelectorAll('.aiopt').forEach(o => o.onclick = () => { if (preset === o.dataset.p) return; preset = o.dataset.p; $('#aiUrl').value = c.presets[preset].base_url; $('#aiModel').value = c.models[preset] || c.presets[preset].model; $('#aiKey').value = ''; $('#aiModels').innerHTML = ''; dirty(); draw() });
    $('#aiSteps').innerHTML = `<ol>${PRESET_INFO[preset][2].map(x => `<li>${x}</li>`).join('')}</ol>`;
    $('#aiKeyRow').style.display = local() ? 'none' : '';
    $('#aiKey').placeholder = hasKey() ? tr('chave salva (deixe em branco para manter)') : tr('cole a chave aqui');
  };
  $('#aiUrl').value = c.base_url; $('#aiModel').value = c.model; $('#aiKey').value = ''; $('#aiModels').innerHTML = '';
  ['#aiUrl', '#aiModel', '#aiKey'].forEach(q => $(q).oninput = dirty);
  $('#aiModels').onchange = e => { if (e.target.value) { $('#aiModel').value = e.target.value; dirty() } };
  draw(); msg('ok', ready ? '✓ Funcionando com a configuração atual.' : '');
  $('#aiTest').onclick = async () => {
    const me = ++run, b = $('#aiTest'); b.disabled = true; b.innerHTML = '<span class="spinner"></span> testando…'; msg();
    let r; try { r = await postJson('/api/ai/test', body()) } catch { r = { ok: false, models: [], error: 'O RouteDoc não respondeu.' } }
    b.disabled = false; b.textContent = 'Testar conexão'; if (me !== run) return;
    ready = r.ok; if (r.models.length) $('#aiModels').innerHTML = `<option value="">Modelos disponíveis (${r.models.length})…</option>` + r.models.map(m => `<option translate="no">${esc(m)}</option>`).join('');
    msg(r.ok ? 'ok' : 'no', r.ok ? '✓ Funcionou! Clique em <b>Salvar</b> e abra a aba <b>Resumo IA</b> de uma rota.' : esc(r.error));
  };
  $('#aiCancel').onclick = () => $('#aiDlg').close();
  $('#aiSave').onclick = async () => {
    AICFG = await postJson('/api/ai/config', { ...body(), ready });
    $('#aiDlg').close(); toast(ready ? 'IA pronta para usar' : 'Configuração salva, mas ainda não testada'); if (VIEW === 'routes' && DATA) renderRoute();
  };
  $('#aiDlg').showModal();
};

/* =================== CLIENTE HTTP =================== */
function reqState(r) {
  const all = LS.get('reqs', {});
  return all[r.id] || {
    path: Object.fromEntries(r.pathParams.map(p => [p.name, ''])),
    query: r.queryParams.map(p => ({ on: !!p.required, k: p.name, v: p.default && p.default !== 'null' ? String(p.default).replace(/"/g, '') : '' })),
    headers: [{ on: true, k: 'Content-Type', v: 'application/json' }, ...r.headerParams.map(h => ({ on: true, k: h.name, v: '' }))],
    body: r.body && !r.body.form ? JSON.stringify(r.body.example, null, 2) : '', captures: [],
  };
}
function saveReq(r, st) { const all = LS.get('reqs', {}); all[r.id] = st; LS.set('reqs', all) }
function buildReq(r, st) {
  const path = r.path.replace(/\{(\w+)\}/g, (m, k) => encodeURIComponent(interp(st.path[k] ?? '')));
  const qs = st.query.filter(q => q.on && q.k).map(q => encodeURIComponent(q.k) + '=' + encodeURIComponent(interp(q.v))).join('&');
  const headers = {};
  Object.entries(curEnv().headers || {}).forEach(([k, v]) => { const iv = interp(v); if (iv && !/\{\{/.test(iv)) headers[k] = iv });
  st.headers.filter(h => h.on && h.k).forEach(h => headers[h.k] = interp(h.v));
  const url = interp('{{baseUrl}}').replace(/\/$/, '') + path + (qs ? '?' + qs : '');
  const body = ['GET', 'DELETE'].includes(r.method) && !st.body.trim() ? undefined : interp(st.body);
  return { method: r.method, url, headers, body };
}
const curl = q => `curl -k -X ${q.method} '${q.url}'` + Object.entries(q.headers).map(([k, v]) => ` \\\n  -H '${k}: ${v}'`).join('') + (q.body ? ` \\\n  --data '${q.body.replace(/'/g, "'\\''")}'` : '');
function rowsEditor(el, rows, onch) {
  el.innerHTML = '';
  rows.forEach((x, i) => {
    const d = document.createElement('div'); d.className = 'kv';
    d.innerHTML = `<input type="checkbox" ${x.on ? 'checked' : ''}><input type="text" placeholder="chave" value="${esc(x.k)}"><input type="text" placeholder="valor ou {{var}}" value="${esc(x.v)}"><button>×</button>`;
    const [c, k, v, b] = d.children; c.onchange = () => { x.on = c.checked; onch() }; k.oninput = () => { x.k = k.value; onch() }; v.oninput = () => { x.v = v.value; x.on = true; c.checked = true; onch() };
    b.onclick = () => { rows.splice(i, 1); onch(); rowsEditor(el, rows, onch) }; el.appendChild(d)
  });
  const add = document.createElement('button'); add.textContent = '+ adicionar'; add.className = 'small'; add.onclick = () => { rows.push({ on: true, k: '', v: '' }); onch(); rowsEditor(el, rows, onch) }; el.appendChild(add);
}
const getPath = (o, p) => p.split('.').reduce((a, k) => a == null ? a : a[/^\d+$/.test(k) ? +k : k], o);
function setVar(k, v) { const e = LS.get(envKey(), []); const i = LS.get(envIdxKey(), 0); e[i].vars[k] = typeof v === 'object' ? JSON.stringify(v) : String(v); LS.set(envKey(), e) }
function renderClient() {
  if (!$('#ctabs')) return;
  const tabs = [['req', 'Requisição'], ['resp', 'Resposta'], ['hist', 'Histórico']];
  // o cliente pode ser recolhido para dar espaço à explicação da rota (útil em telas menores)
  const off = LS.get('clientOff', innerWidth < 1360);
  $('.client').classList.toggle('off', off);
  if (off) {
    $('#ctabs').innerHTML = `<button class="cexp" id="cexp" title="Mostrar o cliente HTTP">‹ Cliente HTTP</button>`;
    $('#cpane').innerHTML = '';
    $('#cexp').onclick = () => { LS.set('clientOff', false); renderClient() };
    return;
  }
  $('#ctabs').innerHTML = tabs.map(([k, l]) => `<button class="${CTAB === k ? 'on' : ''}" data-k="${k}">${l}</button>`).join('') + `<span class="sp"></span><button class="ccol" id="ccol" title="Recolher o cliente HTTP">›</button>`;
  $('#ctabs').querySelectorAll('button[data-k]').forEach(b => b.onclick = () => { CTAB = b.dataset.k; renderClient() });
  $('#ccol').onclick = () => { LS.set('clientOff', true); renderClient() };
  const P = $('#cpane');
  if (CTAB === 'hist') {
    const h = LS.get('history', []).filter(x => DATA.routes.some(r => r.id === x.id));
    P.innerHTML = `<div class="cbody">${h.length ? `<div class="row"><span class="sp"></span><button class="small" id="hclr">Limpar</button></div>` : ''}${h.map((x, i) => `<div class="hist" data-i="${i}"><span class="m ${x.method}">${x.method}</span><span class="st ${x.status < 400 ? 'ok' : 'bad'}">${x.status ?? 'ERR'}</span><span style="flex:1;overflow:hidden;text-overflow:ellipsis">${esc(x.url)}</span><span class="dim">${x.ms}ms</span></div>`).join('') || '<div class="empty">Sem requisições ainda.</div>'}</div>`;
    P.querySelectorAll('.hist').forEach(d => d.onclick = () => { const x = h[+d.dataset.i]; const r = DATA.routes.find(r => r.id === x.id); if (r) { LAST[r.id] = x.res; CUR = r; CTAB = 'resp'; renderRouteList(); renderRoute(); renderClient() } });
    $('#hclr') && ($('#hclr').onclick = () => { LS.set('history', []); renderClient() });
    return;
  }
  if (!CUR) { P.innerHTML = '<div class="empty">Selecione uma rota para testar.</div>'; return }
  const r = CUR, st = reqState(r);
  if (CTAB === 'resp') {
    const x = LAST[r.id];
    if (!x) { P.innerHTML = '<div class="empty">Envie a requisição para ver a resposta.</div>'; return }
    let pretty = x.body, json = null; try { json = JSON.parse(x.body); pretty = JSON.stringify(json, null, 2) } catch { }
    P.innerHTML = `<div class="cbody">${x.error ? `<div class="warnbox"><b>${FAIL_WHY[x.kind] || FAIL_WHY.other}</b><div class="small dim" style="margin-top:6px" translate="no">${esc(x.error)}</div></div>` : `<div class="row"><span class="st ${x.status < 400 ? 'ok' : 'bad'}">${x.status} ${esc(x.reason || '')}</span><span class="muted small">${x.ms} ms · ${(x.size / 1024).toFixed(1)} KB</span><span class="sp"></span><button class="small" id="cpy">Copiar</button></div>
    <h2>Encadear: capturar valor para variável</h2>
    <div class="row"><input id="capP" placeholder="caminho JSON (ex: data.token)" style="flex:1"><input id="capV" placeholder="variável" style="width:110px"><button id="capB">Salvar</button></div>
    ${st.captures.length ? `<div class="small muted">Automático a cada envio: ${st.captures.map(c => `<code>${esc(c.p)} → {{${esc(c.v)}}}</code>`).join(' ')} · <a id="capClr">limpar</a></div>` : ''}
    <h2>Corpo</h2><pre style="max-height:none">${hl(pretty)}</pre>
    <details><summary class="small muted">Cabeçalhos da resposta</summary><pre>${esc(Object.entries(x.headers || {}).map(([k, v]) => k + ': ' + v).join('\n'))}</pre></details>`}</div>`;
    $('#cpy') && ($('#cpy').onclick = () => { navigator.clipboard.writeText(pretty); toast('Copiado') });
    $('#capB') && ($('#capB').onclick = () => {
      const p = $('#capP').value.trim(), v = $('#capV').value.trim(); if (!p || !v) return;
      const val = getPath(json, p); if (val === undefined) { toast('Caminho não encontrado'); return }
      setVar(v, val); st.captures.push({ p, v }); saveReq(r, st); toast(`{{${v}}} = ${String(val).slice(0, 40)}`); renderClient()
    });
    $('#capClr') && ($('#capClr').onclick = () => { st.captures = []; saveReq(r, st); renderClient() });
    return;
  }
  const missing = Object.entries(curEnv().headers || {}).filter(([, v]) => { const x = interp(v); return !x || /\{\{/.test(x) }).map(([k]) => k);
  P.innerHTML = `<div class="urlbar"><span class="m ${r.method}">${r.method}</span><input id="urlPrev" readonly><button class="primary" id="send">Enviar</button></div>
  <div class="cbody">
  ${missing.length && !r.public ? `<div class="warnbox">Cabeçalhos sem valor no ambiente “${esc(curEnv().name)}”: ${missing.map(m => `<code>${esc(m)}</code>`).join(' ')} · <a id="goEnv">configurar</a></div>` : ''}
  ${r.pathParams.length ? `<h2>Parâmetros de rota</h2>` + r.pathParams.map(p => `<div class="row"><code style="min-width:110px">${esc(p.name)}</code><input data-pp="${esc(p.name)}" value="${esc(st.path[p.name] || '')}" placeholder="${esc(p.type)} · aceita {{var}}" style="flex:1"></div>`).join('') : ''}
  <h2>Query</h2><div id="qEd"></div>
  <h2>Cabeçalhos <span class="dim" style="text-transform:none;letter-spacing:0">+ globais do ambiente</span></h2><div id="hEd"></div>
  ${r.body ? `<h2>Corpo ${r.body.form ? '(multipart: use o cURL)' : 'JSON'} · <a id="bReset" style="text-transform:none;letter-spacing:0">restaurar exemplo</a></h2><textarea id="bEd" spellcheck="false">${esc(st.body)}</textarea>` : ''}
  <h2>cURL · <a id="cpCurl" style="text-transform:none;letter-spacing:0">copiar</a></h2><pre id="curl"></pre>
  </div>`;
  const upd = () => { saveReq(r, st); const q = buildReq(r, st); $('#urlPrev').value = q.url; $('#curl').textContent = curl(q) };
  rowsEditor($('#qEd'), st.query, upd); rowsEditor($('#hEd'), st.headers, upd);
  P.querySelectorAll('[data-pp]').forEach(i => i.oninput = () => { st.path[i.dataset.pp] = i.value; upd() });
  $('#bEd') && ($('#bEd').oninput = e => { st.body = e.target.value; upd() });
  $('#bReset') && ($('#bReset').onclick = () => { st.body = JSON.stringify(r.body.example, null, 2); $('#bEd').value = st.body; upd() });
  $('#goEnv') && ($('#goEnv').onclick = () => $('#envEdit').click());
  $('#cpCurl').onclick = () => { navigator.clipboard.writeText(curl(buildReq(r, st))); toast('cURL copiado') };
  $('#send').onclick = () => send(r, st);
  upd();
}
async function send(r, st) {
  const q = buildReq(r, st); $('#send').innerHTML = '<span class="spinner"></span>';
  let res; try { res = await (await fetch('/api/proxy', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(q) })).json() } catch (e) { res = { error: String(e) } }
  LAST[r.id] = res;
  if (!res.error && st.captures.length) { try { const j = JSON.parse(res.body); st.captures.forEach(c => { const v = getPath(j, c.p); if (v !== undefined) setVar(c.v, v) }) } catch { } }
  const h = LS.get('history', []); h.unshift({ id: r.id, method: q.method, url: q.url, status: res.status, ms: res.ms, at: Date.now(), res }); LS.set('history', h.slice(0, 60));
  CTAB = 'resp'; renderClient();
}

/* =================== EXPORTAÇÕES =================== */
let ISSUE_VIEW = [], ROUTE_VIEW = [];
const routeName = id => { const r = DATA.routes.find(x => x.id === id); return r ? `${r.method} ${r.path}` : id };
function exportIssues(fmt) {
  const L = ISSUE_VIEW, name = `problemas-${slug(DATA.projectName || DATA.project)}-${today()}`;
  const cnt = s => L.filter(i => i.severity === s).length;
  const byRule = {}; L.forEach(i => (byRule[i.title] ??= { s: i.severity, n: 0, d: i.detail }).n++);
  if (fmt === 'json') return download(name + '.json', JSON.stringify(L.map(({ abspath, ...i }) => ({ ...i, routes: i.routes.map(routeName) })), null, 2), 'application/json');
  if (fmt === 'csv') {
    const c = v => `"${String(v ?? '').replace(/"/g, '""').replace(/\s+/g, ' ')}"`;
    const rows = [['Severidade', 'Tipo', 'Onde', 'Arquivo', 'Linha', 'Rotas afetadas', 'Trecho', 'Descrição', 'Correção sugerida']]
      .concat(L.map(i => [SEV[i.severity], i.title, i.where, i.file, i.line, i.routes.map(routeName).join(' | '), i.snippet, i.detail.replace(/`/g, ''), i.fix]));
    return download(name + '.csv', '\ufeff' + rows.map(r => r.map(c).join(';')).join('\r\n'), 'text/csv');
  }
  if (fmt === 'md') {
    let md = `# Relatório de problemas: ${DATA.projectName || DATA.project}\n\n_Gerado pelo RouteDoc em ${new Date().toLocaleString('pt-BR')} · ${DATA.stack}_\n\n`;
    md += `| Severidade | Ocorrências |\n|---|---|\n| 🔴 Alta | ${cnt('alta')} |\n| 🟠 Média | ${cnt('media')} |\n| ⚪ Baixa | ${cnt('baixa')} |\n\n## Resumo por tipo\n\n| Tipo | Severidade | Ocorrências |\n|---|---|---|\n`;
    Object.entries(byRule).sort((a, b) => SEVN[a[1].s] - SEVN[b[1].s] || b[1].n - a[1].n).forEach(([t, x]) => md += `| ${t} | ${SEV[x.s]} | ${x.n} |\n`);
    ['alta', 'media', 'baixa'].forEach(sv => {
      const items = L.filter(i => i.severity === sv); if (!items.length) return;
      md += `\n## ${SEV[sv]} (${items.length})\n`;
      items.forEach((i, k) => {
        md += `\n### ${k + 1}. ${i.title}: \`${i.where}\`\n\n- **Arquivo:** \`${i.file}:${i.line}\`\n- **Rotas afetadas:** ${i.routes.slice(0, 10).map(r => '`' + routeName(r) + '`').join(', ')}${i.routes.length > 10 ? ` (+${i.routes.length - 10})` : ''}\n- **Impacto:** ${i.detail}\n\n\`\`\`csharp\n${i.snippet}\n\`\`\`\n\n<details><summary>Correção sugerida</summary>\n\n\`\`\`csharp\n${i.fix}\n\`\`\`\n</details>\n`;
      });
    });
    return download(name + '.md', md, 'text/markdown');
  }
  const e = esc;
  const html = `<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><title>Relatório de problemas: ${e(DATA.projectName || DATA.project)}</title><style>
  body{font:14px/1.55 "Segoe UI",system-ui,sans-serif;color:#1d2433;max-width:960px;margin:32px auto;padding:0 24px}
  header{display:flex;align-items:center;gap:14px;border-bottom:3px solid #6c7cff;padding-bottom:14px}
  header img{width:44px;height:44px;border-radius:12px} h1{margin:0;font-size:22px} .sub{color:#667085;font-size:13px}
  .kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:22px 0}
  .kpi{border:1px solid #e4e7ec;border-radius:10px;padding:12px 14px}.kpi b{font-size:24px;display:block}.kpi span{color:#667085;font-size:12px}
  table{border-collapse:collapse;width:100%;margin:8px 0 20px}td,th{border-bottom:1px solid #e4e7ec;padding:7px 9px;text-align:left;font-size:13px}th{background:#f8f9fb;font-size:12px;color:#475467}
  h2{font-size:17px;margin:28px 0 10px;border-left:4px solid var(--c);padding-left:10px}
  .it{border:1px solid #e4e7ec;border-left:4px solid var(--c);border-radius:8px;padding:12px 14px;margin:10px 0;break-inside:avoid}
  .it h3{margin:0 0 4px;font-size:14.5px}.meta{color:#667085;font-size:12.5px} code,pre{font-family:Consolas,monospace;font-size:12px}
  pre{background:#f6f8fa;border:1px solid #e4e7ec;border-radius:6px;padding:8px 10px;white-space:pre-wrap;margin:6px 0}
  pre.fix{background:#effaf3;border-color:#b7e4c7} .tag{display:inline-block;font-size:11px;font-weight:700;border-radius:4px;padding:1px 7px;color:#fff;background:var(--c)}
  .alta{--c:#d92d20}.media{--c:#e8762c}.baixa{--c:#7d8aa8} footer{margin-top:40px;color:#98a2b3;font-size:12px;text-align:center}
  .print{position:fixed;top:16px;right:16px;background:#5b7cff;color:#fff;border:0;border-radius:8px;padding:9px 16px;font-weight:600;cursor:pointer}
  @media print{.print{display:none}body{margin:0}}</style></head><body>
  <button class="print" onclick="print()">Salvar em PDF / Imprimir</button>
  <header><img src="${location.origin}/logo.svg"><div><h1>Relatório de problemas: ${e(DATA.projectName || DATA.project)}</h1><div class="sub">${e(DATA.stack)} · ${new Date().toLocaleString('pt-BR')} · ${L.length} ocorrências · gerado pelo RouteDoc</div></div></header>
  <div class="kpis"><div class="kpi alta"><b style="color:#d92d20">${cnt('alta')}</b><span>severidade alta</span></div><div class="kpi"><b style="color:#e8762c">${cnt('media')}</b><span>severidade média</span></div><div class="kpi"><b style="color:#7d8aa8">${cnt('baixa')}</b><span>severidade baixa</span></div><div class="kpi"><b>${uniq(L.flatMap(i => i.routes)).length}</b><span>rotas afetadas</span></div></div>
  <table><tr><th>Tipo</th><th>Severidade</th><th>Ocorrências</th><th>Impacto</th></tr>${Object.entries(byRule).sort((a, b) => SEVN[a[1].s] - SEVN[b[1].s] || b[1].n - a[1].n).map(([t, x]) => `<tr><td><b>${e(t)}</b></td><td><span class="tag ${x.s}">${SEV[x.s]}</span></td><td>${x.n}</td><td>${e(x.d.replace(/`/g, ''))}</td></tr>`).join('')}</table>
  ${['alta', 'media', 'baixa'].map(sv => { const items = L.filter(i => i.severity === sv); return items.length ? `<h2 class="${sv}">${SEV[sv]} (${items.length})</h2>` + items.map((i, k) => `<div class="it ${sv}"><h3>${k + 1}. ${e(i.title)}</h3><div class="meta"><code>${e(i.where)}</code> · <code>${e(i.file)}:${i.line}</code></div><div class="meta">Rotas: ${i.routes.slice(0, 8).map(r => `<code>${e(routeName(r))}</code>`).join(', ')}${i.routes.length > 8 ? ` +${i.routes.length - 8}` : ''}</div><pre>${e(i.snippet)}</pre><div class="meta">Correção sugerida:</div><pre class="fix">${e(i.fix)}</pre></div>`).join('') : '' }).join('')}
  <footer>RouteDoc · análise estática, pode conter falsos positivos. Revise antes de alterar o código.</footer></body></html>`;
  const w = window.open('', '_blank'); if (w) { w.document.write(html); w.document.close() } else download(name + '.html', html, 'text/html');
}
function exportRoutes(fmt) {
  const L = ROUTE_VIEW.length ? ROUTE_VIEW : DATA.routes, nm = slug(DATA.projectName || DATA.project);
  const env = curEnv(), hdrs = Object.keys(env.headers || {});
  const ex = r => r.body && !r.body.form ? JSON.stringify(r.body.example, null, 2) : '';
  if (fmt === 'postman') {
    const groups = {}; L.forEach(r => (groups[r.controller] ??= []).push(r));
    const col = { info: { name: DATA.projectName || DATA.project, description: 'Exportado do RouteDoc', schema: 'https://schema.getpostman.com/json/collection/v2.1.0/collection.json' },
      variable: [{ key: 'baseUrl', value: env.vars?.baseUrl || '' }, ...hdrs.map(h => ({ key: h.toLowerCase(), value: '' }))],
      item: Object.entries(groups).map(([g, rs]) => ({ name: g, item: rs.map(r => ({ name: r.summary || `${r.method} ${r.path}`,
        request: { method: r.method, description: r.description || r.explanation?.join('\n'),
          header: [{ key: 'Content-Type', value: 'application/json' }, ...(r.public ? [] : hdrs.map(h => ({ key: h, value: `{{${h.toLowerCase()}}}` })))],
          url: { raw: '{{baseUrl}}' + r.path.replace(/\{(\w+)\}/g, ':$1'), host: ['{{baseUrl}}'], path: r.path.replace(/\{(\w+)\}/g, ':$1').split('/').filter(Boolean),
            query: r.queryParams.map(q => ({ key: q.name, value: '', disabled: !q.required, description: q.description })), variable: r.pathParams.map(p => ({ key: p.name, value: '' })) },
          ...(ex(r) ? { body: { mode: 'raw', raw: ex(r), options: { raw: { language: 'json' } } } } : {}) } })) })) };
    return download(`${nm}.postman_collection.json`, JSON.stringify(col, null, 2), 'application/json');
  }
  if (fmt === 'insomnia') {
    const res = [{ _id: 'wrk_rd', _type: 'workspace', name: DATA.projectName || DATA.project, scope: 'collection' },
      { _id: 'env_rd', _type: 'environment', parentId: 'wrk_rd', name: 'Base', data: { baseUrl: env.vars?.baseUrl || '', ...Object.fromEntries(hdrs.map(h => [h.toLowerCase(), ''])) } }];
    const gid = {}; let n = 0;
    L.forEach(r => {
      if (!gid[r.controller]) { gid[r.controller] = 'fld_' + (++n); res.push({ _id: gid[r.controller], _type: 'request_group', parentId: 'wrk_rd', name: r.controller }) }
      res.push({ _id: 'req_' + (++n), _type: 'request', parentId: gid[r.controller], name: r.summary || `${r.method} ${r.path}`, description: r.description || '', method: r.method,
        url: '{{ _.baseUrl }}' + r.path.replace(/\{(\w+)\}/g, (m, k) => `{{ _.${k} }}`), body: ex(r) ? { mimeType: 'application/json', text: ex(r) } : {},
        headers: [{ name: 'Content-Type', value: 'application/json' }, ...(r.public ? [] : hdrs.map(h => ({ name: h, value: `{{ _.${h.toLowerCase()} }}` })))],
        parameters: r.queryParams.map(q => ({ name: q.name, value: '', disabled: !q.required })) });
    });
    return download(`${nm}.insomnia.json`, JSON.stringify({ _type: 'export', __export_format: 4, __export_source: 'routedoc', resources: res }, null, 2), 'application/json');
  }
  if (fmt === 'csv') {
    const c = v => `"${String(v ?? '').replace(/"/g, '""')}"`;
    const rows = [['Método', 'Caminho', 'Grupo', 'Resumo', 'Acesso', 'Corpo', 'Lê', 'Grava', 'Problemas altos', 'Problemas médios', 'Etapas', 'Arquivo']]
      .concat(L.map(r => [r.method, r.path, r.controller, r.summary, r.public ? 'pública' : 'autenticada', r.body?.type || '', Object.entries(r.tableOps).filter(x => x[1] === 'R').map(x => x[0]).join(' '), Object.entries(r.tableOps).filter(x => x[1] === 'W').map(x => x[0]).join(' '), r.issues.filter(i => i.severity === 'alta').length, r.issues.filter(i => i.severity === 'media').length, r.flow.length, r.file]));
    return download(`rotas-${nm}-${today()}.csv`, '\ufeff' + rows.map(r => r.map(c).join(';')).join('\r\n'), 'text/csv');
  }
  let md = `# Documentação da API: ${DATA.projectName || DATA.project}\n\n_Gerado pelo RouteDoc em ${new Date().toLocaleString('pt-BR')} · ${L.length} rotas_\n`;
  const groups = {}; L.forEach(r => (groups[r.controller] ??= []).push(r));
  Object.entries(groups).forEach(([g, rs]) => {
    md += `\n## ${g}\n`;
    rs.forEach(r => {
      md += `\n### \`${r.method} ${r.path}\`\n\n${r.summary ? `**${r.summary}**\n\n` : ''}${r.description ? r.description + '\n\n' : ''}- Acesso: ${r.public ? 'pública' : 'autenticada'}\n`;
      if (r.pathParams.length) md += `- Parâmetros de rota: ${r.pathParams.map(p => '`' + p.name + '`').join(', ')}\n`;
      if (r.queryParams.length) md += `- Query: ${r.queryParams.map(p => '`' + p.name + '`' + (p.required ? '*' : '')).join(', ')}\n`;
      const ops = Object.entries(r.tableOps); if (ops.length) md += `- Tabelas: ${ops.map(([t, o]) => `\`${t}\` (${o === 'W' ? 'grava' : 'lê'})`).join(', ')}\n`;
      const steps = r.flow.filter(x => x.depth > 0).slice(0, 12);
      if (steps.length) md += `\n**Fluxo:**\n\n${steps.map((x, k) => `${'   '.repeat(x.depth - 1)}${k + 1}. ${verbOf(x.method)}: \`${x.class.split(' (')[0]}.${x.method}\``).join('\n')}\n`;
      if (ex(r)) md += `\n**Exemplo de corpo:**\n\n\`\`\`json\n${ex(r)}\n\`\`\`\n`;
    });
  });
  download(`api-${nm}-${today()}.md`, md, 'text/markdown');
}
window.exportIssues = exportIssues; window.exportRoutes = exportRoutes;

/* =================== BANCO DE TESTE =================== */
let TTAB = 'struct', DBINFO = null;
async function dbInfo(force) { if (!DBINFO || force) DBINFO = await (await api('/api/db')).json(); return DBINFO }
function gridHtml(res) {
  if (res.error) return `<div class="warnbox">${esc(res.error)}</div>`;
  if (!res.columns?.length) return '<div class="muted small">Consulta sem colunas.</div>';
  return `<div class="small muted" style="margin:6px 0">${res.rows.length} linha(s)${res.truncated ? ' (limitado)' : ''} · ${res.ms} ms</div><div class="grid"><table><tr><th>#</th>${res.columns.map(c => `<th>${esc(c)}</th>`).join('')}</tr>${res.rows.map((r, i) => `<tr><td class="dim">${i + 1}</td>${r.map(v => v === null ? '<td class="null">null</td>' : `<td title="${esc(v)}">${esc(typeof v === 'object' ? JSON.stringify(v) : v)}</td>`).join('')}</tr>`).join('')}</table></div>`;
}
let LASTGRID = null;
async function renderTableDb(T) {
  const el = $('#tdb'); el.innerHTML = '<div class="muted"><span class="spinner"></span> verificando conexão…</div>';
  const info = await dbInfo();
  if (!info.conn) { el.innerHTML = `<div class="card" style="margin-top:14px"><b>Nenhum banco de teste conectado a este projeto.</b><p class="small muted">${info.detected?.length ? 'O RouteDoc achou conexões nos arquivos de configuração do projeto:' : 'Nenhuma connection string encontrada na pasta do projeto. Informe uma conexão de homologação (MySQL, SQL Server, PostgreSQL, Firebird ou SQLite):'}</p>${detectedHtml(info.detected)}<button style="margin-top:8px" onclick="openDbDlg()">Informar outra conexão…</button></div>`; return }
  const drv = info.drivers[info.conn.type];
  if (!drv.installed) { el.innerHTML = `<div class="warnbox" style="margin-top:14px">Driver de ${esc(drv.label)} não instalado. Rode no terminal e reinicie o RouteDoc:<pre>pip install ${esc(drv.pip)}</pre></div>`; return }
  const head = `<div class="toolbar" style="margin-top:14px"><span class="badge-db">● ${esc(drv.label)} · ${esc(info.conn.database)}@${esc(info.conn.host || 'local')}</span>${info.conn.source ? `<span class="small dim">&nbsp;de ${esc(info.conn.source)}</span>` : ''}<span class="sp"></span><button class="small" onclick="openDbDlg()">conexão</button></div>`;
  if (TTAB === 'data') {
    el.innerHTML = head + `<textarea id="sqlEd" class="sqled" spellcheck="false" placeholder="SELECT …"></textarea>
      <div class="row"><button class="primary" id="sqlRun">▶ Executar <span class="small" style="opacity:.7">Ctrl+Enter</span></button><button id="sqlPrev">Prévia 50 linhas</button><button id="sqlCsv" class="ghost">⤓ CSV do resultado</button><span class="sp"></span><span class="small dim">somente leitura · rollback automático</span></div><div id="sqlOut"></div>`;
    const run = async (sql) => {
      $('#sqlOut').innerHTML = '<span class="spinner"></span> consultando…';
      const r = await (await api('/api/db/query', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ sql, p: PID }) })).json();
      LASTGRID = r; $('#sqlOut').innerHTML = gridHtml(r);
    };
    const prev = async () => {
      $('#sqlOut').innerHTML = '<span class="spinner"></span> carregando prévia…';
      const r = await (await api('/api/db/preview?table=' + encodeURIComponent(T.name))).json();
      if (r.sql) $('#sqlEd').value = r.sql; LASTGRID = r; $('#sqlOut').innerHTML = gridHtml(r);
    };
    $('#sqlRun').onclick = () => run($('#sqlEd').value);
    $('#sqlEd').onkeydown = e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); run($('#sqlEd').value) } };
    $('#sqlPrev').onclick = prev;
    $('#sqlCsv').onclick = () => { if (!LASTGRID?.columns) return toast('Rode uma consulta primeiro'); const c = v => `"${String(v ?? '').replace(/"/g, '""')}"`; download(`${T.name}-${today()}.csv`, '\ufeff' + [LASTGRID.columns, ...LASTGRID.rows].map(r => r.map(c).join(';')).join('\r\n'), 'text/csv') };
    prev();
  } else {
    el.innerHTML = head + '<div class="muted"><span class="spinner"></span> lendo colunas do banco…</div>';
    const r = await (await api('/api/db/columns?table=' + encodeURIComponent(T.name))).json();
    if (r.error) { el.innerHTML = head + `<div class="warnbox">${esc(r.error)}</div>`; return }
    if (!r.columns.length) { el.innerHTML = head + `<div class="warnbox">A tabela <code>${esc(T.name)}</code> não foi encontrada neste banco.</div>`; return }
    const db = new Map(r.columns.map(c => [c.name.toLowerCase(), c])), code = new Map(T.columns.map(c => [c.column.toLowerCase(), c]));
    const rows = [];
    T.columns.forEach(c => {
      const d = db.get(c.column.toLowerCase());
      if (!d) rows.push({ k: 'miss', col: c.column, code: c, msg: 'Mapeada no código mas não existe no banco: erro em tempo de execução.' });
      else {
        const warns = [];
        if (d.nullable && !c.nullable && /^(int|long|decimal|double|float|bool|DateTime|short|byte)/i.test(c.type)) warns.push('banco aceita NULL, mas o tipo C# não é anulável: pode quebrar a leitura');
        if (c.length && d.length && +c.length > +d.length) warns.push(`tamanho no código (${c.length}) maior que no banco (${d.length})`);
        rows.push({ k: warns.length ? 'warn' : 'ok', col: c.column, code: c, db: d, msg: warns.join('; ') || 'ok' });
      }
    });
    r.columns.forEach(d => { if (!code.has(d.name.toLowerCase())) rows.push({ k: 'extra', col: d.name, db: d, msg: 'Existe no banco e não está mapeada no código (normal se não for usada).' }) });
    const n = k => rows.filter(x => x.k === k).length;
    el.innerHTML = head + `<div class="stats"><div class="stat"><b class="diff-ok">${n('ok')}</b><span>colunas conferem</span></div><div class="stat"><b class="diff-miss">${n('miss')}</b><span>faltam no banco</span></div><div class="stat"><b class="diff-warn">${n('warn')}</b><span>divergências de tipo/tamanho</span></div><div class="stat"><b class="diff-extra">${n('extra')}</b><span>só no banco</span></div></div>
      <div class="tbl"><table><tr><th>Coluna</th><th>Código (C#)</th><th>Banco</th><th>Situação</th></tr>${rows.sort((a, b) => ['miss', 'warn', 'ok', 'extra'].indexOf(a.k) - ['miss', 'warn', 'ok', 'extra'].indexOf(b.k)).map(x => `<tr><td><code>${esc(x.col)}</code></td><td class="mono small">${x.code ? esc(x.code.type) + (x.code.length ? ` (${esc(x.code.length)})` : '') : '—'}</td><td class="mono small">${x.db ? esc(x.db.type) + (x.db.length ? ` (${x.db.length})` : '') + (x.db.nullable ? ' null' : '') : '—'}</td><td class="small diff-${x.k}">${esc(x.msg)}</td></tr>`).join('')}</table></div>`;
  }
}
async function openDbDlg() {
  const info = await dbInfo(true), c = info.conn || {};
  $('#dbType').innerHTML = Object.entries(info.drivers).map(([k, d]) => `<option value="${k}">${d.label}${d.installed ? '' : ' (driver ausente)'}</option>`).join('');
  $('#dbType').value = c.type || 'mysql'; $('#dbHost').value = c.host || ''; $('#dbPort').value = c.port || ''; $('#dbName').value = c.database || ''; $('#dbUser').value = c.user || ''; $('#dbPass').value = ''; $('#dbMax').value = c.max_rows || 200; $('#dbConnStr').value = ''; $('#dbMsg').textContent = '';
  const drv = () => { const d = info.drivers[$('#dbType').value]; if (!$('#dbPort').value || $('#dbPort').dataset.auto) { $('#dbPort').value = d.port || ''; $('#dbPort').dataset.auto = 1 } $('#dbDriver').innerHTML = d.installed ? `<span class="diff-ok">✓ driver ${esc(d.installed)} instalado</span>` : `<span class="diff-warn">Driver não instalado.</span> No terminal: <code>pip install ${esc(d.pip)}</code> e reinicie o RouteDoc.` };
  $('#dbType').onchange = drv; $('#dbPort').oninput = () => delete $('#dbPort').dataset.auto; drv();
  const payload = () => ({ p: PID, connstr: $('#dbConnStr').value.trim() || undefined, type: $('#dbType').value, host: $('#dbHost').value, port: +$('#dbPort').value || undefined, database: $('#dbName').value, user: $('#dbUser').value, password: $('#dbPass').value, max_rows: +$('#dbMax').value });
  const save = async () => { const r = await (await api('/api/db/config', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload()) })).json(); DBINFO = null; if (r.conn) { $('#dbType').value = r.conn.type; $('#dbHost').value = r.conn.host; $('#dbPort').value = r.conn.port; $('#dbName').value = r.conn.database; $('#dbUser').value = r.conn.user; $('#dbConnStr').value = '' } return r };
  $('#dbSave').onclick = async () => { await save(); $('#dbDlg').close(); toast('Conexão salva'); if (VIEW === 'tables') renderTables() };
  $('#dbTest').onclick = async () => { await save(); $('#dbMsg').innerHTML = '<span class="spinner"></span> testando…'; const r = await (await api('/api/db/test', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ p: PID }) })).json(); $('#dbMsg').innerHTML = r.error ? `<span class="diff-miss">✗ ${esc(r.error)}</span>` : `<span class="diff-ok">✓ conectado em ${r.ms} ms</span>` };
  $('#dbRemove').onclick = async () => { await api('/api/db/config', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ p: PID, remove: true }) }); DBINFO = null; $('#dbDlg').close(); toast('Conexão removida') };
  $('#dbCancel').onclick = () => $('#dbDlg').close();
  let det = $('#dbDet'); if (!det) { det = document.createElement('div'); det.id = 'dbDet'; $('#dbDlg').querySelector('.fgrid2').before(det) }
  det.innerHTML = detectedHtml(info.detected);
  $('#dbDlg').showModal();
}
window.openDbDlg = openDbDlg;
$('#dbEdit').onclick = openDbDlg;

const DBLBL = { mysql: 'MySQL', sqlserver: 'SQL Server', postgres: 'PostgreSQL', firebird: 'Firebird', sqlite: 'SQLite' };
function detectedHtml(list) {
  if (!list?.length) return '';
  return `<div class="det"><div class="small muted">Encontradas na pasta do projeto (clique para usar):</div>${list.map(d => `<button class="detbtn" onclick="useDetected('${d.id}')"><span class="dtag ${d.prod ? 'prod' : d.safe ? 'safe' : ''}">${d.prod ? 'produção' : d.safe ? 'teste' : 'conexão'}</span><b>${esc(DBLBL[d.type] || d.type)}</b> ${esc(d.database)}<span class="dim">@${esc(d.host)}</span><span class="small dim" style="margin-left:auto">${esc(d.file)} · ${esc(d.label)}${d.has_password ? '' : ' · sem senha'}</span></button>`).join('')}<div class="small dim">Confira se é um banco de teste ou homologação. As consultas são só leitura, mas pesam no servidor.</div></div>`;
}
async function useDetected(id) {
  const r = await (await api('/api/db/use', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ p: PID, id }) })).json();
  if (r.error) return toast(r.error);
  DBINFO = null; if ($('#dbDlg').open) $('#dbDlg').close(); toast('Conectado: ' + r.conn.database); if (VIEW === 'tables') renderTables(); updDbBtn();
}
window.useDetected = useDetected;
async function updDbBtn() { try { const i = await dbInfo(); $('#dbEdit').innerHTML = i.conn ? `<span style="color:var(--ok)">●</span> ${esc(String(i.conn.database).split(/[\\/]/).pop().slice(0, 18))}` : (i.detected?.length ? `🗄 Banco <span class="chip">${i.detected.length}</span>` : '🗄 Banco') } catch { } }

/* =================== TEMA E IDIOMA =================== */
const THEME = () => LS.get('theme', matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark');
function applyTheme(t) { document.documentElement.dataset.theme = t; document.querySelector('meta[name=theme-color]').content = t === 'light' ? '#f6f7fb' : '#0d0f14'; $('#themeBtn').title = t === 'light' ? 'Tema escuro' : 'Tema claro'; GRAPH?.draw?.() }
$('#themeBtn').onclick = () => { const t = THEME() === 'light' ? 'dark' : 'light'; LS.set('theme', t); applyTheme(t) };
applyTheme(THEME());

const EN = {
  'Painel': 'Dashboard', 'Rotas': 'Routes', 'Mapa': 'Map', 'Problemas': 'Issues', 'Tabelas': 'Tables', 'Tipos': 'Types', 'Ambientes': 'Environments', 'Banco': 'Database',
  'Buscar tudo…  ( / )': 'Search everything…  ( / )', 'rotas em': 'routes in', 'grupos': 'groups', 'autenticadas / públicas': 'authenticated / public',
  'rotas que gravam dados': 'routes that write data', 'tabelas usadas': 'tables used', 'tipos de entrada/saída': 'input/output types', 'problemas altos': 'high issues',
  'médios': 'medium', 'rotas saudáveis': 'healthy routes', 'Rotas por grupo': 'Routes by group', 'Problemas por tipo': 'Issues by type', 'Tabelas mais usadas': 'Most used tables',
  'Métodos HTTP': 'HTTP methods', 'Rotas mais complexas': 'Most complex routes', 'etapas + decisões': 'steps + decisions', 'Arquivos que mais precisam de atenção': 'Files that need the most attention',
  'Arquivo': 'File', 'Altos': 'High', 'Alta + média': 'High + medium', 'Leitura': 'Read', 'Escrita': 'Write', 'Alta': 'High', 'Média': 'Medium', 'Baixa': 'Low',
  'severidade alta': 'high severity', 'severidade média': 'medium severity', 'severidade baixa': 'low severity', 'rotas': 'routes', 'rota': 'route', 'oc.': 'occ.',
  'Passe o mouse sobre os': 'Hover the', 'para entender cada número. Tudo é clicável e leva ao detalhe.': 'marks to understand each number. Everything is clickable.',
  'Filtrar rotas…': 'Filter routes…', 'Mais filtros': 'More filters', 'Exportar rotas': 'Export routes', 'Exportar': 'Export', 'respeita os filtros': 'respects filters',
  'Relatório de problemas': 'Issue report', 'A exportação respeita os filtros atuais': 'Export respects the current filters', 'ocorrências': 'occurrences', 'ocorrência(s)': 'occurrence(s)',
  'rotas afetadas': 'affected routes', 'Rotas afetadas': 'Affected routes', 'Como corrigir': 'How to fix', 'Todos os tipos': 'All types',
  'Visão geral': 'Overview', 'Completo': 'Full', 'Foco': 'Focus', 'Rótulos': 'Labels', 'Automático': 'Automatic', 'Todos': 'All', 'Nenhum': 'None', 'Ajustar à tela': 'Fit to screen', 'Reorganizar': 'Re-layout',
  'só onde há problemas': 'only where there are issues', 'mostrar itens sem ligação': 'show unlinked items', 'Tabelas compartilhadas por pelo menos': 'Tables shared by at least',
  'Grupos com pelo menos': 'Groups with at least', 'grupo (todas)': 'group (all)', 'Mostrar': 'Show', 'Profundidade': 'Depth',
  'Estrutura e uso': 'Structure & usage', 'Dados (banco de teste)': 'Data (test DB)', 'Conferência código × banco': 'Code × DB check', 'Colunas e tipagem': 'Columns & typing',
  'colunas mapeadas': 'mapped columns', 'rotas que leem': 'routes that read', 'rotas que gravam': 'routes that write', 'colunas anuláveis': 'nullable columns',
  'Coluna': 'Column', 'Tipo': 'Type', 'Tamanho': 'Length', 'Chave': 'Key', 'Situação': 'Status', 'Código': 'Code',
  'Executar': 'Run', 'Prévia 50 linhas': 'Preview 50 rows', 'CSV do resultado': 'Result CSV', 'somente leitura · rollback automático': 'read-only · automatic rollback',
  'Entenda': 'Overview', 'Entrada e saída': 'Input & output', 'Fluxo': 'Flow', 'Resumo IA': 'AI summary', 'Em uma frase': 'In one sentence', 'Você envia': 'You send',
  'O que acontece': 'What happens', 'Dados': 'Data', 'Pode recusar quando': 'May refuse when', 'Devolve': 'Returns', 'Enviar': 'Send', 'Resposta': 'Response',
  'Cabeçalhos': 'Headers', 'Corpo': 'Body', 'Parâmetros': 'Parameters', 'Histórico': 'History', 'Copiar cURL': 'Copy cURL', 'pública': 'public', 'autenticada': 'authenticated',
  'Adicionar projeto': 'Add project', 'Pasta do código': 'Code folder', 'Link da API': 'API link', 'Arquivo Swagger': 'Swagger file', 'Nome': 'Name', 'Cancelar': 'Cancel', 'Abrir': 'Open',
  'Remover projeto atual': 'Remove current project', 'Fechar': 'Close', 'Salvar': 'Save', 'Testar': 'Test', 'Remover conexão': 'Remove connection', 'Banco de teste': 'Test database',
  'Bem-vindo ao RouteDoc': 'Welcome to RouteDoc', 'Abrir pasta do código': 'Open code folder', 'Colar link da API': 'Paste API link', 'Enviar arquivo Swagger': 'Upload Swagger file',
  'APIs encontradas nesta pasta. Escolha qual documentar (a análise usa a pasta inteira para seguir o fluxo):': 'APIs found in this folder. Pick one to document (the whole folder is analyzed to follow the flow):',
  'Todas as APIs da pasta': 'All APIs in the folder', 'procurando APIs nesta pasta…': 'looking for APIs in this folder…', 'Analisando o projeto…': 'Analyzing project…', 'Carregando…': 'Loading…',
  'Encontradas na pasta do projeto (clique para usar):': 'Found in the project folder (click to use):', 'Nenhum banco de teste conectado a este projeto.': 'No test database connected to this project.',
  'Informar outra conexão…': 'Enter another connection…', 'teste': 'test', 'produção': 'production', 'conexão': 'connection', 'colunas conferem': 'columns match',
  'faltam no banco': 'missing in DB', 'divergências de tipo/tamanho': 'type/length mismatches', 'só no banco': 'only in DB', 'Nada encontrado': 'Nothing found', 'Classes (no mapa)': 'Classes (on map)'
};
const ES = {
  'Painel': 'Panel', 'Rotas': 'Rutas', 'Mapa': 'Mapa', 'Problemas': 'Problemas', 'Tabelas': 'Tablas', 'Tipos': 'Tipos', 'Ambientes': 'Entornos', 'Banco': 'Base de datos',
  'Buscar tudo…  ( / )': 'Buscar todo…  ( / )', 'rotas em': 'rutas en', 'grupos': 'grupos', 'autenticadas / públicas': 'autenticadas / públicas',
  'rotas que gravam dados': 'rutas que escriben datos', 'tabelas usadas': 'tablas usadas', 'tipos de entrada/saída': 'tipos de entrada/salida', 'problemas altos': 'problemas altos',
  'médios': 'medios', 'rotas saudáveis': 'rutas saludables', 'Rotas por grupo': 'Rutas por grupo', 'Problemas por tipo': 'Problemas por tipo', 'Tabelas mais usadas': 'Tablas más usadas',
  'Métodos HTTP': 'Métodos HTTP', 'Rotas mais complexas': 'Rutas más complejas', 'etapas + decisões': 'pasos + decisiones', 'Arquivos que mais precisam de atenção': 'Archivos que más necesitan atención',
  'Arquivo': 'Archivo', 'Altos': 'Altos', 'Alta + média': 'Alta + media', 'Leitura': 'Lectura', 'Escrita': 'Escritura', 'Alta': 'Alta', 'Média': 'Media', 'Baixa': 'Baja',
  'severidade alta': 'severidad alta', 'severidade média': 'severidad media', 'severidade baixa': 'severidad baja', 'rotas': 'rutas', 'rota': 'ruta', 'oc.': 'oc.',
  'Passe o mouse sobre os': 'Pase el mouse sobre los', 'para entender cada número. Tudo é clicável e leva ao detalhe.': 'para entender cada número. Todo es clicable.',
  'Filtrar rotas…': 'Filtrar rutas…', 'Mais filtros': 'Más filtros', 'Exportar rotas': 'Exportar rutas', 'Exportar': 'Exportar', 'respeita os filtros': 'respeta los filtros',
  'Relatório de problemas': 'Informe de problemas', 'A exportação respeita os filtros atuais': 'La exportación respeta los filtros actuales', 'ocorrências': 'ocurrencias', 'ocorrência(s)': 'ocurrencia(s)',
  'rotas afetadas': 'rutas afectadas', 'Rotas afetadas': 'Rutas afectadas', 'Como corrigir': 'Cómo corregir', 'Todos os tipos': 'Todos los tipos', 'rotas com problema alto': 'rutas con problema alto',
  'Visão geral': 'Visión general', 'Completo': 'Completo', 'Foco': 'Foco', 'Rótulos': 'Etiquetas', 'Automático': 'Automático', 'Todos': 'Todos', 'Nenhum': 'Ninguno', 'Ajustar à tela': 'Ajustar a pantalla', 'Reorganizar': 'Reorganizar',
  'só onde há problemas': 'solo donde hay problemas', 'mostrar itens sem ligação': 'mostrar ítems sin vínculo', 'Tabelas compartilhadas por pelo menos': 'Tablas compartidas por al menos',
  'Grupos com pelo menos': 'Grupos con al menos', 'grupo (todas)': 'grupo (todas)', 'Mostrar': 'Mostrar', 'Profundidade': 'Profundidad',
  'Estrutura e uso': 'Estructura y uso', 'Dados (banco de teste)': 'Datos (BD de prueba)', 'Conferência código × banco': 'Verificación código × BD', 'Colunas e tipagem': 'Columnas y tipos',
  'colunas mapeadas': 'columnas mapeadas', 'rotas que leem': 'rutas que leen', 'rotas que gravam': 'rutas que escriben', 'colunas anuláveis': 'columnas anulables',
  'Coluna': 'Columna', 'Tipo': 'Tipo', 'Tamanho': 'Tamaño', 'Chave': 'Clave', 'Situação': 'Estado', 'Código': 'Código',
  'Executar': 'Ejecutar', 'Prévia 50 linhas': 'Vista previa 50 filas', 'CSV do resultado': 'CSV del resultado', 'somente leitura · rollback automático': 'solo lectura · rollback automático',
  'Entenda': 'Entender', 'Entrada e saída': 'Entrada y salida', 'Fluxo': 'Flujo', 'Resumo IA': 'Resumen IA', 'Em uma frase': 'En una frase', 'Você envia': 'Usted envía',
  'O que acontece': 'Qué sucede', 'Dados': 'Datos', 'Pode recusar quando': 'Puede rechazar cuando', 'Devolve': 'Devuelve', 'Enviar': 'Enviar', 'Resposta': 'Respuesta',
  'Cabeçalhos': 'Encabezados', 'Corpo': 'Cuerpo', 'Parâmetros': 'Parámetros', 'Histórico': 'Historial', 'Copiar cURL': 'Copiar cURL', 'pública': 'pública', 'autenticada': 'autenticada',
  'Adicionar projeto': 'Agregar proyecto', 'Pasta do código': 'Carpeta del código', 'Link da API': 'Enlace de la API', 'Arquivo Swagger': 'Archivo Swagger', 'Nome': 'Nombre', 'Cancelar': 'Cancelar', 'Abrir': 'Abrir',
  'Remover projeto atual': 'Quitar proyecto actual', 'Fechar': 'Cerrar', 'Salvar': 'Guardar', 'Testar': 'Probar', 'Remover conexão': 'Quitar conexión', 'Banco de teste': 'BD de prueba',
  'Abrir pasta do código': 'Abrir carpeta del código', 'Colar link da API': 'Pegar enlace de la API', 'Enviar arquivo Swagger': 'Subir archivo Swagger',
  'Todas as APIs da pasta': 'Todas las APIs de la carpeta', 'procurando APIs nesta pasta…': 'buscando APIs en esta carpeta…', 'Analisando o projeto…': 'Analizando el proyecto…', 'Carregando…': 'Cargando…',
  'Nenhum banco de teste conectado a este projeto.': 'Ninguna BD de prueba conectada a este proyecto.', 'Informar outra conexão…': 'Indicar otra conexión…', 'teste': 'prueba', 'produção': 'producción',
  'colunas conferem': 'columnas coinciden', 'faltam no banco': 'faltan en la BD', 'divergências de tipo/tamanho': 'diferencias de tipo/tamaño', 'só no banco': 'solo en la BD', 'Nada encontrado': 'Nada encontrado',
  'Projetos': 'Proyectos', 'Gerenciar projetos…': 'Gestionar proyectos…', 'sua API explicada': 'su API explicada', 'sua API explicada: rotas, fluxo, dados e riscos': 'su API explicada: rutas, flujo, datos y riesgos',
  'Como os problemas são estimados e quanto confiar': 'Cómo se estiman los problemas y cuánto confiar', 'Como este problema é detectado': 'Cómo se detecta este problema', 'Confiabilidade': 'Confiabilidad',
  'Problema': 'Problema', 'Como é detectado': 'Cómo se detecta', 'alta': 'alta', 'média': 'media', 'baixa': 'baja', 'Abrir pasta': 'Abrir carpeta', 'pasta': 'carpeta', 'Remover': 'Quitar'
};
Object.assign(EN, { 'Projetos': 'Projects', 'Gerenciar projetos…': 'Manage projects…', 'sua API explicada': 'your API explained', 'sua API explicada: rotas, fluxo, dados e riscos': 'your API explained: routes, flow, data and risks',
  'Como os problemas são estimados e quanto confiar': 'How issues are estimated and how much to trust them', 'Como este problema é detectado': 'How this issue is detected', 'Confiabilidade': 'Confidence',
  'Problema': 'Issue', 'Como é detectado': 'How it is detected', 'média': 'medium', 'baixa': 'low', 'pasta': 'folder', 'rotas com problema alto': 'routes with high issues' });
const DICTS = { en: EN, es: ES };
let DICT = {};
let LANG = LS.get('lang', (navigator.language || 'pt').slice(0, 2).replace(/^(?!pt|es).*/, 'en')); DICT = DICTS[LANG] || {};
let KRE2 = null; const buildKRE = () => { const K = [...new Set([...Object.keys(EN), ...Object.keys(ES)])].sort((a, b) => b.length - a.length); return new RegExp('(?<![\\wÀ-ú])(' + K.map(k => k.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|') + ')(?![\\wÀ-ú])', 'g') };
/* Traduz a frase inteira. Ordem: igual ao dicionário, com números trocados por #, modelo com {0}, partes separadas por "·"
   e, por último, combinação de termos conhecidos. Se sobrar algo desconhecido, fica em português: nunca mistura idiomas. */
const TRC = new Map(); let TPL = null;
const NUM = /\d+(?:[.,:]\d+)*/g;
function trCore(c) {
  if (DICT[c] != null) return DICT[c];
  const nums = c.match(NUM), k = nums && DICT[c.replace(NUM, '#')];
  if (k != null && k !== false) { let i = 0; return k.replace(/(?<!C)#/g, () => nums[i++]) }
  TPL ??= Object.keys(DICT).filter(x => x.includes('{0}')).map(x => [new RegExp('^' + x.split(/\{\d\}/).map(y => y.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('([\\s\\S]+?)') + '$'), DICT[x]]);
  for (const [re, to] of TPL) { const m = c.match(re); if (m) return to.replace(/\{(\d)\}/g, (_, n) => m[+n + 1]) }
  return null;
}
function trPhrase(c) {
  let r = trCore(c); if (r != null) return r;
  const e = c.match(/^([^\p{L}\p{N}“"(#]*)([\s\S]*?)([^\p{L}\p{N}”")%…?!.;:,]*)$/u);
  if (e && e[2] && e[2] !== c) { r = trCore(e[2]); if (r != null) return e[1] + r + e[3] }
  const m = c.match(/^([^\p{L}“"(]*)([\s\S]*?)([^\p{L}”")%]*)$/u);
  if (m && m[2] && m[2] !== c) { r = trCore(m[2]); if (r != null) return m[1] + r + m[3] }
  const seg = c.split(/( · | → |: | \+ )/); if (seg.length > 1) { const out = seg.map((x, i) => i % 2 ? x : trPhrase(x)); if (out.some((x, i) => x !== seg[i])) return out.join('') }
  KRE2 ??= buildKRE(); if (!/\p{L}{2,}/u.test(c.replace(KRE2, ''))) return c.replace(KRE2, x => DICT[x] ?? x);
  return c;
}
function tr(t) {
  if (LANG === 'pt' || !/\p{L}/u.test(t)) return t;
  if (TRC.has(t)) return TRC.get(t);
  const m = t.match(/^(\s*)([\s\S]*?)(\s*)$/), out = m[1] + trPhrase(m[2].replace(/\s+/g, ' ')) + m[3];
  if (TRC.size < 20000) TRC.set(t, out); return out;
}
function translate(root) {
  if (LANG === 'pt') return;
  const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, { acceptNode: n => n.parentElement?.closest('code,pre,.mono,textarea,.codeblk,[translate=no],.item .p') ? 2 : 1 });
  for (let n; (n = w.nextNode());) { const v = n.nodeValue; if (v.trim() && /[A-Za-zÀ-ú]/.test(v)) { const t = tr(v); if (t !== v) n.nodeValue = t } }
  root.querySelectorAll?.('[placeholder],[title]').forEach(e => { if (e.closest('[translate=no]') || e.matches('.item')) return; if (e.placeholder) e.placeholder = tr(e.placeholder); if (e.title) e.title = tr(e.title) });
}
const mo = new MutationObserver(ms => { if (LANG === 'pt') return; mo.disconnect(); ms.forEach(m => m.addedNodes.forEach(n => n.nodeType === 1 ? translate(n) : n.nodeType === 3 && n.parentElement && translate(n.parentElement))); watch() });
const watch = () => mo.observe(document.body, { childList: true, subtree: true });
document.querySelectorAll('#langSel button').forEach(b => { b.classList.toggle('on', b.dataset.l === LANG); b.setAttribute('aria-pressed', b.dataset.l === LANG) }); document.documentElement.lang = { en: 'en-US', es: 'es', pt: 'pt-BR' }[LANG];
document.querySelectorAll('#langSel button').forEach(b => b.onclick = () => { if (b.dataset.l === LANG) return; LS.set('lang', b.dataset.l); const u = new URL(location.href); u.searchParams.delete('lang'); history.replaceState(null, '', u.href); location.reload() });
if (LANG !== 'pt') setTimeout(() => { translate(document.body); watch() })

/* =================== COMO A ANÁLISE FUNCIONA =================== */
const CONF = { 3: 'alta', 2: 'média', 1: 'baixa' };
const RULEINFO = {
  'missing-return': { c: 3, how: 'Procura um <code>if (...)</code> cuja primeira instrução cria uma resposta de erro (<code>BadRequest</code>, <code>NotFound</code>, <code>...Response(...)</code>, <code>new ...</code>) sem <code>return</code> antes.', fp: 'Quase sempre é um bug real. Falso positivo só quando o objeto criado é usado depois de propósito.' },
  'empty-catch': { c: 3, how: 'Bloco <code>catch { }</code> sem nenhuma instrução dentro.', fp: 'Detecção exata. Pode ser intencional (ex.: ignorar erro de log), mas mesmo assim merece um comentário ou log.' },
  'sql-injection': { c: 2, how: 'String com palavra SQL (SELECT, UPDATE, WHERE…) montada com <code>$"...{valor}"</code> ou <code>"..." + variavel</code>.', fp: 'Falso positivo quando o valor interpolado é constante, enum ou número já validado. Confira se o valor vem do usuário.' },
  'public-write': { c: 2, how: 'Ação POST/PUT/PATCH/DELETE com <code>[AllowAnonymous]</code> (ou atributo “Public”) cujo fluxo grava dados.', fp: 'Pode ser proposital (cadastro, login, webhook). Confirme se há outra proteção (assinatura, chave, captcha).' },
  'async-void': { c: 3, how: 'Método declarado <code>async void</code>.', fp: 'Só é aceitável em manipuladores de evento.' },
  'blocking-async': { c: 2, how: 'Uso de <code>.Result</code>, <code>.Wait()</code> ou <code>.GetAwaiter().GetResult()</code> sobre chamadas assíncronas.', fp: 'Falso positivo quando <code>.Result</code> é uma propriedade comum (não de Task).' },
  'n-plus-one': { c: 2, how: 'Chamada a um campo cujo tipo/nome contém “Repositor” dentro de <code>for</code>, <code>foreach</code> ou <code>while</code>.', fp: 'Não sabe o tamanho da lista nem se há cache: em listas pequenas o impacto é baixo.' },
  'catch-unused': { c: 2, how: '<code>catch (Exception ex)</code> em que <code>ex</code> não é usado, registrado nem relançado.', fp: 'Falso positivo se o erro é tratado de outra forma (ex.: retorno padrão documentado).' },
  'no-modelstate': { c: 1, how: 'Ação recebe corpo (<code>[FromBody]</code>) e o método não menciona <code>ModelState</code>.', fp: 'Com <code>[ApiController]</code> a validação é automática: aí é falso positivo.' },
  'throw-ex': { c: 3, how: '<code>throw ex;</code> dentro do catch da própria exceção.', fp: 'Detecção exata.' },
  'generic-exception': { c: 3, how: '<code>throw new Exception(...)</code> ou <code>throw new(...)</code>.', fp: 'Detecção exata; é questão de boa prática, não de erro.' },
  'async-no-await': { c: 3, how: 'Método <code>async</code> sem nenhum <code>await</code> no corpo.', fp: 'Detecção exata (o compilador também avisa: CS1998).' },
  'no-summary': { c: 3, how: 'Ação sem resumo (<code>[SwaggerOperation]</code>, <code>/// &lt;summary&gt;</code> ou similar).', fp: 'Só documentação.' }
};
function ruleInfoHtml(rule) {
  const one = rule && RULEINFO[rule];
  return `<details class="howbox" ${one ? 'open' : ''}><summary>ⓘ ${one ? 'Como este problema é detectado' : 'Como os problemas são estimados e quanto confiar'}</summary>
  ${one ? `<p><b>Regra:</b> ${one.how}</p><p><b>Confiabilidade ${CONF[one.c]}:</b> ${one.fp}</p>` : `
  <p>O RouteDoc faz <b>análise estática</b>: lê o código-fonte sem executá-lo e procura padrões conhecidos de erro em cada método que a rota alcança (controller → serviços → handlers → repositórios).</p>
  <ul><li><b>Severidade</b> diz o tamanho do estrago se o problema for real: <span class="sev alta">Alta</span> pode gerar erro, dado errado ou falha de segurança; <span class="sev media">Média</span> afeta desempenho ou comportamento; <span class="sev baixa">Baixa</span> é boa prática.</li>
  <li><b>Confiabilidade</b> diz a chance de ser um problema de verdade: <span class="conf c3">alta</span> padrão exato; <span class="conf c2">média</span> depende de contexto (confira); <span class="conf c1">baixa</span> pode ser coberto por configuração global.</li>
  <li><b>Vai sempre funcionar?</b> Não 100%. Ele não executa o código, então não vê injeção dinâmica, reflexão, configurações globais nem dados reais. Funciona bem em código C# que segue padrões comuns (controllers, DI, repositórios). Use como lista de revisão, não como veredito.</li>
  <li>Projetos abertos por Swagger não têm análise de código: mostram só rotas, tipos e o cliente.</li></ul>
  <table class="howtbl"><tr><th>Problema</th><th>Confiabilidade</th><th>Como é detectado</th></tr>${Object.entries(RULEINFO).filter(([k]) => ISSUES.some(i => i.rule === k)).map(([k, x]) => `<tr><td>${esc(ISSUES.find(i => i.rule === k).title)}</td><td><span class="conf c${x.c}">${CONF[x.c]}</span></td><td class="small">${x.how}</td></tr>`).join('')}</table>`}</details>`;
}

/* =================== PROJETOS =================== */
function openProjManager() {
  const draw = () => { $('#pmList').innerHTML = PROJECTS.length ? PROJECTS.map(p => `<div class="pmrow ${p.id === PID ? 'cur' : ''}">
    <span class="dtag ${p.kind === 'openapi' ? '' : 'safe'}">${p.kind === 'openapi' ? 'link' : 'pasta'}</span>
    <div class="pminfo"><input class="pmname" data-id="${p.id}" value="${esc(p.name)}" title="Clique para renomear"><span class="small dim mono">${esc(p.focus || p.source)}</span></div>
    <span class="small muted">${p.routes ?? '…'} rotas</span>
    <button class="small" data-open="${p.id}">Abrir</button><button class="small" data-rescan="${p.id}" title="Analisar de novo">↻</button><button class="small ghost danger" data-del="${p.id}" title="Remover da lista">✕</button></div>`).join('') : '<div class="muted small">Nenhum projeto ainda.</div>';
    document.querySelectorAll('.pmname').forEach(i => i.onchange = async () => { await fetch('/api/projects/rename', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: i.dataset.id, name: i.value }) }); await loadProjects(); toast('Projeto renomeado') });
    document.querySelectorAll('[data-open]').forEach(b => b.onclick = async () => { $('#pmDlg').close(); PID = b.dataset.open; LS.set('pid', PID); CUR = null; FULL = null; DBINFO = null; await boot() });
    document.querySelectorAll('[data-rescan]').forEach(b => b.onclick = async () => { await fetch('/api/projects/rescan', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: b.dataset.rescan }) }); toast('Nova análise agendada'); if (b.dataset.rescan === PID) load(false) });
    document.querySelectorAll('[data-del]').forEach(b => b.onclick = async () => { const p = PROJECTS.find(x => x.id === b.dataset.del); if (!await uiConfirm({ title: 'Remover projeto da lista?', msg: `“${esc(p.name)}” sai da lista do RouteDoc. Nenhum arquivo é apagado e dá para adicionar de novo depois.`, ok: 'Remover', danger: true })) return; await fetch('/api/projects?id=' + p.id, { method: 'DELETE' }); await loadProjects(); draw(); if (p.id === PID || !PID) { PID = PROJECTS[0]?.id || null; LS.set('pid', PID); await boot() } });
  };
  draw();
  $('#pmAdd').onclick = () => { $('#pmDlg').close(); openProjDlg() };
  $('#pmClose').onclick = () => $('#pmDlg').close();
  $('#pmDlg').showModal();
}
window.openProjManager = openProjManager;

/* =================== TOPO COMPACTO =================== */
$('#moreBtn').onclick = e => { e.stopPropagation(); $('#htools').classList.toggle('open') };
document.addEventListener('click', e => { if (!e.target.closest('#htools')) $('#htools').classList.remove('open') });
// compacta a barra em etapas até caber: o espaço depende do idioma, dos contadores e do nome do banco, não só da janela
const topo = $('header'), ETAPAS = ['topo-justo', 'topo-menu', 'topo-curto', 'topo-minimo'];
function ajustaTopo() {
  topo.classList.remove(...ETAPAS);
  if (innerWidth <= 860) return topo.classList.add(...ETAPAS);  // no celular o menu vai para a segunda linha
  const fim = () => Math.max(...[...topo.children, ...(topo.classList.contains('topo-menu') ? [] : $('#htools').children)]
    .filter(e => e.id !== 'htools').map(e => e.getBoundingClientRect().right));
  for (const e of ETAPAS) { if (fim() <= topo.clientWidth - 12) break; topo.classList.add(e) }
}
new ResizeObserver(ajustaTopo).observe(topo);
new MutationObserver(ajustaTopo).observe(topo, { childList: true, characterData: true, subtree: true });
document.fonts?.ready.then(ajustaTopo);
ajustaTopo();

/* =================== TESTES AUTOMÁTICOS =================== */
let SUITES = null, SUITE = null, TRES = {}, TSEL = null, TRUNNING = false;
const RX = r => DATA.routes.find(x => x.id === r);
const isWrite = m => !['GET', 'HEAD', 'OPTIONS'].includes(m);
let SUITES_PID = null;
async function loadSuites() { if (SUITES_PID !== PID) { SUITES = null; SUITE = null; TRES = {}; SUITES_PID = PID } if (!SUITES) SUITES = await (await api('/api/suites')).json(); return SUITES }
async function saveSuites() { await fetch('/api/suites', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ p: PID, suites: SUITES }) }) }
const newStep = r => ({ rid: r.id, expect: { status: '2xx', maxMs: 3000, has: [], schema: true }, captures: [] });
function smokeSuite() {
  const rs = DATA.routes.filter(r => r.method === 'GET' && !r.pathParams.length && !r.queryParams.some(q => q.required));
  return { id: 's' + Date.now(), name: 'Fumaça: GET sem parâmetros', steps: rs.map(newStep) };
}
async function renderTests() {
  await loadSuites();
  if (!SUITE || !SUITES.includes(SUITE)) SUITE = SUITES[0] || null;
  const res = SUITE ? TRES[SUITE.id] || {} : {};
  const n = s => Object.values(res).filter(x => x.state === s).length;
  $('#main').innerHTML = `<aside class="side"><div class="filters">
      <div class="row" style="margin:0"><button class="primary" id="tNew" style="flex:1">＋ Novo roteiro</button><button id="tSmoke" data-tip="Cria um roteiro com todos os GET que não pedem parâmetro: um jeito rápido de ver quais rotas estão quebradas.">⚡ Fumaça</button></div>
      <div class="small muted">Um roteiro é uma sequência de chamadas reais contra a API do ambiente <b>${esc(curEnv().name)}</b>, com verificações em cada passo.</div></div>
    <div class="list">${SUITES.map(x => `<div class="item ${x === SUITE ? 'sel' : ''}" data-s="${x.id}"><span style="flex:1">${esc(x.name)}</span><span class="dim small">${x.steps.length} passos</span>${TRES[x.id] ? `<span class="tbadge ${Object.values(TRES[x.id]).some(r => r.state === 'fail') ? 'fail' : 'pass'}"></span>` : ''}</div>`).join('') || '<div class="empty small">Nenhum roteiro. Crie um ou gere o de fumaça.</div>'}</div></aside>
  <section class="center"><div class="pad wide">${SUITE ? `
    <div class="toolbar"><input id="tName" class="titleinput" value="${esc(SUITE.name)}"><span class="sp"></span>
      ${dropdown('⤓ Relatório', [['HTML / PDF', 'resultado da última execução', 'exportTests(\'html\')'], ['JUnit XML', 'para pipelines de CI', 'exportTests(\'junit\')'], ['CSV', 'uma linha por passo', 'exportTests(\'csv\')'], ['Roteiro para CI', 'rodar com: python routedoc.py test', 'exportCI()']])}
      <button id="tDel" class="ghost danger">Excluir</button>
      <button class="primary" id="tRun">${TRUNNING ? '<span class="spinner"></span> rodando…' : '▶ Rodar roteiro'}</button></div>
    ${Object.keys(res).length ? `<div class="stats"><div class="stat"><b class="diff-ok">${n('pass')}</b><span>passaram</span></div><div class="stat"><b class="diff-miss">${n('fail')}</b><span>falharam</span></div><div class="stat"><b class="dim">${n('skip')}</b><span>pulados</span></div><div class="stat"><b>${Object.values(res).reduce((a, x) => a + (x.ms || 0), 0)} ms</b><span>tempo total</span></div></div>` : ''}
    <div class="row"><input id="tAdd" list="tRoutes" placeholder="＋ adicionar rota ao roteiro (digite método, caminho ou grupo)" style="flex:1"><datalist id="tRoutes">${DATA.routes.map(r => `<option translate="no" value="${esc(r.method + ' ' + r.path)}">${esc(r.controller + (r.summary ? ' · ' + r.summary : ''))}</option>`).join('')}</datalist></div>
    <div class="tsteps">${SUITE.steps.map((st, i) => { const r = RX(st.rid), x = res[i]; return `<div class="tstep ${x ? x.state : ''} ${TSEL === i ? 'sel' : ''}" data-i="${i}">
      <span class="tnum">${x ? (x.state === 'pass' ? '✓' : x.state === 'fail' ? '✗' : '–') : i + 1}</span>
      ${r ? `<span class="m ${r.method}">${r.method}</span><span class="mono small tpath">${esc(r.path)}</span>` : `<span class="diff-miss small">rota não existe mais (${esc(st.rid)})</span>`}
      <span class="sp"></span>${x?.status ? `<span class="st ${x.status < 400 ? 'ok' : 'bad'}">${x.status}</span><span class="small dim">${x.ms} ms</span>` : ''}
      <span class="small muted texp">espera ${esc(st.expect.status)}${st.expect.has.length ? ` · ${st.expect.has.length} ${st.expect.has.length === 1 ? 'campo' : 'campos'}` : ''}${st.captures.length ? ` · captura ${st.captures.map(c => '{{' + esc(c.v) + '}}').join(' ')}` : ''}</span>
      <button class="small ghost" data-up="${i}" title="Subir">↑</button><button class="small ghost danger" data-rm="${i}" title="Remover passo">✕</button></div>`
  }).join('') || '<div class="empty small">Adicione rotas acima. A ordem importa: um passo pode capturar um valor (ex.: token, id) para os próximos.</div>'}</div>
    <div id="tDetail"></div>` : `<div class="empty"><h2>Testes automáticos</h2><p class="muted">Monte roteiros com as rotas da API, rode tudo de uma vez e veja o que passou ou falhou.<br>Os exemplos de corpo, parâmetros e autenticação já vêm do código.</p><button class="primary" onclick="document.getElementById('tSmoke').click()">⚡ Gerar roteiro de fumaça</button></div>`}
  </div></section>`;
  $('#tNew').onclick = async () => { SUITE = { id: 's' + Date.now(), name: 'Novo roteiro', steps: [] }; SUITES.push(SUITE); await saveSuites(); renderTests() };
  $('#tSmoke').onclick = async () => { SUITE = smokeSuite(); SUITES.push(SUITE); await saveSuites(); toast(`Roteiro com ${SUITE.steps.length} rotas GET criado`); renderTests() };
  document.querySelectorAll('[data-s]').forEach(e => e.onclick = () => { SUITE = SUITES.find(x => x.id === e.dataset.s); TSEL = null; renderTests() });
  if (!SUITE) return;
  $('#tName').onchange = async e => { SUITE.name = e.target.value; await saveSuites(); renderTests() };
  $('#tDel').onclick = async () => { if (!await uiConfirm({ title: 'Excluir roteiro?', msg: `O roteiro “${esc(SUITE.name)}” e seus ${SUITE.steps.length} passos serão apagados.`, ok: 'Excluir', danger: true })) return; SUITES.splice(SUITES.indexOf(SUITE), 1); SUITE = null; await saveSuites(); renderTests() };
  $('#tAdd').onchange = async e => { const v = e.target.value.trim(); const r = DATA.routes.find(r => r.method + ' ' + r.path === v); if (!r) return; SUITE.steps.push(newStep(r)); await saveSuites(); renderTests() };
  $('#tRun').onclick = () => runSuite();
  document.querySelectorAll('[data-up]').forEach(b => b.onclick = async e => { e.stopPropagation(); const i = +b.dataset.up; if (i > 0) { [SUITE.steps[i - 1], SUITE.steps[i]] = [SUITE.steps[i], SUITE.steps[i - 1]]; delete TRES[SUITE.id]; await saveSuites(); renderTests() } });
  document.querySelectorAll('[data-rm]').forEach(b => b.onclick = async e => { e.stopPropagation(); SUITE.steps.splice(+b.dataset.rm, 1); delete TRES[SUITE.id]; TSEL = null; await saveSuites(); renderTests() });
  document.querySelectorAll('.tstep').forEach(e => e.onclick = () => { TSEL = +e.dataset.i; document.querySelectorAll('.tstep').forEach(x => x.classList.toggle('sel', x === e)); stepDetail() });
  if (TSEL != null) stepDetail();
}
function stepDetail() {
  const st = SUITE.steps[TSEL], r = RX(st.rid), x = (TRES[SUITE.id] || {})[TSEL]; if (!st) return;
  const el = $('#tDetail'); if (!el) return;
  let pretty = x?.body || '', json; try { json = JSON.parse(x.body); pretty = JSON.stringify(json, null, 2) } catch { }
  el.innerHTML = `<div class="card" style="margin-top:14px"><div class="ctitle">Passo ${TSEL + 1}${r ? `: ${rlink(r.id)}` : ''}</div>
    <div class="fgrid2">
      <label>Status esperado<input id="eSt" value="${esc(st.expect.status)}" placeholder="2xx, 200, 404, 4xx"></label>
      <label>Tempo máximo (ms)<input id="eMs" type="number" value="${st.expect.maxMs || ''}"></label>
      <label>Campos que precisam existir na resposta<input id="eHas" value="${esc(st.expect.has.join(', '))}" placeholder="data.id, items.0.nome"></label>
      <label>Capturar para variável<input id="eCap" value="${esc(st.captures.map(c => c.p + '=>' + c.v).join(', '))}" placeholder="data.token=>token, id=>pedidoId"></label>
    </div>
    <label class="small" style="display:flex;gap:8px;align-items:center"><input type="checkbox" id="eSch" ${st.expect.schema ? 'checked' : ''}> conferir se a resposta tem os campos do tipo declarado no código${r?.response?.type ? ` (<code>${esc(r.response.type)}</code>)` : ''}</label>
    <div class="small muted" style="margin-top:6px">A requisição (corpo, parâmetros, cabeçalhos) é a mesma que você edita no cliente da rota: <a onclick='go("routes",${J(st.rid)})'>abrir no cliente</a>. Use <code>{{variavel}}</code> para valores capturados em passos anteriores.</div>
    ${x ? `<h2>Resultado</h2>${x.checks.map(c => `<div class="small ${c.ok ? 'diff-ok' : c.warn ? 'diff-warn' : 'diff-miss'}">${c.ok ? '✓' : c.warn ? '!' : '✗'} ${esc(c.msg)}</div>`).join('')}
      ${x.req ? `<details><summary class="small muted">Requisição enviada</summary><pre>${esc(curl(x.req))}</pre></details>` : ''}
      ${pretty ? `<details open><summary class="small muted">Corpo da resposta</summary><pre>${hl(pretty.slice(0, 20000))}</pre></details>` : ''}` : ''}</div>`;
  const save = async () => {
    st.expect.status = $('#eSt').value.trim() || '2xx'; st.expect.maxMs = +$('#eMs').value || 0; st.expect.schema = $('#eSch').checked;
    st.expect.has = $('#eHas').value.split(',').map(s => s.trim()).filter(Boolean);
    st.captures = $('#eCap').value.split(',').map(s => s.split('=>').map(x => x.trim())).filter(a => a[0] && a[1]).map(([p, v]) => ({ p, v }));
    await saveSuites(); const sel = TSEL; renderTests(); TSEL = sel;
  };
  ['eSt', 'eMs', 'eHas', 'eCap', 'eSch'].forEach(id => $('#' + id).onchange = save);
}
const statusOk = (exp, s) => String(exp).split(/[,\s]+/).filter(Boolean).some(e => /^\dxx$/i.test(e) ? String(s)[0] === e[0] : +e === s);
async function runSuite() {
  if (TRUNNING || !SUITE.steps.length) return;
  const writes = SUITE.steps.map(s => RX(s.rid)).filter(r => r && isWrite(r.method));
  if (writes.length) {
    const envName = curEnv().name || '', safe = /dev|test|teste|homolog|hml|qa|stag|local/i.test(envName + ' ' + (curEnv().vars?.baseUrl || ''));
    if (!await uiConfirm({ title: 'Este roteiro altera dados', danger: !safe, ok: 'Rodar mesmo assim', msg: `${writes.length} passo(s) usam ${uniq(writes.map(r => r.method)).join(', ')} e vão <b>gravar ou apagar dados</b> no ambiente “${esc(envName)}”.${safe ? '' : '<div class="warnbox" style="margin-top:10px">Este ambiente não parece ser de teste (o nome e a URL não indicam dev, teste, homologação ou local).</div>'}` })) return;
  }
  TRUNNING = true; const R = TRES[SUITE.id] = {}; renderTests();
  for (let i = 0; i < SUITE.steps.length; i++) {
    const st = SUITE.steps[i], r = RX(st.rid);
    if (!r) { R[i] = { state: 'skip', checks: [{ ok: false, msg: 'Rota não existe mais no código.' }] }; continue }
    const q = buildReq(r, reqState(r)), checks = [];
    const unresolved = (q.url + JSON.stringify(q.headers) + (q.body || '')).match(/\{\{(\w+)\}\}/g);
    let res;
    try { res = await (await fetch('/api/proxy', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(q) })).json() } catch (e) { res = { error: String(e) } }
    if (unresolved) checks.push({ warn: true, msg: 'Variáveis sem valor: ' + uniq(unresolved).join(' ') });
    if (res.error) checks.push({ ok: false, msg: 'Falha de conexão: ' + res.error });
    else {
      checks.push({ ok: statusOk(st.expect.status, res.status), msg: `Status ${res.status} (esperado ${st.expect.status})` });
      if (st.expect.maxMs) checks.push({ ok: res.ms <= st.expect.maxMs, msg: `Tempo ${res.ms} ms (máximo ${st.expect.maxMs} ms)` });
      let j = null; try { j = JSON.parse(res.body) } catch { }
      st.expect.has.forEach(pth => checks.push({ ok: j != null && getPath(j, pth) !== undefined, msg: `Campo “${pth}” ${j != null && getPath(j, pth) !== undefined ? 'presente' : 'ausente'}` }));
      if (st.expect.schema && j && res.status < 300 && r.response?.schema?.properties?.length) {
        const obj = Array.isArray(j) ? j[0] : (r.response.paginated && j.items ? j.items[0] : j);
        if (obj && typeof obj === 'object') {
          const keys = Object.keys(obj).map(k => k.toLowerCase()), miss = r.response.schema.properties.map(p => p.name).filter(n => !keys.includes(String(n).toLowerCase()));
          checks.push(miss.length ? { warn: true, msg: `Resposta sem ${miss.length} campo(s) do tipo ${r.response.type}: ${miss.slice(0, 6).join(', ')}${miss.length > 6 ? '…' : ''}` } : { ok: true, msg: `Resposta bate com o tipo ${r.response.type}` });
        }
      }
      st.captures.forEach(c => { const v = j != null ? getPath(j, c.p) : undefined; if (v !== undefined) { setVar(c.v, v); checks.push({ ok: true, msg: `{{${c.v}}} = ${String(typeof v === 'object' ? JSON.stringify(v) : v).slice(0, 40)}` }) } else checks.push({ ok: false, msg: `Não achei “${c.p}” para capturar {{${c.v}}}` }) });
    }
    R[i] = { state: checks.some(c => c.ok === false && !c.warn) ? 'fail' : 'pass', status: res.status, ms: res.ms, body: res.body, checks, req: q, at: Date.now() };
    renderTests();
  }
  TRUNNING = false; renderTests();
  const f = Object.values(R).filter(x => x.state === 'fail').length;
  toast(f ? `${f} passo(s) falharam` : 'Todos os passos passaram');
}
// roteiro autossuficiente para rodar fora do navegador (python routedoc.py test arquivo.json)
function exportCI() {
  if (!SUITE?.steps.length) return toast('O roteiro está vazio');
  const env = curEnv(), secret = /token|senha|pass|secret|key|auth|bearer|cookie/i;
  const vars = {}; Object.entries(env.vars || {}).forEach(([k, v]) => vars[k] = secret.test(k) ? '' : v);
  const steps = SUITE.steps.map(st => {
    const r = RX(st.rid); if (!r) return null;
    const q = reqState(r), headers = {};
    Object.entries(env.headers || {}).forEach(([k, v]) => headers[k] = secret.test(k) && !/\{\{/.test(v) ? '' : v);
    q.headers.filter(h => h.on && h.k).forEach(h => headers[h.k] = secret.test(h.k) && !/\{\{/.test(h.v) ? '' : h.v);
    return {
      route: r.id,
      request: { method: r.method, path_template: r.path, path: q.path, query: q.query.filter(x => x.on && x.k).map(x => ({ k: x.k, v: x.v })), headers,
        body: ['GET', 'DELETE'].includes(r.method) && !q.body.trim() ? null : q.body },
      expect: st.expect, captures: st.captures, responseProps: (r.response?.schema?.properties || []).map(p => p.name),
    };
  }).filter(Boolean);
  const blank = Object.keys(vars).filter(k => vars[k] === '');
  download(`routedoc-ci-${slug(SUITE.name)}.json`, JSON.stringify({ format: 'routedoc-suite/1', name: SUITE.name, project: PROJECTS.find(p => p.id === PID)?.name, exported: new Date().toISOString(), vars, steps }, null, 2));
  toast(blank.length ? `Exportado. Valores secretos ficaram vazios (${blank.join(', ')}): passe com --var ou RD_${blank[0].toUpperCase()}` : 'Exportado. Rode com: python routedoc.py test <arquivo>');
}
function exportTests(fmt) {
  const R = TRES[SUITE.id]; if (!R) return toast('Rode o roteiro primeiro');
  const rows = SUITE.steps.map((st, i) => ({ i: i + 1, r: RX(st.rid), x: R[i] || { state: 'skip', checks: [] } }));
  const nm = `testes-${slug(SUITE.name)}-${today()}`;
  if (fmt === 'csv') { const c = v => `"${String(v ?? '').replace(/"/g, '""')}"`; return download(nm + '.csv', '\ufeff' + [['Passo', 'Método', 'Caminho', 'Resultado', 'Status', 'Tempo (ms)', 'Verificações']].concat(rows.map(o => [o.i, o.r?.method, o.r?.path, o.x.state, o.x.status, o.x.ms, o.x.checks.map(c => (c.ok ? '✓ ' : '✗ ') + c.msg).join(' | ')])).map(r => r.map(c).join(';')).join('\r\n'), 'text/csv') }
  if (fmt === 'junit') {
    const x = s => String(s ?? '').replace(/[<>&"]/g, ch => ({ '<': '&lt;', '>': '&gt;', '&': '&amp;', '"': '&quot;' }[ch]));
    const f = rows.filter(o => o.x.state === 'fail').length;
    return download(nm + '.xml', `<?xml version="1.0" encoding="UTF-8"?>\n<testsuite name="${x(SUITE.name)}" tests="${rows.length}" failures="${f}" skipped="${rows.filter(o => o.x.state === 'skip').length}" time="${rows.reduce((a, o) => a + (o.x.ms || 0), 0) / 1000}">\n` + rows.map(o => `  <testcase classname="${x(o.r?.controller || 'rota')}" name="${x(o.i + '. ' + (o.r ? o.r.method + ' ' + o.r.path : '?'))}" time="${(o.x.ms || 0) / 1000}">${o.x.state === 'fail' ? `<failure message="${x(o.x.checks.filter(c => c.ok === false && !c.warn).map(c => c.msg).join('; '))}"/>` : o.x.state === 'skip' ? '<skipped/>' : ''}</testcase>`).join('\n') + '\n</testsuite>\n', 'application/xml');
  }
  const p = rows.filter(o => o.x.state === 'pass').length;
  const html = `<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><title>${esc(SUITE.name)}</title><style>body{font:14px/1.5 "Segoe UI",sans-serif;max-width:960px;margin:32px auto;padding:0 24px;color:#1d2433}header{display:flex;gap:14px;align-items:center;border-bottom:3px solid #8b5cf6;padding-bottom:12px}header img{width:44px}h1{margin:0;font-size:21px}.sub{color:#667085;font-size:13px}.s{border:1px solid #e4e7ec;border-left:4px solid var(--c);border-radius:8px;padding:10px 14px;margin:10px 0;break-inside:avoid}.pass{--c:#16935f}.fail{--c:#d23c3c}.skip{--c:#98a2b3}.c{font-size:12.5px}.ok{color:#16935f}.no{color:#d23c3c}code{font-family:Consolas,monospace}.print{position:fixed;top:16px;right:16px;background:#5b74f0;color:#fff;border:0;border-radius:8px;padding:9px 16px;cursor:pointer}@media print{.print{display:none}}</style></head><body><button class="print" onclick="print()">Salvar em PDF</button>
  <header><img src="${location.origin}/logo.svg"><div><h1>${esc(SUITE.name)}</h1><div class="sub">${esc(DATA.projectName || DATA.project)} · ambiente ${esc(curEnv().name)} · ${new Date().toLocaleString('pt-BR')} · <b>${p}/${rows.length} passaram</b></div></div></header>
  ${rows.map(o => `<div class="s ${o.x.state}"><b>${o.i}. ${o.r ? `<code>${o.r.method} ${esc(o.r.path)}</code>` : 'rota removida'}</b> · ${o.x.status ?? '—'} · ${o.x.ms ?? '—'} ms<div class="c">${o.x.checks.map(c => `<div class="${c.ok ? 'ok' : 'no'}">${c.ok ? '✓' : c.warn ? '!' : '✗'} ${esc(c.msg)}</div>`).join('')}</div></div>`).join('')}</body></html>`;
  const w = window.open('', '_blank'); if (w) { w.document.write(html); w.document.close() } else download(nm + '.html', html, 'text/html');
}
window.exportTests = exportTests;

/* =================== VERSÕES (COMPARAR) =================== */
let VS = { a: null, b: null, pa: null, pb: null }, VLIST = {}, VDIFF = null;
async function snapList(pid) { VLIST[pid] = await (await fetch('/api/snaps?p=' + pid)).json(); return VLIST[pid] }
async function snapGet(pid, id) { return (await fetch(`/api/snap?p=${pid}&id=${encodeURIComponent(id)}`)).json() }
const snapLabel = s => `${s.name ? s.name + ' · ' : ''}${(s.at || s.id).slice(0, 16)} · ${s.stats?.routes ?? '?'} rotas`;
function diffFields(a, b) {
  const out = [];
  for (const k of Object.keys(a)) if (!(k in b)) out.push({ k, t: 'removed', from: a[k] });
  for (const k of Object.keys(b)) if (!(k in a)) out.push({ k, t: 'added', to: b[k] });
  else if (a[k] !== b[k]) out.push({ k, t: 'changed', from: a[k], to: b[k] });
  return out;
}
function computeDiff(A, B) {
  const ra = A.routes, rb = B.routes, d = { added: [], removed: [], changed: [], breaking: 0, issuesNew: [], issuesFixed: [], tablesNew: [], tablesGone: [] };
  const key = r => r.method + ' ' + r.path;
  const byKeyA = Object.fromEntries(Object.values(ra).map(r => [key(r), r]));
  const byKeyB = Object.fromEntries(Object.values(rb).map(r => [key(r), r]));
  for (const k of Object.keys(byKeyB)) if (!byKeyA[k]) d.added.push(byKeyB[k]);
  for (const k of Object.keys(byKeyA)) if (!byKeyB[k]) { d.removed.push(byKeyA[k]); d.breaking++ }
  for (const k of Object.keys(byKeyB)) {
    const a = byKeyA[k], b = byKeyB[k]; if (!a) continue;
    const ch = { r: b, items: [] }, add = (txt, brk, kind) => { ch.items.push({ txt, brk, kind }); if (brk) d.breaking++ };
    diffFields(a.in, b.in).forEach(f => f.t === 'added' ? add(`Entrada: novo campo <code>${esc(f.k)}</code> (${esc(f.to.replace('!', ''))})${f.to.endsWith('!') ? ' <b>obrigatório</b>' : ''}`, f.to.endsWith('!'), 'in')
      : f.t === 'removed' ? add(`Entrada: campo <code>${esc(f.k)}</code> removido`, false, 'in')
        : add(`Entrada: <code>${esc(f.k)}</code> ${esc(f.from)} → ${esc(f.to)}`, f.from.replace('!', '') !== f.to.replace('!', '') || (!f.from.endsWith('!') && f.to.endsWith('!')), 'in'));
    diffFields(a.out, b.out).forEach(f => f.t === 'added' ? add(`Resposta: novo campo <code>${esc(f.k)}</code>`, false, 'out')
      : f.t === 'removed' ? add(`Resposta: campo <code>${esc(f.k)}</code> removido`, true, 'out')
        : f.from.replace('!', '') !== f.to.replace('!', '') && add(`Resposta: <code>${esc(f.k)}</code> ${esc(f.from)} → ${esc(f.to)}`, true, 'out'));
    if (a.inType !== b.inType && (a.inType || b.inType)) add(`Tipo do corpo: <code>${esc(a.inType || '—')}</code> → <code>${esc(b.inType || '—')}</code>`, !!a.inType, 'in');
    if (a.outType !== b.outType && (a.outType || b.outType)) add(`Tipo da resposta: <code>${esc(a.outType || '—')}</code> → <code>${esc(b.outType || '—')}</code>`, !!a.outType, 'out');
    b.params.filter(p => !a.params.includes(p)).forEach(p => add(`Novo parâmetro <code>${esc(p)}</code>`, !p.startsWith('?') || p.endsWith('!'), 'param'));
    a.params.filter(p => !b.params.includes(p)).forEach(p => add(`Parâmetro <code>${esc(p)}</code> removido`, false, 'param'));
    if (a.public !== b.public) add(b.public ? 'Passou a ser <b>pública</b> (sem autenticação)' : 'Passou a exigir autenticação', !b.public, 'auth');
    for (const [t, op] of Object.entries(b.tables)) if (a.tables[t] !== op) add(`${op === 'W' ? 'Passou a <b>gravar</b>' : 'Passou a ler'} <code>${esc(t)}</code>`, false, 'table');
    for (const t of Object.keys(a.tables)) if (!(t in b.tables)) add(`Não usa mais <code>${esc(t)}</code>`, false, 'table');
    const fa = new Set(a.flow), fb = new Set(b.flow), fin = b.flow.filter(x => !fa.has(x)), fout = a.flow.filter(x => !fb.has(x));
    if (fin.length || fout.length) add(`Fluxo: ${fin.length ? `+${fin.length} etapa(s) (${fin.slice(0, 3).map(x => `<code>${esc(x)}</code>`).join(', ')})` : ''}${fin.length && fout.length ? ' · ' : ''}${fout.length ? `−${fout.length} etapa(s)` : ''}`, false, 'flow');
    if (ch.items.length) d.changed.push(ch);
  }
  for (const [k, i] of Object.entries(B.issues)) if (!A.issues[k]) d.issuesNew.push(i);
  for (const [k, i] of Object.entries(A.issues)) if (!B.issues[k]) d.issuesFixed.push(i);
  d.tablesNew = B.tables.filter(t => !A.tables.includes(t)); d.tablesGone = A.tables.filter(t => !B.tables.includes(t));
  d.changed.sort((x, y) => y.items.filter(i => i.brk).length - x.items.filter(i => i.brk).length);
  return d;
}
async function renderVersions() {
  VS.pa ??= PID; VS.pb ??= PID;
  if (VS.pa !== PID && !PROJECTS.some(p => p.id === VS.pa)) VS.pa = PID;
  await Promise.all([snapList(VS.pa), snapList(VS.pb)]);
  const LA = VLIST[VS.pa], LB = VLIST[VS.pb];
  if (!LB.some(s => s.id === VS.b)) VS.b = LB[0]?.id || null;
  if (!LA.some(s => s.id === VS.a)) VS.a = (VS.pa === VS.pb ? LA[1] : LA[0])?.id || null;
  const projOpts = sel => PROJECTS.map(p => `<option value="${p.id}" ${p.id === sel ? 'selected' : ''} translate="no">${esc(p.name)}</option>`).join('');
  const snapOpts = (L, sel) => L.map(s => `<option value="${s.id}" ${s.id === sel ? 'selected' : ''}>${esc(snapLabel(s))}</option>`).join('');
  $('#main').innerHTML = `<aside class="side"><div class="filters">
    <div class="small muted">O RouteDoc guarda uma <b>foto</b> a cada análise que muda algo. Compare duas fotos, ou dois projetos (ex.: a pasta de outra branch adicionada como projeto).</div>
    <label class="vlab">Antes (base)<select id="vPa">${projOpts(VS.pa)}</select><select id="vA">${snapOpts(LA, VS.a) || '<option>sem fotos</option>'}</select></label>
    <label class="vlab">Depois<select id="vPb">${projOpts(VS.pb)}</select><select id="vB">${snapOpts(LB, VS.b) || '<option>sem fotos</option>'}</select></label>
    <button id="vSwap">⇅ Inverter</button>
    <div class="row" style="margin:0"><input id="vName" placeholder="nome para a foto “depois” (ex.: v2.3)" style="flex:1"><button id="vNameB">Nomear</button></div>
    <div class="small dim">Fotos com nome nunca são apagadas; as demais guardam as ${40} mais recentes.</div>
  </div></aside><section class="center"><div class="pad wide" id="vOut"><div class="empty"><span class="spinner"></span> comparando…</div></div></section>`;
  $('#vPa').onchange = e => { VS.pa = e.target.value; VS.a = null; renderVersions() };
  $('#vPb').onchange = e => { VS.pb = e.target.value; VS.b = null; renderVersions() };
  $('#vA').onchange = e => { VS.a = e.target.value; renderVersions() };
  $('#vB').onchange = e => { VS.b = e.target.value; renderVersions() };
  $('#vSwap').onclick = () => { [VS.a, VS.b, VS.pa, VS.pb] = [VS.b, VS.a, VS.pb, VS.pa]; renderVersions() };
  $('#vNameB').onclick = async () => { if (!VS.b) return; await fetch('/api/snaps/name', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ p: VS.pb, id: VS.b, name: $('#vName').value }) }); toast('Foto nomeada'); renderVersions() };
  const out = $('#vOut');
  if (!VS.a || !VS.b || (VS.a === VS.b && VS.pa === VS.pb)) {
    out.innerHTML = `<div class="empty"><h2>Comparar versões</h2><p class="muted">${LB.length < 2 && VS.pa === VS.pb ? 'Ainda há só uma foto deste projeto. Ela é criada a cada análise que muda algo: altere o código (o RouteDoc percebe sozinho) ou adicione a pasta de outra branch como projeto e compare os dois.' : 'Escolha duas fotos diferentes.'}</p></div>`; return;
  }
  const [A, B] = await Promise.all([snapGet(VS.pa, VS.a), snapGet(VS.pb, VS.b)]);
  const d = VDIFF = computeDiff(A, B); VDIFF.A = A; VDIFF.B = B;
  const sevN = (L, s) => L.filter(i => i.severity === s).length;
  const rlinkB = r => DATA.routes.some(x => x.method === r.method && x.path === r.path) ? `<a onclick='go("routes",${J(DATA.routes.find(x => x.method === r.method && x.path === r.path).id)})'><span class="m ${r.method}">${r.method}</span> <span class="mono">${esc(r.path)}</span></a>` : `<span class="m ${r.method}">${r.method}</span> <span class="mono">${esc(r.path)}</span>`;
  out.innerHTML = `<div class="toolbar"><h2 style="margin:0">${esc(snapLabel(A))} → ${esc(snapLabel(B))}</h2><span class="sp"></span>${dropdown('⤓ Exportar', [['Markdown', 'para PR ou notas de versão', 'exportDiff(\'md\')'], ['JSON', 'para automação', 'exportDiff(\'json\')']])}</div>
    <div class="stats"><div class="stat"><b class="diff-ok">+${d.added.length}</b><span>rotas novas</span></div><div class="stat"><b class="diff-miss">−${d.removed.length}</b><span>rotas removidas</span></div><div class="stat"><b class="diff-warn">${d.changed.length}</b><span>rotas alteradas</span></div>
      <div class="stat" data-tip="Mudanças que podem quebrar quem chama a API: rota removida, campo da resposta removido ou com tipo trocado, novo campo ou parâmetro obrigatório na entrada, rota que passou a exigir autenticação."><b style="color:${d.breaking ? 'var(--alta)' : 'var(--ok)'}">${d.breaking}</b><span>breaking changes</span></div>
      <div class="stat"><b>${d.issuesNew.length ? `<span class="diff-miss">+${d.issuesNew.length}</span>` : 0} / ${d.issuesFixed.length ? `<span class="diff-ok">−${d.issuesFixed.length}</span>` : 0}</b><span>problemas novos / resolvidos (${sevN(d.issuesNew, 'alta')} altos novos)</span></div></div>
    ${!d.added.length && !d.removed.length && !d.changed.length && !d.issuesNew.length && !d.issuesFixed.length ? '<div class="empty small">Nenhuma diferença entre as duas fotos.</div>' : ''}
    ${d.removed.length ? `<h2 class="diff-miss">Rotas removidas <span class="tagbrk">breaking</span></h2>${d.removed.map(r => `<div class="vrow">${rlinkB(r)}<span class="dim small">${esc(r.group)}</span></div>`).join('')}` : ''}
    ${d.changed.length ? `<h2>Rotas alteradas</h2>${d.changed.map(c => `<details class="vchg" ${c.items.some(i => i.brk) ? 'open' : ''}><summary>${rlinkB(c.r)}${c.items.some(i => i.brk) ? '<span class="tagbrk">breaking</span>' : ''}<span class="dim small">${c.items.length} mudança(s)</span></summary>${c.items.map(i => `<div class="vitem ${i.brk ? 'brk' : ''}"><span class="vk">${{ in: 'entrada', out: 'resposta', param: 'parâmetro', auth: 'acesso', table: 'dados', flow: 'fluxo' }[i.kind]}</span>${i.txt}</div>`).join('')}</details>`).join('')}` : ''}
    ${d.added.length ? `<h2 class="diff-ok">Rotas novas</h2>${d.added.map(r => `<div class="vrow">${rlinkB(r)}<span class="dim small">${esc(r.group)}${r.summary ? ' · ' + esc(r.summary) : ''}</span></div>`).join('')}` : ''}
    ${d.tablesNew.length || d.tablesGone.length ? `<h2>Tabelas</h2>${d.tablesNew.map(t => `<span class="chip diff-ok">+ ${esc(t)}</span>`).join(' ')} ${d.tablesGone.map(t => `<span class="chip diff-miss">− ${esc(t)}</span>`).join(' ')}` : ''}
    ${d.issuesNew.length ? `<h2>Problemas novos</h2>${d.issuesNew.sort((a, b) => SEVN[a.severity] - SEVN[b.severity]).slice(0, 80).map(i => `<div class="vrow"><span class="sev ${i.severity}">${SEV[i.severity]}</span>${esc(i.title)}<span class="mono small dim">${esc(i.where)} · ${esc(i.file)}:${i.line}</span></div>`).join('')}` : ''}
    ${d.issuesFixed.length ? `<h2>Problemas resolvidos</h2>${d.issuesFixed.slice(0, 80).map(i => `<div class="vrow"><span class="diff-ok">✓</span>${esc(i.title)}<span class="mono small dim">${esc(i.where)}</span></div>`).join('')}` : ''}`;
}
function exportDiff(fmt) {
  const d = VDIFF; if (!d) return;
  const nm = `mudancas-${slug(DATA.projectName || DATA.project)}-${today()}`;
  if (fmt === 'json') return download(nm + '.json', JSON.stringify({ from: snapLabel(d.A), to: snapLabel(d.B), breaking: d.breaking, added: d.added.map(r => r.method + ' ' + r.path), removed: d.removed.map(r => r.method + ' ' + r.path), changed: d.changed.map(c => ({ route: c.r.method + ' ' + c.r.path, breaking: c.items.some(i => i.brk), changes: c.items.map(i => i.txt.replace(/<[^>]+>/g, '')) })), issuesNew: d.issuesNew, issuesFixed: d.issuesFixed }, null, 2), 'application/json');
  const t = h => h.replace(/<code>/g, '`').replace(/<\/code>/g, '`').replace(/<\/?b>/g, '**').replace(/<[^>]+>/g, '').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');
  let md = `# Mudanças na API: ${DATA.projectName || DATA.project}\n\n_${snapLabel(d.A)} → ${snapLabel(d.B)}_\n\n| | |\n|---|---|\n| Rotas novas | ${d.added.length} |\n| Rotas removidas | ${d.removed.length} |\n| Rotas alteradas | ${d.changed.length} |\n| **Breaking changes** | **${d.breaking}** |\n| Problemas novos / resolvidos | ${d.issuesNew.length} / ${d.issuesFixed.length} |\n`;
  if (d.removed.length) md += `\n## ⚠️ Rotas removidas\n\n${d.removed.map(r => `- \`${r.method} ${r.path}\``).join('\n')}\n`;
  if (d.changed.length) md += `\n## Rotas alteradas\n${d.changed.map(c => `\n### \`${c.r.method} ${c.r.path}\`${c.items.some(i => i.brk) ? ' ⚠️ breaking' : ''}\n\n${c.items.map(i => `- ${i.brk ? '⚠️ ' : ''}${t(i.txt)}`).join('\n')}`).join('\n')}\n`;
  if (d.added.length) md += `\n## Rotas novas\n\n${d.added.map(r => `- \`${r.method} ${r.path}\`${r.summary ? ': ' + r.summary : ''}`).join('\n')}\n`;
  if (d.issuesNew.length) md += `\n## Problemas novos\n\n${d.issuesNew.map(i => `- **${SEV[i.severity]}** ${i.title}: \`${i.where}\` (${i.file}:${i.line})`).join('\n')}\n`;
  if (d.issuesFixed.length) md += `\n## Problemas resolvidos\n\n${d.issuesFixed.map(i => `- ${i.title}: \`${i.where}\``).join('\n')}\n`;
  download(nm + '.md', md, 'text/markdown');
}
window.exportDiff = exportDiff;
Object.assign(EN, { 'Modo diferenças': 'Diff mode', 'Comparar o código atual com a foto de': 'Compare current code with snapshot from', 'só o que mudou (e vizinhos)': 'only what changed (and neighbors)', 'novo': 'new', 'alterado': 'changed', 'removido': 'removed', 'sem mudança': 'unchanged', 'Testes': 'Tests', 'Versões': 'Versions', 'Novo roteiro': 'New script', 'Fumaça': 'Smoke', 'Rodar roteiro': 'Run script', 'passaram': 'passed', 'falharam': 'failed', 'pulados': 'skipped', 'tempo total': 'total time', 'Excluir': 'Delete', 'Relatório': 'Report', 'rotas novas': 'new routes', 'rotas removidas': 'removed routes', 'rotas alteradas': 'changed routes', 'Rotas novas': 'New routes', 'Rotas removidas': 'Removed routes', 'Rotas alteradas': 'Changed routes', 'Antes (base)': 'Before (base)', 'Depois': 'After', 'Inverter': 'Swap', 'Nomear': 'Name', 'Problemas novos': 'New issues', 'Problemas resolvidos': 'Fixed issues', 'Comparar versões': 'Compare versions', 'Testes automáticos': 'Automated tests' });
Object.assign(ES, { 'Modo diferenças': 'Modo diferencias', 'Comparar o código atual com a foto de': 'Comparar el código actual con la foto de', 'só o que mudou (e vizinhos)': 'solo lo que cambió (y vecinos)', 'novo': 'nuevo', 'alterado': 'modificado', 'removido': 'eliminado', 'sem mudança': 'sin cambios', 'Testes': 'Pruebas', 'Versões': 'Versiones', 'Novo roteiro': 'Nuevo guion', 'Fumaça': 'Humo', 'Rodar roteiro': 'Ejecutar guion', 'passaram': 'pasaron', 'falharam': 'fallaron', 'pulados': 'omitidos', 'tempo total': 'tiempo total', 'Excluir': 'Eliminar', 'Relatório': 'Informe', 'rotas novas': 'rutas nuevas', 'rotas removidas': 'rutas eliminadas', 'rotas alteradas': 'rutas modificadas', 'Rotas novas': 'Rutas nuevas', 'Rotas removidas': 'Rutas eliminadas', 'Rotas alteradas': 'Rutas modificadas', 'Antes (base)': 'Antes (base)', 'Depois': 'Después', 'Inverter': 'Invertir', 'Nomear': 'Nombrar', 'Problemas novos': 'Problemas nuevos', 'Problemas resolvidos': 'Problemas resueltos', 'Comparar versões': 'Comparar versiones', 'Testes automáticos': 'Pruebas automáticas' });

/* =================== MAPA: MODO DIFERENÇAS =================== */
let MDIFF = null;
const DCOL = { added: '#16b26a', changed: '#f0a93b', breaking: '#f06464', removed: '#f06464' };
async function loadMapDiff() {
  const L = await snapList(PID);
  const sel = $('#mdbase');
  if (L.length < 2) { MDIFF = null; if (sel) sel.innerHTML = '<option>só há uma foto</option>'; $('#mdsum') && ($('#mdsum').textContent = 'Ainda não há uma versão anterior para comparar. Uma foto é criada a cada análise que muda algo.'); return }
  MAPS.dbase = L.some(x => x.id === MAPS.dbase) && MAPS.dbase !== L[0].id ? MAPS.dbase : L[1].id;
  if (sel) { sel.innerHTML = L.slice(1).map(x => `<option value="${x.id}">${esc(snapLabel(x))}</option>`).join(''); sel.value = MAPS.dbase; sel.onchange = async e => { MAPS.dbase = e.target.value; await loadMapDiff(); drawMap() } }
  const [A, B] = await Promise.all([snapGet(PID, MAPS.dbase), snapGet(PID, L[0].id)]);
  const d = computeDiff(A, B), key = r => r.method + ' ' + r.path, st = {};
  d.added.forEach(r => st[key(r)] = 'added');
  d.changed.forEach(c => st[key(c.r)] = c.items.some(i => i.brk) ? 'breaking' : 'changed');
  const flowA = new Set(Object.values(A.routes).flatMap(r => r.flow.map(f => f.split('.')[0]))), flowB = new Set(Object.values(B.routes).flatMap(r => r.flow.map(f => f.split('.')[0])));
  const typesB = new Set(Object.values(B.routes).flatMap(r => [r.inType, r.outType]).filter(Boolean)), typesA = new Set(Object.values(A.routes).flatMap(r => [r.inType, r.outType]).filter(Boolean));
  const tabChanged = new Set(d.changed.flatMap(c => c.items.filter(i => i.kind === 'table').map(i => (i.txt.match(/<code>([^<]+)<\/code>/) || [])[1]).filter(Boolean)));
  const tname = t => (String(t || '').match(/(\w+)>*\??\s*$/) || [])[1];
  const typesChanged = new Set(d.changed.flatMap(c => [c.items.some(i => i.kind === 'in') && tname(c.r.inType), c.items.some(i => i.kind === 'out') && tname(c.r.outType)]).filter(Boolean));
  d.changed.forEach(c => c.items.forEach(i => { if (i.kind === 'in' || i.kind === 'out') (i.txt.match(/<code>([^<]+)<\/code>/g) || []).forEach(m => { const f = m.replace(/<\/?code>/g, '').split('.')[0].replace(/\[\]/g, ''); if (f) typesChanged.add('#' + f) }) }));
  MDIFF = { typesChanged, st, removed: d.removed, tablesNew: new Set(d.tablesNew), tablesGone: d.tablesGone, tabChanged, classesNew: new Set([...flowB].filter(c => !flowA.has(c))), typesNew: new Set([...typesB].filter(t => !typesA.has(t))), d };
  $('#mdsum') && ($('#mdsum').innerHTML = `<span style="color:${DCOL.added}">+${d.added.length} novas</span> · <span style="color:${DCOL.changed}">${d.changed.length} alteradas</span> · <span style="color:${DCOL.removed}">−${d.removed.length} removidas</span> · <b style="color:${DCOL.breaking}">${d.breaking} breaking</b>`);
}
function decorateDiff(data) {
  const D = MDIFF, byId = new Map(data.nodes.map(n => [n.id, n]));
  const rstate = r => D.st[r.method + ' ' + r.path] || 'same';
  const rank = { same: 0, changed: 1, added: 2, breaking: 3 };
  for (const n of data.nodes) {
    let s = 'same';
    if (n.kind === 'route' && n.ref) { const r = DATA.routes.find(x => x.id === n.ref); if (r) s = rstate(r) }
    else if (n.kind === 'controller') {
      const rs = DATA.routes.filter(r => 'c:' + r.controller === n.id).map(rstate), gone = D.removed.filter(r => 'c:' + r.group === n.id).length;
      s = rs.length && rs.every(x => x === 'added') ? 'added' : rs.reduce((a, x) => rank[x] > rank[a] ? (x === 'added' ? 'changed' : x) : a, 'same');
      if (gone) s = 'breaking'; n.gone = gone;
    }
    else if (n.kind === 'table') s = D.tablesNew.has(n.label) ? 'added' : D.tabChanged.has(n.label) ? 'changed' : 'same';
    else if (n.kind === 'type') s = D.typesNew.has(n.label) ? 'added' : D.typesChanged.has(n.label) || D.typesChanged.has('#' + n.label.toLowerCase()) ? 'changed' : 'same';
    else if (n.id?.startsWith('k:')) s = D.classesNew.has(n.label) ? 'added' : 'same';
    n.dstate = s; n.dcolor = DCOL[s];
  }
  // rotas e grupos removidos aparecem tracejados
  for (const r of D.removed) {
    const cid = 'c:' + r.group;
    if (MAPS.mode === 'overview') {
      if (!byId.has(cid)) { const g = { id: cid, kind: 'controller', label: r.group, routes: 0, size: 10, dstate: 'removed', dcolor: DCOL.removed, alwaysLabel: true }; data.nodes.push(g); byId.set(cid, g) }
    } else if (MAPS.kinds.route || MAPS.mode === 'focus') {
      const id = 'x:' + r.method + ' ' + r.path; data.nodes.push({ id, kind: 'route', label: `${r.method} ${r.path.replace(/^\/api\/v\d+/, '')}`, dstate: 'removed', dcolor: DCOL.removed });
      if (byId.has(cid)) data.links.push({ source: cid, target: id, color: DCOL.removed });
    }
  }
  if (MAPS.diffOnly) {
    const changed = new Set(data.nodes.filter(n => n.dstate !== 'same').map(n => n.id)), keep = new Set(changed);
    data.links.forEach(l => { if (changed.has(l.source)) keep.add(l.target); if (changed.has(l.target)) keep.add(l.source) });
    data.nodes = data.nodes.filter(n => keep.has(n.id)); data.links = data.links.filter(l => keep.has(l.source) && keep.has(l.target));
  }
  data.links.forEach(l => { const a = byId.get(l.source), b = byId.get(l.target); if ((a?.dstate === 'added' || b?.dstate === 'added') && !l.color) l.color = DCOL.added });
  const lg = $('#mlegend'); if (lg) lg.innerHTML = `<span><span class="dsw" style="background:${DCOL.added}"></span>novo</span><span><span class="dsw" style="background:${DCOL.changed}"></span>alterado</span><span><span class="dsw" style="background:${DCOL.breaking}"></span>breaking change</span><span><span class="dsw dashed"></span>removido</span><span><span class="dsw" style="background:var(--dim);opacity:.4"></span>sem mudança</span>`;
  return data;
}

/* =================== MODAIS PADRÃO =================== */
function uiConfirm({ title = 'Confirmar', msg = '', ok = 'Confirmar', cancel = 'Cancelar', danger = false } = {}) {
  return new Promise(res => {
    const d = document.createElement('dialog'); d.className = 'mdl mdl-confirm';
    d.innerHTML = `<div class="dlghead"><span class="dlgicon ${danger ? 'danger' : ''}">${danger ? '!' : '?'}</span><h3>${esc(title)}</h3><button class="ghost icon dlgx" value="0" title="Fechar (Esc)">✕</button></div>
      <div class="dlgbody"><p>${msg}</p></div>
      <div class="row end dlgfoot"><button value="0">${esc(cancel)}</button><button value="1" class="${danger ? 'dangerbtn' : 'primary'}">${esc(ok)}</button></div>`;
    document.body.appendChild(d);
    const done = v => { d.close(); d.remove(); res(v) };
    d.querySelectorAll('button[value]').forEach(b => b.onclick = () => done(b.value === '1'));
    d.addEventListener('cancel', e => { e.preventDefault(); done(false) });
    d.addEventListener('click', e => { if (e.target === d) done(false) });
    if (LANG !== 'pt') translate(d);
    d.showModal(); d.querySelector('button[value="1"]').focus();
  });
}
window.uiConfirm = uiConfirm;
/* cabeçalho com ✕, rodapé fixo, clique fora fecha */
document.querySelectorAll('body > dialog').forEach(d => {
  d.classList.add('mdl');
  const h = d.querySelector(':scope > h3'); if (!h) return;
  const head = document.createElement('div'); head.className = 'dlghead'; h.before(head); head.appendChild(h);
  const x = document.createElement('button'); x.className = 'ghost icon dlgx'; x.title = 'Fechar (Esc)'; x.textContent = '✕'; x.onclick = () => d.close(); head.appendChild(x);
  const foot = [...d.querySelectorAll(':scope > .row.end')].pop(); if (foot) foot.classList.add('dlgfoot');
  const body = document.createElement('div'); body.className = 'dlgbody';
  [...d.children].filter(c => c !== head && c !== foot).forEach(c => body.appendChild(c));
  head.after(body);
  d.addEventListener('mousedown', e => { d._downOut = e.target === d });
  d.addEventListener('click', e => { if (e.target === d && d._downOut) d.close() });
});
/* atalhos: Alt+1..8 trocam de aba */
document.addEventListener('keydown', e => {
  if (e.altKey && /^[1-8]$/.test(e.key) && DATA) { e.preventDefault(); go(['dash', 'routes', 'map', 'issues', 'tables', 'types', 'tests', 'versions'][+e.key - 1]) }
});
document.querySelectorAll('#nav button').forEach((b, i) => b.title = `${b.textContent.trim().replace(/\d+$/, '').trim()} (Alt+${i + 1})`);

/* ---------- guia "Como usar" (botão ?, tecla ? e tela inicial) ---------- */
const HELP = {
  pt: {
    title: 'Como usar o RouteDoc', ok: 'Entendi', auto: 'mostrar ao abrir', btn: 'Como usar',
    secs: [
      ['1. Abra um projeto', [
        'Clique em <b>＋</b> no topo e escolha uma das três formas:',
        '<b>Pasta do código</b> (C#/ASP.NET Core): análise completa, com fluxo até as tabelas e problemas. Numa solução com várias APIs, escolha qual documentar.',
        '<b>Link da API</b>: qualquer linguagem via Swagger/OpenAPI; cole o endereço que você abre no navegador. Se a página tiver vários documentos, escolha quais abrir.',
        '<b>Arquivo Swagger</b>: envie ou cole um <code>swagger.json</code> para um teste rápido.',
        'Para experimentar, abra a pasta <code>exemplo</code> que vem junto (na tela inicial há um atalho para ela). Troque, renomeie ou remova projetos pelo seletor ao lado do logo.']],
      ['2. Entenda as abas', [
        '<b>Painel</b>: números do projeto. Passe o mouse nos <b>?</b> para saber o que cada um significa; tudo é clicável.',
        '<b>Rotas</b>: escolha uma rota à esquerda e veja o que ela recebe, o que faz por dentro, quando recusa e o que devolve.',
        '<b>Mapa</b>: grafo de grupos, classes e tabelas. Duplo clique foca num nó; o modo diferenças compara com uma versão anterior.',
        '<b>Problemas</b>: riscos encontrados no código, com severidade, trecho e correção sugerida. Exporte o relatório pelo botão Exportar.',
        '<b>Tabelas</b> e <b>Tipos</b>: colunas, modelos e quem lê ou grava cada um.']],
      ['3. Teste as rotas', [
        'Na aba Rotas, o <b>cliente HTTP</b> fica à direita (recolha com <b>›</b> se quiser mais espaço).',
        'Escolha o ambiente no topo (<b>Ambientes</b> define a URL base e variáveis como <code>{{token}}</code>) e clique em <b>Enviar</b>.',
        'O histórico guarda as últimas chamadas; o botão cURL copia o comando pronto.']],
      ['4. Automatize e compare', [
        '<b>Testes</b>: monte roteiros com várias rotas, defina o status esperado e campos obrigatórios, e rode tudo de uma vez. <b>⚡ Fumaça</b> cria um roteiro com os GET simples. Para rodar no pipeline, use <b>Relatório › Roteiro para CI</b> e <code>python routedoc.py test arquivo.json</code>.',
        '<b>Versões</b>: a cada análise que muda algo fica uma foto; compare duas e veja rotas novas, removidas e breaking changes.']],
      ['5. Banco e IA (opcionais)', [
        '<b>Banco</b>: as connection strings do projeto aparecem para conectar com um clique. Só leitura: dá para ver dados e conferir código × banco.',
        '<b>✦ IA</b>: resumo de cada rota. Clique em <b>✦ IA</b> no topo, escolha um provedor, siga os 3 passos e use <b>Testar conexão</b>.',
        'Senhas e chaves ficam só no seu computador, em <code>routedoc.config.json</code>.']],
      ['Atalhos', [
        '<kbd>Alt</kbd>+<kbd>1</kbd>…<kbd>8</kbd> trocam de aba · <kbd>/</kbd> busca · <kbd>?</kbd> abre este guia · <kbd>Esc</kbd> fecha janelas.',
        'Voltar e Avançar do navegador funcionam, e o endereço de cada tela pode ser salvo ou compartilhado.']],
    ],
  },
  en: {
    title: 'How to use RouteDoc', ok: 'Got it', auto: 'show on startup', btn: 'How to use',
    secs: [
      ['1. Open a project', [
        'Click <b>＋</b> at the top and choose one of three ways:',
        '<b>Source folder</b> (C#/ASP.NET Core): full analysis, with the flow down to the tables and issues. In a solution with several APIs, pick which one to document.',
        '<b>API link</b>: any language via Swagger/OpenAPI; paste the address you open in the browser. If the page has several documents, choose which to open.',
        '<b>Swagger file</b>: upload or paste a <code>swagger.json</code> for a quick test.',
        'To try it, open the <code>exemplo</code> folder included in the download. Switch, rename or remove projects with the selector next to the logo.']],
      ['2. Understand the tabs', [
        '<b>Dashboard</b>: project numbers. Hover the <b>?</b> to see what each one means; everything is clickable.',
        '<b>Routes</b>: pick a route on the left and see what it receives, what it does inside, when it refuses and what it returns.',
        '<b>Map</b>: graph of groups, classes and tables. Double-click focuses a node; diff mode compares with an earlier version.',
        '<b>Issues</b>: risks found in the code, with severity, snippet and suggested fix. Export the report with the Export button.',
        '<b>Tables</b> and <b>Types</b>: columns, models and who reads or writes each one.']],
      ['3. Try the routes', [
        'In the Routes tab, the <b>HTTP client</b> is on the right (collapse it with <b>›</b> for more room).',
        'Pick the environment at the top (<b>Environments</b> sets the base URL and variables such as <code>{{token}}</code>) and click <b>Send</b>.',
        'History keeps the latest calls; the cURL button copies the ready command.']],
      ['4. Automate and compare', [
        '<b>Tests</b>: build scripts with several routes, set the expected status and required fields, and run them all at once. <b>⚡ Smoke</b> creates a script with the simple GETs. To run it in a pipeline, use <b>Report › Script for CI</b> and <code>python routedoc.py test file.json</code>.',
        '<b>Versions</b>: every analysis that changes something leaves a snapshot; compare two and see new and removed routes and breaking changes.']],
      ['5. Database and AI (optional)', [
        '<b>Database</b>: the project connection strings show up to connect with one click. Read-only: browse data and check code × database.',
        '<b>✦ AI</b>: a summary of each route. Click <b>✦ AI</b> at the top, choose a provider, follow the 3 steps and use <b>Test connection</b>.',
        'Passwords and keys stay on your computer only, in <code>routedoc.config.json</code>.']],
      ['Shortcuts', [
        '<kbd>Alt</kbd>+<kbd>1</kbd>…<kbd>8</kbd> switch tabs · <kbd>/</kbd> search · <kbd>?</kbd> opens this guide · <kbd>Esc</kbd> closes windows.',
        'The browser Back and Forward buttons work, and each screen address can be saved or shared.']],
    ],
  },
  es: {
    title: 'Cómo usar RouteDoc', ok: 'Entendido', auto: 'mostrar al abrir', btn: 'Cómo usar',
    secs: [
      ['1. Abre un proyecto', [
        'Haz clic en <b>＋</b> arriba y elige una de las tres formas:',
        '<b>Carpeta del código</b> (C#/ASP.NET Core): análisis completo, con el flujo hasta las tablas y los problemas. En una solución con varias APIs, elige cuál documentar.',
        '<b>Enlace de la API</b>: cualquier lenguaje vía Swagger/OpenAPI; pega la dirección que abres en el navegador. Si la página tiene varios documentos, elige cuáles abrir.',
        '<b>Archivo Swagger</b>: sube o pega un <code>swagger.json</code> para una prueba rápida.',
        'Para probar, abre la carpeta <code>exemplo</code> incluida en la descarga. Cambia, renombra o quita proyectos con el selector junto al logo.']],
      ['2. Entiende las pestañas', [
        '<b>Panel</b>: números del proyecto. Pasa el ratón por los <b>?</b> para ver qué significa cada uno; todo es clicable.',
        '<b>Rutas</b>: elige una ruta a la izquierda y mira qué recibe, qué hace por dentro, cuándo rechaza y qué devuelve.',
        '<b>Mapa</b>: grafo de grupos, clases y tablas. Doble clic enfoca un nodo; el modo diferencias compara con una versión anterior.',
        '<b>Problemas</b>: riesgos encontrados en el código, con severidad, fragmento y corrección sugerida. Exporta el informe con el botón Exportar.',
        '<b>Tablas</b> y <b>Tipos</b>: columnas, modelos y quién lee o escribe cada uno.']],
      ['3. Prueba las rutas', [
        'En la pestaña Rutas, el <b>cliente HTTP</b> está a la derecha (recógelo con <b>›</b> si quieres más espacio).',
        'Elige el entorno arriba (<b>Entornos</b> define la URL base y variables como <code>{{token}}</code>) y haz clic en <b>Enviar</b>.',
        'El historial guarda las últimas llamadas; el botón cURL copia el comando listo.']],
      ['4. Automatiza y compara', [
        '<b>Pruebas</b>: arma guiones con varias rutas, define el estado esperado y los campos obligatorios, y ejecuta todo de una vez. <b>⚡ Humo</b> crea un guion con los GET simples. Para ejecutarlo en el pipeline, usa <b>Informe › Guion para CI</b> y <code>python routedoc.py test archivo.json</code>.',
        '<b>Versiones</b>: cada análisis que cambia algo deja una foto; compara dos y mira rutas nuevas, eliminadas y breaking changes.']],
      ['5. Base de datos e IA (opcionales)', [
        '<b>Base</b>: las cadenas de conexión del proyecto aparecen para conectar con un clic. Solo lectura: ver datos y verificar código × base.',
        '<b>✦ IA</b>: resumen de cada ruta. Haz clic en <b>✦ IA</b> arriba, elige un proveedor, sigue los 3 pasos y usa <b>Probar conexión</b>.',
        'Las contraseñas y claves quedan solo en tu computadora, en <code>routedoc.config.json</code>.']],
      ['Atajos', [
        '<kbd>Alt</kbd>+<kbd>1</kbd>…<kbd>8</kbd> cambian de pestaña · <kbd>/</kbd> busca · <kbd>?</kbd> abre esta guía · <kbd>Esc</kbd> cierra ventanas.',
        'Los botones Atrás y Adelante del navegador funcionan, y la dirección de cada pantalla se puede guardar o compartir.']],
    ],
  },
};
/* ---------- novidades, dados e relato (na mesma janela do guia) ----------
   A versão mais nova fica em cima. Ao publicar uma versão, inclua aqui o que mudou para quem usa: é isso que abre o aviso uma vez. */
const NEWS = [
  ['1.3.0', '2026-12-23', {
    pt: ['O botão <b>?</b> reúne o guia, as novidades de cada versão, onde ficam seus dados e como relatar um problema.', 'Depois de atualizar, o RouteDoc mostra uma vez o que mudou.'],
    en: ['The <b>?</b> button brings together the guide, what is new in each version, where your data is kept and how to report a problem.', 'After an update, RouteDoc shows you once what changed.'],
    es: ['El botón <b>?</b> reúne la guía, las novedades de cada versión, dónde están tus datos y cómo reportar un problema.', 'Después de actualizar, RouteDoc muestra una vez lo que cambió.'] }],
  ['1.2.0', '2026-12-23', {
    pt: ['Mostra as tabelas usadas direto pelo <code>DbContext</code> do Entity Framework.', 'Lê rotas feitas com FastEndpoints e Wolverine.', 'Abre mais rápido: relê só os arquivos que mudaram desde a última vez.', 'Avisa quando o fluxo é maior do que o mostrado e podem faltar etapas.'],
    en: ['Shows the tables used directly through the Entity Framework <code>DbContext</code>.', 'Reads routes built with FastEndpoints and Wolverine.', 'Opens faster: it only rereads the files that changed since last time.', 'Tells you when a flow is longer than what is shown and steps may be missing.'],
    es: ['Muestra las tablas usadas directamente por el <code>DbContext</code> de Entity Framework.', 'Lee rutas hechas con FastEndpoints y Wolverine.', 'Abre más rápido: solo vuelve a leer los archivos que cambiaron desde la última vez.', 'Avisa cuando el flujo es más largo de lo que se muestra y pueden faltar pasos.'] }],
  ['1.1.0', '2026-12-18', {
    pt: ['Lê rotas de minimal API e liga os comandos do MediatR a quem os executa.', 'O cliente HTTP explica em palavras simples por que a API não respondeu.', 'O topo e a barra de testes se ajustam a telas menores, e o menu Exportar não sai mais da tela.'],
    en: ['Reads minimal API routes and links MediatR commands to their handlers.', 'The HTTP client explains in plain words why the API did not respond.', 'The top bar and the test bar adapt to smaller screens, and the Export menu no longer runs off the screen.'],
    es: ['Lee rutas de minimal API y conecta los comandos de MediatR con quien los ejecuta.', 'El cliente HTTP explica con palabras simples por qué la API no respondió.', 'La barra superior y la de pruebas se adaptan a pantallas pequeñas, y el menú Exportar ya no se sale de la pantalla.'] }],
  ['1.0.0', '2026-12-15', {
    pt: ['Primeira versão: rotas explicadas, mapa, problemas, cliente HTTP, testes e comparação de versões.'],
    en: ['First version: explained routes, map, issues, HTTP client, tests and version comparison.'],
    es: ['Primera versión: rutas explicadas, mapa, problemas, cliente HTTP, pruebas y comparación de versiones.'] }],
];
const ABOUT = {
  pt: {
    btn: 'Ajuda', nav: 'Ir para', use: 'Como usar', news: 'Novidades', data: 'Onde ficam meus dados', report: 'Relatar problema', ver: 'Versão',
    dataTxt: dir => [
      `<b>Tudo fica neste computador</b>, sem conta e sem servidor na internet. O RouteDoc só lê o seu código, nunca altera.`,
      `<b>Na pasta do programa</b>, ${dir}: a lista de projetos (<code>projects.json</code>), as conexões de banco e as chaves de IA (<code>routedoc.config.json</code>) e, em <code>.cache</code>, as leituras, as versões, os roteiros de teste e os resumos da IA.`,
      `<b>Neste navegador</b>: os ambientes, com os tokens que você preencher, os dados das requisições, as últimas 60 chamadas com as respostas e as suas preferências. Se você limpar os dados do navegador, essa parte some. Se o RouteDoc abrir em outra porta, ela não aparece.`,
      `<b>Senhas, chaves e tokens ficam em texto simples, sem criptografia.</b> Quem usa este computador consegue ler. Se o projeto tiver uma conexão de teste nos arquivos dele, o RouteDoc pode copiá-la ao abrir, com a senha, para o <code>routedoc.config.json</code>.`,
      `<b>O que sai daqui</b>: o resumo por IA na nuvem envia o código da rota para o provedor que você escolheu; com IA no seu PC, o código não sai. Links de Swagger (conferidos de tempos em tempos), chamadas do cliente e dos testes e consultas ao banco vão direto para o endereço informado.`,
      `<b>Para ter uma cópia</b>, feche o RouteDoc e copie a pasta dele inteira. Ela leva as senhas junto, então não compartilhe. O que está no navegador não vai nessa cópia. Ao baixar uma versão nova, substitua os arquivos na mesma pasta para manter tudo.`],
    reportTxt: a => `Algo não funcionou ou ficou confuso? ${a}. A página recebe só o nome do programa, a versão e o idioma: seu código e seus dados não vão junto.`,
  },
  en: {
    btn: 'Help', nav: 'Go to', use: 'How to use', news: "What's new", data: 'Where my data is stored', report: 'Report a problem', ver: 'Version',
    dataTxt: dir => [
      `<b>Everything stays on this computer</b>, with no account and no server on the internet. RouteDoc only reads your code and never changes it.`,
      `<b>In the program folder</b>, ${dir}: the project list (<code>projects.json</code>), the database connections and AI keys (<code>routedoc.config.json</code>) and, in <code>.cache</code>, saved analyses, versions, test scripts and AI summaries.`,
      `<b>In this browser</b>: your environments, with any tokens you fill in, request data, the last 60 calls with their responses and your preferences. If you clear the browser data, this part is gone. If RouteDoc opens on another port, it will not show up.`,
      `<b>Passwords, keys and tokens are stored as plain text, without encryption.</b> Anyone using this computer can read them. If the project has a test connection in its files, RouteDoc may copy it, password included, to <code>routedoc.config.json</code> when you open the project.`,
      `<b>What leaves this computer</b>: the cloud AI summary sends the route code to the provider you chose; with AI on your own PC, the code stays here. Swagger links (rechecked from time to time), calls from the client and the tests, and database queries go straight to the address you entered.`,
      `<b>To keep a copy</b>, close RouteDoc and copy its whole folder. Your passwords go with it, so do not share it. What is in the browser is not part of that copy. When you download a new version, replace the files in the same folder to keep everything.`],
    reportTxt: a => `Something did not work or was confusing? ${a}. The page only receives the program name, version and language: your code and your data are not sent.`,
  },
  es: {
    btn: 'Ayuda', nav: 'Ir a', use: 'Cómo usar', news: 'Novedades', data: 'Dónde quedan mis datos', report: 'Reportar un problema', ver: 'Versión',
    dataTxt: dir => [
      `<b>Todo queda en esta computadora</b>, sin cuenta y sin servidor en internet. RouteDoc solo lee tu código, nunca lo cambia.`,
      `<b>En la carpeta del programa</b>, ${dir}: la lista de proyectos (<code>projects.json</code>), las conexiones a bases de datos y las claves de IA (<code>routedoc.config.json</code>) y, en <code>.cache</code>, las lecturas, las versiones, los guiones de prueba y los resúmenes de la IA.`,
      `<b>En este navegador</b>: los entornos, con los tokens que completes, los datos de las solicitudes, las últimas 60 llamadas con sus respuestas y tus preferencias. Si borras los datos del navegador, esta parte se pierde. Si RouteDoc se abre en otro puerto, no aparece.`,
      `<b>Las contraseñas, claves y tokens quedan en texto simple, sin cifrar.</b> Quien use esta computadora puede leerlos. Si el proyecto tiene una conexión de prueba en sus archivos, RouteDoc puede copiarla al abrirlo, con la contraseña, a <code>routedoc.config.json</code>.`,
      `<b>Lo que sale de aquí</b>: el resumen por IA en la nube envía el código de la ruta al proveedor que elegiste; con IA en tu PC, el código no sale. Los enlaces de Swagger (revisados cada cierto tiempo), las llamadas del cliente y de las pruebas y las consultas a la base van directo a la dirección que indicaste.`,
      `<b>Para tener una copia</b>, cierra RouteDoc y copia su carpeta completa. Lleva también las contraseñas, así que no la compartas. Lo que está en el navegador no va en esa copia. Al descargar una versión nueva, reemplaza los archivos en la misma carpeta para conservar todo.`],
    reportTxt: a => `¿Algo no funcionó o fue confuso? ${a}. La página solo recibe el nombre del programa, la versión y el idioma: tu código y tus datos no se envían.`,
  },
};
const HL = HELP[LANG] ? LANG : 'pt', AB = ABOUT[HL];
let APP = {}; // versão, pasta do programa e novidades já vistas (vem do routedoc.py)
const newsHtml = () => NEWS.map(([v, d, t]) => `<p class="nver"><b>${AB.ver} ${v}</b> <time datetime="${d}">${new Date(d + 'T12:00').toLocaleDateString(document.documentElement.lang, { dateStyle: 'medium' })}</time></p><ul>${t[HL].map(x => `<li>${x}</li>`).join('')}</ul>`).join('');
function newsSeen() { if (!APP.versao) return; APP.vista = APP.versao; LS.set('novidade', APP.versao); postJson('/api/app/vista', {}).catch(() => { }) }
function openHelp(part) {
  const H = HELP[HL], dlg = $('#helpDlg'), only = part === 'so-novidades';
  const url = `https://paulomunari.com.br/relatar/?projeto=routedoc${APP.versao ? '&versao=' + encodeURIComponent(APP.versao) : ''}&lang=${HL}`;
  const sec = (id, t, body) => `<section${id ? ` id="aj-${id}"` : ''}><h4 tabindex="-1">${t}</h4>${body}</section>`, ps = a => a.map(p => `<p>${p}</p>`).join('');
  $('#helpTitle').textContent = only ? AB.news : AB.btn;
  $('#helpBody').innerHTML = `<div translate="no">${only ? '' : `<div class="helpnav" role="navigation" aria-label="${AB.nav}">${[['uso', AB.use], ['novidades', AB.news], ['dados', AB.data], ['relatar', AB.report]].map(([k, t]) => `<button type="button" data-ir="${k}">${t}</button>`).join('')}</div>`}
    <div class="howto">${only ? sec('', 'RouteDoc', newsHtml()) : H.secs.map(([t, p], i) => sec(i ? '' : 'uso', t, ps(p))).join('') + sec('novidades', AB.news, newsHtml())
    + sec('dados', AB.data, ps(AB.dataTxt(APP.pasta ? `<code class="pasta">${esc(APP.pasta)}</code>` : '<code>RouteDoc</code>'))) + sec('relatar', AB.report, `<p>${AB.reportTxt(`<a href="${esc(url)}" target="_blank" rel="noopener">${AB.report}</a>`)}</p>`)}</div></div>`;
  const ir = k => { const h = $(`#aj-${k} h4`); h.parentElement.scrollIntoView({ block: 'start' }); h.focus({ preventScroll: true }) };
  dlg.querySelectorAll('[data-ir]').forEach(b => b.onclick = () => ir(b.dataset.ir));
  $('#helpOk').textContent = H.ok; $('#helpAutoTxt').textContent = H.auto;
  $('#helpAutoL').style.visibility = only ? 'hidden' : '';
  $('#helpAuto').checked = LS.get('helpAuto', true);
  if (!dlg.open) dlg.showModal();
  dlg.querySelector('.dlgbody').scrollTop = 0;
  if (only) $('#helpOk').focus(); else { LS.set('helpSeen', true); if (typeof part === 'string') ir(part) }
  newsSeen();
}
$('#helpBtn').title = AB.btn + ' (?)'; $('#helpBtn').setAttribute('aria-label', AB.btn);
$('#helpBtn').onclick = () => openHelp();
document.addEventListener('click', e => { const a = e.target.closest('[data-ajuda]'); if (a) { e.preventDefault(); openHelp(a.dataset.ajuda) } });
$('#helpOk').onclick = () => $('#helpDlg').close();
$('#helpAuto').onchange = e => LS.set('helpAuto', e.target.checked);
document.addEventListener('keydown', e => {
  if (e.key === '?' && !e.ctrlKey && !e.altKey && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName || '') && !document.activeElement?.isContentEditable && !document.querySelector('dialog[open]')) { e.preventDefault(); openHelp() }
});
// ao abrir: o guia para quem chega; as novidades, uma vez, para quem já usava (mesmo sem nada marcado ainda)
(async () => {
  try { const r = await fetch('/api/app'); if (r.ok) APP = await r.json() } catch { }
  const used = USED || APP.usado, seen = APP.versao && [APP.vista, LS.get('novidade', null)].includes(APP.versao);
  if (!used) newsSeen();
  await new Promise(r => setTimeout(r, 900));
  if (document.querySelector('dialog[open]')) return;
  if (used && !seen && NEWS[0][0] === APP.versao) { if (!NOTIPS) openHelp('so-novidades') }
  else if (!APP.vista && !LS.get('helpSeen', false) && LS.get('helpAuto', true) || !used) openHelp();
})();
Object.assign(EN, { 'Roteiro para CI': 'Script for CI', 'rodar com: python routedoc.py test': 'run with: python routedoc.py test', '? Como usar o RouteDoc': '? How to use RouteDoc', 'Seu código é lido neste computador. Só vai para a internet se você usar o resumo por IA na nuvem.': 'Your code is read on this computer. It only goes to the internet if you use the cloud AI summary.', 'Onde ficam meus dados': 'Where my data is stored', 'Neste computador, a senha fica salva sem criptografia em': 'On this computer, the password is stored without encryption in' });
Object.assign(ES, { 'Roteiro para CI': 'Guion para CI', 'rodar com: python routedoc.py test': 'ejecutar con: python routedoc.py test', '? Como usar o RouteDoc': '? Cómo usar RouteDoc', 'Seu código é lido neste computador. Só vai para a internet se você usar o resumo por IA na nuvem.': 'Tu código se lee en esta computadora. Solo va a internet si usas el resumen por IA en la nube.', 'Onde ficam meus dados': 'Dónde quedan mis datos', 'Neste computador, a senha fica salva sem criptografia em': 'En esta computadora, la contraseña queda guardada sin cifrar en' });

// Nomes e explicações dos problemas em inglês e espanhol (o analisador gera em português).
const RULE_TX = {
  en: {
    'missing-return': ['Result discarded (missing return)', 'The `if` detects the error but does not stop the flow: execution continues as if it were valid.'],
    'empty-catch': ['Swallowed exception (empty catch)', 'Errors are silenced; the caller gets an apparent success and the problem never shows up in the logs.'],
    'sql-injection': ['SQL built with concatenation/interpolation', 'Values go straight into the SQL string: risk of SQL injection and of errors with quotes/accents.'],
    'public-write': ['Public route that changes data', 'The route is open (marked as public or, in a minimal API, without `RequireAuthorization`) and writes/changes data without requiring a token.'],
    'async-void': ['`async void`', 'Exceptions in `async void` crash the process and cannot be awaited.'],
    'blocking-async': ['Synchronous blocking in async code', '`.Result`/`.Wait()` block the thread and can cause deadlocks and lower throughput.'],
    'n-plus-one': ['Database query inside a loop (N+1)', 'A repository is called on every iteration: many database round trips for large lists.'],
    'catch-unused': ['Exception caught and ignored', 'The `catch (Exception ex)` does not use, log or rethrow `ex`.'],
    'no-modelstate': ['Body received without validating ModelState', 'The action receives `[FromBody]` but does not check `ModelState.IsValid`.'],
    'throw-ex': ['`throw ex;` loses the stack trace', 'Use `throw;` to rethrow and keep the origin.'],
    'generic-exception': ['Generic exception', '`throw new Exception(...)`/`throw new(...)` makes it hard to handle specific errors.'],
    'async-no-await': ['`async` without `await`', 'The method is `async` but awaits nothing: needless overhead and warning CS1998.'],
    'no-summary': ['Route without a Swagger description', '`[SwaggerOperation]` with a summary is missing (or `.WithSummary(...)` in a minimal API).'],
  },
  es: {
    'missing-return': ['Resultado descartado (falta return)', 'El `if` detecta el error pero no interrumpe el flujo: la ejecución sigue como si fuera válido.'],
    'empty-catch': ['Excepción silenciada (catch vacío)', 'Los errores se silencian; quien llama recibe un éxito aparente y el problema no aparece en los logs.'],
    'sql-injection': ['SQL armado con concatenación/interpolación', 'Los valores entran directo en el SQL: riesgo de inyección SQL y de errores con comillas/acentos.'],
    'public-write': ['Ruta pública que modifica datos', 'La ruta está abierta (marcada como pública o, en una minimal API, sin `RequireAuthorization`) y graba/modifica datos sin exigir token.'],
    'async-void': ['`async void`', 'Las excepciones en `async void` tumban el proceso y no se pueden esperar.'],
    'blocking-async': ['Bloqueo síncrono en código asíncrono', '`.Result`/`.Wait()` bloquean el hilo y pueden causar deadlock y menor rendimiento.'],
    'n-plus-one': ['Consulta a la base dentro de un bucle (N+1)', 'Se llama a un repositorio en cada iteración: muchas idas a la base con listas grandes.'],
    'catch-unused': ['Excepción capturada e ignorada', 'El `catch (Exception ex)` no usa, registra ni relanza `ex`.'],
    'no-modelstate': ['Cuerpo recibido sin validar ModelState', 'La acción recibe `[FromBody]` pero no verifica `ModelState.IsValid`.'],
    'throw-ex': ['`throw ex;` pierde el stack trace', 'Usa `throw;` para relanzar y conservar el origen.'],
    'generic-exception': ['Excepción genérica', '`throw new Exception(...)`/`throw new(...)` dificulta tratar errores específicos.'],
    'async-no-await': ['`async` sin `await`', 'El método es `async` pero no espera nada: sobrecarga innecesaria y aviso CS1998.'],
    'no-summary': ['Ruta sin descripción en Swagger', 'Falta `[SwaggerOperation]` con resumen (o `.WithSummary(...)` en una minimal API).'],
  },
};
function localizeIssues(d) {
  const tx = RULE_TX[LANG]; if (!tx || !d || !d.routes) return;
  for (const r of d.routes) {
    for (const i of r.issues || []) { const t = tx[i.rule]; if (t) { i.title = t[0]; i.detail = t[1] } }
    if (r.warnings && r.issues) r.warnings = r.issues.map(i => i.title);
  }
}

// textos da leitura online, do assistente de IA e das mensagens de erro
Object.assign(EN, {
 "Lendo o arquivo…": "Reading the file…",
 "O arquivo está em YAML. Exporte em JSON e tente de novo.": "The file is in YAML. Export it as JSON and try again.",
 "O arquivo não é um JSON de Swagger/OpenAPI válido.": "The file is not a valid Swagger/OpenAPI JSON.",
 "Escolha uma pasta.": "Choose a folder.",
 "Escolha o arquivo swagger.json.": "Choose the swagger.json file.",
 "Cole o link do Swagger.": "Paste the Swagger link.",
 "Marque pelo menos um documento.": "Select at least one document.",
 "procurando o Swagger…": "looking for the Swagger…",
 "baixando e analisando…": "downloading and analyzing…",
 "baixando": "downloading",
 "analisando…": "analyzing…",
 "Esta página tem": "This page has",
 "documentos. Marque quais abrir (cada um vira um projeto):": "documents. Select which to open (each one becomes a project):",
 "O RouteDoc não respondeu. Confira se a janela dele continua aberta no terminal.": "RouteDoc did not respond. Check that its terminal window is still open.",
 "O RouteDoc não respondeu.": "RouteDoc did not respond.",
 "APIs grandes podem levar alguns segundos na primeira vez.": "Large APIs can take a few seconds the first time.",
 "Analisando o projeto…": "Analyzing the project…",
 "Tentar de novo": "Try again",
 "Escolher outro projeto": "Choose another project",
 "Sem leitura online: mostrando a cópia salva em": "Could not read online: showing the copy saved on",
 "Lido online às": "Read online at",
 "↻ Atualizar agora": "↻ Refresh now",
 "A API continua fora do ar": "The API is still offline",
 "Nada mudou na documentação": "Nothing changed in the documentation",
 "Sem acesso ao código ou à rede? Envie o": "No access to the code or the network? Upload the",
 "Arquivos grandes também funcionam.": "Large files work too.",
 "ou cole o conteúdo do JSON": "or paste the JSON content",
 "Cole o endereço que você abre no navegador para ver o Swagger, o link do JSON ou só a raiz da API. O RouteDoc acha o documento sozinho, em qualquer linguagem.": "Paste the address you open in the browser to see the Swagger, the JSON link or just the API root. RouteDoc finds the document on its own, in any language.",
 "Filtrar grupos…": "Filter groups…",
 "Tipos compartilhados por pelo menos": "Types shared by at least",
 "Automático": "Automatic",
 "20 grupos": "20 groups",
 "10 grupos": "10 groups",
 "Grupos de rotas (círculos) ligados aos tipos que compartilham (triângulos). Tipos usados por poucos grupos ficam ocultos; ajuste abaixo.": "Route groups (circles) linked to the types they share (triangles). Types used by few groups are hidden; adjust below.",
 "Grupos, rotas e tipos, conforme os filtros abaixo.": "Groups, routes and types, according to the filters below.",
 "itens mais conectados. Use": "most connected items. Use",
 "Mostrando os": "Showing the",
 "ou desmarque tipos para ver o resto.": "or uncheck types to see the rest.",
 "Nada para mostrar com estes filtros.": "Nothing to show with these filters.",
 "rotas com descrição": "routes with a description",
 "rotas têm descrição no Swagger": "routes have a description in the Swagger",
 "Ainda não configurado: leva uns 2 minutos e é grátis.": "Not set up yet: it takes about 2 minutes and it is free.",
 "trocar": "change",
 "Configurar a IA": "Set up the AI",
 "Abrir configuração da IA": "Open AI settings",
 "Resumo por IA": "AI summary",
 "Opcional. Explica cada rota em texto simples. Escolha onde a IA vai rodar:": "Optional. Explains each route in plain text. Choose where the AI will run:",
 "No seu PC · grátis, sem conta. O código não sai da máquina.": "On your PC · free, no account. The code never leaves the machine.",
 "No seu PC · grátis, com janela para escolher modelos.": "On your PC · free, with a window to choose models.",
 "Na nuvem · plano grátis, muito rápido. O código é enviado para o provedor.": "In the cloud · free plan, very fast. The code is sent to the provider.",
 "Na nuvem · plano grátis com conta Google. O código é enviado para o provedor.": "In the cloud · free plan with a Google account. The code is sent to the provider.",
 "Na nuvem · vários modelos grátis. O código é enviado para o provedor.": "In the cloud · several free models. The code is sent to the provider.",
 "Baixe e instale em": "Download and install from",
 "No terminal, baixe um modelo (cerca de 5 GB):": "In the terminal, download a model (about 5 GB):",
 "Clique em": "Click",
 "Testar conexão": "Test connection",
 ". Pede uns 8 GB de memória livre.": ". It needs about 8 GB of free memory.",
 "Baixe e carregue um modelo dentro do programa.": "Download and load a model inside the program.",
 "Na aba Developer, ligue o servidor e clique em": "In the Developer tab, start the server and click",
 "Crie uma conta e gere a chave em": "Create an account and generate the key at",
 "Entre com a conta Google e gere a chave em": "Sign in with your Google account and generate the key at",
 "Copie a chave e cole no campo abaixo. Ela fica salva só neste computador, sem criptografia.": "Copy the key and paste it in the field below. It is stored only on this computer, without encryption.",
 "e escolha um modelo que termina em “:free”.": "and choose a model ending in “:free”.",
 "chave salva (deixe em branco para manter)": "key saved (leave blank to keep it)",
 "cole a chave aqui": "paste the key here",
 "Avançado: endereço do provedor": "Advanced: provider address",
 "✓ Funcionando com a configuração atual.": "✓ Working with the current settings.",
 "testando…": "testing…",
 "Modelos disponíveis": "Available models",
 "✓ Funcionou! Clique em": "✓ It worked! Click",
 "e abra a aba": "and open the tab",
 "de uma rota.": "of a route.",
 "IA pronta para usar": "AI ready to use",
 "Configuração salva, mas ainda não testada": "Settings saved but not tested yet",
 "Ver um exemplo pronto": "See a ready-made example",
 "Abre uma API fictícia de loja para conhecer a ferramenta, sem configurar nada.": "Opens a fictional store API so you can get to know the tool, with nothing to set up.",
 "Sem código e sem rede: rotas, tipos, mapa e cliente a partir do swagger.json.": "No code and no network: routes, types, map and client from the swagger.json.",
 "A chave foi recusada. Copie de novo no site do provedor e cole sem espaços.": "The key was rejected. Copy it again from the provider's site and paste it without spaces.",
 "Falta a chave deste provedor. Siga o passo 1 para criar uma grátis.": "This provider's key is missing. Follow step 1 to create a free one.",
 "O limite gratuito do provedor foi atingido. Espere um pouco ou troque de modelo.": "The provider's free limit was reached. Wait a while or switch models.",
 "Esta rota tem código demais para o modelo escolhido. Tente um modelo com contexto maior.": "This route has too much code for the chosen model. Try one with a larger context.",
 "O modelo demorou demais para responder. Tente um modelo menor.": "The model took too long to respond. Try a smaller model.",
 "O provedor demorou demais para responder.": "The provider took too long to respond.",
 "O provedor respondeu com erro": "The provider responded with error",
 "Não consegui falar com o provedor:": "Could not reach the provider:",
 "O Ollama não está aberto em": "Ollama is not running at",
 "Instale em ollama.com, abra o programa e teste de novo.": "Install it from ollama.com, open it and test again.",
 "O LM Studio não respondeu em": "LM Studio did not respond at",
 "Abra o programa, carregue um modelo e ligue o servidor na aba Developer.": "Open it, load a model and start the server in the Developer tab.",
 "Conectado, mas sem nenhum modelo instalado. No terminal, rode:": "Connected, but no model is installed. In the terminal, run:",
 "Conectado, mas sem modelo carregado. Baixe e carregue um modelo no LM Studio.": "Connected, but no model is loaded. Download and load a model in LM Studio.",
 "Conectado, mas o modelo": "Connected, but the model",
 "Chave aceita, mas o modelo": "Key accepted, but the model",
 "não está instalado. Escolha um da lista.": "is not installed. Choose one from the list.",
 "não está instalado. No terminal, rode:": "is not installed. In the terminal, run:",
 "não existe mais nesse provedor. Escolha um da lista.": "no longer exists at this provider. Choose one from the list.",
 "não existe nesse provedor. Escolha outro da lista.": "does not exist at this provider. Choose another from the list.",
 "O modelo": "The model",
 "O documento está vazio.": "The document is empty.",
 "Isso é uma página HTML, não o JSON do Swagger.": "This is an HTML page, not the Swagger JSON.",
 "O documento está em YAML. Exporte em JSON e tente de novo.": "The document is in YAML. Export it as JSON and try again.",
 "O JSON está incompleto ou inválido": "The JSON is incomplete or invalid",
 "O JSON não parece um documento OpenAPI/Swagger (faltam \"openapi\"/\"swagger\" e \"paths\").": "The JSON does not look like an OpenAPI/Swagger document (\"openapi\"/\"swagger\" and \"paths\" are missing).",
 "o Swagger exige login. Baixe o swagger.json pelo navegador e use a opção \"Arquivo Swagger\".": "the Swagger requires a login. Download swagger.json in your browser and use the \"Swagger file\" option.",
 "A API respondeu com erro": "The API responded with error",
 "Tente de novo em instantes.": "Try again in a moment.",
 "A API respondeu": "The API responded",
 "Endereço não encontrado (404). Confira se o Swagger está ativo nesse ambiente.": "Address not found (404). Check whether Swagger is enabled in this environment.",
 "Não achei o servidor": "Could not find the server",
 "Confira o endereço, a internet ou a VPN.": "Check the address, your internet or the VPN.",
 "recusou a conexão. A API está rodando?": "refused the connection. Is the API running?",
 "demorou demais para responder.": "took too long to respond.",
 "O servidor": "The server",
 "Não consegui ler": "Could not read",
 "O link precisa começar com http:// ou https://": "The link must start with http:// or https://",
 "Abri o endereço, mas não achei o documento do Swagger nele. Cole o link direto do JSON (no Swagger UI, é o link pequeno abaixo do título da API).": "I opened the address but did not find the Swagger document there. Paste the direct JSON link (in Swagger UI, it is the small link below the API title)."
});
Object.assign(ES, {
 "Lendo o arquivo…": "Leyendo el archivo…",
 "O arquivo está em YAML. Exporte em JSON e tente de novo.": "El archivo está en YAML. Expórtalo en JSON e inténtalo de nuevo.",
 "O arquivo não é um JSON de Swagger/OpenAPI válido.": "El archivo no es un JSON de Swagger/OpenAPI válido.",
 "Escolha uma pasta.": "Elige una carpeta.",
 "Escolha o arquivo swagger.json.": "Elige el archivo swagger.json.",
 "Cole o link do Swagger.": "Pega el enlace de Swagger.",
 "Marque pelo menos um documento.": "Marca al menos un documento.",
 "procurando o Swagger…": "buscando el Swagger…",
 "baixando e analisando…": "descargando y analizando…",
 "baixando": "descargando",
 "analisando…": "analizando…",
 "Esta página tem": "Esta página tiene",
 "documentos. Marque quais abrir (cada um vira um projeto):": "documentos. Marca cuáles abrir (cada uno será un proyecto):",
 "O RouteDoc não respondeu. Confira se a janela dele continua aberta no terminal.": "RouteDoc no respondió. Revisa que su ventana siga abierta en la terminal.",
 "O RouteDoc não respondeu.": "RouteDoc no respondió.",
 "APIs grandes podem levar alguns segundos na primeira vez.": "Las API grandes pueden tardar unos segundos la primera vez.",
 "Analisando o projeto…": "Analizando el proyecto…",
 "Tentar de novo": "Intentar de nuevo",
 "Escolher outro projeto": "Elegir otro proyecto",
 "Sem leitura online: mostrando a cópia salva em": "Sin lectura en línea: mostrando la copia guardada el",
 "Lido online às": "Leído en línea a las",
 "↻ Atualizar agora": "↻ Actualizar ahora",
 "A API continua fora do ar": "La API sigue sin responder",
 "Nada mudou na documentação": "No cambió nada en la documentación",
 "Sem acesso ao código ou à rede? Envie o": "¿Sin acceso al código o a la red? Sube el",
 "Arquivos grandes também funcionam.": "Los archivos grandes también funcionan.",
 "ou cole o conteúdo do JSON": "o pega el contenido del JSON",
 "Cole o endereço que você abre no navegador para ver o Swagger, o link do JSON ou só a raiz da API. O RouteDoc acha o documento sozinho, em qualquer linguagem.": "Pega la dirección que abres en el navegador para ver el Swagger, el enlace del JSON o solo la raíz de la API. RouteDoc encuentra el documento solo, en cualquier lenguaje.",
 "Filtrar grupos…": "Filtrar grupos…",
 "Tipos compartilhados por pelo menos": "Tipos compartidos por al menos",
 "Automático": "Automático",
 "20 grupos": "20 grupos",
 "10 grupos": "10 grupos",
 "Grupos de rotas (círculos) ligados aos tipos que compartilham (triângulos). Tipos usados por poucos grupos ficam ocultos; ajuste abaixo.": "Grupos de rutas (círculos) conectados a los tipos que comparten (triángulos). Los tipos usados por pocos grupos quedan ocultos; ajusta abajo.",
 "Grupos, rotas e tipos, conforme os filtros abaixo.": "Grupos, rutas y tipos, según los filtros de abajo.",
 "itens mais conectados. Use": "elementos más conectados. Usa",
 "Mostrando os": "Mostrando los",
 "ou desmarque tipos para ver o resto.": "o desmarca tipos para ver el resto.",
 "Nada para mostrar com estes filtros.": "Nada para mostrar con estos filtros.",
 "rotas com descrição": "rutas con descripción",
 "rotas têm descrição no Swagger": "rutas tienen descripción en el Swagger",
 "Ainda não configurado: leva uns 2 minutos e é grátis.": "Aún sin configurar: lleva unos 2 minutos y es gratis.",
 "trocar": "cambiar",
 "Configurar a IA": "Configurar la IA",
 "Abrir configuração da IA": "Abrir configuración de IA",
 "Resumo por IA": "Resumen por IA",
 "Opcional. Explica cada rota em texto simples. Escolha onde a IA vai rodar:": "Opcional. Explica cada ruta en texto simple. Elige dónde se ejecutará la IA:",
 "No seu PC · grátis, sem conta. O código não sai da máquina.": "En tu PC · gratis, sin cuenta. El código no sale de la máquina.",
 "No seu PC · grátis, com janela para escolher modelos.": "En tu PC · gratis, con una ventana para elegir modelos.",
 "Na nuvem · plano grátis, muito rápido. O código é enviado para o provedor.": "En la nube · plan gratis, muy rápido. El código se envía al proveedor.",
 "Na nuvem · plano grátis com conta Google. O código é enviado para o provedor.": "En la nube · plan gratis con cuenta de Google. El código se envía al proveedor.",
 "Na nuvem · vários modelos grátis. O código é enviado para o provedor.": "En la nube · varios modelos gratis. El código se envía al proveedor.",
 "Baixe e instale em": "Descarga e instala desde",
 "No terminal, baixe um modelo (cerca de 5 GB):": "En la terminal, descarga un modelo (unos 5 GB):",
 "Clique em": "Haz clic en",
 "Testar conexão": "Probar conexión",
 ". Pede uns 8 GB de memória livre.": ". Necesita unos 8 GB de memoria libre.",
 "Baixe e carregue um modelo dentro do programa.": "Descarga y carga un modelo dentro del programa.",
 "Na aba Developer, ligue o servidor e clique em": "En la pestaña Developer, inicia el servidor y haz clic en",
 "Crie uma conta e gere a chave em": "Crea una cuenta y genera la clave en",
 "Entre com a conta Google e gere a chave em": "Entra con tu cuenta de Google y genera la clave en",
 "Copie a chave e cole no campo abaixo. Ela fica salva só neste computador, sem criptografia.": "Copia la clave y pégala en el campo de abajo. Queda guardada solo en esta computadora, sin cifrar.",
 "e escolha um modelo que termina em “:free”.": "y elige un modelo que termine en “:free”.",
 "chave salva (deixe em branco para manter)": "clave guardada (déjala en blanco para mantenerla)",
 "cole a chave aqui": "pega la clave aquí",
 "Avançado: endereço do provedor": "Avanzado: dirección del proveedor",
 "✓ Funcionando com a configuração atual.": "✓ Funcionando con la configuración actual.",
 "testando…": "probando…",
 "Modelos disponíveis": "Modelos disponibles",
 "✓ Funcionou! Clique em": "✓ ¡Funcionó! Haz clic en",
 "e abra a aba": "y abre la pestaña",
 "de uma rota.": "de una ruta.",
 "IA pronta para usar": "IA lista para usar",
 "Configuração salva, mas ainda não testada": "Configuración guardada, pero aún sin probar",
 "Ver um exemplo pronto": "Ver un ejemplo listo",
 "Abre uma API fictícia de loja para conhecer a ferramenta, sem configurar nada.": "Abre una API ficticia de una tienda para conocer la herramienta, sin configurar nada.",
 "Sem código e sem rede: rotas, tipos, mapa e cliente a partir do swagger.json.": "Sin código y sin red: rutas, tipos, mapa y cliente a partir del swagger.json.",
 "A chave foi recusada. Copie de novo no site do provedor e cole sem espaços.": "La clave fue rechazada. Cópiala de nuevo en el sitio del proveedor y pégala sin espacios.",
 "Falta a chave deste provedor. Siga o passo 1 para criar uma grátis.": "Falta la clave de este proveedor. Sigue el paso 1 para crear una gratis.",
 "O limite gratuito do provedor foi atingido. Espere um pouco ou troque de modelo.": "Se alcanzó el límite gratuito del proveedor. Espera un poco o cambia de modelo.",
 "Esta rota tem código demais para o modelo escolhido. Tente um modelo com contexto maior.": "Esta ruta tiene demasiado código para el modelo elegido. Prueba uno con un contexto mayor.",
 "O modelo demorou demais para responder. Tente um modelo menor.": "El modelo tardó demasiado en responder. Prueba uno más pequeño.",
 "O provedor demorou demais para responder.": "El proveedor tardó demasiado en responder.",
 "O provedor respondeu com erro": "El proveedor respondió con error",
 "Não consegui falar com o provedor:": "No pude comunicarme con el proveedor:",
 "O Ollama não está aberto em": "Ollama no está abierto en",
 "Instale em ollama.com, abra o programa e teste de novo.": "Instálalo desde ollama.com, ábrelo y prueba de nuevo.",
 "O LM Studio não respondeu em": "LM Studio no respondió en",
 "Abra o programa, carregue um modelo e ligue o servidor na aba Developer.": "Ábrelo, carga un modelo e inicia el servidor en la pestaña Developer.",
 "Conectado, mas sem nenhum modelo instalado. No terminal, rode:": "Conectado, pero sin ningún modelo instalado. En la terminal, ejecuta:",
 "Conectado, mas sem modelo carregado. Baixe e carregue um modelo no LM Studio.": "Conectado, pero sin un modelo cargado. Descarga y carga un modelo en LM Studio.",
 "Conectado, mas o modelo": "Conectado, pero el modelo",
 "Chave aceita, mas o modelo": "Clave aceptada, pero el modelo",
 "não está instalado. Escolha um da lista.": "no está instalado. Elige uno de la lista.",
 "não está instalado. No terminal, rode:": "no está instalado. En la terminal, ejecuta:",
 "não existe mais nesse provedor. Escolha um da lista.": "ya no existe en ese proveedor. Elige uno de la lista.",
 "não existe nesse provedor. Escolha outro da lista.": "no existe en ese proveedor. Elige otro de la lista.",
 "O modelo": "El modelo",
 "O documento está vazio.": "El documento está vacío.",
 "Isso é uma página HTML, não o JSON do Swagger.": "Esto es una página HTML, no el JSON de Swagger.",
 "O documento está em YAML. Exporte em JSON e tente de novo.": "El documento está en YAML. Expórtalo en JSON e inténtalo de nuevo.",
 "O JSON está incompleto ou inválido": "El JSON está incompleto o no es válido",
 "O JSON não parece um documento OpenAPI/Swagger (faltam \"openapi\"/\"swagger\" e \"paths\").": "El JSON no parece un documento OpenAPI/Swagger (faltan \"openapi\"/\"swagger\" y \"paths\").",
 "o Swagger exige login. Baixe o swagger.json pelo navegador e use a opção \"Arquivo Swagger\".": "el Swagger exige iniciar sesión. Descarga el swagger.json desde el navegador y usa la opción \"Archivo Swagger\".",
 "A API respondeu com erro": "La API respondió con error",
 "Tente de novo em instantes.": "Inténtalo de nuevo en un momento.",
 "A API respondeu": "La API respondió",
 "Endereço não encontrado (404). Confira se o Swagger está ativo nesse ambiente.": "Dirección no encontrada (404). Revisa si Swagger está activo en ese entorno.",
 "Não achei o servidor": "No encontré el servidor",
 "Confira o endereço, a internet ou a VPN.": "Revisa la dirección, internet o la VPN.",
 "recusou a conexão. A API está rodando?": "rechazó la conexión. ¿La API está en ejecución?",
 "demorou demais para responder.": "tardó demasiado en responder.",
 "O servidor": "El servidor",
 "Não consegui ler": "No pude leer",
 "O link precisa começar com http:// ou https://": "El enlace debe empezar con http:// o https://",
 "Abri o endereço, mas não achei o documento do Swagger nele. Cole o link direto do JSON (no Swagger UI, é o link pequeno abaixo do título da API).": "Abrí la dirección, pero no encontré el documento de Swagger. Pega el enlace directo del JSON (en Swagger UI, es el enlace pequeño debajo del título de la API)."
});

// frases inteiras: "#" é um número e "{0}" um trecho variável
Object.assign(EN, {
 "Mostrando a cópia salva em": "Showing the copy saved on",
 "conferindo online…": "checking online…",
 "Abrir no VS Code": "Open in VS Code",
 "ver no mapa": "view on map",
 "sem projeto": "no project",
 "✓ contém {0}": "✓ contains {0}",
 "Nenhum projeto de API identificado aqui. Entre na pasta da solução ou do projeto.": "No API project found here. Open the solution or project folder.",
 "Remover projeto da lista?": "Remove project from the list?",
 "“{0}” sai da lista do RouteDoc. Nenhum arquivo é apagado.": "“{0}” will leave the RouteDoc list. No files are deleted.",
 "baixando # de #…": "downloading # of #…",
 "Adicionar projeto (pasta, link ou arquivo Swagger)": "Add project (folder, link or Swagger file)",
 "Adicionar projeto (pasta ou link)": "Add project (folder or link)",
 "scan em #s": "scanned in #s",
 "versão #": "version #",
 "Documentação viva das suas rotas: lógica, fluxo, tabelas, problemas e um cliente para testar.": "Living documentation of your routes: logic, flow, tables, issues and a client to test them.",
 "Análise completa do C#/ASP.NET Core: fluxo, regras, tabelas e problemas.": "Full analysis of C#/ASP.NET Core: flow, rules, tables and issues.",
 "Qualquer linguagem via Swagger/OpenAPI: rotas, modelos e cliente HTTP.": "Any language through Swagger/OpenAPI: routes, models and HTTP client.",
 "Escolha a pasta da solução: o RouteDoc lista as APIs dentro dela.": "Choose the solution folder: RouteDoc lists the APIs inside it.",
 "Ele lê o código e monta rotas, fluxo, tabelas, tipos e problemas.": "It reads the code and builds routes, flow, tables, types and issues.",
 "Teste as rotas, exporte relatórios e confira dados no banco de teste.": "Test the routes, export reports and check data in the test database.",
 "Arraste para redimensionar": "Drag to resize",
 "Arquivo gerado: {0}": "File created: {0}",
 "Endereços HTTP que a API expõe. Grupo = controller (ou tag do Swagger).": "HTTP addresses the API exposes. Group = controller (or Swagger tag).",
 "Autenticadas exigem token/cabeçalho. Públicas têm [AllowAnonymous] ou não declaram segurança: revise se deveriam ser abertas.": "Authenticated routes require a token/header. Public ones have [AllowAnonymous] or declare no security: check whether they should be open.",
 "Classes/modelos que entram no corpo da requisição ou saem na resposta.": "Classes/models that go in the request body or come out in the response.",
 "Quantas rotas cada controller tem. Clique numa barra para filtrar a lista de rotas.": "How many routes each controller has. Click a bar to filter the route list.",
 "<b>#</b> de # rotas sem problemas de severidade alta ou média": "<b>#</b> of # routes without high or medium severity issues",
 "<b>#</b> de # rotas têm descrição no Swagger": "<b>#</b> of # routes have a description in the Swagger",
 "rotas que alteram dados": "routes that change data",
 "Rotas POST, PUT, PATCH e DELETE.": "POST, PUT, PATCH and DELETE routes.",
 "Rotas que inserem, alteram ou apagam algo no banco (direto ou via comando/handler).": "Routes that insert, change or delete something in the database (directly or through a command/handler).",
 "Tabelas do banco alcançadas por pelo menos uma rota, pelo mapeamento [Table] ou por SQL no código.": "Database tables reached by at least one route, through [Table] mapping or SQL in the code.",
 "rotas obsoletas": "deprecated routes",
 "Rotas marcadas como deprecated no Swagger: evite usar em código novo.": "Routes marked as deprecated in the Swagger: avoid them in new code.",
 "Achados da análise estática. Alta = pode causar erro ou falha de segurança; média = risco de desempenho/comportamento; baixa = boa prática.": "Static analysis findings. High = may cause an error or security flaw; medium = performance/behavior risk; low = good practice.",
 "Tipos mais usados": "Most used types",
 "Em quantas rotas cada modelo entra ou sai. Mudar um tipo muito usado afeta muita gente.": "How many routes each model goes in or out of. Changing a widely used type affects many people.",
 "Ocorrências de cada regra. Clique para ver os casos, o trecho de código e a correção sugerida.": "Occurrences of each rule. Click to see the cases, the code snippet and the suggested fix.",
 "Quantas rotas leem (azul) e gravam (laranja) cada tabela. Tabelas muito gravadas são pontos sensíveis a mudanças.": "How many routes read (blue) and write (orange) each table. Heavily written tables are sensitive to changes.",
 "Nenhum problema detectado.": "No issues detected.",
 "Sem dados de tabelas (projeto via link).": "No table data (project from a link).",
 "Pontuação = número de etapas do fluxo + número de condições (if/throw). Rotas complexas pedem mais testes.": "Score = number of flow steps + number of conditions (if/throw). Complex routes need more tests.",
 "Método": "Method",
 "Com alta": "With high",
 "Média ou +": "Medium or +",
 "Sem problemas": "No issues",
 "Versão": "Version",
 "versão": "version",
 "Todas": "All",
 "Pública": "Public",
 "Grava": "Saves",
 "grava": "writes",
 "Só lê": "Read-only",
 "Sem tabela": "No table",
 "Com corpo": "With body",
 "Sem corpo": "No body",
 "Tabela": "Table",
 "Tipo de problema": "Issue type",
 "Mais problemas": "Most issues",
 "Mais complexas": "Most complex",
 "Coleção Postman": "Postman collection",
 "importa no Postman com ambientes e corpos": "imports into Postman with environments and bodies",
 "Coleção Insomnia": "Insomnia collection",
 "Insomnia v# com variáveis": "Insomnia v# with variables",
 "Documentação Markdown": "Markdown documentation",
 "rotas, fluxo e exemplos": "routes, flow and examples",
 "inventário das rotas": "route inventory",
 "método": "method",
 "NOVA": "NEW",
 "# de # rotas": "# of # routes",
 "Nada com esses filtros": "Nothing with these filters",
 "lista de": "list of",
 "Descrição": "Description",
 "(de {0})": "(from {0})",
 "Lê": "Reads",
 "lê": "reads",
 "obrigatório": "required",
 "máx. # caracteres": "max. # characters",
 "mín. # caracteres": "min. # characters",
 "obrigatório, máx. # caracteres": "required, max. # characters",
 "obrigatório, mín. # caracteres": "required, min. # characters",
 "obrigatório, máx. # caracteres, mín. # caracteres": "required, max. # characters, min. # characters",
 "máx. # caracteres, mín. # caracteres": "max. # characters, min. # characters",
 "Cria ou processa": "Creates or processes",
 "Atualiza em parte": "Partially updates",
 "não precisa de token": "no token needed",
 "exige token e conexão": "requires token and connection",
 "no corpo": "in the body",
 "na URL": "in the URL",
 "na query": "in the query",
 "(obrigatórios:": "(required:",
 "nada além dos cabeçalhos": "nothing besides the headers",
 "em": "in",
 "em {0}": "in {0}",
 "de": "from",
 "de {0}": "from {0}",
 "em lista paginada": "in a paged list",
 "resultado padrão": "default result",
 "Selecione uma rota à esquerda.": "Select a route on the left.",
 "ver painel": "view dashboard",
 "abrir o mapa": "open the map",
 "Pontos de atenção": "Points of attention",
 "ver todos os #": "view all #",
 "Rotas interligadas": "Related routes",
 "usam as mesmas tabelas": "use the same tables",
 "Parâmetros de rota": "Route parameters",
 "Corpo da requisição": "Request body",
 "Corpo JSON": "JSON body",
 "(resultado genérico)": "(generic result)",
 "Operação": "Operation",
 "Modelo": "Model",
 "Ordem real de execução. Clique numa etapa para ver regras, problemas e código; o link abre o arquivo no VS Code na linha.": "Actual execution order. Click a step to see rules, issues and code; the link opens the file in VS Code at the line.",
 "código": "code",
 "Regras": "Rules",
 "Regras e validações": "Rules and validations",
 "Mensagens de erro": "Error messages",
 "Mensagens": "Messages",
 "Fluxo interno indisponível para projetos importados por link. Abra a pasta do código para ver a lógica.": "Internal flow is not available for projects imported by link. Open the code folder to see the logic.",
 "Gerar resumo com IA": "Generate AI summary",
 "do cache": "from cache",
 "Copiar caminho": "Copy path",
 "etapas no fluxo": "flow steps",
 "tabelas": "tables",
 "problemas alta·média·baixa": "high·medium·low issues",
 "regras / decisões": "rules / decisions",
 "Analisando o fluxo da rota… (modelos locais podem levar 1–2 min)": "Analyzing the route flow… (local models can take 1–2 min)",
 "Analisando o fluxo da rota… (modelos locais podem levar #–# min)": "Analyzing the route flow… (local models can take #–# min)",
 "saída": "output",
 "entrada": "input",
 "Passe o mouse para destacar conexões. Clique para ver detalhes. Duplo clique para focar.": "Hover to highlight connections. Click for details. Double-click to focus.",
 "com problema": "with issues",
 "Achar nó (classe, tabela, rota)…": "Find node (class, table, route)…",
 "# conexões": "# connections",
 "# rota(s) removida(s)": "# route(s) removed",
 "(# rota(s) removida(s))": "(# route(s) removed)",
 "# tabela(s) exclusiva(s)": "# exclusive table(s)",
 "usada por # grupos": "used by # groups",
 "problema alto": "high issue",
 "problema médio": "medium issue",
 "problema baixo": "low issue",
 "médio": "medium",
 "Nó não encontrado": "Node not found",
 "Grupos de rotas (círculos) ligados às tabelas que compartilham (quadrados). Tabelas usadas por um só grupo ficam ocultas; ajuste abaixo.": "Route groups (circles) linked to the tables they share (squares). Tables used by a single group are hidden; adjust below.",
 "Todas as classes e tabelas do fluxo, conforme os filtros abaixo.": "All classes and tables in the flow, according to the filters below.",
 "Vizinhança de": "Neighborhood of",
 "Tipo/DTO": "Type/DTO",
 "Rota": "Route",
 "Rota (#)": "Route (#)",
 "Repositório": "Repository",
 "# nós": "# nodes",
 "# ligações": "# links",
 "Clique em um nó para ver detalhes.": "Click a node to see details.",
 "abrir rota": "open route",
 "abrir tabela": "open table",
 "abrir tipo": "open type",
 "ver rotas": "view routes",
 "Filtrar por classe, arquivo…": "Filter by class, file…",
 "Relatório HTML / PDF": "HTML / PDF report",
 "pronto para enviar ou imprimir em PDF": "ready to send or print as PDF",
 "para PR, wiki, Jira, GitLab": "for PR, wiki, Jira, GitLab",
 "uma linha por ocorrência": "one line per occurrence",
 "para automação": "for automation",
 "Nada com esses filtros.": "Nothing with these filters.",
 "Mostrando # de #. Refine os filtros.": "Showing # of #. Refine the filters.",
 "Selecione uma tabela.": "Select a table.",
 "Este projeto não tem informação de tabelas (importado por link).": "This project has no table information (imported by link).",
 "sem modelo mapeado (só SQL)": "no mapped model (SQL only)",
 "⚠️ O fluxo é maior do que o mostrado: podem faltar etapas e tabelas.": "⚠️ The flow is longer than what is shown: steps and tables may be missing.",
 "Tipo BD": "DB type",
 "filtrar colunas…": "filter columns…",
 "Gravada por": "Written by",
 "Lida por": "Read by",
 "Tabelas usadas em conjunto": "Tables used together",
 "Mais usadas": "Most used",
 "Mais gravadas": "Most written",
 "só tabelas usadas por rotas": "only tables used by routes",
 "# tabelas": "# tables",
 "Tabela, coluna ou modelo…": "Table, column or model…",
 "Selecione um tipo.": "Select a type.",
 "Usado como entrada em": "Used as input in",
 "Usado como saída em": "Used as output in",
 "Usado como modelo em": "Used as model in",
 "Usado como {0} em": "Used as {0} in",
 "Referenciado por": "Referenced by",
 "Modelos (tabela)": "Models (table)",
 "Tipo ou propriedade…": "Type or property…",
 "Novo": "New",
 "(cópia)": "(copy)",
 "Precisa existir pelo menos um ambiente": "At least one environment is required",
 "Excluir ambiente?": "Delete environment?",
 "O ambiente “{0}” e suas variáveis serão apagados deste navegador.": "The environment “{0}” and its variables will be deleted from this browser.",
 "valor ou {{var}}": "value or {{var}}",
 "adicionar": "add",
 "Requisição": "Request",
 "Sem requisições ainda.": "No requests yet.",
 "Selecione uma rota para testar.": "Select a route to test.",
 "Envie a requisição para ver a resposta.": "Send the request to see the response.",
 "Copiar": "Copy",
 "copiar": "copy",
 "Encadear": "Chain",
 "capturar valor para variável": "capture value into a variable",
 "Cabeçalhos da resposta": "Response headers",
 "variável": "variable",
 "cabeçalho": "header",
 "Variáveis": "Variables",
 "Cabeçalhos globais": "Global headers",
 "Automático a cada envio": "Automatic on every send",
 "Caminho não encontrado": "Path not found",
 "globais do ambiente": "environment globals",
 "Cabeçalhos sem valor no ambiente “{0}”": "Headers without a value in environment “{0}”",
 "Correção sugerida": "Suggested fix",
 "Salvar em PDF / Imprimir": "Save as PDF / Print",
 "Salvar em PDF": "Save as PDF",
 "Ocorrências": "Occurrences",
 "análise estática, pode conter falsos positivos. Revise antes de alterar o código.": "static analysis, may contain false positives. Review before changing the code.",
 "Exportado do RouteDoc": "Exported from RouteDoc",
 "Problemas altos": "High issues",
 "Consulta sem colunas.": "Query without columns.",
 "verificando conexão…": "checking connection…",
 "O RouteDoc achou conexões nos arquivos de configuração do projeto:": "RouteDoc found connections in the project's configuration files:",
 "Nenhuma connection string encontrada na pasta do projeto. Informe uma conexão de homologação (MySQL, SQL Server, PostgreSQL, Firebird ou SQLite):": "No connection string found in the project folder. Enter a staging connection (MySQL, SQL Server, PostgreSQL, Firebird or SQLite):",
 "Driver de {0} não instalado. Rode no terminal e reinicie o RouteDoc:": "{0} driver not installed. Run this in the terminal and restart RouteDoc:",
 "carregando prévia…": "loading preview…",
 "Rode uma consulta primeiro": "Run a query first",
 "lendo colunas do banco…": "reading database columns…",
 "A tabela": "The table",
 "não foi encontrada neste banco.": "was not found in this database.",
 "Mapeada no código mas não existe no banco: erro em tempo de execução.": "Mapped in the code but missing from the database: runtime error.",
 "banco aceita NULL, mas o tipo C# não é anulável: pode quebrar a leitura": "the database allows NULL but the C# type is not nullable: reading may break",
 "tamanho no código (#) maior que no banco (#)": "size in the code (#) larger than in the database (#)",
 "Existe no banco e não está mapeada no código (normal se não for usada).": "Exists in the database and is not mapped in the code (normal if unused).",
 "Driver não instalado.": "Driver not installed.",
 "Conexão salva": "Connection saved",
 "✓ conectado em # ms": "✓ connected in # ms",
 "Conexão removida": "Connection removed",
 "Confira se é um banco de teste ou homologação. As consultas são só leitura, mas pesam no servidor.": "Make sure it is a test or staging database. Queries are read-only but do load the server.",
 "sem senha": "no password",
 "Procura um": "Looks for an",
 "cuja primeira instrução cria uma resposta de erro (": "whose first statement creates an error response (",
 ") sem": ") without",
 "Quase sempre é um bug real. Falso positivo só quando o objeto criado é usado depois de propósito.": "Almost always a real bug. False positive only when the created object is used later on purpose.",
 "sem nenhuma instrução dentro.": "with no statement inside.",
 "Detecção exata. Pode ser intencional (ex.: ignorar erro de log), mas mesmo assim merece um comentário ou log.": "Exact detection. It may be intentional (e.g. ignoring a logging error), but it still deserves a comment or a log.",
 "String com palavra SQL (SELECT, UPDATE, WHERE…) montada com": "String with an SQL keyword (SELECT, UPDATE, WHERE…) built with",
 "ou": "or",
 "(ou": "(or",
 "se": "if",
 "Falso positivo quando o valor interpolado é constante, enum ou número já validado. Confira se o valor vem do usuário.": "False positive when the interpolated value is a constant, enum or validated number. Check whether the value comes from the user.",
 "Ação POST/PUT/PATCH/DELETE com": "POST/PUT/PATCH/DELETE action with",
 "(ou atributo “Public”) cujo fluxo grava dados.": "(or a “Public” attribute) whose flow writes data.",
 "Pode ser proposital (cadastro, login, webhook). Confirme se há outra proteção (assinatura, chave, captcha).": "It may be intentional (sign-up, login, webhook). Check whether there is other protection (signature, key, captcha).",
 "Método declarado": "Method declared",
 "Só é aceitável em manipuladores de evento.": "Only acceptable in event handlers.",
 "Uso de": "Use of",
 "sobre chamadas assíncronas.": "on asynchronous calls.",
 "Falso positivo quando": "False positive when",
 "é uma propriedade comum (não de Task).": "is a regular property (not from Task).",
 "Chamada a um campo cujo tipo/nome contém “Repositor” dentro de": "Call to a field whose type/name contains “Repositor” inside",
 "Não sabe o tamanho da lista nem se há cache: em listas pequenas o impacto é baixo.": "It does not know the list size or whether there is a cache: with small lists the impact is low.",
 "em que": "where",
 "não é usado, registrado nem relançado.": "is not used, logged or rethrown.",
 "Falso positivo se o erro é tratado de outra forma (ex.: retorno padrão documentado).": "False positive if the error is handled another way (e.g. documented default return).",
 "Ação recebe corpo (": "Action receives a body (",
 ") e o método não menciona": ") and the method does not mention",
 "Com": "With",
 "a validação é automática: aí é falso positivo.": "validation is automatic: in that case it is a false positive.",
 "dentro do catch da própria exceção.": "inside the catch of the same exception.",
 "Detecção exata.": "Exact detection.",
 "Detecção exata; é questão de boa prática, não de erro.": "Exact detection; it is a matter of good practice, not an error.",
 "sem nenhum": "without any",
 "no corpo.": "in the body.",
 "Detecção exata (o compilador também avisa: CS1998).": "Exact detection (the compiler also warns: CS1998).",
 "Ação sem resumo (": "Action without a summary (",
 "ou similar).": "or similar).",
 "Só documentação.": "Documentation only.",
 "análise estática": "static analysis",
 "Confiabilidade alta": "High reliability",
 "Confiabilidade média": "Medium reliability",
 "Confiabilidade baixa": "Low reliability",
 "lê o código-fonte sem executá-lo e procura padrões conhecidos de erro em cada método que a rota alcança (controller → serviços → handlers → repositórios).": "reads the source code without running it and looks for known error patterns in every method the route reaches (controller → services → handlers → repositories).",
 ": lê o código-fonte sem executá-lo e procura padrões conhecidos de erro em cada método que a rota alcança (controller → serviços → handlers → repositórios).": ": reads the source code without running it and looks for known error patterns in every method the route reaches (controller → services → handlers → repositories).",
 "diz o tamanho do estrago se o problema for real:": "tells how much damage it does if the issue is real:",
 "pode gerar erro, dado errado ou falha de segurança;": "may cause an error, wrong data or a security flaw;",
 "afeta desempenho ou comportamento;": "affects performance or behavior;",
 "é boa prática.": "is good practice.",
 "diz a chance de ser um problema de verdade:": "tells how likely it is to be a real issue:",
 "alta": "high",
 "padrão exato;": "exact pattern;",
 "depende de contexto (confira);": "depends on context (check it);",
 "pode ser coberto por configuração global.": "may be covered by global configuration.",
 "Não #%. Ele não executa o código, então não vê injeção dinâmica, reflexão, configurações globais nem dados reais. Funciona bem em código C# que segue padrões comuns (controllers, DI, repositórios). Use como lista de revisão, não como veredito.": "Not #%. It does not run the code, so it cannot see dynamic injection, reflection, global settings or real data. It works well with C# code that follows common patterns (controllers, DI, repositories). Use it as a review checklist, not a verdict.",
 "Projetos abertos por Swagger não têm análise de código: mostram só rotas, tipos e o cliente.": "Projects opened from Swagger have no code analysis: they only show routes, types and the client.",
 "Clique para renomear": "Click to rename",
 "Analisar de novo": "Analyze again",
 "Remover da lista": "Remove from list",
 "Nenhum projeto ainda.": "No projects yet.",
 "Projeto renomeado": "Project renamed",
 "Nova análise agendada": "New analysis scheduled",
 "“{0}” sai da lista do RouteDoc. Nenhum arquivo é apagado e dá para adicionar de novo depois.": "“{0}” will leave the RouteDoc list. No files are deleted and you can add it again later.",
 "Um roteiro é uma sequência de chamadas reais contra a API do ambiente": "A script is a sequence of real calls against the API in the environment",
 ", com verificações em cada passo.": ", with checks at every step.",
 "Cria um roteiro com todos os GET que não pedem parâmetro: um jeito rápido de ver quais rotas estão quebradas.": "Creates a script with every GET that needs no parameter: a quick way to see which routes are broken.",
 "# passos": "# steps",
 "Nenhum roteiro. Crie um ou gere o de fumaça.": "No scripts. Create one or generate the smoke one.",
 "adicionar rota ao roteiro (digite método, caminho ou grupo)": "add route to the script (type a method, path or group)",
 "resultado da última execução": "result of the last run",
 "para pipelines de CI": "for CI pipelines",
 "uma linha por passo": "one line per step",
 "Remover passo": "Remove step",
 "rota não existe mais ({0})": "route no longer exists ({0})",
 "# campo": "# field",
 "Consulta": "Reads",
 "Remove": "Deletes",
 "A API não respondeu: não há nada rodando nesse endereço. Confira se ela está no ar e a URL em Ambientes.": "The API did not respond: nothing is running at this address. Check that it is up and the URL in Environments.",
 "A API demorou demais para responder.": "The API took too long to respond.",
 "Endereço não encontrado. Confira a URL em Ambientes.": "Address not found. Check the URL in Environments.",
 "Falha no certificado HTTPS da API.": "The API's HTTPS certificate failed.",
 "URL inválida. Confira a URL em Ambientes.": "Invalid URL. Check the URL in Environments.",
 "Não foi possível falar com a API.": "Couldn't reach the API.",
 "Responde à consulta": "Answers the query",
 "# campos": "# fields",
 "Adicione rotas acima. A ordem importa: um passo pode capturar um valor (ex.: token, id) para os próximos.": "Add routes above. Order matters: a step can capture a value (e.g. token, id) for the next ones.",
 "Monte roteiros com as rotas da API, rode tudo de uma vez e veja o que passou ou falhou.": "Build scripts with the API routes, run everything at once and see what passed or failed.",
 "Os exemplos de corpo, parâmetros e autenticação já vêm do código.": "Body, parameter and authentication examples already come from the code.",
 "Gerar roteiro de fumaça": "Generate smoke script",
 "Smoke: GET sem parâmetros": "Smoke: GET without parameters",
 "Roteiro com # rotas GET criado": "Script with # GET routes created",
 "Excluir roteiro?": "Delete script?",
 "O roteiro “{0}” e seus {1} passos serão apagados.": "The script “{0}” and its {1} steps will be deleted.",
 "Passo #": "Step #",
 "Passo": "Step",
 "Tempo máximo (ms)": "Maximum time (ms)",
 "Campos que precisam existir na resposta": "Fields that must exist in the response",
 "Capturar para variável": "Capture into a variable",
 "conferir se a resposta tem os campos do tipo declarado no código": "check that the response has the fields of the type declared in the code",
 "conferir se a resposta tem os campos do tipo declarado no código (": "check that the response has the fields of the type declared in the code (",
 "A requisição (corpo, parâmetros, cabeçalhos) é a mesma que você edita no cliente da rota:": "The request (body, parameters, headers) is the same one you edit in the route client:",
 "abrir no cliente": "open in the client",
 "para valores capturados em passos anteriores.": "for values captured in previous steps.",
 "data.id, items.0.nome": "data.id, items.0.name",
 "Requisição enviada": "Request sent",
 "Corpo da resposta": "Response body",
 "Este roteiro altera dados": "This script changes data",
 "# passo(s) usam": "# step(s) use",
 "e vão": "and will",
 "gravar ou apagar dados": "write or delete data",
 "Este ambiente não parece ser de teste (o nome e a URL não indicam dev, teste, homologação ou local).": "This environment does not look like a test one (the name and URL do not suggest dev, test, staging or local).",
 "Rota não existe mais no código.": "The route no longer exists in the code.",
 "Variáveis sem valor": "Variables without a value",
 "Falha de conexão": "Connection failure",
 "Tempo # ms (máximo # ms)": "Time # ms (maximum # ms)",
 "Campo “{0}” não existe": "Field “{0}” does not exist",
 "Campo “{0}” existe": "Field “{0}” exists",
 "Campo “{0}” {1}": "Field “{0}” {1}",
 "Resposta sem # campo(s) do tipo {0}": "Response missing # field(s) of type {0}",
 "Resposta sem {0} campo(s) do tipo {1}: {2}": "Response missing {0} field(s) of type {1}: {2}",
 "Resposta bate com o tipo {0}": "Response matches type {0}",
 "Não achei “{0}” para capturar {1}": "Could not find “{0}” to capture {1}",
 "# passo(s) falharam": "# step(s) failed",
 "Todos os passos passaram": "All steps passed",
 "O roteiro está vazio": "The script is empty",
 "Exportado. Valores secretos ficaram vazios ({0}): passe com --var ou RD_{1}": "Exported. Secret values were left empty ({0}): pass them with --var or RD_{1}",
 "Exportado. Rode com: python routedoc.py test {0}": "Exported. Run with: python routedoc.py test {0}",
 "Tempo (ms)": "Time (ms)",
 "Verificações": "Checks",
 "rota removida": "route removed",
 "Entrada: novo campo obrigatório {0}": "Input: new required field {0}",
 "novo campo": "new field",
 "campo": "field",
 "parâmetro": "parameter",
 "Parâmetro": "Parameter",
 "Novo parâmetro": "New parameter",
 "Tipo do corpo": "Body type",
 "Tipo da resposta": "Response type",
 "(sem autenticação)": "(no authentication)",
 "Passou a exigir autenticação": "Now requires authentication",
 "Não usa mais": "No longer uses",
 "O RouteDoc guarda uma": "RouteDoc saves a",
 "a cada análise que muda algo. Compare duas fotos, ou dois projetos (ex.: a pasta de outra branch adicionada como projeto).": "whenever an analysis changes something. Compare two snapshots, or two projects (e.g. the folder of another branch added as a project).",
 "Fotos com nome nunca são apagadas; as demais guardam as # mais recentes.": "Named snapshots are never deleted; of the others, the # most recent are kept.",
 "nome para a foto “depois” (ex.: v#)": "name for the “after” snapshot (e.g. v#)",
 "sem fotos": "no snapshots",
 "Ainda há só uma foto deste projeto. Ela é criada a cada análise que muda algo: altere o código (o RouteDoc percebe sozinho) ou adicione a pasta de outra branch como projeto e compare os dois.": "There is only one snapshot of this project so far. One is created whenever an analysis changes something: change the code (RouteDoc notices on its own) or add the folder of another branch as a project and compare the two.",
 "problemas novos / resolvidos (# altos novos)": "new / resolved issues (# new high)",
 "Mudanças que podem quebrar quem chama a API: rota removida, campo da resposta removido ou com tipo trocado, novo campo ou parâmetro obrigatório na entrada, rota que passou a exigir autenticação.": "Changes that can break API consumers: removed route, response field removed or with a different type, new required input field or parameter, route that now requires authentication.",
 "para PR ou notas de versão": "for PRs or release notes",
 "Nenhuma diferença entre as duas fotos.": "No differences between the two snapshots.",
 "# mudança(s)": "# change(s)",
 "só há uma foto": "only one snapshot",
 "Ainda não há uma versão anterior para comparar. Uma foto é criada a cada análise que muda algo.": "There is no previous version to compare yet. A snapshot is created whenever an analysis changes something.",
 "Fechar (Esc)": "Close (Esc)",
 "Escolha a pasta do projeto. C#/ASP.NET Core é analisado a fundo (fluxo, tabelas, problemas); uma pasta com": "Choose the project folder. C#/ASP.NET Core gets a deep analysis (flow, tables, issues); a folder with",
 "também serve.": "also works.",
 "Projetos que o RouteDoc acompanha. Remover só tira da lista: nenhum arquivo é apagado.": "Projects RouteDoc keeps track of. Removing only takes it off the list: no files are deleted.",
 "na URL, nos cabeçalhos e no corpo. Os cabeçalhos globais vão em toda requisição.": "in the URL, headers and body. Global headers go in every request.",
 "Como usar o RouteDoc": "How to use RouteDoc",
 "mostrar ao abrir": "show on startup",
 "Conecte um banco de": "Connect a",
 "teste/homologação": "test/staging database",
 "para conferir dados e colunas. Só consultas de leitura são permitidas e tudo é desfeito no fim (rollback). Prefira um usuário só-leitura.": "to check data and columns. Only read queries are allowed and everything is undone at the end (rollback). Prefer a read-only user.",
 "Banco / arquivo": "Database / file",
 "Usuário": "User",
 "Máx. linhas": "Max. rows",
 "Projeto": "Project",
 "Mais opções": "More options",
 "Buscar tudo… ( / )": "Search everything… ( / )",
 "Conexão com banco de teste": "Test database connection",
 "C:\\caminho\\do\\projeto": "C:\\path\\to\\project",
 "Pasta acima": "Parent folder",
 "(automático)": "(automatic)",
 "(mantida se vazio)": "(kept if blank)",
 "Rotas ({0})": "Routes ({0})",
 "Problemas ({0})": "Issues ({0})",
 "Tabelas ({0})": "Tables ({0})",
 "Testes ({0})": "Tests ({0})",
 "Versões ({0})": "Versions ({0})",
 "Busca": "Fetches",
 "Altera": "Updates",
 "Atualiza": "Updates",
 "Exclui/cancela": "Deletes/cancels",
 "Converte": "Converts",
 "Valida": "Validates",
 "Processa o comando": "Processes the command",
 "Calcula": "Calculates",
 "Envia": "Sends",
 "Executa": "Runs",
 "# regra(s)": "# rule(s)",
 "✦ IA": "✦ AI",
 "Arquivo gerado": "File created",
 "passo(s) usam": "step(s) use",
 "APIs encontradas nesta pasta. Escolha qual documentar (a análise usa a pasta inteira para seguir o fluxo):": "APIs found in this folder. Choose which one to document (the analysis uses the whole folder to follow the flow):",
 "# grupo (todas)": "# group (all)",
 "conexão": "connection",
 "Código (C#)": "Code (C#)",
 "Encontradas na pasta do projeto (clique para usar):": "Found in the project folder (click to use):",
 "de # rotas sem problemas de severidade alta ou média": "of # routes without high or medium severity issues",
 "de # rotas têm descrição no Swagger": "of # routes have a description in the Swagger",
 "GET sem parâmetros": "GET without parameters",
 "Exceção genérica": "Generic exception"
});
Object.assign(ES, {
 "Mostrando a cópia salva em": "Mostrando la copia guardada el",
 "conferindo online…": "verificando en línea…",
 "Abrir no VS Code": "Abrir en VS Code",
 "ver no mapa": "ver en el mapa",
 "sem projeto": "sin proyecto",
 "✓ contém {0}": "✓ contiene {0}",
 "Nenhum projeto de API identificado aqui. Entre na pasta da solução ou do projeto.": "No se encontró ningún proyecto de API aquí. Entra en la carpeta de la solución o del proyecto.",
 "Remover projeto da lista?": "¿Quitar el proyecto de la lista?",
 "“{0}” sai da lista do RouteDoc. Nenhum arquivo é apagado.": "“{0}” sale de la lista de RouteDoc. No se borra ningún archivo.",
 "baixando # de #…": "descargando # de #…",
 "Adicionar projeto (pasta, link ou arquivo Swagger)": "Agregar proyecto (carpeta, enlace o archivo Swagger)",
 "Adicionar projeto (pasta ou link)": "Agregar proyecto (carpeta o enlace)",
 "scan em #s": "análisis en #s",
 "versão #": "versión #",
 "Documentação viva das suas rotas: lógica, fluxo, tabelas, problemas e um cliente para testar.": "Documentación viva de tus rutas: lógica, flujo, tablas, problemas y un cliente para probarlas.",
 "Análise completa do C#/ASP.NET Core: fluxo, regras, tabelas e problemas.": "Análisis completo de C#/ASP.NET Core: flujo, reglas, tablas y problemas.",
 "Qualquer linguagem via Swagger/OpenAPI: rotas, modelos e cliente HTTP.": "Cualquier lenguaje con Swagger/OpenAPI: rutas, modelos y cliente HTTP.",
 "Escolha a pasta da solução: o RouteDoc lista as APIs dentro dela.": "Elige la carpeta de la solución: RouteDoc lista las API que contiene.",
 "Ele lê o código e monta rotas, fluxo, tabelas, tipos e problemas.": "Lee el código y arma rutas, flujo, tablas, tipos y problemas.",
 "Teste as rotas, exporte relatórios e confira dados no banco de teste.": "Prueba las rutas, exporta informes y revisa datos en la base de prueba.",
 "Arraste para redimensionar": "Arrastra para cambiar el tamaño",
 "Arquivo gerado: {0}": "Archivo generado: {0}",
 "Endereços HTTP que a API expõe. Grupo = controller (ou tag do Swagger).": "Direcciones HTTP que expone la API. Grupo = controller (o tag de Swagger).",
 "Autenticadas exigem token/cabeçalho. Públicas têm [AllowAnonymous] ou não declaram segurança: revise se deveriam ser abertas.": "Las autenticadas exigen token/encabezado. Las públicas tienen [AllowAnonymous] o no declaran seguridad: revisa si deberían estar abiertas.",
 "Classes/modelos que entram no corpo da requisição ou saem na resposta.": "Clases/modelos que entran en el cuerpo de la solicitud o salen en la respuesta.",
 "Quantas rotas cada controller tem. Clique numa barra para filtrar a lista de rotas.": "Cuántas rutas tiene cada controller. Haz clic en una barra para filtrar la lista de rutas.",
 "<b>#</b> de # rotas sem problemas de severidade alta ou média": "<b>#</b> de # rutas sin problemas de severidad alta o media",
 "<b>#</b> de # rotas têm descrição no Swagger": "<b>#</b> de # rutas tienen descripción en el Swagger",
 "rotas que alteram dados": "rutas que modifican datos",
 "Rotas POST, PUT, PATCH e DELETE.": "Rutas POST, PUT, PATCH y DELETE.",
 "Rotas que inserem, alteram ou apagam algo no banco (direto ou via comando/handler).": "Rutas que insertan, modifican o borran algo en la base (directo o por comando/handler).",
 "Tabelas do banco alcançadas por pelo menos uma rota, pelo mapeamento [Table] ou por SQL no código.": "Tablas de la base alcanzadas por al menos una ruta, por el mapeo [Table] o por SQL en el código.",
 "rotas obsoletas": "rutas obsoletas",
 "Rotas marcadas como deprecated no Swagger: evite usar em código novo.": "Rutas marcadas como deprecated en el Swagger: evita usarlas en código nuevo.",
 "Achados da análise estática. Alta = pode causar erro ou falha de segurança; média = risco de desempenho/comportamento; baixa = boa prática.": "Hallazgos del análisis estático. Alta = puede causar un error o fallo de seguridad; media = riesgo de rendimiento/comportamiento; baja = buena práctica.",
 "Tipos mais usados": "Tipos más usados",
 "Em quantas rotas cada modelo entra ou sai. Mudar um tipo muito usado afeta muita gente.": "En cuántas rutas entra o sale cada modelo. Cambiar un tipo muy usado afecta a mucha gente.",
 "Ocorrências de cada regra. Clique para ver os casos, o trecho de código e a correção sugerida.": "Casos de cada regla. Haz clic para ver los casos, el fragmento de código y la corrección sugerida.",
 "Quantas rotas leem (azul) e gravam (laranja) cada tabela. Tabelas muito gravadas são pontos sensíveis a mudanças.": "Cuántas rutas leen (azul) y graban (naranja) cada tabla. Las tablas muy grabadas son sensibles a los cambios.",
 "Nenhum problema detectado.": "Ningún problema detectado.",
 "Sem dados de tabelas (projeto via link).": "Sin datos de tablas (proyecto por enlace).",
 "Pontuação = número de etapas do fluxo + número de condições (if/throw). Rotas complexas pedem mais testes.": "Puntuación = número de pasos del flujo + número de condiciones (if/throw). Las rutas complejas piden más pruebas.",
 "Método": "Método",
 "Com alta": "Con alta",
 "Média ou +": "Media o +",
 "Sem problemas": "Sin problemas",
 "Versão": "Versión",
 "versão": "versión",
 "Todas": "Todas",
 "Pública": "Pública",
 "Grava": "Graba",
 "grava": "graba",
 "Só lê": "Solo lee",
 "Sem tabela": "Sin tabla",
 "Com corpo": "Con cuerpo",
 "Sem corpo": "Sin cuerpo",
 "Tabela": "Tabla",
 "Tipo de problema": "Tipo de problema",
 "Mais problemas": "Más problemas",
 "Mais complexas": "Más complejas",
 "Coleção Postman": "Colección Postman",
 "importa no Postman com ambientes e corpos": "se importa en Postman con entornos y cuerpos",
 "Coleção Insomnia": "Colección Insomnia",
 "Insomnia v# com variáveis": "Insomnia v# con variables",
 "Documentação Markdown": "Documentación Markdown",
 "rotas, fluxo e exemplos": "rutas, flujo y ejemplos",
 "inventário das rotas": "inventario de rutas",
 "método": "método",
 "NOVA": "NUEVA",
 "# de # rotas": "# de # rutas",
 "Nada com esses filtros": "Nada con estos filtros",
 "lista de": "lista de",
 "Descrição": "Descripción",
 "(de {0})": "(de {0})",
 "Lê": "Lee",
 "lê": "lee",
 "obrigatório": "obligatorio",
 "máx. # caracteres": "máx. # caracteres",
 "mín. # caracteres": "mín. # caracteres",
 "obrigatório, máx. # caracteres": "obligatorio, máx. # caracteres",
 "obrigatório, mín. # caracteres": "obligatorio, mín. # caracteres",
 "obrigatório, máx. # caracteres, mín. # caracteres": "obligatorio, máx. # caracteres, mín. # caracteres",
 "máx. # caracteres, mín. # caracteres": "máx. # caracteres, mín. # caracteres",
 "Cria ou processa": "Crea o procesa",
 "Atualiza em parte": "Actualiza en parte",
 "não precisa de token": "no necesita token",
 "exige token e conexão": "exige token y conexión",
 "no corpo": "en el cuerpo",
 "na URL": "en la URL",
 "na query": "en la query",
 "(obrigatórios:": "(obligatorios:",
 "nada além dos cabeçalhos": "nada además de los encabezados",
 "em": "en",
 "em {0}": "en {0}",
 "de": "de",
 "de {0}": "de {0}",
 "em lista paginada": "en una lista paginada",
 "resultado padrão": "resultado estándar",
 "Selecione uma rota à esquerda.": "Selecciona una ruta a la izquierda.",
 "ver painel": "ver panel",
 "abrir o mapa": "abrir el mapa",
 "Pontos de atenção": "Puntos de atención",
 "ver todos os #": "ver los #",
 "Rotas interligadas": "Rutas relacionadas",
 "usam as mesmas tabelas": "usan las mismas tablas",
 "Parâmetros de rota": "Parámetros de ruta",
 "Corpo da requisição": "Cuerpo de la solicitud",
 "Corpo JSON": "Cuerpo JSON",
 "(resultado genérico)": "(resultado genérico)",
 "Operação": "Operación",
 "Modelo": "Modelo",
 "Ordem real de execução. Clique numa etapa para ver regras, problemas e código; o link abre o arquivo no VS Code na linha.": "Orden real de ejecución. Haz clic en un paso para ver reglas, problemas y código; el enlace abre el archivo en VS Code en la línea.",
 "código": "código",
 "Regras": "Reglas",
 "Regras e validações": "Reglas y validaciones",
 "Mensagens de erro": "Mensajes de error",
 "Mensagens": "Mensajes",
 "Fluxo interno indisponível para projetos importados por link. Abra a pasta do código para ver a lógica.": "El flujo interno no está disponible para proyectos importados por enlace. Abre la carpeta del código para ver la lógica.",
 "Gerar resumo com IA": "Generar resumen con IA",
 "do cache": "de la caché",
 "Copiar caminho": "Copiar ruta",
 "etapas no fluxo": "pasos del flujo",
 "tabelas": "tablas",
 "problemas alta·média·baixa": "problemas alta·media·baja",
 "regras / decisões": "reglas / decisiones",
 "Analisando o fluxo da rota… (modelos locais podem levar 1–2 min)": "Analizando el flujo de la ruta… (los modelos locales pueden tardar 1–2 min)",
 "Analisando o fluxo da rota… (modelos locais podem levar #–# min)": "Analizando el flujo de la ruta… (los modelos locales pueden tardar #–# min)",
 "saída": "salida",
 "entrada": "entrada",
 "Passe o mouse para destacar conexões. Clique para ver detalhes. Duplo clique para focar.": "Pasa el mouse para resaltar conexiones. Haz clic para ver detalles. Doble clic para enfocar.",
 "com problema": "con problemas",
 "Achar nó (classe, tabela, rota)…": "Buscar nodo (clase, tabla, ruta)…",
 "# conexões": "# conexiones",
 "# rota(s) removida(s)": "# ruta(s) eliminada(s)",
 "(# rota(s) removida(s))": "(# ruta(s) eliminada(s))",
 "# tabela(s) exclusiva(s)": "# tabla(s) exclusiva(s)",
 "usada por # grupos": "usada por # grupos",
 "problema alto": "problema alto",
 "problema médio": "problema medio",
 "problema baixo": "problema bajo",
 "médio": "medio",
 "Nó não encontrado": "Nodo no encontrado",
 "Grupos de rotas (círculos) ligados às tabelas que compartilham (quadrados). Tabelas usadas por um só grupo ficam ocultas; ajuste abaixo.": "Grupos de rutas (círculos) conectados a las tablas que comparten (cuadrados). Las tablas usadas por un solo grupo quedan ocultas; ajusta abajo.",
 "Todas as classes e tabelas do fluxo, conforme os filtros abaixo.": "Todas las clases y tablas del flujo, según los filtros de abajo.",
 "Vizinhança de": "Vecindad de",
 "Tipo/DTO": "Tipo/DTO",
 "Rota": "Ruta",
 "Rota (#)": "Ruta (#)",
 "Repositório": "Repositorio",
 "# nós": "# nodos",
 "# ligações": "# conexiones",
 "Clique em um nó para ver detalhes.": "Haz clic en un nodo para ver detalles.",
 "abrir rota": "abrir ruta",
 "abrir tabela": "abrir tabla",
 "abrir tipo": "abrir tipo",
 "ver rotas": "ver rutas",
 "Filtrar por classe, arquivo…": "Filtrar por clase, archivo…",
 "Relatório HTML / PDF": "Informe HTML / PDF",
 "pronto para enviar ou imprimir em PDF": "listo para enviar o imprimir en PDF",
 "para PR, wiki, Jira, GitLab": "para PR, wiki, Jira, GitLab",
 "uma linha por ocorrência": "una línea por caso",
 "para automação": "para automatización",
 "Nada com esses filtros.": "Nada con estos filtros.",
 "Mostrando # de #. Refine os filtros.": "Mostrando # de #. Ajusta los filtros.",
 "Selecione uma tabela.": "Selecciona una tabla.",
 "Este projeto não tem informação de tabelas (importado por link).": "Este proyecto no tiene información de tablas (importado por enlace).",
 "sem modelo mapeado (só SQL)": "sin modelo mapeado (solo SQL)",
 "⚠️ O fluxo é maior do que o mostrado: podem faltar etapas e tabelas.": "⚠️ El flujo es más largo de lo que se muestra: pueden faltar pasos y tablas.",
 "Tipo BD": "Tipo BD",
 "filtrar colunas…": "filtrar columnas…",
 "Gravada por": "Grabada por",
 "Lida por": "Leída por",
 "Tabelas usadas em conjunto": "Tablas usadas en conjunto",
 "Mais usadas": "Más usadas",
 "Mais gravadas": "Más grabadas",
 "só tabelas usadas por rotas": "solo tablas usadas por rutas",
 "# tabelas": "# tablas",
 "Tabela, coluna ou modelo…": "Tabla, columna o modelo…",
 "Selecione um tipo.": "Selecciona un tipo.",
 "Usado como entrada em": "Usado como entrada en",
 "Usado como saída em": "Usado como salida en",
 "Usado como modelo em": "Usado como modelo en",
 "Usado como {0} em": "Usado como {0} en",
 "Referenciado por": "Referenciado por",
 "Modelos (tabela)": "Modelos (tabla)",
 "Tipo ou propriedade…": "Tipo o propiedad…",
 "Novo": "Nuevo",
 "(cópia)": "(copia)",
 "Precisa existir pelo menos um ambiente": "Debe existir al menos un entorno",
 "Excluir ambiente?": "¿Eliminar el entorno?",
 "O ambiente “{0}” e suas variáveis serão apagados deste navegador.": "El entorno “{0}” y sus variables se borrarán de este navegador.",
 "valor ou {{var}}": "valor o {{var}}",
 "adicionar": "agregar",
 "Requisição": "Solicitud",
 "Sem requisições ainda.": "Aún no hay solicitudes.",
 "Selecione uma rota para testar.": "Selecciona una ruta para probar.",
 "Envie a requisição para ver a resposta.": "Envía la solicitud para ver la respuesta.",
 "Copiar": "Copiar",
 "copiar": "copiar",
 "Encadear": "Encadenar",
 "capturar valor para variável": "capturar valor en una variable",
 "Cabeçalhos da resposta": "Encabezados de la respuesta",
 "variável": "variable",
 "cabeçalho": "encabezado",
 "Variáveis": "Variables",
 "Cabeçalhos globais": "Encabezados globales",
 "Automático a cada envio": "Automático en cada envío",
 "Caminho não encontrado": "Ruta no encontrada",
 "globais do ambiente": "globales del entorno",
 "Cabeçalhos sem valor no ambiente “{0}”": "Encabezados sin valor en el entorno “{0}”",
 "Correção sugerida": "Corrección sugerida",
 "Salvar em PDF / Imprimir": "Guardar en PDF / Imprimir",
 "Salvar em PDF": "Guardar en PDF",
 "Ocorrências": "Casos",
 "análise estática, pode conter falsos positivos. Revise antes de alterar o código.": "análisis estático, puede contener falsos positivos. Revisa antes de cambiar el código.",
 "Exportado do RouteDoc": "Exportado de RouteDoc",
 "Problemas altos": "Problemas altos",
 "Consulta sem colunas.": "Consulta sin columnas.",
 "verificando conexão…": "verificando conexión…",
 "O RouteDoc achou conexões nos arquivos de configuração do projeto:": "RouteDoc encontró conexiones en los archivos de configuración del proyecto:",
 "Nenhuma connection string encontrada na pasta do projeto. Informe uma conexão de homologação (MySQL, SQL Server, PostgreSQL, Firebird ou SQLite):": "No se encontró ninguna connection string en la carpeta del proyecto. Indica una conexión de prueba (MySQL, SQL Server, PostgreSQL, Firebird o SQLite):",
 "Driver de {0} não instalado. Rode no terminal e reinicie o RouteDoc:": "Driver de {0} no instalado. Ejecuta esto en la terminal y reinicia RouteDoc:",
 "carregando prévia…": "cargando vista previa…",
 "Rode uma consulta primeiro": "Ejecuta una consulta primero",
 "lendo colunas do banco…": "leyendo columnas de la base…",
 "A tabela": "La tabla",
 "não foi encontrada neste banco.": "no se encontró en esta base.",
 "Mapeada no código mas não existe no banco: erro em tempo de execução.": "Mapeada en el código pero no existe en la base: error en tiempo de ejecución.",
 "banco aceita NULL, mas o tipo C# não é anulável: pode quebrar a leitura": "la base acepta NULL, pero el tipo C# no es anulable: puede romper la lectura",
 "tamanho no código (#) maior que no banco (#)": "tamaño en el código (#) mayor que en la base (#)",
 "Existe no banco e não está mapeada no código (normal se não for usada).": "Existe en la base y no está mapeada en el código (normal si no se usa).",
 "Driver não instalado.": "Driver no instalado.",
 "Conexão salva": "Conexión guardada",
 "✓ conectado em # ms": "✓ conectado en # ms",
 "Conexão removida": "Conexión eliminada",
 "Confira se é um banco de teste ou homologação. As consultas são só leitura, mas pesam no servidor.": "Verifica que sea una base de prueba. Las consultas son solo de lectura, pero cargan el servidor.",
 "sem senha": "sin contraseña",
 "Procura um": "Busca un",
 "cuja primeira instrução cria uma resposta de erro (": "cuya primera instrucción crea una respuesta de error (",
 ") sem": ") sin",
 "Quase sempre é um bug real. Falso positivo só quando o objeto criado é usado depois de propósito.": "Casi siempre es un bug real. Falso positivo solo cuando el objeto creado se usa después a propósito.",
 "sem nenhuma instrução dentro.": "sin ninguna instrucción dentro.",
 "Detecção exata. Pode ser intencional (ex.: ignorar erro de log), mas mesmo assim merece um comentário ou log.": "Detección exacta. Puede ser intencional (ej.: ignorar un error de log), pero aun así merece un comentario o un log.",
 "String com palavra SQL (SELECT, UPDATE, WHERE…) montada com": "String con una palabra SQL (SELECT, UPDATE, WHERE…) armado con",
 "ou": "o",
 "(ou": "(o",
 "se": "si",
 "Falso positivo quando o valor interpolado é constante, enum ou número já validado. Confira se o valor vem do usuário.": "Falso positivo cuando el valor interpolado es constante, enum o número ya validado. Revisa si el valor viene del usuario.",
 "Ação POST/PUT/PATCH/DELETE com": "Acción POST/PUT/PATCH/DELETE con",
 "(ou atributo “Public”) cujo fluxo grava dados.": "(o atributo “Public”) cuyo flujo graba datos.",
 "Pode ser proposital (cadastro, login, webhook). Confirme se há outra proteção (assinatura, chave, captcha).": "Puede ser intencional (registro, login, webhook). Confirma si hay otra protección (firma, clave, captcha).",
 "Método declarado": "Método declarado",
 "Só é aceitável em manipuladores de evento.": "Solo es aceptable en manejadores de eventos.",
 "Uso de": "Uso de",
 "sobre chamadas assíncronas.": "sobre llamadas asíncronas.",
 "Falso positivo quando": "Falso positivo cuando",
 "é uma propriedade comum (não de Task).": "es una propiedad común (no de Task).",
 "Chamada a um campo cujo tipo/nome contém “Repositor” dentro de": "Llamada a un campo cuyo tipo/nombre contiene “Repositor” dentro de",
 "Não sabe o tamanho da lista nem se há cache: em listas pequenas o impacto é baixo.": "No conoce el tamaño de la lista ni si hay caché: en listas pequeñas el impacto es bajo.",
 "em que": "en que",
 "não é usado, registrado nem relançado.": "no se usa, registra ni relanza.",
 "Falso positivo se o erro é tratado de outra forma (ex.: retorno padrão documentado).": "Falso positivo si el error se trata de otra forma (ej.: retorno estándar documentado).",
 "Ação recebe corpo (": "La acción recibe un cuerpo (",
 ") e o método não menciona": ") y el método no menciona",
 "Com": "Con",
 "a validação é automática: aí é falso positivo.": "la validación es automática: en ese caso es un falso positivo.",
 "dentro do catch da própria exceção.": "dentro del catch de la propia excepción.",
 "Detecção exata.": "Detección exacta.",
 "Detecção exata; é questão de boa prática, não de erro.": "Detección exacta; es una cuestión de buena práctica, no de error.",
 "sem nenhum": "sin ningún",
 "no corpo.": "en el cuerpo.",
 "Detecção exata (o compilador também avisa: CS1998).": "Detección exacta (el compilador también avisa: CS1998).",
 "Ação sem resumo (": "Acción sin resumen (",
 "ou similar).": "o similar).",
 "Só documentação.": "Solo documentación.",
 "análise estática": "análisis estático",
 "Confiabilidade alta": "Confiabilidad alta",
 "Confiabilidade média": "Confiabilidad media",
 "Confiabilidade baixa": "Confiabilidad baja",
 "lê o código-fonte sem executá-lo e procura padrões conhecidos de erro em cada método que a rota alcança (controller → serviços → handlers → repositórios).": "lee el código fuente sin ejecutarlo y busca patrones conocidos de error en cada método que alcanza la ruta (controller → servicios → handlers → repositorios).",
 ": lê o código-fonte sem executá-lo e procura padrões conhecidos de erro em cada método que a rota alcança (controller → serviços → handlers → repositórios).": ": lee el código fuente sin ejecutarlo y busca patrones conocidos de error en cada método que alcanza la ruta (controller → servicios → handlers → repositorios).",
 "diz o tamanho do estrago se o problema for real:": "indica el tamaño del daño si el problema es real:",
 "pode gerar erro, dado errado ou falha de segurança;": "puede generar un error, datos incorrectos o un fallo de seguridad;",
 "afeta desempenho ou comportamento;": "afecta el rendimiento o el comportamiento;",
 "é boa prática.": "es buena práctica.",
 "diz a chance de ser um problema de verdade:": "indica la probabilidad de que sea un problema real:",
 "alta": "alta",
 "padrão exato;": "patrón exacto;",
 "depende de contexto (confira);": "depende del contexto (revísalo);",
 "pode ser coberto por configuração global.": "puede estar cubierto por configuración global.",
 "Não #%. Ele não executa o código, então não vê injeção dinâmica, reflexão, configurações globais nem dados reais. Funciona bem em código C# que segue padrões comuns (controllers, DI, repositórios). Use como lista de revisão, não como veredito.": "No al #%. No ejecuta el código, así que no ve inyección dinámica, reflexión, configuraciones globales ni datos reales. Funciona bien con código C# que sigue patrones comunes (controllers, DI, repositorios). Úsalo como lista de revisión, no como veredicto.",
 "Projetos abertos por Swagger não têm análise de código: mostram só rotas, tipos e o cliente.": "Los proyectos abiertos por Swagger no tienen análisis de código: muestran solo rutas, tipos y el cliente.",
 "Clique para renomear": "Haz clic para renombrar",
 "Analisar de novo": "Analizar de nuevo",
 "Remover da lista": "Quitar de la lista",
 "Nenhum projeto ainda.": "Aún no hay proyectos.",
 "Projeto renomeado": "Proyecto renombrado",
 "Nova análise agendada": "Nuevo análisis programado",
 "“{0}” sai da lista do RouteDoc. Nenhum arquivo é apagado e dá para adicionar de novo depois.": "“{0}” sale de la lista de RouteDoc. No se borra ningún archivo y puedes agregarlo de nuevo después.",
 "Um roteiro é uma sequência de chamadas reais contra a API do ambiente": "Un guion es una secuencia de llamadas reales contra la API del entorno",
 ", com verificações em cada passo.": ", con verificaciones en cada paso.",
 "Cria um roteiro com todos os GET que não pedem parâmetro: um jeito rápido de ver quais rotas estão quebradas.": "Crea un guion con todos los GET que no piden parámetros: una forma rápida de ver qué rutas están rotas.",
 "# passos": "# pasos",
 "Nenhum roteiro. Crie um ou gere o de fumaça.": "Ningún guion. Crea uno o genera el de humo.",
 "adicionar rota ao roteiro (digite método, caminho ou grupo)": "agregar ruta al guion (escribe método, ruta o grupo)",
 "resultado da última execução": "resultado de la última ejecución",
 "para pipelines de CI": "para pipelines de CI",
 "uma linha por passo": "una línea por paso",
 "Remover passo": "Quitar paso",
 "rota não existe mais ({0})": "la ruta ya no existe ({0})",
 "# campo": "# campo",
 "Consulta": "Consulta",
 "Remove": "Elimina",
 "A API não respondeu: não há nada rodando nesse endereço. Confira se ela está no ar e a URL em Ambientes.": "La API no respondió: no hay nada ejecutándose en esa dirección. Verifica que esté funcionando y la URL en Entornos.",
 "A API demorou demais para responder.": "La API tardó demasiado en responder.",
 "Endereço não encontrado. Confira a URL em Ambientes.": "Dirección no encontrada. Verifica la URL en Entornos.",
 "Falha no certificado HTTPS da API.": "Falló el certificado HTTPS de la API.",
 "URL inválida. Confira a URL em Ambientes.": "URL inválida. Verifica la URL en Entornos.",
 "Não foi possível falar com a API.": "No fue posible comunicarse con la API.",
 "Responde à consulta": "Responde a la consulta",
 "# campos": "# campos",
 "Adicione rotas acima. A ordem importa: um passo pode capturar um valor (ex.: token, id) para os próximos.": "Agrega rutas arriba. El orden importa: un paso puede capturar un valor (ej.: token, id) para los siguientes.",
 "Monte roteiros com as rotas da API, rode tudo de uma vez e veja o que passou ou falhou.": "Arma guiones con las rutas de la API, ejecuta todo de una vez y mira qué pasó o falló.",
 "Os exemplos de corpo, parâmetros e autenticação já vêm do código.": "Los ejemplos de cuerpo, parámetros y autenticación ya vienen del código.",
 "Gerar roteiro de fumaça": "Generar guion de humo",
 "Smoke: GET sem parâmetros": "Smoke: GET sin parámetros",
 "Roteiro com # rotas GET criado": "Guion con # rutas GET creado",
 "Excluir roteiro?": "¿Eliminar el guion?",
 "O roteiro “{0}” e seus {1} passos serão apagados.": "El guion “{0}” y sus {1} pasos se borrarán.",
 "Passo #": "Paso #",
 "Passo": "Paso",
 "Tempo máximo (ms)": "Tiempo máximo (ms)",
 "Campos que precisam existir na resposta": "Campos que deben existir en la respuesta",
 "Capturar para variável": "Capturar en una variable",
 "conferir se a resposta tem os campos do tipo declarado no código": "comprobar si la respuesta tiene los campos del tipo declarado en el código",
 "conferir se a resposta tem os campos do tipo declarado no código (": "comprobar si la respuesta tiene los campos del tipo declarado en el código (",
 "A requisição (corpo, parâmetros, cabeçalhos) é a mesma que você edita no cliente da rota:": "La solicitud (cuerpo, parámetros, encabezados) es la misma que editas en el cliente de la ruta:",
 "abrir no cliente": "abrir en el cliente",
 "para valores capturados em passos anteriores.": "para valores capturados en pasos anteriores.",
 "data.id, items.0.nome": "data.id, items.0.nombre",
 "Requisição enviada": "Solicitud enviada",
 "Corpo da resposta": "Cuerpo de la respuesta",
 "Este roteiro altera dados": "Este guion modifica datos",
 "# passo(s) usam": "# paso(s) usan",
 "e vão": "y van a",
 "gravar ou apagar dados": "grabar o borrar datos",
 "Este ambiente não parece ser de teste (o nome e a URL não indicam dev, teste, homologação ou local).": "Este entorno no parece ser de prueba (el nombre y la URL no indican dev, prueba, staging o local).",
 "Rota não existe mais no código.": "La ruta ya no existe en el código.",
 "Variáveis sem valor": "Variables sin valor",
 "Falha de conexão": "Fallo de conexión",
 "Tempo # ms (máximo # ms)": "Tiempo # ms (máximo # ms)",
 "Campo “{0}” não existe": "El campo “{0}” no existe",
 "Campo “{0}” existe": "El campo “{0}” existe",
 "Campo “{0}” {1}": "Campo “{0}” {1}",
 "Resposta sem # campo(s) do tipo {0}": "Respuesta sin # campo(s) del tipo {0}",
 "Resposta sem {0} campo(s) do tipo {1}: {2}": "Respuesta sin {0} campo(s) del tipo {1}: {2}",
 "Resposta bate com o tipo {0}": "La respuesta coincide con el tipo {0}",
 "Não achei “{0}” para capturar {1}": "No encontré “{0}” para capturar {1}",
 "# passo(s) falharam": "# paso(s) fallaron",
 "Todos os passos passaram": "Todos los pasos pasaron",
 "O roteiro está vazio": "El guion está vacío",
 "Exportado. Valores secretos ficaram vazios ({0}): passe com --var ou RD_{1}": "Exportado. Los valores secretos quedaron vacíos ({0}): pásalos con --var o RD_{1}",
 "Exportado. Rode com: python routedoc.py test {0}": "Exportado. Ejecuta con: python routedoc.py test {0}",
 "Tempo (ms)": "Tiempo (ms)",
 "Verificações": "Verificaciones",
 "rota removida": "ruta eliminada",
 "Entrada: novo campo obrigatório {0}": "Entrada: nuevo campo obligatorio {0}",
 "novo campo": "nuevo campo",
 "campo": "campo",
 "parâmetro": "parámetro",
 "Parâmetro": "Parámetro",
 "Novo parâmetro": "Nuevo parámetro",
 "Tipo do corpo": "Tipo del cuerpo",
 "Tipo da resposta": "Tipo de la respuesta",
 "(sem autenticação)": "(sin autenticación)",
 "Passou a exigir autenticação": "Ahora exige autenticación",
 "Não usa mais": "Ya no usa",
 "O RouteDoc guarda uma": "RouteDoc guarda una",
 "a cada análise que muda algo. Compare duas fotos, ou dois projetos (ex.: a pasta de outra branch adicionada como projeto).": "en cada análisis que cambia algo. Compara dos fotos, o dos proyectos (ej.: la carpeta de otra branch agregada como proyecto).",
 "Fotos com nome nunca são apagadas; as demais guardam as # mais recentes.": "Las fotos con nombre nunca se borran; de las demás se guardan las # más recientes.",
 "nome para a foto “depois” (ex.: v#)": "nombre para la foto “después” (ej.: v#)",
 "sem fotos": "sin fotos",
 "Ainda há só uma foto deste projeto. Ela é criada a cada análise que muda algo: altere o código (o RouteDoc percebe sozinho) ou adicione a pasta de outra branch como projeto e compare os dois.": "Todavía hay solo una foto de este proyecto. Se crea en cada análisis que cambia algo: cambia el código (RouteDoc lo nota solo) o agrega la carpeta de otra branch como proyecto y compara los dos.",
 "problemas novos / resolvidos (# altos novos)": "problemas nuevos / resueltos (# altos nuevos)",
 "Mudanças que podem quebrar quem chama a API: rota removida, campo da resposta removido ou com tipo trocado, novo campo ou parâmetro obrigatório na entrada, rota que passou a exigir autenticação.": "Cambios que pueden romper a quien llama a la API: ruta eliminada, campo de la respuesta eliminado o con otro tipo, nuevo campo o parámetro obligatorio en la entrada, ruta que ahora exige autenticación.",
 "para PR ou notas de versão": "para PR o notas de versión",
 "Nenhuma diferença entre as duas fotos.": "Ninguna diferencia entre las dos fotos.",
 "# mudança(s)": "# cambio(s)",
 "só há uma foto": "solo hay una foto",
 "Ainda não há uma versão anterior para comparar. Uma foto é criada a cada análise que muda algo.": "Todavía no hay una versión anterior para comparar. Se crea una foto en cada análisis que cambia algo.",
 "Fechar (Esc)": "Cerrar (Esc)",
 "Escolha a pasta do projeto. C#/ASP.NET Core é analisado a fundo (fluxo, tabelas, problemas); uma pasta com": "Elige la carpeta del proyecto. C#/ASP.NET Core se analiza a fondo (flujo, tablas, problemas); una carpeta con",
 "também serve.": "también sirve.",
 "Projetos que o RouteDoc acompanha. Remover só tira da lista: nenhum arquivo é apagado.": "Proyectos que RouteDoc sigue. Quitar solo lo saca de la lista: no se borra ningún archivo.",
 "na URL, nos cabeçalhos e no corpo. Os cabeçalhos globais vão em toda requisição.": "en la URL, los encabezados y el cuerpo. Los encabezados globales van en todas las solicitudes.",
 "Como usar o RouteDoc": "Cómo usar RouteDoc",
 "mostrar ao abrir": "mostrar al abrir",
 "Conecte um banco de": "Conecta una base de",
 "teste/homologação": "prueba",
 "para conferir dados e colunas. Só consultas de leitura são permitidas e tudo é desfeito no fim (rollback). Prefira um usuário só-leitura.": "para revisar datos y columnas. Solo se permiten consultas de lectura y todo se deshace al final (rollback). Prefiere un usuario de solo lectura.",
 "Banco / arquivo": "Base / archivo",
 "Usuário": "Usuario",
 "Máx. linhas": "Máx. filas",
 "Projeto": "Proyecto",
 "Mais opções": "Más opciones",
 "Buscar tudo… ( / )": "Buscar todo… ( / )",
 "Conexão com banco de teste": "Conexión con la base de prueba",
 "C:\\caminho\\do\\projeto": "C:\\ruta\\del\\proyecto",
 "Pasta acima": "Carpeta superior",
 "(automático)": "(automático)",
 "(mantida se vazio)": "(se mantiene si está vacío)",
 "Rotas ({0})": "Rutas ({0})",
 "Problemas ({0})": "Problemas ({0})",
 "Tabelas ({0})": "Tablas ({0})",
 "Testes ({0})": "Pruebas ({0})",
 "Versões ({0})": "Versiones ({0})",
 "Busca": "Busca",
 "Altera": "Modifica",
 "Atualiza": "Actualiza",
 "Exclui/cancela": "Elimina/cancela",
 "Converte": "Convierte",
 "Valida": "Valida",
 "Processa o comando": "Procesa el comando",
 "Calcula": "Calcula",
 "Envia": "Envía",
 "Executa": "Ejecuta",
 "# regra(s)": "# regla(s)",
 "✦ IA": "✦ IA",
 "Arquivo gerado": "Archivo generado",
 "passo(s) usam": "paso(s) usan",
 "APIs encontradas nesta pasta. Escolha qual documentar (a análise usa a pasta inteira para seguir o fluxo):": "API encontradas en esta carpeta. Elige cuál documentar (el análisis usa la carpeta completa para seguir el flujo):",
 "# grupo (todas)": "# grupo (todas)",
 "conexão": "conexión",
 "Código (C#)": "Código (C#)",
 "Encontradas na pasta do projeto (clique para usar):": "Encontradas en la carpeta del proyecto (haz clic para usar):",
 "de # rotas sem problemas de severidade alta ou média": "de # rutas sin problemas de severidad alta o media",
 "de # rotas têm descrição no Swagger": "de # rutas tienen descripción en el Swagger",
 "GET sem parâmetros": "GET sin parámetros",
 "Exceção genérica": "Excepción genérica"
});
