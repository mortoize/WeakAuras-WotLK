-- Optional native readers for the original-client port. No global API changes.
local _, Private = ...
local unpack, select, type, pcall = unpack, select, type, pcall
local floor, abs, sqrt, cos, sin, atan, pi = math.floor, math.abs, math.sqrt, math.cos, math.sin, math.atan, math.pi

-- Explicit Lua Lab sessions only. Never retain the meter, user identifiers or
-- event payloads. A missing, partial or failed observer cannot own dispatch.
function Private.GetLabMeter()
  local m = rawget(_G, "MortoizeLabMeter")
  if type(m) ~= "table" or rawget(m, "version") ~= 1 then return end
  local mode = rawget(m, "mode")
  if (mode == "baseline" or mode == "verify" or mode == "candidate")
    and type(rawget(m, "Count")) == "function" and type(rawget(m, "Start")) == "function"
    and type(rawget(m, "Finish")) == "function" then return m end
end

function Private.LabCount(m, key, amount)
  return pcall(m.Count, m, "WA", key, amount or 1)
end

function Private.LabStart(m, key)
  local ok, t = pcall(m.Start, m, "WA", key)
  if ok then return t end
end

function Private.LabFinish(m, key, t)
  if t ~= nil then pcall(m.Finish, m, "WA", key, t) end
end

local function finite(value)
  return type(value) == "number" and value == value and value ~= math.huge and value ~= -math.huge
end

local function pack(...)
  return { n = select("#", ...), ... }
end

local function flag(value)
  return finite(value) and value == floor(value)
end

local function nonempty(value)
  return type(value) == "string" and value ~= ""
end

local function positiveInteger(value)
  return flag(value) and value > 0
end

-- The shared library owns callback-context qualification. Keep only a WA
-- boundary here; incomplete/throwing/malformed libraries cannot replace the
-- complete supplied legacy tuple or reopen the unqualified native-only path.
local sharedStub, sharedLookup, sharedMinor, sharedLibrary
local function combatLogLibrary()
  local stub = LibStub
  if type(stub) ~= "table" then return nil end
  local lookup = rawget(stub, "GetLibrary")
  local minors = rawget(stub, "minors")
  local minor = type(minors) == "table" and rawget(minors, "LibMortoizeWrathAPI-1.0")
  if type(lookup) ~= "function" then return nil end
  if stub ~= sharedStub or lookup ~= sharedLookup or minor ~= sharedMinor or not sharedLibrary then
    sharedStub, sharedLookup, sharedMinor = stub, lookup, minor
    sharedLibrary = nil
    local ok, library = pcall(lookup, stub, "LibMortoizeWrathAPI-1.0", true)
    if ok and type(library) == "table" and rawget(library, "API_VERSION") == 1
      and type(rawget(library, "GetContractVersion")) == "function" then
      local valid, api, revision = pcall(library.GetContractVersion, library)
      if valid and api == 1 and finite(revision) and revision >= 1 and revision % 1 == 0 then
        sharedLibrary = library
      end
    end
  end
  local library = sharedLibrary
  if library and rawget(library, "API_VERSION") == 1 then
    return library
  end
end

-- Diagnostic only. Compare a replay (including unpack) to a protected
-- direct read in the same callback. The result cannot drive dispatch.
-- Event arguments stay local to WA and never enter meter records.
local function directTuple(ok, timestamp, kind, hidden, src, srcName, srcFlags, srcRaid,
    dst, dstName, dstFlags, dstRaid, ...)
  if not ok or type(hidden) ~= "boolean" or not flag(srcRaid) or not flag(dstRaid) then return end
  return pack(timestamp, kind, src, srcName, srcFlags, dst, dstName, dstFlags, ...)
end

