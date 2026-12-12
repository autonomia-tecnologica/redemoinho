import test from "node:test";
import assert from "node:assert/strict";
import { planMove, planAll, cardTrack, MIN_PACKET, MAX_PACKET } from "../core/overhand.js";
import { rng } from "../core/rng.js";

const deck = (n) => Array.from({ length: n }, (_, i) => i);

test("um movimento é uma permutação: monte de baixo vai para cima ou para o meio", () => {
  const random = rng(7);
  for (let k = 0; k < 200; k += 1) {
    const plan = planMove(deck(52), random);
    assert.equal(plan.next.length, 52);
    assert.deepEqual([...plan.next].sort((a, b) => a - b), deck(52));
    assert.deepEqual(plan.packet, deck(52).slice(0, plan.size)); // o fundo, na mesma ordem
    assert.ok(plan.size >= MIN_PACKET && plan.size <= MAX_PACKET);
    assert.deepEqual(plan.next.slice(plan.pos, plan.pos + plan.size), plan.packet);
    assert.ok(plan.pos >= 1, "nunca devolve o monte ao fundo");
    assert.equal(plan.onTop, plan.pos === plan.rest.length);
  }
});

test("as duas formas acontecem: em cima e no meio", () => {
  const plans = planAll(52, 60, rng(3));
  assert.ok(plans.some((p) => p.onTop));
  assert.ok(plans.some((p) => !p.onTop));
});

test("é determinístico por seed e muda com outra seed", () => {
  const a = planAll(52, 10, rng(20261210)).map((p) => p.next.join());
  const b = planAll(52, 10, rng(20261210)).map((p) => p.next.join());
  const c = planAll(52, 10, rng(20261211)).map((p) => p.next.join());
  assert.deepEqual(a, b);
  assert.notDeepEqual(a, c);
});

test("cada carta tem um trilho coerente com a ordem antes e depois", () => {
  const plans = planAll(52, 10, rng(5));
  for (const plan of plans) {
    for (const card of deck(52)) {
      const track = cardTrack(plan, card);
      assert.equal(track.from, plan.before.indexOf(card));
      assert.equal(track.to, plan.next.indexOf(card));
      if (track.role === "packet") assert.ok(track.from < plan.size);
      else {
        assert.ok(track.closed >= 0 && track.closed < 52 - plan.size);
        // sem buraco no fundo depois de fechar; as de cima do ponto de entrada sobem `size`
        assert.equal(track.to, track.opens ? track.closed + plan.size : track.closed);
      }
    }
  }
});

test("dez movimentos misturam mal: muitos pares de vizinhas continuam vizinhas", () => {
  // o ponto da animação: é um exemplo RUIM. Conta, em dezenas de seeds, quantos pares de cartas que
  // eram vizinhas no começo ainda são vizinhas depois de 10 movimentos (acaso: ~2/52 = 4%).
  let kept = 0;
  let total = 0;
  for (let seed = 1; seed <= 60; seed += 1) {
    const plans = planAll(52, 10, rng(seed));
    const order = plans[plans.length - 1].next;
    const at = new Map(order.map((card, index) => [card, index]));
    for (let card = 0; card < 51; card += 1) {
      total += 1;
      if (Math.abs(at.get(card) - at.get(card + 1)) === 1) kept += 1;
    }
  }
  const fraction = kept / total;
  assert.ok(fraction > 0.25, `esperava bem mais que o acaso (4%), veio ${fraction.toFixed(3)}`);
});

import { poseAt, GEOMETRY, PHASE } from "../core/overhand.js";

test("pose: começa e termina empilhado, na ordem antes e depois", () => {
  const plans = planAll(52, 6, rng(9));
  for (const plan of plans) {
    for (const card of deck(52)) {
      const start = poseAt(plan, card, 0);
      const end = poseAt(plan, card, 1);
      assert.ok(Math.abs(start.z) < 1e-9 && Math.abs(end.z) < 1e-9, "cartas alinhadas nas pontas");
      const slot = (y) => Math.round(y / GEOMETRY.step + (GEOMETRY.total - 1) / 2) + 0;
      assert.equal(slot(start.y), plan.before.indexOf(card));
      assert.equal(slot(end.y), plan.next.indexOf(card));
    }
  }
});

test("pose: o monte sai de lado e as cartas nunca se atravessam", () => {
  const plans = planAll(52, 10, rng(20261210));
  for (const plan of plans) {
    let maxSide = 0;
    for (let k = 0; k <= 200; k += 1) {
      const local = k / 200;
      const poses = deck(52).map((card) => poseAt(plan, card, local));
      for (const p of poses) maxSide = Math.max(maxSide, Math.abs(p.z));
      // duas cartas cujas áreas se sobrepõem em z precisam estar a pelo menos uma espessura de y
      for (let i = 0; i < 52; i += 1) {
        for (let j = i + 1; j < 52; j += 1) {
          if (Math.abs(poses[i].z - poses[j].z) < GEOMETRY.footprintZ) {
            assert.ok(
              Math.abs(poses[i].y - poses[j].y) >= GEOMETRY.thickness * 0.999,
              `cartas ${i} e ${j} se atravessam em local=${local.toFixed(3)}`
            );
          }
        }
      }
    }
    assert.ok(maxSide >= GEOMETRY.sideZ - 1e-9, "o monte precisa sair da largura do baralho");
  }
  assert.ok(PHASE.inEnd < 1 && PHASE.travelEnd < PHASE.inStart);
});
