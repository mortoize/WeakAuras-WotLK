-- Optional native readers for the original-client port. No global API changes.
local _, Private = ...
local unpack, select, type, pcall = unpack, select, type, pcall
local floor, abs, sqrt, cos, sin, atan, pi = math.floor, math.abs, math.sqrt, math.cos, math.sin, math.atan, math.pi

local function finite(value)
  return type(value) == "number" and value == value and value ~= math.huge and value ~= -math.huge
end

local function pack(...)
  return { n = select("#", ...), ... }
end

local function capture(getter)
  return pack(getter())
end

local function optionalString(value)
  return value == nil or type(value) == "string"
end

local function flag(value)
  return finite(value) and value == floor(value)
end

local function validCombatLogHeader(values)
  return values.n >= 11 and values.n <= 64
    and finite(values[1]) and type(values[2]) == "string" and values[2] ~= ""
    and type(values[3]) == "boolean"
    and optionalString(values[4]) and optionalString(values[5])
    and flag(values[6]) and flag(values[7])
    and optionalString(values[8]) and optionalString(values[9])
    and flag(values[10]) and flag(values[11])
end

-- With original callback arguments the complete packet is compared below.
-- Without them, admit only these known 3.3.5 minimum schemas. This is not a
-- Retail full-arity table: optional/trailing fields remain untouched. Unknown
-- native-only subtypes stay unknown rather than inventing an event payload.
local nativeOnlySchemas = {
  SWING_DAMAGE = "amount", SWING_MISSED = "text", UNIT_DIED = "header",
  SPELL_DAMAGE = "spellAmount", SPELL_PERIODIC_DAMAGE = "spellAmount",
  RANGE_DAMAGE = "spellAmount", SPELL_HEAL = "spellAmount",
  SPELL_PERIODIC_HEAL = "spellAmount", SPELL_DRAIN = "spellAmount",
  SPELL_EXTRA_ATTACKS = "spellAmount",
  SPELL_MISSED = "spellText", SPELL_PERIODIC_MISSED = "spellText",
  RANGE_MISSED = "spellText", SPELL_CAST_FAILED = "spellText",
  SPELL_DISPEL = "spellExtra", SPELL_STOLEN = "spellExtra",
  SPELL_INTERRUPT = "spellExtra",
  SPELL_AURA_APPLIED = "spellAura", SPELL_AURA_REMOVED = "spellAura",
  SPELL_AURA_REFRESH = "spellAura",
  SPELL_AURA_APPLIED_DOSE = "spellDose", SPELL_AURA_REMOVED_DOSE = "spellDose",
  SPELL_CAST_START = "spell", SPELL_CAST_SUCCESS = "spell",
  SPELL_INSTAKILL = "spell", SPELL_RESURRECT = "spell",
}

local function nonempty(value)
  return type(value) == "string" and value ~= ""
end

local function positiveInteger(value)
  return flag(value) and value > 0
end

local function validNativeOnlyPayload(values)
  local schema = nativeOnlySchemas[values[2]]
  if not schema then return false end
  if schema == "header" then return true end
  local first = 12
  if schema ~= "amount" and schema ~= "text" then
    if values.n < 14 or not positiveInteger(values[12])
      or not nonempty(values[13]) or not flag(values[14]) or values[14] < 0 then
      return false
    end
    if schema == "spell" then return true end
    first = 15
  end
  if values.n < first then return false end
  local value = values[first]
  if schema == "amount" or schema == "spellAmount" then
    return finite(value) and value >= 0
  elseif schema == "text" or schema == "spellText" then
    return nonempty(value)
  elseif schema == "spellExtra" then
    return positiveInteger(value)
  elseif schema == "spellAura" or schema == "spellDose" then
    return (value == "BUFF" or value == "DEBUFF")
      and (schema ~= "spellDose" or values.n >= first + 1 and positiveInteger(values[first + 1]))
  end
  return false
end

-- Call only from the actual CLEU callback, before dispatch/queueing. The getter
-- can retain the previous event outside that callback. Never cache by timestamp:
-- two identical callbacks may represent two genuine hits.
function Private.GetCombatLogEventInfo(...)
  local getter = type(CombatLogGetCurrentEventInfo) == "function" and CombatLogGetCurrentEventInfo
  if not getter and type(C_CombatLog) == "table" and type(C_CombatLog.GetCurrentEventInfo) == "function" then
    getter = C_CombatLog.GetCurrentEventInfo
  end
  if not getter then
    return ...
  end
  local ok, native = pcall(capture, getter)
  if not ok or not validCombatLogHeader(native) then
    return ...
  end
  local count = select("#", ...)
  if count == 0 and not validNativeOnlyPayload(native) then
    return ...
  end
  if count ~= 0 and native.n ~= count + 3 then
    return ...
  end
  local legacyIndex = 0
  for index = 1, native.n do
    if index ~= 3 and index ~= 7 and index ~= 11 then
      legacyIndex = legacyIndex + 1
      if count ~= 0 and native[index] ~= select(legacyIndex, ...) then
        return ...
      end
    end
    if index > 11 then
      local kind = type(native[index])
      if kind ~= "nil" and kind ~= "number" and kind ~= "boolean" and kind ~= "string" then
        return ...
      end
      if kind == "number" and not finite(native[index]) then
        return ...
      end
    end
  end
  return native[1], native[2], native[4], native[5], native[6], native[8], native[9], native[10], unpack(native, 12, native.n)
