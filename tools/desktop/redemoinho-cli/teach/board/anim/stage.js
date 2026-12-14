/*
 * Palco 3D: tempo infinito, soft reset e hard reset.
 *
 * Nenhuma animação para: o tempo absoluto t (segundos) só avança (fora do
 * Espaço/pause) e cada ciclo recomeça em local=0 sem fade nem corte de fade.
 *
 * Contrato do ator (retorno de preset.create(stage, config)):
 *   update(arg)   obrigatório. arg = { t, cycle, local } (segundos) se o preset
 *                 exporta `usesCycle = true`; senão (presets legados) arg é o
 *                 tempo normalizado local/duration em [0,1).
 *   lights(arg), zfight(arg)   opcionais, mesmo arg.
 *   getPoses()    opcional. Devolve as poses atuais (números/arrays/objetos).
 *   home()        opcional. Devolve a formação limpa "home" (mesma forma).
 *   applyPoses(p) opcional. Aplica poses na cena.
 *   dispose()     opcional. Libera o que o palco não alcança (o palco já
 *                 descarta geometrias, materiais e texturas dos objetos que o
 *                 ator adicionou à cena).
 * Soft reset exige getPoses+home+applyPoses; sem eles cai em hardReset curto.
 *
 * URL: ?t=<0..1> congela normalizado (legado); ?ts=<segundos> congela em
 * segundos absolutos.
 */
import * as THREE from "three";
import { createStage, loadBrand } from "./stage3d.js";
import { createDirector } from "./director.js";
import { loadGLTF } from "./gltf.js";
import { createPhaseMachine, cycleOf, settle } from "./engine/core/loop.js";

const params = new URLSearchParams(window.location.search);
const stageId = params.get("stage") || "";
const requestedPreset = params.get("preset") || "";
const fade = document.getElementById("fade");
const zfightDebug = params.has("zfight");
let zfightOut = null;

if (zfightDebug) {
  zfightOut = document.createElement("div");
  zfightOut.style.cssText =
    "position:fixed;top:12px;left:12px;z-index:99;color:#c4b5fd;font:12px monospace;pointer-events:none";
  document.body.appendChild(zfightOut);
}

function reportZfight(time, report) {
  const data = { pairs: 0, ...report, t: time };
  window.__zfight = data;
  document.body.dataset.zfight = String(data.pairs);
  if (zfightOut) zfightOut.textContent = `z-fight ${data.pairs} · t ${time.toFixed(2)}`;
}


function disposeObject(root) {
  root.traverse((object) => {
    if (object.geometry && object.geometry.dispose) object.geometry.dispose();
    const materials = Array.isArray(object.material) ? object.material : [object.material];
    for (const material of materials) {
      if (!material) continue;
      for (const value of Object.values(material)) {
        if (value && value.isTexture) value.dispose();
      }
      if (material.dispose) material.dispose();
    }
  });
}

function frozenSeconds(duration) {
  const ts = params.get("ts");
  if (ts !== null && ts !== "" && Number.isFinite(Number(ts))) return Math.max(0, Number(ts));
  const normalized = window.AnimKit.freeze();
  return normalized === null ? null : normalized * duration;
}

async function activeLesson() {
  try {
    const response = await fetch("/api/lesson", { cache: "no-store" });
    if (!response.ok) return null;
    const data = await response.json();
    return data.lesson || data;
  } catch (error) {
    return null;
  }
}

