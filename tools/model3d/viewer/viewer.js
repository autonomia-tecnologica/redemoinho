// Redemoinho 3D viewer: opens one GLB served by `redemoinho 3d`, reloads it when the file changes.
// glTF is Y-up; the CAD scripts are Z-up and the exporter rotates the root, so CAD (x, y, z) shows
// here as scene (x, z, -y). Sizes in the panel are converted back to CAD axes and to cm (glTF is meters).
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

const POLL_MS = 1000;
const CLIP_AXES = { X: new THREE.Vector3(1, 0, 0), Y: new THREE.Vector3(0, 0, -1), Z: new THREE.Vector3(0, 1, 0) };
const $ = (id) => document.getElementById(id);

let S = {};                       // strings (i18n/pt-BR.json)
const fmt = (key, vars = {}) => S[key].replace(/\{(\w+)\}/g, (_, k) => vars[k]);
const cm = (meters) => (meters * 100).toLocaleString('pt-BR', { maximumFractionDigits: 2 });
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

// ---- scene -----------------------------------------------------------------------------------
const canvas = $('canvas');
let renderer = null;                // stays null when the browser has no WebGL: the panel still works
try {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.localClippingEnabled = true;
} catch (err) { console.warn(err); }
const scene = new THREE.Scene();
scene.background = new THREE.Color(css('--luna-bg') || '#000000');
// Image-based light, so metallic parts reflect something instead of rendering black.
if (renderer) scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.55;     // enough for metal to reflect, not enough to wash light colors out to white
const camera = new THREE.PerspectiveCamera(35, 1, 0.001, 100);
const controls = new OrbitControls(camera, canvas);
controls.enableDamping = true;
scene.add(new THREE.HemisphereLight(0xffffff, 0x445566, 0.3));
const key = new THREE.DirectionalLight(0xffffff, 0.8); key.position.set(-1, 2, 1.5); scene.add(key);
const fill = new THREE.DirectionalLight(0xffffff, 0.4); fill.position.set(1.5, 0.5, -1); scene.add(fill);

let model = null, parts = [], grid = null, bounds = new THREE.Box3(), selected = null, isolated = null;
const saved = new Map();          // part name -> view state kept across reloads
const clip = { axis: null, plane: new THREE.Plane(new THREE.Vector3(1, 0, 0), 0) };

function resize() {
  if (!renderer) return;
  const r = canvas.getBoundingClientRect();
  renderer.setSize(r.width, r.height, false);
  camera.aspect = r.width / Math.max(r.height, 1);
  camera.updateProjectionMatrix();
}
new ResizeObserver(resize).observe(canvas);
renderer?.setAnimationLoop(() => { controls.update(); renderer.render(scene, camera); });

// ---- model -----------------------------------------------------------------------------------
function partRoots(root) {
  // Walk down single-child wrappers so the parts are the first level that really branches.
  let node = root;
  while (node.children.length === 1 && !node.children[0].isMesh && !node.children[0].userData.group) node = node.children[0];
  return node.children.length ? node.children : [node];
}

function buildParts(root) {
  const edgeColor = css('--luna-text') || '#ffffff';
  return partRoots(root).map((obj, i) => {
    const meshes = [];
    obj.traverse((o) => { if (o.isMesh) meshes.push(o); });
    const p = { name: obj.name || `part-${i + 1}`, obj, meshes, visible: true, wire: false, color: null, opacity: null, base: [] };
    for (const m of meshes) {
      m.material = m.material.clone();
      m.material.side = THREE.DoubleSide;
      m.material.polygonOffset = true; m.material.polygonOffsetFactor = 1; m.material.polygonOffsetUnits = 1;
      m.material.clippingPlanes = [];
      p.base.push({ color: m.material.color.clone(), opacity: m.material.opacity, transparent: m.material.transparent });
      const edges = new THREE.LineSegments(new THREE.EdgesGeometry(m.geometry, 25),
        new THREE.LineBasicMaterial({ color: edgeColor, transparent: true, opacity: 0.5 }));
      edges.userData.edges = true;
      m.add(edges);
    }
    return p;
  });
}

