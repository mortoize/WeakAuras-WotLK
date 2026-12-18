"""Actual BuffTrigger2 event->cache->trigger/state/tooltip tests in both Lua engines."""
import importlib
import os
from pathlib import Path
import unittest

ROOT=Path(os.environ.get('WA_TEST_ROOT',Path(__file__).resolve().parents[1]))
MOCK=r'''
clock=1;frames={};nativeReads=0;nativeIndexReads=0;legacyReads=0;lookups=0;guidReads=0;updates={};states={};data={};visible={}
guids={player='A',target='A',focus='B',pet='P'}
server={A={HELPFUL={},HARMFUL={}},B={HELPFUL={},HARMFUL={}},P={HELPFUL={},HARMFUL={}}}
function wipe(t)for k in pairs(t)do t[k]=nil end end
function tContains(t,v)for _,x in pairs(t)do if x==v then return true end end;return false end
function tDeleteItem(t,v)for i=#t,1,-1 do if t[i]==v then table.remove(t,i)end end end
tinsert=table.insert;tremove=table.remove;min=math.min;max=math.max;unpack=unpack
function GetTime()return clock end
function GetTexCoordsByGrid()return 0,1,0,1 end
function GetUnitName(u)return u and (guids[u]or u)or ''end
function UnitGUID(u)guidReads=guidReads+1;return guids[u]end
function UnitExists(u)return guids[u]~=nil end
function UnitIsVisible(u)return guids[u]~=nil and visible[u]~=false end
function UnitIsUnit(a,b)return guids[a]and guids[a]==guids[b]end
function UnitIsPlayer(u)return u=='player'or u=='target'or u:match('^raid%d+$')~=nil end
function UnitInParty()return false end
function UnitInRange()return true end
function UnitIsConnected()return true end
function UnitIsDeadOrGhost()return false end
function UnitReaction()return 5 end
function UnitClass()return 'Mage','MAGE'end
function UnitGroupRolesAssigned()return 'DAMAGER'end
function UnitIsFriend()return true end
function GetRaidTargetIndex()return nil end
function GetSpellInfo(id)return 'Spell'..id,'Rank','icon' end
function CreateFrame()
 local f={events={},scripts={}}
 function f:RegisterEvent(e)if invalidDelta and e=='UNIT_AURA_DELTA'then error('Invalid event')end;self.events[e]=true end
 function f:SetScript(k,v)self.scripts[k]=v end
 frames[#frames+1]=f;return f
end
function Emit(e,...)
 local n=#frames;for i=1,n do local f=frames[i];if f.events[e]and f.scripts.OnEvent then f.scripts.OnEvent(f,e,...)end end
end
function Tick()clock=clock+.02;local n=#frames;for i=1,n do local f=frames[i];if f.scripts.OnUpdate then f.scripts.OnUpdate(f,.02)end end end
function Aura(id,spell,expiry,source)
 return {auraInstanceID=id,spellId=spell or 139,name='Spell'..(spell or 139),icon='icon',applications=1,dispelName=nil,
 duration=30,expirationTime=expiry or 50,sourceUnit=source or 'player',isStealable=false}
end
server.A.HELPFUL={Aura(101)};server.B.HELPFUL={Aura(303,999)}
function UnitAura(u,i,f)
 legacyReads=legacyReads+1
 local a=server[guids[u]]and server[guids[u]][f]and server[guids[u]][f][i]
 if a then return a.name,'Rank',a.icon,a.applications,a.dispelName,a.duration,a.expirationTime,a.sourceUnit,a.isStealable,false,a.spellId end
end
C_UnitAuras={
 GetAuraDataByIndex=function(u,i,f)nativeIndexReads=nativeIndexReads+1;return server[guids[u]]and server[guids[u]][f]and server[guids[u]][f][i]end,
 GetUnitAuras=function(u,f)nativeReads=nativeReads+1;if brokenBulk then error('broken bulk')end;return server[guids[u]]and server[guids[u]][f]or {}end,
 GetAuraDataByAuraInstanceID=function(u,id)lookups=lookups+1;if lookupHook then return lookupHook(u,id)end;for _,f in ipairs({'HELPFUL','HARMFUL'})do for _,a in ipairs(server[guids[u]]and server[guids[u]][f]or {})do if a.auraInstanceID==id then return a end end end end,
 IsAuraFilteredOutByInstanceID=function(u,id,f)if filterHook then return filterHook(u,id,f)end;for _,a in ipairs(server[guids[u]]and server[guids[u]][f]or {})do if a.auraInstanceID==id then return false end end;return true end}
tooltipCalls={};tooltipText='Value 10';local font={GetObjectType=function()return 'FontString'end,GetText=function()return tooltipText end}
GameTooltip={}
function GameTooltip:ClearLines()end
function GameTooltip:SetUnitAuraByAuraInstanceID(u,id,f)if nativeTooltipHook then return nativeTooltipHook(self,u,id,f)end;tooltipCalls[#tooltipCalls+1]={'native',u,id,f}end
function GameTooltip:SetUnitBuff(u,i,f)tooltipCalls[#tooltipCalls+1]={'legacy',u,i,f}end
function GameTooltip:SetUnitDebuff(u,i,f)tooltipCalls[#tooltipCalls+1]={'legacy',u,i,f}end
function GameTooltip:GetRegions()return nil,nil,font end
local function noop()end
Private={ExecEnv={},frames={},watched_trigger_events={},player_target_events={PLAYER_TARGET_CHANGED='target',PLAYER_FOCUS_CHANGED='focus'},
 multiUnitUnits={group={},raid={},party={},boss={},arena={}},LibSpecWrapper={Register=noop,SpecForUnit=function()return nil end},
 IsInRaid=function()return false end,GetNumSubgroupMembers=function()return 0 end,GetNumGroupMembers=function()return 0 end,
 StartProfileSystem=noop,StopProfileSystem=noop,StartProfileAura=noop,StopProfileAura=noop,
 CreateTextureMarkup=function()return 'role'end,UpdatedTriggerState=function(id)updates[id]=(updates[id]or 0)+1 end,
 AddToWatchedTriggerDelay=noop,C_Timer={After=noop},ParseTooltipText=function(s)return s,'none',tonumber(s:match('%d+'))end,
 LoadFunction=function(s)return assert(loadstring(s))()end,function_strings={count='return function(x)return x %s %s end'}}
WeakAuras={L=setmetatable({},{__index=function(_,k)return k end}),
 IsLibsOK=function()return true end,IsPaused=function()return false end,IsAwesomeEnabled=function()return false end,
 SafeToNumber=tonumber,GetData=function(id)return data[id]end,
 RegisterTriggerSystem=function(_,b)BuffTrigger=b end,
 GetTriggerStateForTrigger=function(id,n)states[id]=states[id]or{};states[id][n]=states[id][n]or{};return states[id][n]end,
 GetHiddenTooltip=function()return GameTooltip end,GetAuraTooltipInfo=function()return tooltipText,'none',10 end,
 timer={ScheduleTimer=function()return {}end,CancelTimer=noop},unitToPetUnit={},petUnitToUnit={},raidUnits={},raidpetUnits={},partyUnits={},partypetUnits={},bossUnits={},arenaUnits={},nameplateUnits={}}
WeakAuras.UnitIsPet=function(u)return u=='pet'or u:match('pet%d+$')~=nil end
for i=1,40 do local u='raid'..i;WeakAuras.raidUnits[i]=u;WeakAuras.raidpetUnits[i]='raidpet'..i;Private.multiUnitUnits.group[u]=true;Private.multiUnitUnits.raid[u]=true end
for i=1,4 do WeakAuras.partyUnits[i]='party'..i;WeakAuras.partypetUnits[i]='partypet'..i end
function Add(id,unit,extra)
 local t={type='aura2',unit=unit or 'player',debuffType='HELPFUL',useExactSpellId=true,auraspellids={'139'},showClones=true}
 for k,v in pairs(extra or {})do t[k]=v end
 local d={id=id,triggers={{trigger=t}}};data[id]=d;BuffTrigger.Add(d);BuffTrigger.LoadDisplays({[id]=true});return d
end
function Active(id)
 local a={};for k,s in pairs(states[id]and states[id][1]or{})do if s.active then a[k]=s end end;return a
end
function First(id)for _,s in pairs(Active(id))do return s end end
function Count(id)local n=0;for _ in pairs(Active(id))do n=n+1 end;return n end
function MultiEvent(event,amount)
 Emit('COMBAT_LOG_EVENT_UNFILTERED',clock,event or 'SPELL_AURA_APPLIED','A','Player',0,'B','Target',0,139,'Spell139',2,'BUFF',amount)
end
function AddMulti()
 guids.target='B';server.B.HELPFUL={Aura(303)};Add('m','multi');Emit('PLAYER_TARGET_CHANGED')
end
'''


