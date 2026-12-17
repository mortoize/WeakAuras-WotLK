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

local function knownPresence(value)
  return value == true or finite(value) and value > 0
end

local function distanceIdentity(unit)
  if type(UnitGUID) ~= "function" or type(UnitExists) ~= "function" or type(UnitIsVisible) ~= "function" then
    return nil, "IDENTITY_UNAVAILABLE"
  end
  if not knownPresence(UnitExists("player")) or not knownPresence(UnitExists(unit)) then
    return nil, "NO_UNIT"
  end
  if not knownPresence(UnitIsVisible("player")) or not knownPresence(UnitIsVisible(unit)) then
    return nil, "NOT_VISIBLE"
  end
  local player, other = UnitGUID("player"), UnitGUID(unit)
  if not nonempty(player) or not nonempty(other) then
    return nil, "IDENTITY_UNAVAILABLE"
  end
  return { player = player, other = other }
end

local function readUnitDistance(unit)
  if type(unit) ~= "string" or unit == "" then return nil, "INVALID_UNIT" end
  if type(UnitPosition) ~= "function" or type(GetTime) ~= "function" then
    return nil, "UNSUPPORTED"
  end
  local before, reason = distanceIdentity(unit)
  if not before then return nil, reason end
  local started = GetTime()
  local player, other = position("player"), position(unit)
  if not finite(started) or not player or not other then
    return nil, "POSITION_UNAVAILABLE"
  end
  if player[4] ~= other[4] then return nil, "DIFFERENT_MAP" end
  local playerAfter, otherAfter = position("player"), position(unit)
  local after = distanceIdentity(unit)
  local finished = GetTime()
  if not after or before.player ~= after.player or before.other ~= after.other then
    return nil, "UNIT_CHANGED"
  end
  if not stablePosition(player, playerAfter) or not stablePosition(other, otherAfter)
    or not finite(finished) or finished < started or finished - started > 0.3 then
    return nil, "UNSTABLE_SNAPSHOT"
  end
  local x, y, z = other[1] - player[1], other[2] - player[2], other[3] - player[3]
  local squared2D = x * x + y * y
  local squared3D = squared2D + z * z
  if not finite(squared2D) or not finite(squared3D) then
    return nil, "POSITION_UNAVAILABLE"
  end
  return {
    distance2D = sqrt(squared2D),
    distance3D = sqrt(squared3D),
    sampleTime = finished,
    kind = "unitCenter",
  }, "OK"
end

-- Arbitrary visible units, including friendly/group units and self. No facing,
-- spell/range checker or active scan is involved. Zero is a valid center
-- distance. This does not replace LibRangeCheck's hitbox/spell-range bounds.
-- The record deliberately exposes no unit token, GUID, map or coordinates.
function Private.GetWrathUnitDistance(unit)
  local ok, value, reason = pcall(readUnitDistance, unit)
  if not ok then return nil, "API_ERROR" end
  return value, reason
end

local displayDistances, displayCount, displaySerial, displayClock = {}, 0, 0
local displayPosition, displayGUID, displayExists, displayVisible, displayTime, displayReader

local function clearDisplayDistances()
  if displayCount ~= 0 then displayDistances = {} end
  displayCount, displayClock = 0, nil
end

local function sameDistanceReaders()
  return displayPosition == UnitPosition and displayGUID == UnitGUID
    and displayExists == UnitExists and displayVisible == UnitIsVisible
    and displayTime == GetTime and displayReader == Private.GetWrathUnitDistance
end

local function updateDistanceReaders()
  if not sameDistanceReaders() then
    clearDisplayDistances()
    displayPosition, displayGUID, displayExists, displayVisible, displayTime, displayReader =
      UnitPosition, UnitGUID, UnitExists, UnitIsVisible, GetTime, Private.GetWrathUnitDistance
  end
end

local function removeDisplayDistance(unit)
  if displayDistances[unit] then
    displayDistances[unit] = nil
    displayCount = displayCount - 1
  end
end

local function copyDistance(value)
  return { distance2D = value.distance2D, distance3D = value.distance3D,
    sampleTime = value.sampleTime, kind = value.kind }
end

local function readDisplayDistance(unit)
  if type(unit) ~= "string" or unit == "" then return nil, "INVALID_UNIT" end
  updateDistanceReaders()
  if type(displayPosition) ~= "function" or type(displayTime) ~= "function" or type(displayReader) ~= "function" then
    clearDisplayDistances()
    return nil, "UNSUPPORTED"
  end
  local started = GetTime()
  if not finite(started) or displayClock and started < displayClock then
    clearDisplayDistances()
    return nil, "UNSTABLE_SNAPSHOT"
  end
  local before, reason = distanceIdentity(unit)
  if not before then removeDisplayDistance(unit); return nil, reason end
  local now = GetTime()
  if not finite(now) or now < started or now - started > 0.3 or not sameDistanceReaders() then
    clearDisplayDistances()
    return nil, "UNSTABLE_SNAPSHOT"
  end
  displayClock = now
  local cached = displayDistances[unit]
  if cached and cached.player == before.player and cached.other == before.other
    and now >= cached.value.sampleTime and now - cached.value.sampleTime < 0.1 then
    displaySerial = displaySerial + 1
    cached.used = displaySerial
    return copyDistance(cached.value), "OK"
  end
  removeDisplayDistance(unit)
  local value
  value, reason = Private.GetWrathUnitDistance(unit)
  if value == nil then return nil, reason end
  local after = distanceIdentity(unit)
  local finished = GetTime()
  if not after or before.player ~= after.player or before.other ~= after.other then
    return nil, "UNIT_CHANGED"
  end
  if not finite(finished) or finished < now or finished - started > 0.3 or not sameDistanceReaders() then
    clearDisplayDistances()
    return nil, "UNSTABLE_SNAPSHOT"
  end
  displayClock = finished
  if type(value) ~= "table" or value.kind ~= "unitCenter" or not finite(value.distance2D)
    or value.distance2D < 0 or not finite(value.distance3D) or value.distance3D < value.distance2D
    or not finite(value.sampleTime) or value.sampleTime > finished or finished - value.sampleTime >= 0.1 then
    return nil, "UNSTABLE_SNAPSHOT"
  end
  if displayCount >= 64 then
    local oldest, serial
    for token, entry in pairs(displayDistances) do
      if not serial or entry.used < serial then oldest, serial = token, entry.used end
    end
    removeDisplayDistance(oldest)
  end
  displaySerial = displaySerial + 1
  displayDistances[unit] = { player = before.player, other = before.other,
    value = copyDistance(value), used = displaySerial }
  displayCount = displayCount + 1
  return copyDistance(value), "OK"
end

-- Display-only, demand-driven cache: at most 64 unit tokens and less than 0.1s
-- reuse. GUID, visibility, existence and reader identities are checked on each
-- access. No event/frame/timer or active scan is installed. Unknown is never a
-- false/zero distance; callers receive their own copy of the relative record.
function Private.GetWrathDisplayDistance(unit)
  local ok, value, reason = pcall(readDisplayDistance, unit)
  if not ok then clearDisplayDistances(); return nil, "API_ERROR" end
  return value, reason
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
