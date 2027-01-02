"""Inclusive CLEU vs filter/adapter samples and physical cooldown API timings."""
import unittest

import wrath_cleu_fixture as fixture
from test_wrath_auras import ROOT
from test_wrath_meter import METER


class Cases:

    def test_all_spell_views_share_one_clock_and_charge_transitions(self):
        src=(ROOT/'WeakAuras/GenericTrigger.lua').read_text('utf-8-sig')
        self.lua.execute("""
        local times,scheduled,clock,signals=0,0,50,{}
        local function GetTime()times=times+1;return clock end
        local timer={ScheduleTimer=function(self,func,delay,arg,id)
          scheduled=scheduled+1;assert(delay>0);return scheduled
        end,CancelTimer=function()end}
        local function GetRuneDuration()return -100 end
        local function GetSpellInfo()return 'test',nil,'icon' end
        WeakAuras.IsSpellKnownIncludingPet=function()return true end
        WeakAuras.IsPaused=function()return false end
        local count,paused,rune=3,false,false
        local start,duration=0,0
        WeakAuras.GetSpellCooldownUnified=function()
          return start,duration,rune,start,duration,rune,count,paused
        end
        """+fixture.section(src,'  local RecheckHandles =','    WatchSpellCooldown = function(self,')+"""
        }
        local d=SpellDetails
        d.SendEventsForSpell=function(self,id,event,...)signals[event]=Pack(...)end
        d:AddSpellId(123)
        for i=1,100 do d:CheckSpellCooldown(123,-100) end
        assert(times==101 and scheduled==0 and not next(signals))
        count=1;start=50;duration=5
        d:CheckSpellCooldown(123,-100)
        assert(signals.SPELL_CHARGES_CHANGED[2]==-2 and scheduled==1 and times==103)
        for i=1,100 do d:CheckSpellCooldown(123,-100) end
        assert(scheduled==1 and times==203)
        clock=56;count=3;start=0;duration=0
        d:CheckSpellCooldown(123,-100)
        assert(signals.SPELL_COOLDOWN_READY[1]==123 and signals.SPELL_CHARGES_CHANGED[2]==2)
        assert(d.data[123].chargeGainTime==56 and not d.data[123].chargeLostTime)
        start=56;duration=8;paused=true
        d:CheckSpellCooldown(123,-100)
        for _,h in ipairs({d.spellCds,d.spellCdsRune,d.spellCdsOnlyCooldown,d.spellCdsOnlyCooldownRune})do
          assert(h.remainingTime[123]==8 and h.duration[123]==8)
        end
        assert(times==205)
        rune=true;clock=57
        d:CheckSpellCooldown(123,-100)
        assert(d.spellCds.remainingTime[123]==7 and d.spellCdsRune.remainingTime[123]==8)
        """)

    def setUp(self):
        self.lua = fixture.vm(self.engine)
        self.lua.execute(METER)

    def test_adapter_stops_before_dispatch_and_skips_unloaded_events(self):
        self.lua.execute("""
        Test.Add('a','SPELL_DAMAGE')
        local a=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125,nil,false,nil)
        local dispatch=Private.ScanEvents
        local hits=0
        Private.ScanEvents=function(event,...)
          hits=hits+1
          assert(ends.cleu_adapter==hits and ends.cleu_filter==starts.cleu_filter)
          assert((ends.cleu or 0)+1==starts.cleu)
          if hits%2==1 then assert(Equal(Pack(...),a))
          else assert(select('#',...)==0) end
          return dispatch(event,...)
        end
        for _,mode in ipairs({'baseline','candidate','verify'}) do
          MortoizeLabMeter.mode=mode
          Test.SetNative(a)
          Test.Ingress(Test.Legacy('SPELL_HEAL',1))
          Test.Ingress(a)
          Test.Ingress(a,true)
        end
        assert(Test.calls==2 and counts.cleu_direct_hit==1 and Test.State('a').count==3)
        assert(counts.cleu==9 and counts.cleu_short==3 and counts.cleu_skip==3)
        assert(counts.cleu_interested==6 and starts.cleu_adapter==6)
        assert(starts.cleu_filter==9 and ends.cleu==9 and bad==0)
        """)

    def test_legacy_dispatch_without_reliable_observer(self):
        self.lua.execute("""
        Test.Add('a','SPELL_DAMAGE')
        CombatLogGetCurrentEventInfo=nil
        local a=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125,nil,false,nil)
        local function fail() error('observer failure') end
        for i,m in ipairs({false,{version=1, mode='baseline', Count=fail},
          {version=1,mode='verify',Count=fail,Start=fail,Finish=fail},
          {version=1,mode='candidate',Count=fail,Start=function() return 0 end,Finish=fail},
          {version=1,mode='verify',Count=fail,Start=function() end,Finish=fail}}) do
          MortoizeLabMeter=m or nil
          Test.Ingress(a)
          assert(Test.State('a').count==i and Equal(Test.State('a').payload,a))
        end
        assert(Test.calls==0)
        """)

    def cooldowns(self, check):
        source = (ROOT / 'WeakAuras/GenericTrigger.lua').read_text('utf-8-sig')

        def part(start, end):
            return fixture.section(source, start, end)

        self.lua.execute("""
        local runes, runeCdExps, cdReadyFrame = {}, {}, {}
        local abs=math.abs
        local physical={cd=0,rune=0,charge=0}
        local sampled=false
        local function read(k)
          physical[k]=physical[k]+1
          if sampled then
            assert(starts[k]==physical[k] and (ends[k] or 0)==physical[k]-1)
          end
        end
        local function GetRuneCooldown(id) read('rune'); return 0,nil end
        local function GetSpellCooldown(id)
          read('cd')
          if id==7 then return 99,8,0 end
          return 0,0,1
        end
        local function GetSpellCount(id) read('charge'); if id==7 then return nil end return 2 end
        WeakAuras.gcdDuration=function() return 0 end
        """ + part('  local function countRead(key)', '  local RecheckHandles =')
            + part('  function Private.CheckRuneCooldown()', '  function Private.CheckSpellCooldown(id,')
            + 'local SpellDetails={data={[7]={},[61304]={},[5019]={}},\n'
            + part('    CheckSpellCooldowns = function(self,', '    CheckSpellCooldown = function(self,')
            + """CheckSpellCooldown=function(_,id,d)
          local a=Pack(WeakAuras.GetSpellCooldownUnified(id,d))
          assert(a.n==8)
          if id==7 then
            assert(a[1]==99 and a[2]==8 and a[7]==nil and a[8]==true)
          else
            assert(a[1]==0 and a[2]==0 and a[7]==2 and a[8]==false)
          end
        end}
        """ + part('  function Private.CheckCooldownReady()', '  function WeakAuras.WatchRuneCooldown(id)')
            + part('  function WeakAuras.WatchRuneCooldown(id)', '\n  end\n') + '\n  end\n' + check)

    def test_measure_exact_physical_reads(self):
        self.cooldowns("""
        sampled=true
        WeakAuras.WatchRuneCooldown(2)
        WeakAuras.WatchRuneCooldown(2)
        GetRuneDuration()
        for _,mode in ipairs({'baseline','candidate','verify'}) do
          MortoizeLabMeter.mode=mode
          Private.CheckCooldownReady()
        end
        assert(counts.gcd_read==3 and counts.shoot_read==3 and counts.cd_cycles==3)
        assert(counts.cd_repeat==6 and counts.cd_read==15 and counts.charge_read==9)
        assert(counts.rune_read==5 and bad==0)
        for k,n in pairs(physical) do
          assert(starts[k]==n and ends[k]==n and counts[k..'_read']==n)
        end
        """)

    def test_unsampled_and_failing_observers_keep_physical_reads(self):
        self.cooldowns("""
        MortoizeLabMeter.Start=function() return nil end
        WeakAuras.WatchRuneCooldown(2)
        Private.CheckCooldownReady()
        assert(next(ends)==nil and counts.cd_read==5)
        local function fail() error('bad meter') end
        MortoizeLabMeter.Count=fail
        MortoizeLabMeter.Start=fail
        Private.CheckCooldownReady()
        MortoizeLabMeter=nil
        Private.CheckCooldownReady()
        assert(physical.cd==15 and physical.charge==9 and physical.rune==4)
        """)


class Lua51(Cases, unittest.TestCase):
    engine = 'lua51'


class LuaJIT(Cases, unittest.TestCase):
    engine = 'luajit21'


if __name__ == "__main__":
    unittest.main()
