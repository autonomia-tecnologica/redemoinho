import test from 'node:test';
import assert from 'node:assert/strict';
import { validate } from '../core/validate.js';
import { createRunner } from '../core/beats.js';
import { T, PITCH } from '../core/layering.js';
import { CARD } from '../core/formations.js';

const TOL = 1e-6;
const mesa = (over = {}) => validate({
  v: 1, stage: 'table', seed: 20261211, cycle: 12,
  actors: { deck: { kind: 'deck', count: 52, tones: ['lavender', 'purple'], split: 26 } },
  home: { formation: 'home', anchor: [0.6, -0.4], rotY: 0.4 }, loop: 'perfect',
  beats: [
    { do: 'deal', to: { formation: 'scatter', clusters: 7 }, dur: 3.5, stagger: 'random' },
    { do: 'swirl', passes: 3, dur: 4.0 },
    { do: 'gather', to: 'home', dur: 3.0, stagger: 'rank' },
    { do: 'wait', dur: 1.5 }],
  ...over,
});
const mao = (over = {}) => validate({
  v: 1, seed: 77, cycle: 9, loop: 'continue',
  actors: { deck: { kind: 'deck', count: 52, tones: ['lavender', 'purple'], split: 26 } },
  home: { formation: 'home', anchor: [0, 0], rotY: 0 },
  beats: [
    { do: 'cut', dur: 3 }, { do: 'riffle', dur: 4 }, { do: 'wait', dur: 2 }],
  ...over,
});
const recipeOf = (v) => { assert.ok(v.ok, JSON.stringify(v.errors)); return v.recipe; };

// ---- OBB 3D: SAT em xz + intervalo de y [y, y+T]
function corners(s) {
  const c = Math.cos(s.rotY), si = Math.sin(s.rotY), a = CARD.w / 2, b = CARD.h / 2;
  return [[-a, -b], [a, -b], [a, b], [-a, b]].map(([u, v]) => [s.x + u * c + v * si, s.z - u * si + v * c]);
}
function overlapXZ(p, q) {
  const cp = corners(p), cq = corners(q);
  for (const poly of [cp, cq]) {
    for (let i = 0; i < 4; i++) {
      const [x1, z1] = poly[i], [x2, z2] = poly[(i + 1) % 4];
      const nx = z2 - z1, nz = x1 - x2;
      const pr = (cs) => { const d = cs.map(([x, z]) => x * nx + z * nz); return [Math.min(...d), Math.max(...d)]; };
      const [a0, a1] = pr(cp), [b0, b1] = pr(cq);
      if (a1 <= b0 + 1e-9 || b1 <= a0 + 1e-9) return false;
    }
  }
  return true;
}
function obb3dOverlap(p, q) {
  return overlapXZ(p, q) && p.y < q.y + T - 1e-9 && q.y < p.y + T - 1e-9;
}
function zfight(poses) {
  let n = 0;
  for (let i = 0; i < poses.length; i++) for (let j = i + 1; j < poses.length; j++) if (obb3dOverlap(poses[i], poses[j])) n++;
  return n;
}
function maxDiff(a, b, flips = true) {
  let m = 0;
  for (let i = 0; i < a.length; i++) {
    for (const k of ['x', 'y', 'z', 'rotY']) m = Math.max(m, Math.abs(a[i][k] - b[i][k]));
    if (flips) assert.equal(a[i].flip, b[i].flip, `flip slot ${i}`);
  }
  return m;
}

test('helper OBB 3D: detecta sobreposição e aceita PITCH', () => {
  const a = { x: 0, z: 0, rotY: 0, y: 0, flip: false };
  assert.ok(obb3dOverlap(a, { ...a, y: T / 2 }));
  assert.ok(!obb3dOverlap(a, { ...a, y: PITCH }));
  assert.ok(!obb3dOverlap(a, { ...a, x: 1 }));
});

test('interface: cycle, count, tones por slot, home', () => {
  const r = createRunner(recipeOf(mesa()));
  assert.equal(r.cycle, 12); assert.equal(r.count, 52);
  assert.equal(r.tones.length, 52);
  assert.equal(r.tones[0], 'lavender'); assert.equal(r.tones[25], 'lavender');
  assert.equal(r.tones[26], 'purple'); assert.equal(r.tones[51], 'purple');
  assert.equal(r.home().length, 52);
  assert.equal(r.sample(5, 0).length, 52);
});

test('perfect: loop fechado em 200 amostras (sample(0) == sample(cycle))', () => {
  const r = createRunner(recipeOf(mesa()));
  assert.ok(maxDiff(r.sample(0, 0), r.sample(r.cycle, 0)) < TOL);
  assert.ok(maxDiff(r.sample(0, 3), r.sample(r.cycle, 3)) < TOL);
  assert.ok(maxDiff(r.sample(r.cycle, 0), r.sample(0, 1)) < TOL);
  for (let i = 0; i < 200; i++) {
    const t = (i / 200) * r.cycle;
    assert.ok(maxDiff(r.sample(t, 0), r.sample(t, 7)) < TOL, `ciclos iguais em t=${t}`);
  }
  assert.ok(maxDiff(r.sample(0, 0), r.home()) < TOL, 'começa no home');
  assert.ok(maxDiff(r.sample(r.cycle, 0), r.home()) < TOL, 'termina no home (mesmo lugar/altura)');
});

