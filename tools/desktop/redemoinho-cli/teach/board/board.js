"use strict";

/*
 * Board shell: server state, media, animations and keys. The board never
 * paints the vignette or the pause: those live in the curtain (/curtain).
 * The canvas belongs to draw.js.
 */
(() => {
  const stage = document.getElementById("stage");
  const canvas = document.getElementById("canvas");
  const mediaImage = document.getElementById("media-image");
  const sceneLabel = document.getElementById("scene-label");
  const mediaVideo = document.getElementById("media-video");
  const mediaAnim = document.getElementById("media-anim");

  const READY_TIMEOUT_MS = 600;
  const FADE_MS = 75;

  const state = {
    mode: "draw",
    drawing: false,
    media: "",
    mediaUrl: "",
    mediaName: "",
    program: { kind: "camera" },
    version: -1,
    transition: undefined,
  };
  let ackedVersion = -1;
  let queue = Promise.resolve();
  let curtainSeq = -1; // only to keep the long-poll quiet; the curtain owns it

  // ---- media / server ----------------------------------------------

  async function json(url, payload) {
    const response = await fetch(url, {
      method: payload ? "POST" : "GET",
      headers: payload ? { "Content-Type": "application/json" } : {},
      body: payload ? JSON.stringify(payload) : undefined,
      cache: "no-store",
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || response.statusText);
    return data;
  }

  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const frames = () =>
    new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));

  function withTimeout(promise) {
    return Promise.race([promise.catch(() => {}), sleep(READY_TIMEOUT_MS)]);
  }

  function hideMedia() {
    mediaImage.hidden = true;
    mediaVideo.hidden = true;
    mediaVideo.pause();
    mediaAnim.hidden = true;
    mediaAnim.src = "about:blank";
    state.mediaName = "";
  }

  // Returns a promise that settles when the media is ready to be seen.
  function loadMedia(name, url) {
    if (!name || !url) {
      hideMedia();
      return Promise.resolve();
    }
    if (name.startsWith("anim:")) {
      if (state.mediaName === name && !mediaAnim.hidden) return Promise.resolve();
      state.mediaName = name;
      mediaImage.hidden = true;
      mediaVideo.pause();
      mediaVideo.hidden = true;
      mediaAnim.hidden = false;
      const loaded = new Promise((resolve) =>
        mediaAnim.addEventListener("load", resolve, { once: true })
      );
      mediaAnim.src = url;
      return withTimeout(loaded);
    }
    if (state.mediaName === name && (!mediaImage.hidden || !mediaVideo.hidden)) {
      return Promise.resolve();
    }
    state.mediaName = name;
    mediaAnim.hidden = true;
    mediaAnim.src = "about:blank";
    if (/\.(mp4|webm|mov|m4v)$/i.test(name)) {
      mediaImage.hidden = true;
      mediaVideo.hidden = false;
      const loaded = new Promise((resolve) =>
        mediaVideo.addEventListener("loadeddata", resolve, { once: true })
      );
      mediaVideo.src = url;
      mediaVideo.currentTime = 0;
      mediaVideo.play().catch(() => {});
      return withTimeout(loaded);
    }
    mediaVideo.pause();
    mediaVideo.hidden = true;
    mediaImage.hidden = false;
    mediaImage.src = url;
    return withTimeout(mediaImage.decode());
  }

  async function paint(data, fade) {
    // Movement event: every transition (server counter) clears the ink and
    // restarts animation and camera. Pause is not a transition.
    const transition = data.transition || 0;
    if (transition !== state.transition) {
      state.transition = transition;
      TeachDraw.reset();
      const api = stageApi();
      if (api && api.restart) api.restart();
    }

    state.mode = data.mode === "media" ? "media" : "draw";
    state.drawing = Boolean(data.drawing);
    state.media = data.media || "";
    state.mediaUrl = data.media_url || "";
    state.program = data.program || { kind: "camera" };
    state.version = data.version;

    if (!state.drawing) {
      TeachDraw.hideToolbar();
      TeachDraw.hideHelp();
    }

    const wanted = state.mode === "media" && state.media ? state.media : "";
    const visible = !mediaImage.hidden || !mediaVideo.hidden || !mediaAnim.hidden;
    const crossfade = fade && wanted && visible && wanted !== state.mediaName;
    if (crossfade) {
      stage.classList.add("is-fading");
      await sleep(FADE_MS);
    }
    if (wanted) await loadMedia(state.media, state.mediaUrl);
    else hideMedia();
    // OBS hides the Ink layer while the camera is full, so this label never reaches the recording
    sceneLabel.hidden = state.program.kind !== "camera";
    await frames();
    if (crossfade) {
      stage.classList.remove("is-fading");
    }
    if (state.version !== ackedVersion) {
      ackedVersion = state.version;
      json("/api/ack", { client: "board", version: state.version }).catch(() => {});
    }
  }

  // States are painted one at a time, in order.
  function applyState(data, fade = false) {
    if (!data || typeof data.version !== "number") return Promise.resolve();
    queue = queue
      .then(() => {
        if (data.version === state.version && (data.transition || 0) === state.transition) return;
        return paint(data, fade);
      })
      .catch((error) => console.error(error));
    return queue;
  }

  async function loop() {
    for (;;) {
      try {
        const controller = new AbortController();
        const abort = setTimeout(() => controller.abort(), 25000);
        const response = await fetch(`/api/wait?since=${state.version}&seq=${curtainSeq}`, {
          cache: "no-store",
          signal: controller.signal,
        });
        clearTimeout(abort);
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || response.statusText);
        if (data.curtain && typeof data.curtain.seq === "number") curtainSeq = data.curtain.seq;
        await applyState(data);
      } catch (error) {
        await sleep(300); // the server may be restarting; keep the last frame
      }
    }
  }

  async function stepMedia(delta) {
    try {
      await applyState(await json("/api/media/step", { delta }), true);
    } catch (error) {
      console.error(error);
    }
  }

  // ---- 3D stage direction ------------------------------------------

  function stageApi() {
    if (state.mode !== "media" || mediaAnim.hidden) return null;
    try {
      return mediaAnim.contentWindow.TeachStage || null;
    } catch (error) {
      return null;
    }
  }

  const gesture = { active: false, id: null, mode: "", x: 0, y: 0 };

  function endGesture(event) {
    if (!gesture.active) return;
    if (event && event.pointerId !== gesture.id) return;
    gesture.active = false;
    if (gesture.id !== null) {
      try {
        canvas.releasePointerCapture(gesture.id);
      } catch (error) {
        /* synthetic pointer */
      }
    }
    gesture.id = null;
  }

  canvas.addEventListener("pointerdown", (event) => {
    if (!event.ctrlKey && !event.shiftKey) return;
    if (state.mode !== "media" || mediaAnim.hidden) return;
    if (!stageApi()) return;
    event.preventDefault();
    gesture.active = true;
    gesture.id = event.pointerId;
    gesture.mode = event.ctrlKey ? "orbit" : "pan";
    gesture.x = event.clientX;
    gesture.y = event.clientY;
    try {
      canvas.setPointerCapture(event.pointerId);
    } catch (error) {
      /* synthetic pointer */
    }
  });

  canvas.addEventListener("pointermove", (event) => {
    if (!gesture.active || event.pointerId !== gesture.id) return;
    const dx = event.clientX - gesture.x;
    const dy = event.clientY - gesture.y;
    gesture.x = event.clientX;
    gesture.y = event.clientY;
    const api = stageApi();
    if (!api) return;
    if (gesture.mode === "orbit") api.orbit(dx, dy);
    else api.pan(dx, dy);
    event.preventDefault();
  });

  canvas.addEventListener("pointerup", endGesture);
  canvas.addEventListener("pointercancel", endGesture);
  window.addEventListener("blur", () => endGesture());

  // ---- keyboard -----------------------------------------------------

  window.addEventListener("keydown", (event) => {
    const kind = state.program.kind;
    const forward = ["ArrowRight", "ArrowDown", "PageDown"].includes(event.key);
    const backward = ["ArrowLeft", "ArrowUp", "PageUp"].includes(event.key);
    if ((forward || backward) && kind === "media") {
      event.preventDefault();
      const delta = forward ? 1 : -1;
      stepMedia(delta);
      return;
    }

    if (event.key === " ") {
      const api = stageApi();
      if (api) {
        event.preventDefault();
        api.togglePause();
        return;
      }
    }

    if (event.ctrlKey && event.key === "0") {
      event.preventDefault();
      const api = stageApi();
      if (api) api.resetCamera();
      return;
    }

    if (event.ctrlKey && event.key === "Backspace") {
      const api = stageApi();
      if (api) {
        event.preventDefault();
        // Ctrl+Backspace: soft reset (volta suave ao home); +Shift: hard reset.
        if (event.shiftKey) api.hardReset();
        else api.softReset();
        return;
      }
    }

    if (event.key === " " && !mediaVideo.hidden) {
      event.preventDefault();
      if (mediaVideo.paused) mediaVideo.play().catch(() => {});
      else mediaVideo.pause();
      return;
    }

    TeachDraw.handleKey(event);
  });

  // ---- wiring -------------------------------------------------------

  mediaVideo.addEventListener("error", hideMedia);

  TeachDraw.init({
    // The ink is a layer of its own: it can be used over media and drawing
    // scenes. The menu, however, only belongs to the drawing scene.
    canDraw: () => true,
    suppressToolbar: () => !state.drawing,
  });
  loop();
})();
