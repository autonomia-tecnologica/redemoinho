-- escrita: live slang expansion and the approved review pass on save.
--
-- O micro é o editor de escrita recomendado pelo ambiente; a lista pública fica em
-- dotfiles/pkg/apps-recomendados.md, no repo.
--
-- Rules live in Documents/Biblioteca/Escrita/Regras de revisão.yaml; review.py reads
-- them. This plugin only knows the live dictionary (a generated TSV) and
-- calls review.py when the buffer is saved.
--
-- Ctrl-s is bound to writing.save (micro 2.0.15 never calls onSave on the
-- normal save path). onSave stays as a fallback for versions that do.

VERSION = "0.1.0"

local micro = import("micro")
local shell = import("micro/shell")
local buffer = import("micro/buffer")
local config = import("micro/config")
local time = import("time")
local util = import("micro/util")

local SCRIPT = os.getenv("ESCRITA_SCRIPT") or (os.getenv("HOME") .. "/Repos/redemoinho/instance/tools/text-review/review.py")
local LIVE = os.getenv("ESCRITA_LIVE") or (os.getenv("HOME") .. "/.cache/escrita/live.tsv")
local EXTENSIONS = { md = true, markdown = true, mdx = true, txt = true, rst = true }
local DELIMITERS = {
    [" "] = true, ["\t"] = true, [","] = true, ["."] = true, [";"] = true,
    [":"] = true, ["!"] = true, ["?"] = true, [")"] = true, ["]"] = true, ["}"] = true,
}
local dictionary = {}
local saving = false
local reviewing = false
local queue = {}
local last_checked = {}
local schedule -- defined with the live check, below
local position = 0

local function quote(value)
    return "'" .. value:gsub("'", "'\\''") .. "'"
end

local function load_live()
    dictionary = {}
    local handle = io.open(LIVE, "r")
    if not handle then return end
    for line in handle:lines() do
        local from, to = line:match("^([^\t]+)\t(.+)$")
        if from and to then dictionary[from] = to end
    end
    handle:close()
end

local function sync_live()
    shell.RunCommand(quote(SCRIPT) .. " --sync-live")
    load_live()
end

function init()
    sync_live()
end

local function with_case(word, replacement)
    if word:sub(1, 1):match("%u") then
        return replacement:sub(1, 1):upper() .. replacement:sub(2)
    end
    return replacement
end

-- Lua strings are bytes; micro's cursor columns are runes. These convert.
local function byte_len(value, runes)
    local index, count = 1, 0
    while index <= #value and count < runes do
        local byte = value:byte(index)
        if byte < 0x80 then index = index + 1
        elseif byte < 0xE0 then index = index + 2
        elseif byte < 0xF0 then index = index + 3
        else index = index + 4 end
        count = count + 1
    end
    return index - 1
end

local function rune_len(value)
    local count, index = 0, 1
    while index <= #value do
        local byte = value:byte(index)
        if byte < 0x80 then index = index + 1
        elseif byte < 0xE0 then index = index + 2
        elseif byte < 0xF0 then index = index + 3
        else index = index + 4 end
        count = count + 1
    end
    return count
end

local function inside_fence(buf, y)
    local fences = 0
    for i = 0, y - 1 do
        if buf:Line(i):match("^%s*```") then fences = fences + 1 end
    end
    return fences % 2 == 1
end

local function replace_word(buf, word, start, finish, y)
    local replacement = dictionary[word:lower()]
    if not replacement or inside_fence(buf, y) then return end
    replacement = with_case(word, replacement)
    local startloc = buffer.Loc(start, y)
    buf:Remove(startloc, buffer.Loc(finish, y))
    buf:Insert(startloc, replacement)
end

