"""Profile call sites against actual dispatch, action, text and tick paths."""
import unittest
from unittest.mock import patch
import wrath_cleu_fixture as fixture
from test_wrath_auras import ROOT
from test_wrath_meter import METER

PROFILE = """
local m=MortoizeLabMeter
m.profile=true
Test.stack={}; Test.seen={}; Test.depth=0; Test.closed=0
Test.uids={left='AAAA',right='BBBB'}
function WeakAuras.GetData(id)return {uid=Test.uids[id]} end
function m:AuraStart(uid,kind,number,...)
  if (uid~='AAAA' and uid~='BBBB') or select('#',...)~=0 then bad=bad+1 end
  if kind=='text' or kind=='action' or kind=='tick' then
    if number~=nil then bad=bad+1 end
  elseif number~=1 and number~=3 then bad=bad+1 end
  local t={uid=uid,kind=kind,number=number}
  table.insert(Test.stack,t)
  Test.depth=math.max(Test.depth,#Test.stack)
  Test.seen[kind]=(Test.seen[kind] or 0)+1
  return t
end
function m:AuraFinish(token,...)
  if table.remove(Test.stack)~=token or select('#',...)~=0 then bad=bad+1 end
  Test.closed=Test.closed+1
end
"""


class Cases:
    def setUp(self):
        expose = "\nTest.events=events;Test.unit=loaded_unit_events;Test.run=RunTriggerFunc\n"
        with patch.object(fixture, "SUFFIX", expose + fixture.SUFFIX):
            self.lua = fixture.vm(self.engine)
        self.lua.execute(METER + PROFILE)

    def test_exact_cleu_payload_and_filter(self):
        self.lua.execute("""
        Test.Add('left','SPELL_DAMAGE').trigger.type='custom'
        Test.Add('right','SPELL_DAMAGE')
        local a=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125,nil,false,nil)
        Test.SetNative(a)
        Test.Ingress(Test.Legacy('SPELL_HEAL',1))
        assert(not starts.cleu_dispatch and Test.closed==0)
        Test.Ingress(a)
        assert(starts.cleu_dispatch==1 and ends.cleu_dispatch==1 and not starts.event_dispatch)
        assert(Test.seen.trigger_cleu==1 and Test.seen.custom_cleu==1 and Test.closed==2)
        for _,id in ipairs({'left','right'})do
          local payload=Test.State(id).payload
          assert(payload.n==a.n and Test.updated[id]==1)
          for i=1,a.n do assert(payload[i]==a[i]) end
        end
        assert(bad==0 and #Test.stack==0)
        """)

    def test_throttled_frames_and_unit_dispatch(self):
        self.lua.execute("""
        Test.AddOrdinary('left','FRAME_UPDATE');Test.AddOrdinary('right','FRAME_UPDATE')
        local left=Test.events.left[1]
        left.trigger.type='custom'
        left.onUpdateThrottle=1
        Private.ScanEvents('FRAME_UPDATE',.016)
        Private.ScanEvents('FRAME_UPDATE',.017)
        assert(Test.seen.custom_frame==1 and Test.seen.trigger_frame==2)
        assert(starts.frame_dispatch==2 and ends.frame_dispatch==2)
        Test.unit.player={UNIT_HEALTH={left={[1]=left}}}
        Private.ScanUnitEvents('UNIT_HEALTH','player',false,nil,88,nil)
        assert(Test.seen.custom==1 and ends.unit_dispatch==1)
        local payload=Test.State('left').payload
        assert(payload.n==5 and payload[1]=='player' and payload[2]==false and payload[4]==88)
        assert(Test.closed==4 and #Test.stack==0 and bad==0)
        """)

    def test_nested_callbacks_errors_and_options(self):
        self.lua.execute("""
        Test.AddOrdinary('left','INNER')
        Test.AddOrdinary('right','OUTER')
        local outer=Test.events.right[1]
        outer.trigger.type='custom'
        outer.triggerFunc=function()
          Private.ScanEvents('INNER',3)
          error('synthetic trigger error')
        end
        Private.ScanEvents('OUTER',1)
        assert(#Test.errors==1 and Test.seen.custom==1 and Test.seen.trigger==1)
        assert(Test.depth==2 and Test.closed==2 and #Test.stack==0)
        assert(ends.event_dispatch==2 and Test.updated.left==1)
        Test.run({},Test.events.left[1],'left',3,'OPTIONS')
        assert(Test.closed==2 and bad==0)
        """)

    def test_observer_failure_rename_and_missing_uid(self):
        self.lua.execute("""
        Test.AddOrdinary('left','TEST')
        local m=MortoizeLabMeter
        local start,finish=m.AuraStart,m.AuraFinish
        local function dispatch()Private.ScanEvents('TEST',5)end
        m.profile=false;dispatch()
        m.profile=true;m.mode='verify';dispatch()
        m.mode='candidate';dispatch()
        assert(not starts.event_dispatch)
        m.mode='baseline';m.AuraFinish=nil;dispatch()
        m.AuraFinish=finish
        m.AuraStart=function()error('fault')end;dispatch()
        m.AuraStart=function()return nil end;dispatch()
        m.AuraStart=start;Test.uids.left=nil;dispatch()
        assert(Test.closed==0 and not Test.seen.trigger)
        Test.uids.left='BBBB'
        m.AuraFinish=function(self,t)finish(self,t);error('fault')end
        dispatch()
        assert(Test.updated.left==8 and Test.closed==1 and #Test.stack==0 and bad==0)
        """)

    def test_text_action_tick_preserve_results_and_error_paths(self):
        wa=(ROOT/'WeakAuras/WeakAuras.lua').read_text('utf-8-sig')
        rp=(ROOT/'WeakAuras/RegionTypes/RegionPrototype.lua').read_text('utf-8-sig')
        self.lua.execute("""
        local L=WeakAuras.L
        WeakAuras.IsOptionsOpen=function()return false end
        local field={get=function()return 3 end,func=function(x)return x end}
        Private.dynamic_texts={p=field,t=field,n=field,i=field,s=field}
        """+fixture.section(wa,'function Private.RunCustomTextFunc(', 'local function ReplaceValuePlaceHolders(')
        +fixture.section(wa,'function Private.PerformActions(', '--- @type fun(id: auraId)')
        +fixture.section(rp,'local function Tick(self)', 'local function ForwardAnchorToSubRegion(')
        +"""
        local region={id='left',values={},state={progressType='timed',expirationTime=9,duration=4}}
        local n=0
        region.subRegionEvents={Notify=function(_,event)
          assert(event=='FrameTick')
          local text=Private.RunCustomTextFunc(region,function(exp,dur,p)
            n=n+1;assert(exp==9 and dur==4 and p==3);return 'a','b'
          end)
          assert(text[1]=='a' and text[2]=='b')
        end}
        Tick(region)
        assert(n==1 and Test.seen.tick==1 and Test.seen.text==1 and Test.depth==2)
        local function fail()error('synthetic')end
        Private.customActionsFunctions={left={start=fail}}
        Private.PerformActions({id='left',actions={start={do_custom=true,custom='x'}}},'start',region)
        assert(Test.seen.action==1 and #Test.errors==1)
        assert(not next(Private.RunCustomTextFunc(region,fail)))
        assert(Test.closed==4 and #Test.errors==2 and #Test.stack==0 and bad==0)
        """)

    def test_state_update_only_if_loaded(self):
        wa=(ROOT/'WeakAuras/WeakAuras.lua').read_text('utf-8-sig')
        self.lua.execute("""
        local triggerState={left={numTriggers=0,show=false,activeTriggerMode=1}}
        local emptyState={}
        Private.trigger_modes={first_active=0}
        Private.SendDelayedWatchedTriggers=function()Test.delivered=true end
        """+fixture.section(wa,'function Private.UpdatedTriggerState(id)', 'function Private.RunCustomTextFunc(')
        +"""
        Private.UpdatedTriggerState('missing')
        assert(not starts.state_update)
        Private.UpdatedTriggerState('left')
        assert(starts.state_update==1 and ends.state_update==1 and Test.delivered and bad==0)
        """)


class Lua51(Cases, unittest.TestCase):
    engine = 'lua51'


class LuaJIT(Cases, unittest.TestCase):
    engine = 'luajit21'


if __name__ == '__main__':
    unittest.main()
