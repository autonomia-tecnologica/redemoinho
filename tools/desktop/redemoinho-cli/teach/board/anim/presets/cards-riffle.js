import { makeCard } from "../stage3d.js";
import { cardFromTemplate, loadCardTemplate } from "../cardasset.js";
import { analyzeSide } from "../zfight.js";

/*
 * Two hands riffle, form one pile, and that pile is cut in half again for the
 * next riffle. Every round turns the current deck order into a new one, so the
 * spectator sees a shuffle that keeps going instead of the same plan reset.
 */

const DURATION = 24;
const ROUND_COUNT = 3;
const MAX_ROUNDS = 6;
const TOTAL = 52;
const HALF = 26;
const CARD_THICKNESS = 0.016;
const STEP = 0.019;
const PACKET_Z = 0.75;
const UPPER_Y = 1.1;
const LOWER_Y = -1.1;

/* Round phases, normalized to one round. */
const RIFFLE_START = 0.06;
const RIFFLE_END = 0.6;
const SPLIT_START = 0.68;
const SPLIT_END = 0.91;

export const duration = DURATION;
export const fadeAt = 0.95;
export const stageOptions = {
  fov: 30,
  position: [5.6, 0.5, 1.1],
  target: [0, 0, 0],
  roll: -0.31,
  shadows: false,
};
export const cameraKeys = [
  { t: 0.0, pos: [5.9, 0.6, 1.35], target: [0, 0, 0], roll: -0.33, fov: 30 },
  { t: 0.35, pos: [5.6, 0.45, 1.2], target: [0, 0.02, 0], roll: -0.3, fov: 31 },
  { t: 0.7, pos: [4.9, 0.3, 1.5], target: [0, 0.04, 0], roll: -0.27, fov: 32 },
  { t: 0.95, pos: [5.5, 0.55, 1.2], target: [0, 0, 0], roll: -0.32, fov: 31 },
];
export const hold = cameraKeys[cameraKeys.length - 1];

function buildRound(order, random) {
  const lower = order.slice(0, HALF);
  const upper = order.slice(HALF, TOTAL);
  const stacks = { lower: lower.slice(), upper: upper.slice() };
  const slotOf = new Map();
  lower.forEach((index, slot) => slotOf.set(index, { side: "lower", slot }));
  upper.forEach((index, slot) => slotOf.set(index, { side: "upper", slot }));

  const blocks = [];
  let resultStart = 0;
  let side = random() < 0.5 ? "lower" : "upper";
  while (stacks.lower.length > 0 || stacks.upper.length > 0) {
    if (stacks[side].length === 0) side = side === "lower" ? "upper" : "lower";
    const count = Math.min(stacks[side].length, 3 + Math.floor(random() * 4));
    /* Pull from the inner face: lower from its top, upper from its bottom. */
    const taken =
      side === "lower"
        ? stacks.lower.splice(-count)
        : stacks.upper.splice(0, count);
    blocks.push({
      side,
      cards: taken,
      resultStart,
      jx: (random() - 0.5) * 0.05,
      jy: (random() - 0.5) * 0.04,
      jz: (random() - 0.5) * 0.05,
      angle: (random() - 0.5) * 0.05,
      start: 0,
      end: 0,
    });
    resultStart += count;
    if (stacks.lower.length === 0 && stacks.upper.length === 0) break;
    const other = side === "lower" ? "upper" : "lower";
    if (stacks[other].length > 0) side = other;
  }

  const span = RIFFLE_END - RIFFLE_START;
  const slotTime = span / (blocks.length - 1 + 0.85);
  const flight = slotTime * 0.85;
  blocks.forEach((block, index) => {
    block.start = RIFFLE_START + index * slotTime;
    block.end = block.start + flight;
  });

  const state = new Array(TOTAL);
  const resultOrder = [];
  for (const block of blocks) {
    block.cards.forEach((cardIndex, offset) => {
      const slot = slotOf.get(cardIndex);
      state[cardIndex] = {
        block,
        side: slot.side,
        slot: slot.slot,
        resultIndex: block.resultStart + offset,
      };
      resultOrder.push(cardIndex);
    });
  }

  return { state, resultOrder };
}

