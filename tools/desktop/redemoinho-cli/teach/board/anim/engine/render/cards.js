// Renderer three.js de cartas: pool de meshes por slot, tapete e sombra da mão.
// Unidades de mundo = unidades da engine (carta 0.25 x 0.35, espessura layering.T).
import * as THREE from "../../vendor/three.module.js";
import { CARD_BASE_THICKNESS, makeCard } from "../../stage3d.js";
import { cardFromTemplate, loadCardTemplate } from "../../cardasset.js";
import { theme } from "../../theme.js";
import { CARD } from "../core/formations.js";
import { T, yRank } from "../core/layering.js";

const GLB_W = 0.63; // tamanho da carta do GLB/Box em stage3d
const GLB_H = 0.88;

async function tryTemplate(url) {
  try {
    return await loadCardTemplate(url);
  } catch (error) {
    return null; // fallback BoxGeometry
  }
}

function toneFor(i, tones, split, count) {
  const list = tones && tones.length ? tones : ["lavender"];
  if (list.length === 1) return list[0];
  const cut = split || Math.ceil(count / 2);
  return i < cut ? list[0] : list[1];
}

// Pool: um mesh por slot; materiais compartilhados (cardMaterials do theme).
export async function createCardPool(scene, { count, tones, split, asset } = {}) {
  const template = await tryTemplate(asset || "./shared/card.glb");
  const group = new THREE.Group();
  const meshes = [];
  for (let i = 0; i < count; i += 1) {
    const tone = toneFor(i, tones, split, count);
    const mesh = template ? cardFromTemplate(template, tone, T) : makeCard(tone, T);
    mesh.scale.set(CARD.w / GLB_W, T / CARD_BASE_THICKNESS, CARD.h / GLB_H);
    mesh.rotation.order = "YXZ";
    mesh.traverse((o) => {
      if (o.isMesh) {
        o.castShadow = true;
        o.receiveShadow = false;
      }
    });
    group.add(mesh);
    meshes.push(mesh);
  }
  scene.add(group);

  // poses: [{x,y,z,rotY,flip}] (flip numérico 0..1 para interpolar no soft reset).
  function applyPoses(poses) {
    for (let i = 0; i < meshes.length; i += 1) {
      const p = poses[i];
      if (!p) continue;
      const y = typeof p.y === "number" ? p.y : yRank(i);
      meshes[i].position.set(p.x, y + T / 2, p.z);
      meshes[i].rotation.set(Number(p.flip || 0) * Math.PI, p.rotY || 0, 0);
    }
  }

  function dispose() {
    scene.remove(group); // geometrias/materiais compartilhados: o palco os libera
  }

  return { meshes, group, applyPoses, dispose };
}

function matTexture() {
  const size = 1024;
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");
  ctx.beginPath();
  ctx.roundRect(12, 12, size - 24, size - 24, 150);
  ctx.fillStyle = theme.mat;
  ctx.fill();
  ctx.lineWidth = 8;
  ctx.strokeStyle = theme.matEdge;
  ctx.stroke();
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 4;
  return texture;
}

// Tapete (decalque): polygonOffset -1/-1, sem renderOrder.
export function makeMat(width = 3.8, depth = 2.4) {
  const mesh = new THREE.Mesh(
    new THREE.PlaneGeometry(width, depth),
    new THREE.MeshLambertMaterial({
      map: matTexture(),
      alphaTest: 0.5,
      polygonOffset: true,
      polygonOffsetFactor: -1,
      polygonOffsetUnits: -1,
    })
  );
  mesh.rotation.x = -Math.PI / 2;
  mesh.position.y = -0.001;
  mesh.receiveShadow = true;
  return mesh;
}

function handTexture() {
  const canvas = document.createElement("canvas");
  canvas.width = 256;
  canvas.height = 160;
  const ctx = canvas.getContext("2d");
  const blob = (cx, cy, rx, ry, stops) => {
    ctx.save();
    ctx.translate(cx, cy);
    ctx.scale(rx, ry);
    const g = ctx.createRadialGradient(0, 0, 0.02, 0, 0, 1);
    for (const [s, c] of stops) g.addColorStop(s, c);
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(0, 0, 1, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  };
  for (const [cx, cy, rx, ry] of [[150, 80, 70, 50], [62, 86, 46, 31]]) {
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

// Sombra da mão (decalque transparente): renderOrder 4, depthWrite false.
// place(x, z, angle, envelope 0..1)
export function makeHandShadow(scene) {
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
  mesh.scale.set(0.8, 0.5, 1);
  mesh.position.y = 0.04;
  mesh.renderOrder = 4;
  mesh.visible = false;
  scene.add(mesh);
  return {
    mesh,
    place(x, z, angle, envelope) {
      mesh.visible = envelope > 0.001;
      mesh.material.opacity = envelope;
      mesh.position.set(x, 0.04, z);
      mesh.rotation.set(-Math.PI / 2, 0, angle - Math.PI / 2);
    },
    hide() {
      mesh.visible = false;
      mesh.material.opacity = 0;
    },
  };
}
