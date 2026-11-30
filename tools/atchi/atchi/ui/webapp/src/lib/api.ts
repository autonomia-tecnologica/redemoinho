// api — the page's two network doors, and nothing else.

// WHAT A 401 MEANS. A refused request is not an error the page has to invent a
// word for — it says the session is gone, and the one way it goes is the server
// restarting under a page that is still open. Whoever listens puts the entrance
// back. It is a REGISTRATION and not an import: `api` is the floor, and the
// session is a floor above it.
let refusal: (() => void) | null = null;

export function whenRefused(handler: () => void): void {
  refusal = handler;
}

// The one place a refused answer is noticed, so that both doors hear it.
function refused(status: number): void {
  if (status === 401 && refusal) refusal();
}

export async function api<T = unknown>(path: string): Promise<T> {
  const response = await fetch(path, { headers: { Accept: "application/json" } });
  if (!response.ok) {
    refused(response.status);
    // The SERVER's message when it sent one, the same way the write door reads
    // it: a route refused by the ceiling says WHICH permission is missing (item
    // 11), and the page invents no word of its own (§3).
    const data = await response.json().catch(() => null);
    throw new Error((data && data.error) || response.status + " " + response.statusText);
  }
  return (await response.json()) as T;
}

// A WRITE. The body travels as JSON, and that is not a detail: a page from
// another origin can only send text/plain, urlencoded or multipart, so this
// content type is what the server uses to tell a write of ours from a foreign
// page's. The SERVER's message is what the person reads when it refuses — the
// page invents no word of its own.
export async function post<T = unknown>(path: string, body: unknown): Promise<T> {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify(body),
  });
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    refused(response.status);
    throw new Error((data && data.error) || response.status + " " + response.statusText);
  }
  return data as T;
}
