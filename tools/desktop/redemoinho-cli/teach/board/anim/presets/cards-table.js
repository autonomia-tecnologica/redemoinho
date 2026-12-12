import * as THREE from "../vendor/three.module.js";
import { CARD_BASE_THICKNESS, makeCard } from "../stage3d.js";
import { cardFromTemplate, loadCardTemplate } from "../cardasset.js";
import { analyzeFlat } from "../zfight.js";

/*
 * Cards on the table.
 *
 * The actor plays one round of a card trick, then hard-resets inside the fade:
 *   0.01-0.35  the deck throws every card onto the table, scattered in clumps.
 *   0.36-0.70  a soft hand shadow sweeps circles over them; cards swap places.
 *   0.70-0.93  the cards slide together and rise into a single block.
 *   0.93-1.00  fade to black, loop starts over.
 *
 * Cards stay flat and each one owns a unique height rank, so overlapping
 * cards are never coplanar and the z-fight check stays at zero.
 */

const DURATION = 12;
const TOTAL = 52;
const HALF = 26;
const CARD_THICKNESS = 0.006;
const CARD_LIFT = 0.0012;
const TABLE_Y = 0.0038;
const STACK_BASE = 0.0038;
const STACK = { x: 0.05, z: 0.5, rotY: 0.28 + Math.PI };
const SOURCE = { x: 1.95, z: -1.9, rotY: 0.6 };

const FLIGHT_FIRST = 0.012;
const FLIGHT_SPREAD = 0.245;
const FLIGHT_TIME = 0.085;

const RUB_START = 0.36;
const RUB_END = 0.7;
const WAVE_FIRST = 0.372;
const WAVE_GAP = 0.095;
const WAVE_TIME = 0.09;
const WAVE_COUNT = 3;

const GATHER_START = 0.7;
const GATHER_STAGGER = 0.0016;
const GATHER_SLIDE = 0.12;
const LIFT_START = 0.8;
const LIFT_END = 0.915;

const HAND_ARM = { x: 1.15, z: 0.85 };
const HAND_CENTER = { x: 0.1, z: 0.45 };
const HAND_REACH = 1.15;
const HAND_PUSH = 0.3;

export const duration = DURATION;
export const fadeAt = 0.93;
export const stageOptions = {
  fov: 42,
  position: [1.4, 5.4, 5.9],
  target: [0, 0.12, 0.45],
  roll: 0,
  shadows: true,
  table: true,
  fog: false,
};
export const cameraKeys = [
  { t: 0.0, pos: [1.4, 5.4, 5.9], target: [0, 0.12, 0.45], roll: 0, fov: 42 },
  { t: 0.35, pos: [0.7, 5.2, 5.8], target: [0, 0.12, 0.5], roll: 0, fov: 41 },
  { t: 0.7, pos: [-0.7, 4.8, 5.3], target: [0, 0.14, 0.5], roll: 0, fov: 41 },
  { t: 0.93, pos: [-0.5, 4.5, 5.1], target: [0, 0.18, 0.5], roll: 0, fov: 41 },
];
export const hold = cameraKeys[cameraKeys.length - 1];

const TAU = Math.PI * 2;

function clamp01(value) {
  return Math.max(0, Math.min(1, value));
}

function ease(value) {
  const t = clamp01(value);
  return t * t * (3 - 2 * t);
}

function shuffle(random, count) {
  const order = Array.from({ length: count }, (_, index) => index);
  for (let i = order.length - 1; i > 0; i -= 1) {
    const j = Math.floor(random() * (i + 1));
    [order[i], order[j]] = [order[j], order[i]];
  }
  return order;
}

