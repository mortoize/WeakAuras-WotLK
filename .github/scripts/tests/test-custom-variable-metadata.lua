-- Original Lua 5.1; authored TSU metadata, never user aura code.
local root = arg[1] or "."
local function read(path)
  local file = assert(io.open(root .. "/" .. path, "rb"))
  local source = file:read("*a")
  file:close()
  return source:gsub("^\239\187\191", ""):gsub("\r\n", "\n")
end
-- Reuse the standalone descriptor/compiler fixture without running the
-- quarantined runtime-properties proposal's tests.
local fixtureSource = read(".github/scripts/tests/test-runtime-properties.lua")
local boundary = assert(fixtureSource:find("\nlocal function equal(", 1, true))
local fixture, run, part = assert(loadstring(fixtureSource:sub(1, boundary - 1)
  .. "\nreturn fixture, run, part"))()
local core = read("WeakAuras/WeakAuras.lua")
local generic = read("WeakAuras/GenericTrigger.lua")
local function genericFunction(signature, following)
  return part(generic, "function " .. signature, following or "\nfunction ")
end
local kinds = {"Icon", "AuraBar", "ProgressTexture", "StopMotion"}
local function prepare(kind, stateful)
  local e = fixture(kind)
  e.Stateful = stateful
  run([[
    Calls=0
    Generic={GetPrototype=function()return nil end}
    Private.IsGroupType=function(data)assert(data==Data);return false end
    Events={aura={[1]={tsuConditionVariables=function()
      Calls=Calls+1
      return {probe={type='number',display='Probe',test=function(state,needle)
        return (not Stateful or Calls>=2)and state.probe>needle end}}
    end}}}
    Data.triggers={{trigger={type='custom',custom_type='stateupdate'}}}
    Data.progressSource={-1,''}
    Data.conditions[1].check={trigger=1,variable='probe',op='>',value=10}
    Private.GetErrorHandlerId=function()return function(why)error(why,0)end end
  ]], e)
  local prefix = "local GenericTrigger=Generic;local events=Events;local Private=Private;local L=WeakAuras.L;local commonConditions={}\n"
  for _, signature in ipairs({
    "GenericTrigger.GetTsuConditionVariables(id, triggernum)",
    "Private.ExpandCustomVariables(variables)",
    "Private.GetTsuConditionVariablesExpanded(id, triggernum)",
    "GenericTrigger.GetTriggerConditions(data, triggernum)"
  }) do run(prefix .. genericFunction(signature), e) end
  run(prefix .. genericFunction("GenericTrigger.GetProgressSources(data, triggernum, values)", "\nlocal commonConditions"), e)
  run("local function GetTriggerSystem()return Generic end\n"
    .. part(core, "Private.GetProgressSources = function", "Private.GetProgressSourceFor = function"), e)
  run("local L=WeakAuras.L\n" .. part(core,
    "do\n  local function CompareProgressValueTables", "\nfunction Private.GetOverlayInfo"), e)
  run([[function Private.GetTriggerConditions(data)return {[1]=Generic.GetTriggerConditions(data,1)}end]], e)
  return e
end
local function compile(e)
  run([[
    Private.LoadConditionFunction(Data)
    Region={id='aura',uid='uid',states={[1]={show=true,probe=20}}}
    function Region:SetAlpha(value)self.alpha=value;Applied[#Applied+1]=value end
    Private.RunConditions(Region,'uid',false)
  ]], e)
end
local passed = 0
local function test(name, callback)
  local ok, why = pcall(callback)
  assert(ok, name .. ": " .. tostring(why))
  passed = passed + 1
  print("PASS " .. name)
end

test("condition_build_preserves_actual_tsu_metadata_callback_trace", function()
  for _, kind in ipairs(kinds) do
    local e = prepare(kind, false)
    compile(e)
    assert(e.Calls == 2, kind .. ": condition metadata plus UI progress metadata")
    assert(e.Region.alpha == .5)
  end
end)

test("stateful_authored_metadata_keeps_visible_condition_result", function()
  for _, kind in ipairs(kinds) do
    local e = prepare(kind, true)
    compile(e)
    assert(e.Region.alpha == .5, kind .. ": metadata callback side effect must precede condition use")
  end
end)

test("empty_conditions_do_not_add_custom_metadata_calls", function()
  for _, kind in ipairs(kinds) do
    local e = prepare(kind, true)
    e.Data.conditions = nil
    run("Private.LoadConditionFunction(Data)", e)
    assert(e.Calls == 0 and e.Generated == nil)
  end
end)

assert(passed == 3)
print("Passed " .. passed .. " custom metadata regressions")