function applyPart(p) {
  p.obj.visible = p.visible && (!isolated || isolated === p || isolated === groupOf(p));
  p.meshes.forEach((m, i) => {
    const b = p.base[i], mat = m.material;
    mat.color.copy(p.color ? new THREE.Color(p.color) : b.color);
    const op = p.opacity ?? b.opacity;
    mat.opacity = op; mat.transparent = b.transparent || op < 1; mat.depthWrite = !mat.transparent;
    mat.wireframe = p.wire || $('g-wire').checked;
    mat.clippingPlanes = clip.axis ? [clip.plane] : [];
    mat.needsUpdate = true;
  });
}
const applyAll = () => parts.forEach(applyPart);

function applyEdges() {
  const on = $('g-edges').checked;
  model?.traverse((o) => { if (o.userData.edges) { o.visible = on; o.material.clippingPlanes = clip.axis ? [clip.plane] : []; } });
}

function cadSize(box) {
  const s = box.getSize(new THREE.Vector3());
  return { x: cm(s.x), y: cm(s.z), z: cm(s.y) };     // scene -> CAD axes
}

async function loadModel(url) {
  const gltf = await new GLTFLoader().loadAsync(url);
  if (model) scene.remove(model);
  if (grid) scene.remove(grid);
  model = gltf.scene; scene.add(model);
  parts = buildParts(model);
  for (const p of parts) Object.assign(p, saved.get(p.name) || {});
  isolated = null; selected = parts.find((p) => p.name === selected?.name) || null;
  bounds = new THREE.Box3().setFromObject(model);
  const size = bounds.getSize(new THREE.Vector3()), c = bounds.getCenter(new THREE.Vector3());
  grid = new THREE.GridHelper(Math.max(size.x, size.z) * 2, 20, css('--luna-line'), css('--luna-track'));
  grid.position.set(c.x, bounds.min.y, c.z); grid.visible = $('g-grid').checked; scene.add(grid);
  $('size').textContent = fmt('dims_all', cadSize(bounds));
  applyAll(); applyEdges(); updateClip(); renderParts(); renderInspector();
  return { first: !camera.userData.fitted };
}

// The glTF loader sanitizes node names (spaces become underscores) but keeps the original in userData.name.
const label = (p) => p.obj.userData.name || p.name.replace(/_/g, ' ');
const info = (p) => ({ material: p.obj.userData.material || '', description: p.obj.userData.description || '' });
const groupOf = (p) => p.obj.userData.group || '';
const folded = new Set();         // group names folded in the list; kept across reloads
const expanded = new Set();       // part names whose details are open; kept across reloads

function remember(p) { saved.set(p.name, { visible: p.visible, wire: p.wire, color: p.color, opacity: p.opacity }); }

// ---- camera ----------------------------------------------------------------------------------
const VIEWS = {
  iso: new THREE.Vector3(-1, 0.8, 1.2),
  front: new THREE.Vector3(0, 0.15, 1),     // CAD -Y side
  top: new THREE.Vector3(0, 1, 0.001),
  side: new THREE.Vector3(1, 0.15, 0),      // CAD +X side
};
function viewFrom(dir) {
  const size = bounds.getSize(new THREE.Vector3()), c = bounds.getCenter(new THREE.Vector3());
  const r = size.length() / 2 || 0.1;
  const dist = r / Math.sin(THREE.MathUtils.degToRad(camera.fov / 2)) * 1.05;
  camera.position.copy(c).addScaledVector(dir.clone().normalize(), dist);
  camera.near = dist / 200; camera.far = dist * 20; camera.updateProjectionMatrix();
  controls.target.copy(c); controls.update();
  camera.userData.fitted = true;
}

// ---- clip ------------------------------------------------------------------------------------
function updateClip() {
  if (!clip.axis) { applyAll(); applyEdges(); return; }
  const n = CLIP_AXES[clip.axis].clone();
  const flip = $('cut-flip').checked ? -1 : 1;
  const lo = Math.min(bounds.min.dot(n), bounds.max.dot(n)), hi = Math.max(bounds.min.dot(n), bounds.max.dot(n));
  const at = lo + (hi - lo) * ($('cut-pos').value / 1000);
  clip.plane.normal.copy(n).multiplyScalar(-flip);
  clip.plane.constant = flip * at;
  applyAll(); applyEdges();
}

