import * as THREE from "./vendor/three.module.js";
import { theme } from "./theme.js";

export function loadBrand() {
  return Promise.resolve(null);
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

  // Inert anchor kept for presets that still move a fill light.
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
