// Embaralhar "de mão" do jeito brasileiro (parente do overhand shuffle): tira um monte de tamanho
// aleatório do fundo do baralho e joga em cima ou no meio. É um EXEMPLO RUIM de propósito: mistura
// devagar, e dez movimentos ainda deixam muita carta colada. Puro: sem three, sem Math.random.
//
// `order` lista as cartas de baixo (índice 0) para cima. Um movimento devolve:
//   packet  as `size` cartas de baixo, na ordem em que estavam
//   rest    o resto do baralho, na ordem em que estava
//   pos     posição do monte novo entre as cartas do resto (rest.length = em cima)
//   onTop   true se o monte foi para cima do baralho
//   next    a ordem nova: rest[0..pos) + packet + rest[pos..)

export const MIN_PACKET = 4;
export const MAX_PACKET = 20;

export function planMove(order, random, { minPacket = MIN_PACKET, maxPacket = MAX_PACKET } = {}) {
  const total = order.length;
  const hi = Math.min(maxPacket, total - 2);
  const lo = Math.min(minPacket, hi);
  const size = lo + Math.floor(random() * (hi - lo + 1));
  const packet = order.slice(0, size);
  const rest = order.slice(size);
  // em cima ou no meio; nunca de volta ao fundo (isso não mudaria nada)
  const onTop = random() < 0.5;
  const pos = onTop ? rest.length : 1 + Math.floor(random() * (rest.length - 1));
  const next = rest.slice(0, pos).concat(packet, rest.slice(pos));
  return { size, packet, rest, pos, onTop: pos === rest.length, next };
}

export function planAll(total, moves, random, options) {
  let order = Array.from({ length: total }, (_, index) => index);
  const plans = [];
  for (let step = 0; step < moves; step += 1) {
    const plan = planMove(order, random, options);
    plans.push({ ...plan, before: order });
    order = plan.next;
  }
  return plans;
}

/* Altura de cada carta durante um movimento, em "casas" do baralho (0 = fundo). `from` é a posição
 * antes, `to` a posição depois. O preset converte casas em coordenadas.
 *   packet: sai de lado, sobe pelo lado, entra de lado na altura final.
 *   rest:   desce para fechar o buraco do fundo, e as de cima do ponto de entrada sobem para abrir
 *           o espaço do monte. */
export function cardTrack(plan, card) {
  const from = plan.before.indexOf(card);
  const to = plan.next.indexOf(card);
  if (from < plan.size) {
    return { role: "packet", from, to, closed: null };
  }
  const restIndex = from - plan.size;
  return { role: "rest", from, to, closed: restIndex, opens: restIndex >= plan.pos };
}

/* ---- pose de cada carta durante um movimento (puro; o preset só converte em malha) -------------- */

export const GEOMETRY = {
  total: 52,
  step: 0.019, // distância entre cartas empilhadas
  thickness: 0.016,
  sideZ: 1.05, // o monte sai de lado, além da largura da carta (0.88)
  footprintZ: 0.88,
};

/* Fases de um movimento, normalizadas (0..1). */
export const PHASE = {
  outEnd: 0.2, // o monte desliza para fora, pela lateral
  closeStart: 0.2, // o resto desce e fecha o buraco do fundo
  closeEnd: 0.38,
  travelStart: 0.22, // o monte sobe pela lateral até a altura de entrada
  travelEnd: 0.54,
  openStart: 0.42, // as cartas de cima do ponto de entrada sobem e abrem espaço
  openEnd: 0.6,
  inStart: 0.62, // o monte desliza para dentro
  inEnd: 0.84,
};

const clamp = (value) => Math.max(0, Math.min(1, value));
const smooth = (value) => {
  const t = clamp(value);
  return t * t * (3 - 2 * t);
};
const span = (local, from, to) => smooth((local - from) / (to - from));

export function slotY(index, { total, step } = GEOMETRY) {
  return (index - (total - 1) / 2) * step;
}

/* Posição da carta no instante `local` (0..1) do movimento: {y, z, tilt}. */
export function poseAt(plan, card, local, wobble = 0) {
  const track = cardTrack(plan, card);
  const P = PHASE;
  if (track.role === "packet") {
    const out = span(local, 0, P.outEnd);
    const up = span(local, P.travelStart, P.travelEnd);
    const back = span(local, P.inStart, P.inEnd);
    return {
      y: slotY(track.from) + (slotY(track.to) - slotY(track.from)) * up,
      z: GEOMETRY.sideZ * (out - back),
      tilt: Math.sin(Math.PI * up) * wobble + Math.sin(Math.PI * back) * 0.02,
    };
  }
  const close = span(local, P.closeStart, P.closeEnd);
  let y = slotY(track.from) + (slotY(track.closed) - slotY(track.from)) * close;
  if (track.opens) {
    y += (slotY(track.to) - slotY(track.closed)) * span(local, P.openStart, P.openEnd);
  }
  return { y, z: 0, tilt: 0 };
}
