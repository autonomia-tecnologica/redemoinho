// Easings puros: t em [0,1] -> [0,1].
const c = (t) => (t < 0 ? 0 : t > 1 ? 1 : t);
export const linear = (t) => c(t);
export const inQ = (t) => { t = c(t); return t * t; };
export const outQ = (t) => { t = c(t); return 1 - (1 - t) * (1 - t); };
export const inOut = (t) => { t = c(t); return t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2; };
// nomes pedidos: linear, in, out, inOut
export { inQ as in, outQ as out };
export const ease = { linear, in: inQ, out: outQ, inOut };
