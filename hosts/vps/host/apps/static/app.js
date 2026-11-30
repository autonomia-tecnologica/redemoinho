// Front da página de aplicações (web e app Android, o mesmo arquivo).
// A lista vem de /api/apps, já filtrada pelo servidor (IP da tailnet). A última lista boa fica
// no localStorage: abre na hora e, sem rede, continua visível com um aviso.
(function () {
  "use strict";

  var API = "/api/apps";
  var CACHE_KEY = "apps:last";
  var HUES = 8;
  // Deep link dos APKs da suíte (redemoinho://<slug>): só faz sentido no Android; no desktop
  // o item não aparece (o app instalado é quem trata o link).
  var IS_ANDROID = /Android/i.test(navigator.userAgent);
  if (IS_ANDROID) {
    document.documentElement.classList.add("android");
  }
  var MSG = {
    loading: "Carregando…",
    emptyTitle: "Nada liberado para você ainda",
    emptyText: "Se achar que deveria ter, fale com o Fulano Exemplo.",
    offline: "Sem conexão com a VPN. Ligue o Tailscale e tente de novo.",
    stale: "Sem conexão: mostrando a última lista.",
  };

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(function () {});
  }

  var box = document.getElementById("lista");
  var input = document.getElementById("busca");
  var list = document.getElementById("apps");
  var status = document.getElementById("resultado");
  var empty = document.getElementById("vazio");
  var emptyTitle = document.getElementById("vazio-titulo");
  var emptyText = document.getElementById("vazio-texto");

  var rows = [];
  var links = [];
  var current = -1;
  var shownAny = false;

  function fold(text) {
    return text.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  }

  // Cor do ícone: fixa por nome (hash simples), sem estado.
  function hue(name) {
    var h = 0;
    for (var i = 0; i < name.length; i++) { h = (h * 31 + name.charCodeAt(i)) >>> 0; }
    return "hue-" + (h % HUES);
  }

  function text(value) {
    return typeof value === "string" && value.trim() ? value.trim() : null;
  }

  function el(tag, cls, content) {
    var node = document.createElement(tag);
    if (cls) { node.className = cls; }
    if (content) { node.textContent = content; }
    return node;
  }

  function showEmpty(title, message) {
    box.hidden = true;
    empty.hidden = false;
    emptyTitle.textContent = title || "";
    emptyTitle.hidden = !title;
    emptyText.textContent = message;
  }

  function isAppLink(href) {
    if (/^https:\/\//.test(href)) { return true; }
    return IS_ANDROID && /^redemoinho:\/\/[a-z0-9-]+$/.test(href);
  }

  // Ícone de destino no fim da linha, escolhido pelo href. Decorativo (aria-hidden): a
  // linha inteira é o alvo, então o span não recebe foco nem vira link por conta própria.
  function rowIcon(href) {
    var icon = el("span", /^https:\/\//.test(href) ? "go go-external" : "go go-app");
    icon.setAttribute("aria-hidden", "true");
    return icon;
  }

  function render(apps) {
    var items = (apps || []).filter(function (a) {
      return a && typeof a.href === "string" && isAppLink(a.href);
    });
    list.textContent = "";
    rows = [];
    links = [];
    current = -1;
    shownAny = true;
    if (!items.length) {
      showEmpty(MSG.emptyTitle, MSG.emptyText);
      return;
    }
    items.forEach(function (a, i) {
      var name = text(a.name) || "";
      var label = text(a.label) || name;
      var desc = text(a.description);
      var li = el("li");
      li.setAttribute("role", "none");
      var link = el("a");
      link.id = "app-" + i;
      link.href = a.href;
      link.setAttribute("role", "option");
      link.setAttribute("aria-selected", "false");
      link.setAttribute("data-search", [label, name, desc].filter(function (p, k, all) {
        return p && all.indexOf(p) === k;
      }).join(" "));
      var letter = label.charAt(0).toUpperCase();
      var icon = el("span", "icon " + hue(name), letter);
      icon.setAttribute("aria-hidden", "true");
      var iconName = text(a.icon);
      if (iconName) {
        // O span é grid: sem limpar o texto, a letra vira um segundo item e
        // aparece ao lado do ícone. Se a imagem falhar, a letra volta.
        icon.textContent = "";
        var img = document.createElement("img");
        img.alt = "";
        img.width = 40;
        img.height = 40;
        img.src = "/icons/" + iconName + ".svg";
        img.loading = "lazy";
        img.addEventListener("error", function () {
          img.remove();
          icon.textContent = letter;
        });
        icon.appendChild(img);
      }
      var body = el("span", "text");
      body.appendChild(el("span", "name", label));
      if (desc) { body.appendChild(el("span", "sub", desc)); }
      link.appendChild(icon);
      link.appendChild(body);
      link.appendChild(rowIcon(a.href));
      li.appendChild(link);
      list.appendChild(li);
      rows.push(li);
      links.push(link);
    });
    empty.hidden = true;
    box.hidden = false;
    filter();
  }

  function visibleIndexes() {
    var out = [];
    rows.forEach(function (row, i) { if (!row.hidden) { out.push(i); } });
    return out;
  }

  function highlight(index) {
    if (current !== -1 && links[current]) {
      links[current].classList.remove("is-active");
      links[current].setAttribute("aria-selected", "false");
    }
    current = index;
    if (current === -1) {
      input.removeAttribute("aria-activedescendant");
      return;
    }
    var link = links[current];
    link.classList.add("is-active");
    link.setAttribute("aria-selected", "true");
    input.setAttribute("aria-activedescendant", link.id);
    link.scrollIntoView({ block: "nearest" });
  }

  function filter() {
    var raw = input.value.trim();
    var terms = fold(raw).split(/\s+/).filter(Boolean);
    highlight(-1);
    var shown = 0;
    links.forEach(function (link, i) {
      var hay = fold(link.getAttribute("data-search") || "");
      var ok = terms.every(function (term) { return hay.indexOf(term) !== -1; });
      rows[i].hidden = !ok;
      if (ok) { shown += 1; }
    });
    if (!terms.length) {
      status.textContent = "";
      return;
    }
    if (!shown) {
      status.textContent = "Nenhum resultado para “" + raw + "”.";
      return;
    }
    highlight(visibleIndexes()[0]);
    status.textContent = shown === 1 ? "1 resultado." : shown + " resultados.";
  }

  input.addEventListener("input", filter);

  input.addEventListener("keydown", function (event) {
    if (event.isComposing) { return; }
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      var visible = visibleIndexes();
      if (!visible.length) { return; }
      var pos = visible.indexOf(current);
      if (event.key === "ArrowDown") {
        pos = pos < 0 ? 0 : Math.min(pos + 1, visible.length - 1);
      } else {
        pos = pos <= 0 ? 0 : pos - 1;
      }
      highlight(visible[pos]);
    } else if (event.key === "Enter") {
      // Com item destacado, abre ele; sem destaque (busca vazia), abre o primeiro visível.
      var target = current !== -1 ? current : visibleIndexes()[0];
      if (target !== undefined) {
        event.preventDefault();
        window.location.assign(links[target].getAttribute("href"));
      }
    } else if (event.key === "Escape") {
      if (input.value) {
        event.preventDefault();
        input.value = "";
        filter();
      }
    }
  });

  function readCache() {
    try {
      var doc = JSON.parse(localStorage.getItem(CACHE_KEY) || "null");
      return doc && Array.isArray(doc.apps) ? doc.apps : null;
    } catch (e) {
      return null;
    }
  }

  function load() {
    var cached = readCache();
    if (cached) {
      render(cached);
    } else {
      status.textContent = MSG.loading;
    }
    fetch(API, { cache: "no-store", headers: { Accept: "application/json" } })
      .then(function (resp) {
        if (!resp.ok) { throw new Error("HTTP " + resp.status); }
        return resp.json();
      })
      .then(function (doc) {
        var apps = Array.isArray(doc.apps) ? doc.apps : [];
        try { localStorage.setItem(CACHE_KEY, JSON.stringify({ apps: apps })); } catch (e) { /* cheio ou bloqueado */ }
        status.textContent = "";
        render(apps);
      })
      .catch(function () {
        if (shownAny && cached) {
          status.textContent = MSG.stale;
        } else {
          status.textContent = "";
          showEmpty(null, MSG.offline);
        }
      });
  }

  load();

  // Ao voltar para a página (app reaberto, aba de volta), busca de novo.
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "visible") { load(); }
  });

  // Foco automático só com ponteiro fino (desktop): no celular abriria o teclado à toa.
  if (window.matchMedia && window.matchMedia("(pointer: fine)").matches) {
    input.focus();
  }
})();
