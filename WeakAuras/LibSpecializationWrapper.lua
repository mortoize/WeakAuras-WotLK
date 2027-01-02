if not WeakAuras.IsLibsOK() then return end

---@type string
local AddonName = ...
---@class Private
local Private = select(2, ...)

local LibSpec = WeakAuras.LGT

local subscribers = {}

---@class LibSpecWrapper
---@field Register fun(callback: fun(unit: string))
---@field SpecForUnit fun(unit: string): number?
---@field SpecRolePositionForUnit fun(unit: string): number?, string?, string?
---@field CheckTalentForUnit fun(unit: string, talentId: number): boolean?
---@field CheckGlyphForUnit fun(unit: string, glyphId: number): boolean?
Private.LibSpecWrapper = {
  Register = function(_) end,
  SpecForUnit = function(_) end,
  SpecRolePositionForUnit = function(_) end,
  CheckTalentForUnit = function(_, _) end,
  CheckGlyphForUnit = function(_, _) end,
}

local resolvePower
if LibSpec then
  -- The bundled LGT 57 sums each byte of the three active tree strings on
  -- every query. Memoize only those three sums for the player Power path.
  -- No roster references are retained. The live role, class, current talent
  -- group and all three strings are checked again even inside a single frame.
  local library = "LibGroupTalents-1.0"
  local stub = type(LibStub) == "table" and LibStub
  local original = LibSpec.GetUnitTalentSpec
  local byGuid = LibSpec.GetGUIDTalentSpec
  local lastGUID, lastClass, first, second, third, n1, n2, n3
  local function powerTrees(unit, class)
    if unit == "player" and stub and stub == LibStub and type(stub.minors) == "table" and stub.minors[library] == 57
      and type(stub.libs) == "table" and stub.libs[library] == LibSpec and WeakAuras.LGT == LibSpec
      and LibSpec.GetUnitTalentSpec == original and byGuid and LibSpec.GetGUIDTalentSpec == byGuid
      and type(LibSpec.roster) == "table" then
      local guid = UnitGUID(unit)
      local r = guid and LibSpec.roster[guid]
      local trees = type(r) == "table" and r.class == class and type(r.talents) == "table" and r.talents[r.active]
      if type(trees) == "table" and #trees == 3 then
        local a, b, c = trees[1], trees[2], trees[3]
        if guid == lastGUID and class == lastClass and a == first and b == second and c == third then
          return nil, n1, n2, n3
        end
        if type(a) == "string" and type(b) == "string" and type(c) == "string" then
          local _, x, y, z = LibSpec:GetUnitTalentSpec(unit)
          if guid == UnitGUID(unit) and type(x) == "number" and type(y) == "number" and type(z) == "number" then
            lastGUID, lastClass, first, second, third, n1, n2, n3 = guid, class, a, b, c, x, y, z
          end
          return nil, x, y, z
        end
      end
    end
    return LibSpec:GetUnitTalentSpec(unit)
  end

  local function ResolveSpecForUnit(unit, role, knownClass)
    if not unit then return end

    local class = knownClass or select(2, UnitClass(unit))
    local specIDsByTree = class and Private.specIDByClassAndTree[class]
    if not specIDsByTree then return end

    local _, tree1, tree2, tree3
    if knownClass then
      _, tree1, tree2, tree3 = powerTrees(unit, class)
    else
      _, tree1, tree2, tree3 = LibSpec:GetUnitTalentSpec(unit)
    end
    if not tree1 then return end

    local treeIndex = 1
    if tree2 > tree1 and tree2 > tree3 then
      treeIndex = 2
    elseif tree3 > tree1 and tree3 > tree2 then
      treeIndex = 3
    end

    local specID = specIDsByTree[treeIndex]
    -- LibGroupTalents does not distinguish Feral and Guardian.
    if specID == 103 and (role or LibSpec:GetUnitRole(unit)) == "tank" then
      return 104
    end
    return specID
  end

  -- Share a class lookup within one evaluation only.
  resolvePower = function(unit)
    local role = LibSpec:GetUnitRole(unit)
    local class = unit and select(2, UnitClass(unit))
    return ResolveSpecForUnit(unit, role, class), role, class
  end

  function Private.LibSpecWrapper.Register(f)
    tinsert(subscribers, f)
  end

  function Private.LibSpecWrapper.SpecForUnit(unit)
    return ResolveSpecForUnit(unit)
  end

  function Private.LibSpecWrapper.SpecRolePositionForUnit(unit)
    local role = LibSpec:GetUnitRole(unit)
    local position = role == "caster" and "RANGED"
                  or role == "melee" and "MELEE"
                  or role
    return ResolveSpecForUnit(unit, role), role, position
  end

  function Private.LibSpecWrapper.CheckTalentForUnit(unit, talentId)
    local talentName = GetSpellInfo(talentId)
    if talentName then
      return LibSpec:UnitHasTalent(unit, talentName) and true or nil
    end
  end

  function Private.LibSpecWrapper.CheckGlyphForUnit(unit, glyphId)
    return LibSpec:UnitHasGlyph(unit, glyphId)
  end

  function Private.LibSpecWrapper.CallbackHandler(_, _, _, unit)
    if unit then
      for _, f in ipairs(subscribers) do
        f(unit)
      end
    end
  end

  LibSpec.RegisterCallback(Private.LibSpecWrapper, "LibGroupTalents_Update", "CallbackHandler")
  LibSpec.RegisterCallback(Private.LibSpecWrapper, "LibGroupTalents_RoleChange", "CallbackHandler")
