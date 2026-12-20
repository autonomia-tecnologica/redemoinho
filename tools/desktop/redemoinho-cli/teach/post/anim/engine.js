// Motor das animações: canvas 2D, tudo é função pura de t (segundos desde o começo da cena).
const W = 1920, H = 1080;
const C = { bg:'#1b1430', panel:'#241c3f', panel2:'#2d2250', white:'#ffffff', lilac:'#c4b5fd', purple:'#8b5cf6',
  deep:'#6d28d9', gold:'#ffcd50', green:'#4ade80', red:'#f87171', cyan:'#67e8f9', card:'#2a263c' };
const cv = document.getElementById('c'), g = cv.getContext('2d');
const TAU = Math.PI * 2;
const clamp = x => x < 0 ? 0 : x > 1 ? 1 : x;
const P = (t, a, d = .6) => clamp((t - a) / d);
const out = x => 1 - Math.pow(1 - x, 3);
const io = x => x < .5 ? 4*x*x*x : 1 - Math.pow(-2*x + 2, 3) / 2;
const back = x => x <= 0 ? 0 : x >= 1 ? 1 : 1 + 2.7*Math.pow(x - 1, 3) + 1.7*Math.pow(x - 1, 2);
const lerp = (a, b, u) => a + (b - a) * u;
function rnd(seed) { let s = seed; return () => (s = (s * 16807) % 2147483647) / 2147483647; }

function withA(a, fn) { if (a <= .003) return; g.save(); g.globalAlpha *= Math.min(1, a); fn(); g.restore(); }
function at(x, y, s, fn) { if (s <= .003) return; g.save(); g.translate(x, y); g.scale(s, s); fn(); g.restore(); }
function glow(color, blur, fn) { g.save(); g.shadowColor = color; g.shadowBlur = blur; fn(); g.restore(); }
function font(size, w = 700) { g.font = `${w} ${size}px Q`; }
function text(s, x, y, size = 34, color = C.white, w = 700, align = 'center') {
  font(size, w); g.fillStyle = color; g.textAlign = align; g.textBaseline = 'middle'; g.fillText(s, x, y); }
function width(s, size, w = 700) { font(size, w); return g.measureText(s).width; }
function rr(x, y, w, h, r, fill, stroke, lw = 3) {
  g.beginPath(); g.roundRect(x, y, w, h, r);
  if (fill) { g.fillStyle = fill; g.fill(); }
  if (stroke) { g.strokeStyle = stroke; g.lineWidth = lw; g.stroke(); }
}
function panel(x, y, w, h, border, r = 28) {
  g.save(); g.shadowColor = 'rgba(0,0,0,.45)'; g.shadowBlur = 40; g.shadowOffsetY = 16;
  const gr = g.createLinearGradient(0, y, 0, y + h); gr.addColorStop(0, '#30265a'); gr.addColorStop(1, '#1e1738');
  rr(x, y, w, h, r, gr); g.restore();
  if (border) rr(x, y, w, h, r, null, border, 3);
}
function pill(s, x, y, size = 32, color = C.white, border = C.purple) {
  const w = width(s, size) + size * 1.6, h = size * 2;
  panel(x - w/2, y - h/2, w, h, border, h/2); text(s, x, y + 1, size, color);
}
function line(x1, y1, x2, y2, color, lw = 3, u = 1) {
  if (u <= 0) return; g.beginPath(); g.moveTo(x1, y1); g.lineTo(lerp(x1, x2, u), lerp(y1, y2, u));
  g.strokeStyle = color; g.lineWidth = lw; g.lineCap = 'round'; g.stroke(); }
