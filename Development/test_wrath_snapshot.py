"""Actual shared snapshot producer plus actual WA guarded query projection."""
import importlib
import os
from pathlib import Path
import unittest

ROOT = Path(os.environ.get("WA_TEST_ROOT", Path(__file__).resolve().parents[1]))
MOCK = r'''
Private={};WeakAuras={};strmatch=string.match
ids={player='P',target='T'};shown=true;calls=0
function UnitGUID(u)return ids[u]end
function UnitExists(u)return ids[u]~=nil end
function UnitIsVisible()return shown end
function Row(id,count)return {name='Spell',icon='icon',applications=count or 1,duration=30,
 expirationTime=100,sourceUnit='player',isStealable=false,spellId=id,auraInstanceID=id}end
rows={player={HELPFUL={Row(133),Row(133,2)},HARMFUL={Row(139,3)}},target={HARMFUL={Row(456)}}}
C_UnitAuras={GetAuraDataByIndex=function(u,i,f)calls=calls+1;return rows[u]and rows[u][f]and rows[u][f][i]end}
queries={{unit='player',filter='HELPFUL',limit=255},{unit='player',filter='HARMFUL',limit=255},{unit='target',filter='HARMFUL',limit=60}}
function Request()return WeakAuras.CaptureWrathAuraQueries(queries)end
'''


def machine(engine):
    vm = importlib.import_module("lupa." + engine).LuaRuntime(unpack_returned_tuples=True)
    vm.execute(MOCK)
    vm.eval("function(s)assert(loadstring(s))('WeakAuras',Private)end")((ROOT / "WeakAuras/WrathCompat.lua").read_text("utf-8-sig"))
    root = ROOT / "WeakAuras/Libs/LibMortoizeWrathAPI-1.0"
    vm.execute((root / "LibStub/LibStub.lua").read_text("utf-8-sig"))
    vm.execute((root / "LibMortoizeWrathAPI-1.0.lua").read_text("utf-8-sig"))
    vm.eval("function(s)assert(loadstring(s))('WeakAuras',Private)end")((ROOT / "WeakAuras/WrathClassicAPI.lua").read_text("utf-8-sig"))
    env = (ROOT / 'WeakAuras/AuraEnvironment.lua').read_text('utf-8-sig')
    vm.execute('local Private=Private\n' + env[env.index('-- Protected native reads'):env.index('local L = WeakAuras.L')])
    return vm


