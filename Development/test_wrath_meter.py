"""Lua Lab v1. Execute the actual callbacks and assert no identifying observations."""
import importlib
import unittest
from unittest.mock import patch
from pathlib import Path
import test_wrath_auras as aura
import test_wrath_distance as distance
import wrath_cleu_fixture as cleu

METER = """
counts={};starts={};ends={};bad=0
MortoizeLabMeter={mode='baseline',version=1}
local m=MortoizeLabMeter
function m:Count(addon,k,n)
  if addon~='WA' or not k:match('^[A-Za-z0-9_]+$') or #k>24 or type(n)~='number' then bad=bad+1;return end
  counts[k]=(counts[k]or 0)+n
end
function m:Start(addon,k) starts[k]=(starts[k]or 0)+1; return 42 end
function m:Finish(addon,k,t)
  if addon~='WA' or t~=42 then bad=bad+1 end
  ends[k]=(ends[k] or 0)+1
end
"""

class Cases:
    def vm(self):
        return importlib.import_module('lupa.'+self.engine).LuaRuntime(unpack_returned_tuples=True)

    def setUp(self):
        self.lua=self.vm()
        self.lua.execute(aura.MOCK)
        self.api(self.lua)

    def api(self,lua):
        lua.execute((aura.ROOT/'WeakAuras/WrathClassicAPI.lua').read_text('utf-8-sig'),'WeakAuras',lua.globals().Private)
        lua.execute(METER)

    def load(self,mode='candidate',setup=''):
        self.lua.globals().MortoizeLabMeter.mode=mode
        aura.AuraCases.load(self,setup)
        return self.lua.execute

    def test_pair_both_orders_and_aliases(self):
        for order in (True, False):
            self.setUp()
            self.lua.globals().reverse=order
            self.load('verify')("""
            Add('p');Add('t','target');Tick()
            local n=nativeReads
            for i=1,20 do
              local a=server.A.HELPFUL[1]
              a.applications=i+1
              if not reverse then Emit('UNIT_AURA','player') end
              Emit('UNIT_AURA_DELTA','target',{updatedAuraInstanceIDs={101}})
              if reverse then Emit('UNIT_AURA','player') end
              Tick()
              assert(First('p').stacks==i+1 and First('t').stacks==i+1)
              assert(counts.pair_ok==i and nativeReads-n==2*i)
            end
            assert(not counts.pair_diff and not counts.verify_ok and bad==0)
            """)

    def test_pair_add_remove_filter_and_incomplete_repair(self):
        self.load('verify')("""
        Add('p');Tick()
        local function start(info)
          Emit('UNIT_AURA','player')
          Emit('UNIT_AURA_DELTA','player',info)
        end
        local a=Aura(102)
        server.A.HELPFUL[2]=a
        start({addedAuras={a}})
        server.A.HARMFUL[1]=table.remove(server.A.HELPFUL,1)
        Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}})
        Tick()
        assert(counts.pair_ok==1 and First('p').auraInstanceID==102)
        server.A.HARMFUL={}
        start({updatedAuraInstanceIDs={102}});Tick()
        assert(counts.pair_diff==1 and counts.pair_repair==1)
        server.A.HELPFUL[2]=Aura(103)
        start({updatedAuraInstanceIDs={102}});Tick()
        assert(Count('p')==2 and counts.pair_block==1 and counts.pair_repair==2)
        server.A.HELPFUL[2]=nil
        start({removedAuraInstanceIDs={103}});Tick()
        assert(counts.pair_skip==1 and Count('p')==1)
        local m={}
        for k,v in pairs(MortoizeLabMeter) do m[k]=v end
        MortoizeLabMeter=m
        start({updatedAuraInstanceIDs={102}});Tick()
        assert(counts.pair_ok==2 and counts.read==6)
        """)

    def test_pair_skip_and_unstable(self):
        self.load('verify')("""
        Add('p');Add('t','target');Tick()
        local function pair(info)
          Emit('UNIT_AURA','player')
          Emit('UNIT_AURA_DELTA','player',info)
        end
        pair({isFullUpdate=true});Tick()
        assert(counts.pair_skip==1)
        pair({updatedAuraInstanceIDs={101}})
        guids.target='B';Tick()
        assert(counts.pair_unstable==1)
        pair({updatedAuraInstanceIDs={101}})
        brokenBulk=true;Tick()
        assert(counts.pair_unstable==2 and First('p').index==1)
        brokenBulk=false;clock=clock+2
        Emit('UNIT_AURA','player');Tick()
        assert(counts.recovery==1 and not counts.pair_ok and not counts.pair_diff)
        """)

    def test_pair_nested(self):
        self.load('verify',"""
        local bulk=C_UnitAuras.GetUnitAuras
        C_UnitAuras.GetUnitAuras=function(...)
          if change then
            change=false
            server.A.HELPFUL[1].applications=9
            Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}})
          end
          return bulk(...)
        end
        """)("""
        Add('p');Tick()
        Emit('UNIT_AURA','player')
        Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}})
        change=true;Tick()
        assert(counts.pair_unstable==1 and not counts.pair_ok and not counts.pair_diff)
        assert(First('p').stacks==9)
        """)

    def test_candidate_only_redundant_full_invalidations(self):
        for mode in ('baseline','candidate','verify'):
            self.setUp()
            self.load(mode)("""
            Add('p');Tick()
            local function full() Emit('UNIT_AURA_DELTA','player',{isFullUpdate=true}) end
            full();full()
            server.A.HELPFUL[1].applications=3
            Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}})
            Emit('UNIT_AURA','player')
            server.A.HELPFUL[1].applications=5;Tick()
            assert(First('p').stacks==5 and counts.read==2)
            Emit('UNIT_AURA','player');full()
            Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}})
            server.A.HELPFUL[1].applications=8;Tick()
            assert(First('p').stacks==8 and counts.read==3 and counts.full_delta==3)
            assert(counts.read_request==6)
            if MortoizeLabMeter.mode=='candidate' then
              assert(counts.coalesced==2 and counts.apply==3)
            else assert(not counts.coalesced and counts.apply==5) end
            """)

    def test_exact_single_watch_and_exclusions(self):
        for mode in ('baseline','candidate','verify'):
            self.setUp()
            self.load(mode)("""
            Add('p',nil,{showClones=false});Tick()
            local function read() Emit('UNIT_AURA','player');Tick() end
            read()
            local skipped=counts.skip_watched
            if MortoizeLabMeter.mode=='candidate' then assert(skipped==1)
            else assert(not skipped) end
            server.A.HELPFUL[1].applications=8;read()
            assert(First('p').stacks==8)
            Add('other');Tick();read()
            assert(counts.skip_watched==skipped and First('other').stacks==8)
            server.A.HELPFUL={};read()
            assert(Count('p')==0 and Count('other')==0 and not counts.verify_diff)
            """)

    def test_pair_narrow_reuse_and_intervening_changes(self):
        for order in (True,False):
            self.setUp()
            self.lua.globals().reverse=order
            self.load()("""
            for i=2,7 do server.A.HELPFUL[i]=Aura(100+i,1000+i) end
            Add('p');Tick()
            local function pair(info)
              if not reverse then Emit('UNIT_AURA','player') end
              Emit('UNIT_AURA_DELTA','player',info)
              if reverse then Emit('UNIT_AURA','player') end
              Tick()
            end
            for i=1,50 do
              server.A.HELPFUL[1].applications=i+1
              pair({updatedAuraInstanceIDs={101}})
              assert(counts.skip_rows==6*i and First('p').stacks==i+1)
            end
            assert(counts.project_rows==57 and counts.read==51 and not counts.pair_ok)
            -- Removal followed by a silent re-add of an identical row.
            pair({removedAuraInstanceIDs={102}})
            assert(counts.skip_rows==305)
            server.A.HELPFUL[2].spellId=139
            pair({updatedAuraInstanceIDs={101}})
            assert(Count('p')==2 and counts.skip_rows==310)
            Emit('UNIT_AURA_DELTA','player',{removedAuraInstanceIDs={103}})
            pair({addedAuras={server.A.HELPFUL[3]}})
            assert(counts.skip_rows==310)
            """)

    def test_elision_both_orders_counterexamples(self):
        for order in (True, False):
            self.setUp()
            self.lua.globals().reverse=order
            self.load('verify')("""
            Add('p');Tick()
            for i=1,2 do
              if not reverse then Emit('UNIT_AURA','player') end
              server.A.HELPFUL[1].applications=i+2
              Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}})
              if i==2 then server.A.HELPFUL[1].applications=9 end
              if reverse then Emit('UNIT_AURA','player') end
              Tick()
            end
            assert(First('p').stacks==9 and counts.read==3)
            assert(counts.elide_probe==2 and counts.elide_match==1 and counts.elide_reject==1)
            assert(counts.pair_repair==1)
            Emit('UNIT_AURA','player')
            Emit('UNIT_AURA','player')
            Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}});Tick()
            assert(counts.elide_probe==2 and counts.read==4)
            """)

    def test_same_input_replay_both_orders_single_dispatch(self):
        for clones in (True, False):
            result={}
            for mode in ('baseline','verify','candidate'):
                self.setUp()
                self.lua.globals().clones=clones
                self.load(mode)("""
                local getter=GetUnitName
                local calls=0
                function GetUnitName(...) calls=calls+1;return getter(...) end
                local m=MortoizeLabMeter
                m.matched=true
                local attempts=0
                function m:Matched(tag,key,left,right)
                  assert(tag=='WA' and key=='row')
                  attempts=attempts+1
                  local a,b
                  if attempts%2==1 then a=left();b=right() else b=right();a=left() end
                  assert(type(a)=='boolean' and a==b)
                  return true
                end
                server.A.HELPFUL[2]=Aura(102,170)
                Add('p',nil,{showClones=clones});Tick()
                calls=0
                for i=1,12 do
                  if i%2==1 then server.A.HELPFUL[1].applications=i+1 end
                  Emit('UNIT_AURA','player')
                  Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}})
                  Tick()
                  assert(First('p').stacks==i+i%2 and Count('p')==1)
                end
                measuredCalls=calls
                if m.mode=='verify' then
                  assert(attempts==24 and counts.row_same==18 and counts.row_changed==6)
                  assert(not counts.row_diff and not counts.verify_diff)
                else assert(attempts==0) end
                if m.mode=='candidate' then assert(counts.project_cached==6) end
                server.A.HELPFUL={}
                Emit('UNIT_AURA','player');Tick()
                assert(Count('p')==0 and bad==0)
                """)
                g=self.lua.globals()
                result[mode]=(g.updates.p,g.counts.trigger_checks,g.measuredCalls)
            self.assertEqual(result['verify'][:2],result['baseline'][:2])
            self.assertEqual(result['candidate'][:2],result['baseline'][:2])
            self.assertLess(result['candidate'][2],result['baseline'][2])

    def test_matched_quota_precedes_row_copies(self):
        read=Path.read_text
        def trace(path,*args,**kwargs):
            s=read(path,*args,**kwargs)
            if path.name=='BuffTrigger2.lua':
                marker='local row = {auras = {}}'
                self.assertEqual(s.count(marker),1)
                s=s.replace(marker,'copies=copies+1; '+marker)
            return s
        with patch.object(Path,'read_text',trace):
            self.load('verify')("""
            for i=2,60 do server.A.HELPFUL[i]=Aura(100+i,1000+i) end
            Add('p');Tick()
            local m=MortoizeLabMeter
            m.matched=true
            copies=0
            function m:CanMatch()return copies<8 end
            function m:Matched(tag,key,a,b)return a()==b()end
            for i=1,5 do Emit('UNIT_AURA','player');Tick() end
            assert(copies==8 and counts.row_same==4 and not counts.row_diff)
            """)

    def test_matched_fault_skip_and_resume(self):
        self.load('verify')("""
        Add('p');Tick()
        local m=MortoizeLabMeter
        m.matched=true
        local n=0
        local function read() Emit('UNIT_AURA','player'); Tick() end
        function m:Matched() n=n+1;return nil end
        read();assert(not counts.row_diff and n==1)
        function m:Matched() n=n+1;error('fault') end
        server.A.HELPFUL[1].applications=7
        read();read()
        assert(First('p').stacks==7 and n==2 and counts.row_diff==1)
        local new={}
        for k,v in pairs(m) do new[k]=v end
        function new:Matched(tag,key,a,b)return a()==b()end
        MortoizeLabMeter=new;read()
        assert(counts.row_same==1 and counts.row_diff==1 and First('p').stacks==7)
        """)

    def test_matched_silent_field_mutation(self):
        read=Path.read_text
        def mutate(path,*args,**kwargs):
            s=read(path,*args,**kwargs)
            if path.name=='BuffTrigger2.lua':
                marker='right.row.time = time'
                self.assertEqual(s.count(marker),1)
                s=s.replace(marker,'right.row.stacks = 88; '+marker)
            return s
        with patch.object(Path,'read_text',mutate):
            self.load('verify')("""
            Add('p',nil,{showClones=false});Tick()
            local m=MortoizeLabMeter
            m.matched=true
            function m:Matched(tag,key,a,b) return a()==b() end
            Emit('UNIT_AURA','player');Tick()
            assert(counts.row_diff==1 and not counts.row_same and First('p').stacks~=88)
            """)

    def test_aura_detail_initial_delta_and_rebuild(self):
        self.load('verify')("""
        MortoizeLabMeter.auraDetail=true
        Add('p');Add('t','target');Tick()
        assert(starts.aura_seed==1 and not starts.aura_rebuild)
        server.A.HELPFUL[1].applications=4
        Emit('UNIT_AURA','player')
        Emit('UNIT_AURA_DELTA','target',{updatedAuraInstanceIDs={101}})
        Tick()
        assert(First('p').stacks==4 and starts.aura_delta==1 and starts.aura_rebuild==1)
        Emit('UNIT_AURA_DELTA','target',{isFullUpdate=true});Tick()
        assert(starts.aura_rebuild==2)
        for k,v in pairs(starts) do assert(ends[k]==v) end
        MortoizeLabMeter.auraDetail=false
        Emit('UNIT_AURA','player');Tick()
        assert(starts.aura_rebuild==2 and starts.read==4 and bad==0)
        """)

    def test_orders_alias_multiple_and_errors(self):
        self.load()("""
        Add('p'); Add('t','target'); Tick()
        local a=server.A.HELPFUL[1]
        Emit('UNIT_AURA','player'); a.applications=3
        Emit('UNIT_AURA_DELTA','target',{updatedAuraInstanceIDs={101}})
        Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}})
        a.applications=7; Emit('UNIT_AURA','player'); Tick()
        assert(First('p').stacks==7 and First('t').stacks==7)
        assert(counts.legacy_delta==2 and counts.delta_legacy==1 and counts.multi_delta==1 and counts.alias==4)
        Emit('UNIT_AURA','player');Tick()
        assert(counts.legacy_only==1 and counts.read_request==4 and counts.read==3)
        assert(counts.trigger_checks and counts.bulk_rows==3 and counts.scan_unit>=6 and counts.apply==2)
        Emit('UNIT_AURA_DELTA','target',{isFullUpdate=true});Tick()
        assert(counts.full_delta==1)
        Emit('UNIT_AURA_DELTA','target',{updatedAuraInstanceIDs=false});Tick()
        assert(counts.bad_payload==1 and First('p').index==1)
        clock=clock+2;Emit('UNIT_AURA','player');Tick()
        assert(counts.recovery==1 and First('p').auraInstanceID==101)
        for k,v in pairs(starts)do assert(ends[k]==v)end
        assert(bad==0)
        """)

    def test_selective_projection_reduces_actual_work(self):
        result={}
        for mode in ('baseline','candidate','verify'):
            self.setUp()
            self.load(mode)("""
            for i=2,60 do server.A.HELPFUL[i]=Aura(100+i,1000+i) end
            Add('p');Tick()
            local n=guidReads
            server.A.HELPFUL[1].applications=2
            Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}});Tick()
            assert(First('p').stacks==2)
            observed=guidReads-n
            server.A.HELPFUL[2].name='changed';server.A.HELPFUL[2].spellId=139
            Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={102}});Tick()
            assert(Count('p')==2)
            server.A.HELPFUL[1]=table.remove(server.A.HELPFUL)
            Emit('UNIT_AURA_DELTA','player',{removedAuraInstanceIDs={101}});Tick()
            assert(Count('p')==1 and First('p').auraInstanceID==102)
            server.A.HELPFUL[2].spellId=144
            Emit('UNIT_AURA','player');Tick()
            assert(Count('p')==0 and bad==0)
            """)
            g=self.lua.globals()
            result[mode]=(g.observed,g.counts.project_rows,g.counts.skip_rows,g.counts.verify_ok)
        self.assertLess(result['candidate'][0],result['baseline'][0])
        self.assertLess(result['candidate'][1],result['baseline'][1])
        self.assertGreater(result['candidate'][2],0)
        self.assertEqual(result['verify'][1],result['baseline'][1])
        self.assertEqual(result['verify'][3],3)

    def test_verify_stale_delta_control_and_repair(self):
        self.load('verify')("""
        Add('p');Tick()
        server.A.HELPFUL[1].applications=5
        lookupHook=function() return Aura(101) end
        Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}});Tick()
        assert(counts.verify_diff==1 and First('p').stacks==5 and counts.read==2)
        server.A.HELPFUL[1].applications=7
        Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}});Tick()
        assert(counts.verify_diff==2 and First('p').stacks==7)
        lookupHook=nil;local reads=nativeReads
        Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}});Tick()
        assert(nativeReads==reads)
        """)

    def test_unstable_verification(self):
        self.load('verify',"""
        local bulk=C_UnitAuras.GetUnitAuras
        C_UnitAuras.GetUnitAuras=function(...)
          if change then change=false;C_UnitAuras.GetUnitAuras=bulk end
          return bulk(...)
        end
        """)("""
        Add('p');Tick();change=true
        Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}});Tick()
        assert(counts.unstable and not counts.verify_ok and not counts.verify_diff)
        """)

    def test_meter_absent_incomplete_and_error(self):
        self.load()("""
        Add('p');Tick()
        local real=MortoizeLabMeter
        local function boom() error('do not export') end
        for i,v in ipairs({false,{}, {version=1, mode='candidate',Count=boom},
          {version=1,mode='verify',Count=boom,Start=boom,Finish=boom}, {version=2,mode='candidate'},
           setmetatable({},{__index=boom})}) do
          MortoizeLabMeter=v;server.A.HELPFUL[1].applications=i
          Emit('UNIT_AURA','player');Tick()
          assert(First('p').stacks==i)
        end
        assert(counts.read==1)
        MortoizeLabMeter=real;Emit('UNIT_AURA','player');Tick();assert(counts.read==2)
        MortoizeLabMeter=nil;Emit('UNIT_AURA','player');Tick();assert(counts.read==2)
        """)

    def test_tooltip_and_caster_guard(self):
        self.load()("""
        server.A.HELPFUL[2]=Aura(102,211)
        Add('p','player',{fetchTooltip=true});Tick()
        Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}});Tick()
        assert(not counts.skip_rows)
        server.A.HELPFUL[1].sourceUnit='focus';Emit('UNIT_AURA','player');Tick()
        assert(First('p').unitCaster=='focus')
        """)

    def test_cleu_real_dispatch_and_early_filter(self):
        lua=cleu.vm(self.engine)
        lua.execute(METER)
        lua.execute("""
        Test.Add('a','SWING_DAMAGE')
        local a=Test.Legacy('SWING_DAMAGE',25,nil,false,nil)
        Test.SetNative(a);Test.Ingress(a)
        Test.Ingress(Test.Legacy('SPELL_HEAL',1))
        assert(Test.State('a').count==1 and counts.cleu==2 and counts.cleu_skip==1)
        assert(counts.cleu_normalize==1 and starts.cleu==ends.cleu and bad==0)
        CombatLogGetCurrentEventInfo=nil;Test.Ingress(a)
        assert(Test.State('a').count==2 and counts.cleu_fallback==1)
        """)

    def test_geometry_counts_and_cache(self):
        lua=self.vm()
        lua.execute(distance.MOCK)
        self.api(lua)
        lua.execute("""
        GetPlayerFacing=function()return 0 end
        local d=Private.GetWrathDisplayDistance('target')
        local d2=Private.GetWrathDisplayDistance('target')
        assert(d and d2 and counts.unit_distance==1 and counts.display_distance==2 and counts.distance_hit==1)
        Private.GetWrathTargetDirection()
        assert(counts.target_direction==1)
        """)

    def test_candidate_rows_and_alias_boundaries(self):
        for size in (0,1,5,20,40,41,60):
            self.setUp()
            self.lua.globals().size=size
            self.load()("""
            server.A.HELPFUL={}
            for i=1,size do server.A.HELPFUL[i]=Aura(100+i,i==1 and 139 or 500+i) end
            server.B.HELPFUL={Aura(901)}
            Add('p');Add('t','target');Tick()
            local expected=size>0 and 1 or 0
            assert(Count('p')==expected and Count('t')==expected)
            Emit('UNIT_AURA','player');Tick()
            assert((counts.skip_rows or 0)==math.max(0,size-1))
            guids.target='B';Emit('UNIT_AURA','target');Tick()
            assert(First('t').auraInstanceID==901 and Count('p')==expected)
            guids.target='A';Emit('UNIT_AURA','target');Tick()
            assert(Count('t')==expected)
            if size>0 then assert(First('t').auraInstanceID==101)end
            """)

    def test_nested_projection_and_new_watch(self):
        self.load()("""
        server.A.HELPFUL[2]=Aura(102,211)
        Add('p');Tick()
        Add('q','player',{auraspellids={'211'}})
        local old=GetUnitName
        function GetUnitName(...)
          if inject then
            inject=false
            server.A.HELPFUL[2].applications=9
            Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={102}})
          end
          return old(...)
        end
        inject=true;Emit('UNIT_AURA','player');Tick()
        assert(First('q').stacks==9 and Count('p')==1 and not counts.skip_rows)
        assert(counts.unstable)
        """)

    def test_verify_mutation_detected(self):
        read=Path.read_text
        def mutate(path,*args,**kwargs):
            s=read(path,*args,**kwargs)
            if path.name=='BuffTrigger2.lua':
                marker='entry.filters[filter][id] = row'
                self.assertEqual(s.count(marker),1)
                s=s.replace(marker,'if not row or row.applications ~= 13 then '+marker+' end')
            return s
        with patch.object(Path,'read_text',mutate):
            self.load('verify')("""
            Add('p');Tick()
            server.A.HELPFUL[1].applications=13
            Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}});Tick()
            assert(counts.verify_diff==1 and First('p').stacks==13 and Count('p')==1)
            """)

    def test_physical_cooldown_pass(self):
        source=(aura.ROOT/'WeakAuras/GenericTrigger.lua').read_text('utf-8-sig')
        self.lua.execute("""
        local runes={[1]=true,[2]=true}
        local abs=math.abs
        local function GetRuneCooldown() return 0,nil end
        local function GetSpellCooldown(id) return 0,0,1 end
        local function GetSpellCount(id) if id==5019 then return nil end return 1 end
        local runeCdExps={}
        WeakAuras.gcdDuration=function() return 0 end
        """+cleu.section(source,'  local function countRead(key)','  local RecheckHandles =')+
            cleu.section(source,'  function Private.CheckRuneCooldown()', '  function Private.CheckSpellCooldown(id,')+
            'local SpellDetails={data={[61304]={},[5019]={},[100]={}},\n'+
            cleu.section(source,'    CheckSpellCooldowns = function(self,','    CheckSpellCooldown = function(self,')+
            """CheckSpellCooldown=function(_,id,d)
             local _,_,_,_,_,_,count=WeakAuras.GetSpellCooldownUnified(id,d)
             if id==5019 then assert(count==nil) else assert(count==1) end
            end}
            """+cleu.section(source,'  function Private.CheckCooldownReady()', '  ---@private\n  function WeakAuras.WatchGCD()')+
            """Private.CheckCooldownReady();Private.CheckCooldownReady()
            assert(counts.cd_read==10 and counts.rune_read==4 and counts.cd_repeat==4 and counts.charge_read==6)
            """)

class Lua51(Cases,unittest.TestCase):engine='lua51'
class LuaJIT(Cases,unittest.TestCase):engine='luajit21'

if __name__=='__main__':unittest.main()
