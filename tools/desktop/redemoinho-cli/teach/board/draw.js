"use strict";

/*
 * Ink layer: pressure-sensitive strokes, toolbar, colors and undo.
 * The default ink is the Autonomia purple; the rest of the palette is one
 * key away. This module owns the canvas and the drawing keys.
 */
(() => {
  const TAU = Math.PI * 2;

  const COLORS = [
    ["branco", "#FFFFFF"],
    ["lavanda", "#C4B5FD"],
    ["roxo", "#7C3AED"],
    ["teal", "#2DD4BF"],
    ["âmbar", "#FBBF24"],
    ["cinza", "#94A3B8"],
  ];
  const TOOLS = [
    ["fino", 2],
    ["médio", 5],
    ["grosso", 10],
    ["marca", 26],
    ["borracha", 20],
  ];

  const LINE_TOOLS = ["fino", "médio", "grosso"];
  const DEFAULT_SIZE = Object.fromEntries(TOOLS);

  let opts = { canDraw: () => true, suppressToolbar: () => false };
  let canvas = null;
  let ctx = null;
  let toolbar = null;
  let colorBox = null;
  let toolBox = null;
  let help = null;

  const draw = {
    w: 1,
    h: 1,
    dpr: 1,
    strokes: [],
    active: null,
    activePointer: null,
    color: "#7C3AED",
    tool: "médio",
    size: 5,
    cleared: null,
    toolbarTimer: 0,
    helpTimer: 0,
  };

  // ---- canvas -------------------------------------------------------

  function pointFromEvent(event) {
    const rect = canvas.getBoundingClientRect();
    return {
      x: event.clientX - rect.left,
      y: event.clientY - rect.top,
      pressure: event.pressure,
      pen: event.pointerType === "pen",
    };
  }

  function widthFor(stroke, point) {
    if (stroke.tool === "marca") return stroke.size;
    const pressure = point.pen && point.pressure > 0 ? point.pressure : 0.5;
    if (stroke.tool === "borracha") return stroke.size;
    return Math.max(1, stroke.size * (0.35 + 1.3 * pressure));
  }

  function paint(stroke, from) {
    const points = stroke.points;
    if (!points.length) return;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.globalCompositeOperation = stroke.tool === "borracha" ? "destination-out" : "source-over";
    ctx.globalAlpha = stroke.tool === "marca" ? 0.32 : 1;
    ctx.strokeStyle = stroke.color;
    ctx.fillStyle = stroke.color;

    if (from <= 0 && stroke.tool !== "borracha") {
      const head = widthFor(stroke, points[0]);
      ctx.beginPath();
      ctx.arc(points[0].x, points[0].y, head / 2, 0, TAU);
      ctx.fill();
    }

    for (let i = Math.max(1, from); i < points.length; i += 1) {
      const previous = points[i - 1];
      const current = points[i];
      const width = (widthFor(stroke, previous) + widthFor(stroke, current)) / 2;

      ctx.beginPath();
      ctx.lineWidth = width;
      ctx.moveTo(previous.x, previous.y);
      ctx.lineTo(current.x, current.y);
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
    ctx.globalCompositeOperation = "source-over";
  }

  function paintTail(stroke) {
    // Só os pontos novos: um traço reto de um ponto ao seguinte, sem repintar o anterior (o
    // repinte deixava a ponta antiga aparecendo e parecia mais de uma linha ao desenhar rápido).
    paint(stroke, Math.max(1, stroke.painted));
    stroke.painted = stroke.points.length;
  }

  function redraw() {
    ctx.setTransform(draw.dpr, 0, 0, draw.dpr, 0, 0);
    ctx.clearRect(0, 0, draw.w, draw.h);
    for (const stroke of draw.strokes) paint(stroke, 0);
  }

  function resize() {
    if (!canvas) return;
    const dpr = Math.max(1, window.devicePixelRatio || 1);
    const width = Math.max(1, Math.round(window.innerWidth));
    const height = Math.max(1, Math.round(window.innerHeight));
    if (width === draw.w && height === draw.h && dpr === draw.dpr && canvas.width) return;
    draw.w = width;
    draw.h = height;
    draw.dpr = dpr;
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    canvas.style.width = width + "px";
    canvas.style.height = height + "px";
    redraw();
  }

  // ---- drawing ------------------------------------------------------

  function onPointerDown(event) {
    if (!opts.canDraw()) return;
    if (event.ctrlKey || event.shiftKey) return;
    if (draw.activePointer !== null) return;
    if (event.pointerType === "mouse" && event.button !== 0) return;
    hideHelp();
    const point = pointFromEvent(event);
    draw.activePointer = event.pointerId;
    const stroke = {
      tool: draw.tool,
      color: draw.color,
      size: draw.size,
      points: [point],
      painted: 0,
    };
    draw.active = stroke;
    draw.strokes.push(stroke);
    try {
      canvas.setPointerCapture(event.pointerId);
    } catch (error) {
      /* synthetic pointer */
    }
    paint(stroke, 0);
    stroke.painted = 1;
    event.preventDefault();
  }

  function onPointerMove(event) {
    const stroke = draw.active;
    if (!stroke || event.pointerId !== draw.activePointer) return;
    event.preventDefault();
    // Caneta no ar ou botão solto: o pointerup se perdeu, e o traço não pode continuar.
    if ((event.buttons & 1) === 0) {
      finishStroke();
      return;
    }
    const coalesced =
      typeof event.getCoalescedEvents === "function" ? event.getCoalescedEvents() : [];
    const events = coalesced.length ? coalesced : [event];
    for (const item of events) {
      const point = pointFromEvent(item);
      const last = stroke.points[stroke.points.length - 1];
      if (Math.hypot(point.x - last.x, point.y - last.y) < 0.5) continue;
      stroke.points.push(point);
    }
    if (stroke.points.length > 1) paintTail(stroke);
  }

  function onPointerUp(event) {
    const stroke = draw.active;
    if (!stroke || event.pointerId !== draw.activePointer) return;
    const point = pointFromEvent(event);
    const last = stroke.points[stroke.points.length - 1];
    if (Math.hypot(point.x - last.x, point.y - last.y) > 0.1) {
      stroke.points.push(point);
    }
    if (stroke.points.length > 1) paintTail(stroke);
    finishStroke();
    event.preventDefault();
  }

  function finishStroke() {
    if (draw.active === null) return;
    const stroke = draw.active;
    if (stroke.points.length > 1 && stroke.painted < stroke.points.length) {
      paintTail(stroke);
    }
    const pointerId = draw.activePointer;
    draw.active = null;
    draw.activePointer = null;
    if (pointerId !== null) {
      try {
        canvas.releasePointerCapture(pointerId);
      } catch (error) {
        /* nothing */
      }
    }
  }

  function clearCanvas() {
    if (!draw.strokes.length) return;
    draw.cleared = draw.strokes;
    draw.strokes = [];
    redraw();
  }

  function reset() {
    if (draw.strokes.length) draw.cleared = draw.strokes;
    draw.strokes = [];
    redraw();
  }

  function undo() {
    if (draw.strokes.length) {
      draw.strokes.pop();
    } else if (draw.cleared) {
      draw.strokes = draw.cleared;
      draw.cleared = null;
    } else {
      return;
    }
    redraw();
  }

  function setColor(color) {
    draw.color = color;
    if (draw.tool === "borracha") draw.tool = "médio";
    syncToolbar();
    showToolbar();
  }

  function setTool(name) {
    const item = TOOLS.find(([label]) => label === name);
    if (!item) return;
    draw.tool = item[0];
    draw.size = item[1];
    syncToolbar();
    showToolbar();
  }

  // ---- toolbar ------------------------------------------------------

  function buildToolbar() {
    for (const [name, color] of COLORS) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "swatch";
      button.title = name;
      button.dataset.color = color;
      button.style.background = color;
      button.addEventListener("click", () => setColor(color));
      colorBox.appendChild(button);
    }

    for (const [name, size] of TOOLS) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "tool";
      button.dataset.tool = name;
      if (LINE_TOOLS.includes(name)) {
        // the pen is shown, not named: a stroke as thick as the one it draws
        const stroke = document.createElement("span");
        stroke.className = "stroke";
        stroke.style.height = `${size}px`;
        button.appendChild(stroke);
        button.setAttribute("aria-label", name);
      } else {
        button.textContent = name;
      }
      button.title = `${name} (${size}px)`;
      button.addEventListener("click", () => setTool(name));
      toolBox.appendChild(button);
    }

    toolbar.addEventListener("click", (event) => {
      const button = event.target.closest("button[data-action]");
      if (!button) return;
      if (button.dataset.action === "undo") undo();
      if (button.dataset.action === "clear") clearCanvas();
      showToolbar();
    });

    toolbar.addEventListener("pointerenter", () => {
      clearTimeout(draw.toolbarTimer);
    });
    toolbar.addEventListener("pointerleave", () => {
      showToolbar();
    });
  }

  function syncToolbar() {
    for (const button of colorBox.querySelectorAll("button")) {
      button.classList.toggle("is-selected", button.dataset.color === draw.color);
    }
    for (const button of toolBox.querySelectorAll("button")) {
      const name = button.dataset.tool;
      const selected = name === draw.tool;
      button.classList.toggle("is-selected", selected);
      // [ and ] change the thickness of the pen in hand
      const stroke = button.querySelector(".stroke");
      if (stroke) stroke.style.height = `${selected ? draw.size : DEFAULT_SIZE[name]}px`;
    }
  }

  function showToolbar(auto = true) {
    if (opts.suppressToolbar()) return;
    toolbar.classList.add("is-visible");
    toolbar.setAttribute("aria-hidden", "false");
    clearTimeout(draw.toolbarTimer);
    if (auto) {
      draw.toolbarTimer = setTimeout(() => {
        if (!toolbar.matches(":hover")) hideToolbar();
      }, 3500);
    }
  }

  function hideToolbar() {
    toolbar.classList.remove("is-visible");
    toolbar.setAttribute("aria-hidden", "true");
  }

  function toggleToolbar() {
    if (toolbar.classList.contains("is-visible")) hideToolbar();
    else showToolbar();
  }

  function showHelp(auto = true) {
    if (opts.suppressToolbar()) return;
    help.classList.add("is-visible");
    clearTimeout(draw.helpTimer);
    if (auto) draw.helpTimer = setTimeout(hideHelp, 6000);
  }

  function hideHelp() {
    help.classList.remove("is-visible");
  }

  // ---- keyboard -----------------------------------------------------

  function handleKey(event) {
    if (event.key === "Tab") {
      event.preventDefault();
      toggleToolbar();
      return true;
    }
    if (event.key === "Escape") {
      hideToolbar();
      hideHelp();
      return true;
    }
    if (event.key === "h" || event.key === "H") {
      showHelp();
      return true;
    }
    if (event.key === "c" || event.key === "C") {
      clearCanvas();
      return true;
    }
    if ((event.key === "z" || event.key === "Z") || (event.ctrlKey && event.key === "z")) {
      event.preventDefault();
      undo();
      return true;
    }
    if (event.key === "[") {
      draw.size = Math.max(1, draw.size - 1);
      syncToolbar();
      showToolbar();
      return true;
    }
    if (event.key === "]") {
      draw.size = Math.min(48, draw.size + 1);
      syncToolbar();
      showToolbar();
      return true;
    }
    if (event.key >= "1" && event.key <= "6") {
      setColor(COLORS[Number(event.key) - 1][1]);
      return true;
    }
    if (event.key === "p" || event.key === "P") {
      const order = ["fino", "médio", "grosso", "marca"];
      const index = order.indexOf(draw.tool);
      setTool(order[(index + 1) % order.length]);
      return true;
    }
    if (event.key === "e" || event.key === "E") {
      setTool("borracha");
      return true;
    }
    return false;
  }

  // ---- wiring -------------------------------------------------------

  function init(options) {
    opts = { ...opts, ...(options || {}) };
    canvas = document.getElementById("canvas");
    ctx = canvas.getContext("2d", { alpha: true });
    toolbar = document.getElementById("toolbar");
    colorBox = document.getElementById("colors");
    toolBox = document.getElementById("tools");
    help = document.getElementById("help");

    buildToolbar();
    canvas.addEventListener("pointerdown", onPointerDown);
    canvas.addEventListener("pointermove", onPointerMove);
    canvas.addEventListener("pointerup", onPointerUp);
    canvas.addEventListener("pointercancel", onPointerUp);
    canvas.addEventListener("contextmenu", (event) => event.preventDefault());
    window.addEventListener("resize", resize);
    window.addEventListener("pointermove", (event) => {
      if (!opts.canDraw()) return;
      if (event.clientY > window.innerHeight - 130) showToolbar();
    });
    window.addEventListener("blur", () => finishStroke());

    resize();
    syncToolbar();
    showToolbar();
    showHelp();
  }

  window.TeachDraw = {
    init,
    handleKey,
    hideHelp,
    hideToolbar,
    showHelp,
    showToolbar,
    clear: clearCanvas,
    reset,
    undo,
  };
})();