end

-- The generated Power prototype requests a pair of values together. Keep
-- both API lookups live even when two triggers run in a single frame.
function Private.ExecEnv.PowerValues(unit, kind)
  local value = UnitPower(unit, kind)
  return value, math.max(1, UnitPowerMax(unit, kind))
end

function Private.ExecEnv.PowerPrimary(unit)
  local m = rawget(_G, "MortoizeLabMeter")
  if m and Private.ExecEnv.EngineBaseline and Private.ExecEnv.EngineBaseline(m) then return true end
  local name, realm = WeakAuras.UnitNameWithRealm(unit)
  local primary = UnitPowerType(unit)
  local value = UnitPower(unit, nil)
  return false, name, realm, primary, value, math.max(1, UnitPowerMax(unit, nil))
end

-- Power needs both values on every frame. The stock wrapper resolves the
-- same talent tree in both calls. Do it once, preserving replacement readers.
local spec, specRole = Private.LibSpecWrapper.SpecForUnit, Private.LibSpecWrapper.SpecRolePositionForUnit
function Private.ExecEnv.PowerSpec(unit)
  if resolvePower and WeakAuras.SpecForUnit == spec and WeakAuras.SpecRolePositionForUnit == specRole then
    return resolvePower(unit)
  end
  local id = WeakAuras.SpecForUnit(unit)
  local _, role = WeakAuras.SpecRolePositionForUnit(unit)
  return id, role
end

-- Cache the derived string only. Vehicle and unit swaps change the raw
-- key, and other units never overwrite the player entry.
local playerGUID, playerID
function Private.ExecEnv.PowerNpcID(unit)
  local guid = UnitGUID(unit) or ""
  if unit == "player" and guid == playerGUID then return playerID end
  local id = tostring(tonumber(string.sub(guid, 8, 12), 16) or "")
  if unit == "player" then playerGUID, playerID = guid, id end
  return id
end

-- Export for GenericTrigger
WeakAuras.SpecForUnit = Private.LibSpecWrapper.SpecForUnit
WeakAuras.SpecRolePositionForUnit = Private.LibSpecWrapper.SpecRolePositionForUnit
WeakAuras.CheckTalentForUnit = Private.LibSpecWrapper.CheckTalentForUnit
WeakAuras.CheckGlyphForUnit = Private.LibSpecWrapper.CheckGlyphForUnit

-- Export for Spec & Class Trigger
function Private.ExecEnv.GetSpecialization()
  return Private.LibSpecWrapper.SpecForUnit("player")
end

function Private.ExecEnv.GetSpecializationInfo(specID)
  local specInfo = Private.specInfoByID[specID]
  if specInfo then
    return specInfo.id, specInfo.name, nil, specInfo.icon
  end
end
