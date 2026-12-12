// Formações puras: slots {x,z,rotY,flip}. NUNCA y (ver layering.js).
import { rng } from './rng.js';

export const CARD = { w: 0.25, h: 0.35 };
export const BOUNDS = { minX: -1.6, maxX: 1.6, minZ: -1.0, maxZ: 1.0 }; // limites do tapete

// meia-extensão xz da carta girada em rotY.
export function halfExtent(rotY, card = CARD) {
  const c = Math.abs(Math.cos(rotY)), s = Math.abs(Math.sin(rotY));
  return { hx: (card.w * c + card.h * s) / 2, hz: (card.w * s + card.h * c) / 2 };
}

export function clampSlot(s, bounds = BOUNDS, card = CARD) {
  const { hx, hz } = halfExtent(s.rotY, card);
  return {
    ...s,
    x: Math.min(bounds.maxX - hx, Math.max(bounds.minX + hx, s.x)),
    z: Math.min(bounds.maxZ - hz, Math.max(bounds.minZ + hz, s.z)),
  };
}

const slot = (x, z, rotY = 0, flip = false) => ({ x, z, rotY, flip });

const F = {
  // baralho esquadrado, sem jitter: idêntico a cada chamada.
  home: (n, { anchor = [0, 0], rotY = 0 } = {}) =>
    Array.from({ length: n }, () => slot(anchor[0], anchor[1], rotY)),

  packets: (n, { axis = 'x', gap = 0.4, anchor = [0, 0] } = {}) => {
    const h = Math.ceil(n / 2);
    return Array.from({ length: n }, (_, i) => {
      const side = i < h ? -1 : 1;
      const o = side * gap / 2;
      return axis === 'x' ? slot(anchor[0] + o, anchor[1]) : slot(anchor[0], anchor[1] + o);
    });
  },

  scatter: (n, { clusters = 5, radius = 0.35 } = {}, r) => {
    const k = Math.max(3, Math.min(9, clusters | 0));
    const cs = Array.from({ length: k }, () => [
      BOUNDS.minX + 0.3 + r() * (BOUNDS.maxX - BOUNDS.minX - 0.6),
      BOUNDS.minZ + 0.3 + r() * (BOUNDS.maxZ - BOUNDS.minZ - 0.6),
    ]);
    return Array.from({ length: n }, (_, i) => {
      const c = cs[i % k], a = r() * Math.PI * 2, d = Math.sqrt(r()) * radius;
      return slot(c[0] + Math.cos(a) * d, c[1] + Math.sin(a) * d, (r() - 0.5) * Math.PI, r() < 0.5);
    });
  },

  fan: (n, { arcDeg = 90, radius = 0.9, anchor = [0, 0.5] } = {}) =>
    Array.from({ length: n }, (_, i) => {
      const u = n > 1 ? i / (n - 1) - 0.5 : 0, a = u * arcDeg * Math.PI / 180;
      return slot(anchor[0] + Math.sin(a) * radius, anchor[1] - (Math.cos(a) - 1) * -radius * 0.5 - radius * 0.0, -a);
    }),

  row: (n, { step = 0.2, z = 0 } = {}) =>
    Array.from({ length: n }, (_, i) => slot((i - (n - 1) / 2) * step, z)),

  grid: (n, { cols = 5, dx = 0.3, dz = 0.4 } = {}) => {
    const rows = Math.ceil(n / cols);
    return Array.from({ length: n }, (_, i) =>
      slot(((i % cols) - (cols - 1) / 2) * dx, (Math.floor(i / cols) - (rows - 1) / 2) * dz));
  },

  spread: (n, { length = 2.4, z = 0 } = {}) =>
    Array.from({ length: n }, (_, i) => slot(n > 1 ? (i / (n - 1) - 0.5) * length : 0, z)),
};

export const FORMATIONS = Object.keys(F);

// formation(name, n, opts, seed) -> slots clampados ao tapete.
export function formation(name, n, opts = {}, seed = 0) {
  const f = F[name];
  if (!f) throw new Error(`formação desconhecida: ${name}`);
  return f(n, opts, rng(seed, 1)).map((s) => clampSlot(s));
}