local function profileDirect(m, ...)
  local ready, allowed = pcall(m.CanMatch, m, "cleu_direct")
  if not ready then Private.LabCount(m, "direct_error"); return end
  if allowed ~= true then return end
  local getter = rawget(_G, "CombatLogGetCurrentEventInfo")
  if type(getter) ~= "function" then
    local ns = rawget(_G, "C_CombatLog")
    getter = type(ns) == "table" and rawget(ns, "GetCurrentEventInfo")
  end
  if type(getter) ~= "function" then Private.LabCount(m, "direct_missing"); return end
  local legacy, left, right = pack(...)
  local function baseline()
    left = pack(unpack(legacy, 1, legacy.n))
    return true
  end
  local function candidate()
    right = directTuple(pcall(getter))
    return right ~= nil
  end
  local ok, equal = pcall(m.Matched, m, "WA", "cleu_direct", baseline, candidate)
  if ok and equal == nil then return end
  if not ok or not left or not right then Private.LabCount(m, "direct_error"); return end
  if equal ~= true or left.n ~= right.n then Private.LabCount(m, "direct_diff"); return end
  for i = 1, left.n do
    if not rawequal(left[i], right[i]) then Private.LabCount(m, "direct_diff"); return end
  end
  Private.LabCount(m, "direct_ok")
end

-- An eight-field 3.3.5 header is distinguishable from a modern header
-- (boolean hideCaster). Preserve the whole callback including nil payloads.
local function completeHeader(ts, event, src, srcName, srcFlags, dst, dstName, dstFlags)
  return finite(ts) and nonempty(event)
    and (src == nil or type(src) == "string") and (srcName == nil or type(srcName) == "string")
    and flag(srcFlags) and srcFlags >= 0
    and (dst == nil or type(dst) == "string") and (dstName == nil or type(dstName) == "string")
    and flag(dstFlags) and dstFlags >= 0
end

function Private.GetCombatLogEventInfo(...)
  local count = select("#", ...)
  if count < 8 then return end
  local m = Private.GetLabMeter()
  local profile = m and m.mode == "baseline" and rawget(m, "profile") == true
    and type(rawget(m, "CanMatch")) == "function" and type(rawget(m, "Matched")) == "function"
  -- The old adapter only accepted identical tuples. For a qualified callback
  -- avoid reading a second, mutable latest-event registry and comparing copies.
  if (not m or profile or m.mode == "candidate") and completeHeader(...) then
    if m then Private.LabCount(m, "cleu_direct_hit") end
    if profile then profileDirect(m, ...) end
    return ...
  end
  local library = combatLogLibrary()
  if library and type(rawget(library, "GetCombatLogEventInfo")) == "function" then
    local capability = rawget(library, "GetCapability")
    if type(capability) ~= "function" then
      if m then Private.LabCount(m, "cleu_fallback") end
      if profile then profileDirect(m, ...) end
      return ...
    end
    local ok, status, provider = pcall(capability, library, "combatlog")
    -- Absence is a normal legacy profile. Do not allocate a result table or
    -- compare fields that the shared helper would return unchanged anyway.
    -- Capability is read each time so late native install/removal is visible.
    if not ok or status ~= "available" or provider ~= "native" then
      if m then Private.LabCount(m, "cleu_fallback") end
      if profile then profileDirect(m, ...) end
      return ...
    end
    if m then Private.LabCount(m, "cleu_normalize") end
    local result = pack(pcall(library.GetCombatLogEventInfo, library, ...))
    if profile then profileDirect(m, ...); profile = false end
    if result[1] and result.n == count + 1 then
      local matches = true
      for index = 1, count do
        if not rawequal(result[index + 1], (select(index, ...))) then
          matches = false
          break
        end
      end
      if matches then return unpack(result, 2, result.n) end
    end
  end
  if m then Private.LabCount(m, "cleu_fallback") end
  if profile then profileDirect(m, ...) end
  return ...
end

-- Cast-time DoT snapshots are a separate session-only pilot. A native index
-- reader still reconciles/copies every aura; fewer Lua calls are not evidence
-- that this complete workload is faster. Persistent trigger caches stay separate.
local auraSnapshotPilot = false
function Private.SetWrathAuraSnapshotPilot(enabled)
  if type(enabled) ~= "boolean" then return false end
  auraSnapshotPilot = enabled
  return true
end

function Private.IsWrathAuraSnapshotPilotEnabled()
  return auraSnapshotPilot
end

local function present(value)
  return value == true or type(value) == "number" and value > 0
end

