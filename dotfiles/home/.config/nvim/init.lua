-- Grammar/spell checking: ltex-ls-plus talking to the LanguageTool container
-- (services/local-server/languagetool). The server URL comes from REDEMOINHO_LT_URL (see the note
-- before the ltex setup below). Needs `ltex-ls-plus` on PATH
-- (AUR: ltex-ls-plus-bin). Native LSP API, no plugins (nvim >= 0.11).

-- User data (dictionary, disabled rules) lives in ltex/<kind>.<lang>.txt next to this
-- file, one entry per line, and is versioned in dotfiles/. LTeX hands "add to dictionary"
-- & co. to the *client* as commands, so we implement them: append to the file, update the
-- live settings, notify.
local langs = { "pt-BR", "en-US" }
local kinds = { "dictionary", "disabledRules", "hiddenFalsePositives" }
-- resolve() follows the init.lua symlink back into the repo, so writes land there.
local repo_init = vim.fn.resolve(vim.fn.stdpath("config") .. "/init.lua")
local dir = vim.fn.fnamemodify(repo_init, ":h") .. "/ltex"
-- Hidden false positives quote sentences of the owner's texts, so they live in the
-- private instance (instance/, outside the public repo), never in dotfiles/.
local private_dir = vim.fn.fnamemodify(repo_init, ":h:h:h:h:h")
  .. "/instance/dotfiles/home/.config/nvim/ltex"

local function dir_of(kind)
  return kind == "hiddenFalsePositives" and private_dir or dir
end

local function file(kind, lang) return ("%s/%s.%s.txt"):format(dir_of(kind), kind, lang) end

local function load()
  local out = {}
  for _, kind in ipairs(kinds) do
    out[kind] = {}
    for _, lang in ipairs(langs) do
      out[kind][lang] = vim.fn.filereadable(file(kind, lang)) == 1 and vim.fn.readfile(file(kind, lang)) or {}
    end
  end
  return out
end

local function append(kind, lang, entries)
  local have = {}
  for _, e in ipairs(vim.fn.filereadable(file(kind, lang)) == 1 and vim.fn.readfile(file(kind, lang)) or {}) do
    have[e] = true
  end
  local add = vim.tbl_filter(function(e) return not have[e] end, entries)
  if #add == 0 then return end
  vim.fn.mkdir(dir_of(kind), "p")
  local f = assert(io.open(file(kind, lang), "a"))
  f:write(table.concat(add, "\n"), "\n")
  f:close()
end

local function refresh(client)
  local data = load()
  client.settings.ltex.dictionary = data.dictionary
  client.settings.ltex.disabledRules = data.disabledRules
  client.settings.ltex.hiddenFalsePositives = data.hiddenFalsePositives
  client:notify("workspace/didChangeConfiguration", { settings = client.settings })
end

local function handler(kind, field)
  return function(command, ctx)
    local client = assert(vim.lsp.get_client_by_id(ctx.client_id))
    for lang, entries in pairs(command.arguments[1][field] or {}) do
      append(kind, lang, entries)
    end
    refresh(client)
  end
end

vim.lsp.commands["_ltex.addToDictionary"] = handler("dictionary", "words")
vim.lsp.commands["_ltex.disableRules"] = handler("disabledRules", "ruleIds")
vim.lsp.commands["_ltex.hideFalsePositives"] = handler("hiddenFalsePositives", "falsePositives")

-- The LanguageTool URL is environment, not code: REDEMOINHO_LT_URL, set by the
-- session (environment.d, after a new login; the real file lives in instance/).
-- Without it ltex is NOT started: no default server, no placeholder URL.
local lt_url = vim.env.REDEMOINHO_LT_URL
if lt_url and lt_url ~= "" then
  local data = load()
  vim.lsp.config("ltex_plus", {
    cmd = { "ltex-ls-plus" },
    filetypes = { "markdown", "text", "gitcommit", "tex", "rst", "org" },
    root_markers = { ".git" },
    settings = {
      ltex = {
        language = "pt-BR",
        languageToolHttpServerUri = lt_url,
        dictionary = data.dictionary,
        disabledRules = data.disabledRules,
        hiddenFalsePositives = data.hiddenFalsePositives,
      },
    },
  })
  vim.lsp.enable("ltex_plus")
end

-- Switch the checked language per buffer: :LtexLang en-US
vim.api.nvim_create_user_command("LtexLang", function(o)
  for _, c in ipairs(vim.lsp.get_clients({ name = "ltex_plus", bufnr = 0 })) do
    c.settings.ltex.language = o.args
    c:notify("workspace/didChangeConfiguration", { settings = c.settings })
  end
end, { nargs = 1 })

-- Fixed sign column: diagnostics (LTeX "I" marks) no longer shift the text.
vim.o.signcolumn = "yes"

-- Wrap long lines at word boundaries (spaces/hyphens), never mid-word.
vim.o.wrap = true
vim.o.linebreak = true

-- `gra` (code action) with the diagnostic explanation as the menu header, so the
-- LanguageTool message shows up next to the suggested fixes.
vim.keymap.set({ "n", "x" }, "gra", function()
  local row, col = unpack(vim.api.nvim_win_get_cursor(0))
  local all = vim.diagnostic.get(0, { lnum = row - 1 })
  local here = vim.tbl_filter(function(d)
    return col >= d.col and (d.end_lnum ~= d.lnum or col < d.end_col)
  end, all)
  local msgs = {}
  for _, d in ipairs(#here > 0 and here or all) do msgs[#msgs + 1] = d.message end
  if #msgs > 0 then
    local orig = vim.ui.select
    local function restore() vim.ui.select = orig end
    vim.ui.select = function(items, opts, on_choice)
      restore()
      opts = vim.tbl_extend("force", opts or {}, { prompt = table.concat(msgs, "\n") .. "\n" })
      return orig(items, opts, on_choice)
    end
    vim.defer_fn(restore, 3000) -- no actions available: never called
  end
  vim.lsp.buf.code_action()
end, { desc = "Code action with diagnostic message" })

-- Move by screen line, not by real line, on wrapped text. With a count (5j) keep
-- the real-line behavior so relative jumps stay predictable.
for _, k in ipairs({ "j", "k", "<Down>", "<Up>" }) do
  local g = (k == "j" or k == "<Down>") and "gj" or "gk"
  vim.keymap.set({ "n", "x" }, k, function()
    return vim.v.count == 0 and g or k:gsub("<Down>", "j"):gsub("<Up>", "k")
  end, { expr = true, silent = true })
end
vim.keymap.set("i", "<Down>", "<C-o>gj")
vim.keymap.set("i", "<Up>", "<C-o>gk")

-- Colors come from the terminal's 16 ANSI colors, so nvim follows the Ghostty theme
-- (redemoinho). The default colorscheme leaves Python keywords uncolored.
vim.o.termguicolors = false
vim.cmd.colorscheme("vim")

-- Python completion and diagnostics: pyright (pacman), native LSP API, no plugins.
-- The menu opens by itself after a "."; <C-x><C-o> asks for it, <C-y> accepts.
if vim.fn.executable("pyright-langserver") == 1 then
  vim.lsp.config("pyright", {
    cmd = { "pyright-langserver", "--stdio" },
    filetypes = { "python" },
    root_markers = { "pyproject.toml", "setup.py", "requirements.txt", ".git" },
    settings = { python = {} },
    on_attach = function(client, bufnr)
      vim.bo[bufnr].completeopt = "menuone,noselect,popup"
      vim.lsp.completion.enable(true, client.id, bufnr, { autotrigger = true })
    end,
  })
  vim.lsp.enable("pyright")
end