test('home idêntico entre ciclos', () => {
  const r = createRunner(recipeOf(mesa()));
  const h = JSON.stringify(r.home());
  for (let k = 0; k < 4; k++) {
    r.sample(1, k);
    assert.equal(JSON.stringify(r.home()), h);
  }
  assert.equal(JSON.stringify(createRunner(recipeOf(mesa())).home()), h);
});

test('zfight 3D = 0 em 200 amostras (mesa, inclusive cartas em voo)', () => {
  const r = createRunner(recipeOf(mesa()));
  let maxLift = 0;
  for (let i = 0; i <= 200; i++) {
    const s = r.sample((i / 200) * r.cycle, 0);
    assert.equal(zfight(s), 0, `zfight em amostra ${i}`);
    s.forEach((c) => { maxLift = Math.max(maxLift, c.y); });
  }
  assert.ok(maxLift > 52 * PITCH + 0.05, 'houve cartas em voo');
});

test('zfight 3D = 0 com staggers none/random/rank em deal e gather', () => {
  for (const st of ['none', 'random', 'rank']) {
    const v = mesa({ beats: [
      { do: 'deal', to: { formation: 'scatter', clusters: 4 }, dur: 3.5, stagger: st },
      { do: 'swirl', passes: 2, dur: 4.0, stagger: st },
      { do: 'gather', to: 'home', dur: 3.0, stagger: st },
      { do: 'wait', dur: 1.5 }] });
    const r = createRunner(recipeOf(v));
    for (let i = 0; i <= 200; i++) assert.equal(zfight(r.sample((i / 200) * r.cycle, 0)), 0, `${st} amostra ${i}`);
  }
});

test('y: rank estável (>= yRank) e nunca abaixo do repouso', () => {
  const r = createRunner(recipeOf(mesa()));
  const rest = r.home().map((c) => c.y);
  for (let i = 0; i <= 100; i++) {
    r.sample((i / 100) * r.cycle, 0).forEach((c, s) => assert.ok(c.y >= rest[s] - 1e-12, `slot ${s}`));
  }
});

test('movimento contínuo (sem saltos) em 1200 amostras', () => {
  const r = createRunner(recipeOf(mesa()));
  let prev = r.sample(0, 0);
  for (let i = 1; i <= 1200; i++) {
    const cur = r.sample((i / 1200) * r.cycle, 0);
    assert.ok(maxDiff(prev, cur, false) < 0.2, `salto em ${i}`); // órbita do swirl é rápida, mas contínua
    cur.forEach((c, s) => assert.ok(Math.abs(c.y - prev[s].y) < 0.03, `salto de y em ${i}`));
    prev = cur;
  }
});

test('continue (mão): zfight 3D = 0 em 200 amostras por ciclo, ciclos 0..2', () => {
  const r = createRunner(recipeOf(mao()));
  for (let k = 0; k < 3; k++) {
    for (let i = 0; i <= 200; i++) {
      assert.equal(zfight(r.sample((i / 200) * r.cycle, k)), 0, `ciclo ${k} amostra ${i}`);
    }
  }
});

test('continue: fim do ciclo k == início do ciclo k+1 (pose e tom por slot)', () => {
  const r = createRunner(recipeOf(mao()));
  let changed = false;
  for (let k = 0; k < 6; k++) {
    const end = r.sample(r.cycle, k), start = r.sample(0, k + 1);
    assert.ok(maxDiff(end, start) < TOL, `continuidade ${k}->${k + 1}`);
    if (maxDiff(r.sample(0, k), start, false) > 1e-3) changed = true;
  }
  assert.ok(changed, 'a ordem muda entre ciclos');
  assert.deepEqual(r.tones, createRunner(recipeOf(mao())).tones);
});

test('continue: seekável (salto direto == cadeia) e determinístico', () => {
  const a = createRunner(recipeOf(mao())), b = createRunner(recipeOf(mao()));
  const direct = a.sample(4.2, 9);
  for (let k = 0; k <= 9; k++) b.sample(0, k);
  assert.ok(maxDiff(direct, b.sample(4.2, 9)) < TOL);
  const c = createRunner(recipeOf(mao({ seed: 78 })));
  assert.ok(maxDiff(a.sample(0, 3), c.sample(0, 3), false) > 1e-3, 'seed diferente muda a ordem');
});

test('determinismo por seed (mesa)', () => {
  const a = createRunner(recipeOf(mesa())), b = createRunner(recipeOf(mesa()));
  for (const t of [0.5, 2, 5.5, 9.1, 11.9]) assert.ok(maxDiff(a.sample(t, 0), b.sample(t, 0)) === 0);
  const c = createRunner(recipeOf(mesa({ seed: 1 })));
  assert.ok(maxDiff(a.sample(3, 0), c.sample(3, 0), false) > 1e-3);
});

test('mesa: split 26 e baralho esquadrado ao fim (52 cartas)', () => {
  const r = createRunner(recipeOf(mesa()));
  const e = r.sample(r.cycle, 0);
  e.forEach((c, i) => { assert.ok(Math.abs(c.x - 0.6) < 1e-9 && Math.abs(c.z + 0.4) < 1e-9); assert.ok(Math.abs(c.y - i * PITCH) < 1e-9); });
});