function handTexture() {
  const canvas = document.createElement("canvas");
  canvas.width = 256;
  canvas.height = 160;
  const ctx = canvas.getContext("2d");

  function blob(cx, cy, rx, ry, stops) {
    ctx.save();
    ctx.translate(cx, cy);
    ctx.scale(rx, ry);
    const gradient = ctx.createRadialGradient(0, 0, 0.02, 0, 0, 1);
    for (const [stop, color] of stops) gradient.addColorStop(stop, color);
    ctx.fillStyle = gradient;
    ctx.beginPath();
    ctx.arc(0, 0, 1, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  }

  // Palm leads the sweep, wrist trails behind it.
  for (const [cx, cy, rx, ry] of [
    [150, 80, 84, 62],
    [62, 86, 56, 40],
  ]) {
    blob(cx, cy, rx, ry, [
      [0, "rgba(168, 85, 247, 0.1)"],
      [0.62, "rgba(168, 85, 247, 0.1)"],
      [1, "rgba(168, 85, 247, 0)"],
    ]);
  }
  for (const [cx, cy, rx, ry] of [
    [150, 80, 70, 50],
    [62, 86, 46, 31],
  ]) {
    blob(cx, cy, rx, ry, [
      [0, "rgba(12, 8, 28, 0.45)"],
      [0.5, "rgba(12, 8, 28, 0.36)"],
      [0.8, "rgba(12, 8, 28, 0.15)"],
      [1, "rgba(12, 8, 28, 0)"],
    ]);
  }

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

function matTexture() {
  const size = 1024;
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");
  const inset = 12;
  const radius = 150;

  ctx.beginPath();
  ctx.roundRect(inset, inset, size - inset * 2, size - inset * 2, radius);
  ctx.fillStyle = "#2A2045";
  ctx.fill();
  ctx.lineWidth = 8;
  ctx.strokeStyle = "#3B2D63";
  ctx.stroke();

  ctx.save();
  ctx.clip();
  const pool = ctx.createRadialGradient(
    size / 2,
    size / 2,
    size * 0.04,
    size / 2,
    size / 2,
    size * 0.62
  );
  pool.addColorStop(0, "rgba(86, 58, 130, 0.4)");
  pool.addColorStop(0.55, "rgba(56, 35, 92, 0.2)");
  pool.addColorStop(1, "rgba(18, 10, 33, 0)");
  ctx.fillStyle = pool;
  ctx.fillRect(0, 0, size, size);
  ctx.restore();

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 4;
  return texture;
}

function makeMat() {
  const mesh = new THREE.Mesh(
    new THREE.PlaneGeometry(6.8, 5.6),
    new THREE.MeshLambertMaterial({
      map: matTexture(),
      alphaTest: 0.5,
    })
  );
  mesh.rotation.x = -Math.PI / 2;
  mesh.position.set(0, 0.0008, 0.45);
  mesh.receiveShadow = true;
  mesh.castShadow = false;
  return mesh;
}

function makeHand() {
  const mesh = new THREE.Mesh(
    new THREE.PlaneGeometry(1, 1),
    new THREE.MeshBasicMaterial({
      map: handTexture(),
      transparent: true,
      depthWrite: false,
      opacity: 0,
    })
  );
  mesh.rotation.set(-Math.PI / 2, 0, 0);
  mesh.scale.set(2.0, 1.25, 1);
  mesh.position.y = 0.1;
  mesh.renderOrder = 4;
  mesh.visible = false;
  return mesh;
}

export async function create(stage, config = {}) {
  const random = window.AnimKit.rng(config.seed || 20261210);
  let template = null;
  try {
    template = await loadCardTemplate(config.asset || "./shared/card.glb");
  } catch (error) {
    template = null;
  }
  const make = (tone, thickness) =>
    template
      ? cardFromTemplate(template, tone, thickness)
      : makeCard(tone, thickness);

  const launchOrder = shuffle(random, TOTAL);
  const heightOrder = shuffle(random, TOTAL);

  // Landing slots: a handful of irregular clumps, like cards tossed on a table.
  const clusterCount = 7;
  const clusters = [];
  const clusterPhase = random() * TAU;
  for (let k = 0; k < clusterCount; k += 1) {
    const angle = clusterPhase + (k / clusterCount) * TAU + (random() - 0.5) * 0.4;
    const radius = 0.35 + random() * 1.5;
    clusters.push({
      x: Math.cos(angle) * radius * 1.15,
      z: STACK.z + Math.sin(angle) * radius * 0.9,
      rotY: random() * TAU,
      phase: random() * TAU,
    });
  }

  const slots = [];
  for (let k = 0; k < clusterCount; k += 1) {
    const perCluster = Math.ceil((TOTAL - k) / clusterCount);
    for (let i = 0; i < perCluster; i += 1) {
      const cluster = clusters[k];
      const angle = cluster.phase + i * 2.39996;
      const radius = 0.05 + 0.5 * Math.sqrt((i + 0.5) / perCluster);
      slots.push({
        x: cluster.x + Math.cos(angle) * radius,
        z: cluster.z + Math.sin(angle) * radius * 0.92,
        rotY: cluster.rotY + (random() - 0.5) * 0.9,
      });
    }
  }

  const cards = [];
  for (let index = 0; index < TOTAL; index += 1) {
    const side = index < HALF ? 0 : 1;
    const mesh = make(side === 0 ? "lavender" : "purple", CARD_THICKNESS);
    mesh.visible = false;
    mesh.traverse((object) => {
      if (object.isMesh) object.receiveShadow = false;
    });
    stage.scene.add(mesh);

    const heightRank = heightOrder.indexOf(index);
    const launchRank = launchOrder.indexOf(index);
    cards.push({
      index,
      mesh,
      heightRank,
      lift: heightRank * CARD_LIFT,
      slot: index,
      startSlot: index,
      launchAt: FLIGHT_FIRST + (launchRank / TOTAL) * FLIGHT_SPREAD,
      moves: [],
      stackX: STACK.x + (random() - 0.5) * 0.006,
      stackZ: STACK.z + (random() - 0.5) * 0.006,
      stackRot: STACK.rotY + (random() - 0.5) * 0.014,
    });
  }

  // Three passes of pairwise swaps: every card trades places with a neighbour
  // and arcs around it, so the pile visibly mixes itself.
  const waveArcs = [];
  for (let k = 0; k < WAVE_COUNT; k += 1) {
    waveArcs.push(new Array(TOTAL / 2).fill(0).map(() => 0.1 + random() * 0.2));
  }
  for (let wave = 0; wave < WAVE_COUNT; wave += 1) {
    const order = shuffle(random, TOTAL);
    for (let i = 0; i < order.length; i += 2) {
      const a = cards[order[i]];
      const b = cards[order[i + 1]];
      const start = WAVE_FIRST + wave * WAVE_GAP;
      const arc = waveArcs[wave][i / 2];
      const spin = 1.1 + random() * 1.2;
      a.moves.push({
        start,
        dur: WAVE_TIME,
        from: a.slot,
        to: b.slot,
        dir: 1,
        arc,
        spin,
      });
      b.moves.push({
        start,
        dur: WAVE_TIME,
        from: b.slot,
        to: a.slot,
        dir: -1,
        arc,
        spin,
      });
      const swap = a.slot;
      a.slot = b.slot;
      b.slot = swap;
    }
  }

  const deck = make("lavender", CARD_BASE_THICKNESS);
  deck.position.set(SOURCE.x, 0.0008 + (TOTAL * CARD_THICKNESS) / 2, SOURCE.z);
  deck.rotation.y = SOURCE.rotY;
  deck.traverse((object) => {
    if (object.isMesh) object.receiveShadow = false;
  });
  stage.scene.add(deck);

  stage.scene.add(makeMat());

  const hand = makeHand();
  stage.scene.add(hand);

  // A soft pool of light over the play area, so the table reads as a surface
  // and the cards cast visible shadows on it.
  const pool = new THREE.PointLight(0xd6c8ff, 18, 9, 2);
  pool.position.set(0.1, 3.4, 0.5);
  stage.scene.add(pool);

  function slotPose(index) {
    return slots[index];
  }

  function mixPose(card, time) {
    if (time <= RUB_START) return slotPose(card.startSlot);
    let current = card.startSlot;
    for (const move of card.moves) {
      const end = move.start + move.dur;
      if (time >= end) {
        current = move.to;
        continue;
      }
      if (time <= move.start) break;
      const u = ease((time - move.start) / move.dur);
      const a = slotPose(move.from);
      const b = slotPose(move.to);
      const dx = b.x - a.x;
      const dz = b.z - a.z;
      const length = Math.hypot(dx, dz) || 1;
      const bow = Math.sin(Math.PI * u) * move.arc * move.dir;
      return {
        x: a.x + dx * u + (-dz / length) * bow,
        z: a.z + dz * u + (dx / length) * bow,
        rotY: a.rotY + (b.rotY - a.rotY) * u + Math.sin(Math.PI * u) * move.spin,
      };
    }
    return slotPose(current);
  }

  function handPose(time) {
    if (time < RUB_START || time > RUB_END) return null;
    const u = (time - RUB_START) / (RUB_END - RUB_START);
    const angle = 0.65 + u * TAU * 2.3;
    const wobble = 1 + Math.sin(u * TAU * 1.7) * 0.08;
    const x = HAND_CENTER.x + Math.cos(angle) * HAND_ARM.x * wobble;
    const z = HAND_CENTER.z + Math.sin(angle) * HAND_ARM.z * wobble;
    const tx = -Math.sin(angle) * HAND_ARM.x;
    const tz = Math.cos(angle) * HAND_ARM.z;
    const envelope =
      ease((time - RUB_START) / 0.03) * ease((RUB_END - time) / 0.04);
    return {
      x,
      z,
      angle: Math.atan2(-tz, tx),
      envelope,
    };
  }

  function update(time) {
    const handNow = handPose(time);
    if (handNow) {
      hand.visible = true;
      hand.material.opacity = handNow.envelope;
      hand.position.set(handNow.x, 0.1, handNow.z);
      hand.rotation.set(-Math.PI / 2, 0, handNow.angle - Math.PI / 2);
      hand.scale.set(2.0, 1.25, 1);
    } else {
      hand.visible = false;
      hand.material.opacity = 0;
    }

    let launched = 0;
    const lift = ease((time - LIFT_START) / (LIFT_END - LIFT_START));

    for (const card of cards) {
      const mesh = card.mesh;
      if (time < card.launchAt) {
        mesh.visible = false;
        continue;
      }
      launched += 1;
      mesh.visible = true;

      const flight = clamp01((time - card.launchAt) / FLIGHT_TIME);
      const slot = slotPose(card.startSlot);
      const baseY = TABLE_Y + card.lift;

      if (flight < 1) {
        const u = 1 - Math.pow(1 - flight, 3);
        const hop = 0.16 + card.lift * 2.4;
        mesh.position.set(
          SOURCE.x + (slot.x - SOURCE.x) * u,
          baseY + Math.sin(Math.PI * flight) * hop,
          SOURCE.z + (slot.z - SOURCE.z) * u
        );
        mesh.rotation.set(
          0,
          SOURCE.rotY +
            (slot.rotY - SOURCE.rotY) * u +
            Math.sin(Math.PI * flight) * 0.8,
          Math.sin(Math.PI * flight) * 0.35
        );
        continue;
      }

      const mixed = mixPose(card, time);
      let x = mixed.x;
      let z = mixed.z;
      let rotY = mixed.rotY;

      if (handNow && handNow.envelope > 0) {
        const dx = x - handNow.x;
        const dz = z - handNow.z;
        const distance = Math.hypot(dx, dz);
        if (distance < HAND_REACH) {
          const falloff = 1 - distance / HAND_REACH;
          const push = HAND_PUSH * falloff * falloff * handNow.envelope;
          const norm = distance > 0.0001 ? distance : 0.0001;
          x += (dx / norm) * push;
          z += (dz / norm) * push;
          rotY += falloff * handNow.envelope * 0.22;
        }
      }

      if (time >= GATHER_START) {
        const start = GATHER_START + card.heightRank * GATHER_STAGGER;
        const gather = ease((time - start) / GATHER_SLIDE);
        x += (card.stackX - x) * gather;
        z += (card.stackZ - z) * gather;
        rotY += (card.stackRot - rotY) * gather;
      }

      const stackY =
        STACK_BASE + card.heightRank * CARD_THICKNESS * 1.25;
      const y = baseY + (stackY - baseY) * lift;
      mesh.position.set(x, y, z);
      mesh.rotation.set(0, rotY, 0);
    }

    const remaining = TOTAL - launched;
    const deckHeight = remaining * CARD_THICKNESS;
    deck.visible = remaining > 0;
    deck.scale.y = Math.max(0.0001, deckHeight / CARD_BASE_THICKNESS);
    deck.position.y = 0.0008 + deckHeight / 2;
  }

  function lights(time) {
    stage.lights.key.intensity = 1.3;
    stage.lights.key.position.set(
      3.6 + Math.sin(time * TAU) * 0.5,
      6,
      4.8 + Math.cos(time * TAU) * 0.4
    );
    stage.lights.rim.intensity = 0.4;
    stage.lights.fill.position.set(
      Math.sin(time * TAU + 1.2) * 0.7,
      3,
      4.2 + Math.cos(time * TAU + 1.2) * 0.4
    );
  }

  function zfight(time) {
    const flat = [];
    for (const card of cards) {
      if (time < card.launchAt + FLIGHT_TIME) continue;
      const mesh = card.mesh;
      flat.push({
        x: mesh.position.x,
        z: mesh.position.z,
        y: mesh.position.y + CARD_THICKNESS / 2,
        rotY: mesh.rotation.y,
        halfW: 0.315,
        halfD: 0.44,
      });
    }
    return analyzeFlat(flat, 0.0005);
  }

  return { update, lights, zfight };
}
