"use strict";

/*
 * Curtain: transparent OBS browser source. It closes (opaque), lets the
 * server swap everything underneath and opens again. Phase logic lives in
 * curtain-core.js; this file only applies what the core asks and acks.
 */
(() => {
  const curtain = document.getElementById("curtain");
  const contentEl = document.getElementById("content");
  const logo = document.getElementById("cover-logo");
  const morse = document.getElementById("morse");
  const pauseArt = document.getElementById("pause-art");

  let version = -1;
  let shownContent = null;
  let swapTimer = null;

  function post(payload) {
    fetch("/api/ack", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(Object.assign({ client: "curtain" }, payload)),
      cache: "no-store",
    }).catch(() => {});
  }

  // Diagnostics: the page runs inside OBS, so the server log is the only window into it.
  function dbg(msg) {
    fetch("/api/ack", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ client: "debug", msg: String(msg) }),
      cache: "no-store",
    }).catch(() => {});
  }
  window.addEventListener("error", (e) => dbg(`error: ${e.message}`));
  window.addEventListener("unhandledrejection", (e) => dbg(`rejection: ${e.reason}`));
  dbg(`loaded ${navigator.userAgent.split(" ").slice(-2).join(" ")} ${innerWidth}x${innerHeight}`);

  function paintContent(content) {
    const kind = content && content.kind ? content.kind : "plain";
    contentEl.dataset.kind = kind;
    // A vinheta é só o logo e o morse; interlúdio não existe ao vivo (vive na edição).
    logo.hidden = kind !== "vignette";
    pauseArt.hidden = kind !== "pause";
    if (kind === "vignette") {
      morse.currentTime = 0;
      morse.play().catch((error) => dbg(`morse: ${error}`));
    } else {
      morse.pause();
    }
  }

  function setContent(content, animate) {
    if (JSON.stringify(content || null) === JSON.stringify(shownContent)) return;
    shownContent = content || null;
    if (swapTimer !== null) clearTimeout(swapTimer);
    swapTimer = null;
    if (!animate) {
      contentEl.classList.remove("is-swapping");
      paintContent(content);
      return;
    }
    contentEl.classList.add("is-swapping");
    swapTimer = setTimeout(() => {
      swapTimer = null;
      paintContent(content);
      contentEl.classList.remove("is-swapping");
    }, 130);
  }

  function probe() {
    const value = parseFloat(getComputedStyle(curtain).getPropertyValue("--r"));
    return Number.isFinite(value) ? value : null;
  }

  const core = CurtainCore.createCurtain({
    now: () => performance.now(),
    setTimer: (fn, ms) => setTimeout(fn, ms),
    clearTimer: (h) => clearTimeout(h),
    probe,
    ack: ({ seq, state }) => {
      curtain.classList.toggle("is-hidden", state === "open");
      dbg(`ack ${state} seq=${seq}`);
      post({ seq, state });
    },
    apply: ({ content, move }) => {
      dbg(`apply kind=${content && content.kind} move=${move ? `${move.shape} ${move.from}->${move.to} ${Math.round(move.ms)}ms` : "none"}`);
      if (!move) {
        const closed = core.phase === "closed" || core.phase === "closing";
        setContent(content, closed);
        return;
      }
      setContent(content, false);
      curtain.classList.remove("is-hidden");
      if (move.restart || curtain.dataset.shape !== move.shape) {
        curtain.style.transition = "none";
        curtain.dataset.shape = move.shape;
        curtain.style.setProperty("--r", String(move.from));
        void curtain.offsetWidth;
      }
      const ease = move.ease === "in" ? "cubic-bezier(0.5, 0, 0.9, 0.6)" : "cubic-bezier(0.1, 0.5, 0.4, 1)";
      curtain.style.transition = `--r ${Math.round(move.ms)}ms ${move.shape === "fade" ? "linear" : ease}`;
      curtain.style.setProperty("--r", String(move.to));
    },
  });

  curtain.addEventListener("transitionend", (event) => {
    if (event.target === curtain && event.propertyName === "--r") core.transitionEnd();
  });

  async function loop() {
    for (;;) {
      try {
        const controller = new AbortController();
        const abort = setTimeout(() => controller.abort(), 25000);
        const seq = core.seq === -Infinity ? -1 : core.seq;
        const response = await fetch(`/api/wait?since=${version}&seq=${seq}`, {
          cache: "no-store",
          signal: controller.signal,
        });
        clearTimeout(abort);
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || response.statusText);
        if (typeof data.version === "number") version = data.version;
        if (data.curtain) {
          dbg(`cmd seq=${data.curtain.seq} want=${data.curtain.want}`);
          core.command(data.curtain);
        }
      } catch (error) {
        await new Promise((resolve) => setTimeout(resolve, 300));
      }
    }
  }

  loop();
})();
