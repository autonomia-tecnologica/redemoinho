/*
 * Single source of truth for the stage look: dark purple background and flat
 * lights. Loaded as an ES module (stage3d.js) and published as
 * window.TeachTheme for the classic-script kit (lib.js).
 */
export const theme = {
  bg: "#1B1430",
  bgGlow: "#2D2250",
  light: {
    hemiSky: 0xffffff,
    hemiGround: 0x2a2045,
    hemi: 1.7,
    key: 1.3,
    rim: 0.4,
    rimColor: 0xffffff,
  },
};

/** AT symbol: filled disc with a white ribbon arc across it. */
export function drawSymbol(ctx, cx, cy, r, disc, ribbon = "#FFFFFF") {
  ctx.save();
  ctx.beginPath();
  ctx.arc(cx, cy, r, 0, Math.PI * 2);
  ctx.fillStyle = disc;
  ctx.fill();
  ctx.beginPath();
  ctx.moveTo(cx - r * 0.62, cy + r * 0.38);
  ctx.bezierCurveTo(cx - r * 0.22, cy - r * 0.6, cx + r * 0.22, cy - r * 0.6, cx + r * 0.62, cy + r * 0.38);
  ctx.lineWidth = r * 0.26;
  ctx.lineCap = "round";
  ctx.strokeStyle = ribbon;
  ctx.stroke();
  ctx.restore();
}

if (typeof window !== "undefined") window.TeachTheme = { ...theme, drawSymbol };
