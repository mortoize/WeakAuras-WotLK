"""Actual GenericTrigger ingress/dispatch/state/swing functions with native API models.

Source sections are loaded verbatim; registration tables and native UI services
are isolated models. No installed game, live SavedVariables or network activity.
"""
import importlib
import os
from pathlib import Path

ROOT = Path(os.environ.get("WA_TEST_ROOT", os.environ.get("WA_WRATH_SOURCE", Path(__file__).resolve().parents[1])))

MOCK = r'''
Private={};Test={frames={},states={},updated={},errors={},active=nil,calls=0}
function Pack(...)return {n=select('#',...),...}end
function Copy(v)if type(v)~='table'then return v end;local t={};for k,x in pairs(v)do t[k]=Copy(x)end;return t end
function Equal(a,b)
 if type(a)~=type(b)then return false end
 if type(a)~='table'then return a==b end
 for k,v in pairs(a)do if not Equal(v,b[k])then return false end end
 for k in pairs(b)do if a[k]==nil then return false end end
 return true
end
function wipe(t)for k in pairs(t)do t[k]=nil end;return t end
local frameMethods={}
function frameMethods:SetScript(k,v)self.scripts[k]=v end
function frameMethods:RegisterEvent(k)self.events[k]=true end
function frameMethods:Show()self.shown=true end
function frameMethods:Hide()self.shown=false end
function frameMethods:HookScript(k,v)self.hooks[k]=v end
function CreateFrame()local f=setmetatable({scripts={},events={},hooks={}},{__index=frameMethods});Test.frames[#Test.frames+1]=f;return f end
function noop()end
Private.StartProfileSystem=noop;Private.StopProfileSystem=noop
Private.StartProfileAura=noop;Private.StopProfileAura=noop
Private.ActivateAuraEnvironment=function(id)Test.active=id end
Private.UpdatedTriggerState=function(id)Test.updated[id]=(Test.updated[id]or 0)+1 end
Private.GetErrorHandlerId=function()return function(err)Test.errors[#Test.errors+1]=err end end
Private.IsInRaid=function()return false end
Private.multiUnitUnits={};Private.watched_trigger_events={}
Private.pause_swing_spells={};Private.next_swing_spells={};Private.reset_swing_spells={}
Private.reset_ranged_swing_spells={};Private.noreset_swing_spells={}
Private.AddToWatchedTriggerDelay=noop
local timer={}
function timer:ScheduleTimer(fn,delay,...)local t={fn=fn,delay=delay,args=Pack(...)};return t end
function timer:CancelTimer(handle)if handle then handle.cancelled=true end end
WeakAuras={L=setmetatable({},{__index=function(_,k)return k end}),timer=timer}
WeakAuras.IsLibsOK=function()return true end
WeakAuras.IsPaused=function()return Test.paused==true end
WeakAuras.GetTriggerStateForTrigger=function(id,index)
 Test.states[id]=Test.states[id]or {};Test.states[id][index]=Test.states[id][index]or {};return Test.states[id][index]
end
WeakAuras.GetData=function(id)return {uid=id}end
Now=100
function GetTime()return Now end
function GetInventorySlotInfo(name)return ({MainHandSlot=16,SecondaryHandSlot=17,RangedSlot=18})[name]end
function UnitAttackSpeed()return 2,0 end
function UnitRangedDamage()return 2.5 end
function GetInventoryItemID()return 123 end
function GetItemInfo()return 'Synthetic weapon',nil,nil,nil,nil,nil,nil,nil,nil,'icon'end
World={player='P',target='T',exists=true,visible=true,attackable=true,dead=false,heading=0,
 playerPosition={0,0,0,0},targetPosition={10,0,0,0},range=true}
function UnitGUID(unit)return World[unit]end
function UnitExists()return World.exists end
function UnitIsVisible()return World.visible end
function UnitCanAttack()return World.attackable end
function UnitIsDeadOrGhost()return World.dead end
function UnitPosition(unit)
 if World.positionError then error('PRIVATE POSITION ERROR')end
 World.positionReads=(World.positionReads or 0)+1
 local p=World[unit..'Position'];if World.changeTargetOnRead==World.positionReads then World.target='OTHER'end
 if World.moveOnRead==World.positionReads then World.targetPosition[1]=World.targetPosition[1]+1 end
 if World.missingMap then return p[1],p[2],p[3]end
 return p[1],p[2],p[3],p[4]
end
function GetPlayerFacing()if World.headingError then error('PRIVATE FACING ERROR')end;return World.heading end
C_SwingTimer={IsTargetWithinSwingRange=function()
 if World.rangeError then error('PRIVATE RANGE ERROR')end
 if World.rangeRetarget then World.target='OTHER'end
 return World.range
end,EnableRangeCheck=function()error('SHARED FLAG CHANGED')end}
Enum={PlayerSwingType={MainHand=0,OffHand=1,Ranged=2}}
function Test.Legacy(kind,...)
 return Pack(42,kind,'P','Synthetic source',17,'T','Synthetic target',18,...)
end
function Test.Modern(a)
 return Pack(a[1],a[2],false,a[3],a[4],a[5],1,a[6],a[7],a[8],2,unpack(a,9,a.n))
end
function Test.GetNative()
 Test.calls=Test.calls+1
 if Test.nativeMode=='error'then error('PRIVATE GETTER ERROR')end
 if Test.nativeMode=='empty'then return end
 if Test.nativeMode=='nil'then return nil end
 if Test.nativeMode=='partial'then return unpack(Test.native,1,10)end
 return unpack(Test.native,1,Test.native.n)
end
function Test.SetNative(a)
 Test.native=Test.Modern(a);CombatLogGetCurrentEventInfo=Test.GetNative
end
function Test.ResetWorld()
 World={player='P',target='T',exists=true,visible=true,attackable=true,dead=false,heading=0,
  playerPosition={0,0,0,0},targetPosition={10,0,0,0},range=true}
end
'''