// ---- panel -----------------------------------------------------------------------------------
function detailsOf(p) {
  const box = document.createElement('div'); box.className = 'details';
  const { material, description } = info(p);
  const add = (term, text) => {
    if (!text) return;
    const row = document.createElement('p');
    const t = document.createElement('span'); t.className = 'term'; t.textContent = term;
    row.append(t, document.createTextNode(text)); box.append(row);
  };
  add(S.material, material);
  const coats = p.obj.userData.coats || [];
  if (coats.length) {
    const head = document.createElement('span'); head.className = 'term'; head.textContent = S.finish; box.append(head);
  }
  for (const c of coats) {
    const row = document.createElement('p'); row.className = 'coat';
    const dot = document.createElement('span'); dot.className = 'swatch';
    dot.style.background = '#' + new THREE.Color().setRGB(...c.color, THREE.SRGBColorSpace).getHexString();   // the values are sRGB
    row.append(dot, document.createTextNode(`${c.name}: ${c.material}`)); box.append(row);
  }
  add(S.description, description);
  add(S.size, fmt('dims', cadSize(new THREE.Box3().setFromObject(p.obj))));
  return box;
}

function groupHeader(name, members) {
  const li = document.createElement('li'); li.className = 'group'; li.tabIndex = 0;
  li.setAttribute('aria-expanded', String(!folded.has(name)));
  const line = document.createElement('div'); line.className = 'line';
  const on = members.filter((m) => m.visible).length;
  const cb = document.createElement('input'); cb.type = 'checkbox'; cb.checked = on === members.length;
  cb.indeterminate = on > 0 && on < members.length; cb.setAttribute('aria-label', name);
  cb.addEventListener('click', (e) => {
    e.stopPropagation();
    for (const m of members) { m.visible = cb.checked; remember(m); applyPart(m); }
    renderParts();
  });
  const title = document.createElement('span'); title.className = 'name'; title.textContent = name;
  const count = document.createElement('span'); count.className = 'count'; count.textContent = String(members.length);
  const chev = document.createElement('span'); chev.className = 'chev'; chev.setAttribute('aria-hidden', 'true'); chev.textContent = '›';
  line.append(cb, title, count, chev); li.append(line);
  const fold = () => { if (folded.has(name)) folded.delete(name); else folded.add(name); renderParts(); };
  li.addEventListener('click', fold);
  li.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); fold(); } });
  li.addEventListener('dblclick', () => { isolated = isolated === name ? null : name; applyAll(); });
  return li;
}

function renderParts() {
  const ul = $('parts'); ul.replaceChildren();
  const order = [...new Set(parts.map(groupOf))];
  for (const g of order) {
    const members = parts.filter((p) => groupOf(p) === g);
    if (g) ul.append(groupHeader(g, members));
    if (g && folded.has(g)) continue;
    for (const p of members) ul.append(partRow(p, Boolean(g)));
  }
  if (!parts.length) { const li = document.createElement('li'); li.textContent = S.no_parts; ul.append(li); }
}

function partRow(p, inGroup) {
  const open = expanded.has(p.name);
  const li = document.createElement('li');
  li.tabIndex = 0; li.setAttribute('role', 'option');
  li.setAttribute('aria-selected', String(p === selected)); li.setAttribute('aria-expanded', String(open));
  li.classList.toggle('off', !p.visible);
  const line = document.createElement('div'); line.className = 'line';
  const cb = document.createElement('input'); cb.type = 'checkbox'; cb.checked = p.visible; cb.setAttribute('aria-label', label(p));
  cb.addEventListener('click', (e) => { e.stopPropagation(); p.visible = cb.checked; remember(p); applyPart(p); renderParts(); });
  const sw = document.createElement('span'); sw.className = 'swatch';
  sw.style.background = '#' + (p.color ? new THREE.Color(p.color) : p.base[0]?.color || new THREE.Color(0x888888)).getHexString();
  const name = document.createElement('span'); name.className = 'name'; name.textContent = label(p);
  const chev = document.createElement('span'); chev.className = 'chev'; chev.setAttribute('aria-hidden', 'true'); chev.textContent = '›';
  line.append(cb, sw, name, chev);
  li.append(line);
  if (open) li.append(detailsOf(p));
  const toggle = () => { if (expanded.has(p.name)) expanded.delete(p.name); else expanded.add(p.name); select(p); };
  li.addEventListener('click', toggle);
  li.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggle(); } });
  li.addEventListener('dblclick', () => { isolated = isolated === p ? null : p; applyAll(); });
  if (inGroup) li.classList.add('nested');
  return li;
}

function select(p, open = false) { selected = p; if (open) { expanded.add(p.name); folded.delete(groupOf(p)); } renderParts(); renderInspector(); }

