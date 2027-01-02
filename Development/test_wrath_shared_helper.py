"""Pinned shared-helper integration through actual WA ingress and TOC order."""
import hashlib
import json
from pathlib import Path
import unittest

import wrath_cleu_fixture as fixture
import test_wrath_capabilities as capability_fixture

ROOT = fixture.ROOT
DEVELOPMENT = Path(__file__).resolve().parent
PREFIX = "WeakAuras/Libs/LibMortoizeWrathAPI-1.0/"


class Cases:
    engine = None

    def setUp(self):
        self.vm = fixture.adapter_vm(self.engine)

    def check(self, code):
        self.vm.execute(code)
        self.assertEqual(len(self.vm.globals().Test.errors), 0)

    def test_pinned_vendor_bytes_and_actual_toc_positive_control(self):
        lock = json.loads((DEVELOPMENT / "wrath-helper-lock.json").read_text("utf-8"))
        self.assertEqual(lock["commit"], "15905be1be891756861607235b7cf7ac5bd936b6")
        for name, digest in lock["files"].items():
            self.assertEqual(hashlib.sha256((ROOT / PREFIX / name).read_bytes()).hexdigest(), digest)
        files = capability_fixture.toc_files()
        helper = PREFIX + "LibMortoizeWrathAPI-1.0.lua"
        stub = PREFIX + "LibStub/LibStub.lua"
        self.assertLess(files.index(stub), files.index(helper))
        self.assertLess(files.index(helper), files.index("WeakAuras/Init.lua"))
        self.assertLess(files.index("WeakAuras/Init.lua"), files.index("WeakAuras/WrathClassicAPI.lua"))
        vm = capability_fixture.machine(self.engine)
        chosen = {"WeakAuras/Compatibility.lua", "WeakAuras/WrathCompat.lua", "WeakAuras/Pools.lua",
                  "WeakAuras/Libs/LibStub/LibStub.lua", stub, helper,
                  "WeakAuras/Init.lua", "WeakAuras/WrathClassicAPI.lua"}
        for path in files:
            if path in chosen:
                capability_fixture.load(vm, path)
        vm.execute("""
        local lib=LibStub('LibMortoizeWrathAPI-1.0');assert(lib.API_VERSION==1 and lib.MINOR>=2)
        local method=lib.GetCombatLogEventInfo;local calls=0
        lib.GetCombatLogEventInfo=function(self,...)calls=calls+1;return method(self,...)end
        CombatLogGetCurrentEventInfo=function()return 1,'UNIT_DIED',false,'P','Source',0,0,'T','Target',0,0 end
        local result={Private.GetCombatLogEventInfo(1,'UNIT_DIED','P','Source',0,'T','Target',0)}
        assert(calls==0 and result[2]=='UNIT_DIED')
        MortoizeLabMeter={version=1,mode='baseline',Count=function()end,Start=function()end,Finish=function()end}
        result={Private.GetCombatLogEventInfo(1,'UNIT_DIED','P','Source',0,'T','Target',0)}
        assert(calls==1 and result[2]=='UNIT_DIED')
        assert(WeakAuras.GetCombatLogEventInfo==nil and Private.AuraEnvOverrides.GetCombatLogEventInfo==nil)
        """)

    def test_shared_method_is_called_once_before_actual_state_dispatch(self):
        self.check("""
        local lib=LibStub('LibMortoizeWrathAPI-1.0');local original=lib.GetCombatLogEventInfo
        local calls=0;lib.GetCombatLogEventInfo=function(self,...)calls=calls+1;return original(self,...)end
        local a=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125,nil,false,nil)
        Test.Add('a','SPELL_DAMAGE');Test.SetNative(a);Test.Ingress(a)
        assert(calls==1 and Test.calls==1 and Equal(Test.State('a').payload,a))
        """)

    def test_absent_library_and_broken_lookup_keep_exact_supplied_legacy_once(self):
        for setup in ["LibStub=nil", "LibStub=false", "LibStub={}",
                      "LibStub={GetLibrary=function()error('lookup failed')end}",
                      "LibStub={GetLibrary=function()return nil end}"]:
            self.setUp()
            self.check(setup + """
            local a=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,nil,false,nil)
            Test.Add('a','SPELL_DAMAGE');Test.SetNative(a);Test.Ingress(a)
            assert(Test.State('a').count==1 and Equal(Test.State('a').payload,a)and Test.calls==0)
            assert(select('#',Private.GetCombatLogEventInfo())==0)
            """)

    def test_incomplete_or_incompatible_contract_preserves_legacy(self):
        for expression in ["{}", "{API_VERSION=2}",
                           "{API_VERSION=1,GetContractVersion=false}",
                           "{API_VERSION=1,GetContractVersion=function()error('contract')end}",
                           "{API_VERSION=1,GetContractVersion=function()return 2,1 end}",
                           "{API_VERSION=1,GetContractVersion=function()return 1,0/0 end}",
                           "{API_VERSION=1,GetContractVersion=function()return 1,0 end}",
                           "{API_VERSION=1,GetContractVersion=function()return 1,1 end}"]:
            self.setUp()
            self.check("Bad=" + expression + ";LibStub={GetLibrary=function()return Bad end}" + """
            local a=Test.Legacy('UNIT_DIED');Test.SetNative(a)
            assert(Equal(Pack(Private.GetCombatLogEventInfo(unpack(a,1,a.n))),a)and Test.calls==0)
            """)

    def test_throw_empty_wrong_arity_or_payload_library_cannot_corrupt_ingress(self):
        for method in ["function()error('private helper error')end", "function()end",
                       "function()return 17 end", "function(self,...)return select(2,...)end",
                       "function(self,...)local a=Pack(...);a[a.n]=17;return unpack(a,1,a.n)end",
                       "function(self,...)local a=Pack(...);a[9]=99999;return unpack(a,1,a.n)end"]:
            self.setUp()
            self.check("local lib=LibStub('LibMortoizeWrathAPI-1.0');lib.GetCombatLogEventInfo=" + method + """
            local a=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125,nil,false,nil)
            Test.Add('a','SPELL_DAMAGE');Test.Ingress(a)
            assert(Test.State('a').count==1 and Equal(Test.State('a').payload,a))
            """)

    def test_bad_library_cannot_open_native_only_or_short_context(self):
        self.check("""
        local lib=LibStub('LibMortoizeWrathAPI-1.0');local calls=0
        lib.GetCombatLogEventInfo=function()calls=calls+1;return 42,'UNIT_DIED','P','Source',0,'T','Target',0 end
        for n=0,7 do
          local a=Test.Legacy('UNIT_DIED');assert(select('#',Private.GetCombatLogEventInfo(unpack(a,1,n)))==0)
        end
        assert(calls==0)
        """)

    def test_native_only_library_capability_remains_unqualified(self):
        self.check("""
        Test.SetNative(Test.Legacy('UNIT_DIED'))
        local lib=LibStub('LibMortoizeWrathAPI-1.0')
        local status,provider,generation=lib:GetCapability('combatlog.nativeOnly')
        assert(status=='unqualified' and provider=='native' and generation>=1)
        assert(select('#',lib:GetCombatLogEventInfo())==0 and Test.calls==0)
        Test.Add('a','UNIT_DIED');Test.Ingress(Test.Legacy('UNIT_DIED'),true);assert(Test.State('a')==nil and Test.calls==0)
        """)

    def test_late_library_and_minor_upgrade_rebind_without_callback_cache(self):
        self.check("""
        local saved=LibStub;LibStub=nil
        local a=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125);Test.SetNative(a)
        assert(Equal(Pack(Private.GetCombatLogEventInfo(unpack(a,1,a.n))),a)and Test.calls==0)
        LibStub=saved;Test.Add('a','SPELL_DAMAGE');Test.Ingress(a);assert(Test.calls==1)
        local lib=LibStub('LibMortoizeWrathAPI-1.0');local old=lib.GetCombatLogEventInfo;local upgraded=0
        lib.GetCombatLogEventInfo=function(self,...)upgraded=upgraded+1;return old(self,...)end
        LibStub.minors['LibMortoizeWrathAPI-1.0']=3
        Test.Ingress(a);assert(upgraded==1 and Test.calls==2 and Test.State('a').count==2)
        """)

    def test_same_stub_minor_in_place_partial_contract_repair(self):
        self.check("""
        local lib=LibStub('LibMortoizeWrathAPI-1.0');local original=lib.GetContractVersion
        lib.GetContractVersion=nil
        local a=Test.Legacy('UNIT_DIED');Test.SetNative(a)
        assert(Equal(Pack(Private.GetCombatLogEventInfo(unpack(a,1,a.n))),a)and Test.calls==0)
        lib.GetContractVersion=original
        assert(Equal(Pack(Private.GetCombatLogEventInfo(unpack(a,1,a.n))),a)and Test.calls==1)
        """)

    def test_transient_lookup_and_contract_throw_recover_without_minor_change(self):
        for expression in ["LibStub.GetLibrary", "LibStub('LibMortoizeWrathAPI-1.0').GetContractVersion"]:
            self.setUp()
            self.check("""
            local lib=LibStub('LibMortoizeWrathAPI-1.0');local originalLookup=LibStub.GetLibrary
            local originalContract=lib.GetContractVersion;local broken=true
            """ + ("LibStub.GetLibrary=function(self,...)if broken then error('transient lookup')end;return originalLookup(self,...)end" if expression == "LibStub.GetLibrary" else
                      "lib.GetContractVersion=function(self)if broken then error('transient contract')end;return originalContract(self)end") + """
            local a=Test.Legacy('UNIT_DIED');Test.SetNative(a)
            assert(Equal(Pack(Private.GetCombatLogEventInfo(unpack(a,1,a.n))),a)and Test.calls==0)
            broken=false
            assert(Equal(Pack(Private.GetCombatLogEventInfo(unpack(a,1,a.n))),a)and Test.calls==1)
            """)

    def test_same_tuple_legacy_table_identity_and_trailing_nil_are_preserved(self):
        self.check("""
        local shared={};local a=Test.Legacy('UNKNOWN_EVENT',shared,shared,nil,false,nil)
        Test.SetNative(a);local got=Pack(Private.GetCombatLogEventInfo(unpack(a,1,a.n)))
        assert(Equal(got,a)and got[9]==shared and got[10]==shared and got.n==a.n)
        """)

    def test_no_native_workload_has_no_result_pack_or_per_field_comparison(self):
        source = (ROOT / "WeakAuras/WrathClassicAPI.lua").read_text("utf-8-sig")
        self.assertIn("local function pack(...)", source)
        instrumented = source.replace("local function pack(...)",
                                      "local function pack(...)\n  Test.boundaryPacks=(Test.boundaryPacks or 0)+1", 1)
        self.vm.execute("""
        Test.boundaryPacks=0;Test.boundarySelects=0
        SavedSelect=select;select=function(...)Test.boundarySelects=Test.boundarySelects+1;return SavedSelect(...)end
        """)
        self.vm.globals().LoadBoundary = self.vm.eval("function(s)return assert(loadstring(s))('WeakAuras',Private)end")
        self.vm.globals().LoadBoundary(instrumented)
        self.vm.execute("select=SavedSelect")
        self.check("""
        CombatLogGetCurrentEventInfo=nil;C_CombatLog=nil
        local lib=LibStub('LibMortoizeWrathAPI-1.0');local original=lib.GetCombatLogEventInfo
        local readerCalls=0;lib.GetCombatLogEventInfo=function(self,...)readerCalls=readerCalls+1;return original(self,...)end
        for _,n in ipairs({200,2000,10000})do
          Test.states={};Test.boundaryPacks=0;Test.boundarySelects=0
          Test.Add('interested','SPELL_DAMAGE');local a=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125,nil,false,nil)
          for i=1,n do Test.Ingress(a)end
          assert(Test.State('interested').count==n and Equal(Test.State('interested').payload,a))
          assert(Test.boundaryPacks==0 and Test.boundarySelects==n and readerCalls==0 and Test.calls==0)
        end
        """)

    def test_capability_error_or_malformed_result_uses_direct_legacy_fallback(self):
        for method in ["false", "function()error('capability failed')end", "function()return nil end",
                       "function()return 'available','legacy',1 end", "function()return 'unknown','native',1 end"]:
            self.setUp()
            self.check("local lib=LibStub('LibMortoizeWrathAPI-1.0');lib.GetCapability=" + method + """
            lib.GetCombatLogEventInfo=function()error('reader must not run')end
            Test.Add('a','UNIT_DIED');local a=Test.Legacy('UNIT_DIED');Test.SetNative(a);Test.Ingress(a)
            assert(Test.State('a').count==1 and Equal(Test.State('a').payload,a)and Test.calls==0)
            """)

    def test_native_capability_late_install_remove_and_namespace_recovery(self):
        self.check("""
        Test.Add('a','UNIT_DIED');local a=Test.Legacy('UNIT_DIED')
        CombatLogGetCurrentEventInfo=nil;Test.Ingress(a);assert(Test.calls==0)
        Test.SetNative(a);Test.Ingress(a);assert(Test.calls==1)
        local getter=CombatLogGetCurrentEventInfo;CombatLogGetCurrentEventInfo=nil
        Test.Ingress(a);assert(Test.calls==1)
        C_CombatLog={GetCurrentEventInfo=getter};Test.Ingress(a);assert(Test.calls==2)
        C_CombatLog=nil;Test.Ingress(a);assert(Test.calls==2 and Test.State('a').count==5)
        """)

    def test_nested_callback_during_getter_does_not_replace_outer_context(self):
        self.check("""
        local outer=Test.Legacy('SPELL_DAMAGE',133,'Outer',4,125)
        local inner=Test.Legacy('SPELL_DAMAGE',134,'Inner',4,126)
        Test.Add('a','SPELL_DAMAGE');local entered=false
        CombatLogGetCurrentEventInfo=function()
          Test.calls=Test.calls+1
          if not entered then entered=true;Test.native=Test.Modern(inner)
            Test.frame.scripts.OnEvent(Test.frame,'COMBAT_LOG_EVENT_UNFILTERED',unpack(inner,1,inner.n))
          end
          return unpack(Test.native,1,Test.native.n)
        end
        Test.Ingress(outer)
        assert(Test.calls==2 and Test.State('a').count==2 and Equal(Test.State('a').payload,outer))
        """)

    def test_library_capture_record_is_owned_but_not_exported_by_wa(self):
        self.check("""
        local lib=LibStub('LibMortoizeWrathAPI-1.0');local a=Test.Legacy('SWING_DAMAGE',125,nil,false,nil)
        Test.SetNative(a);local status,provider,first=lib:CaptureCombatLogEvent(unpack(a,1,a.n))
        local _,_,second=lib:CaptureCombatLogEvent(unpack(a,1,a.n))
        assert(status=='ok' and provider=='native' and first~=second and Equal(first,a)and first.n==a.n)
        first[1]=0;assert(second[1]==a[1]and Test.native[1]==a[1])
        assert(WeakAuras.CaptureCombatLogEvent==nil and Private.CaptureCombatLogEvent==nil)
        """)

    def test_context_gate_red_control_detects_old_native_only_backdoor(self):
        self.check("""
        local lib=LibStub('LibMortoizeWrathAPI-1.0')
        lib.GetCombatLogEventInfo=function(self,...)
          if select('#',...)==0 then local n=Test.native;return n[1],n[2],n[4],n[5],n[6],n[8],n[9],n[10],unpack(n,12,n.n)end
          return ...
        end
        """)
        with self.assertRaisesRegex(Exception, "unqualified native-only escaped"):
            self.vm.execute("""
            Test.SetNative(Test.Legacy('SWING_DAMAGE',125))
            assert(select('#',LibStub('LibMortoizeWrathAPI-1.0'):GetCombatLogEventInfo())==0,'unqualified native-only escaped')
            """)


for _engine in ("lua51", "luajit21"):
    globals()["Test_" + _engine] = type("Test_" + _engine, (Cases, unittest.TestCase), {"engine": _engine})

if __name__ == "__main__":
    unittest.main(verbosity=2)
