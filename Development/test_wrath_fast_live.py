"""RC5 production dispatch, player projections and scalar distance readers."""
import importlib
import unittest

import test_wrath_auras as aura
import test_wrath_distance as distance
import test_wrath_meter as meter
import wrath_cleu_fixture as cleu


class Cases:
    def test_scheduling_only_resolves_enabled_positive_delays(self):
        code=(cleu.ROOT/'WeakAuras/GenericTrigger.lua').read_text('utf-8-sig')
        cleu.vm(self.engine).execute("""
        local n=0
        local GenericTrigger={GetPrototype=function(t)n=n+1;return t.prototype end}
        """+cleu.section(code,"function GenericTrigger.GetDelay(data)", "function GenericTrigger.GetTsuConditionVariables")+"""
        local t={delay=2,prototype={delayEvents=true}}
        local data={event='TEST',trigger=t}
        assert(GenericTrigger.GetDelay(data)==0 and n==0)
        t.use_delay=true;t.delay=0
        assert(GenericTrigger.GetDelay(data)==0 and n==0)
        t.delay='2';assert(GenericTrigger.GetDelay(data)==0 and n==0)
        t.delay=1;assert(GenericTrigger.GetDelay(data)==1 and n==1)
        t.prototype=nil;assert(GenericTrigger.GetDelay(data)==0 and n==2)
        t.prototype={delayEvents=false};assert(GenericTrigger.GetDelay(data)==0 and n==3)
        data.event=nil;assert(GenericTrigger.GetDelay(data)==0 and n==3)
        """)

    def test_fixed_and_composed_profile_scopes(self):
        cleu.vm(self.engine).execute("""
        local stack={}
        local log={}
        Private.StartProfileSystem=function(k) stack[#stack+1]=k;log[k]=(log[k] or 0)+1 end
        Private.StopProfileSystem=function(k) assert(stack[#stack]==k);stack[#stack]=nil end
        Test.Add('a','SPELL_DAMAGE')
        Test.Ingress(Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125,nil,false,nil))
        Private.ScanEvents("FRAME_UPDATE")
        Private.ScanEvents("TEST_EVENT:variant")
        assert(#stack==0 and log["generictrigger COMBAT_LOG_EVENT_UNFILTERED"]==2)
        assert(log["generictrigger FRAME_UPDATE"]==1 and log["generictrigger TEST_EVENT"]==1)
        """)

    def test_live_complete_callbacks_no_getter_no_duplicate_dispatch(self):
        lua = cleu.vm(self.engine)
        lua.execute("""
        Test.Add('a','SPELL_DAMAGE')
        local a=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125,nil,false,nil)
        Test.SetNative(a)
        for i=1,1000 do Test.Ingress(a) end
        assert(Test.calls==0 and Test.State('a').count==1000 and Equal(Test.State('a').payload,a))
        local lib=LibStub('LibMortoizeWrathAPI-1.0')
        local native=lib.GetCombatLogEventInfo
        lib.GetCombatLogEventInfo=function(...)error('unexpected adapter')end
        a[3],a[4],a[6],a[7]=nil,nil,nil,nil
        Test.Ingress(a)
        assert(Test.calls==0 and Test.State('a').count==1001 and Equal(Test.State('a').payload,a))
        lib.GetCombatLogEventInfo=native
        Test.Ingress(a,true)
        assert(Test.calls==0 and Test.State('a').count==1001)
        CombatLogGetCurrentEventInfo=nil;Test.Ingress(a)
        assert(Test.State('a').count==1002 and Equal(Test.State('a').payload,a))
        """)

    def test_incomplete_or_malformed_header_keeps_adapter_contract(self):
        lua = cleu.vm(self.engine)
        lua.execute("""
        local a=Test.Legacy('UNIT_DIED');Test.SetNative(a)
        local fn=Private.GetCombatLogEventInfo
        assert(select('#',fn(unpack(a,1,7)))==0 and Test.calls==0)
        for i,bad in ipairs({math.huge,'',false,15,-1,true,{},1.5}) do
          local b=Copy(a);b[i]=bad
          assert(Equal(Pack(fn(unpack(b,1,b.n))),b) and Test.calls==i)
        end
        local modern=Test.Modern(a)
        assert(Equal(Pack(fn(unpack(modern,1,modern.n))),modern) and Test.calls==9)
        """)

    def test_scalar_display_cache_copy_budget_and_invalidation(self):
        lua = importlib.import_module('lupa.' + self.engine).LuaRuntime(unpack_returned_tuples=True)
        lua.execute(distance.MOCK + meter.METER)
        code = (distance.ROOT / distance.SOURCE).read_text('utf-8-sig')
        marker = 'local function copyDistance(value)'
        self.assertEqual(code.count(marker), 1)
        lua.execute(code.replace(marker, marker + '\n copies=copies+1'), 'WeakAuras', lua.globals().Private)
        lua.execute("""
        local fields=Private.GetWrathDisplayDistanceFields
        copies=0
        for i=1,100 do
          local d,k,t=fields('target')
          assert(d==13 and k=='unitCenter' and t==100)
        end
        assert(copies==1 and counts.distance_hit==99 and counts.display_distance==100)
        local obj=Private.GetWrathDisplayDistance('target')
        obj.distance3D=900
        assert(copies==2 and fields('target')==13 and copies==2)
        World.guids.target='OTHER';World.positions.target={0,0,8,0}
        assert(fields('target')==8 and copies==3)
        UnitPosition=nil;assert(fields('target')==nil)
        UnitPosition=function()error('broken')end;assert(fields('target')==nil)
        """)

    def player_vm(self, mode):
        self.lua = importlib.import_module('lupa.' + self.engine).LuaRuntime(unpack_returned_tuples=True)
        self.lua.execute(aura.MOCK)
        meter.Cases.api(self, self.lua)
        self.lua.execute("""
        nameCalls,playerCalls=0,0
        local name,player=GetUnitName,UnitIsPlayer
        GetUnitName=function(...)nameCalls=nameCalls+1;return name(...)end
        UnitIsPlayer=function(...)playerCalls=playerCalls+1;return player(...)end
        function refresh() Emit('UNIT_AURA','player');Tick() end
        """)
        if mode == 'live':
            self.lua.execute("MortoizeLabMeter=nil")
        if mode == 'profile':
            self.lua.execute("""
            local m=MortoizeLabMeter
            m.profile=true
            function m:CanMatch()return false end
            function m:Matched()error('quota')end
            """)
        aura.AuraCases.load(self, '')
        return self.lua

    def test_default_profile_and_baseline_repeat_same_state(self):
        results = {}
        for mode in ('baseline', 'live', 'profile'):
            lua = self.player_vm(mode)
            lua.execute("""
            for i=2,12 do server.A.HELPFUL[i]=Aura(100+i,1000+i) end
            Add('p',nil,{showClones=false});Tick()
            nameCalls,playerCalls,guidReads=0,0,0
            for i=1,10 do refresh() end
            assert(First('p').stacks==1 and Count('p')==1)
            """)
            g = lua.globals()
            results[mode] = (g.nameCalls, g.playerCalls, g.guidReads)
            if mode == 'profile':
                self.assertEqual(g.counts.fast_live, 120)
            lua.execute("""
            server.A.HELPFUL[1].applications=6;refresh()
            assert(First('p').stacks==6 and Count('p')==1)
            if counts.fast_live then assert(counts.fast_live==131) end
            server.A.HELPFUL={};refresh();assert(Count('p')==0)
            """)
        self.assertEqual(results['live'], results['profile'])
        for live, old in zip(results['live'], results['baseline']):
            self.assertLess(live, old)

    def test_foreign_source_and_changed_stacks_use_original_path(self):
        lua = self.player_vm('profile')
        lua.execute("""
        Add('p');Tick()
        local a=server.A.HELPFUL[1]
        a.applications=3;refresh()
        assert(not counts.fast_live and First('p').stacks==3)
        a.sourceUnit='target';refresh();refresh()
        assert(not counts.fast_live)
        a.sourceUnit='player';refresh()
        assert(not counts.fast_live)
        refresh();assert(counts.fast_live==1)
        """)


class Lua51(Cases, unittest.TestCase):
    engine = 'lua51'


class LuaJIT(Cases, unittest.TestCase):
    engine = 'luajit21'


if __name__ == '__main__':
    unittest.main()
