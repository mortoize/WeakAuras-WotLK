"""Actual TOC-prefix, pool consumers and independent nameplate/TTS contracts.

Only WoW UI services are modeled. Production Compatibility/Pools/Init,
LibStub/LibCustomGlow and selected actual consumer functions execute verbatim.
The runner reads runtime sources from WA_TEST_ROOT, including an installer.
"""
import importlib
import os
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(os.environ.get("WA_TEST_ROOT", Path(__file__).resolve().parents[1]))
MOCK = r'''
Private={};frames={};nativeCalls={};invalidEvents={};settings={}
RAID_CLASS_COLORS={}
for _,class in ipairs({'HUNTER','WARLOCK','PRIEST','PALADIN','MAGE','ROGUE','DRUID','SHAMAN','WARRIOR','DEATHKNIGHT'})do RAID_CLASS_COLORS[class]={}end
function nop()end
function wipe(t)for k in pairs(t)do t[k]=nil end end
tinsert=table.insert;tremove=table.remove;mod=math.fmod;assertsafe=assert;strmatch=string.match
function GetTime()return 1 end
function GetAddOnMetadata()return '5.22.1'end
function GetBuildInfo()return '3.3.5','12340','',30300 end
function EnableAddOn()end
function GetCVar()return '0'end
function GetCVarBool()return false end
function GetLocale()return 'enUS'end
function print()end
local methods={}
function methods:RegisterEvent(e)if invalidEvents[e]then error('Unsupported '..e)end;self.events[e]=true end
function methods:UnregisterEvent(e)if invalidEvents[e]then error('Unsupported '..e)end;self.events[e]=nil end
function methods:IsEventRegistered(e)return self.events[e]or false end
function methods:SetScript(k,v)self.scripts[k]=v end
function methods:GetScript(k)return self.scripts[k]end
function methods:Hide()self.shown=false end
function methods:Show()self.shown=true end
function methods:IsVisible()return self.shown end
function methods:SetParent(p)self.parent=p end
function methods:GetParent()return self.parent end
function methods:ClearAllPoints()self.points={}end
function methods:SetPoint(...)self.points[#self.points+1]={...}end
function methods:SetAllPoints(p)self.points={{'ALL',p}}end
function methods:GetObjectType()return self.kind end
function methods:SetWidth(v)self.width=v end
function methods:SetHeight(v)self.height=v end
function methods:SetSize(w,h)self.width=w;self.height=h end
function methods:GetWidth()return self.width or 100 end
function methods:GetHeight()return self.height or 20 end
function methods:SetAlpha(v)self.alpha=v end
function methods:GetAlpha()return self.alpha or 1 end
function methods:SetMovable(v)self.movable=v end
function methods:SetFrameLevel(v)self.level=v end
function methods:GetFrameLevel()return self.level or 1 end
function methods:SetDrawLayer(...)self.layer={...}end
function methods:SetTexture(v)self.texture=v end
function methods:SetTexCoord(...)self.uv={...}end
function methods:SetVertexColor(...)self.color={...}end
function methods:SetBlendMode(v)self.blend=v end
function methods:SetDesaturated(v)self.desat=v end
-- Font bootstrap services; existing pool/timer behavior and assertions stay intact.
STANDARD_TEXT_FONT='Fonts/FRIZQT__.TTF'
function methods:SetFont(path,size,flags)self.fontPath=path;self.fontSize=size;self.fontFlags=flags;return true end
function methods:GetFont()return self.fontPath,self.fontSize,self.fontFlags end
function methods:SetText(value)self.text=value end
function methods:GetStringHeight()return self.fontSize end
function methods:SetTextHeight(value)self.textHeight=value end
function methods:GetEffectiveScale()return 1 end
function methods:CreateTexture(_,layer,template,sublayer)
 local t=CreateFrame('Texture',nil,self);t.layer=layer;t.template=template;t.sublayer=sublayer;return t
end
function methods:CreateFontString(_,layer,template,sublayer)
 local t=CreateFrame('FontString',nil,self);t.layer=layer;t.template=template;t.sublayer=sublayer;return t
end
function CreateFrame(kind,_,parent,template)
 local f=setmetatable({kind=kind or 'Frame',events={},scripts={},points={},parent=parent,template=template},{__index=methods})
 frames[#frames+1]=f;return f
end
UIParent=CreateFrame('Frame')
function LegacyPlate(name,results)
 fallbackCalls=(fallbackCalls or 0)+1
 results=results or {};wipe(results);results[1]=legacyPlate;return legacyPlate,results
end
'''


