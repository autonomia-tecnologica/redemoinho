// Dono ÚNICO do eixo y. Nenhuma outra camada escreve y de carta.
export const T = 0.016;          // espessura da carta
export const GAP = 0.15 * T;
export const PITCH = T + GAP;

// y de repouso por rank (estável durante o ciclo todo, inclusive no scatter).
export const yRank = (rank, base = 0) => base + rank * PITCH;

// altura do deck `home` com n cartas (o deck é feito das próprias cartas).
export const homeHeight = (n) => n * PITCH;

// arco: sobe a partir do próprio rank; mesma fase => preserva o espaçamento.
export const arcY = (rank, t, peak, base = 0) =>
  yRank(rank, base) + peak * Math.sin(Math.PI * Math.min(1, Math.max(0, t)));

// em voo: nunca abaixo do rank de repouso.
export const flightY = (rank, arc, base = 0) => Math.max(yRank(rank, base), arc);