async function runStage(preset, stage, makeActor) {
  const director = createDirector(stage, preset.cameraKeys, preset.duration, preset.hold);
  const duration = preset.duration || 10;
  const usesCycle = Boolean(preset.usesCycle);
  const frozen = frozenSeconds(duration);
  const machine = createPhaseMachine();
  const state = { actor: null, added: [], base: 0, cycleBase: 0, last: 0, cycle: 0, local: 0 };
  let poses0 = null;
  let home0 = null;
  let rebuilding = false;

  async function build() {
    const before = new Set(stage.scene.children);
    state.actor = await makeActor();
    state.added = stage.scene.children.filter((child) => !before.has(child));
  }

  function teardown() {
    if (state.actor && state.actor.dispose) state.actor.dispose();
    for (const object of state.added) {
      stage.scene.remove(object);
      disposeObject(object);
    }
    state.actor = null;
    state.added = [];
  }

  async function rebuild() {
    if (rebuilding) return;
    rebuilding = true;
    teardown();
    director.restart();
    state.base = 0;
    state.cycleBase = 0;
    state.last = 0;
    await build();
    rebuilding = false;
    machine.rebuilt();
  }

  function argFor(t, cycle, local) {
    return usesCycle ? { t, cycle, local } : local / duration;
  }

  function softCapable(actor) {
    return Boolean(actor && actor.getPoses && actor.applyPoses && actor.home);
  }

  function hardReset({ fade = 0.35 } = {}) {
    return machine.hardReset(fade);
  }

  function softReset({ seconds = 1.2 } = {}) {
    if (!softCapable(state.actor)) return hardReset({ fade: 0.2 });
    poses0 = state.actor.getPoses();
    home0 = state.actor.home();
    return machine.softReset(seconds);
  }

  window.TeachStage = {
    orbit: (dx, dy) => director.orbit(dx, dy),
    pan: (dx, dy) => director.pan(dx, dy),
    togglePause: () => director.togglePause(),
    resetCamera: () => director.reset(),
    softReset,
    hardReset,
    restart: (options) => hardReset({ fade: 0, ...options }),
    state: () => ({ phase: machine.phase, cycle: state.cycle, local: state.local }),
  };

  function frame(now) {
    const dt = Math.max(0, (now - state.last) / 1000);
    state.last = now;
    const t = director.clock(now, frozen);

    for (const event of machine.tick(dt)) {
      if (event === "rebuild") rebuild();
      if (event === "settleEnd" && state.actor) {
        state.actor.applyPoses(settle(poses0, home0, 1));
        state.base = t;
        state.cycleBase = state.cycle + 1;
      }
    }

    const actor = state.actor;
    if (actor && machine.phase !== "rebuild") {
      const own = cycleOf(t - state.base, duration);
      const cycle = state.cycleBase + own.cycle;
      const local = own.local;
      state.cycle = cycle;
      state.local = local;
      const arg = argFor(t, cycle, local);
      if (machine.phase === "settling") {
        actor.applyPoses(settle(poses0, home0, machine.progress()));
      } else {
        actor.update(arg);
      }
      director.apply(t);
      if (actor.lights) actor.lights(arg);
      reportZfight(local / duration, actor.zfight ? actor.zfight(arg) : { pairs: 0 });
    } else {
      director.apply(t);
    }
    stage.render();
    fade.style.opacity = String(machine.fadeOpacity());
    requestAnimationFrame(frame);
  }

  await build();
  state.actor.update(argFor(0, 0, 0));
  stage.render();
  requestAnimationFrame((now) => {
    state.last = now;
    frame(now);
  });
}

async function runProcedural(preset, stageConfig, presetName) {
  const stage = createStage(preset.stageOptions || {});
  await runStage(preset, stage, () =>
    preset.create(stage, { ...stageConfig, preset: presetName })
  );
}

async function runClip(preset, stageConfig) {
  const stage = createStage(preset.stageOptions || {});
  const asset = stageConfig.asset;
  if (!asset) throw new Error("modo clip exige asset no stage");
  const duration = preset.duration || 10;
  await runStage(preset, stage, async () => {
    const gltf = await loadGLTF(asset);
    stage.scene.add(gltf.scene);
    const clip = gltf.animations[0];
    const mixer = clip ? new THREE.AnimationMixer(gltf.scene) : null;
    if (mixer) mixer.clipAction(clip).play();
    return {
      update(normalized) {
        const u = typeof normalized === "number" ? normalized : normalized.local / duration;
        if (mixer && clip) mixer.setTime((u * duration) % (clip.duration || duration));
      },
    };
  });
}

async function main() {
  const lesson = await activeLesson();
  const stageConfig =
    (lesson && Array.isArray(lesson.stages)
      ? lesson.stages.find((item) => item.id === stageId)
      : null) || {};
  const presetName = stageConfig.preset || requestedPreset;
  if (!presetName) throw new Error("preset não informado no stage nem no preset da URL");
  const preset = await import(`./presets/${presetName}.js`);
  const mode = stageConfig.mode || "procedural";

  await loadBrand();
  if (mode === "clip") await runClip(preset, stageConfig);
  else await runProcedural(preset, stageConfig, presetName);
}

main().catch((error) => {
  console.error(error);
  const panel = document.createElement("pre");
  panel.style.cssText =
    "position:fixed;inset:0;z-index:99;color:#fff;background:#0b0714;padding:24px;font:13px monospace;white-space:pre-wrap";
  panel.textContent = `palco 3D falhou\n\n${error.stack || error}`;
  document.body.appendChild(panel);
});
