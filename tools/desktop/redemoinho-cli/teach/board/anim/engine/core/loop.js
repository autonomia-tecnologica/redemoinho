// Tempo infinito, soft reset e hard reset. ESM puro, sem DOM (testável em node).
// Princípio: nenhuma animação para; o tempo absoluto só avança (fora do pause).

export function ease(u) {
  const x = Math.max(0, Math.min(1, u));
  return x * x * (3 - 2 * x);
}

// Tempo absoluto (s) -> índice de ciclo e tempo local em [0, dur).
export function cycleOf(t, dur) {
  if (!(dur > 0)) return { cycle: 0, local: Math.max(0, t) };
  const cycle = Math.floor(t / dur);
  let local = t - cycle * dur;
  if (local < 0 || local >= dur) local = 0;
  return { cycle, local };
}

function clone(value) {
  if (Array.isArray(value)) return value.map(clone);
  if (value && typeof value === "object") {
    const out = {};
    for (const key of Object.keys(value)) out[key] = clone(value[key]);
    return out;
  }
  return value;
}

function mix(a, b, k) {
  if (typeof b === "number" && typeof a === "number") return a + (b - a) * k;
  if (Array.isArray(b)) return b.map((item, i) => mix(a && a[i], item, k));
  if (b && typeof b === "object") {
    const out = {};
    for (const key of Object.keys(b)) out[key] = mix(a && a[key], b[key], k);
    return out;
  }
  return b;
}

// Interpola poses (números, arrays ou objetos aninhados) até home. u>=1 devolve
// exatamente (cópia de) home.
export function settle(poses, home, u) {
  if (u >= 1) return clone(home);
  return mix(poses, home, ease(u));
}

// Máquina de fases. soft: playing -> settling -> playing.
// hard: playing -> fadingOut -> rebuild -> fadingIn -> playing.
// `rebuild` espera o chamador terminar (async) via rebuilt().
export function createPhaseMachine() {
  let phase = "playing";
  let elapsed = 0;
  let length = 0;
  let fadeSeconds = 0;

  function enter(next, seconds) {
    phase = next;
    elapsed = 0;
    length = seconds;
  }

  const machine = {
    get phase() {
      return phase;
    },
    progress() {
      return length > 0 ? Math.min(1, elapsed / length) : 1;
    },
    // Opacidade do véu: 0 jogando, sobe no fadingOut, 1 no rebuild, desce no fadingIn.
    fadeOpacity() {
      if (phase === "fadingOut") return machine.progress();
      if (phase === "rebuild") return 1;
      if (phase === "fadingIn") return 1 - machine.progress();
      return 0;
    },
    softReset(seconds = 1.2) {
      if (phase !== "playing") return false;
      enter("settling", Math.max(0, seconds));
      return true;
    },
    hardReset(fade = 0.35) {
      if (phase === "fadingOut" || phase === "rebuild" || phase === "fadingIn") return false;
      fadeSeconds = Math.max(0, fade);
      enter("fadingOut", fadeSeconds);
      return true;
    },
    rebuilt() {
      if (phase !== "rebuild") return false;
      enter("fadingIn", fadeSeconds);
      return true;
    },
    // Avança dt segundos; devolve eventos: "settleEnd", "rebuild", "playing".
    tick(dt) {
      const events = [];
      elapsed += Math.max(0, dt);
      for (;;) {
        if (phase === "settling" && elapsed >= length) {
          enter("playing", 0);
          events.push("settleEnd");
        } else if (phase === "fadingOut" && elapsed >= length) {
          enter("rebuild", 0);
          events.push("rebuild");
        } else if (phase === "fadingIn" && elapsed >= length) {
          enter("playing", 0);
          events.push("playing");
        } else break;
      }
      return events;
    },
  };
  return machine;
}
