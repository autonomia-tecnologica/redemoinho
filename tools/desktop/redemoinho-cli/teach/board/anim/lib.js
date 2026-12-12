"use strict";

/*
 * Shared canvas kit for the built-in animations. Dark Autonomia palette,
 * curved card shapes, deterministic randomness and a fixed-seed preview.
 */
(() => {
  const TAU = Math.PI * 2;

  const T = () => window.TeachTheme;

  function clamp(value, min = 0, max = 1) {
    return Math.max(min, Math.min(max, value));
  }

  function ease(value) {
    const t = clamp(value);
    return t * t * (3 - 2 * t);
  }

  function rng(seed) {
    let state = seed >>> 0;
    return () => {
      state += 0x6d2b79f5;
      let t = state;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function screen(canvas) {
    const dpr = Math.max(1, window.devicePixelRatio || 1);
    const width = Math.max(1, Math.round(window.innerWidth));
    const height = Math.max(1, Math.round(window.innerHeight));
    if (canvas.width !== Math.round(width * dpr) || canvas.height !== Math.round(height * dpr)) {
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
    }
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return { ctx, w: width, h: height };
  }

  function roundRect(ctx, x, y, w, h, r) {
    const radius = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + radius, y);
    ctx.lineTo(x + w - radius, y);
    ctx.quadraticCurveTo(x + w, y, x + w, y + radius);
    ctx.lineTo(x + w, y + h - radius);
    ctx.quadraticCurveTo(x + w, y + h, x + w - radius, y + h);
    ctx.lineTo(x + radius, y + h);
    ctx.quadraticCurveTo(x, y + h, x, y + h - radius);
    ctx.lineTo(x, y + radius);
    ctx.quadraticCurveTo(x, y, x + radius, y);
    ctx.closePath();
  }

  function card(ctx, x, y, w, h, angle, tone = "lavender", alpha = 1) {
    const theme = T();
    const p = theme.cards[tone] || theme.cards.lavender;
    ctx.save();
    ctx.translate(x, y);
    ctx.rotate(angle || 0);
    ctx.globalAlpha = alpha;

    ctx.shadowColor = theme.shadow;
    ctx.shadowBlur = Math.max(6, w * 0.12);
    ctx.shadowOffsetY = Math.max(3, h * 0.035);
    roundRect(ctx, -w / 2, -h / 2, w, h, Math.min(w, h) * 0.14);
    ctx.fillStyle = p.back;
    ctx.fill();

    ctx.shadowColor = "transparent";
    const inset = w * 0.045;
    roundRect(ctx, -w / 2 + inset, -h / 2 + inset, w - inset * 2, h - inset * 2, Math.min(w, h) * 0.1);
    ctx.lineWidth = Math.max(1.2, w * 0.025);
    ctx.strokeStyle = p.border;
    ctx.globalAlpha = alpha * p.borderAlpha;
    ctx.stroke();

    ctx.globalAlpha = alpha;
    theme.drawSymbol(ctx, 0, 0, w * 0.2, p.disc, p.ribbon);

    ctx.restore();
  }

  function background(ctx, w, h) {
    const gradient = ctx.createRadialGradient(
      w * 0.5,
      h * 0.46,
      Math.min(w, h) * 0.08,
      w * 0.5,
      h * 0.5,
      Math.max(w, h) * 0.78
    );
    const theme = T();
    gradient.addColorStop(0, theme.bgGlow);
    gradient.addColorStop(0.6, theme.bg);
    gradient.addColorStop(1, theme.bg);
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, w, h);

    ctx.save();
    ctx.strokeStyle = "rgba(196, 181, 253, 0.08)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.arc(w * 0.12, h * 0.05, Math.min(w, h) * 0.72, 0, TAU);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(w * 0.92, h * 0.96, Math.min(w, h) * 0.58, 0, TAU);
    ctx.stroke();
    ctx.restore();
  }

  function label(ctx, value, x, y, options = {}) {
    const size = options.size || 22;
    ctx.save();
    ctx.font = `${options.weight || 500} ${size}px Quicksand, system-ui, sans-serif`;
    ctx.fillStyle = options.color || "rgba(196, 181, 253, 0.72)";
    ctx.textAlign = options.align || "center";
    ctx.textBaseline = "middle";
    ctx.letterSpacing = options.spacing || "0.14em";
    ctx.fillText(value, x, y);
    ctx.restore();
  }

  function freeze() {
    const raw = new URLSearchParams(window.location.search).get("t");
    if (raw === null || raw === "") return null;
    const value = Number(raw);
    return Number.isFinite(value) ? clamp(value) : null;
  }

  window.AnimKit = {
    TAU,
    clamp,
    ease,
    rng,
    screen,
    roundRect,
    card,
    background,
    label,
    freeze,
  };
})();