function dot(x, y, r, color) { if (r <= 0) return; g.beginPath(); g.arc(x, y, r, 0, TAU); g.fillStyle = color; g.fill(); }
function ring(x, y, r, color, lw = 3) { if (r <= 0) return; g.beginPath(); g.arc(x, y, r, 0, TAU); g.strokeStyle = color; g.lineWidth = lw; g.stroke(); }
function orb(x, y, r, color, lit = 0) {
  glow(color, 12 + 36 * lit, () => { dot(x, y, r, C.panel); ring(x, y, r, color, Math.max(2, r * .16)); });
  dot(x, y, r * (.34 + .2 * lit), color);
}
function packet(x1, y1, x2, y2, u, color = C.gold, r = 9) {
  for (let k = 5; k >= 0; k--) { const v = u - k * .035; if (v < 0 || v > 1) continue;
    withA(1 - k / 6, () => glow(color, k ? 0 : 26, () => dot(lerp(x1, x2, v), lerp(y1, y2, v), r * (1 - k * .11), color))); }
}
function burst(x, y, u, color) { if (u <= 0 || u >= 1) return; withA(1 - u, () => ring(x, y, 20 + 90 * out(u), color, 6 * (1 - u) + 1)); }
// título: cartão que desce com mola; subtítulo aparece em seguida
function title(t, head, sub) {
  const u = back(P(t, .1, .7));
  withA(P(t, .1, .35), () => pill(head, W/2, lerp(20, 104, u), 52, C.white, C.lilac));
  if (sub) withA(P(t, .55, .5), () => { const w = width(sub, 30, 500) + 60, y = lerp(170, 190, out(P(t, .55, .5)));
    rr(W/2 - w/2, y - 27, w, 54, 18, 'rgba(27,20,48,.86)'); text(sub, W/2, y + 1, 30, C.lilac, 500); });
}
// projeção 3D simples: gira em y, inclina em x
function proj(p, ry, rx, cx, cy, f = 1500, dist = 1500) {
  let [x, y, z] = p;
  let c = Math.cos(ry), s = Math.sin(ry); [x, z] = [x*c + z*s, -x*s + z*c];
  c = Math.cos(rx); s = Math.sin(rx); [y, z] = [y*c - z*s, y*s + z*c];
  const k = f / (dist + z); return [cx + x*k, cy + y*k, k, z];
}
// cartão de texto no canto inferior esquerdo: sobe, fica, desce
function lowerCard(t, dur, kicker, lines) {
  const u = out(P(t, 0, .55)) - io(P(t, dur - .5, .5));
  if (u <= 0) return;
  const w = Math.max(width(kicker, 26), ...lines.map(l => width(l, 36, 500))) + 100, h = 92 + lines.length * 50;
  withA(u, () => { const x = 60, y = H - 48 - h + (1 - u) * (h + 40);
    g.save(); g.shadowColor = 'rgba(0,0,0,.4)'; g.shadowBlur = 30; g.shadowOffsetY = 10; rr(x, y, w, h, 18, C.card); g.restore();
    rr(x + 22, y + 24, 7, (h - 48) * out(P(t, .25, .6)) + 1, 4, C.purple);
    text(kicker, x + 52, y + 40, 26, C.lilac, 700, 'left');
    lines.forEach((l, i) => withA(P(t, .3 + i * .15, .4), () => text(l, x + 52, y + 90 + i * 50, 36, C.white, 500, 'left')));
  });
}

// ===================================================================================================
// Estilo Autonomia (plano). Cena com `style: 'flat'`. Sem brilho, degradê, sombra ou pílula neon:
// só os tokens da marca (B), traço fino, formas planas e movimento. Tudo é função pura de t.
// As regras de uso (densidade, tempo, texto, cartões) estão em docs/tools/teach-animacao.md.
// ===================================================================================================
const B = { base:'#1a1a1a', ink:'#ffffff', dim:'#a1a1aa', line:'#3f3f46', card:'#242424', raised:'#2e2e2e',
  brand:'#7c3aed', soft:'#c4b5fd', ok:'#4ade80', warn:'#fbbf24', bad:'#f87171' };
// curvas de movimento: entrada rápida e saída suave (out), vai e volta (io), mola com leve estouro (spring)
const E = { lin: x => x, out, in: x => x*x*x, io, back, out5: x => 1 - Math.pow(1 - x, 5),
  spring: x => x <= 0 ? 0 : x >= 1 ? 1 : 1 - Math.exp(-6*x) * Math.cos(9*x) };
