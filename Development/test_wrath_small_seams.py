"""Actual cold consumers and output writers; native UI services are models.

No modeled native timing is used as a performance or in-game acceptance claim.
WA_TEST_ROOT selects actual extracted installer runtime sources.
"""
import importlib
import os
from pathlib import Path
import unittest

import wrath_cleu_fixture as cleu
import test_wrath_capabilities as caps
from test_generated_trigger_environment import load_builtin_loader

ROOT = Path(os.environ.get("WA_TEST_ROOT", Path(__file__).resolve().parents[1]))


def section(path, start, end):
    text = (ROOT / path).read_text("utf-8-sig")
    pos = text.index(start)
    return text[pos:text.index(end, pos)]


def machine(engine):
    vm = importlib.import_module("lupa." + engine).LuaRuntime(unpack_returned_tuples=True)
    vm.execute(r'''
    Private={ExecEnv={},faction_to_id={Faction=72}};WeakAuras={};legacy=0;native=0
    function Pack(...)return {n=select('#',...),...}end
    function GetSpellInfo(id)legacy=legacy+1;if id=='missing'then return nil end;return 'Spell'..id,'Rank','icon' end
    function IsSpellKnown(id,pet)return id==133 and not pet end
    function GetItemInfo(id)legacy=legacy+1;return 'Item','item:1',2,80,70,'Armor','Cloth',1,'INV','icon',12 end
    function IsAddOnLoaded()legacy=legacy+1;return 1 end
    function GetFactionInfo(index)
      legacy=legacy+1;return 'Faction','Description',5,0,3000,123,false,true,false,false,false,true,false
    end
    function TickTexture()
      local t={writes=0,uv={0,1,0,1},alpha=.7}
      function t:SetTexture(...)self.writes=self.writes+1;self.output=Pack(...)end
      return t
    end
    Private.SetTextureOrAtlas=function(t,path,...)t:SetTexture(path);t.uv={.2,.8,.2,.8}end
    ''')
    vm.eval("function(s)assert(loadstring(s))('WeakAuras',Private)end")((ROOT / "WeakAuras/WrathCompat.lua").read_text("utf-8-sig"))
    vm.execute(section("WeakAuras/WeakAuras.lua", "function Private.ExecEnv.CreateSpellChecker()", "\nfunction Private.IconSources"))
    vm.execute(section("WeakAuras/Prototypes.lua", "function WeakAuras.IsSpellKnownForLoad(", "---@param spell string|number\n---@return boolean result\nfunction WeakAuras.IsSpellKnownIncludingPet"))
    vm.execute(section("WeakAuras/Types.lua", "Private.ExecEnv.GetFactionDataByIndex =", "Private.ExecEnv.GetFactionDataByID ="))
    tick = section("WeakAuras/SubRegionTypes/Tick.lua", "  UpdateTexture = function(self)", "  AnchorSubRegion = function")
    vm.execute("TickMethods={" + tick + "}")
    return vm