function renderInspector() {
  const p = selected; $('inspector').hidden = !p;
  if (!p) return;
  $('sel-name').textContent = label(p);
  $('sel-color').value = '#' + (p.color ? new THREE.Color(p.color) : p.base[0].color).getHexString();
  $('sel-opacity').value = Math.round((p.opacity ?? p.base[0].opacity) * 100);
  $('sel-wire').checked = p.wire;
}

function initPanel() {
  document.querySelectorAll('[data-t]').forEach((el) => { el.textContent = S[el.dataset.t]; });
  const views = $('views');
  for (const [id, label] of [['iso', S.view_iso], ['front', S.view_front], ['top', S.view_top], ['side', S.view_side]]) {
    const b = document.createElement('button'); b.type = 'button'; b.textContent = label;
    b.addEventListener('click', () => viewFrom(VIEWS[id])); views.append(b);
  }
  const fit = document.createElement('button'); fit.type = 'button'; fit.textContent = S.view_fit;
  fit.addEventListener('click', () => viewFrom(VIEWS.iso)); views.append(fit);

  const axis = $('cut-axis');
  for (const a of [null, 'X', 'Y', 'Z']) {
    const b = document.createElement('button'); b.type = 'button'; b.textContent = a || S.cut_off;
    b.setAttribute('aria-pressed', String(a === null));
    b.addEventListener('click', () => {
      clip.axis = a; axis.querySelectorAll('button').forEach((x) => x.setAttribute('aria-pressed', String(x === b))); updateClip();
    });
    axis.append(b);
  }
  $('cut-pos').addEventListener('input', updateClip);
  $('cut-flip').addEventListener('change', updateClip);
  $('g-wire').addEventListener('change', applyAll);
  $('g-edges').addEventListener('change', applyEdges);
  $('g-grid').addEventListener('change', () => { if (grid) grid.visible = $('g-grid').checked; });

  const edit = (fn) => () => { if (!selected) return; fn(selected); remember(selected); applyPart(selected); renderParts(); };
  $('sel-color').addEventListener('input', edit((p) => { p.color = $('sel-color').value; }));
  $('sel-opacity').addEventListener('input', edit((p) => { p.opacity = $('sel-opacity').value / 100; }));
  $('sel-wire').addEventListener('change', edit((p) => { p.wire = $('sel-wire').checked; }));
  $('sel-reset').addEventListener('click', edit((p) => { p.color = null; p.opacity = null; p.wire = false; renderInspector(); }));

  // click on the model selects its part (a drag is a rotation, not a click)
  let down = null; const ray = new THREE.Raycaster();
  canvas.addEventListener('pointerdown', (e) => { down = [e.clientX, e.clientY]; });
  canvas.addEventListener('pointerup', (e) => {
    if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4) return;
    const r = canvas.getBoundingClientRect();
    ray.setFromCamera(new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1), camera);
    const meshes = parts.filter((p) => p.obj.visible).flatMap((p) => p.meshes);
    const hit = ray.intersectObjects(meshes, false).find((h) => !clip.axis || clip.plane.distanceToPoint(h.point) >= 0);
    const part = hit && parts.find((p) => p.meshes.includes(hit.object));
    if (part) select(part, true);
  });
}

// ---- boot and live reload --------------------------------------------------------------------
function status(text, bad = false) { const el = $('status'); el.textContent = text; el.classList.toggle('bad', bad); }

async function state() { const r = await fetch('/api/state', { cache: 'no-store' }); if (!r.ok) throw new Error(r.status); return r.json(); }

async function open(info) {
  try {
    const { first } = await loadModel(`/model.glb?v=${info.mtime_ns}`);
    if (first) viewFrom(VIEWS.iso);
    status(fmt('updated', { time: new Date().toLocaleTimeString('pt-BR') }));
  } catch (err) { status(fmt('error', { reason: err.message }), true); }
}

(async function boot() {
  S = await (await fetch('/i18n/pt-BR.json')).json();
  initPanel(); resize();
  status(S.loading);
  const info = await state();
  $('title').textContent = info.name; document.title = `${info.name} · Redemoinho 3D`;
  await open(info);
  if (!renderer) status(S.no_webgl, true);
  let last = info.mtime_ns;
  setInterval(async () => {
    try { const now = await state(); if (now.mtime_ns !== last) { last = now.mtime_ns; await open(now); } } catch { /* server stopped */ }
  }, POLL_MS);
})();
