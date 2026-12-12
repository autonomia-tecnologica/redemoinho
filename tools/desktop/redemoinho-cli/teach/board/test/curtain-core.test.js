"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { createCurtain } = require("../curtain-core.js");

function rig() {
  let t = 0;
  const timers = [];
  const applies = [];
  const acks = [];
  const core = createCurtain({
    now: () => t,
    setTimer: (fn, ms) => { const h = { fn, at: t + ms, live: true }; timers.push(h); return h; },
    clearTimer: (h) => { h.live = false; },
    apply: (a) => applies.push(a),
    ack: (a) => acks.push(a),
  });
  const advance = (ms) => {
    const end = t + ms;
    for (;;) {
      const next = timers.filter((h) => h.live && h.at <= end).sort((a, b) => a.at - b.at)[0];
      if (!next) break;
      t = next.at; next.live = false; next.fn();
    }
    t = end;
  };
  return { core, applies, acks, advance };
}

const plain = { kind: "plain" };
const cmd = (seq, want, content = plain, extra = {}) =>
  ({ seq, want, content, close_ms: 250, open_ms: 350, ...extra });

test("snap inicial e ack", () => {
  const r = rig();
  r.core.command(cmd(1, "open"));
  assert.strictEqual(r.applies[0].move.ms, 0);
  r.advance(60);
  assert.deepStrictEqual(r.acks, [{ seq: 1, state: "open" }]);
  assert.strictEqual(r.core.phase, "open");
});

test("fecha, ack closed e abre", () => {
  const r = rig();
  r.core.command(cmd(1, "open")); r.advance(60);
  r.core.command(cmd(2, "closed"));
  assert.strictEqual(r.applies.at(-1).move.shape, "disc");
  r.advance(299);
  assert.strictEqual(r.acks.length, 1);
  r.advance(2);
  assert.deepStrictEqual(r.acks.at(-1), { seq: 2, state: "closed" });
  r.core.command(cmd(3, "open"));
  assert.strictEqual(r.applies.at(-1).move.shape, "hole");
  r.advance(500);
  assert.deepStrictEqual(r.acks.at(-1), { seq: 3, state: "open" });
});

test("reversao no meio sem salto", () => {
  const r = rig();
  r.core.command(cmd(1, "open")); r.advance(60);
  r.core.command(cmd(2, "closed"));
  r.advance(125); // metade
  r.core.command(cmd(3, "open"));
  const m = r.applies.at(-1).move;
  assert.strictEqual(m.shape, "disc");
  assert.ok(Math.abs(m.from - 0.5) < 1e-9, "parte do valor atual");
  assert.strictEqual(m.to, 0);
  assert.strictEqual(m.restart, false);
  assert.ok(Math.abs(m.ms - 175) < 1e-9, "duracao proporcional");
  r.advance(300);
  assert.deepStrictEqual(r.acks.map((a) => a.seq), [1, 3]); // seq 2 superado
  assert.strictEqual(r.acks.at(-1).state, "open");
});

test("seq antigo ignorado", () => {
  const r = rig();
  r.core.command(cmd(5, "open")); r.advance(60);
  const n = r.applies.length;
  r.core.command(cmd(4, "closed"));
  assert.strictEqual(r.applies.length, n);
  assert.strictEqual(r.core.phase, "open");
});

test("ack uma vez por seq e comando repetido idempotente", () => {
  const r = rig();
  r.core.command(cmd(1, "open")); r.advance(60);
  r.core.command(cmd(2, "closed"));
  const n = r.applies.length;
  r.core.command(cmd(2, "closed"));
  r.core.command(cmd(2, "closed"));
  assert.strictEqual(r.applies.length, n);
  r.advance(400);
  r.core.command(cmd(2, "closed"));
  r.advance(400);
  assert.strictEqual(r.acks.filter((a) => a.seq === 2).length, 1);
});

test("so content muda: nao fecha nem abre", () => {
  const r = rig();
  r.core.command(cmd(1, "open")); r.advance(60);
  r.core.command(cmd(2, "closed", { kind: "vignette", tag: "A" }));
  r.advance(400);
  const n = r.applies.length;
  r.core.command(cmd(3, "closed", { kind: "vignette", tag: "B" }));
  const a = r.applies.at(-1);
  assert.strictEqual(r.applies.length, n + 1);
  assert.strictEqual(a.move, null);
  assert.strictEqual(a.content.tag, "B");
  assert.deepStrictEqual(r.acks.at(-1), { seq: 3, state: "closed" });
  assert.strictEqual(r.core.phase, "closed");
});

test("abrir com content vignette usa fade e open_ms recebido", () => {
  const r = rig();
  r.core.command(cmd(1, "closed")); r.advance(60);
  r.core.command(cmd(2, "open", { kind: "vignette", tag: "A" }, { open_ms: 600 }));
  const m = r.applies.at(-1).move;
  assert.strictEqual(m.shape, "fade");
  assert.strictEqual(m.ms, 600);
});

test("transitionEnd cedo demais e ignorado", () => {
  const r = rig();
  r.core.command(cmd(1, "open")); r.advance(60);
  r.core.command(cmd(2, "closed"));
  r.advance(10);
  r.core.transitionEnd();
  assert.strictEqual(r.core.phase, "closing");
  r.advance(240);
  r.core.transitionEnd();
  assert.strictEqual(r.core.phase, "closed");
  assert.strictEqual(r.acks.filter((a) => a.seq === 2).length, 1);
});
