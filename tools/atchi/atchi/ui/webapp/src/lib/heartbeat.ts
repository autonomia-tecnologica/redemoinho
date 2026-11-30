// heartbeat — the page's sign of life for the local mode.
//
// The local mode ends its process after IDLE_TIMEOUT (600 s) with no request
// (`atchi/ui/webapp/local.py`). The page keeps it alive with a light GET on
// `/api/session` every HEARTBEAT_MS, and only while the tab is visible: an open
// tab counts as alive, and a closed or hidden one stops beating, so the process
// ends on its own. Nothing here reconnects or streams.
//
// A plain `fetch`, not `api()`: a refused heartbeat must not reach the page's
// refusal handlers, and nothing the heartbeat answers is read.

// 2,5 min: inside the 2–3 min window, and well under the server's 600 s.
export const HEARTBEAT_MS = 150_000;

function beat(): void {
  if (document.visibilityState !== "visible") return;
  fetch("/api/session", { cache: "no-store", credentials: "same-origin" }).catch(
    () => {
      // A server that cannot be reached has nobody to keep alive: nothing to do.
    },
  );
}

export function startHeartbeat(): void {
  window.setInterval(beat, HEARTBEAT_MS);
  // Back in front of the user: beat at once, so a tab that was hidden for a
  // while does not wait out the rest of the interval.
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") beat();
  });
}