local function captureAuraQueries(queries)
  if not auraSnapshotPilot or type(queries) ~= "table" or #queries < 1 or #queries > 3 then return end
  local library = combatLogLibrary()
  local capture = library and rawget(library, "CaptureUnitAuras")
  if type(capture) ~= "function" or type(UnitGUID) ~= "function" or type(UnitExists) ~= "function" or type(UnitIsVisible) ~= "function" then return end
  local guid, exists, visible = UnitGUID, UnitExists, UnitIsVisible
  local api = C_UnitAuras
  local getter = type(api) == "table" and rawget(api, "GetAuraDataByIndex")
  if type(getter) ~= "function" then return end
  local before, result, requests = {}, {}, {}
  for key in pairs(queries) do
    if not positiveInteger(key) or key > #queries then return end
  end
  for index = 1, #queries do
    local query = rawget(queries, index)
    if type(query) ~= "table" or not nonempty(query.unit) or not positiveInteger(query.limit) or query.limit > 512
      or (query.filter ~= "HELPFUL" and query.filter ~= "HARMFUL") then return end
    local id = guid(query.unit)
    if not nonempty(id) or not present(exists(query.unit)) or not present(visible(query.unit)) then return end
    before[index] = id
    requests[index] = {unit = query.unit, filter = query.filter, limit = query.limit}
  end
  for index, query in ipairs(requests) do
    local status, snapshot = capture(library, query.unit, query.filter, query.limit)
    if status ~= "ok" or type(snapshot) ~= "table" or snapshot.guid ~= before[index] or snapshot.provider ~= "native"
      or snapshot.filter ~= query.filter or snapshot.limit ~= query.limit or type(snapshot.complete) ~= "boolean"
      or not flag(snapshot.count) or snapshot.count < 0 or snapshot.count > query.limit or type(snapshot.records) ~= "table"
    then return end
    local records = {}
    for i = 1, snapshot.count do
      local row = rawget(snapshot.records, i)
      if type(row) ~= "table" or not positiveInteger(rawget(row, "spellId"))
        or not flag(rawget(row, "applications")) or row.applications < 0 then return end
      records[i] = {spellId = row.spellId, applications = row.applications}
    end
    for key in pairs(snapshot.records) do
      if not positiveInteger(key) or key > snapshot.count then return end
    end
    if not snapshot.complete and snapshot.count ~= query.limit then return end
    result[index] = records
  end
  if UnitGUID ~= guid or UnitExists ~= exists or UnitIsVisible ~= visible or C_UnitAuras ~= api
    or rawget(api, "GetAuraDataByIndex") ~= getter or rawget(library, "CaptureUnitAuras") ~= capture then return end
  for index, query in ipairs(requests) do
    if guid(query.unit) ~= before[index] or not present(exists(query.unit)) or not present(visible(query.unit)) then return end
  end
  return result
end

function Private.CaptureWrathAuraQueries(queries)
  local ok, result = pcall(captureAuraQueries, queries)
  if ok then return result end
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
  return player, nil, target
end

local function sameIdentity(player, target, attackable)
  local current, _, other = identity(attackable)
  return current == player and other == target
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
  local playerGUID, reason, targetGUID = identity(true)
  if not playerGUID then
    return nil, reason
  end
  local weaponID
  if selectedName == "Ranged" then
    weaponID, reason = rangedWeapon()
    if not weaponID then return nil, reason end
  end
  local value = C_SwingTimer.IsTargetWithinSwingRange(selected)
  local sameWeapon = not weaponID or GetInventoryItemID("player", 18) == weaponID
  if not sameIdentity(playerGUID, targetGUID, true) then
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

-- The host is always queried. Only immutable, exactly equal observations
-- can share a private table, including an exact map and Z check.
local function checkedPosition(previous, x, y, z, map, ...)
  if select("#", ...) ~= 0 then return nil end
  if previous and previous[1] == x and previous[2] == y and previous[3] == z
      and previous[4] == map then return previous end
  if not finite(x) or not finite(y) or not finite(z)
    or not finite(map) or map < 0 or map ~= floor(map) then return nil end
  return {x, y, z, map}
end

local function position(unit, previous, meter, key)
  if meter then Private.LabCount(meter, key) end
  return checkedPosition(previous, UnitPosition(unit))
end