end

local function yes(value)
  return value == true or type(value) == "number" and value > 0
end

local function identity(attackable)
  if type(UnitGUID) ~= "function" or type(UnitExists) ~= "function" or type(UnitIsVisible) ~= "function" then
    return nil, "IDENTITY_UNAVAILABLE"
  end
  if not yes(UnitExists("target")) then
    return nil, "NO_TARGET"
  end
  if not yes(UnitIsVisible("target")) then
    return nil, "NOT_VISIBLE"
  end
  local player, target = UnitGUID("player"), UnitGUID("target")
  if type(player) ~= "string" or player == "" or type(target) ~= "string" or target == "" then
    return nil, "IDENTITY_UNAVAILABLE"
  end
  if attackable and (type(UnitCanAttack) ~= "function" or not yes(UnitCanAttack("player", "target"))) then
    return nil, "NOT_ATTACKABLE"
  end
  if attackable and type(UnitIsDeadOrGhost) == "function" and yes(UnitIsDeadOrGhost("target")) then
    return nil, "TARGET_DEAD"
  end
  return { player = player, target = target }
end

local function sameIdentity(before, attackable)
  local after = identity(attackable)
  return after and before.player == after.player and before.target == after.target
end

local swingTypes = { MainHand = 0, OffHand = 1, Ranged = 2 }
local rangedWeaponSubclasses = { [2] = true, [3] = true, [16] = true, [18] = true, [19] = true }
local rangedEquipLocations = { INVTYPE_RANGED = true, INVTYPE_THROWN = true, INVTYPE_RANGEDRIGHT = true }

local function swingType(selector)
  local enumeration = type(Enum) == "table" and Enum.PlayerSwingType
  if type(enumeration) ~= "table" then return nil, "ENUM_UNAVAILABLE" end
  local name = selector == nil and "MainHand" or selector
  if type(name) == "number" then
    name = nil
    for candidate, expected in pairs(swingTypes) do
      if selector == expected then name = candidate; break end
    end
  end
  if type(name) ~= "string" or swingTypes[name] == nil then
    return nil, "INVALID_SWING_TYPE"
  end
  local value = enumeration[name]
  if value ~= swingTypes[name] then return nil, "ENUM_UNAVAILABLE" end
  return value, name
end

-- Ranged means a ranged weapon's autoattack, never a caster's main spell.
-- Verify the actual equipped item; relics, sigils and totems are not weapons.
-- Equipped items are already in the client's cache. Missing/partial item
-- metadata stays unknown; localized item-type names are not used as evidence.
local function rangedWeapon()
  if type(GetInventoryItemID) ~= "function" or type(C_Item) ~= "table"
    or type(C_Item.GetItemInfoInstant) ~= "function" then
    return nil, "RANGED_WEAPON_UNKNOWN"
  end
  local itemID = GetInventoryItemID("player", 18)
  if itemID == nil then return nil, "NOT_RANGED_WEAPON" end
  if not positiveInteger(itemID) then return nil, "RANGED_WEAPON_UNKNOWN" end
  local info = pack(C_Item.GetItemInfoInstant(itemID))
  if info.n ~= 7 or info[1] ~= itemID or not flag(info[6]) or not flag(info[7])
    or type(info[4]) ~= "string" then
    return nil, "RANGED_WEAPON_UNKNOWN"
  end
  if info[6] ~= 2 or not rangedWeaponSubclasses[info[7]] or not rangedEquipLocations[info[4]] then
    return nil, "NOT_RANGED_WEAPON"
  end
  return itemID
end

local function readRange(selector)
  if type(C_SwingTimer) ~= "table" or type(C_SwingTimer.IsTargetWithinSwingRange) ~= "function" then
    return nil, "UNSUPPORTED"
  end
  local selected, selectedName = swingType(selector)
  if selected == nil then return nil, selectedName end
  local before, reason = identity(true)
  if not before then
    return nil, reason
  end
  local weaponID
  if selectedName == "Ranged" then
    weaponID, reason = rangedWeapon()
    if not weaponID then return nil, reason end
  end
  local value = C_SwingTimer.IsTargetWithinSwingRange(selected)
  local sameWeapon = not weaponID or GetInventoryItemID("player", 18) == weaponID
  if not sameIdentity(before, true) then
    return nil, "TARGET_CHANGED"
  end
  if not sameWeapon then
    return nil, "EQUIPMENT_CHANGED"
  end
  if value == nil then
    return nil, "NO_RANGE_DATA"
  end
  if type(value) ~= "boolean" then
    return nil, "INVALID_RANGE"
  end
  return value, "OK"
end

