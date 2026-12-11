"use strict";

/*
 * Curtain core: pure phase logic (idle -> closing -> closed -> opening -> open).
 * No DOM, no real timers: the clock and timers are injected, so node --test
 * can drive it. The DOM layer only applies what `apply` receives.
 *
 * Progress model: `c` is how closed the screen is (0 open, 1 closed). The DOM
 * variable --r (0..1) is q = c for shape "disc" (disc grows) and q = 1 - c for
 * "hole" and "fade" (hole grows / opacity drops). A reversal keeps the shape
 * and just retraces, so there is never a jump.
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.CurtainCore = factory();
})(typeof self !== "undefined" ? self : this, function () {
  const FALLBACK_MS = 50;

  function same(a, b) {
    return JSON.stringify(a || null) === JSON.stringify(b || null);
  }

  function createCurtain(o) {
    const now = o.now;
    const setTimer = o.setTimer;
    const clearTimer = o.clearTimer;
    const apply = o.apply || (() => {});
    const ack = o.ack || (() => {});
    const probe = o.probe || null; // optional: real q from the DOM, or null

    let seq = -Infinity;
    let want = null;
    let content = null;
    let phase = "idle"; // idle | closing | closed | opening | open
    let shape = "disc";
    let tStart = 0;
    let dur = 0;
    let cStart = 0;
    let cTarget = 0;
    let timer = null;
    let token = 0;
    let pending = []; // seqs waiting for the current move to finish
    const acked = new Set();

    const toQ = (c, sh) => (sh === "disc" ? c : 1 - c);
    const fromQ = (q, sh) => (sh === "disc" ? q : 1 - q);

    function currentC() {
      if (phase === "closed") return 1;
      if (phase === "open" || phase === "idle") return 0;
      if (probe) {
        const q = probe();
        if (typeof q === "number" && isFinite(q)) return fromQ(Math.min(1, Math.max(0, q)), shape);
      }
      if (dur <= 0) return cTarget;
      const p = Math.min(1, Math.max(0, (now() - tStart) / dur));
      return cStart + (cTarget - cStart) * p;
    }

    function sendAcks(state) {
      for (const s of pending) {
        if (acked.has(s)) continue;
        acked.add(s);
        ack({ seq: s, state });
      }
      pending = [];
    }

    function finish(t) {
      if (t !== token) return;
      if (phase !== "closing" && phase !== "opening") return;
      if (timer !== null) clearTimer(timer);
      timer = null;
      phase = want === "closed" ? "closed" : "open";
      sendAcks(want === "closed" ? "closed" : "open");
    }

    function command(cmd) {
      if (!cmd || typeof cmd.seq !== "number") return;
      if (cmd.seq < seq) return; // stale
      const wantNew = cmd.want === "closed" ? "closed" : "open";
      const contentNew = cmd.content || { kind: "plain" };
      if (cmd.seq === seq && wantNew === want && same(contentNew, content)) return; // repeat

      const first = phase === "idle";
      const direction = wantNew;
      const heading = phase === "closing" ? "closed" : phase === "opening" ? "open" : null;
      const wasWant = want;
      seq = cmd.seq;
      want = wantNew;
      content = contentNew;

      const settledAlready =
        (phase === "closed" && direction === "closed") || (phase === "open" && direction === "open");
      if (settledAlready) {
        pending = [seq];
        apply({ content, move: null });
        sendAcks(direction);
        return;
      }
      if (heading === direction) {
        // Same destination already under way (e.g. content-only change).
        pending.push(seq);
        apply({ content, move: null });
        return;
      }
      void wasWant;

      const settled = phase === "closed" || phase === "open" || phase === "idle";
      const cur = first ? (direction === "closed" ? 1 : 0) : currentC();
      if (settled) {
        shape = direction === "closed" ? "disc" : content.kind === "vignette" ? "fade" : "hole";
      }
      cTarget = direction === "closed" ? 1 : 0;
      const full = direction === "closed" ? Number(cmd.close_ms) : Number(cmd.open_ms);
      const base = isFinite(full) ? full : 0;
      dur = first ? 0 : base * Math.abs(cTarget - cur);
      cStart = cur;
      tStart = now();
      phase = direction === "closed" ? "closing" : "opening";
      pending = [seq];
      token += 1;
      if (timer !== null) clearTimer(timer);
      const t = token;
      timer = setTimer(() => finish(t), dur + FALLBACK_MS);
      apply({
        content,
        move: {
          shape,
          from: toQ(cur, shape),
          to: toQ(cTarget, shape),
          ms: dur,
          ease: direction === "closed" ? "in" : "out",
          restart: settled,
        },
      });
    }

    // DOM reports that the CSS transition ended (ignored if clearly too early).
    function transitionEnd() {
      if (phase !== "closing" && phase !== "opening") return;
      if (now() - tStart < dur * 0.8) return;
      finish(token);
    }

    return {
      command,
      transitionEnd,
      get phase() { return phase; },
      get seq() { return seq; },
      get shape() { return shape; },
    };
  }

  return { createCurtain };
});