local function stablePosition(before, after)
  if before == after then return true end
  if not after or before[4] ~= after[4] then
    return false
  end
  local x, y, z = before[1] - after[1], before[2] - after[2], before[3] - after[3]
  return x * x + y * y + z * z <= 0.0001
end

local function knownPresence(value)
  -- Stock 3.3.5a returns 1 for visible/existing units.
  return value == 1 or value == true or finite(value) and value > 0
end

local function distanceIdentity(unit)
  if type(UnitGUID) ~= "function" or type(UnitExists) ~= "function" or type(UnitIsVisible) ~= "function" then
    return nil, nil, "IDENTITY_UNAVAILABLE"
  end
  if not knownPresence(UnitExists("player")) or not knownPresence(UnitExists(unit)) then
    return nil, nil, "NO_UNIT"
  end
  if not knownPresence(UnitIsVisible("player")) or not knownPresence(UnitIsVisible(unit)) then
    return nil, nil, "NOT_VISIBLE"
  end
  local player, other = UnitGUID("player"), UnitGUID(unit)
  if not nonempty(player) or not nonempty(other) then
    return nil, nil, "IDENTITY_UNAVAILABLE"
  end
  -- Never allocate an identity record on the per-frame display path.
  return player, other
end

local function readUnitDistance(unit, meter, started, playerGUID, unitGUID, player, other)
  if type(unit) ~= "string" or unit == "" then return nil, "INVALID_UNIT" end
  if type(UnitPosition) ~= "function" or type(GetTime) ~= "function" then
    return nil, "UNSUPPORTED"
  end
  if not playerGUID then
    local reason
    playerGUID, unitGUID, reason = distanceIdentity(unit)
    if not playerGUID then return nil, reason end
    started = GetTime()
  end
  if not player then
    player = position("player", nil, meter, "pos_display")
    other = position(unit, nil, meter, "pos_display")
  end
  if not finite(started) or not player or not other then
    return nil, "POSITION_UNAVAILABLE"
  end
  if player[4] ~= other[4] then return nil, "DIFFERENT_MAP" end
  local playerAfter = position("player", player, meter, "pos_display")
  local otherAfter = position(unit, other, meter, "pos_display")
  local currentPlayer, currentUnit = distanceIdentity(unit)
  local finished = GetTime()
  if playerGUID ~= currentPlayer or unitGUID ~= currentUnit then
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
  }, "OK", player, other
end

-- Arbitrary visible units, including friendly/group units and self. No facing,
-- spell/range checker or active scan is involved. Zero is a valid center
-- distance. This does not replace LibRangeCheck's hitbox/spell-range bounds.
-- The record deliberately exposes no unit token, GUID, map or coordinates.
local function measureUnitDistance(unit, meter, detail)
  if meter then Private.LabCount(meter, "unit_distance") end
  local ok, value, reason, player, other = pcall(readUnitDistance, unit, detail)
  if not ok then return nil, "API_ERROR" end
  return value, reason, player, other
end

function Private.GetWrathUnitDistance(unit)
  local value, reason = measureUnitDistance(unit, Private.GetLabMeter())
  return value, reason
end

local nativeDistance = Private.GetWrathUnitDistance
local displayDistances, displayCount, displaySerial, displayClock = {}, 0, 0
local displayPosition, displayGUID, displayExists, displayVisible, displayTime, displayReader

-- Raw pairs live only inside one synchronous FRAME_UPDATE dispatch.
-- A nested dispatch abandons the outer pair. Clock equality is insufficient.
local frameSerial, activeFrame = 0, nil
function Private.EndWrathPositionFrame()
  local entry = displayDistances.target
  if entry and entry.playerPosition then
    entry.playerPosition, entry.targetPosition, entry.fromDirection = nil, nil, nil
  end
  activeFrame = nil
end

function Private.StartWrathPositionFrame()
  Private.EndWrathPositionFrame()
  frameSerial = frameSerial + 1
  activeFrame = frameSerial
end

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

-- Only Range Check's missing-target fast path may discard an entry.
-- No assumed hitbox or fabricated distance, even for an immediate retarget.
function Private.DropMissingRangeTarget()
  if type(UnitExists) ~= "function" then return false end
  local ok, exists = pcall(UnitExists, "target")
  if not ok or exists then return false end
  removeDisplayDistance("target")
  return true
