--- @since 26.5.6

-- Escurece (dim) o nome de arquivo e pasta que não está commitado: untracked,
-- modificado, staged e ignorado (ex.: instance/). Não desenha sinal nem número;
-- a lista segue o visual padrão do yazi. Fora de um repo git não faz nada.

local function root(cwd)
	repeat
		local stat = fs.cha(cwd:join(".git"))
		if stat then
			return tostring(cwd)
		end
		cwd = cwd.parent
	until not cwd
end

local function retry(job)
	return ya.co(function()
		for _, file in ipairs(job.files) do
			coroutine.yield(file, { retry = true })
		end
	end)
end

-- Troca o conjunto de caminhos escurecidos: `paths` são os caminhos vistos nesta
-- rodada; `dimmed` o subconjunto que não está commitado.
local apply = ya.sync(function(st, paths, dimmed)
	for _, p in ipairs(paths) do
		st.dim[p] = nil
	end
	for _, p in ipairs(dimmed) do
		st.dim[p] = true
	end
	ui.render()
end)

local function setup(st)
	st.dim = {}

	local style = Entity.style
	function Entity:style()
		local s = style(self)
		if self._file.is_hovered or not st.dim[tostring(self._file.url)] then
			return s
		end
		return (s or ui.Style()):dim()
	end
end

local function fetch(_, job)
	local cwd = job.files[1].url.base or job.files[1].url.parent
	local repo = root(cwd)
	if not repo then
		return require("noop"):fetch(job)
	end

	local paths = {}
	for _, file in ipairs(job.files) do
		paths[#paths + 1] = tostring(file.url)
	end

	-- stylua: ignore
	local output, err = Command("git")
		:cwd(tostring(cwd))
		:arg({ "--no-optional-locks", "-c", "core.quotePath=", "status", "--porcelain", "-unormal", "--no-renames", "--ignored=matching" })
		:arg(paths)
		:output()
	if not output then
		ya.err("Cannot spawn `git` command, error: " .. err)
		return require("noop"):fetch(job)
	end

	local dimmed, all = {}, false
	local here = tostring(cwd) .. "/"
	for line in output.stdout:gmatch("[^\r\n]+") do
		local path = line:sub(4, 4) == '"' and line:sub(5, -2) or line:sub(4)
		local abs = repo .. "/" .. path:gsub("/$", "")
		dimmed[#dimmed + 1] = abs
		-- cwd dentro de pasta ignorada/não rastreada: tudo o que há nela é não commitado.
		if (abs .. "/") == here or here:sub(1, #abs + 1) == abs .. "/" then
			all = true
		end
	end
	if all then
		dimmed = paths
	end

	apply(paths, dimmed)
	return retry(job)
end

return { setup = setup, fetch = fetch }
