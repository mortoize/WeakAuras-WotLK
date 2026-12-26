-- Synthetic client clocks and native API profiles. Never a native timing proof.
clock=0
frameNumber=0
frames={}
nativeCalls=0
nativeQueue={}
trace={}
errors={}
regions={}
Private={}
WeakAuras={L=setmetatable({},{__index=function(_,k)return k end}),IsLibsOK=function()return true end}
RAID_CLASS_COLORS={}
for _,class in ipairs({'HUNTER','WARLOCK','PRIEST','PALADIN','MAGE','ROGUE','DRUID','SHAMAN','WARRIOR','DEATHKNIGHT'})do RAID_CLASS_COLORS[class]={}end
function GetTime()return clock end
function GetNumPartyMembers()return 0 end
function GetNumRaidMembers()return 0 end
function geterrorhandler()return function(err)errors[#errors+1]=tostring(err)end end
function wipe(t)for k in pairs(t)do t[k]=nil end end
function CreateFrame()
 local f={shown=true,scripts={}}
 function f:Hide()self.shown=false end
 function f:Show()self.shown=true end
 function f:SetScript(name,fn)self.scripts[name]=fn end
 frames[#frames+1]=f
 return f
end
function SafePack(...)return {n=select('#',...),...}end
function SafeUnpack(t)return unpack(t,1,t.n)end
Private.callbacks={handlers={}}
function Private.callbacks:RegisterCallback(name,fn)self.handlers[name]=fn end
function Fire(name,...)local fn=Private.callbacks.handlers[name];if fn then fn(nil,...)end end
function WeakAuras.GetRegion(id,clone)return regions[id..'/'..(clone or '')]end
function Private.ActivateAuraEnvironmentForRegion(region)
 Private.stack=Private.stack or {};Private.stack[#Private.stack+1]=Private.active or false;Private.active=region.tag
end
function Private.ActivateAuraEnvironment()
 local s=Private.stack or {};local prior=s[#s];s[#s]=nil;Private.active=prior or nil
end
function Private.GetErrorHandlerId(id,kind)
 return function(err)
  errors[#errors+1]=id..':'..kind..':'..tostring(err)
  if handlerThrows then error('HANDLER_ERROR')end
 end
end
function Trace(tag)
 trace[#trace+1]=tag..'/'..frameNumber..'/'..string.format('%.9f',GetTime())
end
local function nativeSchedule(duration,fn,iterations)
 nativeCalls=nativeCalls+1
 if nativeProfile=='throw'then error('NATIVE_REJECTED')end
 local h={}
 function h:Cancel()self.cancelled=true end
 function h:IsCancelled()return self.cancelled==true end
 if nativeProfile=='inline'then fn(h)end
 local period=math.floor(duration*1000)/1000
 nativeQueue[#nativeQueue+1]={at=clock+period,period=period,fn=fn,h=h,count=iterations or -1}
 if nativeProfile=='nil'then return nil end
 if nativeProfile=='bad_handle'then return {}end
 return h
end
function InstallNative(profile)
 nativeProfile=profile
 if profile=='absent'then C_Timer=nil;return end
 if profile=='malformed'then C_Timer={After=17,NewTimer={},NewTicker=false};return end
 C_Timer={
  After=function(duration,fn)nativeSchedule(duration,function()fn()end,1)end,
  NewTimer=function(duration,fn)return nativeSchedule(duration,fn,1)end,
  NewTicker=function(duration,fn,iterations)return nativeSchedule(duration,fn,iterations)end,
 }
 if profile=='partial'then C_Timer.NewTicker=nil end
end
function PumpNative(time)
 clock=time
 local due={}
 for _,t in ipairs(nativeQueue)do if not t.done and not t.h.cancelled and clock>=t.at then due[#due+1]=t end end
 table.sort(due,function(a,b)return a.at<b.at end)
 for _,t in ipairs(due)do
  if not t.h.cancelled then
   t.fn(t.h)
   if nativeProfile=='double'then t.fn(t.h)end
   if t.count==1 then t.done=true else t.count=t.count-1;t.at=clock+t.period end
  end
 end
end
function Step(frameTime,nativeTime,phase,elapsed)
 frameNumber=frameNumber+1
 nativeTime=nativeTime or frameTime
 if phase~='after'then PumpNative(nativeTime)end
 clock=frameTime
 for _,f in ipairs(frames)do if f.shown and f.scripts.OnUpdate then f.scripts.OnUpdate(f,elapsed or .016)end end
 if phase=='after'then PumpNative(nativeTime)end
 clock=frameTime
end
function Steps(times)
 for _,v in ipairs(times)do if type(v)=='table'then Step(unpack(v))else Step(v)end end
end

-- UI services created by the upstream font bootstrap, separate from timer frames.
STANDARD_TEXT_FONT="Fonts/FRIZQT__.TTF"
UIParent={}
function UIParent:CreateFontString()
 local font={}
 function font:Hide()self.hidden=true end
 function font:SetFont(path,size,flags)self.path=path;self.size=size;self.flags=flags;return true end
 function font:SetText(value)self.text=value end
 function font:GetStringHeight()return self.size end
 return font
end