def load_capabilities(lua):
    init=(ROOT/'WeakAuras/Init.lua').read_text(encoding='utf-8-sig')
    capabilities=init[init.index('-- A TTS-only'):init.index('function WeakAuras.IsDBMRegistered()')]
    lua.execute(capabilities)

class AuraCases:
    engine=None
    def setUp(self):
        self.lua=importlib.import_module('lupa.'+self.engine).LuaRuntime(unpack_returned_tuples=True)
        self.lua.execute(MOCK)
    def load(self,preamble=''):
        self.lua.execute(preamble)
        load_capabilities(self.lua)
        self.lua.execute((ROOT/'WeakAuras/BuffTrigger2.lua').read_text(encoding='utf-8-sig'),'WeakAuras',self.lua.globals().Private)
    def check(self,s):self.lua.execute(s)

    def test_native_full_product_load_trigger_state_tooltip(self):
        self.load();self.check("Add('p','player');Tick();local s=First('p');assert(s and s.auraInstanceID==101 and s.index==nil);assert(BuffTrigger.SetToolTip({},s));assert(tooltipCalls[#tooltipCalls][1]=='native')")

    def test_absent_api_original_index_path(self):
        self.load('C_UnitAuras=nil');self.check("Add('p');Tick();assert(First('p').index==1 and First('p').auraInstanceID==nil and nativeReads==0)")

    def test_partial_or_invalid_event_uses_legacy(self):
        for pre in ['C_UnitAuras.GetAuraDataByAuraInstanceID=nil','GameTooltip.SetUnitAuraByAuraInstanceID=nil','invalidDelta=true']:
            self.setUp();self.load(pre);self.check("Add('p');Tick();assert(First('p').index==1 and First('p').auraInstanceID==nil)")

    def test_alias_player_delta_fans_out_to_target(self):
        self.load();self.check("Add('p','player');Add('t','target');Tick();local reads=nativeReads;server.A.HELPFUL[1].applications=3;Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}});Tick();assert(First('p').stacks==3 and First('t').stacks==3 and nativeReads==reads)")

    def test_legacy_before_and_after_delta_same_frame_new_change_not_lost(self):
        self.load();self.check("Add('p');Add('t','target');Tick();Emit('UNIT_AURA','target');server.A.HELPFUL[1].applications=2;Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}});server.A.HELPFUL[1].applications=5;Emit('UNIT_AURA','target');Tick();assert(First('p').stacks==5 and First('t').stacks==5)")

    def test_legacy_only_alias_burst_one_full_snapshot(self):
        self.load();self.check("Add('p');Add('t','target');Tick();local n=nativeReads;server.A.HELPFUL[1].applications=6;for i=1,30 do Emit('UNIT_AURA','target');Emit('UNIT_AURA','player')end;Tick();assert(nativeReads==n+2 and First('p').stacks==6 and First('t').stacks==6)")

    def test_duplicate_delta_no_duplicate_clone_or_updates(self):
        self.load();self.check("Add('p');Add('t','target');Tick();local a=Aura(202);server.A.HELPFUL[2]=a;Emit('UNIT_AURA_DELTA','player',{addedAuras={a}});Emit('UNIT_AURA_DELTA','target',{addedAuras={a}});Tick();assert(Count('p')==2 and Count('t')==2);local n=updates.t;Emit('UNIT_AURA_DELTA','target',{addedAuras={a}});Tick();assert(Count('t')==2 and updates.t==n)")

    def test_refresh_remove_backlinks_and_clone_identity(self):
        self.load();self.check("Add('p');Tick();local s=First('p');server.A.HELPFUL[1].applications=4;server.A.HELPFUL[1].expirationTime=80;Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}});Tick();assert(First('p')==s and s.stacks==4);server.A.HELPFUL={};Emit('UNIT_AURA_DELTA','player',{removedAuraInstanceIDs={101}});Tick();assert(Count('p')==0)")

    def test_target_rebind_between_delta_and_flush_no_stale_tooltip(self):
        self.load();self.check("Add('p');Add('t','target');Tick();local s=First('t');server.A.HELPFUL[1].applications=3;Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}});guids.target='B';assert(not BuffTrigger.SetToolTip({},s));Emit('PLAYER_TARGET_CHANGED');Tick();assert(Count('t')==0 and First('p').stacks==3)")

    def test_full_update_and_same_guid_duplicate_frames(self):
        self.load();self.check("Add('p');Add('t','target');Tick();local n=nativeReads;server.A.HELPFUL={Aura(404)};Emit('UNIT_AURA_DELTA','player',{isFullUpdate=true});Emit('UNIT_AURA_DELTA','target',{isFullUpdate=true});Tick();assert(nativeReads==n+2 and First('p').auraInstanceID==404 and First('t').auraInstanceID==404)")

    def test_bad_delta_falls_back_and_recovers(self):
        self.load();self.check("Add('p');Tick();Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={'bad'}});Tick();assert(First('p').index==1 and First('p').auraInstanceID==nil);clock=clock+2;Emit('UNIT_AURA','player');Tick();assert(First('p').auraInstanceID==101)")

    def test_payload_not_modified_and_unknown_unit_not_retained(self):
        self.load();self.check("Add('p');Tick();local a=Aura(202);server.A.HELPFUL[2]=a;local info={addedAuras={a}};Emit('UNIT_AURA_DELTA','player',info);Tick();assert(a.unit==nil and a.filter==nil and info.addedAuras[1]==a)")

    def test_unload_rename_reload_no_old_trigger_backlinks(self):
        self.load();self.check("Add('p');Tick();BuffTrigger.Rename('p','q');data.q=data.p;data.q.id='q';states.q=states.p;states.p=nil;server.A.HELPFUL[1].applications=4;Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}});Tick();assert(First('q').stacks==4);BuffTrigger.UnloadDisplays({q=true});local n=updates.q;server.A.HELPFUL[1].applications=5;Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}});Tick();assert(updates.q==n);BuffTrigger.UnloadAll();BuffTrigger.Delete('q')")

    def test_forty_unit_full_burst_updates_in_original_next_tick(self):
        self.load();self.check("for i=1,40 do local u='raid'..i;guids[u]='G'..i;server['G'..i]={HELPFUL={Aura(1000+i)},HARMFUL={}};Add('a'..i,u)end;Tick();local n=nativeReads;for i=1,40 do local u='raid'..i;server['G'..i].HELPFUL[1].applications=7;Emit('UNIT_AURA',u)end;Tick();assert(nativeReads==n+80);for i=1,40 do assert(First('a'..i).stacks==7)end")

    def test_partial_api_return_and_classic_no_native_calls(self):
        self.load('savedAPI=C_UnitAuras;C_UnitAuras=nil');self.check("Add('p');Tick();assert(First('p').index==1 and nativeReads==0);C_UnitAuras=savedAPI;Emit('UNIT_AURA','player');Tick();assert(First('p').auraInstanceID==101)")

    def test_throwing_full_snapshot_falls_back_and_later_recovers(self):
        self.load('brokenBulk=true');self.check("Add('p');Tick();assert(First('p').index==1);brokenBulk=false;clock=clock+2;Emit('UNIT_AURA','player');Tick();assert(First('p').auraInstanceID==101)")

    def test_wrong_update_ID_and_sparse_delta_never_enter_native_cache(self):
        self.load();self.check("Add('p');Tick();lookupHook=function()return Aura(999)end;Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}});Tick();assert(First('p').index==1)")
        self.setUp();self.load();self.check("Add('p');Tick();Emit('UNIT_AURA_DELTA','player',{removedAuraInstanceIDs={[3]=101}});Tick();assert(First('p').index==1)")

    def test_rebind_without_target_event_clears_old_and_loads_new(self):
        self.load();self.check("Add('p');Add('t','target');Tick();server.B.HELPFUL={Aura(303)};guids.target='B';Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}});Tick();assert(First('t').GUID=='B' and First('t').auraInstanceID==303)")

    def test_invisible_view_returns_legacy_without_stale_native_tooltip(self):
        self.load();self.check("Add('p');Tick();local old=First('p');visible.player=false;Emit('UNIT_AURA','player');Tick();assert(First('p').auraInstanceID==nil and First('p').index==1);assert(not BuffTrigger.SetToolTip({},old));visible.player=true;Emit('UNIT_AURA','player');Tick();assert(First('p').auraInstanceID==101)")

    def test_no_match_clears_instance_field(self):
        self.load();self.check("Add('p','player',{showClones=false,matchesShowOn='showOnMissing'});Tick();server.A.HELPFUL={};Emit('UNIT_AURA_DELTA','player',{removedAuraInstanceIDs={101}});Tick();local s=states.p[1][''];assert(s and not s.active and s.auraInstanceID==nil)")

    def test_own_caster_and_boss_filters_use_legacy_semantics(self):
        self.load();self.check("server.A.HELPFUL[1].sourceUnit='pet';Add('p','player',{use_castByPlayer=true});Tick();assert(Count('p')==0);server.A.HELPFUL[1].sourceUnit='target';Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}});Tick();assert(Count('p')==1)")
        self.setUp();self.load();self.check("server.A.HELPFUL[1].sourceUnit='boss1';Add('p','player',{use_isBossDebuff=true});Tick();assert(Count('p')==1)")

    def test_native_tooltip_numeric_filter_refreshes_on_legacy_notification(self):
        self.load();self.check("Add('p','player',{fetchTooltip=true,use_tooltipValue=true,tooltipValueNumber='1',tooltipValue_operator='>=',tooltipValue='15'});Tick();assert(Count('p')==0);tooltipText='Value 20';Emit('UNIT_AURA','player');Tick();assert(Count('p')==1)")

    def test_full_snapshot_duplicate_or_bad_shape_falls_back(self):
        self.load("server.A.HELPFUL[2]=server.A.HELPFUL[1]");self.check("Add('p');Tick();assert(First('p').index~=nil and First('p').auraInstanceID==nil)")
        self.setUp();self.load("C_UnitAuras.GetUnitAuras=function()return {[8]=Aura(101)}end");self.check("Add('p');Tick();assert(First('p').index==1)")

    def test_last_alias_unload_releases_cache_and_reload_resnapshots(self):
        self.load();self.check("Add('p');Tick();local n=nativeReads;BuffTrigger.UnloadDisplays({p=true});server.A.HELPFUL={Aura(505)};BuffTrigger.LoadDisplays({p=true});Tick();assert(nativeReads==n+2 and First('p').auraInstanceID==505)")

    def test_legacy_backend_fixture_matches_native_common_fields(self):
        values=[]
        for pre in ['', 'C_UnitAuras=nil']:
            self.setUp();self.load(pre);self.check("Add('p');Tick();result=First('p');assert(result)")
            s=self.lua.globals().result;values.append({k:s[k] for k in ['name','icon','stacks','duration','expirationTime','unitCaster','spellId','GUID','active']})
        self.assertEqual(values[0],values[1])

    def test_equal_priority_same_spell_preserves_legacy_caster_selection(self):
        values=[]
        for pre in ['', 'C_UnitAuras=nil']:
            self.setUp();self.load(pre);self.check("server.A.HELPFUL={Aura(909,139,50,'pet'),Aura(101,139,50,'target')};Add('p','player',{showClones=false});Tick();result=First('p');assert(result)")
            s=self.lua.globals().result;values.append({k:s[k] for k in ['name','stacks','unitCaster','spellId','expirationTime']})
        self.assertEqual(values[0],values[1])

    def test_multi_actual_CLEU_live_native_augmentation_and_remove(self):
        self.load();self.check("AddMulti();MultiEvent();Tick();local s=First('m');assert(s and s.stacks==1 and s.duration==30 and s.GUID=='B');assert(nativeIndexReads>0 and legacyReads==0);server.B.HELPFUL[1].applications=4;Emit('UNIT_AURA','target');Tick();assert(First('m').stacks==4);MultiEvent('SPELL_AURA_REMOVED');Tick();assert(Count('m')==0)")

    def test_multi_CLEU_before_native_notification_reads_live_data(self):
        self.load();self.check("Add('p','target');Tick();guids.target='B';server.B.HELPFUL={Aura(303)};Add('m','multi');Emit('PLAYER_TARGET_CHANGED');MultiEvent();Tick();server.B.HELPFUL[1].applications=6;MultiEvent('SPELL_AURA_REFRESH');Tick();assert(First('m').stacks==6)")

    def test_multi_absent_partial_throwing_or_malformed_index_legacy_fallback(self):
        for pre in ['C_UnitAuras=nil','C_UnitAuras.GetAuraDataByIndex=nil','C_UnitAuras.GetAuraDataByIndex=function()error("bad")end','C_UnitAuras.GetAuraDataByIndex=function()return {}end']:
            self.setUp();self.load(pre);self.check("AddMulti();MultiEvent();Tick();assert(First('m').stacks==1 and legacyReads>0);MultiEvent('SPELL_AURA_REMOVED');Tick();assert(Count('m')==0)")

    def test_multi_native_nil_is_empty_without_legacy_retry(self):
        self.load();self.check("AddMulti();server.B.HELPFUL={};MultiEvent();Tick();assert(First('m') and First('m').duration==0 and nativeIndexReads>0 and legacyReads==0)")

    def test_multi_index_only_capability_does_not_require_delta_or_tooltip(self):
        self.load('C_UnitAuras.GetUnitAuras=nil;GameTooltip.SetUnitAuraByAuraInstanceID=nil;invalidDelta=true');self.check("AddMulti();MultiEvent();Tick();assert(First('m').duration==30 and nativeIndexReads>0 and legacyReads==0)")

    def test_multi_unseen_GUID_pending_track_and_unload(self):
        self.load();self.check("Add('m','multi');server.B.HELPFUL={Aura(303)};MultiEvent();Tick();assert(First('m').duration==0);guids.target='B';Emit('PLAYER_TARGET_CHANGED');Tick();assert(First('m').duration==30);BuffTrigger.UnloadDisplays({m=true});local n=updates.m;MultiEvent('SPELL_AURA_REFRESH');Tick();assert(updates.m==n)")

    def test_api_loss_between_events_reprojects_original_legacy_state(self):
        self.load();self.check("Add('p');Tick();C_UnitAuras=nil;Tick();assert(First('p') and First('p').index==1 and First('p').auraInstanceID==nil)")

    def test_delta_validation_is_atomic_and_ambiguous_filters_fail_closed(self):
        self.load();self.check("Add('p');Tick();local good=Aura(202);server.A.HELPFUL[2]=good;Emit('UNIT_AURA_DELTA','player',{addedAuras={good,{}},removedAuraInstanceIDs={101}});Tick();assert(Count('p')==2);for _,s in pairs(Active('p'))do assert(s.index and not s.auraInstanceID)end")
        self.setUp();self.load();self.check("Add('p');Tick();filterHook=function()return false end;Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}});Tick();assert(First('p').index==1)")

    def test_world_reset_rebinds_new_snapshot_and_unload_releases_private_work(self):
        self.load();self.check("Add('p');Add('t','target');Tick();server.A.HELPFUL={Aura(707)};Emit('PLAYER_ENTERING_WORLD');Tick();assert(First('p').auraInstanceID==707 and First('t').auraInstanceID==707);BuffTrigger.UnloadAll();local n=nativeReads;Emit('UNIT_AURA_DELTA','player',{isFullUpdate=true});Tick();assert(nativeReads==n)")

    def test_native_tooltip_failure_uses_original_legacy_filter_data(self):
        self.load("GameTooltip.SetUnitAuraByAuraInstanceID=function()error('broken tooltip')end");self.check("Add('p','player',{fetchTooltip=true,use_tooltipValue=true,tooltipValueNumber='1',tooltipValue_operator='>=',tooltipValue='5'});Tick();assert(First('p') and First('p').index==1 and not First('p').auraInstanceID)")

    def test_native_visible_tooltip_failure_does_not_throw_and_recovers_legacy(self):
        self.load();self.check("Add('p');Tick();nativeTooltipHook=function()error('broken tooltip')end;assert(not BuffTrigger.SetToolTip({},First('p')));Tick();assert(First('p').index==1 and BuffTrigger.SetToolTip({},First('p')))")

    def test_actual_group_trigger_forty_units_and_pet_alias_delta(self):
        self.load("Private.IsInRaid=function()return true end;Private.GetNumGroupMembers=function()return 40 end");self.check("for i=1,40 do local u='raid'..i;guids[u]='G'..i;server['G'..i]={HELPFUL={Aura(1000+i)},HARMFUL={}}end;Add('g','group',{groupSubType='group'});Tick();assert(Count('g')==40);for i=1,40 do server['G'..i].HELPFUL[1].applications=8;Emit('UNIT_AURA_DELTA','raid'..i,{updatedAuraInstanceIDs={1000+i}})end;Tick();assert(Count('g')==40);for _,s in pairs(Active('g'))do assert(s.stacks==8 and s.auraInstanceID)end;guids.pet='G1';Add('pet','pet');Tick();server.G1.HELPFUL[1].applications=9;Emit('UNIT_AURA_DELTA','pet',{updatedAuraInstanceIDs={1001}});Tick();assert(First('pet').stacks==9);local hit=false;for _,s in pairs(Active('g'))do if s.GUID=='G1'then assert(s.stacks==9);hit=true end end;assert(hit)")

    def test_idle_native_cache_does_not_poll_per_unit_or_rescan(self):
        self.load();self.check("for i=1,40 do local u='raid'..i;guids[u]='G'..i;server['G'..i]={HELPFUL={Aura(1000+i)},HARMFUL={}};Add('a'..i,u)end;Tick();local g,n,l=guidReads,nativeReads,legacyReads;for i=1,50 do Tick()end;assert(guidReads==g and nativeReads==n and legacyReads==l)")

    def test_delta_and_legacy_full_workload_API_call_scope(self):
        counts=[]
        for pre in ['', 'C_UnitAuras=nil']:
            self.setUp();self.load(pre);self.check("server.A.HELPFUL={};for i=1,40 do server.A.HELPFUL[i]=Aura(1000+i)end;Add('p');Tick();local n,l,k=nativeReads,legacyReads,lookups;for frame=1,10 do local a=server.A.HELPFUL[1];a.applications=frame+1;Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={1001}});if not C_UnitAuras then Emit('UNIT_AURA','player')end;Tick();assert(Count('p')==40 and First('p'))end;calls={nativeReads-n,legacyReads-l,lookups-k}")
            calls=self.lua.globals().calls;counts.append([calls[i]for i in range(1,4)])
        self.assertEqual(counts,[[0,0,10],[0,410,0]])

    def test_false_delta_lists_are_malformed_not_absent(self):
        for key in ['addedAuras','updatedAuraInstanceIDs','removedAuraInstanceIDs']:
            self.setUp();self.load();self.check("Add('p');Tick();server.A.HELPFUL[1].applications=7;Emit('UNIT_AURA_DELTA','player',{["+repr(key)+"]=false});Tick();assert(First('p').stacks==7 and First('p').index==1 and not First('p').auraInstanceID)")

    def test_false_getter_result_is_malformed_not_removed(self):
        self.load();self.check("Add('p');Tick();lookupHook=function()return false end;Emit('UNIT_AURA_DELTA','player',{updatedAuraInstanceIDs={101}});Tick();assert(Count('p')==1 and First('p').index==1)")

    def test_nonfinite_numeric_icon_is_rejected_by_bulk_and_delta(self):
        for value in ['0/0','math.huge','-math.huge']:
            self.setUp();self.load("C_UnitAuras.GetUnitAuras=function(u,f)if f=='HARMFUL'then return {}end;local a=Aura(101);a.icon="+value+";return {a}end");self.check("Add('p');Tick();assert(First('p').icon=='icon' and First('p').index==1)")
            self.setUp();self.load();self.check("Add('p');Tick();local a=Aura(202);a.icon="+value+";Emit('UNIT_AURA_DELTA','player',{addedAuras={a}});Tick();assert(First('p').icon=='icon' and First('p').index==1 and Count('p')==1)")

class Lua51Aura(AuraCases,unittest.TestCase):engine='lua51'
class LuaJITAura(AuraCases,unittest.TestCase):engine='luajit21'
if __name__=='__main__':unittest.main()
