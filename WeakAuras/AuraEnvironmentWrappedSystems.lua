if not WeakAuras.IsLibsOK() then return end
---@type string
local AddonName = ...
---@class Private
local Private = select(2, ...)
local L = WeakAuras.L

--- @class AuraEnvironmentWrappedSystem
--- @field Get fun(systemName: string, id: auraId, cloneId: string?): any

--- @type AuraEnvironmentWrappedSystem
Private.AuraEnvironmentWrappedSystem = {
  Get = function(systemName, id, cloneId)
  end
}

--- @type table<auraId, table<string, table<string, any>>> Table of id, cloneId, systemName to wrapped system
local wrappers = {}
local owners = {}

--- @type fun(_: any, uid: uid, id: auraId)
local function OnDelete(_, uid, id)
  local owner = owners[id]
  if owner then
    owner.active = false
    -- Other auras can share a function container; cancel only these schedules.
    for cancel in pairs(owner.pending) do cancel() end
    wipe(owner.pending)
  end
  wrappers[id] = nil
  owners[id] = nil
end

--- @type fun(_: any, uid: uid, oldId: auraId, newId: auraId)
local function OnRename(_, uid, oldId, newId)
  wrappers[newId] = wrappers[oldId]
  wrappers[oldId] = nil
  owners[newId] = owners[oldId]
  owners[oldId] = nil
  if owners[newId] then owners[newId].id = newId end
end

Private.callbacks:RegisterCallback("Delete", OnDelete)
Private.callbacks:RegisterCallback("Rename", OnRename)

local WrapData = {
  C_Timer = {
    { name = "After", arg = 2},
    { name = "NewTimer", arg = 2},
    { name = "NewTicker", arg = 2}
  }
}

--- @type fun(owner: table, cloneId: string, system: any, funcs: {name: string, arg: number}[])
--- @return table wrappedSystem
local function Wrap(owner, cloneId, system, funcs)
  local wrappedSystem = {}
  for _, data in ipairs(funcs) do
    wrappedSystem[data.name] = function(...)
      local packed = SafePack(...)
      local oldArg = select(data.arg, ...)
      local function wrapCallback(callback)
        return function(...)
          if not owner.active then return end
          local region = WeakAuras.GetRegion(owner.id, cloneId)
          if region then
            Private.ActivateAuraEnvironmentForRegion(region)
            local ok, err = pcall(callback, ...)
            local handled, handlerError = true
            if not ok then
              handled, handlerError = pcall(function()
                Private.GetErrorHandlerId(owner.id, L["Callback function"])(err)
              end)
            end
            Private.ActivateAuraEnvironment()
            if not handled then error(handlerError, 0) end
          else
            callback(...)
          end
        end
      end
      packed[data.arg] = Private.WrapTimerCallback(oldArg, wrapCallback,
        function(cancel)
          if owner.active then owner.pending[cancel] = true else cancel() end
        end,
        function(cancel) owner.pending[cancel] = nil end)
      return system[data.name](SafeUnpack(packed))
    end
  end
  setmetatable(wrappedSystem, { __index = system, __metatable = false })
  return wrappedSystem
end

Private.AuraEnvironmentWrappedSystem.Get = function(systemName, id, cloneId)
  local cloneIdKey = cloneId or ""
  local system = systemName == "C_Timer" and Private.C_Timer or _G[systemName]
  wrappers[id] = wrappers[id] or {}
  owners[id] = owners[id] or { id = id, active = true, pending = {} }
  wrappers[id][cloneIdKey] = wrappers[id][cloneIdKey] or {}
  wrappers[id][cloneIdKey][systemName] = wrappers[id][cloneIdKey][systemName]
    or Wrap(owners[id], cloneId, system, WrapData[systemName])
  return wrappers[id][cloneIdKey][systemName]
end