// seg: progresso (0..1) já com curva, de `a` até `a + d`. É o único relógio que as cenas precisam.
const seg = (t, a, d = .6, e = E.out) => e(clamp((t - a) / d));
// stag: o i-ésimo de uma lista que entra em escalonado (começa em `a`, um a cada `s` segundos)
const stag = (t, i, a, s = .12, d = .5, e = E.out) => seg(t, a + i * s, d, e);
// vive: 1 enquanto [a, b) está ativo, com fade de entrada e de saída (para legendas e trocas de estado)
const vive = (t, a, b, f = .3) => Math.min(seg(t, a, f, E.lin), 1 - seg(t, b - f, f, E.lin));
// typed: o texto se escrevendo, u de 0 a 1
const typed = (s, u) => s.slice(0, Math.floor(s.length * clamp(u)));
function mono(size) { g.font = `500 ${size}px M`; }
function wrap(s, maxW, size, w = 500) {
  font(size, w); const out = []; let cur = '';
  for (const word of s.split(' ')) { const next = cur ? cur + ' ' + word : word;
    if (g.measureText(next).width > maxW && cur) { out.push(cur); cur = word; } else cur = next; }
  if (cur) out.push(cur); return out;
}
// plate: retângulo plano arredondado (sem sombra); fill e stroke opcionais
function plate(x, y, w, h, o = {}) {
  const { fill = B.card, stroke = B.line, r = 14, lw = 2 } = o;
  rr(x, y, w, h, r, fill, stroke, lw);
}
// seta: haste que cresce com u e ponta no fim
function arrow(x1, y1, x2, y2, u, color = B.soft, lw = 4, head = 16) {
  if (u <= .001) return;
  const x = lerp(x1, x2, u), y = lerp(y1, y2, u), a = Math.atan2(y2 - y1, x2 - x1);
  g.save(); g.strokeStyle = color; g.fillStyle = color; g.lineWidth = lw; g.lineCap = 'round';
  g.beginPath(); g.moveTo(x1, y1); g.lineTo(x - Math.cos(a) * head * .6, y - Math.sin(a) * head * .6); g.stroke();
  g.beginPath(); g.moveTo(x, y); g.lineTo(x - Math.cos(a - .45) * head, y - Math.sin(a - .45) * head);
  g.lineTo(x - Math.cos(a + .45) * head, y - Math.sin(a + .45) * head); g.closePath(); g.fill(); g.restore();
}
// pacote: quadradinho que anda de um ponto a outro (u de 0 a 1)
function pacote(x1, y1, x2, y2, u, color = B.brand, size = 22) {
  if (u <= 0 || u >= 1) return; const x = lerp(x1, x2, u), y = lerp(y1, y2, u);
  withA(Math.min(1, u * 8, (1 - u) * 8), () => rr(x - size/2, y - size/2, size, size, 5, color));
}
// nuvem: círculos e uma base num só contorno plano (o traço grosso por baixo e o preenchimento por cima
// escondem as linhas internas, então só sobra a silhueta)
function nuvem(cx, cy, s, fill = B.card, stroke = B.soft, lw = 4) {
  const parts = [() => { g.arc(-62, 18, 50, 0, TAU); }, () => { g.arc(-6, -28, 66, 0, TAU); },
    () => { g.arc(58, 4, 52, 0, TAU); }, () => { g.roundRect(-112, 14, 224, 58, 29); }];
  g.save(); g.translate(cx, cy); g.scale(s, s); g.lineJoin = 'round';
  g.fillStyle = stroke; parts.forEach(p => { g.beginPath(); p(); g.lineWidth = lw * 2 / s; g.strokeStyle = stroke; g.stroke(); g.fill(); });
  g.fillStyle = fill; parts.forEach(p => { g.beginPath(); p(); g.fill(); });
  g.restore();
}
// rack: caixa de servidor com fendas e LEDs que piscam de forma determinística
function rack(x, y, w, h, t, seed = 1, color = B.soft) {
  plate(x, y, w, h, { fill: B.card, stroke: color, r: 10, lw: 3 });
  const n = 4, gap = h / (n + 1), r = rnd(seed * 97);
  for (let i = 0; i < n; i++) { const yy = y + gap * (i + .7);
    rr(x + 16, yy, w - 32, gap * .55, 5, B.raised);
    const on = Math.sin(t * (2 + r() * 3) + i * 1.7 + seed) > -.2;
    dot(x + w - 30, yy + gap * .275, 5, on ? B.ok : B.line); }
}
// terminal: janela plana com três pontos e uma barra de título
function terminal(x, y, w, h, title) {
  plate(x, y, w, h, { fill: '#141414', stroke: B.line, r: 16 });
  rr(x, y, w, 52, 16, B.card); g.fillStyle = B.card; g.fillRect(x, y + 30, w, 22);
  [0, 1, 2].forEach(i => dot(x + 30 + i * 26, y + 26, 7, B.line));
  mono(22); g.fillStyle = B.dim; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(title, x + w/2, y + 27);
}
// cabeça da cena: barra da marca à esquerda, chamada pequena e título
function cabeca(t, kicker, titulo) {
  const u = seg(t, .1, .6), x = 120, y = 110;
  withA(u, () => { rr(x, y - 30 + (1 - u) * 14, 6, titulo ? 96 : 40, 3, B.brand);
    font(26, 700); g.fillStyle = B.soft; g.textAlign = 'left'; g.textBaseline = 'middle';
    g.letterSpacing = '3px'; g.fillText(kicker.toUpperCase(), x + 28, y - 8 + (1 - u) * 14); g.letterSpacing = '0px';
    if (titulo) text(titulo, x + 28, y + 40 + (1 - u) * 14, 52, B.ink, 700, 'left'); });
}
// legenda: uma frase curta embaixo, aparece e some junto com a fala
function legenda(t, a, b, s, color = B.ink) {
  const u = vive(t, a, b, .35); if (u <= .003) return;
  withA(u, () => { const w = width(s, 38, 500) + 72, x = W/2 - w/2, y = H - 150 + (1 - u) * 12;
    plate(x, y - 40, w, 80, { fill: 'rgba(26,26,26,.92)', stroke: B.line, r: 16 }); text(s, W/2, y + 1, 38, color, 500); });
}
// cartão de texto no canto inferior esquerdo (checagem de fatos, errata, dados): sobe, fica, desce.
// card = [chamada, [linhas], fonte opcional]; a câmera continua nítida por baixo.
function cartao(t, dur, kicker, lines, source) {
  const u = seg(t, 0, .5, E.out5) * (1 - seg(t, dur - .45, .45, E.io)); if (u <= .003) return;
  const textW = 1240, wrapped = lines.flatMap(l => wrap(l, textW, 36, 500)), lh = 50;
  const h = 40 + 34 + wrapped.length * lh + (source ? 44 : 0) + 24, w = textW + 108, x = 60, y = H - 56 - h + (1 - u) * 30;
  withA(u, () => {
    plate(x, y, w, h, { fill: B.card, stroke: B.line, r: 18, lw: 2 });
    rr(x, y + 18, 6, (h - 36) * seg(t, .15, .6, E.out), 3, B.brand);
    font(24, 700); g.fillStyle = B.soft; g.textAlign = 'left'; g.textBaseline = 'middle';
    g.letterSpacing = '3px'; g.fillText(kicker.toUpperCase(), x + 40, y + 42); g.letterSpacing = '0px';
    wrapped.forEach((l, i) => withA(seg(t, .25 + i * .12, .4, E.lin), () => text(l, x + 40, y + 42 + 54 + i * lh, 36, B.ink, 500, 'left')));
    if (source) withA(seg(t, .5 + wrapped.length * .12, .4, E.lin), () => text(source, x + 40, y + h - 36, 24, B.dim, 500, 'left'));
  });
}

const SCENES = {};
window.draw = (name, t) => {
  const s = SCENES[name];
  g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1; g.clearRect(0, 0, W, H);
  if (s.style === 'flat') {
    if (s.card) cartao(t, s.dur, ...s.card);
    else { // cena plana: sem zoom; só entra e sai com fade curto
      g.globalAlpha = seg(t, 0, .35, E.lin) * (1 - seg(t, s.dur - .45, .45, E.io)); s.draw(t); }
    return cv.toDataURL('image/png');
  }
  if (s.card) { lowerCard(t, s.dur, ...s.card); return cv.toDataURL('image/png'); }
  const leave = io(P(t, s.dur - .55, .55));
  const z = 1 + .022 * (t / s.dur) - .04 * leave;
  g.globalAlpha = 1 - leave; g.translate(W/2, H/2); g.scale(z, z); g.translate(-W/2, -H/2);
  s.draw(t);
  return cv.toDataURL('image/png');
};