def section(path, start, end):
    source = (ROOT / path).read_text("utf-8-sig")
    a = source.index(start)
    return source[a:source.index(end, a)]


def toc_files():
    found = []

    def load(path):
        if path.suffix == ".xml":
            tree = ET.fromstring(path.read_bytes())
            refs = [node.get("file") for node in tree.iter()
                    if node.tag.rsplit("}", 1)[-1] in ("Include", "Script") and node.get("file")]
        elif path.suffix == ".toc":
            refs = [line.strip() for line in path.read_text("utf-8-sig").splitlines()
                    if line.strip() and not line.lstrip().startswith("#")]
        else:
            found.append(path.relative_to(ROOT).as_posix())
            return
        for ref in refs:
            load(path.parent / ref.replace("\\", "/"))

    load(ROOT / "WeakAuras/WeakAuras.toc")
    return found


def machine(engine):
    vm = importlib.import_module("lupa." + engine).LuaRuntime(unpack_returned_tuples=True)
    vm.execute(MOCK)
    vm.globals().LoadRuntime = vm.eval("function(s)return assert(loadstring(s))('WeakAuras',Private)end")
    return vm


def load(vm, path):
    return vm.globals().LoadRuntime((ROOT / path).read_text("utf-8-sig"))


def capabilities(vm):
    vm.execute("WeakAuras=WeakAuras or {}")
    source = section("WeakAuras/Init.lua", "-- A TTS-only", "function WeakAuras.IsDBMRegistered()")
    vm.execute(source)


def pool_boot(vm):
    for path in ("WeakAuras/Compatibility.lua", "WeakAuras/Pools.lua",
                 "WeakAuras/Libs/LibStub/LibStub.lua", "WeakAuras/Libs/LibCustomGlow-1.0/LibCustomGlow-1.0.lua"):
        load(vm, path)