class Cases:
    engine = None

    def setUp(self):
        self.vm = machine(self.engine)

    def check(self, code):
        self.vm.execute(code)

    def test_spell_checker_native_single_name_versus_legacy_and_known_pet(self):
        for setup, count in [("", 3), ("C_Spell={GetSpellName=function(id)native=native+1;return 'Spell'..id end}", 0)]:
            self.setUp()
            self.check(setup + """
            local check=Private.ExecEnv.CreateSpellChecker();check:AddName('133')
            assert(check:Check(133)and not check:Check(134));check:AddExact(134);assert(check:Check(134))
            assert(WeakAuras.IsSpellKnownForLoad(133,true)and not WeakAuras.IsSpellKnown(133,true))
            """)
            self.assertEqual(self.vm.globals().legacy, count)

    def test_spell_partial_throw_nil_false_and_late_install_recovery(self):
        self.check("""
        for _,value in ipairs({false,17,'',0/0})do
          C_Spell={GetSpellName=function()return value end};assert(Private.GetSpellName(133)=='Spell133')
        end
        C_Spell={GetSpellName=function()error('fault')end};assert(Private.GetSpellName(133)=='Spell133')
        C_Spell.GetSpellName=function()end;assert(Private.GetSpellName(133)=='Spell133')
        C_Spell.GetSpellName=function()return 'Recovered' end;local before=legacy
        assert(Private.GetSpellName(133)=='Recovered'and legacy==before)
        C_Spell=nil;assert(Private.GetSpellName(133)=='Spell133')
        """)

    def test_texture_scalar_discards_second_return_and_preserves_legacy_rank_api(self):
        self.check("""
        C_Spell={GetSpellTexture=function()return 123,456 end}
        local icon=Pack(Private.GetSpellTexture(133));assert(icon.n==1 and icon[1]==123)
        C_Spell.GetSpellTexture=function()return math.huge end;assert(Private.GetSpellTexture(133)=='icon')
        local name,rank=GetSpellInfo(133);assert(rank=='Rank')
        """)

    def test_item_18_to_internal_11_never_exports_placeholder_fields(self):
        self.check("""
        C_Item={GetItemInfo=function(id)native=native+1;return 'Item','item:1',2,80,70,'Armor','Cloth',1,'INV','icon',12,4,1,2,254,0,false,'description'end}
        local result=Pack(Private.GetItemInfo11(1));assert(result.n==11 and result[11]==12 and legacy==0)
        local name,link=Private.GetItemInfo11(1);assert(name=='Item'and link=='item:1'and native==2)
        """)

    def test_item_cache_miss_does_not_duplicate_cache_warming_request(self):
        for returns in ["", "return nil"]:
            self.setUp()
            self.check("C_Item={GetItemInfo=function()native=native+1;" + returns + " end};assert(Private.GetItemInfo11(999)==nil and legacy==0 and native==1)")

    def test_item_partial_fault_false_and_nonfinite_fall_back(self):
        for result in ["return false", "return nil,17", "return 'partial'", "error('fault')", "return 'Item','item:1',0/0,80,70,'Armor','Cloth',1,'INV','icon',12"]:
            self.setUp()
            self.check("C_Item={GetItemInfo=function()" + result + " end};local a=Pack(Private.GetItemInfo11(1));assert(a.n==11 and a[1]=='Item'and legacy==1)")

    def test_addon_loaded_preserves_stock_loaded_or_loading_and_partial_recovers(self):
        self.check("""
        C_AddOns={IsAddOnLoaded=function()return true,false end};assert(Private.IsAddOnLoaded('a')==true and legacy==0)
        C_AddOns.IsAddOnLoaded=function()return true end;assert(Private.IsAddOnLoaded('a')==1 and legacy==1)
        C_AddOns.IsAddOnLoaded=function()return false,true end;assert(Private.IsAddOnLoaded('a')==false and legacy==1)
        C_AddOns=nil;assert(Private.IsAddOnLoaded('a')==1)
        """)

    def test_reputation_owned_projection_and_unknown_header_identity(self):
        self.check("""
        row={name='Faction',description='Description',reaction=5,currentReactionThreshold=0,nextReactionThreshold=3000,currentStanding=123,
          atWarWith=false,canToggleAtWar=true,isChild=false,isHeader=false,isHeaderWithRep=false,isCollapsed=false,isWatched=true,
          factionID=999,hasBonusRepGain=false,isAccountWide=false}
        C_Reputation={GetFactionDataByIndex=function()return row end}
        local first=Private.ExecEnv.GetFactionDataByIndex(1);assert(first.factionID==72 and first.currentStanding==123 and legacy==0)
        assert(first~=row and first.isAccountWide==nil);row.currentStanding=456;assert(first.currentStanding==123)
        row.name='Other';row.isHeader=true;assert(Private.ExecEnv.GetFactionDataByIndex(2).factionID==0)
        """)

    def test_reputation_bad_shape_and_throw_keep_whole_legacy_record(self):
        for code in ["return nil", "return false", "return {}", "error('fault')", "return setmetatable({},{__index=function()error('getter')end})"]:
            self.setUp()
            self.check("C_Reputation={GetFactionDataByIndex=function()" + code + " end};local a=Private.ExecEnv.GetFactionDataByIndex(1);assert(a.factionID==72 and a.currentStanding==123 and legacy==1)")

    def test_tick_actual_writer_switch_texture_solid_and_partial_fault(self):
        self.check("""
        local a,b=TickTexture(),TickTexture();local object=setmetatable({ticks={a,b},tick_color={.1,.2,.3,.4},tick_texture='path',use_texture=true},{__index=TickMethods})
        object:UpdateTexture();assert(a.output[1]=='path'and b.output[1]=='path')
        a.SetColorTexture=function(self,...)native=native+1;self.output=Pack(...)end
        b.SetColorTexture=function()error('partial widget')end
        object:SetUseTexture(false);assert(a.output[4]==.4 and b.output[4]==.4 and native==1)
        assert(a.alpha==.7 and a.uv[1]==.2);object:SetUseTexture(true);assert(a.output[1]=='path')
        object:SetTexture('new');assert(a.output[1]=='new'and b.output[1]=='new')
        a.SetColorTexture=nil;object:SetUseTexture(false);assert(a.output[4]==.4)
        """)

    def test_actual_toc_loads_adapter_before_consumers_and_no_global_shim(self):
        files = caps.toc_files()
        for path in ["WeakAuras/Init.lua", "WeakAuras/Types.lua", "WeakAuras/Prototypes.lua", "WeakAuras/SubRegionTypes/Tick.lua"]:
            self.assertLess(files.index("WeakAuras/WrathCompat.lua"), files.index(path))
        self.check("assert(_G.GetSpellName==nil and _G.GetItemInfo11==nil and _G.C_Spell==nil)")

    def test_item_generated_consumers_use_internal_projection_only(self):
        source = (ROOT / "WeakAuras/Prototypes.lua").read_text("utf-8-sig")
        self.assertIn("Private.ExecEnv.GetItemInfo11 = Private.GetItemInfo11", source)
        self.assertEqual(source.count("local name, itemLink = Private.ExecEnv.GetItemInfo11("), 3)
        self.assertNotIn("GetSpellInfo = Private.", source)

    def test_counterexample_addon_second_result_loses_loading_guard(self):
        self.check("C_AddOns={IsAddOnLoaded=function()return true,false end};assert(Private.IsAddOnLoaded('loading'))")
        source = (ROOT / "WeakAuras/WrathCompat.lua").read_text("utf-8-sig").replace("then return loadedOrLoading end", "then return loaded end", 1)
        self.vm.eval("function(s)assert(loadstring(s))('WeakAuras',Private)end")(source)
        with self.assertRaises(Exception):
            self.check("assert(Private.IsAddOnLoaded('loading'),'loading guard lost')")

    def test_actual_options_load_guard_does_not_reenter_loading_addon(self):
        self.vm.execute(section("WeakAuras/WeakAuras.lua", "function Private.LoadOptions(msg)", "function WeakAuras.OpenOptions(msg)"))
        self.check("""
        WeakAuras.IsLoginFinished=function()return true end;InCombatLockdown=function()return false end
        local loading,loaded=false,false;local loads=0
        C_AddOns={IsAddOnLoaded=function()return loading or loaded,loaded end}
        LoadAddOn=function()
          loads=loads+1;assert(loads==1,'reentrant LoadAddOn');loading=true
          assert(Private.LoadOptions());loaded=true;loading=false;return true
        end
        assert(Private.LoadOptions()and loads==1);assert(Private.LoadOptions()and loads==1)
        loaded=false;loading=true;assert(Private.LoadOptions()and loads==1)
        """)

    def test_actual_optionsprivate_pickers_without_global_private_and_reentrant_load(self):
        model = section('WeakAurasOptions/WeakAurasOptions.lua', 'function OptionsPrivate.OpenModelPicker(', 'function OptionsPrivate.OpenCodeReview(')
        template = section('WeakAurasOptions/WeakAurasOptions.lua', 'function OptionsPrivate.OpenTriggerTemplate(', 'OptionsPrivate.currentDynamicTextInput =')
        for profile in ('native', 'absent', 'partial', 'throw'):
            self.setUp()
            self.check("""
            Bridge=Private;Private=nil;OptionsPrivate={Private=Bridge};loads=0;opens=0;trees=0;created=0
            TestFrame={window='old',newView={Open=function()opens=opens+1 end}}
            local picker={modelTree={SetTree=function()trees=trees+1 end},Open=function()opens=opens+1 end}
            OptionsPrivate.ModelPicker=function()return picker end
            WeakAuras.ModelPaths={'Synthetic'};WeakAuras.prettyPrint=function()end
            WeakAuras.CreateTemplateView=function(bridge,f)assert(bridge==Bridge and f==TestFrame);created=created+1;return {Open=function()opens=opens+1 end}end
            loading={};loaded={};IsAddOnLoaded=function(name)return (loading[name]or loaded[name])and 1 or nil end
            C_AddOns={IsAddOnLoaded=function(name)return (loading[name]or loaded[name])==true,loaded[name]==true end}
            """)
            if profile == 'absent': self.check('C_AddOns=nil')
            if profile == 'partial': self.check('C_AddOns={} ')
            if profile == 'throw': self.check("C_AddOns.IsAddOnLoaded=function()error('native fault')end")
            self.vm.execute('local OptionsPrivate=OptionsPrivate;local frame=TestFrame;local L=setmetatable({},{__index=function(_,k)return k end});' + model + template)
            self.check("""
            LoadAddOn=function(name)
              loads=loads+1;assert(not loading[name],'reentrant loader');loading[name]=true
              if name=='WeakAurasModelPaths'then OptionsPrivate.OpenModelPicker({},'path')
              else OptionsPrivate.OpenTriggerTemplate({},'target')end
              loaded[name]=true;loading[name]=nil;return true
            end
            OptionsPrivate.OpenModelPicker({},'path');assert(loads==1 and opens==2 and trees==1)
            OptionsPrivate.OpenTriggerTemplate({},'target');assert(loads==2 and opens==4 and created==1)
            OptionsPrivate.OpenModelPicker({},'path');OptionsPrivate.OpenTriggerTemplate({},'target')
            assert(loads==2 and opens==6 and Private==nil)
            """)

    def test_optionsprivate_missing_bridge_mutant_is_detected_in_real_picker(self):
        self.check("Bridge=Private;Private=nil;OptionsPrivate={Private=Bridge};TestFrame={};OptionsPrivate.ModelPicker=function()return {Open=function()end}end")
        text = section('WeakAurasOptions/WeakAurasOptions.lua', 'function OptionsPrivate.OpenModelPicker(', 'function OptionsPrivate.OpenCodeReview(')
        bad = text.replace('OptionsPrivate.Private.IsAddOnLoaded', 'Private.IsAddOnLoaded', 1)
        self.vm.execute('local OptionsPrivate=OptionsPrivate;local frame=TestFrame;' + bad)
        with self.assertRaises(Exception):
            self.check("OptionsPrivate.OpenModelPicker({},'path')")

    def test_actual_tick_constructor_modify_color_animation_and_pool_reuse(self):
        for native in (False, True):
            vm = caps.machine(self.engine)
            caps.load(vm, 'WeakAuras/WrathCompat.lua')
            vm.execute("""
            function Pack(...)return {n=select('#',...),...}end
            function CopyTable(t)local r={};for k,v in pairs(t)do r[k]=type(v)=='table'and CopyTable(v)or v end;return r end
            WeakAuras={L=setmetatable({},{__index=function(_,k)return k end}),IsLibsOK=function()return true end}
            WeakAuras.RegisterSubRegionType=function(_,_,supports,create,modify,acquire,release,default)
              Actual={supports=supports,create=create,modify=modify,acquire=acquire,release=release,default=default}
            end
            Private.SetTextureOrAtlas=function(t,path,...)t:SetTexture(path)end
            local original=CreateFrame
            function CreateFrame(kind,...)
              local f=original(kind,...)
              function f:SetTexture(...)self.output=Pack(...)end
              function f:SetRotation(v)self.rotation=v end
              if kind=='Texture'and Native then
                function f:SetColorTexture(...)self.native=(self.native or 0)+1;self.output=Pack(...)end
              end
              return f
            end
            """)
            vm.globals().Native = native
            caps.load(vm, 'WeakAuras/SubRegionTypes/Tick.lua')
            vm.execute("""
            local parent=CreateFrame();parent.bar=CreateFrame();parent.effectiveOrientation='HORIZONTAL'
            parent.bar.GetRealSize=function()return 100,20 end;parent.GetMinMaxProgress=function()return 0,100 end
            parent.subRegionEvents={AddSubscriber=function()end,RemoveSubscriber=function()end}
            local region=Actual.create();local data=Actual.default();data.tick_color={.1,.2,.3,.4}
            Actual.acquire(region);Actual.modify(parent,region,{inverse=false},data,true)
            local tick=region.ticks[1];assert(tick.output[4]==.4 and tick.color[4]==.4)
            assert((tick.native~=nil)==Native and tick.width==2 and tick.height==20)
            region:SetTickColor(.4,.3,.2,nil);assert(tick.output[1]==.4 and tick.output[4]==1)
            region:SetUseTexture(true);region:SetTexture('new-texture');region:SetTickColor(.7,.6,.5,.4)
            assert(tick.output[1]=='new-texture'and tick.color[1]==.7)
            region:SetTickRotation(90);region:SetTickMirror(true);assert(tick.rotation==math.pi/2 and tick.uv[1]==0)
            region:SetUseTexture(false);assert(tick.output[1]==.7 and tick.output[4]==.4)
            Actual.release(region);assert(not region.shown);Actual.acquire(region)
            Actual.modify(parent,region,{inverse=false},Actual.default(),false)
            assert(region.ticks[1]==tick and tick.output[1]==1 and tick.output[4]==1 and tick.rotation==0 and tick.width==2)
            assert(region.shown and Actual.supports('aurabar')and not Actual.supports('texture'))
            """)

    def test_actual_generated_item_count_keeps_name_bank_charges_and_exact_scope(self):
        source = (ROOT / 'WeakAuras/Prototypes.lua').read_text('utf-8-sig')
        start = source.index('    init = function(trigger)', source.index('  ["Item Count"] ='))
        end = source.index('\n    args = {', start)
        function = source[start:end].strip().removesuffix(',').removeprefix('init = ')
        self.vm.execute('Build=' + function)
        load_builtin_loader(self.vm)
        self.check("""
        Private.ExecEnv.GetItemInfo11=Private.GetItemInfo11
        GetItemCount=function(item,bank,charges)assert(item=='Item'and bank==true and charges==true);return 7 end
        C_Item={GetItemInfo=function()return GetItemInfo(1)end}
        local body=Build({itemName=1,use_includeBank=true,use_includeCharges=true})
        local generated=assert(Private.LoadFunction('return function() '..body..'\\nreturn count,itemId,itemName end'))
        local count,id,name=generated();assert(count==7 and id==1 and name=='Item')
        GetItemCount=function(item,bank,charges)assert(item==1 and bank==nil and charges==nil);return 8 end
        body=Build({itemName=1,use_exact_itemName=true})
        assert(assert(Private.LoadFunction('return function() '..body..'\\nreturn count end'))()==8)
        """)

    def test_actual_reputation_expands_reads_and_restores_header_order(self):
        self.vm.execute(section('WeakAuras/Types.lua', 'Private.ExecEnv.GetFactionDataByIndex =', '---@type table<number, string>\nPrivate.combatlog_raid_mark_check_type'))
        self.check("""
        local collapsed=true;local actions={}
        GetNumFactions=function()return collapsed and 1 or 2 end
        ExpandFactionHeader=function(i)assert(i==1);actions[#actions+1]='E';collapsed=false end
        CollapseFactionHeader=function(i)assert(i==1);actions[#actions+1]='C';collapsed=true end
        C_Reputation={GetFactionDataByIndex=function(i)
          local header=i==1
          return {name=header and 'Header'or'Faction',description='',reaction=5,currentReactionThreshold=0,
           nextReactionThreshold=3000,currentStanding=header and 0 or 123,atWarWith=false,canToggleAtWar=true,
           isChild=not header,isHeader=header,isHeaderWithRep=false,isCollapsed=header and collapsed,isWatched=not header}
        end}
        local reps=Private.GetReputations();assert(reps[72]=='Faction'and reps.Header=='Header')
        assert(collapsed and table.concat(actions)=='EC'and Private.GetReputationsSorted()[72]==2)
        assert(Private.GetReputationsHeaders().Header and table.concat(actions)=='EC')
        """)