export async function create(stage, config = {}) {
  const random = window.AnimKit.rng(config.seed || 20261210);
  let template = null;
  try {
    template = await loadCardTemplate(config.asset || "./shared/card.glb");
  } catch (error) {
    template = null;
  }
  const make = (tone) =>
    template
      ? cardFromTemplate(template, tone, CARD_THICKNESS)
      : makeCard(tone, CARD_THICKNESS);

  const rounds = Math.max(
    1,
    Math.min(MAX_ROUNDS, Math.floor(Number(config.rounds) || ROUND_COUNT))
  );

  const cards = [];
  for (let index = 0; index < TOTAL; index += 1) {
    const mesh = make(index < HALF ? "purple" : "lavender");
    stage.scene.add(mesh);
    cards.push({
      index,
      mesh,
      jx: (random() - 0.5) * 0.01,
      jy: (random() - 0.5) * 0.0012,
      jz: (random() - 0.5) * 0.01,
      jr: (random() - 0.5) * 0.012,
    });
  }

  const roundPlans = [];
  let order = Array.from({ length: TOTAL }, (_, index) => index);
  for (let round = 0; round < rounds; round += 1) {
    const plan = buildRound(order, random);
    roundPlans.push(plan);
    order = plan.resultOrder;
  }

  function packetAt(card, side, slot) {
    return {
      x: card.jx * 0.35,
      y:
        (side === "upper" ? UPPER_Y : LOWER_Y) +
        (slot - (HALF - 1) / 2) * STEP +
        card.jy * 0.5,
      z: PACKET_Z + card.jz * 0.35,
    };
  }

  function mergedAt(card, resultIndex) {
    return {
      x: card.jx * 0.5,
      y: (resultIndex - (TOTAL - 1) / 2) * STEP + card.jy,
      z: card.jz * 0.5,
    };
  }

  function setPacket(card, side, slot) {
    const point = packetAt(card, side, slot);
    card.mesh.position.set(point.x, point.y, point.z);
    card.mesh.rotation.set(card.jr * 0.15, 0, card.jr * 0.35);
  }

  function setMerged(card, resultIndex) {
    const point = mergedAt(card, resultIndex);
    card.mesh.position.set(point.x, point.y, point.z);
    card.mesh.rotation.set(card.jr * 0.2, 0, card.jr * 0.4);
  }

  function setFlight(card, info, local) {
    const block = info.block;
    const p = window.AnimKit.ease(
      window.AnimKit.clamp((local - block.start) / (block.end - block.start))
    );
    const wave = Math.sin(Math.PI * p);
    const from = packetAt(card, info.side, info.slot);
    const to = mergedAt(card, info.resultIndex);
    const arc = info.side === "upper" ? 1 : -1;
    card.mesh.position.set(
      from.x + (to.x - from.x) * p + wave * (0.17 * arc + block.jx),
      from.y + (to.y - from.y) * p + wave * (-0.09 * arc + block.jy),
      from.z + (to.z - from.z) * p + wave * block.jz
    );
    card.mesh.rotation.set(wave * (0.07 * arc + block.angle), 0, card.jr * 0.3);
  }

  function setSplit(card, info, local) {
    const p = window.AnimKit.clamp(
      (local - SPLIT_START) / (SPLIT_END - SPLIT_START)
    );
    const lowerHalf = info.resultIndex < HALF;
    const rank = lowerHalf
      ? info.resultIndex
      : TOTAL - 1 - info.resultIndex;
    const delay = (rank / (HALF - 1)) * 0.1;
    const q = window.AnimKit.ease(
      window.AnimKit.clamp((p - delay) / (1 - delay))
    );
    const from = mergedAt(card, info.resultIndex);
    const target = lowerHalf ? "lower" : "upper";
    const slot = lowerHalf ? info.resultIndex : info.resultIndex - HALF;
    const to = packetAt(card, target, slot);
    const cut = Math.sin(Math.PI * window.AnimKit.clamp(p / 0.6, 0, 1));
    const direction = lowerHalf ? -1 : 1;
    card.mesh.position.set(
      from.x + (to.x - from.x) * q + cut * 0.11 * direction,
      from.y + (to.y - from.y) * q,
      from.z + (to.z - from.z) * q + cut * 0.04 * direction
    );
    card.mesh.rotation.set(card.jr * 0.15, 0, card.jr * 0.35);
  }

  function update(time) {
    const t = window.AnimKit.clamp(time);
    const scaled = t * rounds;
    let roundIndex = Math.floor(scaled);
    if (roundIndex >= rounds) roundIndex = rounds - 1;
    const local = Math.min(1, scaled - roundIndex);
    const plan = roundPlans[roundIndex];

    for (const card of cards) {
      const info = plan.state[card.index];
      if (local < info.block.start) {
        setPacket(card, info.side, info.slot);
        continue;
      }
      if (local < info.block.end) {
        setFlight(card, info, local);
        continue;
      }
      if (local < SPLIT_START) {
        setMerged(card, info.resultIndex);
        continue;
      }
      setSplit(card, info, local);
    }
  }

  function lights(time) {
    const spin = time * rounds * Math.PI * 2;
    stage.lights.rim.position.set(
      -5 + Math.sin(spin) * 1.6,
      2 + Math.cos(spin) * 0.8,
      -4
    );
    stage.lights.fill.position.set(Math.sin(spin + 1.2) * 1.4, 3, 4);
  }

  function zfight() {
    const faces = cards.map((card) => ({
      xFace: card.mesh.position.x + 0.315 * Math.cos(card.mesh.rotation.z),
      y: card.mesh.position.y,
      z: card.mesh.position.z,
      rotX: card.mesh.rotation.x,
      halfT: CARD_THICKNESS / 2,
      halfH: 0.44,
    }));
    return analyzeSide(faces, 0.0005);
  }

  return { update, lights, zfight };
}