end

local function copyDistance(value)
  return { distance2D = value.distance2D, distance3D = value.distance3D,
    sampleTime = value.sampleTime, kind = value.kind }
end

-- Only replay the output conversion. Do not query positions or advance a
-- cache twice, and compare the resulting fields outside both timed calls.
local function distanceFields(value)
  return value.distance3D, value.kind, value.sampleTime
end

local function compareDistance(m, value)
  local ready, allowed = pcall(m.CanMatch, m, "range_pair")
  if not ready then Private.LabCount(m, "range_error"); return end
  if allowed ~= true then return end
  local a, b, c, d, e, f
  local function baseline()
    a, b, c = distanceFields(copyDistance(value))
    return true
  end
  local function candidate()
    d, e, f = distanceFields(value)
    return true
  end
  local ok, equal = pcall(m.Matched, m, "WA", "range_pair", baseline, candidate)
  if ok and equal == nil then return end
  if not ok or not a or not d then Private.LabCount(m, "range_error")
  elseif equal ~= true or a ~= d or b ~= e or c ~= f then Private.LabCount(m, "range_diff")
  else Private.LabCount(m, "range_ok") end
end

local function readDisplayDistance(unit, fields, meter)
  if type(unit) ~= "string" or unit == "" then return nil, "INVALID_UNIT" end
  updateDistanceReaders()
  if type(displayPosition) ~= "function" or type(displayTime) ~= "function" or type(displayReader) ~= "function" then
    -- updateDistanceReaders already invalidates the cache on replacement.
    return nil, "UNSUPPORTED"
  end
  local frame = unit == "target" and activeFrame
  local scoped = frame and displayReader == nativeDistance
  local detail = unit == "target" and meter and rawget(meter, "positionDetail") == true and meter
  local started = GetTime()
  if not finite(started) or displayClock and started < displayClock then
    clearDisplayDistances()
    return nil, "UNSTABLE_SNAPSHOT"
  end
  local playerGUID, unitGUID, reason = distanceIdentity(unit)
  if not playerGUID then removeDisplayDistance(unit); return nil, reason end
  local now = GetTime()
  if not finite(now) or now < started or now - started > 0.3 or not sameDistanceReaders() then
    clearDisplayDistances()
    return nil, "UNSTABLE_SNAPSHOT"
  end
  displayClock = now
  local cached = displayDistances[unit]
  local firstPlayer, firstTarget
  if not scoped and cached and cached.playerPosition and now ~= cached.value.sampleTime then
    cached.playerPosition, cached.targetPosition = nil, nil
  end
  if cached and cached.player == playerGUID and cached.other == unitGUID
    and now >= cached.value.sampleTime and now - cached.value.sampleTime < 0.1 then
    local hit = true
    if scoped and cached.fromDirection and cached.playerPosition then
      firstPlayer = position("player", cached.playerPosition, detail, "pos_display")
      firstTarget = position(unit, cached.targetPosition, detail, "pos_display")
      if not firstPlayer or not firstTarget then
        removeDisplayDistance(unit)
        return nil, "POSITION_UNAVAILABLE"
      end
      hit = firstPlayer == cached.playerPosition and firstTarget == cached.targetPosition
      if hit then
        local currentPlayer, currentUnit = distanceIdentity(unit)
        local checked = GetTime()
        if currentPlayer ~= playerGUID or currentUnit ~= unitGUID or not sameDistanceReaders()
          or displayDistances.target ~= cached or frame ~= activeFrame or not finite(checked)
          or checked < now or checked - cached.value.sampleTime >= 0.1 then
          removeDisplayDistance(unit)
          return nil, "UNSTABLE_SNAPSHOT"
        end
        displayClock = checked
        if detail then Private.LabCount(detail, "pos_forward") end
      elseif detail then Private.LabCount(detail, "pos_changed") end
    elseif detail then Private.LabCount(detail, "pos_hit") end
    if hit then
      displaySerial = displaySerial + 1
      cached.used = displaySerial
      if meter then Private.LabCount(meter, "distance_hit") end
      return fields and cached.value or copyDistance(cached.value), "OK", true
    end
  end
  removeDisplayDistance(unit)
  local value, playerPosition, targetPosition
  if scoped then
    -- The initial identity and time checks above already bracket this
    -- read. Keep readUnitDistance's final checks and the outer protection.
    if meter then Private.LabCount(meter, "unit_distance") end
    value, reason, playerPosition, targetPosition =
      readUnitDistance(unit, detail, now, playerGUID, unitGUID, firstPlayer, firstTarget)
  elseif unit == "target" and displayReader == nativeDistance then
    value, reason, playerPosition, targetPosition = measureUnitDistance(unit, meter, detail)
  else
    value, reason = Private.GetWrathUnitDistance(unit)
  end
  if value == nil then return nil, reason end
  local finished
  if scoped then
    if frame ~= activeFrame then return nil, "UNSTABLE_SNAPSHOT" end
    finished = value.sampleTime
  else
    local currentPlayer, currentUnit = distanceIdentity(unit)
    finished = GetTime()
    if playerGUID ~= currentPlayer or unitGUID ~= currentUnit then
      return nil, "UNIT_CHANGED"
    end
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
  displayDistances[unit] = { player = playerGUID, other = unitGUID,
    value = scoped and value or copyDistance(value), used = displaySerial,
    playerPosition = playerPosition, targetPosition = targetPosition }
  displayCount = displayCount + 1
  if scoped and detail then Private.LabCount(detail, "pos_seed") end
  return fields and displayDistances[unit].value or copyDistance(value), "OK"
