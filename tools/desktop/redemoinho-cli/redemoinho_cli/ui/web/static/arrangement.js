// Monitors come from the system and are only drawn; the target is what moves.
const SVG = "http://www.w3.org/2000/svg";
const EDGES = ["top", "bottom", "left", "right"];
const SNAP = 24;
const MIN_MM = 50;
const MAX_MM = 2000;

const horizontal = (edge) => edge === "top" || edge === "bottom";
const round = (value) => Math.round(value * 10) / 10;
const shown = (value) => Math.round(value * 10) / 10;

export function arrangement(card, section, context) {
  const labels = section.labels;
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("class", "arrangement");
  const list = context.element("div", undefined, "screens");
  card.append(svg, list, context.element("p", labels.help, "note"));
  const screens = () => context.values.target.screens || (context.values.target.screens = []);
  const monitors = () => context.state.monitors.map((item) => ({
    ...item, width_mm: item.width_mm || context.values.crossing.monitor_width_mm || 597,
  }));
  const anchor = () => monitors().find((item) => item.name === context.values.crossing.output) || monitors()[0];
  const scale = (monitor, edge) => horizontal(edge)
    ? monitor.width_mm / monitor.width
    : (monitor.height_mm || monitor.width_mm * monitor.height / monitor.width) / monitor.height;

  function box() {
    const { target, crossing } = context.values;
    const monitor = anchor();
    const mm = scale(monitor, crossing.edge);
    const width = target.width_mm / mm;
    const height = target.height_mm / mm;
    const offset = target.offset_mm / mm;
    const place = {
      bottom: [monitor.x + offset, monitor.y + monitor.height],
      top: [monitor.x + offset, monitor.y - height],
      right: [monitor.x + monitor.width, monitor.y + offset],
      left: [monitor.x - width, monitor.y + offset],
    }[crossing.edge];
    return { x: place[0], y: place[1], width, height, monitor, mm };
  }

  function screenBox(index) {
    const main = box();
    if (index === undefined || index < 0) return main;
    const screen = screens()[index];
    return {
      x: main.x + screen.x_mm / main.mm,
      y: main.y + screen.y_mm / main.mm,
      width: screen.width_mm / main.mm,
      height: screen.height_mm / main.mm,
      monitor: main.monitor,
      mm: main.mm,
    };
  }

  // The stretch where screen and target share the edge, in millimetres.
  function shared() {
    const { target, crossing } = context.values;
    const monitor = anchor();
    const side = horizontal(crossing.edge) ? monitor.width : monitor.height;
    const length = horizontal(crossing.edge) ? target.width_mm : target.height_mm;
    return [Math.max(0, target.offset_mm), Math.min(side * scale(monitor, crossing.edge), target.offset_mm + length)];
  }

  function fill() {
    const [start, end] = shared();
    context.values.crossing.from_mm = round(start);
    context.values.crossing.to_mm = round(Math.max(start, end));
  }

  function outer(monitor, edge) {
    return !monitors().some((other) => {
      if (other.name === monitor.name) return false;
      const touching = {
        bottom: other.y === monitor.y + monitor.height, top: other.y + other.height === monitor.y,
        right: other.x === monitor.x + monitor.width, left: other.x + other.width === monitor.x,
      }[edge];
      const overlap = horizontal(edge)
        ? other.x < monitor.x + monitor.width && monitor.x < other.x + other.width
        : other.y < monitor.y + monitor.height && monitor.y < other.y + other.height;
      return touching && overlap;
    });
  }

  // Sticks the target to the nearest outer edge around the point where its centre is.
  function moveTo(cx, cy, free) {
    let best;
    for (const monitor of monitors()) {
      for (const edge of EDGES.filter((item) => outer(monitor, item))) {
        const x = horizontal(edge) ? Math.min(Math.max(cx, monitor.x), monitor.x + monitor.width)
          : monitor.x + (edge === "right" ? monitor.width : 0);
        const y = !horizontal(edge) ? Math.min(Math.max(cy, monitor.y), monitor.y + monitor.height)
          : monitor.y + (edge === "bottom" ? monitor.height : 0);
        const distance = Math.hypot(cx - x, cy - y);
        if (!best || distance < best.distance) best = { monitor, edge, distance };
      }
    }
    const { monitor, edge } = best;
    const { target, crossing } = context.values;
    crossing.output = monitor.name;
    crossing.edge = edge;
    const mm = scale(monitor, edge);
    const side = horizontal(edge) ? monitor.width : monitor.height;
    const length = (horizontal(edge) ? target.width_mm : target.height_mm) / mm;
    let start = (horizontal(edge) ? cx - monitor.x : cy - monitor.y) - length / 2;
    start = Math.min(Math.max(start, 20 - length), side - 20);
    if (!free) {
      for (const stop of [0, (side - length) / 2, side - length]) {
        if (Math.abs(start - stop) < SNAP) start = stop;
      }
    }
    target.offset_mm = round(start * mm);
    fill();
    context.changed();
  }

  function moveScreen(index, cx, cy, free) {
    const main = box();
    const screen = screens()[index];
    const width = screen.width_mm / main.mm;
    const height = screen.height_mm / main.mm;
    let left = cx - width / 2 - main.x;
    let top = cy - height / 2 - main.y;
    if (!free) {
      for (const stop of [0, -width, main.width]) {
        if (Math.abs(left - stop) < SNAP) left = stop;
      }
      for (const stop of [0, -height, main.height]) {
        if (Math.abs(top - stop) < SNAP) top = stop;
      }
    }
    screen.x_mm = round(left * main.mm);
    screen.y_mm = round(top * main.mm);
  }

  function point(event) {
    const at = new DOMPoint(event.clientX, event.clientY).matrixTransform(svg.getScreenCTM().inverse());
    return [at.x, at.y];
  }

  let drag;
  svg.addEventListener("pointerdown", (event) => {
    const kind = event.target.dataset.drag;
    if (!kind) return;
    const [base, rawIndex] = kind.split(":");
    const index = rawIndex === undefined ? undefined : Number(rawIndex);
    const item = index === undefined ? context.values.target : screens()[index];
    const current = screenBox(index);
    const [x, y] = point(event);
    drag = { kind: base, index, dx: current.x + current.width / 2 - x, dy: current.y + current.height / 2 - y,
      ratio: item.height_mm / item.width_mm };
    svg.setPointerCapture(event.pointerId);
  });
  svg.addEventListener("pointerup", () => { drag = undefined; });
  svg.addEventListener("pointermove", (event) => {
    if (!drag) return;
    const [x, y] = point(event);
    const { target, crossing } = context.values;
    const current = screenBox(drag.index);
    if (drag.kind === "move") return moveTo(x + drag.dx, y + drag.dy, event.shiftKey);
    if (drag.kind === "screen-move") return moveScreen(drag.index, x + drag.dx, y + drag.dy, event.shiftKey);
    if (drag.kind === "resize") {
      target.width_mm = round(Math.min(Math.max((x - current.x) * current.mm, MIN_MM), MAX_MM));
      target.height_mm = round(target.width_mm * drag.ratio);
      fill();
    } else if (drag.kind === "screen-resize") {
      const screen = screens()[drag.index];
      screen.width_mm = round(Math.min(Math.max((x - current.x) * current.mm, MIN_MM), MAX_MM));
      screen.height_mm = round(screen.width_mm * drag.ratio);
    } else {
      const along = horizontal(crossing.edge) ? x - current.monitor.x : y - current.monitor.y;
      const [start, end] = shared();
      const value = round(Math.min(Math.max(along * current.mm, start), end));
      if (drag.kind === "from") crossing.from_mm = Math.min(value, round(crossing.to_mm - 10));
      else crossing.to_mm = Math.max(value, round(crossing.from_mm + 10));
    }
    context.changed();
  });
  svg.tabIndex = 0;
  svg.addEventListener("keydown", (event) => {
    const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key];
    if (!step) return;
    event.preventDefault();
    const current = box();
    const size = event.shiftKey ? 10 : 1;
    moveTo(current.x + current.width / 2 + step[0] * size, current.y + current.height / 2 + step[1] * size, true);
  });

  function number(container, label, read, write) {
    const wrap = context.element("label", label);
    const input = context.element("input");
    input.type = "number";
    input.onchange = () => {
      const value = Number(input.value);
      if (!Number.isFinite(value)) return;
      write(value);
      context.changed();
    };
    wrap.append(input);
    container.append(wrap);
    return () => { input.value = shown(read()); };
  }

  function screenCard(title, removeIndex) {
    const panel = context.element("div", undefined, "screen");
    const head = context.element("div", undefined, "screen-head");
    head.append(context.element("h3", title));
    if (removeIndex !== undefined) {
      const remove = context.element("button", labels.remove);
      remove.type = "button";
      remove.onclick = () => { screens().splice(removeIndex, 1); buildFields(); context.changed(); };
      head.append(remove);
    }
    const grid = context.element("div", undefined, "fields");
    panel.append(head, grid);
    list.append(panel);
    return grid;
  }

  let fields = [];
  function buildFields() {
    list.replaceChildren();
    fields = [];
    const main = screenCard(labels.main, undefined);
    fields.push(number(main, labels.width, () => context.values.target.width_mm,
      (value) => { context.values.target.width_mm = value; fill(); }));
    fields.push(number(main, labels.height, () => context.values.target.height_mm,
      (value) => { context.values.target.height_mm = value; fill(); }));
    fields.push(number(main, labels.offset, () => context.values.target.offset_mm,
      (value) => { context.values.target.offset_mm = value; fill(); }));
    fields.push(number(main, labels.from, () => context.values.crossing.from_mm / px(),
      (value) => { context.values.crossing.from_mm = round(value * px()); }));
    fields.push(number(main, labels.to, () => context.values.crossing.to_mm / px(),
      (value) => { context.values.crossing.to_mm = round(value * px()); }));
    screens().forEach((screen, index) => {
      const grid = screenCard(`${labels.screen} ${index + 2}`, index);
      fields.push(number(grid, labels.width, () => screen.width_mm,
        (value) => { screen.width_mm = value; }));
      fields.push(number(grid, labels.height, () => screen.height_mm,
        (value) => { screen.height_mm = value; }));
      fields.push(number(grid, labels.x, () => screen.x_mm,
        (value) => { screen.x_mm = value; }));
      fields.push(number(grid, labels.y, () => screen.y_mm,
        (value) => { screen.y_mm = value; }));
    });
    const add = context.element("button", labels.add);
    add.type = "button";
    add.onclick = () => {
      const target = context.values.target;
      screens().push({ width_mm: target.width_mm, height_mm: target.height_mm,
        x_mm: round(target.width_mm), y_mm: 0 });
      buildFields();
      context.changed();
    };
    list.append(add);
  }
  const px = () => scale(anchor(), context.values.crossing.edge);

  function shape(tag, attributes, className) {
    const node = document.createElementNS(SVG, tag);
    for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
    node.setAttribute("class", className);
    svg.append(node);
    return node;
  }

  function draw() {
    const monitorList = monitors();
    if (!monitorList.length) return;
    const current = box();
    const extras = screens().map((_, index) => screenBox(index));
    const all = [...monitorList, current, ...extras];
    const left = Math.min(...all.map((item) => item.x));
    const top = Math.min(...all.map((item) => item.y));
    const width = Math.max(...all.map((item) => item.x + item.width)) - left;
    const height = Math.max(...all.map((item) => item.y + item.height)) - top;
    const unit = width / 60;
    if (!drag) svg.setAttribute("viewBox", `${left - 4 * unit} ${top - 4 * unit} ${width + 8 * unit} ${height + 8 * unit}`);
    svg.replaceChildren();
    const name = (item, text) => {
      shape("text", { x: item.x + item.width / 2, y: item.y + item.height / 2, "font-size": unit * 2 }, "name").textContent = text;
    };
    for (const item of monitorList) {
      shape("rect", { x: item.x, y: item.y, width: item.width, height: item.height }, "monitor");
      name(item, `${item.name} ${item.width}x${item.height}`);
    }
    const target = shape("rect", { x: current.x, y: current.y, width: current.width, height: current.height }, "target");
    target.dataset.drag = "move";
    name(current, labels.target);
    const corner = shape("rect", { x: current.x + current.width - unit, y: current.y + current.height - unit,
      width: unit * 2, height: unit * 2 }, "handle");
    corner.dataset.drag = "resize";
    extras.forEach((item, index) => {
      const extra = shape("rect", { x: item.x, y: item.y, width: item.width, height: item.height }, "target extra");
      extra.dataset.drag = `screen-move:${index}`;
      name(extra, `${labels.screen} ${index + 2}`);
      const handle = shape("rect", { x: item.x + item.width - unit, y: item.y + item.height - unit,
        width: unit * 2, height: unit * 2 }, "handle");
      handle.dataset.drag = `screen-resize:${index}`;
    });
    const { crossing } = context.values;
    const flat = horizontal(crossing.edge);
    const fixed = flat ? current.monitor.y + (crossing.edge === "bottom" ? current.monitor.height : 0)
      : current.monitor.x + (crossing.edge === "right" ? current.monitor.width : 0);
    const ends = [crossing.from_mm, crossing.to_mm].map((mm) => (flat ? current.monitor.x : current.monitor.y) + mm / current.mm);
    shape("line", flat ? { x1: ends[0], x2: ends[1], y1: fixed, y2: fixed }
      : { y1: ends[0], y2: ends[1], x1: fixed, x2: fixed }, "crossing");
    ["from", "to"].forEach((kind, index) => {
      const handle = shape("circle", { cx: flat ? ends[index] : fixed, cy: flat ? fixed : ends[index], r: unit }, "handle");
      handle.dataset.drag = kind;
    });
  }

  buildFields();
  let seen;
  const view = {
    update() { draw(); fields.forEach((field) => field()); },
    poll() {
      const now = JSON.stringify(context.state.monitors);
      if (now !== seen && !drag) view.update();
      seen = now;
    },
  };
  return view;
}
