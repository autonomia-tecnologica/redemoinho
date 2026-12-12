import test from "node:test";
import assert from "node:assert/strict";
import { cycleOf, settle, createPhaseMachine } from "../core/loop.js";

test("cycleOf", () => {
  assert.deepEqual(cycleOf(0, 10), { cycle: 0, local: 0 });
  assert.deepEqual(cycleOf(9.5, 10), { cycle: 0, local: 9.5 });
  assert.deepEqual(cycleOf(10, 10), { cycle: 1, local: 0 });
  assert.equal(cycleOf(25, 10).cycle, 2);
  assert.equal(cycleOf(25, 10).local, 5);
  const c = cycleOf(1e6 + 0.3, 7);
  assert.ok(c.local >= 0 && c.local < 7);
});

test("settle: u=1 devolve home exato; u=0 devolve poses", () => {
  const poses = { a: [1, 2, 3], b: { x: 5 } };
  const home = { a: [0, 0.1, 0.30000000000000004], b: { x: -2 } };
  assert.deepEqual(settle(poses, home, 1), home);
  assert.notEqual(settle(poses, home, 1), home);
  assert.deepEqual(settle(poses, home, 0), poses);
  const mid = settle(poses, home, 0.5);
  assert.ok(mid.a[0] < 1 && mid.a[0] > 0);
  assert.deepEqual(settle([1, 2], [3, 4], 1.5), [3, 4]);
});

test("soft: playing -> settling -> playing", () => {
  const m = createPhaseMachine();
  assert.equal(m.phase, "playing");
  assert.ok(m.softReset(1));
  assert.equal(m.phase, "settling");
  assert.equal(m.softReset(1), false);
  assert.deepEqual(m.tick(0.5), []);
  assert.equal(m.phase, "settling");
  assert.deepEqual(m.tick(0.6), ["settleEnd"]);
  assert.equal(m.phase, "playing");
});

test("hard: playing -> fadingOut -> rebuild -> fadingIn -> playing", () => {
  const m = createPhaseMachine();
  assert.ok(m.hardReset(0.4));
  assert.equal(m.phase, "fadingOut");
  m.tick(0.2);
  assert.ok(m.fadeOpacity() > 0 && m.fadeOpacity() < 1);
  assert.deepEqual(m.tick(0.3), ["rebuild"]);
  assert.equal(m.phase, "rebuild");
  assert.deepEqual(m.tick(5), []);
  assert.equal(m.phase, "rebuild");
  assert.ok(m.rebuilt());
  assert.equal(m.phase, "fadingIn");
  assert.deepEqual(m.tick(0.5), ["playing"]);
  assert.equal(m.phase, "playing");
  assert.equal(m.fadeOpacity(), 0);
});

test("hard com fade 0 passa por rebuild sem demora", () => {
  const m = createPhaseMachine();
  m.hardReset(0);
  assert.deepEqual(m.tick(0), ["rebuild"]);
  m.rebuilt();
  assert.deepEqual(m.tick(0), ["playing"]);
});

test("nenhuma fase para: o tempo avança em todas as fases e tudo volta a playing", () => {
  const m = createPhaseMachine();
  let t = 0;
  const seen = new Set();
  const dt = 1 / 60;
  m.softReset(0.5);
  for (let i = 0; i < 600; i++) {
    const before = t;
    t += dt;
    assert.ok(t > before);
    seen.add(m.phase);
    for (const e of m.tick(dt)) if (e === "rebuild") m.rebuilt();
    if (i === 100) m.hardReset(0.3);
  }
  assert.equal(m.phase, "playing");
  for (const p of ["playing", "settling", "fadingOut", "fadingIn"]) assert.ok(seen.has(p), p);
});
