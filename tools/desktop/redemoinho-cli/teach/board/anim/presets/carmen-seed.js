import * as THREE from "../vendor/three.module.js";
import { theme } from "../theme.js";

/*
 * Semente no Carmenitas: semente A, semente B e A de novo. A mesma semente devolve a mesma
 * cidade inicial e os mesmos destinos.
 *
 * As listas saíram do código do próprio jogo, modo 1990, rodado no Godot com o pack de 30
 * cidades: Lcg32 → TravelGraph.build_1990 → sorteio da cidade inicial → vizinhos dela.
 * Se o gerador ou o pack mudarem lá, estes dados precisam ser tirados de novo.
 * Latitude e longitude são as das cidades reais, só para o globo.
 */

// No original a semente é o contador de ticks do BIOS desde a meia-noite (~18,2 por segundo):
// 1310868 é por volta das 20:00.
const RUNS = [
  {
    seed: 1310868,
    when: "relógio em ~20:00",
    start: ["Colombo", 6.93, 79.85],
    destinations: [["Cairo", 30.04, 31.24], ["Tokyo", 35.68, 139.69], ["Reykjavik", 64.15, -21.94]],
  },
  {
    seed: 1310869,
    when: "um tick depois (~0,05 s)",
    start: ["Port Moresby", -9.44, 147.18],
    destinations: [["Oslo", 59.91, 10.75], ["Buenos Aires", -34.6, -58.38], ["Rio de Janeiro", -22.91, -43.17]],
  },
];
const SEQUENCE = [0, 1, 0];
const SEGMENT = 9; // segundos por semente
const RADIUS = 1.5;

export const duration = SEQUENCE.length * SEGMENT;
export const stageOptions = { fov: 32, position: [0, 0, 7], target: [0, 0, 0], roll: 0 };
// O diretor interpola entre pontos: precisa de pelo menos dois, mesmo com a câmera parada.
export const cameraKeys = [
  { t: 0, pos: [0, 0, 7], target: [0, 0, 0], roll: 0, fov: 32 },
  { t: 1, pos: [0, 0, 7], target: [0, 0, 0], roll: 0, fov: 32 },
];
export const hold = cameraKeys[1];

const clamp = (value) => Math.min(1, Math.max(0, value));
const smooth = (value) => clamp(value) * clamp(value) * (3 - 2 * clamp(value));

function onSphere(lat, lon, radius = RADIUS) {
  const phi = THREE.MathUtils.degToRad(lat);
  const lambda = THREE.MathUtils.degToRad(lon);
  return new THREE.Vector3(
    radius * Math.cos(phi) * Math.sin(lambda),
    radius * Math.sin(phi),
    radius * Math.cos(phi) * Math.cos(lambda)
  );
}

/* Rotação do globo que traz a cidade para a frente, com o norte para cima. */
function facing(lat, lon) {
  const euler = new THREE.Euler(THREE.MathUtils.degToRad(lat), -THREE.MathUtils.degToRad(lon), 0, "XYZ");
  return new THREE.Quaternion().setFromEuler(euler);
}

function label(text, color) {
  const canvas = document.createElement("canvas");
  const ctx = canvas.getContext("2d");
  const font = "600 56px system-ui, sans-serif";
  ctx.font = font;
  canvas.width = Math.ceil(ctx.measureText(text).width) + 48;
  canvas.height = 88;
  ctx.font = font;
  ctx.fillStyle = theme.bg;
  ctx.beginPath();
  ctx.roundRect(0, 0, canvas.width, canvas.height, 24);
  ctx.fill();
  ctx.fillStyle = color;
  ctx.textBaseline = "middle";
  ctx.fillText(text, 24, 46);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: texture, transparent: true }));
  sprite.scale.set((canvas.width / canvas.height) * 0.22, 0.22, 1);
  return sprite;
}

function graticule() {
  const points = [];
  const add = (from, to) => points.push(onSphere(...from, RADIUS * 1.002), onSphere(...to, RADIUS * 1.002));
  for (let lat = -60; lat <= 60; lat += 30) {
    for (let lon = -180; lon < 180; lon += 5) add([lat, lon], [lat, lon + 5]);
  }
  for (let lon = -180; lon < 180; lon += 30) {
    for (let lat = -90; lat < 90; lat += 5) add([lat, lon], [lat + 5, lon]);
  }
  return new THREE.LineSegments(
    new THREE.BufferGeometry().setFromPoints(points),
    new THREE.LineBasicMaterial({ color: "#7C3AED", transparent: true, opacity: 0.55 })
  );
}

