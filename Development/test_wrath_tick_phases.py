"""Profile-only attribution and RC6 generated Power and Range Check paths."""
import unittest
from unittest.mock import patch

import test_wrath_distance as distance
from test_wrath_meter import METER
import wrath_cleu_fixture as fixture


class Cases:
    def setUp(self):
        with patch.object(fixture, 'SUFFIX', '\nTest.run=RunTriggerFunc\n' + fixture.SUFFIX):
            self.lua = fixture.vm(self.engine)
        self.lua.execute(METER + """
        m.profile=true
        m.phaseSample=true
        open,closed,errors={},{},0
        WeakAuras.GetData=function(id)return {uid='uid_'..id}end
        function m:PhaseStart(uid,key)
          open[#open+1]={uid,key}
          return #open
        end
        function m:PhaseFinish(token) closed[#closed+1]=token end
        Private.GetErrorHandlerId=function()return function()errors=errors+1 end end
        """)

    def test_scoped_power_range_and_overlay(self):
        self.lua.execute("""
        local range={statesParameter='one',trigger={event='Range Check'}}
        range.triggerFunc=function(state) state.value=12;return true end
        local overlay=function(_,state)return 'back',state.cost end
        local power={statesParameter='unit',trigger={event='Power',unit='player'},
                     powerCostOverlay=overlay,overlayFuncs={overlay}}
        power.triggerFunc=function(state,event,unit)
          assert(unit=='player')
          Test.run({},range,'rangeId',1,event)
          state.cost=7
          return true
        end
        local states={}
        for i=1,2 do Test.run(states,power,'powerId',1,'FRAME_UPDATE',.01) end
        assert(#open==6 and #closed==6 and errors==0)
        for i=0,3,3 do
          assert(open[i+1][1]=='uid_powerId' and open[i+1][2]=='power')
          assert(open[i+2][1]=='uid_rangeId' and open[i+2][2]=='range')
          assert(open[i+3][1]=='uid_powerId' and open[i+3][2]=='cost')
          assert(closed[i+1]==i+2 and closed[i+2]==i+1 and closed[i+3]==i+3)
        end
        assert(counts.cost_reuse==1 and states[''].additionalProgress[1].width==7)
        """)

    def test_unsampled_custom_partial_and_failed_calls(self):
        self.lua.execute("""
        local m=MortoizeLabMeter
        local d={statesParameter='one',trigger={event='Range Check'}}
        local runs=0
        d.triggerFunc=function()runs=runs+1;return true end
        local function run()Test.run({},d,'id',1,'FRAME_UPDATE')end
        m.phaseSample=false;run()
        m.phaseSample=true;d.trigger.type='custom';run()
        d.trigger.type=nil;m.profile=false;run()
        m.profile=true;m.mode='candidate';run()
        m.mode='baseline'
        local finish=m.PhaseFinish
        m.PhaseFinish=nil;run()
        m.PhaseFinish=finish
        assert(#open==0 and #closed==0 and runs==5)
        local start=m.PhaseStart
        m.PhaseStart=function()error('meter')end;run()
        m.PhaseStart=function()return nil end;run()
        assert(#closed==0 and runs==7)
        m.PhaseStart=start
        m.PhaseFinish=function()error('finish')end;run()
        m.PhaseFinish=finish
        d.triggerFunc=function()error('trigger')end;run()
        assert(errors==1 and runs==8 and #closed==1 and closed[1]==2)
        """)

    def test_generated_power_primary_check_and_live_reads(self):
        code = (fixture.ROOT / 'WeakAuras/Prototypes.lua').read_text('utf-8-sig')
        self.lua.execute("""
        local constants={};local L=WeakAuras.L;WeakAuras.newFeatureString=""
        local unitHelperFunctions={SpecificUnitCheck=function()return "" end}
        local definitions={
        """ + fixture.section(code, '  ["Power"] = {', '  ["Combat Log"] = {') + """
        }
        local calls=0
        local value=4
        local primary=2
        UnitPowerType=function(unit) calls=calls+1;return primary end
        UnitPower=function(unit,kind) assert(unit=='player');return value end
        UnitPowerMax=function(unit,kind)return 90 end
        WeakAuras.UnitNameWithRealm=function()return 'name','realm' end
        local function build(fixed,requirePrimary)
          local init=definitions.Power.init({unit='player',use_powertype=fixed,
            powertype=0,use_requirePowerType=requirePrimary})
          return assert(loadstring('return function(unit) '..init..
            ' return unitPowerType,powerTypeToCheck,power,total end'))()
        end
        local fixed=build(true,false)
        for i=1,100 do
          value=i;local _,kind,p,total=fixed('player')
          assert(kind==0 and p==i and total==90)
        end
        assert(calls==0)
        local required=build(true,true)
        local current,kind=required('PLAYER')
        assert(current==2 and kind==0 and calls==1)
        local dynamic=build(false,false)
        for i=1,5 do
          primary=i;local actual,checked=dynamic('player')
          assert(actual==i and checked==i)
        end
        assert(calls==6)
        """)

    def test_real_generated_range_hitbox_and_identity_per_tick(self):
        case = distance.Cases()
        case.engine = self.engine
        case.consumer_vm().execute("""
        local f=BuildRange('target','<=','80')
        local state={}
        for i=1,100 do
          World.legacyMax=79+i%2*2
          assert(f(state,'FRAME_UPDATE')==(i%2==0))
        end
        assert(#World.rangeCalls==100 and World.positionReads==4 and state.nativeDistance==13)
        World.guids.target='new';World.positions.target={0,0,9,0}
        assert(f(state,'FRAME_UPDATE') and state.nativeDistance==9)
        UnitIsVisible=nil
        assert(f(state,'FRAME_UPDATE') and state.nativeDistance==nil and state.maxRange==79)
        """)


class Lua51(Cases, unittest.TestCase):
    engine = 'lua51'


class LuaJIT(Cases, unittest.TestCase):
    engine = 'luajit21'


if __name__ == '__main__':
    unittest.main()
