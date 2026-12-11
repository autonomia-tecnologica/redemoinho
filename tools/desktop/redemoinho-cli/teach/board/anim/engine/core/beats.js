// Interpretador PURO de receitas validadas: receita -> poses por tempo.
// Sem three/DOM. Dono do eixo y é layering.js (aqui só se calcula a "lift" e se
// delega o y final a yRank/arcY/flightY).
//
// Modelo: cada carta é um slot estável (índice). A cada instante a carta tem um
// rank contínuo ρ (posição no empilhamento) e um lift >= 0 (voo). y = f(ρ, lift).
// Anti-atravessamento: se duas cartas podem se sobrepor em xz, a de maior ρ tem
// lift >= lift da de menor ρ (acoplamento contínuo por proximidade). Assim
// y_j - y_i >= PITCH > T sempre que há sobreposição, qualquer stagger.
//
// Loop 'perfect': todo ciclo é idêntico (ordem identidade, termina no home).
// Loop 'continue': cut/riffle reordenam o baralho; a ordem no fim do ciclo k é
// sorteada por rng(seed,k) a partir da ordem do início, e é a ordem inicial do
// ciclo k+1 (cadeia O(k), memorizada, seekável). Limitação: cut/riffle devem
// ocorrer com o baralho empilhado (como no home), não espalhado.
import { rng, subSeed } from './rng.js';
import { ease as EASES } from './ease.js';
import { formation, CARD } from './formations.js';
import { PITCH, yRank, arcY, flightY } from './layering.js';

const TAU = Math.PI * 2;
const SPREAD = 0.45;                 // fração do beat usada pelo stagger
const R0 = 0.45, R1 = 0.7;           // acoplamento: total abaixo de R0 (> diâmetro da carta), zero acima de R1
const PEAK = { deal: 0.14, gather: 0.14, swirl: 0.1, cut: 0.1, riffle: 0.1, settle: 0, wait: 0 };
const SEP = 0.45;                    // meia-distância dos pacotes em cut/riffle (2*SEP > R1)
const sstep = (x) => { x = x < 0 ? 0 : x > 1 ? 1 : x; return x * x * (3 - 2 * x); };
const clamp01 = (x) => (x < 0 ? 0 : x > 1 ? 1 : x);
const arcSin = (p) => (p <= 0 || p >= 1 ? 0 : Math.sin(Math.PI * p));

