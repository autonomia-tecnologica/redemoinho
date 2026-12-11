-- counting: word and character counts in the statusline.
--
-- micro ships no built-in count. SetStatusInfoFn (2.0.15) registers the
-- function, and statusformatr calls it with $(counting.palavras) and
-- $(counting.caracteres). Counts cover the whole buffer, on every redraw.

VERSION = "0.1.0"

local micro = import("micro")

-- The status function may receive a BufPane or a Buffer; accept both.
local function bufferOf(b)
    local ok, buf = pcall(function() return b.Buf end)
    if ok and buf ~= nil then return buf end
    return b
end

local function text(b)
    local buf = bufferOf(b)
    local n = buf:LinesNum()
    local parts = {}
    for i = 0, n - 1 do
        parts[#parts + 1] = buf:Line(i) or ""
    end
    return table.concat(parts, "\n")
end

local function count_words(b)
    local n = 0
    for _ in text(b):gmatch("%S+") do
        n = n + 1
    end
    return n
end

local function count_chars(b)
    local n = 0
    for _ in text(b):gmatch("[%z\1-\127\194-\244][\128-\191]*") do
        n = n + 1
    end
    return n
end

function palavras(b)
    local ok, n = pcall(count_words, b)
    if not ok then return "? palavras" end
    return tostring(n) .. " palavras"
end

function caracteres(b)
    local ok, n = pcall(count_chars, b)
    if not ok then return "? caracteres" end
    return tostring(n) .. " caracteres"
end

function init()
    if micro.SetStatusInfoFn == nil then return end
    micro.SetStatusInfoFn("counting.palavras")
    micro.SetStatusInfoFn("counting.caracteres")
end
