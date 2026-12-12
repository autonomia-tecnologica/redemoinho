import * as THREE from "./vendor/three.module.js";
import { theme } from "./theme.js";

export const CARD_BASE_THICKNESS = 0.035;
const cardGeometries = new Map();
const cardCache = {};
export function loadBrand() {
  return Promise.resolve(null);
}

function rounded(ctx, x, y, w, h, r) {
  const radius = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + radius, y);
  ctx.lineTo(x + w - radius, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + radius);
  ctx.lineTo(x + w, y + h - radius);
  ctx.quadraticCurveTo(x + w, y + h, x + w - radius, y + h);
  ctx.lineTo(x + radius, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - radius);
  ctx.lineTo(x, y + radius);
  ctx.quadraticCurveTo(x, y, x + radius, y);
  ctx.closePath();
}

const brandImages = {};
function brandImage(name) {
  if (!brandImages[name]) {
    brandImages[name] = new Promise((resolve) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = () => resolve(null);
      img.src = `/assets/${name}.png`;
    });
  }
  return brandImages[name];
}

/* Costas da carta: simetria pontual (180°), como baralho. O desenho de meia carta
 * é feito uma vez e repetido girado em torno do centro, então a logo de cima e a de
 * baixo, e os símbolos das pontas, são sempre o mesmo desenho espelhado. */
function cardTexture(tone) {
  const p = theme.cards[tone];
  const W = 256, H = 358;
  const canvas = document.createElement("canvas");
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext("2d");
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 4;
  const suffix = tone === "purple" ? "on-purple" : "on-light";

  const paint = (logo, symbol) => {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.globalAlpha = 1;
    ctx.fillStyle = p.back;
    ctx.fillRect(0, 0, W, H);
    const inset = W * 0.045;
    rounded(ctx, inset, inset, W - inset * 2, H - inset * 2, 18);
    ctx.globalAlpha = p.borderAlpha;
    ctx.strokeStyle = p.border;
    ctx.lineWidth = W * 0.025;
    ctx.stroke();
    ctx.globalAlpha = 1;
    const half = () => {
      if (symbol) ctx.drawImage(symbol, 26, 26, 26, 26 * (symbol.height / symbol.width));
      if (logo) {
        const lw = 168;
        const lh = lw * (logo.height / logo.width);
        ctx.drawImage(logo, (W - lw) / 2, 132 - lh / 2, lw, lh);
      }
    };
    half();
    ctx.translate(W / 2, H / 2);
    ctx.rotate(Math.PI);
    ctx.translate(-W / 2, -H / 2);
    half();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    texture.needsUpdate = true;
  };
  paint(null, null);
  Promise.all([brandImage(`at-logo-${suffix}`), brandImage(`at-symbol-${suffix}`)]).then(([l, s]) => paint(l, s));
  return texture;
}

function faceTexture() {
  const canvas = document.createElement("canvas");
  canvas.width = 256;
  canvas.height = 358;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = theme.face.bg;
  ctx.fillRect(0, 0, 256, 358);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  brandImage("at-symbol-on-light").then((s) => {
    if (!s) return;
    ctx.globalAlpha = 0.9;
    ctx.drawImage(s, 128 - 22, 179 - 22, 44, 44);
    texture.needsUpdate = true;
  });
  return texture;
}

export function cardMaterials(tone) {
  if (!cardCache[tone]) {
    const palette = theme.cards[tone];
    const edge = new THREE.MeshLambertMaterial({ color: palette.edge });
    const top = new THREE.MeshLambertMaterial({ map: cardTexture(tone) });
    const bottom = new THREE.MeshLambertMaterial({ map: faceTexture() });
    cardCache[tone] = [edge, edge, top, bottom, edge, edge];
  }
  return cardCache[tone];
}

export function makeCard(tone, thickness = CARD_BASE_THICKNESS) {
  let geometry = cardGeometries.get(thickness);
  if (!geometry) {
    geometry = new THREE.BoxGeometry(0.63, thickness, 0.88);
    cardGeometries.set(thickness, geometry);
  }
  const mesh = new THREE.Mesh(geometry, cardMaterials(tone));
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  return mesh;
}

export function boil() {
  // Flat style: no outline boil.
}

function tableTexture() {
  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 512;
  const ctx = canvas.getContext("2d");
  const gradient = ctx.createRadialGradient(256, 256, 40, 256, 256, 330);
  gradient.addColorStop(0, theme.bgGlow);
  gradient.addColorStop(1, theme.bg);
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, 512, 512);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

export function createStage(options = {}) {
  const {
    fov = 34,
    position = [7.5, 0.8, 1.5],
    target = [0, 0, 0],
    roll = -0.31,
    shadows = false,
    table = false,
    fog = false,
  } = options;

  const canvas = document.getElementById("scene");
  const renderer = new THREE.WebGLRenderer({
    canvas,
    antialias: true,
    alpha: true,
    powerPreference: "high-performance",
  });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setClearColor(0x000000, 0);
  renderer.toneMapping = THREE.NoToneMapping;
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  if (shadows) {
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  }

  const scene = new THREE.Scene();
  if (fog) scene.fog = new THREE.Fog(theme.bg, 7, 16);

  const camera = new THREE.PerspectiveCamera(fov, 1, 0.5, 40);
  camera.position.set(...position);
  camera.lookAt(new THREE.Vector3(...target));
  if (roll) camera.rotateZ(roll);

  scene.add(new THREE.HemisphereLight(theme.light.hemiSky, theme.light.hemiGround, theme.light.hemi));
  const key = new THREE.DirectionalLight(0xffffff, theme.light.key);
  key.position.set(4, 6, 5);
  if (shadows) {
    key.castShadow = true;
    key.shadow.mapSize.set(2048, 2048);
    const shadow = key.shadow.camera;
    shadow.left = -6;
    shadow.right = 6;
    shadow.top = 6;
    shadow.bottom = -6;
    shadow.near = 0.5;
    shadow.far = 20;
    key.shadow.bias = -0.0004;
    key.shadow.normalBias = 0.02;
  }
  scene.add(key);

  const rim = new THREE.DirectionalLight(theme.light.rimColor, theme.light.rim);
  rim.position.set(-5, 2, -4);
  scene.add(rim);

  // No fill light any more; presets still move this inert anchor.
  const fill = { position: new THREE.Vector3(0, 3, 4) };

  if (table) {
    const tableMesh = new THREE.Mesh(
      new THREE.PlaneGeometry(40, 40),
      new THREE.MeshLambertMaterial({
        map: tableTexture(),
      })
    );
    tableMesh.rotation.x = -Math.PI / 2;
    tableMesh.position.y = -0.002;
    tableMesh.receiveShadow = true;
    scene.add(tableMesh);
  }

  const bg = document.getElementById("bg");
  function drawBackground() {
    const view = window.AnimKit.screen(bg);
    window.AnimKit.background(view.ctx, view.w, view.h);
  }

  function resize() {
    const width = window.innerWidth;
    const height = window.innerHeight;
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    drawBackground();
  }

  window.addEventListener("resize", resize);
  resize();

  return {
    renderer,
    scene,
    camera,
    lights: { key, rim, fill },
    resize,
    render() {
      renderer.render(scene, camera);
    },
  };
}
