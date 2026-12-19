"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { createQueue } = require("../queue.js");

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

test("o estado mais novo vence e so ele e confirmado", async () => {
  const painted = [];
  const acked = [];
  let release;
  const first = new Promise((resolve) => { release = resolve; });
  const queue = createQueue({
    paintTimeoutMs: 1000,
    paint: async (state) => {
      painted.push(state.version);
      if (state.version === 1) await first;
    },
    ack: (state) => { acked.push(state.version); },
  });
  const one = queue.offer({ version: 1 }, false);
  await sleep(0);
  const two = queue.offer({ version: 2 }, false);
  const three = queue.offer({ version: 3 }, false);
  release();
  await Promise.all([one, two, three]);
  assert.deepStrictEqual(painted, [1, 3]); // 2 nunca foi pintado
  assert.deepStrictEqual(acked, [3]);
});

test("pintura que estoura o prazo nao e confirmada", async () => {
  const acked = [];
  const queue = createQueue({
    paintTimeoutMs: 20,
    paint: () => new Promise(() => {}),
    ack: (state) => { acked.push(state.version); },
  });
  await queue.offer({ version: 1 }, false);
  await sleep(30);
  assert.deepStrictEqual(acked, []);
});

test("erro de pintura nao confirma e nao trava a fila", async () => {
  const acked = [];
  let calls = 0;
  const queue = createQueue({
    paintTimeoutMs: 1000,
    paint: async () => {
      calls += 1;
      if (calls === 1) throw new Error("media");
    },
    ack: (state) => { acked.push(state.version); },
  });
  await queue.offer({ version: 1 }, false);
  assert.deepStrictEqual(acked, []);
  await queue.offer({ version: 2 }, false);
  assert.deepStrictEqual(acked, [2]);
});

test("estado repetido nao e confirmado de novo", async () => {
  const acked = [];
  const queue = createQueue({
    paintTimeoutMs: 1000,
    paint: async () => {},
    ack: (state) => { acked.push(state.version); },
  });
  await queue.offer({ version: 1 }, false);
  await queue.offer({ version: 1 }, false);
  assert.deepStrictEqual(acked, [1]);
});