export function createRunner(recipe) {
  const actorName = Object.keys(recipe.actors)[0];
  const actor = recipe.actors[actorName];
  const n = actor.count;
  const seed = recipe.seed >>> 0;
  const cycle = recipe.cycle;
  const continuous = recipe.loop === 'continue';
  const beats = recipe.beats;

  // tons por slot (identidade da carta; constante)
  const toneNames = actor.tones && actor.tones.length ? actor.tones : ['lavender', 'purple'];
  const split = actor.split !== undefined ? actor.split : Math.floor(n / 2);
  const tones = Array.from({ length: n }, (_, c) => (c < split ? toneNames[0] : (toneNames[1] ?? toneNames[0])));

  const hm = recipe.home || {};
  const homeOpts = { anchor: hm.anchor || [0, 0], rotY: hm.rotY || 0 };
  const homeSlots = formation('home', n, homeOpts, seed);
  const dir = [Math.cos(homeOpts.rotY), -Math.sin(homeOpts.rotY)];

  const copyPos = (p) => p.map((s) => ({ x: s.x, z: s.z, rotY: s.rotY, flip: s.flip }));
  const identity = () => Array.from({ length: n }, (_, i) => i);
  const toRanks = (order) => { const r = new Array(n); order.forEach((c, i) => { r[c] = i; }); return r; };

  // ---------- planejamento de um ciclo ----------
  function reorderCut(order, r) {
    if (n < 2) return { order, sign: new Array(n).fill(0) };
    const lo = Math.max(1, Math.floor(n * 0.25)), hi = Math.min(n - 1, Math.ceil(n * 0.75));
    const m = lo + Math.floor(r() * (hi - lo + 1));
    const B = order.slice(0, m), A = order.slice(m);
    const sign = new Array(n).fill(0);
    A.forEach((c) => { sign[c] = 1; }); B.forEach((c) => { sign[c] = -1; });
    return { order: [...A, ...B], sign };
  }
  function reorderRiffle(order, r) {
    if (n < 2) return { order, sign: new Array(n).fill(0) };
    const h = Math.floor(n / 2);
    const B = order.slice(0, h), A = order.slice(h);
    const sign = new Array(n).fill(0);
    A.forEach((c) => { sign[c] = 1; }); B.forEach((c) => { sign[c] = -1; });
    let i = 0, j = 0; const out = [];
    while (i < A.length || j < B.length) {
      const ra = A.length - i, rb = B.length - j;
      if (r() * (ra + rb) < ra) out.push(A[i++]); else out.push(B[j++]);
    }
    return { order: out, sign };
  }
  function packetsOnly(order, kind) { // perfect: sem reordenar, só o gesto visual
    const h = kind === 'cut' ? Math.max(1, Math.floor(n * 0.5)) : Math.floor(n / 2);
    const sign = new Array(n).fill(0);
    order.forEach((c, i) => { sign[c] = n < 2 ? 0 : i >= h ? 1 : -1; });
    return { order, sign };
  }

  function delaysFor(beat, bi, kk, rhoTo) {
    const d = new Array(n).fill(0);
    const S = (beat.do === 'cut' || beat.do === 'riffle' || beat.do === 'wait' || beat.do === 'settle') ? 0 : SPREAD;
    if (beat.stagger === 'none' || S === 0) return { d, S: 0 };
    if (beat.stagger === 'random') {
      const r = rng(seed, 7919 + kk * 131 + bi);
      for (let c = 0; c < n; c++) d[c] = r() * S;
    } else { // rank: deal/swirl topo primeiro; gather base primeiro (pilha cresce)
      const den = Math.max(1, n - 1);
      for (let c = 0; c < n; c++) {
        d[c] = S * (beat.do === 'gather' ? rhoTo[c] : (n - 1 - rhoTo[c])) / den;
      }
    }
    return { d, S };
  }

  function buildCycle(k, start) {
    const kk = continuous ? k : 0;
    const rr = rng(seed, k);
    let pos = start.pos, order = start.order;
    const segs = [];
    let t = 0;
    beats.forEach((b, bi) => {
      const rhoFrom = toRanks(order);
      let to = pos, newOrder = order, sign = null;
      if (b.do === 'deal' || b.do === 'gather') {
        const f = b.to.formation;
        const slots = f === 'home' ? homeSlots
          : formation(f, n, f === 'scatter' ? { clusters: b.to.clusters || 5 } : {}, subSeed(seed, bi + 1));
        to = Array.from({ length: n }, (_, c) => slots[rhoFrom[c]]);
      } else if (b.do === 'settle') {
        to = Array.from({ length: n }, (_, c) => homeSlots[rhoFrom[c]]);
      } else if (b.do === 'cut' || b.do === 'riffle') {
        const res = !continuous ? packetsOnly(order, b.do)
          : (b.do === 'cut' ? reorderCut(order, rr) : reorderRiffle(order, rr));
        newOrder = res.order; sign = res.sign;
      }
      const rhoTo = toRanks(newOrder);
      const { d, S } = delaysFor(b, bi, kk, rhoTo);
      const t1 = bi === beats.length - 1 ? cycle : t + b.dur;
      const seg = {
        do: b.do, t0: t, t1, ease: EASES[b.ease] || EASES.inOut, passes: b.passes || 1,
        from: pos, to, rhoFrom, rhoTo, delay: d, S, sign,
        center: null,
      };
      if (b.do === 'swirl') {
        let cx = 0, cz = 0; pos.forEach((s) => { cx += s.x; cz += s.z; });
        seg.center = [cx / n, cz / n];
      }
      segs.push(seg);
      t = t1; pos = to; order = newOrder;
    });
    return { segs, end: { pos, order } };
  }

  // cadeia memorizada
  const startState = { pos: copyPos(homeSlots), order: identity() };
  const plans = [];
  function planOf(k) {
    if (!continuous) k = 0;
    if (!plans.length) { plans.push({ ...buildCycle(0, startState), start: startState }); }
    while (plans.length <= k) {
      const prev = plans[plans.length - 1];
      plans.push({ ...buildCycle(plans.length, prev.end), start: prev.end });
    }
    return plans[k];
  }

  // ---------- amostragem ----------
  function sample(local, cycleIndex = 0) {
    const k = Math.max(0, cycleIndex | 0);
    const { segs } = planOf(k);
    let seg = segs[segs.length - 1];
    local = Math.min(cycle, Math.max(0, local));
    for (const s of segs) { if (local < s.t1) { seg = s; break; } }
    const u = seg.t1 > seg.t0 ? clamp01((local - seg.t0) / (seg.t1 - seg.t0)) : 1;
    const out = new Array(n);
    const rho = new Float64Array(n), raw = new Float64Array(n);
    const peak = PEAK[seg.do] || 0;
    const sepU = seg.sign ? sstep(u / 0.3) * sstep((1 - u) / 0.3) : 0;
    const sU = seg.sign ? sstep((u - 0.3) / 0.4) : 0;
    const packet = seg.sign && continuous;

    for (let c = 0; c < n; c++) {
      const span = 1 - seg.S;
      const pl = seg.S > 0 ? clamp01((u - seg.delay[c]) / span) : u;
      const p = seg.ease(pl);
      const f = seg.from[c], g = seg.to[c];
      let x, z, rotY, flip;
      if (pl <= 0) { x = f.x; z = f.z; rotY = f.rotY; flip = f.flip; }
      else if (pl >= 1) { x = g.x; z = g.z; rotY = g.rotY; flip = g.flip; }
      else {
        x = f.x + (g.x - f.x) * p; z = f.z + (g.z - f.z) * p; rotY = f.rotY + (g.rotY - f.rotY) * p;
        flip = p >= 0.5 ? g.flip : f.flip;
      }
      let lift = 0;
      if (seg.do === 'swirl' && pl > 0 && pl < 1) {
        const th = TAU * seg.passes * p, cs = Math.cos(th), sn = Math.sin(th);
        const dx = f.x - seg.center[0], dz = f.z - seg.center[1];
        const ph = TAU * c / n + th, rad = 0.12 * Math.sin(Math.PI * pl);
        x = seg.center[0] + dx * cs - dz * sn + Math.cos(ph) * rad;
        z = seg.center[1] + dx * sn + dz * cs + Math.sin(ph) * rad;
        lift = peak * sstep(pl / 0.15) * sstep((1 - pl) / 0.15);
      } else if (seg.do === 'cut' || seg.do === 'riffle') {
        if (seg.sign[c] !== 0) { const o = seg.sign[c] * SEP * sepU; x += dir[0] * o; z += dir[1] * o; }
        lift = peak * arcSin(u);
      } else if (peak > 0) {
        lift = peak * arcSin(pl);
      }
      rho[c] = packet ? seg.rhoFrom[c] + (seg.rhoTo[c] - seg.rhoFrom[c]) * sU
        : (u >= 1 ? seg.rhoTo[c] : seg.rhoFrom[c]);
      raw[c] = lift;
      out[c] = { x, y: 0, z, rotY, flip };
    }
    if (!packet && u >= 1) for (let c = 0; c < n; c++) rho[c] = seg.rhoTo[c];

    // acoplamento de lift por rank (ordem crescente de ρ)
    const idx = identity().sort((a, b) => rho[a] - rho[b] || a - b);
    const lifts = new Float64Array(n);
    for (let ii = 0; ii < n; ii++) {
      const i = idx[ii];
      let L = raw[i];
      for (let jj = 0; jj < ii; jj++) {
        const j = idx[jj];
        const dx = out[i].x - out[j].x, dz = out[i].z - out[j].z;
        const dist = Math.sqrt(dx * dx + dz * dz);
        if (dist >= R1) continue;
        const w = dist <= R0 ? 1 : 1 - sstep((dist - R0) / (R1 - R0));
        const cand = w * (lifts[j] - (rho[i] - rho[j] - 1) * PITCH);
        if (cand > L) L = cand;
      }
      lifts[i] = L;
    }
    for (let c = 0; c < n; c++) {
      out[c].y = flightY(rho[c], arcY(rho[c], 0.5, lifts[c]));
    }
    return out;
  }

  function home() {
    return homeSlots.map((s, c) => ({ x: s.x, y: yRank(c), z: s.z, rotY: s.rotY, flip: s.flip }));
  }

  return { cycle, count: n, tones, home, sample, card: CARD };
}
