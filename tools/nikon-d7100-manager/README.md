# nikon-d7100-manager

Reads and compares the settings a Nikon DSLR exposes over USB (PTP, through `gphoto2`).
Built for the D7100, but nothing in the code is tied to the model.

Requires `gphoto2` in the PATH. Defaults live in `config.json`; arguments override them.

```
python3 -I nikon_manager.py detect
python3 -I nikon_manager.py dump [-o data/name.json]   # read-only
python3 -I nikon_manager.py diff data/a.json data/b.json
python3 -I nikon_manager.py restore data/a.json [--apply]  # dry run without --apply
python3 -I nikon_manager.py sync-clock [--apply]           # dry run without --apply
python3 -I nikon_manager.py save-profile NAME [--from dump.json]  # video subset (config profile_keys)
python3 -I nikon_manager.py apply NAME [--apply]           # restores profiles/NAME.json
```

`dump` is read-only and skips `/main/actions` (commands, not settings). Dumps go to `data/`.

## Finding the Picture Control

gphoto2 names no Picture Control property; it may be one of the unnamed `/main/other/dXXX`.
Method: dump, change only the Picture Control on the camera, dump again, `diff`.

## Restore

Applies only what differs from the camera, in order (`restore_first` in `config.json`), and
reports applied, failed and skipped (read-only in the current mode). The clock and the tilt
sensor are never restored from a dump (`restore_exclude`); instead, with
`sync_clock_on_restore`, the clock is set to this PC's time at the end.

## What we learned about the D7100 (keep in sync with the code)

- **Picture Control** is `/main/other/d200` (writable): `1` Standard, `2` Neutral; `3`-`6` are
  presumably Vivid, Monochrome, Portrait, Landscape and `201`-`209` custom C-1..C-9 (unconfirmed).
  The fine adjustments (sharpening, contrast...) are not exposed; `d201` is read-only.
- Picture Control does **not** hold ISO, white balance, shutter or aperture; those are separate
  properties and all of them are in the profile (`profile_keys`).
- **Movie ISO, shutter and aperture are read-only** until, in ONE gphoto2 session, we set
  `applicationmode=1`, start the `viewfinder`, wait ~2 s, then write. The unlock ends with the
  session, the written value stays on the camera. `apply_live_view_props` does this
  (`live_view_props` in `config.json`).
- **White balance by Kelvin**: set `whitebalance` to `Color Temperature`, then `d01e` to an index
  0-30 (31 steps, 2500-10000 K, index 20 = 5000 K, index 10 = 3330 K; the mapping is inferred).
- The camera can only be written to in exposure mode **M** for movie ISO and shutter.
- Volatile values (clock, tilt sensor) are never restored; the clock is synced to the PC.
- A file manager (gvfs/kio) can hold the USB interface; gphoto2 then fails with
  "Could not claim the USB device".

## Next

- Named profiles (e.g. video 1080p 29.97) applied with one command.
- Manual: https://cdn-10.nikon-cdn.com/pdf/manuals/dslr/D7100_PB.pdf (exact menu names).

User-facing text is in `locales/` (pt-BR).