end

-- Display-only, demand-driven cache: at most 64 unit tokens and less than 0.1s
-- reuse. GUID, visibility, existence and reader identities are checked on each
-- access. No event/frame/timer or active scan is installed. Unknown is never a
-- false/zero distance; callers receive their own copy of the relative record.
function Private.GetWrathDisplayDistance(unit)
  local meter = Private.GetLabMeter()
  if meter then Private.LabCount(meter, "display_distance") end
  local ok, value, reason = pcall(readDisplayDistance, unit, false, meter)
  if not ok then clearDisplayDistances(); return nil, "API_ERROR" end
  return value, reason
end

-- Internal scalar display consumers need no mutable result table. Keep the
-- same cache and validation boundary, including the protected reader call.
function Private.GetWrathDisplayDistanceFields(unit)
  local meter = Private.GetLabMeter()
  if meter then Private.LabCount(meter, "display_distance") end
  local sample = meter and rawget(meter, "phaseSample") == true
  local detail = sample and rawget(meter, "rangeDetail") == true
  local token = detail and Private.LabStart(meter, "range_display")
  local ok, value, _, hit = pcall(readDisplayDistance, unit, true, meter)
  if detail then Private.LabFinish(meter, "range_display", token) end
  if not ok then clearDisplayDistances(); return nil end
  if value then
    local distance, kind, timestamp = distanceFields(value)
    if hit and sample and rawget(meter, "rangePairs") == true
      and type(rawget(meter, "CanMatch")) == "function" and type(rawget(meter, "Matched")) == "function" then
      local replay = detail and Private.LabStart(meter, "range_replay")
      compareDistance(meter, value)
      if detail then Private.LabFinish(meter, "range_replay", replay) end
    end
    return distance, kind, timestamp
  end
  return nil
end

