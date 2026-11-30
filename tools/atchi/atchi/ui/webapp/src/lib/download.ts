// download — the save gesture of the sealed files (Cofre).
//
// Ctrl+S, on the open sealed file, is the gesture the viewer answers to save it.

// Whether a keydown is the save gesture. `Ctrl+S` on every platform, and
// `Cmd+S` where the modifier is Meta — the two spellings of one intent.
export function isSaveGesture(event: KeyboardEvent): boolean {
  return (event.ctrlKey || event.metaKey) && !event.altKey && event.key.toLowerCase() === "s";
}