class IngressCases:
    engine = None

    def setUp(self):
        self.vm = cleu.adapter_vm(self.engine)

    def test_uninterested_subtypes_avoid_native_capture_at_200_2000_10000_events(self):
        self.vm.execute("""
        Test.Add('a','SPELL_DAMAGE');local ignored=Test.Legacy('SPELL_HEAL',133,'Spell',4,125)
        Test.SetNative(ignored)
        for _,n in ipairs({200,2000,10000})do for i=1,n do Test.Ingress(ignored)end end
        assert(Test.calls==0 and Test.State('a')==nil)
        local hit=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125,nil,false,nil)
        Test.SetNative(hit);Test.Ingress(hit);Test.Ingress(hit)
        assert(Test.calls==2 and Test.State('a').count==2 and Equal(Test.State('a').payload,hit))
        """)

    def test_swing_other_source_spell_parry_is_interested_and_irrelevant_hits_are_not(self):
        self.vm.execute("""
        WeakAuras.InitSwingTimer();local frame=Test.SwingFrame()
        local a=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125);a[3]='OTHER';Test.SetNative(a)
        frame.scripts.OnEvent(frame,'COMBAT_LOG_EVENT_UNFILTERED',unpack(a,1,a.n));assert(Test.calls==0)
        a=Test.Legacy('SPELL_MISSED',133,'Spell',4,'PARRY');a[3]='OTHER';a[6]='P';Test.SetNative(a)
        frame.scripts.OnEvent(frame,'COMBAT_LOG_EVENT_UNFILTERED',unpack(a,1,a.n));assert(Test.calls==1)
        a[3]='P';Test.SetNative(a);frame.scripts.OnEvent(frame,'COMBAT_LOG_EVENT_UNFILTERED',unpack(a,1,a.n));assert(Test.calls==1)
        """)

    def test_heal_absorb_filter_does_not_capture_damage_or_drop_actual_heals(self):
        self.vm.execute("""
        local f=Test.InitAbsorb();local a=Test.Legacy('SPELL_DAMAGE',133,'Spell',4,125);Test.SetNative(a)
        f.hooks.OnEvent(f,'COMBAT_LOG_EVENT_UNFILTERED',unpack(a,1,a.n));assert(Test.calls==0)
        a=Test.Legacy('SPELL_HEAL',133,'Spell',4,125,0,10);Test.SetNative(a)
        f.hooks.OnEvent(f,'COMBAT_LOG_EVENT_UNFILTERED',unpack(a,1,a.n));assert(Test.calls==1 and #Test.healthPredictions==1)
        """)


for _engine in ("lua51", "luajit21"):
    globals()["TestSeams_" + _engine] = type("TestSeams_" + _engine, (Cases, unittest.TestCase), {"engine": _engine})
    globals()["TestIngress_" + _engine] = type("TestIngress_" + _engine, (IngressCases, unittest.TestCase), {"engine": _engine})

if __name__ == "__main__":
    unittest.main()
