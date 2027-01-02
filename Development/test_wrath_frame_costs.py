"""Frame work under both supported VMs, with real generated range and Power code."""
import unittest
from unittest.mock import patch
import wrath_cleu_fixture as fixture
import test_wrath_distance as distance
from test_wrath_auras import ROOT
from test_wrath_meter import METER


class Cases:
    def setUp(self):
        expose="\nTest.run=RunTriggerFunc;Test.events=events\n"
        with patch.object(fixture,'SUFFIX',expose+fixture.SUFFIX):
            self.lua=fixture.vm(self.engine)
        self.lua.execute(METER+";MortoizeLabMeter.profile=true")

    def test_frame_scope_and_throttled_siblings(self):
        self.lua.execute("""
        local calls,active,depth,opened,closed=0,0,0,0,0
        Private.StartWrathPositionFrame=function()depth=depth+1;opened=opened+1 end
        Private.EndWrathPositionFrame=function()depth=depth-1;closed=closed+1 end
        Private.ActivateAuraEnvironment=function(id)
          if id then active=active+1;Test.active=id else Test.active=nil end
        end
        Test.AddOrdinary('left','FRAME_UPDATE')
        local data=Test.events.left[1]
        data.onUpdateThrottle=1
        local list={left={data}}
        local function frame()Private.ScanEventsInternal(list,'FRAME_UPDATE',.016)end
        frame();frame()
        assert(active==1 and Test.updated.left==1 and not Test.active)
        local extra={trigger={},statesParameter='all',triggerFunc=function(states,event)
          assert(depth==1 and Test.active=='left')
          Private.ScanEventsInternal({},'FRAME_UPDATE')
          assert(depth==1)
          calls=calls+1
          error('protected')
        end}
        list.left[2]=extra
        frame()
        assert(active==2 and calls==1 and #Test.errors==1 and not Test.active)
        Now=Now+1
        frame()
        assert(active==3 and calls==2 and Test.updated.left==2)
        assert(depth==0 and opened==6 and closed==6)
        Private.ScanEventsInternal({left={data}},'TEST')
        assert(opened==6 and closed==6 and Test.updated.left==3)
        Private.EndWrathPositionFrame=nil
        Private.ScanEventsInternal({},'FRAME_UPDATE')
        assert(depth==0 and opened==6 and closed==6)
        """)

    def test_unhandled_frame_error_retires_scope_and_is_propagated(self):
        self.lua.execute("""
        local depth=0
        local sentinel={}
        Private.StartWrathPositionFrame=function()depth=depth+1 end
        Private.EndWrathPositionFrame=function()depth=depth-1 end
        Private.ActivateAuraEnvironment=function()error(sentinel)end
        local ok,err=pcall(Private.ScanEventsInternal,{t={{}}},'FRAME_UPDATE',.016)
        assert(not ok and err==sentinel and depth==0)
        assert(starts.frame_dispatch==1 and ends.frame_dispatch==1)
        """)

    def test_quiet_power_phase_reuses_invocation_uid(self):
        self.lua.execute("""
        local meter=MortoizeLabMeter
        meter.phaseSample=true
        local lookups,phases,overlays=0,{},0
        WeakAuras.GetData=function(id)lookups=lookups+1;return {uid=id..lookups}end
        function meter:AuraStart(uid)return uid end
        function meter:AuraFinish()end
        function meter:PhaseStart(uid,key)phases[key]=uid;return uid end
        function meter:PhaseFinish()end
        local function overlay(_,s)overlays=overlays+1;return 'back',s.cost end
        local p={trigger={unit='player',event='Power'},statesParameter='unit',
          triggerFunc=function(s,e,u)assert(u=='player');return true end,
          powerCostOverlay=overlay,overlayFuncs={overlay},frameProjection='power_quiet'}
        local state={show=true,changed=false,cost=10,additionalProgress={{direction='back',width=10}}}
        local function run()return Test.run({['']=state},p,'owner',1,'FRAME_UPDATE')end
        assert(not run() and lookups==1 and phases.power=='owner1' and phases.cost=='owner1' and overlays==0)
        state.cost=7
        assert(run() and lookups==2 and phases.power=='owner2' and phases.cost=='owner2')
        assert(overlays==1 and state.additionalProgress[1].width==7 and #Test.errors==0)
        """)

    def test_power_overlay_refresh_and_event_contract(self):
        proto=(ROOT/'WeakAuras/Prototypes.lua').read_text('utf-8-sig')
        code=fixture.section(proto,'  ["Power"] = {','  ["Combat Log"] = {')
        self.lua.execute("""
        local tinsert=table.insert;local constants={};local L=WeakAuras.L;WeakAuras.newFeatureString=""
        local unitHelperFunctions={SpecificUnitCheck=function()return "" end}
        local function AddUnitEventForEvents(result,unit,event)result[event]=true end
        local definitions={
        """+code+"""
        }
        Private.ExecEnv={PowerSpec=function()return nil,nil end}
        """ + fixture.section((fixture.ROOT/'WeakAuras/LibSpecializationWrapper.lua').read_text('utf-8-sig'),
                              'function Private.ExecEnv.PowerValues(', '-- Power needs both') + """
        local p=definitions.Power
        local t={unit='player',event='Power',use_showCost=true}
        local events=p.events(t)
        assert(events.UNIT_DISPLAYPOWER and events.UNIT_SPELLCAST_START and events.events[1]=='FRAME_UPDATE')
        local f=assert(loadstring('return function(state,event,unit) '..p.init(t)..' end'))()
        local overlay=p.overlayFuncs[1].func
        local data={trigger=t,powerCostOverlay=overlay,overlayFuncs={overlay}}
        local cost,queries=0,0
        WeakAuras.UnitNameWithRealm=function()return 'name' end
        UnitPower=function() return 5 end
        UnitPowerMax=function() return 100 end
        UnitPowerType=function()return 0 end
        WeakAuras.GetSpellCost=function(power) assert(power==0);queries=queries+1;return cost end
        local state={}
        local function event(key)
          state.changed=false; f(state,key,'player')
          Private.ActivateEvent('power',1,data,state)
          local a=state.additionalProgress[1]
          assert(a.direction=='back' and a.width==(type(cost)=='number' and cost))
          assert(a.offset==nil and a.min==nil and a.max==nil)
        end
        event('UNIT_SPELLCAST_START')
        for i=1,120 do event('FRAME_UPDATE');assert(not state.changed)end
        assert(queries==1 and counts.cost_reuse==120)
        cost=15;event('WA_UNIT_QUEUED_SPELL_CHANGED');assert(state.changed)
        cost=nil;event('UNIT_SPELLCAST_STOP');assert(state.changed)
        cost=27;event('UNIT_DISPLAYPOWER');assert(state.changed)
        cost=false;event('UNIT_SPELLCAST_FAILED');assert(state.changed)
        cost=0;event('UNIT_SPELLCAST_SUCCEEDED');assert(state.changed)
        state.additionalProgress[1].offset=3;event('FRAME_UPDATE');assert(state.changed)
        local calls=0
        data.overlayFuncs[1]=function()calls=calls+1;return 'back',0 end
        event('FRAME_UPDATE');assert(calls==1 and queries==6 and counts.cost_reuse==120)
        """)

    def test_range_80_hitbox_scalar_partial_and_replacement(self):
        case=distance.Cases()
        case.engine=self.engine
        case.consumer_vm().execute("""
        local fn=BuildRange('target','<=','80')
        local state={}
        local scalar=WeakAuras.GetWrathDisplayDistanceFields
        local normal=WeakAuras.GetWrathDisplayDistance
        local n=0
        WeakAuras.GetWrathDisplayDistanceFields=function(u)n=n+1;return scalar(u)end
        World.legacyMax=80
        assert(fn(state,'FRAME_UPDATE') and state.nativeDistance==13 and state.maxRange==80)
        World.legacyMax=81
        assert(not fn(state,'FRAME_UPDATE') and n==2)
        World.legacyMax=79
        WeakAuras.GetWrathDisplayDistance=function()return {distance3D=85,kind='unitCenter',sampleTime=100}end
        assert(fn(state,'FRAME_UPDATE') and state.nativeDistance==85 and state.maxRange==79)
        WeakAuras.GetWrathDisplayDistance=nil
        assert(fn(state,'FRAME_UPDATE') and not state.nativeDistance)
        WeakAuras.GetWrathDisplayDistance=normal
        WeakAuras.GetWrathDisplayDistanceFields=nil
        assert(fn(state,'FRAME_UPDATE') and state.nativeDistance==13)
        World.exists.target=false
        assert(not fn(state,'FRAME_UPDATE') and #World.rangeCalls==6)
        """)

    def test_rune_tick_avoids_only_identical_live_text(self):
        source=(ROOT/'WeakAuras/SubRegionTypes/SubText.lua').read_text('utf-8-sig')
        self.lua.execute("""
        local writes,reads,formats,anchors=0,0,0,0
        local text={SetText=function(self,s)writes=writes+1;self.live=s end,
          GetText=function(self)reads=reads+1;return self.live end,GetFont=function()return true end}
        local parent={values={}}
        local parentData={}
        local region={text_text='%p',Anchor=function()anchors=anchors+1 end}
        local value='2'
        WeakAuras.ReplaceRaidMarkerSymbols=function(s)return s end
        Private.ContainsAnyPlaceHolders=function()return true end
        Private.ContainsPlaceHolders=function()return true end
        Private.ReplacePlaceHolders=function()formats=formats+1;return value end
        """+fixture.section(source,'  function region:ConfigureTextUpdate()', '  function region:ConfigureSubscribers()')+"""
        region:ConfigureTextUpdate();region:Update()
        for i=1,60 do region:FrameTick() end
        assert(writes==1 and reads==60 and formats==61 and anchors==61 and counts.text_reuse==60)
        value='1';region:FrameTick();assert(writes==2 and reads==60 and text.live=='1')
        text.live='foreign';region:FrameTick();assert(writes==3 and text.live=='1')
        region:Update();assert(writes==4 and counts.text_write==2)
        text.GetText=nil;region:FrameTick();assert(writes==5)
        MortoizeLabMeter=nil;value='0';region:FrameTick();assert(text.live=='0' and writes==6)
        """)

    def test_lazy_errors_and_profile_closure(self):
        self.lua.execute("""
        local errors={}
        local meter=MortoizeLabMeter
        local opened,closed=0,0
        function meter:AuraStart() opened=opened+1;return opened end
        function meter:AuraFinish() closed=closed+1 end
        Private.GetErrorHandlerId=function(id,key)
          errors[#errors+1]=id..':'..key
          return function()end
        end
        Test.AddOrdinary('a','FRAME_UPDATE')
        Test.AddOrdinary('b','FRAME_UPDATE')
        Test.events.a[1].trigger.event='Power'
        Test.events.b[1].trigger.event='Range Check'
        for i=1,50 do Private.ScanEvents('FRAME_UPDATE',.01)end
        assert(#errors==0 and counts.power_frame==50 and counts.range_frame==50)
        local function fail()error('expected')end
        Test.run({}, {triggerFunc=fail,trigger={}},'x',2,'TEST')
        Test.run({}, {triggerFunc=function()return false end,untriggerFunc=fail,trigger={}},'x',3,'TEST')
        assert(errors[1]=='x:Trigger 2' and errors[2]=='x:Untrigger 3')
        local all={bad=1}
        setmetatable(all,{__index={SetChanged=function()end}})
        Test.run(all,{triggerFunc=function()return true end,statesParameter='full',trigger={}},'x',4,'TEST')
        assert(opened==closed and #errors==3 and errors[3]=='x:Trigger 4')
        """)


class Lua51(Cases, unittest.TestCase):
    engine='lua51'


class LuaJIT(Cases, unittest.TestCase):
    engine='luajit21'


if __name__=='__main__':
    unittest.main()