class Cases:
    engine = None

    def setUp(self):
        self.vm = machine(self.engine)

    def check(self, code):
        self.vm.execute(code)

    def test_default_off_and_nonboolean_cannot_enable_pilot(self):
        self.check("assert(Request()==nil and calls==0);assert(not WeakAuras.SetWrathAuraSnapshotPilot(1));assert(Request()==nil and calls==0)")

    def test_native_order_duplicate_spells_stack_projection_and_owned_request(self):
        self.check("""
        WeakAuras.SetWrathAuraSnapshotPilot(true);local a=Request();assert(#a==3 and #a[1]==2 and calls==7)
        assert(a[1][1].spellId==133 and a[1][2].applications==2 and a[1][1].name==nil)
        rows.player.HELPFUL[1].applications=9;assert(a[1][1].applications==1)
        a[1][2].applications=99;assert(rows.player.HELPFUL[2].applications==2)
        local b=Request();assert(a~=b and a[1]~=b[1]and b[1][1].applications==9 and calls==14)
        """)

    def test_absence_partial_getter_error_nil_and_false_profiles(self):
        for setup in ["C_UnitAuras=nil", "C_UnitAuras={}", "C_UnitAuras.GetAuraDataByIndex=false",
                      "C_UnitAuras.GetAuraDataByIndex=function()error('native fault')end",
                      "C_UnitAuras.GetAuraDataByIndex=function()return false end"]:
            self.setUp()
            self.check("WeakAuras.SetWrathAuraSnapshotPilot(true);" + setup + ";assert(Request()==nil)")

    def test_zero_return_and_one_nil_are_end_not_error(self):
        for code in ["", "return nil"]:
            self.setUp()
            self.check("WeakAuras.SetWrathAuraSnapshotPilot(true);C_UnitAuras.GetAuraDataByIndex=function()" + code + " end;local a=Request();assert(a and #a==3 and #a[1]==0)")

    def test_native_row_or_nil_with_extra_return_is_not_canonical_single_record(self):
        for result in ('return Row(133),nil', 'return Row(133),17', 'return nil,nil'):
            self.setUp()
            self.check('WeakAuras.SetWrathAuraSnapshotPilot(true);C_UnitAuras.GetAuraDataByIndex=function()' + result + ' end;assert(Request()==nil)')

    def test_hidden_zero_false_or_missing_identity_is_not_valid_empty_data(self):
        for setup in ["shown=false", "shown=0", "ids.player=nil", "UnitGUID=nil", "UnitExists=nil", "UnitIsVisible=nil"]:
            self.setUp()
            self.check("WeakAuras.SetWrathAuraSnapshotPilot(true);" + setup + ";assert(Request()==nil and calls==0)")

    def test_guid_rebind_provider_function_swap_and_namespace_swap(self):
        for action in ["ids.player='R'", "C_UnitAuras.GetAuraDataByIndex=function()end", "C_UnitAuras={GetAuraDataByIndex=C_UnitAuras.GetAuraDataByIndex}", "UnitGUID=function()return 'R'end"]:
            self.setUp()
            self.check("WeakAuras.SetWrathAuraSnapshotPilot(true);local old=C_UnitAuras.GetAuraDataByIndex;C_UnitAuras.GetAuraDataByIndex=function(...)local a=old(...);" + action + ";return a end;assert(Request()==nil)")

    def test_late_install_and_same_getter_recovery_without_cached_verdict(self):
        self.check("""
        WeakAuras.SetWrathAuraSnapshotPilot(true);local api=C_UnitAuras;C_UnitAuras=nil;assert(Request()==nil)
        C_UnitAuras=api;assert(Request());shown=false;assert(Request()==nil);shown=true;assert(Request())
        """)

    def test_sparse_request_bad_filter_bad_limit_never_returns_partial_query(self):
        for request in ["{}", "{{unit='player',filter='HELPFUL',limit=0}}", "{{unit='player',filter='HELPFUL',limit=513}}",
                        "{{unit='player',filter='HELPFUL|HARMFUL',limit=2}}", "{[1]=queries[1],[3]=queries[3]}", "{queries[1],oops=true}"]:
            self.setUp()
            self.check("WeakAuras.SetWrathAuraSnapshotPilot(true);assert(WeakAuras.CaptureWrathAuraQueries(" + request + ")==nil)")

    def test_bad_library_contract_or_missing_method_keeps_legacy_query_available(self):
        for setup in ["LibStub=nil", "LibStub={GetLibrary=function()error('lookup')end}",
                      "LibStub('LibMortoizeWrathAPI-1.0').CaptureUnitAuras=nil", "LibStub('LibMortoizeWrathAPI-1.0').API_VERSION=2"]:
            self.setUp()
            self.check("WeakAuras.SetWrathAuraSnapshotPilot(true);" + setup + ";assert(Request()==nil and calls==0)")

    def test_capture_capability_independent_of_combatlog_method(self):
        self.check("WeakAuras.SetWrathAuraSnapshotPilot(true);LibStub('LibMortoizeWrathAPI-1.0').GetCombatLogEventInfo=nil;assert(Request())")

    def test_shared_library_bad_sparse_nonfinite_or_false_schema_is_atomic(self):
        for change in ["snapshot.count=0/0", "snapshot.records[1].applications=-1", "snapshot.records[1].spellId=false",
                       "snapshot.records[3]=snapshot.records[1]", "snapshot.provider='legacy'", "snapshot.guid='OTHER'",
                       "snapshot.complete=false", "snapshot.records.extra={}"]:
            self.setUp()
            self.check("""
            WeakAuras.SetWrathAuraSnapshotPilot(true);local lib=LibStub('LibMortoizeWrathAPI-1.0');local original=lib.CaptureUnitAuras
            lib.CaptureUnitAuras=function(self,...)local status,snapshot=original(self,...)
            """ + change + ";return status,snapshot end;assert(Request()==nil)")

    def test_request_lifetime_end_rechecks_first_unit_after_final_query(self):
        self.check("""
        WeakAuras.SetWrathAuraSnapshotPilot(true);local lib=LibStub('LibMortoizeWrathAPI-1.0');local original=lib.CaptureUnitAuras
        local n=0;lib.CaptureUnitAuras=function(self,...)n=n+1;local s,r=original(self,...);if n==3 then ids.player='R'end;return s,r end
        assert(Request()==nil)
        """)

    def test_source_has_no_event_frame_timer_cache_or_global_aura_override(self):
        text = (ROOT / 'WeakAuras/WrathClassicAPI.lua').read_text('utf-8-sig')
        body = text[text.index('local auraSnapshotPilot'):text.index('local function yes')]
        for forbidden in ('CreateFrame(', 'RegisterEvent(', 'C_Timer.', 'ScheduleTimer(', 'UnitBuff =', 'UnitDebuff =', 'UnitAura ='):
            self.assertNotIn(forbidden, body)
        sandbox = (ROOT / 'WeakAuras/AuraEnvironment.lua').read_text('utf-8-sig')
        self.assertIn('SetWrathAuraSnapshotPilot = true', sandbox)

    def test_default_off_mutant_cannot_hide_work_from_default_profile(self):
        text = (ROOT / 'WeakAuras/WrathClassicAPI.lua').read_text('utf-8-sig').replace('local auraSnapshotPilot = false', 'local auraSnapshotPilot = true', 1)
        self.vm.eval("function(s)assert(loadstring(s))('WeakAuras',Private)end")(text)
        with self.assertRaises(Exception):
            self.check("assert(Request()==nil and calls==0,'default native work escaped')")


for _engine in ("lua51", "luajit21"):
    globals()["Test_" + _engine] = type("Test_" + _engine, (Cases, unittest.TestCase), {"engine": _engine})

if __name__ == '__main__':
    unittest.main()
