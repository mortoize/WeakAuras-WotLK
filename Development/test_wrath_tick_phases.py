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

    def world(self):
        case = distance.Cases()
        case.engine = self.engine
        return case.consumer_vm()

    def test_direction_feeds_only_valid_active_target_distance(self):
        self.world().execute(METER + """
        m.loopMetrics=true
        GetPlayerFacing=function()return 0 end
        local f=BuildRange('target','<=','80')
        local state={}
        assert(f(state,'FRAME_UPDATE') and World.positionReads==4)
        World.clock=101
        World.positions.target={0,6,8,0}
        local dir=WeakAuras.GetWrathTargetDirection()
        assert(dir.distance3D==10 and counts.distance_seed==1)
        dir.distance3D=0;dir.sampleTime=200
        assert(f(state,'FRAME_UPDATE') and World.positionReads==8 and state.nativeDistance==10)
        World.visible.player=false
        f(state,'FRAME_UPDATE');assert(state.nativeDistance==nil)
        World.visible.player=true
        f(state,'FRAME_UPDATE');assert(World.positionReads==12)
        World.clock=102;World.guids.target='B'
        WeakAuras.GetWrathTargetDirection()
        assert(counts.distance_seed==1)
        f(state,'FRAME_UPDATE');assert(World.positionReads==20)
        World.clock=103;Private.GetWrathUnitDistance=function()return nil end
        WeakAuras.GetWrathTargetDirection()
        f(state,'FRAME_UPDATE');assert(not state.nativeDistance and counts.distance_seed==1)
        """)

    def test_scalar_replay_has_no_reader_or_dispatch_side_effects(self):
        self.world().execute(METER + """
        m.phaseSample=true;m.rangePairs=true
        function m:CanMatch(key)assert(key=='range_pair');return true end
        function m:Matched(tag,key,a,b)
          assert(tag=='WA' and key=='range_pair')
          return b()==a()
        end
        local f=BuildRange('target','<=','80')
        local state={}
        for i=1,10 do assert(f(state,'FRAME_UPDATE') and state.nativeDistance==13) end
        assert(counts.range_ok==9 and #World.rangeCalls==10 and World.positionReads==4)
        m.Matched=function()error('diagnostic')end
        assert(f(state,'FRAME_UPDATE') and counts.range_error==1)
        m.Matched=function(_,_,_,a,b)a();b();return false end
        assert(f(state,'FRAME_UPDATE') and counts.range_diff==1)
        m.phaseSample=false;f(state,'FRAME_UPDATE')
        m.phaseSample=true;m.rangePairs=nil;f(state,'FRAME_UPDATE')
        assert(counts.range_diff==1 and World.positionReads==4)
        """)

    def test_generated_dk_cost_live_role_mark_and_provider_replacement(self):
        lua=self.world()
        lua.execute("""
        Private.ExecEnv={ParseNameCheck=function()end,ParseStringCheck=function()end}
        Private.specIDByClassAndTree={DEATHKNIGHT={250,251,252}}
        WeakAuras.IsLibsOK=function()return true end
        WeakAuras.LGT={RegisterCallback=function()end,
          GetUnitRole=function()return World.role end,
          GetUnitTalentSpec=function()
            World.reads=World.reads+1;return 0,10,World.frost,5
          end}
        UnitClass=function()return 'Death Knight','DEATHKNIGHT' end
        World.reads=0;World.frost=15;World.role='melee'
        """)
        lua.execute((fixture.ROOT/'WeakAuras/LibSpecializationWrapper.lua').read_text('utf-8-sig'),
                    'WeakAuras',lua.globals().Private)
        code = (fixture.ROOT / 'WeakAuras/Prototypes.lua').read_text('utf-8-sig')
        lua.execute("""
        local constants={};local L=WeakAuras.L;WeakAuras.newFeatureString=""
        local unitHelperFunctions={SpecificUnitCheck=function()return "local specificUnitCheck=true\\n" end}
        local definitions={
        """ + fixture.section(code, '  ["Power"] = {', '  ["Combat Log"] = {') + """
        }
        local t={unit="player",use_showCost=true,use_powertype=false,powertype=0}
        local f=assert(loadstring(Construct(definitions.Power,t)))()
        local value,kind,mark,cost=10,6,0,8
        UnitPower=function()return value end
        UnitPowerMax=function()return 100 end
        UnitPowerType=function()return kind end
        GetRaidTargetIndex=function()return mark end
        WeakAuras.UnitNameWithRealm=function()return 'test','' end
        WeakAuras.GetSpellCost=function()return cost end
        WeakAuras.GetPlayerReaction=function()return 'friendly' end
        WeakAuras.UnitExistsFixed=UnitExists
        World.guids.player='P000000A1234'
        local s={}
        assert(f(s,'UNIT_SPELLCAST_START','player'))
        assert(s.cost==8 and s.power==10 and s.specId==251 and s.role=='melee')
        assert(s.npcId==tostring(0xA1234))
        s.changed=false
        for i=1,100 do assert(f(s,'FRAME_UPDATE','player') and not s.changed) end
        assert(World.reads==101)
        World.frost=3;World.role='tank';value=24;mark=1;kind=0;cost=9
        World.guids.player='P00000000002'
        assert(f(s,'FRAME_UPDATE','player') and s.changed and s.power==24 and s.cost==8)
        assert(s.powertype==0 and s.npcId=='2' and s.role=='tank' and s.specId==250 and s.raidMarkIndex==1)
        assert(f(s,'WA_UNIT_QUEUED_SPELL_CHANGED','player') and s.cost==9)
        WeakAuras.SpecForUnit=function()return 333 end
        assert(f(s,'FRAME_UPDATE','player') and s.specId==333 and s.role=='tank')
        World.exists.player=false
        assert(not f(s,'FRAME_UPDATE','player'))
        """)

    def test_quiet_frames_repair_overlay_and_keep_custom_callbacks(self):
        self.lua.execute("""
        MortoizeLabMeter.loopMetrics=true
        local overlay=function(_,state)return 'back',state.cost end
        local p={statesParameter='unit',trigger={event='Power',unit='player'},
              frameProjection='power_quiet', powerCostOverlay=overlay,overlayFuncs={overlay},
              triggerFunc=function(s)s.cost=7;return true end}
        local s={}
        local function run()return Test.run(s,p,'power',1,'FRAME_UPDATE')end
        assert(run())
        s[''].changed=false
        assert(not run() and counts.power_quiet==1)
        s[''].additionalProgress[1].width=3
        assert(run() and s[''].additionalProgress[1].width==7)
        s[''].changed=false
        p.overlayFuncs[1]=function()return 'back',11 end
        assert(run() and s[''].additionalProgress[1].width==11)
        """)

    def test_quiet_cost_phase_preserves_uid_and_error_owner(self):
        self.lua.execute("""
        MortoizeLabMeter.loopMetrics=true
        local fail=false
        local function overlay(_,state)
          if fail then error('overlay failed') end
          return 'back',state.cost
        end
        local p={statesParameter='unit',trigger={event='Power',unit='player'},
              frameProjection='power_quiet', powerCostOverlay=overlay,overlayFuncs={overlay},
              triggerFunc=function(s)s.cost=12;return true end}
        local s={}
        local function run()return Test.run(s,p,'owned',1,'FRAME_UPDATE')end
        local owner
        Private.GetErrorHandlerId=function(id)
          return function(message)
            assert(message:find('overlay failed',1,true))
            owner=id
          end
        end
        assert(run())
        s[''].changed=false
        assert(not run() and counts.power_quiet==1)
        assert(open[4][1]=='uid_owned' and open[4][2]=='cost' and closed[4]==4)
        fail=true;s[''].additionalProgress[1].width=7
        run()
        assert(owner=='owned' and counts.power_quiet==2)
        assert(open[6][1]=='uid_owned' and open[6][2]=='cost' and closed[6]==6)
        fail=false
        assert(run() and s[''].additionalProgress[1].width==12)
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
        Private.ExecEnv={PowerSpec=function()return nil,nil end}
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
