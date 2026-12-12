// Preset genérico: carrega engine/scenes/<nome>.json, valida e roda via createRunner.
// Uso: stage.html?preset=recipe&recipe=table|hand  (ou lesson stage {preset:"recipe", recipe:"table"}).
// Erros de validação viram exceção: o painel "palco 3D falhou" do stage.js os mostra.
import { validate } from "../engine/core/validate.js";
import { createRunner } from "../engine/core/beats.js";
import { createCardPool, makeMat, makeHandShadow } from "../engine/render/cards.js";

const NAME_RE = /^[a-z0-9_-]+$/i;

// Câmeras só por shot nomeado (mundo = unidades da engine; sem drift: pose fixa).
const SHOTS = {
  "table-top": { fov: 34, pos: [0, 4.4, 0.35], target: [0, 0, 0], roll: 0 },
  "table-34": { fov: 42, pos: [0.56, 2.16, 2.36], target: [0, 0.05, 0], roll: 0 },
  "hand-side": { fov: 30, pos: [2.5, 0.6, 0.5], target: [0, 0.5, 0], roll: -0.31 },
  "deck-close": { fov: 34, pos: [0.7, 0.9, 1.0], target: [0, 0.3, 0], roll: 0 },
};
const SIDE = new Set(["hand-side"]); // sem mesa/tapete (como cards-hand)

async function recipeName() {
  const q = new URLSearchParams(window.location.search);
  if (q.get("recipe")) return q.get("recipe");
  try {
    const res = await fetch("/api/lesson", { cache: "no-store" });
    const data = res.ok ? await res.json() : null;
    const lesson = data && (data.lesson || data);
    const stage = lesson && Array.isArray(lesson.stages)
      ? lesson.stages.find((s) => s.id === q.get("stage")) : null;
    if (stage && stage.recipe) return stage.recipe;
  } catch (error) { /* usa o padrão */ }
  return "table";
}

function fail(name, result) {
  const lines = result.errors.map((e) => `  ${e.path || "(raiz)"}: ${e.msg}`);
  throw new Error(`receita "${name}" inválida:\n${lines.join("\n")}`);
}

const name = await recipeName();
if (!NAME_RE.test(name)) throw new Error(`nome de receita inválido: "${name}"`);
const response = await fetch(new URL(`../engine/scenes/${name}.json`, import.meta.url), { cache: "no-store" });
if (!response.ok) throw new Error(`receita "${name}" não encontrada (HTTP ${response.status})`);
const checked = validate(await response.json());
if (!checked.ok) fail(name, checked);
for (const w of checked.warnings) console.warn(`receita ${name}: ${w.path}: ${w.msg}`);
const recipe = checked.recipe;
const shot = SHOTS[recipe.camera.shot];
const side = SIDE.has(recipe.camera.shot);
const key = { t: 0, pos: shot.pos, target: shot.target, roll: shot.roll, fov: shot.fov };

export const usesCycle = true;
export const duration = recipe.cycle;
export const fadeAt = 1;
export const stageOptions = { ...shot, shadows: !side, table: !side, fog: false };
// Sem drift: todas as chaves iguais, câmera fica parada desde o 1º passe.
export const cameraKeys = [key, { ...key, t: 1 }];
export const hold = key;

// Janelas de swirl (s) dentro do ciclo, para a sombra da mão.
function swirlWindows(beats) {
  let at = 0;
  const out = [];
  for (const b of beats) {
    if (b.do === "swirl") out.push([at, at + b.dur, b.passes || 3]);
    at += b.dur;
  }
  return out;
}

export async function create(stage) {
  const actor = recipe.actors[Object.keys(recipe.actors)[0]];
  const runner = createRunner(recipe);
  const pool = await createCardPool(stage.scene, actor);
  const windows = swirlWindows(recipe.beats);
  if (!side) stage.scene.add(makeMat());
  const hand = side ? null : makeHandShadow(stage.scene);

  const norm = (poses) => poses.map((p) => ({
    x: p.x, y: p.y, z: p.z, rotY: p.rotY || 0, flip: Number(p.flip || 0),
  }));
  let last = norm(runner.home());

  function moveHand(local) {
    if (!hand) return;
    for (const [a, b, passes] of windows) {
      if (local >= a && local <= b) {
        const u = (local - a) / (b - a);
        const ang = 0.65 + u * Math.PI * 2 * passes * 0.8;
        const env = Math.min(1, u / 0.08, (1 - u) / 0.1);
        hand.place(Math.cos(ang) * 1.1, Math.sin(ang) * 0.6, Math.atan2(-Math.cos(ang) * 0.6, -Math.sin(ang) * 1.1), Math.max(0, env));
        return;
      }
    }
    hand.hide();
  }

  return {
    update({ cycle, local }) {
      last = norm(runner.sample(local, cycle));
      pool.applyPoses(last);
      moveHand(local);
    },
    getPoses: () => last.map((p) => ({ ...p })),
    home: () => norm(runner.home()),
    applyPoses(poses) {
      last = poses;
      pool.applyPoses(poses);
      if (hand) hand.hide();
    },
    dispose() {
      pool.dispose();
    },
  };
}
