import * as THREE from "./vendor/three.module.js";

/*
 * The 3D stage is the set. The animation is the actor. The person is the
 * director: Ctrl+drag orbits around the current target, Shift+drag pans, Space
 * pauses the actor, Ctrl+0 gives the camera back to the automatic rig.
 */

function smooth(value) {
  const t = Math.max(0, Math.min(1, value));
  return t * t * (3 - 2 * t);
}

function baseAt(keys, time) {
  let i = 0;
  while (i < keys.length - 2 && time > keys[i + 1].t) i += 1;
  const a = keys[i];
  const b = keys[i + 1];
  const span = b.t - a.t;
  const u = smooth(span > 0 ? (time - a.t) / span : 0);
  return {
    pos: a.pos.map((value, index) => value + (b.pos[index] - value) * u),
    target: a.target.map((value, index) => value + (b.target[index] - value) * u),
    roll: a.roll + (b.roll - a.roll) * u,
    fov: a.fov + (b.fov - a.fov) * u,
  };
}

export function createDirector(stage, keys, duration, holdPose = null) {
  const camera = stage.camera;
  let userYaw = 0;
  let userPitch = 0;
  let userCamera = false;
  let userBase = null;
  const panOffset = new THREE.Vector3();
  let paused = false;
  let pausedTime = 0;
  let started = performance.now();
  let lastTime = 0;
  let autoHeld = false;
  let holdBase = null;

  // Tempo absoluto em segundos; só avança (fora do pause). `frozen` (segundos)
  // congela num instante fixo (?t= / ?ts=). lastTime fica normalizado (0..1) só
  // para a câmera automática.
  function clock(now, frozen = null) {
    let seconds;
    if (frozen !== null) {
      seconds = frozen;
    } else if (paused) {
      seconds = pausedTime;
    } else {
      seconds = Math.max(0, (now - started) / 1000);
    }
    if (!autoHeld && seconds >= duration) {
      autoHeld = true;
      holdBase = holdPose || baseAt(keys, 1);
    }
    lastTime = duration > 0 ? (((seconds % duration) + duration) % duration) / duration : 0;
    return seconds;
  }

  function apply(value) {
    let base;
    if (userCamera && userBase) base = userBase;
    else if (autoHeld && holdBase) base = holdBase;
    else base = baseAt(keys, value);
    const baseTarget = new THREE.Vector3(...base.target);
    const target = baseTarget.clone().add(panOffset);
    const offset = new THREE.Vector3(...base.pos).sub(baseTarget);
    const spherical = new THREE.Spherical().setFromVector3(offset);
    spherical.theta += userYaw;
    spherical.phi = THREE.MathUtils.clamp(spherical.phi + userPitch, 0.2, Math.PI - 0.2);
    offset.setFromSpherical(spherical);

    camera.position.copy(target).add(offset);
    camera.lookAt(target);
    camera.rotateZ(base.roll);
    if (Math.abs(camera.fov - base.fov) > 0.001) {
      camera.fov = base.fov;
      camera.updateProjectionMatrix();
    }
  }

  function grab() {
    if (userCamera) return;
    userCamera = true;
    userBase = baseAt(keys, lastTime);
  }

  function orbit(dx, dy) {
    grab();
    userYaw -= dx * 0.005;
    userPitch = THREE.MathUtils.clamp(userPitch - dy * 0.005, -1.1, 1.1);
  }

  function pan(dx, dy) {
    grab();
    camera.updateMatrixWorld();
    const right = new THREE.Vector3().setFromMatrixColumn(camera.matrixWorld, 0);
    const up = new THREE.Vector3().setFromMatrixColumn(camera.matrixWorld, 1);
    panOffset.addScaledVector(right, -dx * 0.003);
    panOffset.addScaledVector(up, dy * 0.003);
  }

  function togglePause() {
    if (paused) {
      paused = false;
      started = performance.now() - pausedTime * 1000;
    } else {
      pausedTime = Math.max(0, (performance.now() - started) / 1000);
      paused = true;
    }
  }

  function reset() {
    userYaw = 0;
    userPitch = 0;
    panOffset.set(0, 0, 0);
    userCamera = false;
    userBase = null;
  }

  function restart() {
    paused = false;
    pausedTime = 0;
    started = performance.now();
    lastTime = 0;
    autoHeld = false;
    holdBase = null;
    reset();
  }

  return {
    clock,
    apply,
    orbit,
    pan,
    togglePause,
    reset,
    restart,
    isPaused: () => paused,
  };
}
