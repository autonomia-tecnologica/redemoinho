/*
 * Per-frame z-fight detector.
 *
 * Two coplanar, overlapping faces at the same depth are the classic recipe for
 * z-fighting. The animations call these checks every frame. The flat check is
 * for cards lying on the table; the side check is for the stack seen edge-on.
 */

function rectOverlap2D(ax, az, ahw, ahd, arot, bx, bz, bhw, bhd, brot) {
  const axes = [
    [Math.cos(arot), Math.sin(arot)],
    [-Math.sin(arot), Math.cos(arot)],
    [Math.cos(brot), Math.sin(brot)],
    [-Math.sin(brot), Math.cos(brot)],
  ];
  const dx = bx - ax;
  const dz = bz - az;

  for (const [ux, uz] of axes) {
    const aRadius =
      ahw * Math.abs(ux * Math.cos(arot) + uz * Math.sin(arot)) +
      ahd * Math.abs(-ux * Math.sin(arot) + uz * Math.cos(arot));
    const bRadius =
      bhw * Math.abs(ux * Math.cos(brot) + uz * Math.sin(brot)) +
      bhd * Math.abs(-ux * Math.sin(brot) + uz * Math.cos(brot));
    const distance = Math.abs(dx * ux + dz * uz);
    if (distance > aRadius + bRadius) return false;
  }
  return true;
}

function result(pairs, samples) {
  return { pairs, samples: samples.slice(0, 4) };
}

export function analyzeFlat(cards, epsilon = 0.0005) {
  let pairs = 0;
  const samples = [];
  for (let i = 0; i < cards.length; i += 1) {
    const a = cards[i];
    for (let j = i + 1; j < cards.length; j += 1) {
      const b = cards[j];
      if (Math.abs(a.y - b.y) >= epsilon) continue;
      if (
        rectOverlap2D(
          a.x,
          a.z,
          a.halfW,
          a.halfD,
          a.rotY,
          b.x,
          b.z,
          b.halfW,
          b.halfD,
          b.rotY
        )
      ) {
        pairs += 1;
        if (samples.length < 4) samples.push([i, j, a.y, b.y]);
      }
    }
  }
  return result(pairs, samples);
}

export function analyzeSide(cards, epsilon = 0.0005) {
  let pairs = 0;
  const samples = [];
  for (let i = 0; i < cards.length; i += 1) {
    const a = cards[i];
    for (let j = i + 1; j < cards.length; j += 1) {
      const b = cards[j];
      if (Math.abs(a.xFace - b.xFace) >= epsilon) continue;
      if (
        rectOverlap2D(
          a.y,
          a.z,
          a.halfT,
          a.halfH,
          a.rotX,
          b.y,
          b.z,
          b.halfT,
          b.halfH,
          b.rotX
        )
      ) {
        pairs += 1;
        if (samples.length < 4) samples.push([i, j, a.xFace, b.xFace]);
      }
    }
  }
  return result(pairs, samples);
}
