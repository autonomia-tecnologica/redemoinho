import { form } from "./form.js";
import { steps } from "./steps.js";
import { arrangement } from "./arrangement.js";
import { text } from "./text.js";

const hash = new URLSearchParams(location.hash.slice(1)).get("t");
if (hash) sessionStorage.setItem("token", hash);
history.replaceState(null, "", "/");
const token = sessionStorage.getItem("token") || "";
const widgets = { form, steps, arrangement, text };
const $ = (id) => document.getElementById(id);

export function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

async function call(path, method = "GET", body) {
  const headers = { "X-Redemoinho-Token": token };
  if (body) headers["Content-Type"] = "application/json";
  const response = await fetch(path, { method, headers, body: body && JSON.stringify(body) });
  const data = await response.json().catch(() => ({}));
  return { status: response.status, data };
}

async function start() {
  const loaded = await call("/api/page");
  if (loaded.status !== 200) return;
  const { page } = loaded.data;
  let { values, revision } = loaded.data;
  let saved = JSON.stringify(values);
  let state = (await call("/api/state")).data;
  const views = [];
  const context = {
    element,
    get values() { return values; },
    get state() { return state; },
    changed() { refresh(); },
    async act(id, payload = {}) {
      const result = await call(`/api/actions/${id}`, "POST", payload);
      $("message").textContent = result.data.message || "";
      return result;
    },
  };

  function refresh() {
    const dirty = JSON.stringify(values) !== saved;
    $("save").disabled = $("discard").disabled = !dirty;
    views.forEach((view) => view.update());
  }

  document.title = $("title").textContent = page.title;
  $("save").textContent = page.labels.save;
  $("discard").textContent = page.labels.discard;
  for (const section of page.sections) {
    const card = element("section");
    card.id = section.id;
    card.append(element("h2", section.title));
    views.push(widgets[section.type](card, section, context));
    $("sections").append(card);
    const link = element("a", section.title);
    link.href = `#${section.id}`;
    $("nav").append(link);
  }
  $("discard").onclick = () => { values = JSON.parse(saved); $("message").textContent = ""; refresh(); };
  $("save").onclick = async () => {
    const result = await call("/api/config", "PUT", { revision, values });
    if (result.status === 200) {
      revision = result.data.revision;
      saved = JSON.stringify(values);
      $("message").textContent = page.labels.saved;
    } else {
      $("message").textContent = result.status === 409 ? page.labels.stale : result.data.error;
    }
    refresh();
  };
  refresh();
  setInterval(async () => {
    try {
      state = (await call("/api/state")).data;
      $("service").textContent = `${page.labels.service}: ${state.service}`;
      views.forEach((view) => view.poll && view.poll());
    } catch {
      $("message").textContent = page.labels.closed;
    }
  }, 2000);
}

start();
