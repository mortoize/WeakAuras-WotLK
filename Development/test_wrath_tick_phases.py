"""Profile-only attribution and RC6 generated Power and Range Check paths."""
import unittest
from unittest.mock import patch

import test_wrath_distance as distance
from test_wrath_meter import METER
import wrath_cleu_fixture as fixture


class Cases:

    def test_live_tree_weights_for_every_class(self):
        lua=self.world()
        src=(fixture.ROOT/'WeakAuras/Libs/LibGroupTalents-1.0/LibGroupTalents-1.0.lua').read_text('utf-8-sig')
        lua.execute("""
        Private.ExecEnv={};Private.specIDByClassAndTree={}
        WeakAuras.IsLibsOK=function()return true end
        local lib={roster={},classTalentData={},RegisterCallback=function()end}
        local key='LibGroupTalents-1.0'
        LibStub={minors={[key]=57},libs={[key]=lib}}
        WeakAuras.LGT=lib
        function UnitClass()return 'test',World.class end
        function UnitGUID(unit)return unit end
        function lib:GetUnitRole()return World.role end
        """+fixture.section(src,'local function GetGUIDTalentsRaw','-- PLAYER_LOGIN')
           +fixture.section(src,'local function CountTree','do\n-- First segment')
           +fixture.section(src,'function lib:GetUnitTalentSpec','-- CompareTalents')+"""
        World.reads=0
        local f=lib.GetUnitTalentSpec
        function lib:GetUnitTalentSpec(unit)
          World.reads=World.reads+1;return f(self,unit)
        end
        """)
        lua.execute((fixture.ROOT/'WeakAuras/LibSpecializationWrapper.lua').read_text('utf-8-sig'),
                    'WeakAuras',lua.globals().Private)
        lua.execute("""
        local spec,lib=Private.ExecEnv.PowerSpec,WeakAuras.LGT
        local names={'DEATHKNIGHT','WARRIOR','PALADIN','ROGUE','HUNTER','SHAMAN','PRIEST','WARLOCK','MAGE','DRUID'}
        for i,class in ipairs(names) do
          World.class=class;World.role='caster'
          Private.specIDByClassAndTree[class]={101,103,105}
          local r={class=class,active=1,talents={{'000','335','111'},{'111','111','555'}}}
          lib.roster.player=r
          local n=World.reads
          for j=1,100 do
            local id,role,c=spec('player')
            assert(id==103 and role=='caster' and c==class)
          end
          assert(World.reads==n+1)
          World.role='tank';assert(spec('player')==104)
          r.active=2;assert(spec('player')==105)
          r.talents[2][1]='555';assert(spec('player')==101)
          r.talents[2][1]='000';assert(spec('player')==105)
          r.talents=nil;assert(spec('player')==nil)
          r.talents={{'111','222','333'}};r.active=1
          assert(spec('player')==105)
          n=World.reads
          lib.roster.target=r;spec('target');spec('target')
          assert(World.reads==n+2)
        end
        local orig=lib.GetUnitTalentSpec
        lib.GetUnitTalentSpec=function()return 1,3,2,1 end
        assert(spec('player')==101)
        lib.GetUnitTalentSpec=orig
        local n=World.reads
        LibStub.minors['LibGroupTalents-1.0']=58
        assert(spec('player')==105 and spec('player')==105 and World.reads==n+2)
        """)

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

    def test_controller_only_fixed_keys_during_opt_in(self):
        self.world().execute(METER + """
        local probe=WeakAuras.WrathControllerProbe
        probe("fast",nil,22)
        m.controllerDetail=true
        probe("fast",nil,21)
        probe("not_a_route",nil,22)
        assert(not next(counts))
        local labels={}
        function m:Count(addon,k,n)
          assert(addon=='WA' and n==1)
          labels[k]=(labels[k] or 0)+1
        end
        probe("fast","turn",22)
        probe("broadcast",nil,22)
        probe("refresh","no_target",22)
        probe("refresh","arbitrary",22)
        assert(labels.controller_fast==1 and labels.controller_broadcast==1)
        assert(labels.controller_refresh==2 and labels.controller_v22==3)
        assert(labels.controller_reason_no_target==1 and not labels.controller_reason_turn)
        assert(not labels.controller_reason_arbitrary)
        probe("fast","no_target",24)
        assert(not labels.controller_v24)
        probe("fast","no_target",23)
        assert(not labels.controller_idle and not labels.controller_v23)
        m.controllerIdle=true
        probe("fast","no_target",23)
        probe("fast",nil,23)
        probe("broadcast",nil,23)
        probe("refresh","target",23)
        assert(labels.controller_idle==1 and labels.controller_v23==3)
        assert(labels.controller_reason_target==1)
        assert(labels.controller_fast==3 and labels.controller_broadcast==2)
        m.controller24=true
        probe("fast","no_target",24)
        probe("refresh","turn",24)
        probe("broadcast",nil,24)
        assert(labels.controller_v24==2 and labels.controller_idle==2)
        assert(labels.controller_reason_turn==1 and labels.controller_broadcast==3)
        m.Count=function()error("optional")end
        probe("refresh","target",22)
        MortoizeLabMeter=nil
        probe("fast",nil,22)
        """)

    def test_real_library_spell_item_interact_and_minimum(self):
        source=(fixture.ROOT/'WeakAuras/Libs/LibRangeCheck-2.0/LibRangeCheck-2.0.lua').read_text('utf-8-sig')
        self.world().execute("""
        local lib=LibStub('LibRangeCheck-2.0')
        local spell,item,interact=0,0,0
        local function IsSpellInRange(_,_,unit)spell=spell+1;return World.spell end
        local function IsItemInRange(_,unit)item=item+1;return World.item end
        local function CheckInteractDistance(unit,index)interact=interact+1;return World.close end
        local function UnitCanAttack()return World.hostile end
        local function UnitCanAssist()return not World.hostile end
        local function UnitIsDeadOrGhost()return World.ghost end
        """+fixture.section(source,"local minRangeCheck =", "-- helper functions")
           +fixture.section(source,"local function getRange(unit,", "local function updateCheckers")
           +fixture.section(source,"function lib:GetRange(unit)", "-- keep this for compatibility")+"""
        lib.harmRC={{range=40,checker=checkers_Spell[1]},{range=20,checker=checkers_Item[2]},
          {range=8,checker=checkers_Interact[3]}}
        lib.miscRC={{range=8,checker=checkers_Interact[3]}}
        lib.friendRC={{range=30,minRange=5,checker=checkers_SpellWithMin[4]}}
        local f=BuildRange('target','<=','8')
        local state={}
        World.hostile=true;World.spell=1;World.item=1;World.close=true
        assert(f(state,'FRAME_UPDATE') and state.nativeDistance==13 and state.maxRange==8)
        World.close=false
        assert(not f(state,'FRAME_UPDATE'))
        World.item=0
        assert(not f(state,'FRAME_UPDATE'))
        World.spell=0
        assert(not f(state,'FRAME_UPDATE'))
        assert(spell==4 and item==3 and interact==2)
        World.close=true;World.hostile=false
        assert(f(state,'FRAME_UPDATE') and state.maxRange==5)
        World.ghost=true
        assert(f(state,'FRAME_UPDATE') and state.maxRange==8 and spell==5 and interact==4)
        World.visible.target=false
        f(state,'FRAME_UPDATE')
        assert(state.nativeDistance==nil)
        World.exists.target=false
        assert(not f(state,'FRAME_UPDATE') and interact==5)
        """)

    def test_missing_target_abba_fresh_on_same_timestamp_retarget(self):
        self.world().execute(METER + """
        m.engineCompare=true
        local f=BuildRange('target','<=','8')
        local s={}
        for i,v in ipairs({true,false,false,true}) do
          m.engineBaseline=v
          World.exists.target=true;World.legacyMin=5;World.legacyMax=8
          World.positions.target={0,i,0,0}
          assert(f(s,'FRAME_UPDATE') and s.nativeDistance==i)
          World.exists.target=false;World.legacyMin=nil;World.legacyMax=nil
          assert(not f(s,'FRAME_UPDATE'))
        end
        assert(#World.rangeCalls==8 and counts.display_distance==6)
        assert(counts.engine_a==4 and counts.engine_b==4)
        local replaced=0
        m.engineBaseline=false
        WeakAuras.GetWrathDisplayDistance=function()replaced=replaced+1 end
        assert(not f(s,'FRAME_UPDATE') and replaced==1)
        WeakAuras.GetWrathDisplayDistanceFields=function()replaced=replaced+1 end
        assert(not f(s,'FRAME_UPDATE') and replaced==2)
        """)

    def test_range_reader_overrides_and_live_thresholds(self):
        self.world().execute(METER + """
        local state={}
        local f=BuildRange('target','<=','8')
        local stock=WeakAuras.GetRange
        local n=0
        m.rangeDetail=true
        WeakAuras.GetRange=function(unit,visible)
          assert(unit=='target' and visible==true)
          n=n+1
          if n%2==1 then return nil,8 end
          return 8,9
        end
        for i=1,20 do
          m.phaseSample=i<=10
          assert((not not f(state,'FRAME_UPDATE'))==(i%2==1))
        end
        assert(n==20 and #World.rangeCalls==0 and state.minRange==0)
        WeakAuras.GetRange=stock
        WeakAuras.GetWrathDisplayDistanceFields=nil
        WeakAuras.GetWrathDisplayDistance=function()return {distance3D=85,kind='custom',sampleTime=12} end
        assert(f(state,'FRAME_UPDATE') and #World.rangeCalls==1)
        assert(state.nativeDistance==85 and state.nativeDistanceKind=='custom')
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
        Private.ExecEnv={EngineBaseline=Private.ExecEnv.EngineBaseline,ParseNameCheck=function()end,ParseStringCheck=function()end}
        Private.specIDByClassAndTree={DEATHKNIGHT={250,251,252}}
        WeakAuras.IsLibsOK=function()return true end
        WeakAuras.LGT={RegisterCallback=function()end,
          GetUnitRole=function()return World.role end,
          GetUnitTalentSpec=function()
            World.reads=World.reads+1;return 0,10,World.frost,5
          end}
        UnitClass=function()World.classes=(World.classes or 0)+1;return 'Death Knight','DEATHKNIGHT' end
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
        assert(World.reads==101 and World.classes==101 and s.class=="DEATHKNIGHT")
        -- Same timestamp, different resource, provider and capacity.
        UnitPower=function() return 99 end
        UnitPowerMax=function() return 135 end
        assert(f(s,'FRAME_UPDATE','player') and s.power==99 and s.total==135 and s.deficit==36)
        UnitPower=function()return value end
        UnitPowerMax=function() return 0 end
        assert(f(s,'FRAME_UPDATE','player') and s.power==10 and s.total==1)
        UnitPowerMax=function() return 100 end
        World.frost=3;World.role='tank';value=24;mark=1;kind=0;cost=9
        World.guids.player='P00000000002'
        assert(f(s,'FRAME_UPDATE','player') and s.changed and s.power==24 and s.cost==8)
        assert(s.powertype==0 and s.npcId=='2' and s.role=='tank' and s.specId==250 and s.raidMarkIndex==1)
        assert(f(s,'WA_UNIT_QUEUED_SPELL_CHANGED','player') and s.cost==9)
        WeakAuras.SpecForUnit=function()return 333 end
        assert(f(s,'FRAME_UPDATE','player') and s.specId==333 and s.role=='tank')
        World.exists.player=false
        assert(not f(s,'FRAME_UPDATE','player'))
        World.exists.player=true
        """ + METER + """
        m.engineCompare=true
        local order=''
        WeakAuras.UnitNameWithRealm=function()order=order..'n';return 'y','realm' end
        UnitPowerType=function()order=order..'k';return 6 end
        UnitPower=function(_,k)assert(k==nil);order=order..'p';return value end
        UnitPowerMax=function(_,k)assert(k==nil);order=order..'m';return 200 end
        for i,v in ipairs({true,false,false,true}) do
          value=i;order='';m.engineBaseline=v
          assert(f(s,'FRAME_UPDATE','player') and order=='nkpm')
          assert(s.name=='y' and s.realm=='realm' and s.powertype==6 and s.power==i and s.total==200)
        end
        assert(counts.engine_a==2 and counts.engine_b==2)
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

    def test_direction_first_on_cold_display_no_mutable_alias(self):
        self.world().execute(METER + """
        m.rangeDetail=true;m.loopMetrics=true
        GetPlayerFacing=function()return 0 end
        local f=BuildRange('target','<=','8')
        local s={}
        local d=WeakAuras.GetWrathTargetDirection()
        assert(d and d.distance3D==13 and counts.distance_pending==1)
        d.distance3D=900;d.sampleTime=200
        assert(f(s,'FRAME_UPDATE') and s.nativeDistance==13 and World.positionReads==4)
        assert(s.maxRange==8 and s.nativeDistanceSampleTime==100)
        World.legacyMax=9;assert(not f(s,'FRAME_UPDATE') and #World.rangeCalls==2)
        World.visible.target=false;World.legacyMax=6
        assert(f(s,'FRAME_UPDATE') and not s.nativeDistance)
        World.visible.target=true;World.positions.target={0,6,8,0}
        assert(f(s,'FRAME_UPDATE') and s.nativeDistance==10 and World.positionReads==8)
        """)

    def test_dispatch_pairs_across_ticks_preserve_current_geometry(self):
        for direction_first in (True,False):
            lua=self.world()
            lua.globals().directionFirst=direction_first
            lua.execute(METER+"""
            m.positionDetail=true;m.rangeDetail=true;m.loopMetrics=true
            local facing=0
            GetPlayerFacing=function()facing=facing+1;return 0 end
            local f=BuildRange('target','<=','8')
            local s={}
            for i=1,100 do
              World.clock=World.clock+.11
              World.positions.target={0,i,0,0}
              Private.StartWrathPositionFrame()
              local d
              if directionFirst then d=WeakAuras.GetWrathTargetDirection() else assert(f(s,'FRAME_UPDATE')) end
              World.clock=World.clock+.001
              if directionFirst then assert(f(s,'FRAME_UPDATE')) else d=WeakAuras.GetWrathTargetDirection() end
              Private.EndWrathPositionFrame()
              assert(d.distance3D==i and s.nativeDistance==i and d.direction=='LEFT')
            end
            assert(facing==200 and #World.rangeCalls==100 and World.positionReads==600)
            assert(counts.pos_display+counts.pos_direction==600)
            if directionFirst then
              assert(counts.pos_forward==100 and counts.pos_display==200 and not counts.pos_seed)
            else
              assert(counts.pos_reverse==100 and counts.pos_direction==200 and counts.pos_seed==100)
            end
            """)

    def test_same_clock_motion_both_orders_and_no_public_alias(self):
        for move,expected in (("World.positions.target={0,6,8,0}",10),
                              ("World.positions.player={3,-1,0,0}",13),
                              ("World.positions.player[4]=1;World.positions.target[4]=1",13)):
            for forward in (True,False):
                lua=self.world()
                lua.globals().forward=forward
                lua.execute(METER+"""
                m.positionDetail=true;GetPlayerFacing=function()return 0 end
                local display=WeakAuras.GetWrathDisplayDistance
                local direction=WeakAuras.GetWrathTargetDirection
                Private.StartWrathPositionFrame()
                local a=forward and direction() or display('target')
                a.distance3D=900;a.sampleTime=200
                """+move+"""
                local b=forward and display('target') or direction()
                assert(b.distance3D=="""+str(expected)+""" and b.sampleTime==100)
                assert(not b.playerPosition and not b.targetPosition and not b.GUID)
                assert(World.positionReads==8 and counts.pos_changed==1)
                assert(not counts.pos_forward and not counts.pos_reverse)
                Private.EndWrathPositionFrame()
                """)

    def test_scope_retire_overrides_reentry_and_visibility(self):
        for change in ("World.guids.target='B'","World.guids.player='P2'",
                       "local prev=UnitPosition;UnitPosition=function(...)return prev(...)end"):
            self.world().execute(METER+"""
            m.positionDetail=true;GetPlayerFacing=function()return 0 end
            Private.StartWrathPositionFrame()
            assert(WeakAuras.GetWrathTargetDirection())
            """+change+"""
            World.positions.target={0,6,8,0}
            AssertDisplayDistance('target',6,10)
            assert(not counts.pos_forward and counts.pos_seed==1 and World.positionReads==8)
            Private.EndWrathPositionFrame()
            """)
        self.world().execute(METER+"""
        m.positionDetail=true;GetPlayerFacing=function()return 0 end
        Private.StartWrathPositionFrame()
        AssertDisplayDistance('target',5,13)
        Private.StartWrathPositionFrame()
        assert(WeakAuras.GetWrathTargetDirection() and not counts.pos_reverse)
        World.visible.target=false
        AssertDisplayUnknown('target','NOT_VISIBLE')
        Private.EndWrathPositionFrame()
        World.visible.target=true
        World.positions.target={0,6,8,0}
        AssertDisplayDistance('target',6,10)
        Private.EndWrathPositionFrame()
        Private.StartWrathPositionFrame()
        assert(WeakAuras.GetWrathTargetDirection() and not counts.pos_reverse)
        World.positionHook=function(u,n)if n==18 then World.guids.target='C' end end
        AssertDisplayUnknown('target','UNSTABLE_SNAPSHOT')
        Private.EndWrathPositionFrame()
        """)

    def test_both_orders_repeat_every_100ms_without_extra_hitbox_reads(self):
        for first in (True,False):
            lua=self.world()
            lua.globals().first=first
            lua.execute(METER + """
            m.rangeDetail=true;m.loopMetrics=true
            local reads=0
            GetPlayerFacing=function()reads=reads+1;return 0 end
            local f=BuildRange('target','<=','8')
            local s={}
            for i=1,100 do
              World.clock=World.clock+.101
              World.positions.target={0,i,0,0}
              if first then assert(f(s,'FRAME_UPDATE')) end
              local d=WeakAuras.GetWrathTargetDirection()
              if not first then assert(f(s,'FRAME_UPDATE')) end
              assert(d.distance3D==i and d.direction=='LEFT' and s.nativeDistance==i)
              assert(d.playerPosition==nil and s.targetPosition==nil and d.player==nil)
            end
            assert(reads==200 and #World.rangeCalls==100)
            if first then
              assert(counts.distance_reverse==100 and World.positionReads==600)
            else
              assert(counts.distance_seed==99 and counts.distance_pending==1 and World.positionReads==400)
            end
            """)

    def test_clock_identity_motion_map_and_facing_invalidation(self):
        changes=[
            ("World.clock=100.001", "13"),
            ("World.guids.target='OTHER'", "13"),
            ("World.guids.player='OTHER'", "13"),
            ("World.positions.target={0,6,8,0}", "10"),
            ("World.positions.player={3,4,0,0};World.positions.target={6,8,12,0}", "13"),
            ("World.positions.target[4]=1;World.positions.player[4]=1", "13"),
            ("local old=UnitPosition;UnitPosition=function(u)return old(u)end", "13"),
        ]
        for change,dist in changes:
            with self.subTest(change=change):
                self.world().execute(METER+"""
                m.rangeDetail=true
                GetPlayerFacing=function()return 0 end
                AssertDisplayDistance('target',5,13)
                """+change+"""
                local d=WeakAuras.GetWrathTargetDirection()
                assert(World.positionReads==8 and not counts.distance_reverse and d.distance3D=="""+dist+""")
                """)
        for fault in ("World.guids.target='NEW'", "UnitPosition=nil", "GetPlayerFacing=nil"):
            with self.subTest(fault=fault):
                self.world().execute(METER+"""
                m.rangeDetail=true
                GetPlayerFacing=function()return 0 end
                AssertDisplayDistance('target',5,13)
                World.positionHook=function(u,n)if n==6 then """+fault+""" end end
                local d=WeakAuras.GetWrathTargetDirection()
                assert(d==nil and not counts.distance_reverse)
                """)

    def test_failed_pose_drops_stale_target_only(self):
        self.world().execute("""
        GetPlayerFacing=function()return 0 end
        AssertDisplayDistance('focus',5,13)
        AssertDisplayDistance('target',5,13)
        World.positions.target[4]=1
        local d,r=Private.GetWrathTargetDirection()
        assert(d==nil and r=='DIFFERENT_MAP')
        World.positions.target={0,6,8,0}
        AssertDisplayDistance('target',6,10)
        AssertDisplayDistance('focus',5,13)
        assert(World.positionReads==14)
        """)

    def test_timing_separates_pure_replay_and_bounds_failures(self):
        self.world().execute(METER + """
        m.rangeDetail=true;m.phaseSample=true;m.rangePairs=true
        function m:CanMatch(key)assert(key=='range_pair');return true end
        function m:Matched(tag,key,a,b)
          assert(ends.range_display==2 and ends.range_bounds==2 and starts.range_replay==1)
          assert(a() and b() and b() and a());return true
        end
        local f=BuildRange('target','<=','8')
        local state={}
        assert(f(state,'FRAME_UPDATE') and f(state,'FRAME_UPDATE'))
        assert(counts.range_ok==1 and #World.rangeCalls==2 and World.positionReads==4)
        assert(ends.range_replay==1 and bad==0)
        m.phaseSample=false;f(state,'FRAME_UPDATE')
        m.phaseSample=true;m.rangeDetail=nil;m.rangePairs=false;f(state,'FRAME_UPDATE')
        assert(starts.range_bounds==2 and starts.range_display==2 and starts.range_replay==1)
        m.rangeDetail=true
        WeakAuras.GetRange=function()error("bounds")end
        assert(not pcall(f,state,'FRAME_UPDATE'))
        assert(ends.range_bounds==3 and starts.range_display==2 and ends.range_replay==1)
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
        """ + fixture.section((fixture.ROOT/'WeakAuras/LibSpecializationWrapper.lua').read_text('utf-8-sig'),
                              'function Private.ExecEnv.PowerValues(', '-- Power needs both') + """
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