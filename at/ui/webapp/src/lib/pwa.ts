// pwa — the installable shell's own door: it registers the Service Worker,
// keeps it in step with the server, and holds the EXTENSION POINT where the
// offline resources of items 23 and 24 plug in (nothing is invented here).
//
// The shell loads the instance's own URL (`start_url` "/" is relative to the
// origin that served it) and authentication is the PORTAL's (the external identity provider): the
// manifest link asks with `crossorigin="use-credentials"` (index.html) so the
// portal cookie goes with it, and no token of AT's own exists.

export interface OfflineResource {
  /** Stable key, so a resource is registered once. */
  key: string;
  /** Called once the Service Worker is ready to take it. */
  attach: (registration: ServiceWorkerRegistration) => void | Promise<void>;
}

const resources = new Map<string, OfflineResource>();

/** Items 23 and 24 call this to join the shell; the shell only calls `attach`. */
export function registerOfflineResource(resource: OfflineResource): void {
  resources.set(resource.key, resource);
}

export function offlineResourceKeys(): string[] {
  return [...resources.keys()];
}

async function attachAll(registration: ServiceWorkerRegistration): Promise<void> {
  for (const resource of resources.values()) {
    try {
      await resource.attach(registration);
    } catch {
      // One resource failing must not take the shell down with it.
    }
  }
}

/** Registers the worker and keeps it updated with the server. */
export function startShell(): void {
  if (!("serviceWorker" in navigator)) return;
  navigator.serviceWorker.register("/sw.js").then(registration => {
    void attachAll(registration);
    // A new build on the server: ask for the worker again whenever the app
    // comes back to the foreground. The worker takes over by itself
    // (`skipWaiting` + `clients.claim` in `sw.js`).
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible") void registration.update();
    });
  }, () => undefined);
}