-- boolean/nil plus a bounded reason. nil never means out of range.
-- selector: nil (MainHand), exact enum name or Enum.PlayerSwingType value.
-- No EnableRangeCheck: that flag belongs to every addon in the Lua session.
function Private.GetWrathTargetRange(selector)
  local ok, value, reason = pcall(readRange, selector)
  if not ok then
    return nil, "API_ERROR"
  end
  return value, reason
end

local function wrap(angle)
  return (angle + pi) % (2 * pi) - pi
end

local function atan2(y, x)
  if x > 0 then
    return atan(y / x)
  elseif x < 0 then
    return atan(y / x) + (y >= 0 and pi or -pi)
  elseif y > 0 then
    return pi / 2
  elseif y < 0 then
    return -pi / 2
  end
end

local function position(unit)
  local values = pack(UnitPosition(unit))
  if values.n ~= 4 then
    return nil
  end
  for index = 1, 4 do
    if not finite(values[index]) then
      return nil
    end
  end
  if values[4] < 0 or values[4] ~= floor(values[4]) then
    return nil
  end
  return values
end

local function stablePosition(before, after)
  if not after or before[4] ~= after[4] then
    return false
  end
  local x, y, z = before[1] - after[1], before[2] - after[2], before[3] - after[3]
  return x * x + y * y + z * z <= 0.0001
end

local directions = { "FRONT", "FRONT_LEFT", "LEFT", "BACK_LEFT", "BACK", "BACK_RIGHT", "RIGHT", "FRONT_RIGHT" }
local function readDirection()
  if type(UnitPosition) ~= "function" or type(GetPlayerFacing) ~= "function" or type(GetTime) ~= "function" then
    return nil, "UNSUPPORTED"
  end
  local before, reason = identity(false)
  if not before then
    return nil, reason
  end
  local started = GetTime()
  local player, target = position("player"), position("target")
  local heading = GetPlayerFacing()
  if not finite(started) or not player or not target or not finite(heading) then
    return nil, "POSITION_UNAVAILABLE"
  end
  if player[4] ~= target[4] then
    return nil, "DIFFERENT_MAP"
  end
  local playerAfter, targetAfter = position("player"), position("target")
  local headingAfter, finished = GetPlayerFacing(), GetTime()
  if not sameIdentity(before, false) then
    return nil, "TARGET_CHANGED"
  end
  if not stablePosition(player, playerAfter) or not stablePosition(target, targetAfter)
    or not finite(headingAfter) or abs(wrap(headingAfter - heading)) > 0.001
    or not finite(finished) or finished < started or finished - started > 0.3 then
    return nil, "UNSTABLE_SNAPSHOT"
  end
  local x, y = target[1] - player[1], target[2] - player[2]
  local squared = x * x + y * y
  local height = target[3] - player[3]
  local squared3D = squared + height * height
  if not finite(squared) or not finite(height) or not finite(squared3D) then
    return nil, "POSITION_UNAVAILABLE"
  end
  if squared < 0.0625 then
    return nil, "TOO_CLOSE"
  end
  heading = wrap(heading)
  local angle = wrap(atan2(-x * sin(heading) + y * cos(heading), x * cos(heading) + y * sin(heading))) * 180 / pi
  local magnitude = abs(angle)
  return {
    angleDegrees = angle,
    half = magnitude < 85 and "FRONT" or magnitude > 95 and "BACK" or "SIDE",
    direction = directions[floor((angle % 360 + 22.5) / 45) % 8 + 1],
    distance2D = sqrt(squared),
    distance3D = sqrt(squared3D),
    distanceSquared = squared,
    heightDifference = height,
    playerFacingRadians = heading % (2 * pi),
    targetBearingRadians = atan2(y, x) % (2 * pi),
    sampleTime = finished,
  }, "OK"
end

-- Fresh relative geometry only; no GUID/world coordinate is exposed or saved.
-- Distances are geometric unit-center distances in yards, not melee reach.
-- playerFacingRadians and targetBearingRadians are world-north headings in
-- [0,2*pi); bearing points player -> target. angleDegrees is player-relative,
-- positive to the left. No target-own-facing getter exists in the current API:
-- there is deliberately no targetFacing/targetToPlayerFacing field to guess.
-- OK means a stable computable sample, not attack success or target-facing.
-- Other fixed reasons: UNSUPPORTED, IDENTITY_UNAVAILABLE, NO_TARGET,
-- NOT_VISIBLE, POSITION_UNAVAILABLE, DIFFERENT_MAP, TARGET_CHANGED,
-- UNSTABLE_SNAPSHOT, TOO_CLOSE, API_ERROR. Range also has ENUM_UNAVAILABLE,
-- NOT_ATTACKABLE, TARGET_DEAD, NO_RANGE_DATA, INVALID_RANGE,
-- INVALID_SWING_TYPE, RANGED_WEAPON_UNKNOWN, NOT_RANGED_WEAPON and
-- EQUIPMENT_CHANGED.
function Private.GetWrathTargetDirection()
  local ok, value, reason = pcall(readDirection)
  if not ok then
    return nil, "API_ERROR"
  end
  return value, reason
end
