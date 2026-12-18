"""Actual BT2 cache/provider transitions; modeled native API, real Lua51/LuaJIT."""
import importlib
import os
from pathlib import Path
import unittest

import test_wrath_auras as fixture

ROOT=Path(os.environ.get('WA_TEST_ROOT',Path(__file__).resolve().parents[1]))
SWAP="local ns={};for k,v in pairs(C_UnitAuras)do ns[k]=v end;C_UnitAuras=ns;"
SEED="Add('p');Add('t','target');Tick();assert(First('p').auraInstanceID==101 and First('t').auraInstanceID==101);"


class Cases:
    engine=None

    def setUp(self):
        self.lua=importlib.import_module('lupa.'+self.engine).LuaRuntime(unpack_returned_tuples=True)
        self.lua.execute(fixture.MOCK)

    def load(self,pre='',source=None):
        self.lua.execute(pre)
        fixture.load_capabilities(self.lua)
        self.lua.execute(source or (ROOT/'WeakAuras/BuffTrigger2.lua').read_text(encoding='utf-8-sig'),
                         'WeakAuras',self.lua.globals().Private)

    def check(self,s):self.lua.execute(s)

    def test_namespace_replacement_empty_delta_reseeds_all_aliases(self):
        self.load();self.check(SEED+"local n=nativeReads;"+SWAP+"""
        server.A.HELPFUL={Aura(707)};Emit('UNIT_AURA_DELTA','player',{});Tick()
        assert(nativeReads==n+2 and Count('p')==1 and Count('t')==1)
        assert(First('p').auraInstanceID==707 and First('t').auraInstanceID==707)
        local n,g,l=nativeReads,guidReads,legacyReads;for i=1,20 do Tick()end
        assert(nativeReads==n and guidReads==g and legacyReads==l)""")

    def test_each_provider_function_and_tooltip_owner_replacement_reseeds(self):
        swaps=["local f=C_UnitAuras."+k+";C_UnitAuras."+k+"=function(...)return f(...)end"
               for k in ['GetUnitAuras','GetAuraDataByAuraInstanceID','IsAuraFilteredOutByInstanceID']]
        swaps += ["local f="+k+";"+k+"=function(...)return f(...)end"for k in ['UnitGUID','UnitExists','UnitIsVisible']]
        swaps += ["local f=GameTooltip.SetUnitAuraByAuraInstanceID;GameTooltip.SetUnitAuraByAuraInstanceID=function(...)return f(...)end",
                  "local t={};for k,v in pairs(GameTooltip)do t[k]=v end;GameTooltip=t",
                  "local f=WeakAuras.GetHiddenTooltip;WeakAuras.GetHiddenTooltip=function(...)return f(...)end"]
        for swap in swaps:
            with self.subTest(swap=swap):
                self.setUp();self.load();self.check(SEED+"local n=nativeReads;server.A.HELPFUL={Aura(707)};"+swap+"""
                Tick();assert(nativeReads==n+2 and Count('p')==1 and Count('t')==1)
                assert(First('p').auraInstanceID==707 and First('t').auraInstanceID==707)""")

    def test_old_generation_payload_is_not_applied_to_new_generation(self):
        self.load();self.check(SEED+SWAP+"""
        server.A.HELPFUL={Aura(707)}
        Emit('UNIT_AURA_DELTA','player',{addedAuras={Aura(999)},removedAuraInstanceIDs={'old-invalid-id'}})
        Tick();assert(Count('p')==1 and First('p').auraInstanceID==707)
        assert(Count('t')==1 and First('t').auraInstanceID==707)""")

    def test_native_loss_and_recovery_keep_complete_legacy_path(self):
        self.load();self.check(SEED+"""
        local saved=C_UnitAuras;C_UnitAuras=nil;server.A.HELPFUL={Aura(707)};Tick()
        assert(First('p').index==1 and First('t').index==1)
        assert(not First('p').auraInstanceID and not First('t').auraInstanceID)
        C_UnitAuras=saved;Emit('UNIT_AURA','player');Tick()
        assert(First('p').auraInstanceID==707 and First('t').index==1)
        Emit('UNIT_AURA','target');Tick()
        assert(First('p').auraInstanceID==707 and First('t').auraInstanceID==707)""")

    def test_partial_provider_and_broken_registration_do_not_enable_cache(self):
        for pre in ['C_UnitAuras.GetAuraDataByAuraInstanceID=nil','invalidDelta=true']:
            with self.subTest(pre=pre):
                self.setUp();self.load(pre);self.check("Add('p');Tick();assert(First('p').index==1 and nativeReads==0)")

    def test_provider_swap_inside_bulk_stops_before_next_native_call(self):
        self.load("""local f=C_UnitAuras.GetUnitAuras
        C_UnitAuras.GetUnitAuras=function(u,filter)
          if bulkSwap then bulkOldCalls=bulkOldCalls+1;C_UnitAuras.GetUnitAuras=f;return {Aura(999)}end
          return f(u,filter)
        end""")
        self.check(SEED+"""
        bulkOldCalls=0;bulkSwap=true;server.A.HELPFUL={Aura(707)}
        Emit('UNIT_AURA','player');Tick();assert(bulkOldCalls==1)
        assert(First('p').index==1 and First('t').index==1)
        clock=clock+2;Emit('UNIT_AURA','player');Tick()
        assert(First('p').auraInstanceID==707 and First('t').auraInstanceID==707)""")

    def test_swap_on_last_bulk_filter_rejects_staged_snapshot(self):
        self.load("""local f=C_UnitAuras.GetUnitAuras
        C_UnitAuras.GetUnitAuras=function(u,filter)
          if lateSwap then
            lateCalls=lateCalls+1
            if lateCalls==2 then C_UnitAuras.GetUnitAuras=f end
            if filter=='HELPFUL'then return {Aura(999)}else return {}end
          end
          return f(u,filter)
        end""")
        self.check(SEED+"""
        lateSwap=true;lateCalls=0;server.A.HELPFUL={Aura(707)};Emit('UNIT_AURA','player');Tick()
        assert(lateCalls==2 and First('p').index==1 and First('t').index==1)
        assert(First('p').spellId==139 and Count('p')==1)""")

    def test_swap_inside_lookup_stops_before_filter_and_rejects_payload(self):
        self.load();self.check(SEED+"""
        local filters=0;filterHook=function()filters=filters+1;return false end
        lookupHook=function(u,id)C_UnitAuras.GetAuraDataByAuraInstanceID=function()return end;return Aura(id)end
        server.A.HELPFUL[1].applications=7
        Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}});Tick()
        assert(filters==0 and First('p').index==1 and First('p').stacks==7)
        assert(First('t').index==1 and First('t').stacks==7)""")

    def test_swap_inside_filter_rejects_all_staged_changes(self):
        self.load();self.check(SEED+"""
        local calls=0;filterHook=function()calls=calls+1;C_UnitAuras.IsAuraFilteredOutByInstanceID=function()return true end;return false end
        server.A.HELPFUL={Aura(707)}
        Emit('UNIT_AURA_DELTA','player',{addedAuras={Aura(999)},removedAuraInstanceIDs={101}});Tick()
        assert(calls==1 and Count('p')==1 and First('p').index==1)
        assert(Count('t')==1 and First('t').index==1)""")

    def test_changing_provider_does_not_reset_retry_or_loop_in_flush(self):
        self.load();self.check(SEED+"""
        local calls=0;local function churn(u,f)
          calls=calls+1;assert(calls<8,'unbounded provider retry')
          C_UnitAuras.GetUnitAuras=function(...)return churn(...)end
          return server.A[f]
        end
        C_UnitAuras.GetUnitAuras=churn;Tick()
        assert(calls==1 and First('p').index==1 and First('t').index==1)
        for i=1,10 do Tick()end;assert(calls==1)
        Emit('UNIT_AURA','player');Tick();assert(calls==1)""")

    def test_stale_visible_tooltip_is_rejected_without_native_call(self):
        self.load();self.check(SEED+"local old=First('p');local n=#tooltipCalls;"+SWAP+"""
        assert(not BuffTrigger.SetToolTip({},old)and #tooltipCalls==n)
        server.A.HELPFUL={Aura(707)};Tick()
        assert(not BuffTrigger.SetToolTip({},old)and #tooltipCalls==n)
        assert(BuffTrigger.SetToolTip({},First('p'))and #tooltipCalls==n+1)""")

    def test_provider_swap_during_visible_tooltip_returns_false(self):
        self.load();self.check(SEED+"""
        local calls=0;nativeTooltipHook=function()calls=calls+1
          local ns={};for k,v in pairs(C_UnitAuras)do ns[k]=v end;C_UnitAuras=ns
        end
        assert(not BuffTrigger.SetToolTip({},First('p'))and calls==1)
        Tick();assert(First('p').index==1 and First('t').index==1)""")

    def test_unit_rebind_during_visible_tooltip_returns_false(self):
        self.load();self.check(SEED+"""
        nativeTooltipHook=function()guids.target='B'end
        assert(not BuffTrigger.SetToolTip({},First('t')))""")

    def test_hidden_tooltip_swap_uses_legacy_numeric_filter(self):
        self.load();self.check("""
        nativeTooltipHook=function()local ns={};for k,v in pairs(C_UnitAuras)do ns[k]=v end;C_UnitAuras=ns end
        Add('p','player',{fetchTooltip=true,use_tooltipValue=true,tooltipValueNumber='1',tooltipValue_operator='>=',tooltipValue='5'})
        Tick();assert(First('p')and First('p').index==1 and not First('p').auraInstanceID)""")

    def test_unchanged_provider_keeps_delta_and_idle_call_savings(self):
        self.load();self.check(SEED+"""
        local n,l,k=nativeReads,legacyReads,lookups
        server.A.HELPFUL[1].applications=8;Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}});Tick()
        assert(nativeReads==n and legacyReads==l and lookups==k+1)
        assert(First('p').stacks==8 and First('t').stacks==8)
        local g=guidReads;for i=1,50 do Tick()end
        assert(guidReads==g and nativeReads==n and legacyReads==l and lookups==k+1)""")

    def test_legacy_and_delta_combination_keeps_safe_coalesced_full_scan(self):
        self.load();self.check(SEED+"""
        local n=nativeReads
        for i=1,20 do Emit('UNIT_AURA','target')end
        server.A.HELPFUL[1].applications=3;Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}})
        server.A.HELPFUL[1].applications=7;Emit('UNIT_AURA','target');Tick()
        assert(nativeReads==n+2 and First('p').stacks==7 and First('t').stacks==7)""")

    def test_unloaded_aliases_are_not_reactivated_by_provider_change(self):
        self.load();self.check(SEED+"BuffTrigger.UnloadDisplays({t=true});local t=updates.t;"+SWAP+"""
        server.A.HELPFUL={Aura(707)};Tick();assert(First('p').auraInstanceID==707 and updates.t==t)
        BuffTrigger.UnloadAll();local n=nativeReads
        Emit('UNIT_AURA_DELTA','player',{isFullUpdate=true});Tick();assert(nativeReads==n)""")

    def test_compiling_counterexamples_are_detected(self):
        source=(ROOT/'WeakAuras/BuffTrigger2.lua').read_text(encoding='utf-8-sig')
        swap_probe=SEED+"local n=nativeReads;"+SWAP+"server.A.HELPFUL={Aura(707)};Tick();assert(nativeReads==n+2 and First('p').auraInstanceID==707)"
        lookup_probe=SEED+"local n=nativeReads;local f=C_UnitAuras.GetAuraDataByAuraInstanceID;C_UnitAuras.GetAuraDataByAuraInstanceID=function(...)return f(...)end;server.A.HELPFUL={Aura(707)};Tick();assert(nativeReads==n+2 and First('p').auraInstanceID==707)"
        controls=[
            ('p.namespace == C_UnitAuras and ', '', '', swap_probe),
            (' and p.lookup == C_UnitAuras.GetAuraDataByAuraInstanceID', '', '', lookup_probe),
            ('      requireProvider(self, p)\n      for _, a in ipairs(list)', '      for _, a in ipairs(list)',
             "local f=C_UnitAuras.GetUnitAuras;C_UnitAuras.GetUnitAuras=function(u,k)if flip then badCalls=badCalls+1;C_UnitAuras.GetUnitAuras=f;return {}end;return f(u,k)end",
             SEED+"badCalls=0;flip=true;Emit('UNIT_AURA','player');Tick();assert(badCalls==1)"),
            ('      requireProvider(self, p, entry)\n      local row', '      local row', '',
             SEED+"local n=0;filterHook=function()n=n+1;return false end;lookupHook=function(u,id)C_UnitAuras.GetAuraDataByAuraInstanceID=function()return end;return Aura(id)end;Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}});Tick();assert(n==0)"),
            ('       or not WrathAuras:TooltipCurrent(state.unit, state.auraInstanceID, state.filter)', '', '',
             SEED+"local n=#tooltipCalls;"+SWAP+"assert(not BuffTrigger.SetToolTip({},First('p'))and #tooltipCalls==n)"),
            ('entry.revision == 0 or entry.provider ~= self.provider', 'entry.revision == 0', '',
             SEED+SWAP+"server.A.HELPFUL={Aura(707)};Emit('UNIT_AURA_DELTA','player',{addedAuras={false}});Tick();assert(First('p').auraInstanceID==707)"),
        ]
        for old,new,pre,probe in controls:
            with self.subTest(control=old):
                self.setUp();self.load(pre);self.check(probe)
                self.assertEqual(source.count(old),1)
                altered=source.replace(old,new)
                self.setUp();self.lua.eval('function(s)assert(loadstring(s))end')(altered)
                self.load(pre,altered)
                with self.assertRaisesRegex(Exception,'assertion failed'):self.check(probe)


class Lua51Provider(Cases,unittest.TestCase):engine='lua51'
class LuaJITProvider(Cases,unittest.TestCase):engine='luajit21'
if __name__=='__main__':unittest.main()
