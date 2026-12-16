local function get(path)local f=assert(io.open(path,"rb"));local s=f:read("*a");f:close();return s end
local source=get("WeakAuras/BuffTrigger2.lua")
local native=assert(source:match("(local function ScanFilterLookup.-)\nlocal function ReferenceMatchDataMulti"))
local before=get("Development/aura_filter_before.lua")
local function create(code)
  local changed,matched={},{}
  local data={unit={HELPFUL={}}}
  local function contains(t,value)for _,v in pairs(t)do if v==value then return true end end end
  local env={matchData=data,matchDataChanged=changed,tContains=contains}
  env.ReferenceMatchData=function(id,trigger,unit,filter,index)matched[#matched+1]=index end
  setmetatable(env,{__index=_G})
  local run=assert(loadstring(code.."\nreturn ScanMatchData"));setfenv(run,env)
  return run(),data.unit.HELPFUL,changed,matched
end
for _,kind in ipairs({"names","ids","both","all","mutate","tooltip","metatable","small","sparse","dictionary","false","unsupported","protected"})do
  local outputs={}
  for which,code in ipairs({before,native})do
    local run,rows,changed,matched=create(code)
    local info={id="test",triggernum=1,auranames={"Aura1","Aura3","Aura7","Aura21"},auraspellids={2,4,8,22}}
    if kind=="protected"then setmetatable(info,{__metatable=false})
    elseif kind=="sparse"then info.auranames[2]=nil
    elseif kind=="dictionary"then info.auranames.extra="Aura17"
    elseif kind=="false"then info.auranames[2]=false
    elseif kind=="unsupported"then info.auranames[2]={}
    elseif kind=="names"then info.auraspellids=nil elseif kind=="ids"then info.auranames=nil
    elseif kind=="all"then info.auranames=nil;info.auraspellids=nil
    elseif kind=="small"then info.auranames={"Aura1"};info.auraspellids=nil
    elseif kind=="metatable"then setmetatable(info.auranames,{__index=function()return nil end})
    elseif kind=="mutate"then info.scanFunc=function()info.auranames[1]="Aura12";info.auraspellids[1]=15;return true end
    elseif kind=="tooltip"then info.fetchTooltip=true end
    for i=1,40 do rows[i]={name="Aura"..i,spellId=i,UpdateTooltip=function()info.auranames[1]="Aura12"end}end
    run(1,info,"unit","HELPFUL")
    -- In-place edits between calls must be visible without an invalidation API.
    info.auranames={"Aura6","Aura8","Aura19","Aura31"};run(2,info,"unit","HELPFUL")
    outputs[which]=table.concat(matched,",")..":"..tostring(changed.test and changed.test[1])
  end
  assert(outputs[1]==outputs[2],kind)
  print("PASS aura filter "..kind)
end
