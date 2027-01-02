"""Opt-in paired shadow projections and callback-local direct CLEU reads."""
import importlib
import unittest
from pathlib import Path
from unittest.mock import patch

import test_wrath_auras as aura
import test_wrath_meter as meter
import wrath_cleu_fixture as cleu


PROFILE = """
local m=MortoizeLabMeter
m.profile=true
pairsRun=0
function m:CanMatch(key) return key==expected and not capped end
function m:Matched(tag,key,left,right,...)
  assert(tag=='WA' and key==expected and select('#',...)==0)
  pairsRun=pairsRun+1
  local a,b
  if pairsRun%2==1 then a=left();b=right() else b=right();a=left() end
  assert(type(a)=='boolean' and type(b)=='boolean')
  return a==b
end
"""


class Cases:
    def aura_vm(self):
        self.lua = importlib.import_module('lupa.' + self.engine).LuaRuntime(unpack_returned_tuples=True)
        self.lua.execute(aura.MOCK)
        meter.Cases.api(self, self.lua)
        self.lua.execute(PROFILE + """
        expected='row_fast'
        local name,player=GetUnitName,UnitIsPlayer
        nameCalls,playerCalls=0,0
        GetUnitName=function(...) nameCalls=nameCalls+1;return name(...) end
        UnitIsPlayer=function(...) playerCalls=playerCalls+1;return player(...) end
        """)
        aura.AuraCases.load(self, '')
        return self.lua

    def test_player_pass_same_and_changed_real_updater(self):
        outcomes = []
        for profile in (False, True):
            lua = self.aura_vm()
            lua.globals().enable = profile
            lua.execute("""
            local m=MortoizeLabMeter
            m.profile=enable
            function m:Matched(tag,key,l,r)
              assert(tag=='WA' and key=='row_fast')
              pairsRun=pairsRun+1
              local function run(fn,base)
                local a,b,c=nameCalls,playerCalls,guidReads
                local value=fn()
                base=base or value -- changed rows always execute the complete updater
                assert(nameCalls-a==(base and 2 or 0))
                assert(playerCalls-b==(base and 1 or 0))
                assert(guidReads-c==(base and 1 or 0))
                return value
              end
              if pairsRun%2==1 then return run(l,true)==run(r,false) end
              return run(r,false)==run(l,true)
            end
            server.A.HELPFUL[2]=Aura(102,170)
            Add('p',nil,{showClones=false});Tick()
            for i=1,12 do
              if i%2==1 then server.A.HELPFUL[1].applications=i+1 end
              Emit('UNIT_AURA','player')
              Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}})
              Tick()
              assert(First('p').stacks==i+i%2 and Count('p')==1)
            end
            if enable then
              assert(pairsRun==24 and counts.fast_same==18 and counts.fast_changed==6)
            else assert(pairsRun==0) end
            assert(not counts.fast_diff and not counts.skip_rows and not counts.project_cached)
            server.A.HELPFUL={};Emit('UNIT_AURA','player');Tick()
            assert(Count('p')==0 and bad==0)
            """)
            g = lua.globals()
            outcomes.append((g.updates.p, g.counts.trigger_checks, g.counts.project_rows))
        self.assertEqual(*outcomes)

    def test_quota_fault_and_foreign_caster(self):
        self.aura_vm().execute("""
        Add('p');Tick()
        local function read() Emit('UNIT_AURA','player');Tick() end
        capped=true;read()
        capped=false
        server.A.HELPFUL[1].sourceUnit='target';read()
        assert(pairsRun==0)
        server.A.HELPFUL[1].sourceUnit=nil;read()
        assert(pairsRun==1 and counts.fast_changed==1)
        function MortoizeLabMeter:Matched() error('observer') end
        read();server.A.HELPFUL[1].applications=7;read()
        assert(counts.fast_diff==1 and First('p').stacks==7)
        """)

    def test_silent_field_mutation_cannot_touch_live_row(self):
        original = Path.read_text

        def mutate(path, *args, **kwargs):
            s = original(path, *args, **kwargs)
            if path.name == 'BuffTrigger2.lua':
                marker = 'row.time, after = time, false'
                self.assertEqual(s.count(marker), 1)
                s = s.replace(marker, marker + '\n        right.row.stacks = 88')
            return s

        with patch.object(Path, 'read_text', mutate):
            self.aura_vm().execute("""
            Add('p');Tick()
            for i=1,3 do Emit('UNIT_AURA','player');Tick() end
            assert(counts.fast_diff==1 and pairsRun==1 and First('p').stacks==1)
            """)

    def cleu_vm(self):
        lua = cleu.vm(self.engine)
        lua.execute(meter.METER + PROFILE + """
        expected='cleu_direct'
        Test.Add('a','SPELL_DAMAGE')
        event=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125,nil,false,nil)
        Test.SetNative(event)
        hits=0
        function dispatch()
          Test.Ingress(event)
          hits=hits+1
          assert(Test.State('a').count==hits and Equal(Test.State('a').payload,event))
        end
        """)
        return lua

    def test_opt_in_and_budget(self):
        self.cleu_vm().execute("""
        local m=MortoizeLabMeter
        Test.Ingress(Test.Legacy('SPELL_HEAL',1));Test.Ingress(event,true)
        assert(pairsRun==0 and Test.calls==0)
        for _,mode in ipairs({'candidate','verify','baseline'}) do
          m.mode=mode;m.profile=mode~='baseline';dispatch()
        end
        m.profile=true;capped=true;dispatch()
        assert(Test.calls==2 and pairsRun==0)
        capped=false;dispatch();dispatch()
        assert(Test.calls==4 and pairsRun==2 and counts.direct_ok==2)
        assert(counts.cleu_normalize==2 and counts.cleu_direct_hit==4 and bad==0)
        """)

    def test_legacy_partial_throwing_and_stale(self):
        self.cleu_vm().execute("""
        CombatLogGetCurrentEventInfo=nil
        dispatch();assert(counts.direct_missing==1 and pairsRun==0)
        C_CombatLog={GetCurrentEventInfo=Test.GetNative}
        dispatch();assert(counts.direct_ok==1)
        for _,mode in ipairs({'error','empty','nil','partial'}) do
          Test.nativeMode=mode;dispatch()
        end
        assert(counts.direct_error==4)
        Test.nativeMode=nil
        C_CombatLog.GetCurrentEventInfo=function()
          Test.native[12]=999
          return Test.GetNative()
        end
        dispatch()
        C_CombatLog.GetCurrentEventInfo=function()
          return unpack(Test.native,1,Test.native.n-1)
        end
        dispatch()
        assert(counts.direct_diff==2 and pairsRun==7)
        function MortoizeLabMeter:Matched() error('observer') end
        dispatch();assert(counts.direct_error==5)
        """)


class Lua51(Cases, unittest.TestCase):
    engine = 'lua51'


class LuaJIT(Cases, unittest.TestCase):
    engine = 'luajit21'


if __name__ == '__main__':
    unittest.main()
