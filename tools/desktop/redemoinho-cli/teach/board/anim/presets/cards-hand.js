import { makeCard } from "../stage3d.js";
import { cardFromTemplate, loadCardTemplate } from "../cardasset.js";
import { analyzeSide } from "../zfight.js";
import { planAll, poseAt } from "../engine/core/overhand.js";

/*
 * Embaralhar de mão, do jeito que muita gente faz no Brasil (parente do overhand shuffle): tira um
 * monte de tamanho aleatório do fundo do baralho e joga em cima ou no meio, e repete. É um exemplo
 * RUIM de propósito: dez movimentos ainda deixam as duas cores em faixas, porque a mistura é lenta.
 * A lógica (qual monte, onde cai) é pura e testada em engine/core/overhand.js.
 */

const DURATION = 30;
const MOVES = 10; // o número que o Rafael costuma fazer
const MAX_MOVES = 24;
const TOTAL = 52;
const HALF = 26;
const CARD_THICKNESS = 0.016;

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

  const moves = Math.max(
    1,
    Math.min(MAX_MOVES, Math.floor(Number(config.rounds || config.moves) || MOVES))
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

  const plans = planAll(TOTAL, moves, random);
  const wobble = plans.map(() => (random() - 0.5) * 0.05);

  function place(card, pose) {
    card.mesh.position.set(card.jx * 0.5, pose.y + card.jy, pose.z + card.jz * 0.5);
    card.mesh.rotation.set(card.jr * 0.2 + pose.tilt, 0, card.jr * 0.4);
  }

  function update(time) {
    const t = window.AnimKit.clamp(time);
    const scaled = t * moves;
    let move = Math.floor(scaled);
    if (move >= moves) move = moves - 1;
    const local = Math.min(1, scaled - move);
    const plan = plans[move];
    for (const card of cards) {
      place(card, poseAt(plan, card.index, local, wobble[move]));
    }
  }

  function lights(time) {
    const spin = time * moves * Math.PI * 2;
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
