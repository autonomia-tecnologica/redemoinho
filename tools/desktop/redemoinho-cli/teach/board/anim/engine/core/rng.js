// PRNG determinístico (mulberry32). Puro: sem Math.random.
export function mulberry32(seed) {
  let a = seed >>> 0;
  return function () {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// Sub-seed independente: mistura (seed, k) num uint32.
export function subSeed(seed, k = 0) {
  let h = (seed >>> 0) ^ Math.imul((k | 0) + 0x9e3779b9, 0x85ebca6b);
  h = Math.imul(h ^ (h >>> 16), 0x85ebca6b);
  h = Math.imul(h ^ (h >>> 13), 0xc2b2ae35);
  return (h ^ (h >>> 16)) >>> 0;
}

// rng(seed, k): gerador () => [0,1) da sub-seed k.
export function rng(seed, k = 0) {
  return mulberry32(subSeed(seed, k));
}
