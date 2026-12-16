function themeColors() { const c = getComputedStyle(document.documentElement), v = k => c.getPropertyValue(k).trim(); return { bg: v('--bg'), fg: v('--text'), muted: v('--muted'), strong: v('--strong') || v('--text') } }
/* Grafo de forças em canvas, sem dependências: arrastar, zoom, pan, hover e foco. */
const KIND = {
  controller: { label: 'Controller', color: '#338ced', shape: 'circle' },
  table: { label: 'Tabela', color: '#e76624', shape: 'square' },
  appservice: { label: 'AppService', color: '#00a888', shape: 'circle' },
  handler: { label: 'Handler', color: '#d28e05', shape: 'diamond' },
  repository: { label: 'Repositório', color: '#e24d8b', shape: 'circle' },
  type: { label: 'Tipo/DTO', color: '#0aac23', shape: 'triangle' },
  route: { label: 'Rota', color: '#9887ef', shape: 'circle' },
  service: { label: 'Serviço', color: '#8b93a7', shape: 'circle' },
  other: { label: 'Outro', color: '#8b93a7', shape: 'circle' },
};

class ForceGraph {
  constructor(canvas, opts = {}) {
    this.c = canvas; this.ctx = canvas.getContext('2d'); this.opts = opts;
    this.nodes = []; this.links = []; this.k = 1; this.tx = 0; this.ty = 0;
    this.hover = null; this.selected = null; this.drag = null; this.alpha = 1; this.labels = 'auto';
    this.dpr = window.devicePixelRatio || 1;
    this._bind(); this._resize();
    new ResizeObserver(() => { this._resize(); this._draw() }).observe(canvas.parentElement);
    const loop = () => {
      if (this.dead) return;
      const moving = this.alpha >= 0.004; this._tick();
      // parado, só redesenha quando algo muda (antes gastava processador o tempo todo)
      const sig = [this.k, this.tx, this.ty, this.w, this.h, this.hover?.id, this.selected?.id, this.labels, this.dimSelected, this.rev, document.documentElement.dataset.theme].join('|');
      if (moving || this.drag || sig !== this._sig || this.highlight !== this._hl) { this._sig = sig; this._hl = this.highlight; this._draw() }
      requestAnimationFrame(loop);
    };
    requestAnimationFrame(loop);
  }
  destroy() { this.dead = true }
  setData(nodes, links, keep) {
    const old = new Map(this.nodes.map(n => [n.id, n]));
    const W = this.w || 800, H = this.h || 600;
    this.nodes = nodes.map((n, i) => {
      const o = keep && old.get(n.id);
      const a = i * 2.399, rr = 40 + 12 * Math.sqrt(i);
      return Object.assign(n, o ? { x: o.x, y: o.y, vx: 0, vy: 0 } : { x: Math.cos(a) * rr, y: Math.sin(a) * rr, vx: 0, vy: 0 });
    });
    const idx = new Map(this.nodes.map(n => [n.id, n]));
    this.links = links.map(l => ({ ...l, s: idx.get(l.source), t: idx.get(l.target) })).filter(l => l.s && l.t);
    this.nodes.forEach(n => { n.deg = 0; n.nb = new Set() });
    this.links.forEach(l => { l.s.deg++; l.t.deg++; l.s.nb.add(l.t); l.t.nb.add(l.s) });
    this.nodes.forEach(n => n.r = n.size || Math.min(22, 4 + Math.sqrt(n.deg) * 2.4));
    this.alpha = 1; this.rev = (this.rev || 0) + 1; this.hover = null;
    this.nodes.sort((a, b) => b.r - a.r); // maiores primeiro: ganham o espaço dos rótulos
    this.links.forEach(l => l.lw = l.w ? Math.min(3, 0.6 + l.w * 0.3) : 1);
    if (!keep) { this.k = Math.min(1.2, Math.max(0.25, Math.sqrt((W * H) / (this.nodes.length * 2600 + 1)) / 1.6)); this.tx = W / 2; this.ty = H / 2 }
    if (!keep) { this.touched = false; const t = performance.now(); while (performance.now() - t < 350 && this.alpha > 0.05) this._tick(); this.fit() } // já abre quase arrumado
  }
  reheat(a = 0.6) { this.alpha = Math.max(this.alpha, a) }
  fit() {
    if (!this.nodes.length) return;
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    this.nodes.forEach(n => { x0 = Math.min(x0, n.x); y0 = Math.min(y0, n.y); x1 = Math.max(x1, n.x); y1 = Math.max(y1, n.y) });
    const k = Math.min(this.w / (x1 - x0 + 120), this.h / (y1 - y0 + 120), 2);
    this.k = k; this.tx = this.w / 2 - (x0 + x1) / 2 * k; this.ty = this.h / 2 - (y0 + y1) / 2 * k;
  }
  center(n, k) { this.k = k || Math.max(this.k, 1.1); this.tx = this.w / 2 - n.x * this.k; this.ty = this.h / 2 - n.y * this.k }
  _resize() {
    const r = this.c.parentElement.getBoundingClientRect();
    this.w = r.width; this.h = r.height;
    this.c.width = r.width * this.dpr; this.c.height = r.height * this.dpr;
    this.c.style.width = r.width + 'px'; this.c.style.height = r.height + 'px';
  }
  _tick() {
    if (this.alpha < 0.004) return;
    const N = this.nodes, a = this.alpha, rep = this.opts.repulsion || 900;
    // repulsão com grade espacial (vizinhança 3x3)
    const cell = 200, far = cell * cell, grid = new Map();
    for (const n of N) { const key = Math.floor(n.x / cell) * 100003 + Math.floor(n.y / cell); (grid.get(key) || grid.set(key, []).get(key)).push(n) }
    for (const n of N) {
      const gx = Math.floor(n.x / cell), gy = Math.floor(n.y / cell);
      for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) {
        const arr = grid.get((gx + dx) * 100003 + gy + dy); if (!arr) continue;
        const step = Math.ceil(arr.length / 24); // célula lotada: usa uma amostra com peso maior
        for (let i = step > 1 ? (Math.random() * step) | 0 : 0; i < arr.length; i += step) {
          const m = arr[i]; if (m === n) continue;
          let x = n.x - m.x, y = n.y - m.y, d2 = x * x + y * y;
          if (d2 > far) continue;
          if (d2 < 0.01) { x = Math.random() - .5; y = Math.random() - .5; d2 = 0.5 }
          const min = n.r + m.r + 6;
          let f = rep / d2 * step * (1 - d2 / far);
          if (d2 < min * min) f += (min - Math.sqrt(d2)) * 0.5 / Math.sqrt(d2);
          n.vx += x * f * a * 0.5; n.vy += y * f * a * 0.5;
        }
      }
    }
    // atração fraca de longo alcance para clusters não se perderem
    for (const n of N) { n.vx -= n.x * 0.004 * a; n.vy -= n.y * 0.004 * a }
    for (const l of this.links) {
      const x = l.t.x - l.s.x, y = l.t.y - l.s.y, d = Math.sqrt(x * x + y * y) || 1;
      const len = (l.len || 70) + l.s.r + l.t.r, f = (d - len) / d * 0.06 * a * (l.w || 1);
      const bs = l.t.deg / (l.s.deg + l.t.deg);
      l.s.vx += x * f * bs; l.s.vy += y * f * bs; l.t.vx -= x * f * (1 - bs); l.t.vy -= y * f * (1 - bs);
    }
    for (const n of N) {
      if (n === this.drag?.n || n.fixed) { n.vx = n.vy = 0; continue }
      n.vx *= 0.55; n.vy *= 0.55;
      n.x += Math.max(-30, Math.min(30, n.vx)); n.y += Math.max(-30, Math.min(30, n.vy));
    }
    this.alpha *= 0.985;
  }
  _draw() {
    const g = this.ctx, k = this.k, dpr = this.dpr;
    g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, this.w, this.h);
    g.translate(this.tx, this.ty); g.scale(k, k);
    const focus = this.hover || (this.dimSelected ? this.selected : null);
    const lit = focus ? new Set([focus, ...focus.nb]) : null;
    const hl = this.highlight;
    const TH = themeColors();
    // ligações agrupadas por cor e espessura: um traço só por grupo
    const many = this.links.length, base = lit ? 0.05 : many > 1500 ? 0.1 : many > 500 ? 0.17 : 0.28, groups = new Map();
    for (const l of this.links) {
      if (lit && (l.s === focus || l.t === focus)) continue;
      const key = (l.color || '#5f677b') + '|' + Math.round(l.lw * 2);
      (groups.get(key) || groups.set(key, []).get(key)).push(l);
    }
    g.globalAlpha = base;
    for (const [key, ls] of groups) {
      const [color, w] = key.split('|'); g.strokeStyle = color; g.lineWidth = w / 2 / Math.sqrt(k);
      g.beginPath(); for (const l of ls) { g.moveTo(l.s.x, l.s.y); g.lineTo(l.t.x, l.t.y) } g.stroke();
    }
    if (lit) for (const l of this.links) {
      if (l.s !== focus && l.t !== focus) continue;
      g.globalAlpha = 0.9; g.strokeStyle = TH.fg; g.lineWidth = 1.6 / Math.sqrt(k) * l.lw;
      g.beginPath(); g.moveTo(l.s.x, l.s.y); g.lineTo(l.t.x, l.t.y); g.stroke();
      if (l.label && k > 0.6 && focus.deg < 40) { g.globalAlpha = 1; g.fillStyle = TH.muted; g.font = `${10 / k * Math.min(k, 1)}px Segoe UI`; g.fillText(l.label, (l.s.x + l.t.x) / 2, (l.s.y + l.t.y) / 2) }
    }
    const vx0 = -this.tx / k - 40, vy0 = -this.ty / k - 40, vx1 = (this.w - this.tx) / k + 40, vy1 = (this.h - this.ty) / k + 40, text = [];
    for (const n of this.nodes) {
      if (n.x < vx0 || n.x > vx1 || n.y < vy0 || n.y > vy1) continue;
      const dim = (lit && !lit.has(n)) || (hl && !hl.has(n.id));
      g.globalAlpha = dim ? 0.12 : (n.dstate === 'same' ? 0.28 : 1);
      const col = n.dcolor || KIND[n.kind]?.color || '#8b93a7', r = n.r;
      g.fillStyle = col; g.strokeStyle = TH.bg; g.lineWidth = 2 / k;
      g.beginPath();
      const sh = KIND[n.kind]?.shape;
      if (sh === 'square') g.rect(n.x - r * .85, n.y - r * .85, r * 1.7, r * 1.7);
      else if (sh === 'diamond') { g.moveTo(n.x, n.y - r * 1.1); g.lineTo(n.x + r * 1.1, n.y); g.lineTo(n.x, n.y + r * 1.1); g.lineTo(n.x - r * 1.1, n.y); g.closePath() }
      else if (sh === 'triangle') { g.moveTo(n.x, n.y - r * 1.15); g.lineTo(n.x + r, n.y + r * .75); g.lineTo(n.x - r, n.y + r * .75); g.closePath() }
      else g.arc(n.x, n.y, r, 0, Math.PI * 2);
      if (n.dstate === 'removed') { g.setLineDash([3 / k, 2.5 / k]); g.strokeStyle = n.dcolor; g.lineWidth = 2 / k; g.stroke(); g.setLineDash([]) } else { g.fill(); g.stroke() }
      if (n.dstate && n.dstate !== 'same' && n.dstate !== 'removed') { g.strokeStyle = n.dcolor; g.globalAlpha *= .35; g.lineWidth = 6 / k; g.beginPath(); g.arc(n.x, n.y, r + 5 / k, 0, Math.PI * 2); g.stroke(); g.globalAlpha = dim ? 0.12 : 1 }
      if (n.sev != null && n.sev < 2) { g.strokeStyle = n.sev === 0 ? '#dc3c3d' : '#f18a59'; g.lineWidth = 2.5 / k; g.beginPath(); g.arc(n.x, n.y, r + 3.5 / k, 0, Math.PI * 2); g.stroke() }
      if (n === this.selected) { g.strokeStyle = TH.strong; g.lineWidth = 2 / k; g.beginPath(); g.arc(n.x, n.y, r + 6 / k, 0, Math.PI * 2); g.stroke() }
      const showLabel = this.labels === 'all' || (this.labels === 'auto' && ((n.alwaysLabel && k > 0.35) || r * k > (this.nodes.length > 150 ? 14 : 6) || (lit && lit.has(n)) || (hl && hl.has(n.id))));
      if (showLabel && !dim) text.push(n);
    }
    // rótulos por último e sem encavalar (o nó em foco e os vizinhos têm prioridade)
    const boxes = new Map(), bw = 90, bh = 16;
    if (lit) text.sort((a, b) => (b === focus) - (a === focus));
    g.textAlign = 'center'; g.globalAlpha = 1; g.strokeStyle = TH.bg; g.lineWidth = 3 / k;
    for (const n of text) {
      const px = Math.max(10, Math.min(14, 9 + n.r * .25)), fs = px / k, y = n.y + n.r + fs + 1 / k;
      g.font = `${n === focus ? 600 : 400} ${fs}px Segoe UI`;
      if (this.labels !== 'all' && n !== focus) {
        const w = g.measureText(n.label).width * k, sx = n.x * k, sy = y * k, box = [sx - w / 2, sy - px, sx + w / 2, sy + 3], cells = [];
        for (let cx = Math.floor(box[0] / bw); cx <= Math.floor(box[2] / bw); cx++) for (let cy = Math.floor(box[1] / bh); cy <= Math.floor(box[3] / bh); cy++) cells.push(cx + ',' + cy);
        if (cells.some(c => boxes.get(c)?.some(o => o[0] < box[2] && o[2] > box[0] && o[1] < box[3] && o[3] > box[1]))) continue;
        cells.forEach(c => (boxes.get(c) || boxes.set(c, []).get(c)).push(box));
      }
      g.strokeText(n.label, n.x, y); g.fillStyle = n === focus ? TH.strong : TH.fg; g.fillText(n.label, n.x, y);
    }
    g.globalAlpha = 1;
  }
  _at(ev) {
    const r = this.c.getBoundingClientRect(), x = (ev.clientX - r.left - this.tx) / this.k, y = (ev.clientY - r.top - this.ty) / this.k;
    let best = null, bd = Infinity;
    for (const n of this.nodes) { const d = (n.x - x) ** 2 + (n.y - y) ** 2, rr = (n.r + 4 / this.k) ** 2; if (d < rr && d < bd) { bd = d; best = n } }
    return { n: best, x, y };
  }
  _bind() {
    const c = this.c;
    c.addEventListener('wheel', e => {
      e.preventDefault(); this.touched = true;
      const r = c.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
      const f = Math.exp(-e.deltaY * 0.0015), k2 = Math.max(0.08, Math.min(5, this.k * f));
      this.tx = mx - (mx - this.tx) * (k2 / this.k); this.ty = my - (my - this.ty) * (k2 / this.k); this.k = k2;
    }, { passive: false });
    c.addEventListener('mousedown', e => {
      this.touched = true;
      const h = this._at(e);
      this.drag = h.n ? { n: h.n, moved: false } : { pan: true, x: e.clientX, y: e.clientY, tx: this.tx, ty: this.ty, moved: false };
    });
    window.addEventListener('mousemove', e => {
      if (this.dead) return;
      if (this.drag) {
        this.drag.moved = true;
        if (this.drag.pan) { this.tx = this.drag.tx + e.clientX - this.drag.x; this.ty = this.drag.ty + e.clientY - this.drag.y }
        else { const p = this._at(e); this.drag.n.x = p.x; this.drag.n.y = p.y; this.drag.n.fixed = true; this.reheat(0.25) }
        return;
      }
      if (e.target !== c) return;
      const h = this._at(e);
      if (h.n !== this.hover) { this.hover = h.n; c.style.cursor = h.n ? 'pointer' : 'grab'; this.opts.onHover?.(h.n, e) }
      else if (h.n) this.opts.onHover?.(h.n, e);
    });
    window.addEventListener('mouseup', e => {
      if (this.dead || !this.drag) return;
      const d = this.drag; this.drag = null;
      if (!d.moved) { const h = this._at(e); this.selected = h.n; this.opts.onSelect?.(h.n) }
    });
    c.addEventListener('dblclick', e => { const h = this._at(e); if (h.n) { h.n.fixed = false; this.opts.onFocus?.(h.n) } });
    c.addEventListener('mouseleave', () => { this.hover = null; this.opts.onHover?.(null) });
  }
}
window.ForceGraph = ForceGraph; window.KIND = KIND;