local function expand(bp, r)
    local cursor = bp.Buf:GetActiveCursor()
    if r == "\n" then
        local y = cursor.Loc.Y - 1
        if y >= 0 then
            local line = bp.Buf:Line(y)
            local word = line:match("([A-Za-z]+)$")
            if word then replace_word(bp.Buf, word, rune_len(line) - #word, rune_len(line), y) end
        end
        return
    end
    if not DELIMITERS[r] then return end
    local y, x = cursor.Loc.Y, cursor.Loc.X
    local line = bp.Buf:Line(y)
    local before = line:sub(1, byte_len(line, x - 1))
    local word = before:match("([A-Za-z]+)$")
    if word then replace_word(bp.Buf, word, (x - 1) - #word, x - 1, y) end
end

local function escape_regex(word)
    return (word:gsub("[%^%$%(%)%%%.%[%]%*%+%-%?%{%}|\\]", "\\%0"))
end

-- Every flagged span is painted red through the search highlight (hlsearch in
-- colorschemes/writing.micro); micro cannot color an arbitrary range otherwise.
local function paint_marks(bp, text)
    local seen, words = {}, {}
    for word in text:gmatch("mark=([^\n]+)") do
        if not seen[word] then
            seen[word] = true
            table.insert(words, escape_regex(word))
        end
    end
    if #words == 0 then
        bp.Buf.HighlightSearch = false
        return
    end
    bp.Buf.LastSearch = "(?:" .. table.concat(words, "|") .. ")"
    bp.Buf.LastSearchRegex = true
    bp.Buf.HighlightSearch = true
end

local function apply_warnings(bp, text)
    paint_marks(bp, text)
    bp.Buf:ClearMessages("escrita")
    queue = {}
    position = 0
    for line, column, message in text:gmatch("warning=(%d+):(%d+):([^\n]+)") do
        local y, x = tonumber(line) - 1, tonumber(column) - 1
        table.insert(queue, { y = y, x = x, message = message })
        bp.Buf:AddMessage(buffer.NewMessage("escrita", message, buffer.Loc(x, y), buffer.Loc(x + 1, y), buffer.MTWarning))
    end
end

local function review(bp)
    if reviewing then return end
    local path = bp.Buf.Path
    if not path or path == "" then return end
    local extension = path:match("%.([%w]+)$")
    if not extension or not EXTENSIONS[extension:lower()] then return end

    reviewing = true
    local output, err = shell.RunCommand(quote(SCRIPT) .. " --offline " .. quote(path))
    reviewing = false

    local text = tostring(output or "")
    if err and err ~= "" then
        micro.InfoBar():Error("Escrita: " .. tostring(err) .. " | " .. tostring(output))
        return
    end
    if text:match("changed=1") then
        bp.Buf:ReOpen()
    end
    load_live()
    -- LanguageTool is slow: saving only applies the personal rules; the periodic
    -- check (below) refreshes the warnings, so re-arm it for this file.
    last_checked[bp.Buf.Path or ""] = nil
    schedule(bp)
end

-- Correction queue: F8 / F7 walk the warnings of the last review, in text order.
local function jump(bp, step)
    if #queue == 0 then
        micro.InfoBar():Message("Escrita: fila vazia (salve com Ctrl+S para revisar)")
        return true
    end
    -- resume from the cursor: next warning after it, previous warning before it
    local cy = bp.Buf:GetActiveCursor().Loc.Y
    local target
    if step > 0 then
        for i = 1, #queue do
            if queue[i].y > cy then target = i break end
        end
        target = target or 1
    else
        for i = #queue, 1, -1 do
            if queue[i].y < cy then target = i break end
        end
        target = target or #queue
    end
    position = target
    local item = queue[position]
    local cursor = bp.Buf:GetActiveCursor()
    cursor:GotoLoc(buffer.Loc(item.x, item.y))
    bp:Center()
    micro.InfoBar():Message("[" .. position .. "/" .. #queue .. "] " .. item.message)
    return true
end

function next_warning(bp) return jump(bp, 1) end
function previous_warning(bp) return jump(bp, -1) end

function save(bp)
    if saving then return true end
    saving = true
    local ok = bp:Save()
    saving = false
    if not ok then return false end
    review(bp)
    return true
end

function onSave(bp)
    if saving then return true end
    review(bp)
    return true
end

-- Live check: one second after typing stops, send the buffer to review.py --check
-- (warnings only, nothing is written). Skipped while a check runs or the text is unchanged.
local DEBOUNCE = 1
local CHECK_FILE = os.getenv("HOME") .. "/.cache/escrita/check.md"
local ticket = 0
local checking = false

local function eligible(bp)
    local path = bp.Buf.Path
    local extension = path and path:match("%.([%w]+)$")
    return extension and EXTENSIONS[extension:lower()]
end

local function live_check(bp)
    if checking or reviewing or saving then return end
    local content = util.String(bp.Buf:Bytes())
    local key = bp.Buf.Path or ""
    if content == last_checked[key] then return end
    last_checked[key] = content
    local handle = io.open(CHECK_FILE, "w")
    if not handle then return end
    handle:write(content)
    handle:close()
    checking = true
    local collected = {}
    shell.JobSpawn(SCRIPT, { "--check", CHECK_FILE },
        function(out) table.insert(collected, out) end,
        function() end,
        function()
            checking = false
            apply_warnings(bp, table.concat(collected))
        end)
end

schedule = function(bp)
    if not eligible(bp) then return end
    ticket = ticket + 1
    local mine = ticket
    micro.After(time.Second * DEBOUNCE, function()
        if mine == ticket then live_check(bp) end
    end)
end

-- micro 2.0.15 has no buffer-change event: hook the editing actions instead,
-- plus open/focus so a freshly opened file is checked without typing.
function onRune(bp, r)
    expand(bp, r)
    schedule(bp)
end

local function touched(bp) schedule(bp) end
onBackspace = touched
onDelete = touched
onDeleteWordLeft = touched
onDeleteWordRight = touched
onInsertNewline = touched
onPaste = touched
onCut = touched
onUndo = touched
onRedo = touched
onBufferPaneOpen = touched
onSetActive = touched

-- The first file given on the command line is open before plugins load, so the
-- open/focus events miss it: once micro is up, check the current pane.
local base_init = init
function init()
    base_init()
    micro.After(time.Second * 2, function()
        local bp = micro.CurPane()
        if bp then schedule(bp) end
    end)
end

-- Print: `> print` (Ctrl-e, then print) or F9. Asks y/n, saves, then sends the file
-- as plain text to the printer in the option escrita.printer (settings.json).
config.RegisterCommonOption("escrita", "printer", "")

local function print_buffer(bp)
    local path = bp.Buf.Path
    if not path or path == "" then
        micro.InfoBar():Error("Escrita: salve o arquivo antes de imprimir")
        return
    end
    local printer = config.GetGlobalOption("escrita.printer")
    if printer == nil or printer == "" then
        micro.InfoBar():Error("Escrita: defina escrita.printer no settings.json (nome da fila)")
        return
    end
    local name = path:match("([^/]+)$") or path
    micro.InfoBar():YNPrompt("Imprimir '" .. name .. "' em " .. printer .. "? (y/n)", function(yes, canceled)
        if canceled or not yes then
            micro.InfoBar():Message("Escrita: impressão cancelada")
            return
        end
        if bp.Buf:Modified() then bp:Save() end
        local output, err = shell.RunCommand("lp -d " .. quote(printer) ..
            " -o fit-to-page -o cpi=12 -o lpi=7 -o page-left=40 -o page-right=40 -o page-top=40 -o page-bottom=40 " ..
            quote(path))
        if err and err ~= "" then
            micro.InfoBar():Error("Escrita: falha ao imprimir em " .. printer .. ": " .. tostring(output))
            return
        end
        micro.InfoBar():Message("Escrita: enviado para " .. printer)
    end)
end

local base_init_print = init
function init()
    base_init_print()
    config.MakeCommand("print", print_buffer, config.NoComplete)
end

-- F6: protect the word under the cursor everywhere (adds it to `protegidas` in the
-- rules file through review.py --protect), then re-check so its mark goes away.
-- For one spot only, wrap the word in _italics_ or `backticks` in the text itself.
local function word_at(line, x)
    local function inword(i)
        local b = line:byte(i)
        return b ~= nil and (b >= 0x80 or line:sub(i, i):match("%w") ~= nil)
    end
    local pos = byte_len(line, x) + 1
    if not inword(pos) then pos = pos - 1 end
    if pos < 1 or not inword(pos) then return nil end
    local first, last = pos, pos
    while inword(first - 1) do first = first - 1 end
    while inword(last + 1) do last = last + 1 end
    return line:sub(first, last)
end

function protect_word(bp)
    local cursor = bp.Buf:GetActiveCursor()
    local word = word_at(bp.Buf:Line(cursor.Loc.Y), cursor.Loc.X)
    if not word then
        micro.InfoBar():Message("Escrita: nenhuma palavra sob o cursor")
        return true
    end
    local output, err = shell.ExecCommand(SCRIPT, "--protect", word)
    if err ~= nil then
        micro.InfoBar():Error("Escrita: não consegui proteger '" .. word .. "': " .. tostring(output))
        return true
    end
    micro.InfoBar():Message("Escrita: '" .. word .. "' protegida em todos os arquivos")
    last_checked[bp.Buf.Path or ""] = nil
    schedule(bp)
    return true
end
