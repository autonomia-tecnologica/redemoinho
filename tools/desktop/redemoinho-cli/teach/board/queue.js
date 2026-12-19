"use strict";

/*
 * Board render queue: the newest state wins.
 *
 * The board used to chain every state in a promise, so one slow paint (a hidden window
 * waiting for requestAnimationFrame, a stalled media element) froze the queue and the
 * ink of an old scene stayed on screen. Here a state that arrives during a paint replaces
 * the pending one, every paint has a hard deadline, and a state is acknowledged only
 * after its paint actually finished. The server can then reload the board instead of
 * opening the curtain over stale content.
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.BoardQueue = factory();
})(typeof self !== "undefined" ? self : this, function () {
  function createQueue(options) {
    const paint = options.paint;
    const acknowledge = options.ack || (() => {});
    const paintTimeoutMs = options.paintTimeoutMs || 2500;
    const setTimer = options.setTimer || ((fn, ms) => setTimeout(fn, ms));
    const clearTimer = options.clearTimer || ((handle) => clearTimeout(handle));

    let pending = null;
    let latest = null;
    let lastAcked = null;
    let draining = false;
    let waiters = [];

    function offer(state, fade) {
      latest = state;
      pending = { state, fade };
      const done = new Promise((resolve) => waiters.push(resolve));
      if (!draining) void drain();
      return done;
    }

    function paintOnce(state, fade) {
      return new Promise((resolve) => {
        let done = false;
        const finish = (value) => {
          if (done) return;
          done = true;
          clearTimer(timer);
          resolve(value);
        };
        const timer = setTimer(() => finish(false), paintTimeoutMs);
        Promise.resolve()
          .then(() => paint(state, fade))
          .then(() => finish(true), () => finish(false));
      });
    }

    async function drain() {
      draining = true;
      let painted = true;
      try {
        while (pending) {
          const item = pending;
          pending = null;
          painted = await paintOnce(item.state, item.fade);
        }
        if (painted && latest && latest.version !== lastAcked) {
          lastAcked = latest.version;
          await acknowledge(latest);
        }
      } finally {
        draining = false;
        const ready = waiters;
        waiters = [];
        for (const resolve of ready) resolve();
      }
    }

    return { offer };
  }

  return { createQueue };
});