function pin([name, lat, lon], color) {
  const group = new THREE.Group();
  const dot = new THREE.Mesh(new THREE.SphereGeometry(0.055, 20, 14), new THREE.MeshBasicMaterial({ color }));
  dot.position.copy(onSphere(lat, lon, RADIUS * 1.02));
  const tag = label(name, color);
  tag.position.copy(onSphere(lat, lon, RADIUS * 1.17));
  group.add(dot, tag);
  return group;
}

function arc(from, to) {
  const a = onSphere(from[1], from[2], 1);
  const b = onSphere(to[1], to[2], 1);
  const angle = a.angleTo(b);
  const points = [];
  for (let step = 0; step <= 64; step += 1) {
    const u = step / 64;
    const point = a.clone().multiplyScalar(Math.sin((1 - u) * angle))
      .add(b.clone().multiplyScalar(Math.sin(u * angle)))
      .normalize();
    points.push(point.multiplyScalar(RADIUS * (1.02 + 0.16 * Math.sin(Math.PI * u))));
  }
  const geometry = new THREE.TubeGeometry(new THREE.CatmullRomCurve3(points), 96, 0.014, 8);
  const mesh = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({ color: "#C4B5FD" }));
  mesh.userData.indices = geometry.index.count;
  return mesh;
}

export async function create(stage) {
  const globe = new THREE.Group();
  globe.add(
    new THREE.Mesh(new THREE.SphereGeometry(RADIUS, 64, 48), new THREE.MeshBasicMaterial({ color: theme.bgGlow })),
    graticule()
  );
  stage.scene.add(globe);

  const runs = RUNS.map((run) => {
    const group = new THREE.Group();
    const start = pin(run.start, "#FFFFFF");
    const pins = run.destinations.map((city) => pin(city, "#C4B5FD"));
    const arcs = run.destinations.map((city) => arc(run.start, city));
    group.add(start, ...pins, ...arcs);
    globe.add(group);
    return { ...run, group, start_: start, pins, arcs };
  });

  const panel = document.createElement("div");
  panel.style.cssText =
    "position:fixed;left:4vw;top:6vh;z-index:2;color:#FAF8FF;font:600 3.4vh/1.7 system-ui,sans-serif;pointer-events:none";
  document.body.appendChild(panel);

  function write(run, shown, repeated) {
    const items = run.destinations.slice(0, shown).map(([name]) => `<div>→ ${name}</div>`).join("");
    const html =
      `<div style="font-size:5.4vh;color:#C4B5FD">semente ${run.seed}</div>` +
      `<div style="color:#C4B5FD">${run.when}</div>` +
      `<div>começa em ${run.start[0]}</div>${items}` +
      (repeated ? `<div style="color:#C4B5FD;margin-top:2vh">mesma semente, mesma lista</div>` : "");
    if (panel.dataset.html !== html) {
      panel.dataset.html = html;
      panel.innerHTML = html;
    }
  }

  function update(time) {
    const seconds = Math.min(clamp(time) * duration, duration - 0.001);
    const segment = Math.floor(seconds / SEGMENT);
    const local = seconds - segment * SEGMENT;
    const run = runs[SEQUENCE[segment]];
    for (const other of runs) other.group.visible = other === run;

    // 0–1,5 s: semente e cidade inicial; depois, um destino a cada 2 s.
    const stops = [run.start, ...run.destinations];
    const step = local < 1.5 ? 0 : Math.min(3, 1 + Math.floor((local - 1.5) / 2));
    const since = step === 0 ? local : local - 1.5 - (step - 1) * 2;
    const previousRun = runs[SEQUENCE[(segment + SEQUENCE.length - 1) % SEQUENCE.length]];
    const from = step === 0 ? previousRun.destinations[2] : stops[step - 1];
    globe.quaternion.slerpQuaternions(facing(from[1], from[2]), facing(stops[step][1], stops[step][2]), smooth(since / 1.2));

    run.pins.forEach((object, index) => {
      object.visible = step > index;
      const grown = step > index + 1 ? 1 : smooth(since / 1.2);
      run.arcs[index].visible = object.visible;
      const count = Math.floor((run.arcs[index].userData.indices * grown) / 3) * 3;
      run.arcs[index].geometry.setDrawRange(0, count);
    });
    write(run, step, segment === 2 && step === 3);
  }

  return { update, dispose: () => panel.remove() };
}
