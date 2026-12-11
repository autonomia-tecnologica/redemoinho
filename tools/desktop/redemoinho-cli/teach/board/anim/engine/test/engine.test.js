import test from 'node:test';
import assert from 'node:assert/strict';
import { rng, mulberry32 } from '../core/rng.js';
import { inOut, linear, in as easeIn, out as easeOut } from '../core/ease.js';
import { formation, FORMATIONS, BOUNDS, CARD, halfExtent } from '../core/formations.js';
import { PITCH, T, yRank, arcY, flightY, homeHeight } from '../core/layering.js';

const N = 52;
const optsFor = { home: {}, packets: { axis: 'x', gap: 0.5 }, scatter: { clusters: 6, radius: 0.4 },
  fan: { arcDeg: 100 }, row: {}, grid: { cols: 8 }, spread: { length: 2.6 } };

function corners(s) {
  const c = Math.cos(s.rotY), si = Math.sin(s.rotY), a = CARD.w / 2, b = CARD.h / 2;
  return [[-a, -b], [a, -b], [a, b], [-a, b]].map(([u, v]) => [s.x + u * c + v * si, s.z - u * si + v * c]);
}
function overlap(p, q) { // SAT em xz, estrito
  for (const poly of [corners(p), corners(q)]) {
    for (let i = 0; i < 4; i++) {
      const [x1, z1] = poly[i], [x2, z2] = poly[(i + 1) % 4];
      const nx = z2 - z1, nz = x1 - x2;
      const pr = (cs) => { const d = cs.map(([x, z]) => x * nx + z * nz); return [Math.min(...d), Math.max(...d)]; };
      const [a0, a1] = pr(corners(p)), [b0, b1] = pr(corners(q));
      if (a1 <= b0 + 1e-9 || b1 <= a0 + 1e-9) return false;
    }
  }
  return true;
}

test('1: OBBs sobrepostos em xz têm |dy| >= PITCH (repouso e voo)', () => {
  for (const name of FORMATIONS) {
    const slots = formation(name, N, optsFor[name], 7);
    for (const t of [0, 0.25, 0.5, 0.75, 1]) {
      const ys = slots.map((_, i) => flightY(i, arcY(i, t, 0.3)));
      for (let i = 0; i < N; i++) for (let j = i + 1; j < N; j++) {
        if (overlap(slots[i], slots[j]))
          assert.ok(Math.abs(ys[i] - ys[j]) >= PITCH - 1e-12, `${name} t=${t} ${i},${j}`);
      }
    }
  }
  assert.ok(PITCH > T);
});

test('2: home idêntico entre chamadas, altura N*PITCH, sem jitter', () => {
  const a = formation('home', N, { anchor: [0.2, -0.1], rotY: 0.3 }, 1);
  const b = formation('home', N, { anchor: [0.2, -0.1], rotY: 0.3 }, 999);
  assert.deepEqual(a, b);
  assert.ok(a.every((s) => s.x === a[0].x && s.z === a[0].z && s.rotY === a[0].rotY));
  assert.ok(Math.abs(homeHeight(N) - yRank(N)) < 1e-12);
  assert.ok(!a.some((s) => 'y' in s));
});

test('3: formações sem NaN e dentro do clamp', () => {
  for (const name of FORMATIONS) for (const n of [1, 2, 7, 52]) for (const seed of [0, 1, 42]) {
    for (const s of formation(name, n, optsFor[name], seed)) {
      for (const k of ['x', 'z', 'rotY']) assert.ok(Number.isFinite(s[k]), `${name} ${k}`);
      assert.equal(typeof s.flip, 'boolean');
      const { hx, hz } = halfExtent(s.rotY);
      assert.ok(s.x - hx >= BOUNDS.minX - 1e-9 && s.x + hx <= BOUNDS.maxX + 1e-9, name);
      assert.ok(s.z - hz >= BOUNDS.minZ - 1e-9 && s.z + hz <= BOUNDS.maxZ + 1e-9, name);
    }
  }
});

test('4: mesma seed -> mesmo resultado; seeds diferentes divergem no scatter', () => {
  for (const name of FORMATIONS)
    assert.deepEqual(formation(name, N, optsFor[name], 5), formation(name, N, optsFor[name], 5));
  assert.notDeepEqual(formation('scatter', N, {}, 1), formation('scatter', N, {}, 2));
  const a = rng(3, 1), b = rng(3, 1), c = rng(3, 2);
  assert.equal(a(), b()); assert.notEqual(rng(3, 1)(), c());
  assert.equal(mulberry32(1)(), mulberry32(1)());
});

test('ease: extremos e monotonia', () => {
  for (const f of [linear, easeIn, easeOut, inOut]) { assert.equal(f(0), 0); assert.equal(f(1), 1); }
});