PREFIX = r'''
local Private=Private
local WeakAuras=WeakAuras
local L=WeakAuras.L
local timer=WeakAuras.timer
local tinsert,tconcat,wipe=table.insert,table.concat,wipe
local ipairs_reverse=function(t)local i=#t+1;return function()i=i-1;if i>0 then return i,t[i]end end end
local IsInRaid=Private.IsInRaid
local GenericTrigger={GetDelay=function(data)return data.delay or 0 end}
local watched_trigger_events={}
local loaded_events,events,loaded_unit_events={},{},{}
local nameplateExists={}
local unitEventProviders={}
local watchingHealAbsorbs
local Absorbs={Core={Frame=CreateFrame()}}
local function ScanHealthPrediction(event,guid)
  Test.healthPredictions=Test.healthPredictions or {}
  Test.healthPredictions[#Test.healthPredictions+1]={event=event,guid=guid}
end
local HandleEvent
'''

SUFFIX = r'''
Test.HandleEvent=HandleEvent
Test.frame=CreateFrame();Test.frame:SetScript('OnEvent',HandleEvent)
function Test.Ingress(a,noLegacy)
 Test.native=Test.Modern(a)
 if noLegacy then Test.frame.scripts.OnEvent(Test.frame,'COMBAT_LOG_EVENT_UNFILTERED')
 else Test.frame.scripts.OnEvent(Test.frame,'COMBAT_LOG_EVENT_UNFILTERED',unpack(a,1,a.n))end
end
function Test.Add(id,kind)
 local data={statesParameter='all',trigger={}}
 data.triggerFunc=function(allStates,event,...)
  assert(Test.active==id,'wrong aura environment owner')
  local old=allStates[''];allStates['']={show=true,changed=true,count=(old and old.count or 0)+1,event=event,payload=Pack(...)}
  return true
 end
 events[id]={[1]=data}
 loaded_events.COMBAT_LOG_EVENT_UNFILTERED=loaded_events.COMBAT_LOG_EVENT_UNFILTERED or {}
 local list=loaded_events.COMBAT_LOG_EVENT_UNFILTERED
 list[kind]=list[kind]or {};list[kind][id]={[1]=data}
 return data
end
function Test.AddOrdinary(id,event)
 local data={statesParameter='all',trigger={},triggerFunc=function(states,event,...)
  states['']={changed=true,show=true,event=event,payload=Pack(...)};return true
 end}
 events[id]={[1]=data};loaded_events[event]=loaded_events[event]or {};loaded_events[event][id]={[1]=data}
end
function Test.State(id)return Test.states[id]and Test.states[id][1]and Test.states[id][1]['']end
function Test.PumpQueue()
 for _,f in ipairs(Test.frames)do if f.queue and f.scripts.OnUpdate then f.scripts.OnUpdate(f)end end
end
function Test.SwingFrame()
 for _,f in ipairs(Test.frames)do if f.events.UNIT_ATTACK_SPEED then return f end end
end
function Test.InitAbsorb()
 unitEventProviders.UNIT_HEAL_ABSORB_AMOUNT_CHANGED()
 return Absorbs.Core.Frame
end
'''


def section(source, start, end):
    a = source.index(start)
    b = source.index(end, a)
    return source[a:b]


def vm(engine, generic=True):
    lua = importlib.import_module("lupa." + engine).LuaRuntime(unpack_returned_tuples=True)
    lua.execute(MOCK)
    # Load the actual embedded helper and its unchanged LibStub bootstrap.
    lua.execute('strmatch=string.match')
    embedded = ROOT / 'WeakAuras/Libs/LibMortoizeWrathAPI-1.0'
    lua.execute((embedded / 'LibStub/LibStub.lua').read_text('utf-8-sig'))
    lua.execute((embedded / 'LibMortoizeWrathAPI-1.0.lua').read_text('utf-8-sig'))
    loader = lua.eval("function(source) return assert(loadstring(source))('WeakAuras',Private) end")
    loader((ROOT / "WeakAuras/WrathClassicAPI.lua").read_text("utf-8-sig"))
    if generic:
        source = (ROOT / "WeakAuras/GenericTrigger.lua").read_text("utf-8-sig")
        real = section(source, "function Private.EndEvent(", "---ScanEvents may receive")
        real += section(source, "local function getGameEventFromComposedEvent(", "do\n  local function RunTriggerFuncForDelay(")
        real += section(source, "function HandleEvent(", "function HandleUnitEvent(")
        real += section(source, "-- Swing timer support code", "-- CD/Rune/GCD support code")
        real += section(source, "  unitEventProviders.UNIT_HEAL_ABSORB_AMOUNT_CHANGED = function()", "\nend\n\n-- Incoming Resurrection")
        lua.execute(PREFIX + real + SUFFIX)
    return lua


def adapter_vm(engine):
    """Explicit historical baseline for the native adapter contract suites."""
    lua = vm(engine)
    lua.execute("""
    MortoizeLabMeter={version=1, mode='baseline', Count=function()end,
                     Start=function()end, Finish=function()end}
    """)
    return lua
