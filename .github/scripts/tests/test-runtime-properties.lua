-- Actual region descriptors and condition generator; authored data, no user auras.
local root = arg[1] or "."
local function read(path)
  local file = assert(io.open(root .. "/" .. path, "rb"))
  local source = file:read("*a")
  file:close()
  return source:gsub("^\239\187\191", ""):gsub("\r\n", "\n")
end
local core = read("WeakAuras/WeakAuras.lua")
local conditions = read("WeakAuras/Conditions.lua")
local kinds = {Icon = "icon", AuraBar = "aurabar", ProgressTexture = "progresstexture", StopMotion = "stopmotion"}
local endings = {Icon = "local function GetTexCoord", AuraBar = "-- Returns tex Coord", ProgressTexture = "local TextureSetValueFunction", StopMotion = "---@type fun(parent: WARegion)"}
local function part(source, first, following)
  local start = assert(source:find(first, 1, true))
  return source:sub(start, assert(source:find(following, start, true)) - 1)
end
local function run(source, environment)
  local chunk = assert(loadstring(source))
  setfenv(chunk, environment)
  return chunk("WeakAuras", environment.Private)
end
local function fixture(kind, fallback)
  local e = setmetatable({Kind = kinds[kind]}, {__index = _G})
  run([[
    Now=100; UiCalls=0; IconCalls=0; OverlayCalls=0; MetadataCalls=0; Applied={}; Activated={}; Scheduled={}; Canceled=0
    Private={ExecEnv={conditionHelpers={},customConditionsFunctions={},conditionTextFormatters={}},regionTypes={},subRegionTypes={}}
    WeakAuras={IsLibsOK=function()return true end,newFeatureString='',L=setmetatable({},{__index=function(_,k)return k end}),
      timer={CancelTimer=function()Canceled=Canceled+1 end,ScheduleTimer=function(_,fn,delay)Scheduled[#Scheduled+1]=delay;return {}end}}
    tinsert=table.insert; tremove=table.remove; abs=math.abs
    function GetTime()return Now end
    function wipe(t)for k in pairs(t)do t[k]=nil end end
    function CopyTable(t)local r={};for k,v in pairs(t)do r[k]=type(v)=='table'and CopyTable(v)or v end;return r end
    function Private.IconSources()IconCalls=IconCalls+1;return {[0]='Manual',[1]='Trigger1'}end
    function Private.GetProgressSourcesForUi(data,sub,metadataOnly)UiCalls=UiCalls+1;if metadataOnly then return nil end;return {[0]='Manual',[1]='Trigger1'}end
    function Private.GetOverlayInfo()OverlayCalls=OverlayCalls+1;return {'Overlay'}end
    function Private.GetTriggerConditions()return {[1]={value={type='number'},show={type='bool'},expirationTime={type='timer'}}}end
    function Private.AddProgressSourceMetaData()MetadataCalls=MetadataCalls+1;return {1,'timed','expirationTime','duration',nil,'paused','remaining'}end
    function Private.GetProgressSourceFor()return {1,'timed','expirationTime','duration',nil,'paused','remaining'}end
    function Private.QuotedString(s)return string.format('%q',s)end
    Private.callbacks={RegisterCallback=function()end}
    function Private.LoadFunction(s)Generated=s;local f=assert(loadstring(s));setfenv(f,getfenv(1));return f()end
    function Private.ActivateAuraEnvironmentForRegion()end
    function Private.ActivateAuraEnvironment()end
    function Private.GetErrorHandlerUid()return function(why)error(why,0)end end
    function WeakAuras.GetActiveConditions(_,clone)local key=clone or '';Activated[key]=Activated[key]or {};return Activated[key]end
    Private.subRegionTypes.subtext={displayName='Text',properties={color={display='Color',defaultProperty=true,type='color',setter='Color'}}}
    Data={id='aura',uid='uid',regionType=Kind,alpha=1,progressSource={1,'expirationTime'},overlays={{1,1,1,1}},
      subRegions={{type='subtext',color={1,1,1,1}}},conditions={{check={trigger=1,variable='value',op='>',value=10},changes={{property='alpha',value=.5}}}}}
    function MakeRegion()Region={id='aura',uid='uid',cloneId='',states={[1]={show=true,value=20,expirationTime=120},[-1]={incombat=true}}}
      function Region:SetAlpha(value)self.alpha=value;Applied[#Applied+1]=value end
    end
  ]], e)
  run("local regionTypes=Private.regionTypes;\n" .. part(core, "function Private.RegisterRegionType(", "function WeakAuras.RegisterSubRegionType"), e)
  local descriptor = read("WeakAuras/RegionTypes/" .. kind .. ".lua")
  local last, position = nil, 1
  while true do
    local found = descriptor:find("Private.RegisterRegionType(", position, true)
    if not found then break end
    last, position = found, found + 1
  end
  assert(last)
  run([[
    local properties={alpha={display='Alpha',type='number',setter='SetAlpha'},iconSource={display='Icon',type='select',setter='SetIconSource'},
      progressSource={display='Progress',type='progressSource',setter='SetProgressSource'}}
    local L=WeakAuras.L;local create=function()end;local modify=function()end;local default={};local validate=function()end
  ]] .. part(descriptor, "local function GetProperties(", endings[kind]) .. "\n" .. descriptor:sub(last), e)
  if fallback then e.Private.regionTypes[kinds[kind]].propertiesForRuntime = nil end
  run(conditions, e)
  return e
end
local function equal(a, b)
  if type(a) ~= type(b) then return false end
  if type(a) ~= "table" then return a == b end
  for k, v in pairs(a) do if not equal(v, b[k]) then return false end end
  for k in pairs(b) do if a[k] == nil then return false end end
  return true
end
local function withoutValues(value)
  if type(value) ~= "table" then return value end
  local result = {}
  for k, v in pairs(value) do if k ~= "values" then result[k] = withoutValues(v) end end
  return result
end
local passed = 0
local function test(name, callback)
  local ok, why = pcall(callback)
  assert(ok, name .. ": " .. tostring(why))
  passed = passed + 1
  print("PASS " .. name)
end

test("runtime_preserves_metadata_producers_without_unused_ui_choices", function()
  for kind in pairs(kinds) do
    local full, fast = fixture(kind, true), fixture(kind)
    assert(equal(full.Private.GetProperties(full.Data), fast.Private.GetProperties(fast.Data)))
    full.UiCalls, fast.UiCalls, full.IconCalls, fast.IconCalls = 0, 0, 0, 0
    assert(equal(withoutValues(full.Private.GetProperties(full.Data, true)), withoutValues(fast.Private.GetProperties(fast.Data, true))))
    assert(full.UiCalls == 1 and fast.UiCalls == 1 and fast.IconCalls == full.IconCalls)
    assert(fast.Private.GetProperties(fast.Data, true).progressSource.values == nil)
  end
end)
test("real_generated_source_and_number_hide_transitions_match", function()
  for kind in pairs(kinds) do
    local full, fast = fixture(kind, true), fixture(kind)
    for _, e in ipairs({full, fast}) do
      run([[Private.LoadConditionFunction(Data);MakeRegion();Private.RunConditions(Region,'uid',false)
        Region.states[1].value=2;Private.RunConditions(Region,'uid',false)
        Region.states[1].value=20;Private.RunConditions(Region,'uid',false);Private.RunConditions(Region,'uid',true)]], e)
    end
    assert(full.Generated == fast.Generated and equal(fast.Applied, {.5, 1, .5, 1}) and equal(full.Applied, fast.Applied))
  end
end)
test("empty_conditions_and_custom_descriptor_arity_stay_unchanged", function()
  local e = fixture("Icon")
  run([[for _,empty in ipairs({{},false})do Data.conditions=empty or nil;Private.LoadConditionFunction(Data)
    assert(Generated==nil and UiCalls==0)end
    Private.regionTypes.icon={properties=function(...)assert(select('#',...)==1);return {alpha={type='number'}}end}
    assert(Private.GetProperties(Data).alpha and Private.GetProperties(Data,true).alpha)]], e)
end)
test("timer_pause_clone_unload_and_rebuild_keep_deadlines", function()
  local full, fast = fixture("Icon", true), fixture("Icon")
  for _, e in ipairs({full, fast}) do
    run([[Data.conditions[1].check={trigger=1,variable='expirationTime',op='<',value=10};Private.LoadConditionFunction(Data);MakeRegion()
      Region.cloneId='a';Private.RunConditions(Region,'uid',false);assert(Region.alpha==nil and Scheduled[1]==10)
      Now=115;Private.RunConditions(Region,'uid',false);assert(Region.alpha==.5)
      Region.states[1].paused=true;Region.states[1].remaining=20;Private.RunConditions(Region,'uid',false);assert(Region.alpha==1)
      Region.states[1].remaining=5;Private.RunConditions(Region,'uid',false);assert(Region.alpha==.5)
      Region.cloneId='b';Private.RunConditions(Region,'uid',false);assert(Activated.a~=Activated.b)
      Private.UnloadConditions('uid');Private.UnloadAllConditions();Private.LoadConditionFunction(Data);assert(Canceled>0)]], e)
  end
  assert(full.Generated == fast.Generated and equal(full.Applied, fast.Applied) and equal(full.Scheduled, fast.Scheduled) and full.Canceled == fast.Canceled)
end)
test("logical_global_boolean_and_linked_sources_match", function()
  local cases = {
    "Data.conditions[1].check={trigger=1,variable='show',value=1}",
    "Data.conditions[1].check={trigger=-1,variable='incombat',value=1}",
    "Data.conditions[1].check={trigger=-2,variable='AND',checks={{trigger=1,variable='value',op='>',value=10},{trigger=1,variable='show',value=1}}}",
    "Data.conditions[1].check={trigger=-2,variable='OR',checks={{trigger=1,variable='value',op='>',value=10},{trigger=1,variable='show',value=1}}}",
    "Data.conditions[2]={linked=true,check={trigger=1,variable='show',value=1},changes={{property='alpha',value=.25}}}",
  }
  for _, setup in ipairs(cases) do
    local full, fast = fixture("Icon", true), fixture("Icon")
    for _, e in ipairs({full, fast}) do
      run(setup .. [[;Private.LoadConditionFunction(Data);MakeRegion();Private.RunConditions(Region,'uid',false);assert(Region.alpha==.5)
        Region.states[1].value=2;Region.states[1].show=false;Region.states[-1].incombat=false
        Private.RunConditions(Region,'uid',false);assert(Region.alpha==1)]], e)
    end
    assert(full.Generated == fast.Generated and equal(full.Applied, fast.Applied))
  end
end)
test("custom_helpers_keep_preambles_and_results", function()
  local full, fast = fixture("Icon", true), fixture("Icon")
  for _, e in ipairs({full, fast}) do
    run([[function Private.GetTriggerConditions()return {[1]={value={type='number',preamble=function()return 'token'end,
      test=function(state,needle,op,preamble)return state.value>needle and preamble=='token'end}}}end
      Private.LoadConditionFunction(Data);assert(Private.ExecEnv.conditionHelpers.uid.preambles[1]=='token')
      MakeRegion();Private.RunConditions(Region,'uid',false);Region.states[1].value=2;Private.RunConditions(Region,'uid',false)]], e)
  end
  assert(full.Generated == fast.Generated and equal(fast.Applied, {.5,1}) and equal(full.Applied, fast.Applied))
end)
test("progress_metadata_and_overlay_setters_still_build", function()
  for kind in pairs(kinds) do
    local full, fast = fixture(kind, true), fixture(kind)
    for _, e in ipairs({full, fast}) do run([[Data.conditions[1].changes={{property='progressSource',value={1,'expirationTime'}}};Private.LoadConditionFunction(Data)]], e) end
    assert(full.Generated == fast.Generated and fast.MetadataCalls > 0 and full.MetadataCalls == fast.MetadataCalls)
    if kind == "AuraBar" or kind == "ProgressTexture" then
      assert(fast.OverlayCalls == 1)
      for _, e in ipairs({full, fast}) do run([[Data.conditions[1].changes={{property='overlays.1',value={.2,.3,.4,1}}};Private.LoadConditionFunction(Data)]], e) end
      assert(full.Generated == fast.Generated and fast.Generated:find("region:SetOverlayColor(1,", 1, true))
    end
  end
end)
test("subregion_setters_and_missing_properties_keep_source", function()
  local full, fast = fixture("Icon", true), fixture("Icon")
  for _, e in ipairs({full, fast}) do run([[Data.conditions[1].changes={{property='sub.1.color',value={.1,.2,.3,1}},{property='missing',value=10}};Private.LoadConditionFunction(Data)]], e) end
  assert(full.Generated == fast.Generated and fast.Generated:find("region.subRegions[1]:Color(", 1, true))
end)
test("descriptor_error_objects_are_preserved", function()
  for kind in pairs(kinds) do
    for _, fallback in ipairs({false, true}) do
      local e = fixture(kind, fallback)
      run([[ErrorObject={reason='identity'};function CopyTable()error(ErrorObject,0)end
        local ok,why=pcall(Private.LoadConditionFunction,Data);assert(not ok and why==ErrorObject)]], e)
    end
  end
end)
test("reentrant_ui_reads_still_receive_full_choices", function()
  local e = fixture("Icon")
  run([[local original=Private.GetTriggerConditions;function Private.GetTriggerConditions(data)
    local ui=Private.GetProperties(data);assert(ui.progressSource.values[0]=='Manual'and ui.progressSource.values[1]=='Trigger1');return original(data)end
    Private.LoadConditionFunction(Data);assert(UiCalls==2)]], e)
end)

assert(passed == 10)
print("Passed " .. passed .. " runtime property regressions")
