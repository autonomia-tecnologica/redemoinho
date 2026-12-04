--- @sync entry
-- Smart Enter: enters the folder, or opens the file. In yazi 26.x `open` on a folder falls into the
-- default `*/` rule (editor), so a folder always enters here. The `@sync` annotation must be the
-- first line of the file, or the entry runs async and `cx` is unavailable.
return {
	entry = function()
		local h = cx.active.current.hovered
		ya.emit(h and h.cha.is_dir and "enter" or "open", { hovered = true })
	end,
}