class Cases:
    engine = None

    def setUp(self):
        self.vm = machine(self.engine)

    def check(self, source):
        self.vm.execute(source)

    def test_actual_toc_order_compatibility_pools_glow_init(self):
        files = toc_files()
        expected = ["WeakAuras/Compatibility.lua", "WeakAuras/Pools.lua",
                    "WeakAuras/Libs/LibStub/LibStub.lua", "WeakAuras/Libs/LibCustomGlow-1.0/LibCustomGlow-1.0.lua",
                    "WeakAuras/Init.lua", "WeakAuras/BuffTrigger2.lua", "WeakAuras/GenericTrigger.lua"]
        positions = [files.index(name) for name in expected]
        self.assertEqual(positions, sorted(positions))
        pool_boot(self.vm)
        load(self.vm, "WeakAuras/Init.lua")
        self.check("assert(type(WeakAuras.HasNamePlateAPI)=='function');assert(not WeakAuras.HasNamePlateAPI());assert(not WeakAuras.HasTextToSpeechAPI())")

    def test_marker_only_keeps_fallback_factories_and_real_glow(self):
        self.check("ObjectPoolMixin={};marker=ObjectPoolMixin")
        pool_boot(self.vm)
        self.check("""
        assert(ObjectPoolMixin==marker)
        local glow=LibStub('LibCustomGlow-1.0')
        local pool=glow.GlowFramePool;local frame,new=pool:Acquire();assert(new)
        frame:SetScript('OnUpdate',nop);frame.name='owned';frame.parent.owned=frame
        local texture=glow.GlowTexPool:Acquire();texture:Show();frame.textures={texture}
        assert(pool:Release(frame));assert(not frame.shown and frame.scripts.OnUpdate==nil)
        assert(frame.parent.owned==nil and not texture.shown and next(frame.textures)==nil)
        local reused,isnew=pool:Acquire();assert(reused==frame and not isnew)
        pool:ReleaseAll();assert(pool:GetNumActive()==0)
        """)

    def test_no_marker_still_preserves_independent_native_factories(self):
        load(self.vm, "WeakAuras/Compatibility.lua")
        load(self.vm, "WeakAuras/Pools.lua")
        self.check("nativeObject=CreateObjectPool;nativeFrame=CreateFramePool;ObjectPoolMixin=nil;FramePoolMixin=nil")
        load(self.vm, "WeakAuras/Pools.lua")
        self.check("assert(CreateObjectPool==nativeObject and CreateFramePool==nativeFrame);local p=CreateObjectPool(function()return {}end);assert(p:Acquire())")

    def test_partial_facility_keeps_good_factory_and_fills_bad_types(self):
        load(self.vm, "WeakAuras/Compatibility.lua")
        load(self.vm, "WeakAuras/Pools.lua")
        self.check("savedObject=CreateObjectPool;savedMixin=ObjectPoolMixin;CreateFramePool=false;CreateTexturePool=17;CreateFontStringPool=nil;FramePool_HideAndClearAnchors=false")
        load(self.vm, "WeakAuras/Pools.lua")
        self.check("""
        assert(CreateObjectPool==savedObject and ObjectPoolMixin==savedMixin)
        for _,name in ipairs({'CreateFramePool','CreateTexturePool','CreateFontStringPool','FramePool_HideAndClearAnchors'})do assert(type(_G[name])=='function')end
        local p=CreateFramePool('Frame',UIParent);local f,new=p:Acquire();assert(new)
        f:Show();f:SetPoint('CENTER',UIParent);p:Release(f);assert(not f.shown and #f.points==0)
        local reused,isnew=p:Acquire();assert(reused==f and not isnew)
        """)

    def test_fallback_family_is_not_coupled_to_foreign_mixin_mutation(self):
        self.check("ObjectPoolMixin={Acquire=function()error('foreign marker')end};FramePoolMixin={};TexturePoolMixin={}")
        pool_boot(self.vm)
        self.check("""
        ObjectPoolMixin.Acquire=nil;FramePoolMixin.OnLoad=nil;TexturePoolMixin.OnLoad=nil
        local p=CreateObjectPool(function()return {}end);local a=p:Acquire();assert(p:Release(a))
        local f=CreateFramePool('Frame',UIParent);local x=f:Acquire();assert(f:Release(x))
        local t=CreateTexturePool(UIParent);local y=t:Acquire();assert(t:Release(y))
        """)

    def test_function_shaped_broken_factories_cannot_suppress_fallback(self):
        load(self.vm, "WeakAuras/Compatibility.lua")
        for expression in ["function()error('broken factory')end", "function()return false end",
                           "function()return {}end", "function()return setmetatable({},{__index=function()error('method read')end})end",
                           "function()return {Acquire=nop,Release=nop,ReleaseAll=nop,GetNumActive=function()error('partial')end}end"]:
            self.check("bad=" + expression + ";CreateObjectPool=bad;CreateFramePool=bad;CreateTexturePool=bad;CreateFontStringPool=bad")
            load(self.vm, "WeakAuras/Pools.lua")
            self.check("""
            for _,name in ipairs({'CreateObjectPool','CreateFramePool','CreateTexturePool','CreateFontStringPool'})do assert(_G[name]~=bad)end
            local p=CreateObjectPool(function()return {}end);local x=p:Acquire();assert(p:Release(x))
            local f=CreateFramePool('Frame',UIParent);local y=f:Acquire();assert(f:Release(y))
            """)

    def test_native_factory_qualification_acquires_no_frame_and_changes_no_scripts(self):
        load(self.vm, "WeakAuras/Compatibility.lua")
        load(self.vm, "WeakAuras/Pools.lua")
        self.check("beforeFrames=#frames;factoryBefore=CreateFramePool;objectBefore=CreateObjectPool")
        load(self.vm, "WeakAuras/Pools.lua")
        self.check("assert(#frames==beforeFrames and CreateFramePool==factoryBefore and CreateObjectPool==objectBefore)")

    def test_actual_dynamicgroup_controlpoint_releases_backlinks_and_reuses(self):
        pool_boot(self.vm)
        self.check("WeakAuras={};Private.dyngroup_unitframe_monitor={};Private.regionPrototype={create=nop}")
        source = section("WeakAuras/RegionTypes/DynamicGroup.lua", "local controlPointFunctions", "function WeakAuras.GetPolarCoordinates")
        self.vm.execute(source + "\nMakeDynamicGroup=create")
        self.check("""
        local group=MakeDynamicGroup(UIParent);group.anchorPerUnit='UNITFRAME'
        local p=group.controlPoints;local point,new=p:Acquire();assert(new and not point.shown);point:Show()
        local record={controlPoint=point};point.regionData=record;Private.dyngroup_unitframe_monitor[record]=true
        point:SetOffsetAnim(9,8);p:Release(point)
        assert(not point.shown and record.controlPoint==nil and point.regionData==nil)
        assert(Private.dyngroup_unitframe_monitor[record]==nil)
        local same,isnew=p:Acquire();assert(same==point and not isnew);p:ReleaseAll();assert(p:GetNumActive()==0)
        """)

    def test_old_pool_marker_guard_red_control_fails_glow_constructor(self):
        load(self.vm, "WeakAuras/Compatibility.lua")
        self.check("ObjectPoolMixin={}")
        source = "if ObjectPoolMixin then return end\n" + (ROOT / "WeakAuras/Pools.lua").read_text("utf-8-sig")
        self.vm.globals().LoadRuntime(source)
        load(self.vm, "WeakAuras/Libs/LibStub/LibStub.lua")
        with self.assertRaises(Exception):
            load(self.vm, "WeakAuras/Libs/LibCustomGlow-1.0/LibCustomGlow-1.0.lua")

    def test_tts_only_does_not_register_nameplate_events(self):
        self.check("C_VoiceChat={SpeakText=nop};invalidEvents.NAME_PLATE_UNIT_ADDED=true;invalidEvents.NAME_PLATE_UNIT_REMOVED=true")
        capabilities(self.vm)
        self.check("assert(WeakAuras.IsAwesomeEnabled()==2 and WeakAuras.HasTextToSpeechAPI() and not WeakAuras.HasNamePlateAPI());local f=CreateFrame();assert(not Private.RegisterNamePlateEvents(f));assert(next(f.events)==nil)")

    def test_nameplate_only_does_not_enable_tts(self):
        self.check("C_NamePlate={GetNamePlateForUnit=nop}")
        capabilities(self.vm)
        self.check("assert(WeakAuras.IsAwesomeEnabled()==1 and WeakAuras.HasNamePlateAPI() and not WeakAuras.HasTextToSpeechAPI());local f=CreateFrame();assert(Private.RegisterNamePlateEvents(f));assert(f.events.NAME_PLATE_UNIT_ADDED and f.events.NAME_PLATE_UNIT_REMOVED)")

    def test_scalar_false_partial_namespaces_and_methods_fail_closed(self):
        capabilities(self.vm)
        self.check("""
        for _,v in ipairs({false,17,'bad',{GetNamePlateForUnit=false},{GetNamePlateForUnit=17}})do C_NamePlate=v;assert(not WeakAuras.HasNamePlateAPI())end
        for _,v in ipairs({false,17,'bad',{SpeakText=false},{SpeakText=17}})do C_VoiceChat=v;assert(not WeakAuras.HasTextToSpeechAPI())end
        assert(WeakAuras.IsAwesomeEnabled()==false)
        """)

    def test_invalid_second_event_rollback_and_probe_cleanup(self):
        self.check("C_NamePlate={GetNamePlateForUnit=nop};invalidEvents.NAME_PLATE_UNIT_REMOVED=true")
        capabilities(self.vm)
        self.check("assert(not WeakAuras.HasNamePlateAPI());for _,f in ipairs(frames)do assert(next(f.events)==nil)end")

    def test_provider_replacement_requalifies_and_no_stale_function_call(self):
        capabilities(self.vm)
        self.check("""
        assert(not WeakAuras.HasNamePlateAPI())
        C_NamePlate={GetNamePlateForUnit=function()return nil end};assert(WeakAuras.HasNamePlateAPI())
        C_NamePlate=nil;assert(not WeakAuras.HasNamePlateAPI())
        invalidEvents.NAME_PLATE_UNIT_ADDED=true;C_NamePlate={GetNamePlateForUnit=function()return nil end};assert(not WeakAuras.HasNamePlateAPI())
        invalidEvents.NAME_PLATE_UNIT_ADDED=nil;C_NamePlate.GetNamePlateForUnit=function()return nil end;assert(WeakAuras.HasNamePlateAPI())
        """)

    def test_absent_then_same_getter_rechecks_registration(self):
        capabilities(self.vm)
        self.check("""
        local getter=function()return nil end;C_NamePlate={GetNamePlateForUnit=getter}
        assert(WeakAuras.HasNamePlateAPI());C_NamePlate=nil;assert(not WeakAuras.HasNamePlateAPI())
        invalidEvents.NAME_PLATE_UNIT_ADDED=true;C_NamePlate={GetNamePlateForUnit=getter}
        assert(not WeakAuras.HasNamePlateAPI())
        """)

    def test_same_getter_dispatcher_registration_recovers_after_failure(self):
        capabilities(self.vm)
        self.check("""
        local getter=function()return nil end;C_NamePlate={GetNamePlateForUnit=getter}
        invalidEvents.NAME_PLATE_UNIT_REMOVED=true;assert(not WeakAuras.HasNamePlateAPI())
        local failed=CreateFrame();assert(not Private.RegisterNamePlateEvents(failed));assert(next(failed.events)==nil)
        invalidEvents.NAME_PLATE_UNIT_REMOVED=nil
        local dispatcher=CreateFrame();assert(Private.RegisterNamePlateEvents(dispatcher))
        assert(WeakAuras.HasNamePlateAPI()and dispatcher.events.NAME_PLATE_UNIT_ADDED and dispatcher.events.NAME_PLATE_UNIT_REMOVED)
        """)

    def test_native_plate_host_error_scalar_nil_and_name_fallback(self):
        self.check("C_NamePlate={GetNamePlateForUnit=nop};WeakAuras={};Private.multiUnitUnits={nameplate={nameplate1=true}};Private.GetUnitNameplate=LegacyPlate;legacyPlate=CreateFrame()")
        capabilities(self.vm)
        self.check("LGF={GetUnitNameplate=function()return candidate end}")
        source = section("WeakAuras/AuraEnvironment.lua", "WeakAuras.GetUnitNameplate = function", "-- ! deprecated")
        self.vm.execute(source)
        self.check("""
        candidate=CreateFrame();assert(WeakAuras.GetUnitNameplate('nameplate1')==candidate)
        for _,v in ipairs({false,17,'bad',{}})do candidate=v;assert(WeakAuras.GetUnitNameplate('nameplate1')==legacyPlate)end
        candidate=nil;assert(WeakAuras.GetUnitNameplate('nameplate1')==legacyPlate)
        LGF.GetUnitNameplate=function()error('native error')end;assert(WeakAuras.GetUnitNameplate('nameplate1')==legacyPlate)
        local all={};local frame,returned=WeakAuras.GetUnitNameplate('Same mob name',all);assert(frame==legacyPlate and returned==all and all[1]==legacyPlate)
        C_NamePlate=nil;assert(WeakAuras.GetUnitNameplate('nameplate1')==legacyPlate)
        """)

    def test_probe_registration_does_not_leak_or_touch_foreign_frame_events(self):
        self.check("C_NamePlate={GetNamePlateForUnit=nop};foreign=CreateFrame();foreign:RegisterEvent('UNIT_AURA')")
        capabilities(self.vm)
        self.check("""
        assert(WeakAuras.HasNamePlateAPI());local n=#frames
        for i=1,100 do assert(WeakAuras.HasNamePlateAPI())end
        assert(#frames==n and foreign.events.UNIT_AURA)
        for _,f in ipairs(frames)do if f~=foreign then assert(next(f.events)==nil)end end
        """)

    def test_old_tts_nameplate_coupling_red_control(self):
        self.check("C_VoiceChat={SpeakText=nop};invalidEvents.NAME_PLATE_UNIT_ADDED=true")
        old = """local isAwesomeEnabled=C_VoiceChat and C_VoiceChat.SpeakText and 2 or C_NamePlate and C_NamePlate.GetNamePlateForUnit and 1 or false
        WeakAuras={IsAwesomeEnabled=function()return isAwesomeEnabled end}
        local frame=CreateFrame()
        if WeakAuras.IsAwesomeEnabled()then frame:RegisterEvent('NAME_PLATE_UNIT_ADDED');frame:RegisterEvent('NAME_PLATE_UNIT_REMOVED')end"""
        with self.assertRaises(Exception):
            self.vm.execute(old)

    def test_actual_tts_action_independent_settings_fallback_and_squelch(self):
        capabilities(self.vm)
        source = section("WeakAuras/WeakAuras.lua", "function Private.HandleChatAction(", "local function actionGlowStop(")
        self.vm.execute(source)
        self.check("""
        local calls=0;C_VoiceChat={SpeakText=function(voice,text,rate,speed,volume)
          calls=calls+1;assert(voice==7 and text=='Owned text' and rate==1 and speed==0 and volume==100)
        end}
        Private.SquelchingActions=function()return squelched end
        local function speak()Private.HandleChatAction('TTS','Owned text',nil,nil,nil,nil,nil,nil,{uid='owned'},nil,'start')end
        C_TTSSettings={GetSpeechVoiceID=function()return 7 end};speak();assert(calls==1)
        squelched=true;speak();assert(calls==1);squelched=false
        for _,value in ipairs({false,17,'bad',{GetSpeechVoiceID=false},{GetSpeechVoiceID=function()return nil end}})do C_TTSSettings=value;speak();assert(calls==1)end
        C_TTSSettings={GetSpeechVoiceID=function()return 7 end,GetSpeechRate=false,GetSpeechVolume=17};speak();assert(calls==2)
        C_VoiceChat={SpeakText=false};speak();assert(calls==2)
        """)

    def test_actual_generic_event_registration_uses_independent_capability(self):
        self.check("WeakAuras={};Private.frames={};C_VoiceChat={SpeakText=nop};HandleEvent=nop;invalidEvents.NAME_PLATE_UNIT_ADDED=true")
        capabilities(self.vm)
        source = section("WeakAuras/GenericTrigger.lua", "local genericTriggerRegisteredEvents", "function GenericTrigger.Delete(")
        self.vm.execute(source + "\nRegistered=genericTriggerRegisteredEvents;GenericFrame=frame")
        self.check("assert(GenericFrame.events.PLAYER_ENTERING_WORLD);assert(not Registered.NAME_PLATE_UNIT_ADDED);assert(not GenericFrame.events.NAME_PLATE_UNIT_REMOVED)")

    def test_actual_bt2_tts_only_still_produces_native_aura_state(self):
        import test_wrath_auras
        vm = importlib.import_module("lupa." + self.engine).LuaRuntime(unpack_returned_tuples=True)
        vm.execute(test_wrath_auras.MOCK)
        vm.execute("""
        C_VoiceChat={SpeakText=function()end}
        local oldCreate=CreateFrame
        function CreateFrame(...)
          local frame=oldCreate(...);local register=frame.RegisterEvent
          function frame:RegisterEvent(event)assert(not event:find('NAME_PLATE'),'unsupported nameplate event');return register(self,event)end
          function frame:UnregisterEvent(event)self.events[event]=nil end
          return frame
        end
        """)
        capabilities(vm)
        vm.execute((ROOT / "WeakAuras/BuffTrigger2.lua").read_text("utf-8-sig"), "WeakAuras", vm.globals().Private)
        vm.execute("Add('p','player');Tick();assert(First('p').auraInstanceID==101);AddMulti();assert(WeakAuras.HasTextToSpeechAPI() and not WeakAuras.HasNamePlateAPI())")

    def test_aggregate_capability_is_not_used_for_internal_feature_gates(self):
        sites = []
        for addon in ("WeakAuras", "WeakAurasOptions"):
            for path in (ROOT / addon).rglob("*.lua"):
                if "Libs" in path.parts or path.name == "Init.lua":
                    continue
                for line in path.read_text("utf-8-sig").splitlines():
                    if "WeakAuras.IsAwesomeEnabled()" in line:
                        sites.append(path.relative_to(ROOT).as_posix())
        self.assertEqual(sites, ["WeakAurasOptions/OptionsFrames/OptionsFrame.lua"])


for _engine in ("lua51", "luajit21"):
    globals()["Test_" + _engine] = type("Test_" + _engine, (Cases, unittest.TestCase), {"engine": _engine})

if __name__ == "__main__":
    unittest.main(verbosity=2)
