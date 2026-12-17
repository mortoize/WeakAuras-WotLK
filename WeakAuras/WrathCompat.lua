-- Narrow internal read adapters. Public stock tuples and sandbox globals stay intact.
local Private = select(2, ...)

local function method(namespace, name)
  local api = _G[namespace]
  return type(api) == "table" and type(rawget(api, name)) == "function" and rawget(api, name) or nil
end

local function pack(...)
  return {n = select("#", ...), ...}
end

local function finite(value)
  return type(value) == "number" and value == value and value > -math.huge and value < math.huge
end

function Private.GetSpellName(spell)
  local getter = method("C_Spell", "GetSpellName")
  if getter then
    local ok, name = pcall(getter, spell)
    if ok and type(name) == "string" and name ~= "" then return name end
  end
  return (GetSpellInfo(spell))
end

function Private.GetSpellTexture(spell)
  local getter = method("C_Spell", "GetSpellTexture")
  if getter then
    local ok, icon = pcall(getter, spell)
    if ok and (type(icon) == "string" and icon ~= "" or finite(icon) and icon > 0) then return icon end
  end
  return (select(3, GetSpellInfo(spell)))
end

-- Item metadata readers use only the shared eleven fields. A legitimate native
-- cache miss must not issue a second cache-warming stock request.
function Private.GetItemInfo11(item)
  local getter = method("C_Item", "GetItemInfo")
  if getter then
    local result = pack(pcall(getter, item))
    local ok, name, link, quality, level, minLevel, itemType, subtype, stack, equip, icon, price = unpack(result, 1, 12)
    if ok and result.n <= 2 and name == nil then return nil end
    if ok and result.n >= 12 and type(name) == "string" and type(link) == "string"
      and finite(quality) and finite(level) and finite(minLevel) and finite(stack)
      and type(itemType) == "string" and type(subtype) == "string" and type(equip) == "string"
      and (type(icon) == "string" or finite(icon)) and (price == nil or finite(price))
    then
      return name, link, quality, level, minLevel, itemType, subtype, stack, equip, icon, price
    end
  end
  return GetItemInfo(item)
end

function Private.IsAddOnLoaded(name)
  local getter = method("C_AddOns", "IsAddOnLoaded")
  if getter then
    local ok, loadedOrLoading, loaded = pcall(getter, name)
    if ok and type(loadedOrLoading) == "boolean" and type(loaded) == "boolean" then return loadedOrLoading end
  end
  return IsAddOnLoaded(name)
end

local factionNumbers = {"reaction", "currentReactionThreshold", "nextReactionThreshold", "currentStanding"}
local factionFlags = {"atWarWith", "canToggleAtWar", "isChild", "isHeader", "isHeaderWithRep", "isCollapsed", "isWatched"}

function Private.GetNativeFactionData(index)
  local getter = method("C_Reputation", "GetFactionDataByIndex")
  if not getter then return end
  local ok, row = pcall(getter, index)
  if not ok or type(row) ~= "table" or type(rawget(row, "name")) ~= "string" or type(rawget(row, "description")) ~= "string" then return end
  local owned = {name = rawget(row, "name"), description = rawget(row, "description")}
  for _, key in ipairs(factionNumbers) do
    if not finite(rawget(row, key)) then return end
    owned[key] = rawget(row, key)
  end
  for _, key in ipairs(factionFlags) do
    if type(rawget(row, key)) ~= "boolean" then return end
    owned[key] = rawget(row, key)
  end
  -- Keep the existing WA name-to-ID projection, including its unknown/header
  -- behavior; modern account/bonus fields have no 3.3.5 provenance.
  owned.factionID = owned.name and Private.faction_to_id[owned.name] or 0
  return owned
end

function Private.SetSolidTexture(texture, r, g, b, a)
  if type(texture.SetColorTexture) == "function" then
    local ok = pcall(texture.SetColorTexture, texture, r, g, b, a)
    if ok then return end
  end
  texture:SetTexture(r, g, b, a)
end

-- Encode-only raw-DEFLATE pilot. LibSerialize and Print/addon-channel codecs
-- remain owners of the wire. Validate each native result with the peer decoder;
-- this extra work is part of the unqualified full-pipeline performance cost.
local compressionPilot = false
function Private.SetWrathNativeCompressionPilot(enabled)
  if type(enabled) ~= "boolean" then return false end
  compressionPilot = enabled
  return true
end

function Private.CompressWrathDeflate(library, source, config)
  local getter = compressionPilot and method("C_EncodingUtil", "CompressString")
  local methods = type(Enum) == "table" and Enum.CompressionMethod
  local levels = type(Enum) == "table" and Enum.CompressionLevel
  if getter and type(config) == "table" and config.level == 9
    and type(methods) == "table" and methods.Deflate == 0
    and type(levels) == "table" and levels.OptimizeForSize == 2
  then
    local ok, compressed = pcall(getter, source, 0, 2)
    if ok and type(compressed) == "string" and compressed ~= "" then
      local valid, decoded, remaining = pcall(library.DecompressDeflate, library, compressed)
      if valid and decoded == source and remaining == 0 then return compressed end
    end
  end
  return library:CompressDeflate(source, config)
end