local directions = { "FRONT", "FRONT_LEFT", "LEFT", "BACK_LEFT", "BACK", "BACK_RIGHT", "RIGHT", "FRONT_RIGHT" }
local function readDirection(meter)
  if type(UnitPosition) ~= "function" or type(GetPlayerFacing) ~= "function" or type(GetTime) ~= "function" then
    return nil, "UNSUPPORTED"
  end
  -- Replacements of the independent display reader keep full ownership.
  updateDistanceReaders()
  local frame = activeFrame
  local probes = meter and rawget(meter, "positionDetail") == true and meter
  local entry = displayDistances.target
  local share = displayReader == nativeDistance
  local playerGUID, reason, targetGUID = identity(false)
  if not playerGUID then
    return nil, reason
  end
  local started = GetTime()
  local facingReader = GetPlayerFacing
  -- A paired dispatch can span clock ticks. Always query both current
  -- positions and both headings before accepting the shared observations.
  local reverse = share and entry and entry.playerPosition and not entry.fromDirection
    and (entry.value.sampleTime == started or (frame and finite(started)
      and started >= entry.value.sampleTime and started - entry.value.sampleTime < 0.1))
    and entry.player == playerGUID and entry.other == targetGUID
  local heading = GetPlayerFacing()
  local player = position("player", reverse and entry.playerPosition, probes, "pos_direction")
  local target = position("target", reverse and entry.targetPosition, probes, "pos_direction")
  if not finite(started) or not player or not target or not finite(heading) then
    return nil, "POSITION_UNAVAILABLE"
  end
  if player[4] ~= target[4] then
    return nil, "DIFFERENT_MAP"
  end
  if reverse and (player ~= entry.playerPosition or target ~= entry.targetPosition) then
    reverse = false
    if probes then Private.LabCount(probes, "pos_changed") end
  end
  reverse = reverse and entry == displayDistances.target and sameDistanceReaders() and frame == activeFrame
  local playerAfter, targetAfter
  if reverse then
    playerAfter, targetAfter = entry.playerPosition, entry.targetPosition
  else
    playerAfter = position("player", player, probes, "pos_direction")
    targetAfter = position("target", target, probes, "pos_direction")
  end
  if entry then entry.playerPosition, entry.targetPosition, entry.fromDirection = nil, nil, nil end
  local headingAfter, finished = GetPlayerFacing(), GetTime()
  if not sameIdentity(playerGUID, targetGUID, false) then
    return nil, "TARGET_CHANGED"
  end
  if not sameDistanceReaders() or facingReader ~= GetPlayerFacing
    or not stablePosition(player, playerAfter) or not stablePosition(target, targetAfter)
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
  local sine, cosine = sin(heading), cos(heading)
  local angle = wrap(atan2(-x * sine + y * cosine, x * cosine + y * sine)) * 180 / pi
  local magnitude = abs(angle)
  local result = {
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
  }
  -- The next display read still checks player and target visibility, GUIDs,
  -- time and reader identities. Never lend the mutable direction result.
  if share and frame == activeFrame and entry == displayDistances.target and (not displayClock or started >= displayClock)
    and sameDistanceReaders() then
    local detail = meter and rawget(meter, "rangeDetail") == true
    if reverse and detail then Private.LabCount(meter, "distance_reverse") end
    if reverse and frame and probes then Private.LabCount(probes, "pos_reverse") end
    if frame and entry and (entry.player ~= playerGUID or entry.other ~= targetGUID) then
      removeDisplayDistance("target")
      entry = nil
    end
    if not entry and displayCount < 64 then
      displaySerial = displaySerial + 1
      displayDistances.target = { player = playerGUID, other = targetGUID, used = displaySerial,
        value = { distance2D = result.distance2D, distance3D = result.distance3D,
          sampleTime = finished, kind = "unitCenter" } }
      displayCount, displayClock = displayCount + 1, finished
      if detail then Private.LabCount(meter, "distance_pending") end
    elseif entry and entry.player == playerGUID and entry.other == targetGUID
      and (finished > entry.value.sampleTime or (finished == entry.value.sampleTime and not reverse)) then
      entry.value.distance2D, entry.value.distance3D = result.distance2D, result.distance3D
      entry.value.sampleTime = finished
      displayClock = finished
      if meter and rawget(meter, "loopMetrics") == true then Private.LabCount(meter, "distance_seed") end
    end
    local current = frame and displayDistances.target
    if current and current.player == playerGUID and current.other == targetGUID
        and current.value.sampleTime == finished then
      current.playerPosition, current.targetPosition, current.fromDirection = player, target, true
    end
  end
  return result, "OK"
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
  local meter = Private.GetLabMeter()
  if meter then Private.LabCount(meter, "target_direction") end
  local ok, value, reason = pcall(readDirection, meter)
  -- A failed pose can signal an intervening visibility or map change.
  -- Revalidate on the next display query rather than lending old geometry.
  if not value and reason ~= "UNSUPPORTED" or not ok then removeDisplayDistance("target") end
  if not ok then
    return nil, "API_ERROR"
  end
  return value, reason
end
