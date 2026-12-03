-- Enter inteligente: entra na pasta ou abre o arquivo. No yazi 26.x o `open` numa pasta cai na
-- regra `*/` do padrão (editor); aqui a pasta sempre entra.
--- @sync entry
return {
	entry = function()
		local h = cx.active.current.hovered
		ya.emit(h and h.cha.is_dir and "enter" or "open", { hovered = true })
	end,
}
