"""The managed import block of ~/.claude/CLAUDE.md: merge, strip and remove."""
from redemoinho_cli.base.i18n import t
from redemoinho_cli.features.harness import common


# Claude shim: one import line between two markers the installation owns. Text outside the markers is
# the person's and is never rewritten; the block itself is replaced in place, so a second run is a no-op.
# The old layout's markers are still recognized and upgraded in place.
SHIM_START = ">>> ai-workspace harness >>>"


SHIM_END = "<<< ai-workspace harness <<<"
LEGACY_SHIM_START = ">>> ai-tmux-workspace harness >>>"  # legacy marker, upgraded in place
LEGACY_SHIM_END = "<<< ai-tmux-workspace harness <<<"  # legacy marker, upgraded in place


class ShimError(ValueError):
    """The managed block is damaged (repeated or unpaired markers): the file is left untouched."""


def shim_block(import_line):
    return "\n".join((SHIM_START, import_line, SHIM_END))


def merge_shim(existing, block):
    """`existing` with the managed block set to `block`: replaced where the block is, appended when
    there is none. Every byte outside the markers is kept as it was. A block written by the old
    layout is upgraded in place to the new markers."""
    new_present = SHIM_START in existing or SHIM_END in existing
    legacy_present = LEGACY_SHIM_START in existing or LEGACY_SHIM_END in existing
    if new_present and legacy_present:
        raise ShimError("markers repeated or unpaired")
    if not new_present and not legacy_present:
        prefix = "" if not existing or existing.endswith("\n") else "\n"
        return existing + prefix + block + "\n"
    start_marker, end_marker = ((SHIM_START, SHIM_END) if new_present
                                else (LEGACY_SHIM_START, LEGACY_SHIM_END))
    if existing.count(start_marker) != 1 or existing.count(end_marker) != 1:
        raise ShimError("markers repeated or unpaired")
    start = existing.index(start_marker)
    end = existing.index(end_marker)
    if end < start:
        raise ShimError("end marker before start marker")
    line_start = existing.rfind("\n", 0, start) + 1
    line_end = existing.find("\n", end)
    if line_end == -1:
        line_end = len(existing)
    return existing[:line_start] + block + existing[line_end:]


def shim_path():
    return common.HOME / ".claude" / "CLAUDE.md"


def shim_import_line():
    return "@" + common.display(common.layout_root() / "harness" / "HARNESS.md")


def shim_broken_text(error):
    return t("installer.harness.shim_broken", path=common.display(shim_path()), error=str(error))


def strip_shim(existing):
    """`existing` without the managed import block, new or legacy markers. Damaged markers stay put."""
    for start_marker, end_marker in ((SHIM_START, SHIM_END),
                                     (LEGACY_SHIM_START, LEGACY_SHIM_END)):
        if start_marker not in existing and end_marker not in existing:
            continue
        if existing.count(start_marker) != 1 or existing.count(end_marker) != 1:
            return existing
        start = existing.index(start_marker)
        end = existing.index(end_marker)
        if end < start:
            return existing
        line_start = existing.rfind("\n", 0, start) + 1
        line_end = existing.find("\n", end)
        line_end = len(existing) if line_end == -1 else line_end + 1
        return existing[:line_start] + existing[line_end:]
    return existing


def remove_shim():
    """Remove the harness import block from ~/.claude/CLAUDE.md; True when the file changed."""
    path = shim_path()
    if not path.is_file():
        return False
    existing = path.read_text(encoding="utf-8")
    cleaned = strip_shim(existing)
    if cleaned == existing:
        return False
    path.write_text(cleaned, encoding="utf-8")
    return True


def apply_shim(on_write=None):
    """Creates or updates the managed shim block in ~/.claude/CLAUDE.md. Returns True when the file
    was written, False when it already had the block. Raises ShimError (and writes nothing) when the
    block is damaged. `on_write(path)` runs right before a write (install records it in the manifest).
    Used by `install` and by `reload` (`lib.py shim-refresh`), so both leave the same bytes."""
    path = shim_path()
    block = shim_block(shim_import_line())
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    merged = merge_shim(existing, block)
    if merged == existing:
        return False
    if on_write is not None:
        on_write(path)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(merged, encoding="utf-8")
    return True
