// The page's LISTENERS and the entrance: what the shell installs once it is
// mounted.

import { whenRefused } from "./api";
import { enter, lost, session } from "./session";
import { word } from "./store";
import { setTrail } from "./views";
import { watchSystem } from "./theme";
import { applyNav } from "./nav";
import { watchNarrow } from "./breakpoint";
import { popStack, closePop } from "./pop";

export async function installListeners(): Promise<void> {
  // The browser's menu stays OFF on the whole page: a row that is not a target
  // opens nothing — not the native menu either.
  document.addEventListener("contextmenu", ev => ev.preventDefault());
  // One door only to close the open pop-up: the click outside and Escape.
  document.addEventListener("click", () => {
    closePop();
  });
  // ESCAPE closes the open pop-up, and nothing else reads it.
  document.addEventListener("keydown", ev => {
    if (ev.key === "Escape" && popStack.length) closePop();
  });

  // The SIDE of the theme is the only choice the SYSTEM changes underneath.
  watchSystem();
  applyNav();
  // THE WIDTH the tables read (`breakpoint.ts`): a narrow screen drops columns.
  watchNarrow();

  // A 401 under a running page is the session gone — the server was restarted
  // under it — and what it costs is the ENTRANCE coming back, never a page
  // full of "401 Unauthorized".
  whenRefused(lost);

  // WHO IS IN, before anything else: `/api/state` is refused to whoever is not,
  // and the words the entrance draws with arrive in this same answer.
  try {
    await enter();
  } catch (err) {
    // A server that did not answer has no entrance to draw and no words to draw
    // it with: the page falls back to the shell it drew before there was an
    // entrance, and the head carries what happened.
    session.auth = false;
    session.ready = true;
    setTrail(word("error") + " " + (err as Error).message);
  }
}
